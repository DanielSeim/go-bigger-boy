# Release qualification: 0.36.5 local RC2

The subsequent [release-regression investigation](release-regressions-0.36.5.md)
records fresh endpoint reproduction, adjacent historical brackets and the narrow
SGB cold-state correction. This RC2 report remains historical evidence.

This is local preparation, **not publication approval**. The parked
[CGB IO-stack investigation](cgb-io-stack-continuation.md) and all its evidence
remain intact. No CPU/PPU/timer/DMA scheduling, hardware expectation, private
baseline, save-state version or workflow was changed during qualification.

Starting source: `990626e830809828593ff8d4c4bf0e97032647d2` (RC1).
`9e0bb36` adds MSVC runtime deployment and a native Windows smoke driver.
The final exact source SHA, tool identities, archive hashes, test inventory,
raw results and environment limitations live in
`build-release-qualification-0.36.5/validation.json` and `VALIDATION.md`.
Do not confuse these with the retained RC1 reports under
`build-release-candidate-0.36.5/`.

## Requirements and their sources

The publisher checks successful **whole** Desktop, Android and Web workflows
for the exact tag/SHA, its private validation dependency and asset preflight.
A test's existence alone does not make it a publication requirement. The
following table follows actual workflow selections and the release checklist.
Historical success means the recorded released workflow, not a fresh run of
all its jobs on today's host.

| Requirement | Definition | RC2 result / class | Last published v0.36.1 | Concrete action |
|---|---|---|---|---|
| VERSION, changelog, source and tag agree | `VERSION`, `release.yml` changelog extraction/tag checks, `release-checklist.md` | Local 0.36.5 metadata; no tag created | Published v0.36.1 at `05d98e17911653fbb9d94877963fe1ff69952e40` | Tag only a fully validated final SHA after separate authorization |
| Native Desktop contracts on Linux, Windows, macOS | `desktop-builds.yml` job `build`: CTest excludes only `sgb-firmware-extended`; Windows/macOS also exclude serial-link contract | Local broad audit plus the eight required performance/visual cases omitted from the RC1 selection; physical groups fail; official exact-SHA matrix not run | Desktop run 38068871082 succeeded, including all four platform jobs | Resolve actual mandatory failures, then run normal exact-SHA matrix |
| Two strict physical IO-stack groups | `CMakeLists.txt` `io_physical_model` loop; above Desktop/ASan selections | FAIL on both C/E profiles; default labels `accuracy;hardware-derived` are not excluded | Absent from release source/inventory; introduced by `c5a6204` | Their unresolved assertions conflict with deferring arbitration research; no waiver/exclusion introduced |
| Public accuracy / external audio references when present | Desktop `accuracy`, `-L conformance`; conditional `gameboy_apu_waveform_contract` | Fresh 168-case public selection; conditional external reference gate requires its own inputs | Accuracy job succeeded | Keep exact-SHA CI and conditional inputs/results explicit |
| External research report | Desktop `external-suites`, `external_suite_report` | Not newly run as an official exact-SHA job; individual exploratory failures do not automatically determine report exit status | AGE/SameSuite report job succeeded | Run existing report policy; do not promote all research expectations into hard requirements |
| ASan/UBSan contracts | Desktop `sanitizers`, all non-extended tests; CI enables leaks | Bounded 35-case audit with leaks enabled; physical failures retained; raw timeout and unchanged-limit rerun retained | ASan/UBSan job succeeded | Full official selection remains required; do not describe a selected run as full coverage |
| TSan, plug-in ABI, parser fuzz smoke | Other required jobs within Desktop workflow | No fresh full exact-SHA runs for these jobs (they are not covered by the selected ASan run) | TSan, GCC/Clang ABI, parser smoke all succeeded | Complete normal Desktop workflow; existing historical results are not this candidate's results |
| Linux package/runtime | Desktop Ubuntu 24.04 matrix + `build-appimage.sh`; checklist package smoke | New Ubuntu 24.04 build; maximum imported GLIBC 2.38; clean Ubuntu 24.04 execution | Downloaded released AppImage also imports up to GLIBC 2.38 | Keep Ubuntu 24.04 x86-64 as tested floor; do not claim arbitrary older Linux compatibility |
| Windows package/functionality | Desktop Windows-2025/MSVC matrix; checklist frontend/update smoke | Native local Windows/MSVC execution passed; app-local CRT fix; unsigned | Windows job and tagged Certum sign/verify steps succeeded | Official Windows runner/signing, taskbar-pin and device qualification still required |
| Windows release signing | Desktop tagged `Set up Certum release signing` / `Sign and verify Windows release executables` | Not performed; functional testing is separate | Sign/verify steps successful in released tagged run | Existing secrets, sign/timestamp both EXEs, verify configured certificate; do not upload unsigned preview |
| Android build/tests, signed APK/AAB | `android-build.yml`; release asset preflight | No RC2 device/build/signing qualification | Exact release SHA Android runs 38068871104 / 38068869733 succeeded | Normal JVM/instrumentation and signed build; preserve signing identity |
| Web build/browser/visual checks and ZIP | `web-pages.yml`; release preflight | Local 10/10 Chromium tests and 3/3 pixel-exact WebGL captures; official exact-SHA workflow outstanding | Exact release SHA Web runs 38068871127 / 38068869740 succeeded; historical asset layout predates ZIP correction | Normal Emscripten 4.0.15 / SDL 3.4.2 build and browser checks |
| Strict serialized private gate | `release.yml` `validate-private`, `scripts/private_rom_validation.py`, private workflow contract | NOT RUN: private checkout/baseline, runner mount, service credentials and public-run identity absent | Existing publication alone is not evidence for today's stricter private-gate implementation | Run unchanged gate in its real dedicated runner environment; no local receipt substitution |
| Full release asset preflight | `release-preflight.yml`, `verify-release-assets.sh` | FAIL: complete platform asset set absent; macOS and signed Android still missing; local Web results separate | Release assets exist; historical publication is not proof of today's ZIP/preflight contract | Supply all exact-SHA official assets and run unchanged preflight |
| Frontend/save/update smoke | `release-checklist.md`, `frontend-e2e.md` | Packaged Linux + native Windows owned-ROM checks; remaining manual/device limits documented | Historical workflow results do not attest all manual checks | Finish applicable manual/taskbar/audio/device checks; do not conflate dummy audio with listening |

