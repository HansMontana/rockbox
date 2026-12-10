# Releasing

Fork releases use date-based tags such as `hans-2026.12.08`. The firmware
workflow assigns the first tag for a UTC date automatically; subsequent
releases on that date use `.2`, `.3`, and so on. These tags identify fork
releases; they do not replace upstream Rockbox tags.

Ordinary builds retain the default firmware version `<commit>[M]-hans-YYMMDD`.
The `M` indicates tracked modifications when the version was generated. Release
builds set `VERSION` to the automatically assigned tag, so the device-visible
version matches the GitHub Release tag. The full source commit is recorded in
the draft release notes.

## Prepare a draft release

1. Review the intended source commit and its CI results. In GitHub Actions, run
   **iPod mini 2G firmware** using the branch or ref to release and select
   **Create draft release**. Do not enter a version; the workflow assigns the
   next date-based tag using the UTC date.
2. The workflow builds the firmware with that tag as its device-visible
   version, runs the simulator regression checks, verifies the ZIP and embedded
   firmware binary, and generates `SHA256SUMS`. It creates no tag or draft if a
   required check fails.
3. After successful checks, the workflow creates an annotated tag at the exact
   source commit and a draft GitHub Release containing `rockbox.ipod`,
   `rockbox.zip`, `rockbox-info.txt`, and `SHA256SUMS`. Review the generated
   notes and add any physical-device test results before publishing.

If the run fails after creating the tag, rerun that same workflow run so it
reuses its assigned tag. The workflow updates only a draft created by that run;
it will not move a tag or modify a published release.

The checksum lets recipients check artifact integrity; it does not prove that
the firmware works on a device. These steps provide traceability and a
repeatable procedure, not a guarantee of bit-for-bit reproducible builds.

## Run simulator checks locally

Build an `ipodmini2g` simulator (`--type=s`) and database tool (`--type=d`) in
separate out-of-tree directories. On Linux, with Python 3, GDB, a C compiler,
and SDL2 (including its dummy video and audio drivers), run from the repository
root, substituting the actual build directory names:

```sh
python3 .github/scripts/test-tagcache-marker.py \
  build-database/database.ipodmini2g build-simulator/rockboxui
python3 .github/scripts/test-brightness-schedule.py build-simulator/rockboxui
```

The brightness check needs a simulator built with debug symbols and permission
to run it under GDB. It uses a temporary clock shim in the simulator process;
it does not set the host clock. These checks do not replace physical-device
testing of PWM timing, USB behavior, or power-loss recovery.

## Installation and rollback

Before installation, back up the device's existing `.rockbox` directory and
verify the backup. Install the release ZIP using the usual Rockbox procedure,
preserving user data; safely eject the device before rebooting. See the
[upstream manual](https://www.rockbox.org/manual.shtml) for installation
guidance. To roll back, restore the saved `.rockbox` directory while the device
is mounted, then safely eject and reboot. Keep the backup until the new build
has been checked on the device.
