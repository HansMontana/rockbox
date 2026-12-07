# AGENTS.md

## Purpose

Durable guidance for agents working in this Rockbox fork. Repository contents,
the current Git state, and upstream Rockbox conventions take precedence over
stale assumptions. Keep this file focused on project constraints, not session
notes or a temporary roadmap.

## Project

This is an enthusiast-maintained personal fork of Rockbox, currently focused
on the iPod mini (2nd generation), configured as `ipodmini2g`. It remains a
Rockbox fork, not a separate firmware distribution. Keep fork-specific changes
focused and compatible with upstream where practical.

## Upstream preservation

- Preserve existing copyright notices, attribution, licensing, and upstream
  contribution guidance.
- Do not add a license or alter upstream licensing terms.
- Avoid changing upstream-only documentation or unrelated files as part of a
  fork-specific task. Put GitHub-facing fork documentation under `.github/`
  where appropriate.
- Before restoring or replacing an upstream file, compare it with the current
  `upstream/master`; do not assume a remembered version is current.

## Firmware changes

- Inspect the target configuration, implementation, and call sites before
  changing target-specific or shared firmware code.
- Shared code can affect many players. Check conditional compilation and
  representative affected targets, not only the iPod mini 2G.
- Account for embedded constraints such as memory, timing, power use,
  concurrency, storage behavior, and hardware differences where relevant.
- Do not claim hardware behavior is verified unless it has actually been
  tested on hardware. Distinguish a successful compile from simulator and
  device testing.
- Prefer small, understandable changes over speculative abstractions or
  unrelated cleanup.

## Build and verification

- Follow the existing out-of-tree build workflow: create a build directory,
  run `../tools/configure`, select the appropriate player (usually
  `ipodmini2g` for this fork), then run `make` and, when needed, `make zip`.
- Use existing Rockbox tests and checks when relevant. For firmware changes,
  build the affected target and consider other affected targets or simulators
  when shared code is involved.
- Documentation-only changes should receive documentation-appropriate checks,
  including link and claim review and `git diff --check`; do not imply that a
  firmware build was run if it was not.
- Report the checks actually run and any important verification limits.

## Documentation and claims

- Verify feature descriptions against the implementation in the current
  checkout. Describe failure, retry, and recovery behavior narrowly and
  accurately.
- Keep fork-specific presentation distinct from upstream documentation when
  that avoids unnecessary divergence.
- Disclose AI assistance transparently when documenting the development
  process, without pinning the disclosure to a model version that may change.

## Git workflow

- Inspect `git status`, relevant diffs, and recent history before changing or
  committing files. Preserve unrelated user changes.
- Keep commits coherent and limited to the requested work. Do not commit or
  push unless explicitly authorized.
- Commits are SSH-signed. Do not disable signing to bypass a signing failure;
  diagnose the configured signer and retry when it is available.
- Do not rewrite pushed history or force-push without explicit authorization.
- Be especially careful with operations that can delete device data, discard
  local work, or rewrite Git history.

## Communication

State results and limitations plainly. Keep routine updates concise, and do
not claim builds, hardware tests, releases, or other verification that was
not performed.