Other workflows (hardware-model matrix, SGB firmware diagnostic shards and the
extended fuzz campaign) have their own policies. The checklist requires reviewing
applicable triggered jobs. They are **not** additional dependencies checked by
`release.yml` merely because their test ROMs or workflows exist. Full exact-SHA
CI remains outstanding; no remote workflow was triggered here.

## Published-release comparison and the parked-research conflict

The public v0.36.1 source was exported with `git archive` into
`released-source/` and built in `released-native/`, leaving the working tree
untouched. `released-jobs.json`, `released-test-inventory.json` and
`physical-gate-introduction.json` record the source/CI/registration evidence.
The two physical groups are new default requirements, not historical failures
of the published workflow. They execute owned bootable V1 ROM bytes and require
no private firmware to fail; the test's optional adapter skip is not active in
CTest because CMake supplies the adapter.

For a behavioral comparison, the unchanged twenty V1 images were also executed
against the released core with a read-only observer. The old API lacks normalized
clock diagnostics; its existing CPU total is used only for the finite observer
bound and timestamp, never as an equivalent PPU clock. No emulator logic or ROM
bytes were modified. All forty speed/profile boot, completion, repeat, observation
and screen checks passed. Source/observer recipe, raw output and full comparison
are retained under `released-physical/`, `released-hardware-observer.*` and
`released-versus-candidate-physical.json`.

| Primary fields FF55 / immediate VRAM[9000] / LCDC | Physical | v0.36.1 | Current core |
|---|---|---|---|
| FF55 IRQ active, both speeds | 81/5A/91 | 80/5A/91 | 81/00/91 |
| FF55 IRQ inactive, both speeds | FF/00/91 | FF/5A/91 | FF/5A/91 |
| LCDC IRQ active, both speeds | 00/5A/01 | 00/5A/01 | 01/00/01 |
| FF55 LCD-off / software controls | 81/5A/01 or 81/5A/91 | 80/5A/01 or 80/5A/91 | matches physical |

