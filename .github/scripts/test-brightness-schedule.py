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
time_t time(time_t *result)
{
    time_t value = (time_t)strtoll(getenv("ROCKBOX_TEST_TIME"), NULL, 10);
    if (result != NULL)
        *result = value;
    return value;
}
'''


def run_case(simulator, root, shim, label, date, night, expected):
    rockbox = root / ".rockbox"
    rockbox.mkdir(parents=True)
    (rockbox / "config.cfg").write_text(
        f"brightness: 80\nnight brightness: {night}\n", encoding="utf-8"
    )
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
    print(f"{label}: {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator", type=Path, help="debug ipodmini2g rockboxui")
    args = parser.parse_args()
    simulator = args.simulator.resolve(strict=True)
    cases = [
        ("05:59", datetime(2026, 12, 8, 5, 59), 20, 20),
        ("06:00", datetime(2026, 12, 8, 6, 0), 20, 80),
        ("21:59", datetime(2026, 12, 8, 21, 59), 20, 80),
        ("22:00", datetime(2026, 12, 8, 22, 0), 20, 20),
        ("same as day", datetime(2026, 12, 8, 22, 0), 0, 80),
        ("invalid clock", datetime(1970, 1, 1, 22, 0), 20, 80),
    ]
    with tempfile.TemporaryDirectory(prefix="rockbox-brightness-") as temp:
        root = Path(temp)
        source = root / "clock.c"
        shim = root / "clock.so"
        source.write_text(CLOCK_SHIM, encoding="utf-8")
        subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC",
                        "-o", str(shim), str(source)], check=True)
        for index, (label, date, night, expected) in enumerate(cases):
            run_case(simulator, root / str(index), shim, label, date, night, expected)


if __name__ == "__main__":
    main()
