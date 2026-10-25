# 0.36.5 release regression investigation

This follows the [RC2 qualification](release-qualification-0.36.5.md), starting
at `73f06a52637688f3ad81166fefb68b4a250e4139`. No speculative IO-stack schedule,
approved reference value, private baseline or release workflow is changed.
The [hardware continuation checkpoint](cgb-io-stack-continuation.md) remains parked.

## Controlled endpoints and historical brackets

The published baseline is `v0.36.1`, commit
`05d98e17911653fbb9d94877963fe1ff69952e40`. Separate `git archive` exports and
Release GCC 15.2 builds preserve the development tree. Historical builds use
their own headers, libraries and test helpers. The four local-title Python test
scripts and Donkey Kong input script are byte-identical at both endpoints;
ROM/firmware/script SHA-256 values are retained in
`build-release-regression-0.36.5/input-identities.json`. Both endpoints use the
same read-only local images and existing cold boot, instruction bounds, model,
input, extraction and assertion recipes. None of those expected WAV pins change.

| Behavior | Last directly verified passing commit | Adjacent failing commit | Evidence |
|---|---|---|---|
| Native frame replay WAV | `4039af7` | `f38d070` | Expected `4a9e2f66900f7ac384b9a979f4195823ae809bbdc9501555bede6ff9cd17a304`; actual `782fbd7ebe2a04b9bf0c6d40ed36ba81ed0a98d3f190ff57a6383a04f5f23432` |
| Physical 05-N / 15-D LCDC IRQ-active triplets, both C/E profiles | `7e04c21` | `fb9f694` | `00/5A/01` becomes `01/00/01`; the earlier timed-HDMA `adfa3ec` also passes |

These are executed adjacent brackets, not skipped/unbuildable bisection guesses.
They do not assert monotonicity of every intervening historical accuracy result.
Unmodified RC2 and released all-twenty measurements are retained separately in
`rc2-hardware.json` and `v0361-hardware.json`, alongside the original suite
manifest. The unchanged V1 ROM bytes are never regenerated for this comparison.

The old core lacks `debug_normalized_clocks()`. Its existing CPU total replaces
that diagnostic only in the observer's finite run bound and reported timestamp.
The same adapter is also built against RC2 and the historical cores. Those
counters are **not** treated as equivalent physical clock domains or used as
cross-version timing evidence. Cartridge execution starts at PC 0 through the
replacement boot. This bounded comparison does not newly qualify authentic
firmware boot or physical execution; earlier full-boot evidence remains linked
from the hardware checkpoint.

## Confirmed SGB cold-state regression and narrow correction

`f38d070` introduced a deterministic pseudorandom WRAM pattern for DMG/CGB
startup and also applied it through `initialize_dmg_power_on()` to SGB cold
initialization. This unintentionally changed the established `cold-sgb-v1`
playback input. The pattern is an emulator policy for undefined SRAM, not a
hardware-derived SGB SRAM image. The first changed state already exists before
boot execution; later PCM differences alone do not imply a DSP synthesis defect.
The existing startup, upload-fingerprint and SOUND guards still pass before the
PCM assertion. This evidence does not establish changed upload bytes or the
exact first in-game read of undefined RAM; the one-variable cold-state control
establishes the cause of the deterministic PCM regression.

A controlled build of **that same first failing commit**, changing only SGB
cold WRAM back to zero, restores the exact native frame replay WAV pin. Its new
OAM-DMA reads, CPU, timer, PPU, SNES/SPC scheduler and test expectations remain
unchanged. The production correction restores this SGB-specific cold profile in
`MemoryBus::initialize_sgb_power_on()`, including ICD resets. DMG/CGB's synthetic
pattern is retained. Battery RAM and loaded save-state RAM are separate and are
not cleared by this change. Save-state version 49 and legacy readers are unchanged.

`tests/sgb_host_tests.cpp` now directly verifies zero-filled cold WRAM for both
SGB models. Its existing full-state/reset and battery-preservation assertions
remain intact. The added assertion fails twice against the RC2 library. Original
red output, the first-bad result and the one-variable positive control are kept
in `logs/sgb-host-red.log`, `native-f38d070.json`, and
`logs/f38d070-zero-sgb-native.log` respectively.

Six CGB reference JSON files receive **only** the runtime `src/memory_bus.cpp`
source digest. Their observations, expected values, historical source hashes,
hardware transcriptions and ROM hashes remain unchanged. Live CGB validation
and the full suite must still substantiate those unchanged observations.

## LCDC regression: confirmed bracket, unresolved safe repair

`fb9f694` suppresses new HBlank transfers while CPU HALT is active. That is
independently required by the published Mealybug `hdma_during_halt-C` table.
Fresh execution of its unchanged distributed ROM at the adjacent commits gives
**20/40 before, 40/40 after on both CGB profiles**. The provenance, published
expected bytes, ROM hash and actual bytes are in `mealybug-history.json`.