Per profile, primary agreement is 12/20 released versus 14/20 current. This
aggregate hides real losses: 05-N/15-D matched on the released core and now fail;
the active FF55 primary VRAM byte also lost agreement while its status improved.
These differences predate RC2 and are not caused by the runtime packaging fix.
Their exact arbitration mechanism remains parked; this qualification does not
infer an internal bus schedule from final fields. The physical revision remains
unknown. Primary measurements never substitute later POST samples.

**Conflict:** leaving the hardware investigation deferred leaves mandatory
physical assertions red. There is no existing known-failure waiver for these
default groups. No label, expectation, skip, timeout or release gate was changed
to conceal that conflict. A usable local package is not publication clearance.
The seven private audio checks are separate optional, caller-input selections in
an ordinary hosted checkout. All seven remain pre-existing failures relative to RC1, but **all seven pass on
the isolated v0.36.1 implementation with unchanged test scripts, input script and
expected pins**. Thus they are also confirmed software regressions relative to
the last published release. Preserve both timelines and the original reports.
This task does not determine their cause or change SGB behavior.

## Portable Linux qualification

Official configuration uses `ubuntu-24.04`; there is no separately documented
promise of Ubuntu 22.04 or every system with a particular glibc symbol. RC1's
Ubuntu 26.04/glibc 2.43 package is retained as historical evidence and superseded
for compatibility testing. RC2 uses the official Ubuntu Base 24.04.5 image,
verified against its published SHA-256, Ubuntu GCC 13.3/CMake 3.28.3, SDL 3.4.2
built from the same local upstream source used by the project, and the existing
CMake/AppDir/linuxdeploy packaging script. Host Ubuntu 26.04 libraries are not
used to construct the AppDir.

`ubuntu24/` is a rootless user/mount namespace with its own Ubuntu APT packages;
`runtime24/` is a separately initialized base with runtime/Xvfb/Openbox packages,
no compiler and no installed SDL. A rootless font-directory ownership failure
was recovered by the unchanged package configure retry; raw logs are retained.
No host package installation or release-infrastructure change was made.
`ubuntu24.sh`, `runtime24.sh`, setup/build/package logs and the Ubuntu checksum
receipt preserve the exact local environment recipe. Do not archive the entire
build root into release assets: validation-only private inputs are mounted
read-only for legacy/commercial checks.

The package's imported GLIBC symbols top out at 2.38; it was actually launched
in the separate Ubuntu 24.04/glibc 2.39 environment. Both extraction and AppRun
are checked. The black-box driver accepts a prebuilt state inspector so a
compiler is not installed in the runtime root just to pass the test.

```sh
# In the retained isolated runtime root, with Xvfb and an EWMH window manager:
APPIMAGE_EXTRACT_AND_RUN=1 python3 /source/tests/desktop_release_smoke.py \
  --executable /work/artifacts/go-bigger-boy-linux-x64.AppImage \
  --state-inspector /work/inspect_state_ubuntu24 \
  --output /work/a-new-smoke-directory
```

The report qualifies owned-ROM startup/progression, input, pause, v49 restore,
reset, battery persistence, settings persistence, ROM switching, fullscreen and
four clean bounded exits. Dummy audio verifies initialization only. A namespace
shares the host kernel, so this does not qualify different kernels, GPUs,
Wayland sessions, real sound or physical controllers. Normal AppImage preferences
use SDL's per-user directory; ROMs and battery files need writable storage.

## Windows qualification and reproducibility

The official workflow uses MSVC on Windows-2025. Local execution uses native
Windows build 26300 with MSVC 19.51, CMake 4.3.1 and SDL 3.4.2, not Wine.
This is the same compiler family and packaging process, **not** a claim that
Windows-2025/Windows 10 or a clean VM was exercised. The initial MSVC ZIP imported
MSVCP140/VCRUNTIME140/VCRUNTIME140_1 but omitted them; runtime availability on a
Visual Studio machine masked that distribution dependency. `9e0bb36` uses
CMake's `InstallRequiredSystemLibraries` to install the redistributable CRT
beside both EXEs. Native process-module checks verify the packaged DLLs are
actually loaded. Existing MinGW packaging remains unchanged.

