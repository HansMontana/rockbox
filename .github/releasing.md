# Releasing

Fork releases use date-based tags such as `hans-2026.12.08`. If more than one
release is made on the same day, use `hans-2026.12.08.2` for the second and
increment the final number for subsequent releases. These tags identify fork
releases; they do not replace upstream Rockbox tags.

The firmware's default version remains `<commit>[M]-hans-YYMMDD`. The `M`
indicates tracked modifications when the version was generated. The release tag
and device-visible version need not be identical: record the full commit hash
alongside the release. Explicitly setting `VERSION` overrides the default.

## Prepare artifacts

1. Select the intended commit and review `git status --short`, including
   untracked files. Use a clean checkout and record `git rev-parse HEAD`.
   Review the relevant changes and complete appropriate tests before release.
2. Use the documented ARM `arm-elf-eabi` toolchain and record its version.
   Configure a fresh out-of-tree `ipodmini2g` build as described in the
   [README](README.md), then run `make` and `make zip`.
3. Check `rockbox-info.txt` for the expected target, firmware version, and
   toolchain. Check that `rockbox.ipod` and `rockbox.zip` are present, that the
   ZIP passes `unzip -t rockbox.zip`, and that its `.rockbox/rockbox.ipod`
   matches the standalone binary. For example, from the build directory:

   ```sh
   unzip -p rockbox.zip .rockbox/rockbox.ipod | cmp - rockbox.ipod
   sha256sum rockbox.ipod rockbox.zip rockbox-info.txt > SHA256SUMS
   sha256sum -c SHA256SUMS
   ```

4. Record the full commit, toolchain, and checks actually performed in the
   release notes. Distinguish a build from simulator and physical-device tests.
   Create the chosen tag at that commit and publish the artifacts and checksum
   file only when the release is intended.

The checksum lets recipients check artifact integrity; it does not prove that
the firmware works on a device. These steps provide traceability and a
repeatable procedure, not a guarantee of bit-for-bit reproducible builds.

## Installation and rollback

Before installation, back up the device's existing `.rockbox` directory and
verify the backup. Install the release ZIP using the usual Rockbox procedure,
preserving user data; safely eject the device before rebooting. See the
[upstream manual](https://www.rockbox.org/manual.shtml) for installation
guidance. To roll back, restore the saved `.rockbox` directory while the device
is mounted, then safely eject and reboot. Keep the backup until the new build
has been checked on the device.