The lost LCDC result therefore predates the hardware-validated HALT retirement
fix `83a61da`; blaming or reverting that fix would be unsupported. The changed
scheduling event is suppression of the HBlank block during HALT. In the current
continuation, interrupt entry reaches the LCDC stack write before the deferred
resumed-opcode path consumes the transfer opportunity; LCD disable clears that
opportunity. This explains the software behavior without establishing the exact
physical bus ordering. The physical result establishes a completed block's
visible effect, not its sub-cycle start time.

A read-only per-step trace of the unchanged V1 binaries confirms that the older
final agreement is not proof of correct execution. Normal speed first differs
at step 40: immediately before, HALT remains active at LY=1/dot=252. The old
step returns 40 clocks, ends at dot=292 and has FF55=00/VRAM=5A; the gated step
returns 4, ends at dot=256 and retains 01/00. Double speed first differs at
step 104: 72 clocks/dot=288/00/5A versus 4 clocks/dot=254/01/00, again while
halted. C/E give the same bracket. Relative half-dot intervals are (392,400]
and (452,456] from the DIV-reset instruction boundary. These are emulator
step observations, not physical bus timestamps. `lcdc-first-divergence.json`
and eight bounded JSONL traces preserve both endpoints. The old result is
therefore a fortuitous final-field agreement through a known-invalid HALT
transfer; a safe repair must fix resumption, not restore that operation.

The three already parked interrupt/DMA schedules still do not select a unique
hardware ordering. None is adopted. Moving transfer arbitration into interrupt
entry would require the deferred hardware evidence; merely restoring these two
triplets is insufficient. No production CPU/PPU/DMA arbitration is changed.
05-N and 15-D remain genuine published-relative regressions and release blockers,
not historical passes or waived research assertions.

A conservative baseline release has no clear gate advantage: the released core
already fails other immutable physical observations (including inactive FF55 and
POST). Reverting HALT gating demonstrably loses twenty Mealybug observations per
profile. Omitting timed DMA also loses intended graphics and partial-transfer
semantics; save-state v49 depends on the retained timing/state work. No alternate
branch is adopted, no development history is rewritten, and v49 is not removed.

## Validated local checkpoint and results

`942121383a86a8f36710622bb14b99280aca0a9b` preserves the SGB correction,
cold-state assertion and six source-provenance updates. The first bad commit's
parent, `4039af7`, also passes the complete SGB1/SGB2 host test, including both
restored runs, in addition to the native-frame replay bracket. The `9421213`
repair includes no baseline or timing experiment.

| Unchanged test identifier | Published v0.36.1 | First bad f38d070 | RC2 | Corrected candidate |
|---|---|---|---|---|
| `gameboy_sgb_host_local_titles` | pass | fail | fail | pass |
| `gameboy_sgb_host_combined_local_titles` | pass | fail | fail | pass |
| `gameboy_snes_apu_audio_engine_local_titles` | pass | fail | fail | pass |
| `gameboy_sgb_local_native_frame_replay` | pass | fail | fail | pass |
| `gameboy_sgb_local_native_ppu_dma_replay` | pass | fail | fail | pass |
| `gameboy_sgb_local_native_host_bus_replay` | pass | fail | fail | pass |
| `gameboy_sgb_local_native_reference_clock_replay` | pass | fail | fail | pass |

The initial fresh RC2 reference-clock case timed out at its existing 240-second
limit during compilation load. Its unchanged-limit rerun reproduces the expected
PCM assertion in 99.86 seconds. Both outputs are retained; it is not counted as
proof of a different emulator defect. All seven effective RC2 failures have the
same assertions as the first bad commit. No corrected-candidate test timed out.