The stable HWND-scoped smoke driver is `scripts/run_windows_release_smoke.ps1`.
Use only the generated battery/input test ROMs from
`tests/desktop_release_smoke.py`, never arbitrary commercial content. Build
`tests/support/desktop_release_state.cpp` against the same Release core as its
inspector. Use a fresh output directory; settings, ROMs and battery saves remain
isolated. The retained Windows build/packaging/quit scripts and JSON evidence
are in the local qualification directory. No signing secrets were read.

```powershell
powershell -NoProfile -File scripts/run_windows_release_smoke.ps1 `
  -Executable C:\candidate\extracted\gbb.exe `
  -Inspector C:\candidate\inspect_state.exe `
  -RomOne C:\owned-fixtures\smoke-one.gb `
  -RomTwo C:\owned-fixtures\smoke-two.gb `
  -OutputDirectory C:\candidate\a-new-smoke-directory
```

The four-process run checks real native menu actions and owned-window keyboard
messages, guest RAM/cycle evidence, pause/reset, save/load, battery startup count
1→2→3, live-ROM replacement flush, per-user palette persistence, fullscreen
geometry/restore, two distinct ROM state slots, dummy audio and normal bounded
cleanup. A separate native File/Exit confirmation test passed. The existing
Windows updater, dashboard and version contracts also passed. These results do
not attest physical sound, controller behavior, taskbar pinning, real network
update delivery or signing. The local package is unsigned; tagged Certum signing
and verification of both EXEs remain mandatory in the established workflow.

## Web qualification

An existing Emscripten 4.0.15 / SDL 3.4.2 SDK was found outside PATH. The
normal `build-web.sh` configure flags were used with a bounded two-job build
in a fresh directory. A private local Emscripten cache prevents modifying the
installed toolchain. The SDK's Node 24 performs compilation helpers; the browser
test harness uses checksum-verified Node 22.16.0, matching the workflow's major.
Playwright 1.52.0 rejects Ubuntu 26.04, so its Chromium and runtime dependencies
were installed exclusively in the separate Ubuntu 24.04 root. No host package
or Web infrastructure was changed.

All original ten browser tests pass; all three unchanged WebGL visual comparisons
have zero differing pixels. Exact results remain in the validation report.
A display-less attempt could launch Chromium but stalled creating a page because
ANGLE could not initialize XCB/EGL; it was interrupted and its raw report retained.
The full unchanged suite passed with Xvfb. No application or test assertion was
modified to accommodate this environment. The final
ZIP contains only index.html, index.js, index.wasm, the project icon and logo at
its root, with the existing source-SHA cache-busting convention. Test the final
extracted ZIP through a loopback HTTP server, not a file:// URL. A local browser
result does not attest Pages deployment or the exact-SHA hosted workflow.

## Exact private validation prerequisites

The local machine has no approved baseline, private repository checkout,
`/staging` persistent runner mount, NAS service credentials, or originating public
workflow identity. Merely having commercial ROMs does not provide these. The
current source SHA is local and has not been pushed; the private runner cannot
fetch it. Retained six-case receipts and controlled SameBoy comparisons are not
a substitute for this gate. Its current strict implementation also postdates
the published release. No NAS request or workflow dispatch was made.

After separate authorization for remote actions and deployment, the unchanged
`private-rom-tests.yml` / release job supplies this command in the public runner:

```sh
python3 scripts/private_rom_validation.py \
  --commit "$GBB_COMMIT" --correlation "$CORRELATION_ID" \
  --state-file "$RUNNER_TEMP/private-rom-dispatch-$CORRELATION_ID.json"
