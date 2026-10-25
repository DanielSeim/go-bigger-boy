# Local release candidate 0.36.5

This candidate uses the existing numeric `VERSION` scheme. GitHub's latest
published release was v0.36.1 when preparation began; local and remote tags reach
v0.36.4. No published tag is moved or reused. The initial release label was local RC1;
application metadata stays 0.36.5 for CMake, Android and Windows resources.

The follow-up [RC2 qualification audit](release-qualification-0.36.5.md) records
the Ubuntu 24.04 rebuild, native MSVC execution, actual gate definitions and
published-release comparisons. It supersedes RC1 portability/Windows-execution
limitations without erasing the original reports.

The latest [RC3 release-regression audit](release-regressions-0.36.5.md) restores
the seven published-relative SGB/audio regressions without changing CGB timing.
It records the remaining LCDC blocker, rebuilt packages and current validation.
RC1 and RC2 reports remain historical evidence, not qualification for new code.

## Scope and parked work

Includes previously committed GDMA/HDMA, LY153, SVBK, STAT/VBlank and hardware
HALT/TIMA corrections (`83a61da` / `c1d2e70`), FF55 cancellation correction
`57746ab`, and the reproducible hardware checkpoint `c5a6204`. The production
change from the investigation's starting state is only FF55 status latching;
no experimental DMA schedule is included. User-facing notes are the complete
0.36.5 entry in `CHANGELOG.md` and are extracted with the normal release script.

[Resume the parked investigation](cgb-io-stack-continuation.md). Six pre-existing
research paths remain uncommitted and are also preserved in a durable archival
patch. Candidate builds export the committed source into an isolated ignored
directory, so unrelated dirty research cannot enter binaries or validation.

## Frontend fixes found by candidate testing

Owned black-box GUI tests exposed ordinary ROM reset loading battery RAM before
publishing the running cartridge's changes. Desktop replacement now flushes first;
save failure retains the running core. Actual AppImage execution also confirmed
settings writes failing inside the read-only mount. AppImages now use the existing
per-user preference directory; ordinary portable installs retain their path.
Neither correction changes emulation timing or save-state format.

`tests/desktop_release_smoke.py` requires XTest/xdotool and an EWMH window manager
(for example Openbox) for its strict fullscreen geometry assertion. Unmanaged
Xvfb failures are retained, not reclassified as passes. It drives the actual executable with generated
battery-backed ROMs and XTest input. It verifies pause by guest cycle counts,
input by guest RAM, state restoration, reset, battery persistence across restarts,
palette persistence, fullscreen geometry and ROM switching. The existing bounded
frontend mode supplies normal clean shutdown and audio initialization evidence.
Xvfb/dummy audio do not qualify physical audio, gamepads, real desktop quit dialogs
or device-specific behavior. Original red GUI logs/states and the initial AppImage
are retained privately under the candidate output root.

## Artifacts and validation record

Local output root: `build-release-candidate-0.36.5/`.
`artifacts/` holds only runnable release artifacts; `SHA256SUMS`,
`release-notes.md`, `INSTALL.md`, `KNOWN-LIMITATIONS.md` and `validation.json`
identify the exact source SHA, toolchain, build configuration, input identities,
remaining failures, smoke-test scope and package hashes. Generated source snapshots,
private validation inputs and experiments are outside the artifact directory.
The report is written after execution; this document does not predeclare passes.

Linux x86-64 SDL is buildable here with SDL 3.4.2. Package using the existing
`cmake --install` AppDir and `scripts/build-appimage.sh`. Test the resulting
AppImage, including extraction and launch, not just `gbb` in the build tree.
Windows/macOS, signed Android and Web require their normal platform toolchains,
signing/device/browser qualification. Do not advertise any artifact absent from
`artifacts/` as built or tested. No signing credentials are read or exported.

## Honest gates and limitations

Keep the full native and sanitizer reports, including strict physical-contract
failures and all seven historical SGB/audio failures. Distinguish tool/network
failures from functional regressions. Do not skip or relabel assertions, refresh
approved ROM baselines, raise timeouts to mask failures, or change CI gating.

The unchanged Desktop workflow requires normal contract success, and
`release.yml` requires the serialized private ROM validation, successful exact-SHA
Desktop/Android/Web workflows and the complete cross-platform asset preflight.
There is no documented known-failure exception. A runnable local artifact with
known failures is **not cleared for publication**. A failing required gate remains
a blocker; pausing timing research does not change that contract.

Save-state format v49 loads supported legacy versions with established conservative
HALT restoration. A legacy format cannot reconstruct recognition-phase or DMA
history it never stored. Do not promise exact replay at those boundaries. Older
GBB releases are not expected to read v49 states. Back up battery saves/states
before testing a candidate; no automatic conversion of the user's originals is
part of this preparation.

## Publication remains a separate authorized action

After blockers are resolved, push the reviewed exact candidate SHA, monitor its
normal workflows, and run the existing release preflight for that SHA. Verify
VERSION/changelog/tag agreement. Only then create and push a new v0.36.5 tag on
the validated commit; existing tag-triggered workflows handle Windows signing,
Android/Play, Web ZIP and release publication. Preserve private transaction locks
and strict baseline checks. Do not run any push, remote tag, dispatch, upload,
deployment or publication command as part of local candidate preparation.
