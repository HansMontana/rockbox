# Rockbox for iPod mini 2G

This is a personal, enthusiast-maintained fork of [Rockbox](https://www.rockbox.org/), an open-source firmware for digital audio players. It focuses on the iPod mini (2nd generation) while keeping changes to upstream Rockbox focused where practical.

This is not an official Rockbox distribution.

**Development disclosure:** This project is developed with AI-assisted tools, including [OpenCode](https://github.com/anomalyco/opencode) and [GitHub Copilot](https://github.com/features/copilot). The human project author remains responsible for the project’s direction, review, and published changes.

**Translation note:** Language strings added by this fork are machine/LLM-translated and may sound unnatural or out of place. English is the reference text; corrections are welcome.

## Fork-specific changes

- **Adjustable backlight brightness:** adds a 1–100 brightness setting for the iPod mini 2G, using Rockbox's software PWM backlight fading.
- **Scheduled day/night brightness:** adds Day Brightness and Night Brightness settings with configurable Start of Day and Start of Night times (default 06:00 and 22:00). The day period runs from Start of Day up to Start of Night, including schedules that cross midnight. Equal start times use day brightness all day. Night brightness defaults to **Same as Day** for existing configurations and can be set independently. If the clock is invalid, day brightness is used.
- **Tagcache update marker:** external tools can [request a database update](tagcache-marker.md) by creating `/.rockbox/tagcache_update.pending`.
- **Firmware identification:** default fork version generation includes `-hans-` in the version string. A build that explicitly sets `VERSION` can override it.

## Building

Install the prerequisites and ARM cross-compiler described in the [Rockbox build documentation](https://www.rockbox.org/wiki/DevelopmentGuide). This target uses the `arm-elf-eabi` toolchain; the helper in this checkout builds it with GCC 9.5.0 using `./tools/rockboxdev.sh --target=a`. Then configure an out-of-tree build for `ipodmini2g`:

```sh
git clone https://github.com/HansMontana/rockbox-ipod-mini-2g.git
cd rockbox-ipod-mini-2g
./tools/rockboxdev.sh --target=a
mkdir build-ipodmini2g
cd build-ipodmini2g
../tools/configure --target=ipodmini2g
make
make zip
```

The resulting `rockbox.zip` can be installed using the usual Rockbox installation procedure. See the [upstream manual](https://www.rockbox.org/manual.shtml) for device installation guidance.

### Custom startup splash

For `ipodmini2g` firmware and simulator builds, an optional BMP can replace the startup Rockbox logo. From the out-of-tree build directory, run:

```sh
make CUSTOM_SPLASH="/path/to/custom splash.bmp"
make zip CUSTOM_SPLASH="/path/to/custom splash.bmp"
```

The option is rejected for other targets and bootloader builds.

The input must be an uncompressed BMP supported by `bmp2rb`, with dimensions exactly **138×46** pixels. Common 1-, 4-, 8-, 16-, 24-, and 32-bit BMPs are supported; the input does not need to be 2-bit. The existing converter maps it to the iPod mini 2G's native four-level grayscale format. Images are not resized or cropped.

Supply `CUSTOM_SPLASH` on each build invocation that should use the custom image. Omitting it, or setting it to an empty value, restores the original Rockbox splash on the next build. The image is embedded in the resulting firmware binary, so keeping its source outside this repository does not prevent it from being included in firmware you distribute.

To hide the firmware version text on the startup splash, independently of whether a custom image is used, pass `HIDE_BOOT_VERSION=1`. This option is supported on `ipodmini2g` firmware and simulator builds:

```sh
make HIDE_BOOT_VERSION=1
make zip CUSTOM_SPLASH="/path/to/custom splash.bmp" HIDE_BOOT_VERSION=1
```

The version remains visible by default. Omit the option or set it to `0` to show it again on the next build. This only hides text on the startup splash; Rockbox Info and firmware version metadata are unchanged.
`HIDE_BOOT_VERSION` is accepted only for iPod mini 2G firmware and simulator builds; it is rejected for other targets and bootloader builds.

For fork release naming, artifact checks, and rollback, see [Releasing](releasing.md).

## Monthly upstream integration

The monthly integration workflow uses `GITHUB_TOKEN` to create or update an upstream PR. A repository administrator must enable **Allow GitHub Actions to create and approve pull requests** under **Settings → Actions → General → Workflow permissions**. An organization or enterprise policy may prevent changing this setting. See [GitHub's Actions settings documentation](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository#preventing-github-actions-from-creating-or-approving-pull-requests).

If PR creation failed because this setting was disabled, enable it and rerun **Monthly upstream integration** from the Actions tab. The prepared branch is reused; review the resulting PR and its CI before merging.

## Upstream and licensing

- [Rockbox website](https://www.rockbox.org/)
- [Rockbox source repository](https://github.com/Rockbox/rockbox)
- [Rockbox documentation](https://www.rockbox.org/wiki/)
- [License text in this repository](../docs/COPYING) and licensing notices in individual components

Rockbox and its components retain their respective upstream copyrights, attributions, and licenses. This fork does not introduce a new license.