# Tagged release additionally uses:
# --public-repo "$GITHUB_REPOSITORY" --tag "$GBB_TAG"
```

It needs `GH_TOKEN` from the existing private-actions secret, `PUBLIC_TOKEN`,
`GITHUB_REPOSITORY`, `GITHUB_RUN_ID` and the real stable repository-ID/run-ID
correlation. The private `gbb-validation.yml` must run on the one dedicated
`gbb-rom-tests` runner, fetch the exact public SHA, build it, then invoke
`python3 tools/serialized_validation.py` with its existing commit/correlation,
service credentials, approved baseline and persistent transaction ledger.
Keep `queue: max`, transaction locking, identity verification, quarantine and
fail-closed comparison intact. Do not fabricate a public run or bypass the
helper. See [private validation installation and recovery](private-rom-validation/README.md).

## Completed validation and classifications

| Selection | Fresh result |
|---|---|
| Comparable 340-case broad run, raw | 327 pass, 3 sandbox network skips, 10 failures |
| Unchanged-limit rerun of extra timeout | pass (59.08 s); original raw failure retained |
| Three network cases with socket access | 3/3 pass; original skip report retained |
| Comparable broad, after those reruns | 331 pass, 0 unexecuted, 9 substantive failures |
| Eight additional default Desktop performance/visual cases | 8/8 pass; also 8/8 on Ubuntu-built binaries |
| Union native selection | 339 pass, 9 failures / 348; covers every clean non-extended Linux CTest name |
| Public conformance | 168/168 on first full rerun |
| Selected ASan/UBSan, raw | 32 pass, 2 physical failures, 1 load timeout / 35 |
| Same sanitizer timeout, unchanged limit | pass (67.37 s); effective 33 pass / 2 failures; no findings |
| Ubuntu 24.04 targeted CPU/timer/DMA/PPU/save/hardware contracts | 20 pass, 2 strict physical failures / 22 |
| Previous twelve HALT/TIMA observations | 12/12 per profile; FF55 and 128 timer/HALT cases pass |
| Native Windows updater/dashboard/version | 3/3 CTest groups pass |
| Actual Linux / Windows packages | full owned-ROM smoke passes; native Windows Exit confirmation passes |
| Save v49 / genuine older snapshots | current contracts pass; 16 v46 + 4 v47 + 8 v48 replay on portable core |
| CGB Acid2 | portable core pixel-exact |
| Commercial controls | 14 fresh portable capture points unchanged from RC1; approved full baseline unavailable |
| Web | 10/10 browser tests; 3/3 WebGL images pixel-exact |

The sanitizer selection is **35 named contracts**, not the whole CI sanitizer
suite and not TSan. It uses `detect_leaks=1:halt_on_error=1:strict_string_checks=1`
and `UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`, outside the ptrace-restricted
sandbox. No ASan, UBSan or LeakSanitizer finding was emitted. Both original
load-related timeouts remain visible. No timeout was raised. No newly introduced
substantive failure relative to RC1 was found; the three network checks are now
executed rather than left skipped. The additional eight tests were not removed
from any workflow; their omission from the earlier local selection is corrected.

| Private audio test | v0.36.1 | RC1 / RC2 |
|---|---|---|
| `gameboy_sgb_host_local_titles` | pass | fail / fail |
| `gameboy_sgb_host_combined_local_titles` | pass | fail / fail |
| `gameboy_snes_apu_audio_engine_local_titles` | pass | fail / fail |
| `gameboy_sgb_local_native_frame_replay` | pass | fail / fail |
| `gameboy_sgb_local_native_ppu_dma_replay` | pass | fail / fail |
| `gameboy_sgb_local_native_host_bus_replay` | pass | fail / fail |
| `gameboy_sgb_local_native_reference_clock_replay` | pass | fail / fail |

The released run uses the same host compiler, shared read-only local ROM inputs
and unchanged assertions. The expected WAV pins and input scripts were not
updated. These tests characterize established software output, not physical
listening fidelity. They are absent from an ordinary no-private-input checkout,
so their failures are not a reason to invent a hosted CI requirement; they are
nevertheless real release-functionality concerns, not harmless historical
failures of v0.36.1. No SGB root-cause investigation or change is included.
The two default physical groups retain six primary and two POST mismatches each.
Their gate conflict and the published-relative losses above remain unresolved.

## Remaining publication actions

Do not publish the local previews. Resolve the mandatory physical failures with
separately authorized evidence work; preserve all existing validated corrections.
Review the final failure classifications, including private audio differences
against the released source. Then push only after authorization and obtain all
required exact-SHA platform/contract results, strict private validation and
signatures. Complete applicable device/manual checks and run the unchanged full
asset preflight. Only then authorize a new v0.36.5 tag and the existing publication
workflow. No step here authorizes dispatching, pushing, uploading or deploying.
