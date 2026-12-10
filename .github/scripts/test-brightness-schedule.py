#!/usr/bin/env python3
"""Check scheduled brightness in an ipodmini2g simulator (Linux, GDB)."""

import argparse
import calendar
from datetime import datetime
import os
from pathlib import Path
import subprocess
import tempfile


CLOCK_SHIM = r'''
#include <stdlib.h>
#include <time.h>
static int initialized;
static time_t initial_time;
static time_t advanced_time;
static long advance_after;
static struct timespec start;

time_t time(time_t *result)
{
    if (!initialized) {
        const char *advance = getenv("ROCKBOX_TEST_ADVANCE_AFTER");
        initial_time = (time_t)strtoll(getenv("ROCKBOX_TEST_TIME"), NULL, 10);
        const char *to = getenv("ROCKBOX_TEST_ADVANCE_TO");
        advanced_time = to ? (time_t)strtoll(to, NULL, 10) : 0;
        advance_after = advance ? strtol(advance, NULL, 10) : 0;
        clock_gettime(CLOCK_MONOTONIC, &start);
        initialized = 1;
    }
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    time_t elapsed = now.tv_sec - start.tv_sec;
    time_t value = initial_time + elapsed;
    if (advance_after > 0 && elapsed >= advance_after)
        value = advanced_time + elapsed - advance_after;
    if (result != NULL)
        *result = value;
    return value;
}
'''