| Qualification | Corrected result | Interpretation |
|---|---|---|
| Broad 348-case union | 346 pass, 2 fail, 0 skip | RC2 was effectively 339/348 with nine failures; seven restored, no new failures |
| Native headless part | 329/331 | Both failures are strict physical IO-stack groups |
| Separate seven audio cases | 7/7 | Original scripts, input hashes, assertions and WAV pins |
| Portable UI/performance selection | 16/16 | Ten otherwise missing SDL tests plus performance checks; six overlap the native part and are not double-counted |
| Public conformance | 168/168 | Fresh execution; no expected values changed |
| Explicit external APU references | 1/1 | `GBB_AUDIO_REQUIRE_EXTERNAL=1` |
| Selected ASan/UBSan contracts | 35/37; no findings | The same two strict physical failures; leak detection enabled |
| Previous physical HALT/TIMA observations | 12/12 per profile | Both emulated C/E profiles; actual console revision remains unknown |
| All twenty IO-stack observations | unchanged: 14/20 primary per profile | Forty original-ROM/profile runs identical to RC2, secondary values included |
| Genuine legacy snapshots | 16 v46 + 4 v47 + 8 v48 pass | Native v49 round trips also pass; conservative missing-phase defaults retained |
| Timer/HALT reference matrices | 96/96; 136/144 | Eight prior reference discrepancies remain; no new schedules |
| Mealybug HALT/HDMA | 40/40 per profile | Separate timing table remains 41/48 |
| Hardware-derived HDMA/HALT | 56/73 per profile | Unchanged exploratory failures remain visible |
| Live HDMA / GDMA | 16/16; 6/6 | Independent SameBoy comparisons, not new physical measurements |
| LY153 / LYC | 288/288; 24/24 | Unchanged CPU-readable comparisons |
| CGB Acid2 | pixel-exact | Fresh portable capture against distributed reference PNG |
| Controlled commercial captures | all 14 unchanged | Retained independent comparison remains 13/14; Bionic's frontier difference is untouched |
| Packaged Linux / native Windows | smoke checks pass | New artifacts, not RC2 executables; limits below |

The union is explicit: 331 native cases + seven audio cases + ten SDL cases.
The duplicated six performance checks are not extra passes. This is not claimed
to be one full official CI run on every supported platform. Sanitizers use GCC
15.2 RelWithDebInfo, IPO off, `detect_leaks=1:halt_on_error=1:strict_string_checks=1`
and `UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1`; all 37 cases finish within
their existing limits. Full CI sanitizer/TSan/platform jobs remain outstanding.

Linux is rebuilt with Ubuntu 24.04/GCC 13.3/SDL 3.4.2. Its verified imported maxima
are GLIBC 2.38, GLIBCXX 3.4.32 and CXXABI 1.3.13; the compiler-free runtime is
Ubuntu 24.04/glibc 2.39 on the shared WSL2 kernel. Actual AppImage startup, input,
pause/reset, states, battery persistence, switching, fullscreen, settings and
clean exits pass. Normal per-user preferences and battery persistence also pass
two launches without the diagnostic directory override. No older userspace,
FUSE mount, physical GPU/controller or listening claim is made.

The new native MSVC Windows ZIP passes the four-process application test,
app-local CRT module checks, native Exit confirmation, WASAPI initialization and
three updater/dashboard/version contracts. Windows build 26300 is native,
not Wine; clean Windows 10/Windows-2025, taskbar pinning, physical controllers,
listening and tagged signing remain unverified. The preview is unsigned.
Final-source Web ZIP/browser/visual results, exact source identity and all archive
checksums are recorded after source commits in the final artifact validation
report; they are not inferred from RC2's Web run.

The remaining physical failures include all six primary triplets and two POST
observations per profile documented in the checkpoint. 05-N/15-D still fail;
this is not an all-regressions-fixed or publication-ready claim. There is no
known-failure waiver. Private `baselines/frame-sha256.json`, the dedicated runner,
`/staging` installation, service credentials and originating public-run identity
are absent; no strict private transaction runs. Local unchanged captures do not
substitute for that gate. Official exact-SHA CI, complete signed platform assets
and preflight remain separate prerequisites. No push/tag/dispatch/upload/deploy
is performed.

## Reproduction and retained evidence

All paths below are local ignored build output; they are not release assets.
The historical builder exports the requested commit without resetting Git:

```sh
python3 build-release-regression-0.36.5/build-history.py f38d070^ gameboy_snes_65c816_apu_trace
python3 build-release-regression-0.36.5/run-native-history.py f38d070^
python3 build-release-regression-0.36.5/build-history.py f38d070 gameboy_snes_65c816_apu_trace
python3 build-release-regression-0.36.5/run-native-history.py f38d070
# Original seven tests, unchanged scripts/inputs/assertions, at each endpoint:
ctest --test-dir BUILD --output-on-failure --output-junit /absolute/result.xml \
  -R '^(gameboy_sgb_host_local_titles|gameboy_sgb_host_combined_local_titles|gameboy_snes_apu_audio_engine_local_titles|gameboy_sgb_local_native_(frame|ppu_dma|host_bus|reference_clock)_replay)$'
```

Private inputs are caller-supplied and excluded from all commits/artifacts.
`starting-state.json` hashes the six preserved research files;
`candidate-overlay.patch` identifies the isolated reviewed source overlay.
`observe-history.py`, `hardware-observer.cpp` and `regression-brackets.json`
retain the adapter adaptation and exact comparison commands. Original RC2
qualification outputs are not overwritten.

Final test results, exact source commit, packaged checksums and remaining
publication requirements are recorded in the validation report under
`build-release-regression-0.36.5/`. A runnable candidate is not a passing release
gate. No remote workflow, deployment, tag or publication is performed here.