def run_case(simulator, root, shim, label, date, day_start, night_start,
             night, expected, write_config=True):
    rockbox = root / ".rockbox"
    rockbox.mkdir(parents=True, exist_ok=True)
    if write_config:
        settings = ["brightness: 80", f"night brightness: {night}"]
        if day_start is not None:
            settings.append(f"backlight day start: {day_start}")
        if night_start is not None:
            settings.append(f"backlight night start: {night_start}")
        (rockbox / "config.cfg").write_text("\n".join(settings) + "\n",
                                            encoding="utf-8")
    epoch = calendar.timegm(date.timetuple())
    # GDB sets the clock shim only in the inferior, not in this test process.
    commands = [
        "set pagination off",
        "set confirm off",
        "set env SDL_VIDEODRIVER dummy",
        "set env SDL_AUDIODRIVER dummy",
        "set env TZ UTC",
        f"set env LD_PRELOAD {shim}",
        f"set env ROCKBOX_TEST_TIME {epoch}",
        "handle SIGUSR1 nostop noprint pass",
        "handle SIGUSR2 nostop noprint pass",
        "break backlight_update_scheduled_brightness",
        f"run --root {root} --nobackground",
        "disable 1",
        "finish",
        'printf "SCHEDULE_BRIGHTNESS=%d\\n", backlight_brightness',
        'printf "SCHEDULE_STARTS=%d,%d\\n", '
        'global_settings.backlight_day_start, global_settings.backlight_night_start',
        "set $timebuf = (char *)malloc(16)",
        "call backlight_start_formatter($timebuf, 16, "
        "global_settings.backlight_day_start, 0)",
        'printf "SCHEDULE_FORMAT_DAY=%s\\n", $timebuf',
        "call backlight_start_formatter($timebuf, 16, "
        "global_settings.backlight_night_start, 0)",
        'printf "SCHEDULE_FORMAT_NIGHT=%s\\n", $timebuf',
        "call free($timebuf)",
    ]
    command = ["gdb", "-q", "-batch"]
    for item in commands:
        command.extend(("-ex", item))
    command.append(str(simulator))
    result = subprocess.run(command, cwd=root, text=True, capture_output=True,
                            timeout=30, check=True)
    actual = f"SCHEDULE_BRIGHTNESS={expected}\n"
    if actual not in result.stdout:
        raise AssertionError(f"{label}: expected {expected}\n"
                             f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    expected_day = 360 if day_start is None else day_start
    expected_night = 1320 if night_start is None else night_start
    starts = f"SCHEDULE_STARTS={expected_day},{expected_night}\n"
    if starts not in result.stdout:
        raise AssertionError(f"{label}: expected loaded schedule {expected_day},"
                             f"{expected_night}\nstdout:\n{result.stdout}")
    formatted_day = f"SCHEDULE_FORMAT_DAY={expected_day // 60:02}:{expected_day % 60:02}\n"
    formatted_night = f"SCHEDULE_FORMAT_NIGHT={expected_night // 60:02}:{expected_night % 60:02}\n"
    if formatted_day not in result.stdout or formatted_night not in result.stdout:
        raise AssertionError(f"{label}: schedule time formatting mismatch\n"
                             f"stdout:\n{result.stdout}")
    print(f"{label}: {expected}")


def run_clock_change_case(simulator, root, shim):
    rockbox = root / ".rockbox"
    rockbox.mkdir(parents=True)
    (rockbox / "config.cfg").write_text(
        "brightness: 80\nnight brightness: 20\n"
        "backlight day start: 360\nbacklight night start: 1320\n",
        encoding="utf-8",
    )
    initial = calendar.timegm(datetime(2026, 12, 8, 12, 0).timetuple())
    night = calendar.timegm(datetime(2026, 12, 8, 22, 0).timetuple())
    gdb_script = root / "clock-change.gdb"
    gdb_script.write_text(
        "\n".join((
            "set pagination off",
            "set confirm off",
            "set env SDL_VIDEODRIVER dummy",
            "set env SDL_AUDIODRIVER dummy",
            "set env TZ UTC",
            f"set env LD_PRELOAD {shim}",
            f"set env ROCKBOX_TEST_TIME {initial}",
            "set env ROCKBOX_TEST_ADVANCE_AFTER 3",
            f"set env ROCKBOX_TEST_ADVANCE_TO {night}",
            "handle SIGUSR1 nostop noprint pass",
            "handle SIGUSR2 nostop noprint pass",
            "break backlight_apply_brightness",
            "commands",
            "silent",
            "if val == 20",
            'printf "CLOCK_CHANGE_BRIGHTNESS=%d\\n", val',
            "quit",
            "end",
            "continue",
            "end",
            f"run --root {root} --nobackground",
        )) + "\n", encoding="utf-8"
    )
    command = ["gdb", "-q", "-batch", "-x", str(gdb_script), str(simulator)]
    result = subprocess.run(command, cwd=root, text=True, capture_output=True,
                            timeout=30, check=True)
    expected = "CLOCK_CHANGE_BRIGHTNESS=20\n"
    if expected not in result.stdout:
        raise AssertionError("manual clock change did not select night brightness\n"
                             f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    print("manual clock change: 20")


def run_settings_persistence_case(simulator, root, shim):
    rockbox = root / ".rockbox"
    rockbox.mkdir(parents=True)
    (rockbox / "config.cfg").write_text(
        "brightness: 80\nnight brightness: 20\n", encoding="utf-8"
    )
    midday = calendar.timegm(datetime(2026, 12, 8, 12, 0).timetuple())
    save_script = root / "save-settings.gdb"
    save_script.write_text("\n".join((
        "set pagination off", "set confirm off",
        "set env SDL_VIDEODRIVER dummy", "set env SDL_AUDIODRIVER dummy",
        "set env TZ UTC", f"set env LD_PRELOAD {shim}",
        f"set env ROCKBOX_TEST_TIME {midday}",
        "handle SIGUSR1 nostop noprint pass",
        "handle SIGUSR2 nostop noprint pass",
        "break backlight_update_scheduled_brightness",
        f"run --root {root} --nobackground", "disable 1",
        "set global_settings.backlight_day_start=485",
        "set global_settings.backlight_night_start=1379",
        "break settings_write_config", "call settings_save()", "continue",
        "finish", "quit",
    )) + "\n", encoding="utf-8")
    subprocess.run(["gdb", "-q", "-batch", "-x", str(save_script),
                    str(simulator)], cwd=root, text=True, capture_output=True,
                   timeout=30, check=True)
    pending_config = rockbox / "config.cfg.new"
    saved = pending_config.read_text(encoding="utf-8")
    if "backlight day start: 485" not in saved or \
            "backlight night start: 1379" not in saved:
        raise AssertionError(f"settings_save did not persist schedule values:\n{saved}")

    # Reboot the simulator to load the saved settings and verify their effect.
    run_case(simulator, root, shim, "persisted custom schedule",
             datetime(2026, 12, 8, 8, 4), 485, 1379, 20, 20,
             write_config=False)

    reset_script = root / "reset-settings.gdb"
    reset_script.write_text("\n".join((
        "set pagination off", "set confirm off",
        "set env SDL_VIDEODRIVER dummy", "set env SDL_AUDIODRIVER dummy",
        "set env TZ UTC", f"set env LD_PRELOAD {shim}",
        f"set env ROCKBOX_TEST_TIME {midday}",
        "handle SIGUSR1 nostop noprint pass",
        "handle SIGUSR2 nostop noprint pass",
        "break backlight_update_scheduled_brightness",
        f"run --root {root} --nobackground", "disable 1",
        'set $day = (struct settings_list *) find_setting_by_cfgname("backlight day start")',
        'set $night = (struct settings_list *) find_setting_by_cfgname("backlight night start")',
        "call reset_setting($day, $day->setting)",
        "call reset_setting($night, $night->setting)",
        "call settings_apply(0)", "break settings_write_config",
        "call settings_save()", "continue", "finish", "quit",
    )) + "\n", encoding="utf-8")
    subprocess.run(["gdb", "-q", "-batch", "-x", str(reset_script),
                    str(simulator)], cwd=root, text=True, capture_output=True,
                   timeout=30, check=True)
    saved = pending_config.read_text(encoding="utf-8")
    if "backlight day start:" in saved or "backlight night start:" in saved:
        raise AssertionError(f"reset did not restore default schedule values:\n{saved}")

    # Reboot again with the reset config: 22:30 should be night by default.
    run_case(simulator, root, shim, "reset schedule defaults",
             datetime(2026, 12, 8, 22, 30), None, None, 20, 20,
             write_config=False)


def run_initial_preview_case(simulator, root, shim):
    midday = calendar.timegm(datetime(2026, 12, 8, 12, 0).timetuple())
    night = calendar.timegm(datetime(2026, 12, 8, 22, 0).timetuple())
    cases = (
        ("Day", "brightness", 20, 80),
        ("Night", "night_brightness", 20, 20),
        ("Same as Day", "night_brightness", 0, 80),
    )
    for label, setting, night_brightness, expected in cases:
        case_root = root / label.lower().replace(" ", "-")
        rockbox = case_root / ".rockbox"
        rockbox.mkdir(parents=True)
        (rockbox / "config.cfg").write_text(
            f"brightness: 80\nnight brightness: {night_brightness}\n"
            "backlight day start: 360\nbacklight night start: 1320\n",
            encoding="utf-8",
        )
        script = case_root / "initial-preview.gdb"
        script.write_text("\n".join((
            "set pagination off", "set confirm off",
            "set env SDL_VIDEODRIVER dummy", "set env SDL_AUDIODRIVER dummy",
            "set env TZ UTC", f"set env LD_PRELOAD {shim}",
            f"set env ROCKBOX_TEST_TIME {midday}",
            "set env ROCKBOX_TEST_ADVANCE_AFTER 3",
            f"set env ROCKBOX_TEST_ADVANCE_TO {night}",
            "handle SIGUSR1 nostop noprint pass",
            "handle SIGUSR2 nostop noprint pass",
            "set $stage = 0",
            "break backlight_update_scheduled_brightness",
            "commands", "silent",
            "if $stage == 0",
            "  set $stage = 1",
            f"  call settings_backlight_preview_begin(find_setting(&global_settings.{setting}))",
            "end",
            "set $now = get_time()",
            "if $stage > 0 && $now->tm_hour >= 22",
            '  printf "initial preview callback was not applied\\n"',
            "  quit 1",
            "end",
            "continue", "end",
            "break backlight_hw_brightness",
            "commands", "silent",
            "if backlight_preview_count > 0",
            f"  if val != {expected}",
            '    printf "INITIAL_PREVIEW_WRONG=%d\\n", val',
            "    quit 1",
            "  end",
            '  printf "INITIAL_PREVIEW=%d\\n", val',
            "  quit",
            "end",
            "continue", "end",
            f"run --root {case_root} --nobackground",
        )) + "\n", encoding="utf-8")
        result = subprocess.run(["gdb", "-q", "-batch", "-x", str(script),
                                 str(simulator)], cwd=case_root, text=True,
                                capture_output=True, timeout=30)
        if result.returncode:
            raise AssertionError(f"{label} initial preview check failed\n"
                                 f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
        actual = f"INITIAL_PREVIEW={expected}\n"
        if actual not in result.stdout:
            raise AssertionError(f"{label}: expected {expected}\n"
                                 f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
        print(f"{label} initial preview: {expected}")


def run_preview_override_case(simulator, root, shim):
    rockbox = root / ".rockbox"
    rockbox.mkdir(parents=True)
    (rockbox / "config.cfg").write_text(
        "brightness: 60\nnight brightness: 20\n"
        "backlight day start: 360\nbacklight night start: 1320\n",
        encoding="utf-8",
    )
    midday = calendar.timegm(datetime(2026, 12, 8, 12, 0).timetuple())
    night = calendar.timegm(datetime(2026, 12, 8, 22, 0).timetuple())
    script = root / "preview-override.gdb"
    script.write_text("\n".join((
        "set pagination off", "set confirm off",
        "set env SDL_VIDEODRIVER dummy", "set env SDL_AUDIODRIVER dummy",
        "set env TZ UTC", f"set env LD_PRELOAD {shim}",
        f"set env ROCKBOX_TEST_TIME {midday}",
        "set env ROCKBOX_TEST_ADVANCE_AFTER 3",
        f"set env ROCKBOX_TEST_ADVANCE_TO {night}",
        "handle SIGUSR1 nostop noprint pass",
        "handle SIGUSR2 nostop noprint pass",
        "set $stage = 0",
        "break backlight_update_scheduled_brightness",
        "commands", "silent",
        "if $stage == 0",
        "  set $stage = 1",
        "  call settings_backlight_preview_begin(find_setting(&global_settings.brightness))",
        "  continue",
        "end",
        "set $now = get_time()",
        "if $stage == 1 && backlight_preview_count > 0 && $now->tm_hour >= 22",
        "  if backlight_brightness != 60",
        '    printf "preview failed to hold selected brightness\\n"',
        "    quit 1",
        "  end",
        '  printf "PREVIEW_PROTECTED=%d\\n", backlight_brightness',
        "  call backlight_day_night_plugin_override(1)",
        "  call settings_backlight_preview_end()",
        "  set $stage = 2",
        "  continue",
        "end",
        "if $stage == 2 && backlight_plugin_override",
        "  if backlight_brightness != 60",
        '    printf "plugin override failed to hold selected brightness\\n"',
        "    quit 1",
        "  end",
        '  printf "PLUGIN_OVERRIDE_PROTECTED=%d\\n", backlight_brightness',
        "  call backlight_day_night_plugin_override(0)",
        "  set $stage = 3",
        "  continue",
        "end",
        "if $stage == 3 && !backlight_plugin_override && "
        "backlight_preview_count == 0 && backlight_brightness == 20",
        '  printf "SCHEDULE_RESTORED=%d\\n", backlight_brightness',
        "  quit",
        "end",
        "continue", "end",
        f"run --root {root} --nobackground",
    )) + "\n", encoding="utf-8")
    result = subprocess.run(["gdb", "-q", "-batch", "-x", str(script),
                             str(simulator)], cwd=root, text=True,
                            capture_output=True, timeout=30)
    if result.returncode:
        raise AssertionError(f"preview/override simulator check failed\n"
                             f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    for expected in ("PREVIEW_PROTECTED=60\n",
                     "PLUGIN_OVERRIDE_PROTECTED=60\n",
                     "SCHEDULE_RESTORED=20\n"):
        if expected not in result.stdout:
            raise AssertionError(f"missing {expected.strip()}\n"
                                 f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    print("preview and plugin overrides retain preview brightness until released")


def run_inactive_backlight_case(simulator, root, shim):
    rockbox = root / ".rockbox"
    rockbox.mkdir(parents=True)
    (rockbox / "config.cfg").write_text(
        "brightness: 80\nnight brightness: 20\n"
        "backlight timeout: 5\n"
        "backlight day start: 360\nbacklight night start: 1320\n",
        encoding="utf-8",
    )
    day_end = calendar.timegm(datetime(2026, 12, 8, 21, 59, 57).timetuple())
    night = calendar.timegm(datetime(2026, 12, 8, 22, 0).timetuple())
    script = root / "inactive-backlight.gdb"
    script.write_text("\n".join((
        "set pagination off", "set confirm off",
        "set env SDL_VIDEODRIVER dummy", "set env SDL_AUDIODRIVER dummy",
        "set env TZ UTC", f"set env LD_PRELOAD {shim}",
        f"set env ROCKBOX_TEST_TIME {day_end}",
        "set env ROCKBOX_TEST_ADVANCE_AFTER 3",
        f"set env ROCKBOX_TEST_ADVANCE_TO {night}",
        "handle SIGUSR1 nostop noprint pass",
        "handle SIGUSR2 nostop noprint pass",
        "set $off_requested = 0",
        "break backlight_check_scheduled_brightness",
        "commands", "silent",
        "if $off_requested == 0",
        "  set $off_requested = 1",
        "  call backlight_off()",
        "  continue",
        "end",
        "set $now = get_time()",
        "if $now->tm_hour == 22",
        "  if is_backlight_on(0)",
        '    printf "scheduled update woke an inactive backlight\\n"',
        "    quit 1",
        "  end",
        '  printf "INACTIVE_BACKLIGHT_REMAINS_OFF\\n"',
        "  quit",
        "end",
        "continue", "end",
        f"run --root {root} --nobackground",
    )) + "\n", encoding="utf-8")
    result = subprocess.run(["gdb", "-q", "-batch", "-x", str(script),
                             str(simulator)], cwd=root, text=True,
                            capture_output=True, timeout=30)
    if result.returncode:
        raise AssertionError(f"inactive backlight simulator check failed\n"
                             f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    if "INACTIVE_BACKLIGHT_REMAINS_OFF\n" not in result.stdout:
        raise AssertionError("inactive backlight state was not verified\n"
                             f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
    print("scheduled transition leaves inactive backlight off")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator", type=Path, help="debug ipodmini2g rockboxui")
    args = parser.parse_args()
    simulator = args.simulator.resolve(strict=True)
    cases = [
        ("legacy config 05:59", datetime(2026, 12, 8, 5, 59), None, None, 20, 20),
        ("legacy config 06:00", datetime(2026, 12, 8, 6, 0), None, None, 20, 80),
        ("legacy config 21:59", datetime(2026, 12, 8, 21, 59), None, None, 20, 80),
        ("legacy config 22:00", datetime(2026, 12, 8, 22, 0), None, None, 20, 20),
        ("overnight 23:59", datetime(2026, 12, 8, 23, 59), 1320, 360, 20, 80),
        ("overnight 00:00", datetime(2026, 12, 8, 0, 0), 1320, 360, 20, 80),
        ("overnight 05:59", datetime(2026, 12, 8, 5, 59), 1320, 360, 20, 80),
        ("overnight 06:00", datetime(2026, 12, 8, 6, 0), 1320, 360, 20, 20),
        ("day starts at midnight", datetime(2026, 12, 8, 0, 0), 0, 360, 20, 80),
        ("day ends at midnight", datetime(2026, 12, 8, 23, 59), 360, 0, 20, 80),
        ("night starts at midnight", datetime(2026, 12, 8, 0, 0), 360, 0, 20, 20),
        ("night ends at midnight", datetime(2026, 12, 8, 23, 59), 0, 360, 20, 20),
        ("equal starts", datetime(2026, 12, 8, 23, 59), 360, 360, 20, 80),
        ("equal starts at midnight", datetime(2026, 12, 8, 0, 0), 360, 360, 20, 80),
        ("equal midnight starts", datetime(2026, 12, 8, 0, 0), 0, 0, 20, 80),
        ("one-minute day", datetime(2026, 12, 8, 6, 0), 360, 361, 20, 80),
        ("after one-minute day", datetime(2026, 12, 8, 6, 1), 360, 361, 20, 20),
        ("one-minute day at 23:59", datetime(2026, 12, 8, 23, 59), 1439, 1438, 20, 80),
        ("before one-minute day at 23:59", datetime(2026, 12, 8, 23, 58), 1439, 1438, 20, 20),
        ("one-minute night", datetime(2026, 12, 8, 6, 0), 361, 360, 20, 20),
        ("after one-minute night", datetime(2026, 12, 8, 6, 1), 361, 360, 20, 80),
        ("one-minute night at 23:58", datetime(2026, 12, 8, 23, 58), 1439, 1438, 20, 20),
        ("after one-minute night at 23:58", datetime(2026, 12, 8, 23, 59), 1439, 1438, 20, 80),
        ("same as day", datetime(2026, 12, 8, 23, 0), 360, 1320, 0, 80),
        ("invalid clock", datetime(1970, 1, 1, 22, 0), 360, 1320, 20, 80),
    ]
    with tempfile.TemporaryDirectory(prefix="rockbox-brightness-") as temp:
        root = Path(temp)
        source = root / "clock.c"
        shim = root / "clock.so"
        source.write_text(CLOCK_SHIM, encoding="utf-8")
        subprocess.run([os.environ.get("CC", "cc"), "-D_POSIX_C_SOURCE=200809L",
                        "-shared", "-fPIC", "-o", str(shim), str(source)],
                       check=True)
        for index, (label, date, day_start, night_start, night, expected) in enumerate(cases):
            run_case(simulator, root / str(index), shim, label, date,
                     day_start, night_start, night, expected)
        run_clock_change_case(simulator, root / "clock-change", shim)
        run_settings_persistence_case(simulator, root / "settings", shim)
        run_initial_preview_case(simulator, root / "initial-preview", shim)
        run_preview_override_case(simulator, root / "preview-override", shim)
        run_inactive_backlight_case(simulator, root / "inactive", shim)


if __name__ == "__main__":
    main()
