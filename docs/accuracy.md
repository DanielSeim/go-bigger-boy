# Accuracy status

The automated baseline uses the pinned
[`c-sp/game-boy-test-roms` v7.0](https://github.com/c-sp/game-boy-test-roms/releases/tag/v7.0)
bundle. GitHub Actions verifies the archive checksum before running any ROM.

## Reviewed automated baseline

These are registered release-gate cases, not a fresh test run or a complete
commercial-game compatibility list. Definitions live in
[`ConformanceTests.cmake`](../cmake/ConformanceTests.cmake); current results are
reported by the Desktop builds workflow. The full CTest total varies with
optional suites, local firmware/reference files and frontend dependencies.

| Suite | Required cases | Coverage |
| --- | ---: | --- |
| Mooneye acceptance | 75 | Complete acceptance directory, with model-specific boot profiles |
| Mooneye CGB misc | 6 | Reviewed CGB/CGB0 ROMs applicable to emulated Game Boy Color hardware |
| Mooneye emulator-only | 28 | Complete MBC1, MBC2, and MBC5 mapper directories |
| Blargg | 38 | CPU/timing baseline plus all 12 DMG and all 12 CGB sound ROMs |
| Visual PPU | 21 | Acid2, Scribbltests, Mealybug, and Gambatte framebuffer comparisons |
| GBMicrotest | matrix-only | HRAM self-checking cycle-accuracy ROMs from the pinned v7.0 bundle |
| Mooneye-wilbertpol | matrix-only | Extended Mooneye acceptance/misc/emulator-only ROMs (manual-only cases excluded) |
| AGE, SameSuite and BullyGB | research report | AGE screenshots, SameSuite diagnostics and pinned BullyGB aggregate results, outside the release gate |
| Total release gate | **168** | The reviewed fixed baseline must pass before a release can be published |

The acceptance figure covers every acceptance ROM in the pinned bundle. Tests with
mutually exclusive boot-ROM expectations run under explicit DMG0, DMG/MGB,
SGB, SGB2, CGB0, CGB-C, or CGB-E post-boot hardware profiles. Mooneye's two AGB-only
misc ROMs remain excluded from this silicon-accuracy gate. The selectable
`agb0`/`agb` profiles provide GB/GBC-on-GBA startup compatibility using the
CGB-E runtime baseline, not native GBA emulation or complete AGB silicon accuracy.

### Diagnostic boot path

GBB normally starts cartridges from the established post-boot hardware profile.
The test runner's `--diagnostic-boot` option enables an original, in-tree 256-byte
diagnostic boot ROM instead. It sets the model-specific CPU handoff registers,
writes the `GBB` marker and model ID to HRAM (`FF80`–`FF84`), disables the mapped
ROM through `FF50`, and hands control to the cartridge at `0100`. This path is
intentionally opt-in and does not replace the production startup path. It is a
boot-ROM mapping and handoff harness, not a claim of compatibility with
Nintendo's proprietary boot ROM; hardware initialization remains provided by the
existing model profile in this diagnostic path. Separate original replacement
firmware now performs cold startup for the supported models.

The separate `--dmg-boot --model dmg` option now runs the original DMG
replacement firmware from a deterministic cold machine, without post-boot
register or VRAM seeding. This opt-in fast-start implementation validates the
header checksum and establishes the DMG register handoff, but does not reproduce
Nintendo logo/trademark tiles or complete physical reset equivalence.
Frontend settings expose `instant` (default), `replacement` and `animated`;
the same hardware-neutral modes choose bundled firmware for DMG0, DMG,
Pocket, CGB/CGB0, AGB/AGB0 startup profiles, SGB and SGB2. Animated monochrome
and color boots use original GBB lettering and an APU-synthesized chime;
SGB/SGB2 use their header bootstrap without that intro. Old DMG-specific
setting IDs are not migrated and fall back to instant startup.
See [replacement firmware](../firmware/README.md) for its scope, reproducible
build and state/reset contracts, and [DMG boot validation](dmg-boot-validation.md)
for the execution-only local comparison, verified LCD fixes and remaining
timer/audio differences. It is not used to
inflate the existing post-boot conformance results.

### BullyGB follow-up regression comparison

On 2026-10-16 the startup/WRAM/FF74/OAM-DMA fixes in `f38d070` were compared
with pre-fix commit `4039af7` using the same verified v7.0 bundle. Both runners
were built headlessly in Release mode; existing expected results and suite gates
were retained. The results are observations from this comparison, separate from
the registered baseline counts above.

| Coverage | Before | After | Change |
| --- | --- | --- | --- |
| Required conformance | 168 pass, 0 fail | 168 pass, 0 fail | No regressions |
| AGE research | 9 pass, 75 fail | 9 pass, 75 fail | All 84 case statuses identical |
| SameSuite research | 36 pass, 44 fail, 2 informational | 36 pass, 44 fail, 2 informational | All 82 case statuses identical |
| AGE visual captures | 17 captures | 17 captures | Every PPM byte-identical |

This covers **334 paired report entries and 664 ROM executions**; the two
informational rows on each side do not execute ROMs. Existing research failures
are still failures; unchanged results do not qualify them as correct hardware
behavior. The independently verified BullyGB results remain five aggregate passes
and the CGB0 DIV disagreement documented in the build guide.

[Machine-readable provenance](../tests/fixtures/external-reference/bullygb-regression.json)
records full commit IDs, bundle and runner hashes, build settings, case-status
fingerprint and comparison limits. Source snapshots, upstream ROMs, generated
captures and raw logs stayed outside the repository. The two after-runner hashes
distinguish the existing headless build used for research captures from the fresh
build used for conformance; both use the same committed core sources. Elapsed
execution times are not used as performance evidence.

Reproduce each side by checking out the recorded commit into an isolated
directory, verifying/extracting the pinned bundle, and configuring:

```sh
cmake -S /external/source -B /external/build -DCMAKE_BUILD_TYPE=Release \
  -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF \
  -DGAMEBOY_TEST_ROM_DIR=/external/game-boy-test-roms-v7.0
cmake --build /external/build --target gameboy_test_runner --parallel 2
ctest --test-dir /external/build -L conformance -j4 --output-on-failure
python3 /external/source/tests/run_external_suites.py \
  --runner /external/build/gbb_test_runner \
  --rom-root /external/game-boy-test-roms-v7.0 \
  --suite age-test-roms --suite same-suite --jobs 4 \
  --output /external/results/report.md
```

Use distinct build and result directories for the two commits. Compare case IDs
and profiles as well as totals; comparing totals alone can hide a new failure
balanced by an unrelated improvement.

The follow-up APU model-filter correction now uses one resolver for both the
metadata report and direct SameSuite CTest registration. Explicit suffixes map
only to their named hardware: CGB0, CGB-C, CGB-E and AGB. CGB-A/B/D have no
implemented profile and remain visible as unsupported entries, including the
unsupported members of a mixed revision label. Unknown explicit suffixes are
also unsupported. Untagged digital-APU tests retain the CGB-E research default;
the two pre-CGB DIV-trigger tests retain DMG.

On the same pinned bundle and unchanged emulator core, the corrected report is
**36 pass, 40 fail, six unsupported and two informational**. All 76 shared case
IDs/profiles retain their previous status. Six wrongly selected model rows are
removed, two correctly selected rows are added, and six unsupported revision
rows become visible. Thus the lower failure count reflects applicability, not
an APU accuracy improvement. Direct CTest registration agrees on all 70 runnable
APU profiles and six unsupported rows; unsupported direct tests are marked
skipped explicitly. Remaining applicable APU failures still fail their diagnostic
tests, and research release-gate policy is unchanged.

### Additional pinned-bundle suites

The v7.0 archive is also treated as a source of matrix cases rather than only a
collection of hand-maintained paths. The matrix runner discovers every
machine-readable `.gb` in the supported suite directories below, so a new ROM
cannot be silently omitted from the opt-in matrix. Upstream helper/manual
directories are intentionally excluded, as are GBMicrotest power-on fixtures
from this post-boot matrix; those images do not implement
the result protocol from a post-boot run. Mooneye `boot_*` and `boot-*` images
are excluded for the same reason. Individual discovered CTest cases
are available only with `-DGAMEBOY_ENABLE_DISCOVERED_CONFORMANCE=ON` and are
not part of the normal release gate:

* **GBMicrotest** reports an observed byte, expected byte, and completion flag
  in HRAM (`FF80`, `FF81`, and `FF82`). The headless runner exits immediately
  with a diagnostic pass/fail result.
* **Mooneye-wilbertpol** uses the Fibonacci register result values with its
  historical `0xED` completion opcode. Only `acceptance`, `emulator-only`, and
  `misc` are machine-readable; helper, `manual-only`, and boot-only diagnostics
  remain outside this post-boot matrix until their required harness exists.

AGE and SameSuite are covered by the opt-in metadata-driven external-suite
runner rather than the per-model matrix. AGE cases with reference PNGs are
captured at the runner's `LD B,B` completion point and compared with the
upstream image, including the documented non-CGB compatibility palette. AGE
machine cases use the Mooneye-compatible Fibonacci result registers. SameSuite
APU cases select DMG, CGB0, CGB-C, CGB-E or AGB from the upstream filename
and documentation, with unsupported revisions retained explicitly; DMA, interrupt, and PPU cases use the broad CGB-E research
profile until revision coverage is documented. SGB probes are retained as
informational cases because they expose commands rather than the Fibonacci
result ABI. Research failures remain visible in `external-suite-report.md` but
are not release regressions until a case is promoted to the `required` gate.

Each external report now includes stable failure clusters such as
`ppu/mode3-background`, `ppu/stat`, `cgb/speed-switch`, and
`apu/channel_1`. These labels are derived from the upstream case path and are
triage aids, not claims that every case in a cluster has the same root cause.

The test runner also supports `--trace-io PATH`. It records CPU-cycle, PPU
line/dot, mode, address, and value for I/O writes, allowing a visual or PCM
failure to be reduced to the exact register-write boundary. The generic
`scripts/differential_test.py` harness can invoke an adapter around a trusted
reference emulator with repeated `--reference-arg` options. Adapter arguments
may use `{rom}`, `{model}`, `{max_cycles}`, `{frame}`, and `{trace}`; arguments
are passed directly without a shell. For example:

```sh
python3 scripts/differential_test.py --candidate build-desktop/gbb_test_runner \
  --reference /path/to/reference-adapter --reference-arg={rom} \
  --reference-arg=--model --reference-arg={model} --rom tests/fixture.gb \
  --output /tmp/differential --frame
```

This makes the reference connection reproducible while keeping the external
emulator and any proprietary ROM/reference assets outside the repository.

BullyGB v1.2 now has an explicit terminal-screen protocol and a separately pinned
research run; see [build and testing](build-and-testing.md#bullygb-external-research-suite).
The remaining visual or interactive suites include cgb-acid-hell, MBC3 Tester, rtc3test, TurtleTests, and parts of
little-things-gb. Their ROMs and references remain documented by the bundle,
but they are not registered by the external runner yet: each needs
suite-specific frame timing, input scripting, or screenshot selection. This
distinction prevents a timeout or an unreviewed screenshot from being reported
as a core emulation failure.

The `gameboy_hardware_model_matrix_contract` test complements the ROM suites by
constructing each supported profile directly. It checks the post-boot CPU
registers, DIV handoff value, serial-divider phase, JOYP selection, APU channel
startup state, CGB register defaults, and save-state round trips. Automatic
selection is also checked for ordinary DMG, SGB-capable, and CGB-capable
cartridges. This is a digital profile contract; it does not claim to model
analog clock tolerance, LCD response, DAC variation, or full Game Boy
Advance/Game Boy Player hardware. Separate boot contracts cover the AGB
startup profiles; they are not added to the eight-model silicon matrix.

Native CGB post-boot startup now gives cartridges `DE=FF56, HL=000D`;
monochrome compatibility retains `DE=0008, HL=007C`. The fast startup path
previously used the compatibility values in both modes. The independently
checked original boot handoff agrees on CGB0, CGB-C and CGB-E for header flags
`00`, `80` and `C0`, with two takes per case. The authored cartridge contract
also observes these registers through WRAM writes after startup, reset and
save-state restoration. Evidence is recorded in
[`cgb-boot-registers.json`](../tests/fixtures/external-reference/cgb-boot-registers.json).

To reproduce the CPU-register comparison, build `scripts/sameboy_cgb_capture.c`
against the pinned SameBoy Core, then run:

```sh
python3 scripts/cgb_boot_register_probe.py \
  --runner build/gbb_test_runner --sameboy-capture /path/to/sameboy-capture \
  --boot-rom /private/cgbE_boot.bin --model cgb-e \
  --logo-source /private/cartridge.gbc --output /private/boot-register-review
```

The optional logo source supplies only the header field needed by the original
boot's validation. Keep that input and the generated cartridges outside the
repository. Use each revision's corresponding boot image for `cgb0` and `cgb-c`.
The reference command `--boot-registers` stops at boot unmap with `PC=0100`,
before cartridge execution; failure to reach it is an error. The GBB witness
must be its initial PC event and must complete the authored result protocol.
This checks CPU registers only, not peripheral startup phases or screenshot
accuracy. The outstanding release screenshot differences remain unqualified.

The revision matrix is intentionally explicit: `dmg0`, `dmg` (DMG-B), `mgb`,
`sgb`, `sgb2`, `cgb0`, `cgb-c`, and `cgb-e` are selectable in the test runner. The historical
`cgb` spelling remains an alias for `cgb-e` so existing scripts and save states
keep their behavior. The CGB-C profile uses the early-revision APU and DIV
phase rules, while CGB-E enables the late-revision envelope (NRx2 zombie-mode)
behavior. The focused APU contract covers the reviewed CGB-C/CGB-E envelope
write mismatch; channel alignment, PCM register visibility, and noise LFSR
startup remain covered by shared contracts until a reproducible revision-only
mismatch is measured.

The Wilbert `acceptance/timer/timer_if.gb` fixture now passes across the exposed
post-boot profiles. Its normal timer-interrupt vector boundary is covered by the
same 20-cycle CPU dispatch contract and by the complete timer unit suite; the
matrix no longer carries a known-failure exception for this fixture. In
monochrome compatibility mode on CGB hardware, the timer is held for one
internal dispatch cycle, while the existing native-CGB software-request path
retains all twenty timer clocks.
Both modes have explicit software-request contracts; the compatibility fixture
agrees with the pinned SameBoy reference on CGB0, CGB-C and CGB-E, recorded in
`tests/fixtures/external-reference/cgb-compatibility-timer-if.json`. A
header-modified native-CGB variant still differs from the reference and needs
separate overflow-edge investigation; this correction does not change that path.

The same expectations file records the per-ROM `Verified results` scopes from
the pinned Wilbert source for the reviewed GPU timing fixtures. A fixture marked
`pass: MGB` is therefore only applicable to MGB, while `pass: CGB` covers the
represented CGB-0/CGB-C/CGB-E profiles. Profiles not listed by upstream are
reported as `EXPECTED_FAIL`; a failure inside a listed scope remains a genuine
`REGRESSION` candidate. This keeps the matrix useful for debugging without
turning upstream's intentionally untested hardware into false failures.

For a full ROM-by-model run, configure with
`-DGAMEBOY_ENABLE_MODEL_MATRIX=ON` and execute `ctest -L model-matrix`. The
`hardware_model_matrix_report` test writes a Markdown table containing one
row per ROM and model. Each row is classified as `PASS`, `EXPECTED_FAIL` (the
ROM's documented hardware group excludes that model), `KNOWN_FAIL` (a reviewed
limitation listed in `tests/model_expectations.json`), or `REGRESSION` (an
unexpected failure). A ROM can therefore be reported in the compact form
`same-suite/foo.gb CGB-C -> EXPECTED_FAIL; CGB-E -> PASS` without hiding the
hardware-specific result. The matrix is opt-in because running every
deterministic ROM eight times is substantially slower than the normal release
gate.

CI runs the same matrix in the dedicated [Hardware model matrix workflow](https://github.com/DanielSeim/go-bigger-boy/actions/workflows/hardware-model-matrix.yml).
Its run summary shows aggregate counts, and the `hardware-model-matrix`
artifact contains the complete report. Matrix findings are intentionally kept
separate from the Desktop builds workflow while applicability and emulator
revision mismatches are being reviewed.

## Super Game Boy baseline

Cartridges with the SGB header capability flag (`0x0146 = 0x03`) are selected
automatically for the SGB hardware profile unless they require CGB hardware.
When SGB/SGB2 is selected explicitly, that profile also overrides a cartridge's
CGB compatibility flag so dual-mode software sees the DMG-compatible SGB bus
and can issue its border-transfer commands.
The SGB path is a deterministic clean-room adapter: JOYP command packets are
decoded at the bit level by `gameboy::SgbAdapter`, and
`PAL01`/`PAL23`/`PAL03`/`PAL12` set RGB555 palettes,
and `ATTR_BLK`/`ATTR_LIN`/`ATTR_DIV`/`ATTR_CHR` update the 20×18 tile attribute
map used by the Game Boy viewport. The transfer commands `PAL_TRN`/`PAL_SET`
and `ATTR_TRN`/`ATTR_SET` retain and apply the SGB palette and attribute-file
memories, while the `_TRN` commands sample the live indexed Game Boy image and
encode it into SNES-side transfer latches. The core now exposes a deterministic 256×224 SGB
border framebuffer: it decodes the SNES 4bpp tile data, tilemap flips, and
RGB555 border palettes. Transparent border pixels expose the live Game Boy
viewport; opaque border pixels may cover it. Before a cartridge uploads a custom border, the
core renders a deterministic BIOS-style fallback frame so SGB output does not
collapse to a black letterbox. The command receiver is armed at adapter startup,
matching the first direct `00` start pulse used by licensed software; this is
required for the initial multiplayer probe and subsequent border transfers.
`MASK_EN` implements disabled, freeze, black, and
color-zero viewport modes. `MLT_REQ` supports deterministic one-, two-, and
four-player polling IDs with independent button states. SDL maps keyboard and
the primary gamepad to player 1, and additional gamepads to players 2-4; a
second desktop keyboard layout controls player 2 when SGB multiplayer is
active. These behaviors are covered by core tests, adapter diagnostics, and
save states (multiplayer fields were introduced in version 37; the ordinary
GB container is currently version 42). The NTSC SGB1 profile uses its approximately
4.295 MHz Game Boy clock for both frontend pacing and 48 kHz audio resampling;
SGB2 stays at 4.194304 MHz
([Pan Docs SGB clock](https://gbdev.io/pandocs/SGB_Functions.html)).
PAL-host SGB1 clock selection is not modeled.
SGB VRAM
transfer commands retain their payload for the hardware-like five-frame
transfer latency before the new data becomes visible. This is deliberately not
a full SNES emulation path: the real adapter relies on SNES-
side execution, graphics, and audio ([Pan Docs SGB overview](https://gbdev.io/pandocs/SGB_Functions.html)), so complete SGB compatibility would
require either those SNES subsystems or an equivalent dedicated host model.
The frontend-neutral SDL and web presentation paths now consume the SGB frame
dimensions from the core descriptor, so desktop, Android, and browser builds
can display the border without a frontend-specific decoder. HLE does not
execute SNES-side sound commands. Experimental desktop firmware playback
adds combined GB/SNES audio using user-owned program images and a bundled
original SPC IPL (with an external-image override);
Android and Web still use HLE. Bundled SGB/SGB2 replacement boots provide
the GB-side header bootstrap, not a replacement for those SNES-side images.
Full SNES graphics/menu rendering, the four deferred title-reference frames,
and independently validated host/adapter timing remain limitations. The
clocked LCD bridge improves transfer availability but its producer/read
collision behavior is not hardware-qualified. Current host headroom is also
unqualified: the latest serial measurement failed the unchanged gate. See
[SGB boot/bridge evidence](sgb-boot-validation.md#clocked-lcd-bridge) and the
[firmware playback guide](sgb-host.md#experimental-desktop-playback).
These limitations do not imply failures of ordinary DMG or CGB emulation.
The opt-in [SGB command inventory](sgb-validation.md) identifies unimplemented
SNES-side commands in traces without claiming to emulate their effects.
The spec-derived SGB reference checks and performance procedures are recorded
in [SGB validation](sgb-validation.md); they are not a substitute for
hardware-captured reference frames.

The APU evaluates channel output and the hardware high-pass response on every
master-clock cycle, then integrates those values over exact 48 kHz sample
boundaries. This preserves short duty/noise transitions that a boundary sampler
would discard while keeping the public frontend format at stereo 16-bit PCM.
Core tests also retain deterministic, quantized PCM signatures for representative
pulse, wave, and noise fixtures, so changes to channel timing or mixer output
cannot silently alter the generated waveform. Desktop audio cleanup clears an
overdue queue even when a frame produces no new samples, preventing stale audio
from repeating after a pause or link wait.

Serial transfers now retain the divider phase and partial-byte state in
save-state version 24. This matters for CGB fast mode because the serial clock
uses a 16-cycle sub-period; restoring only SB/SC could otherwise move the next
edge or replay an entire byte at once. Older save-state versions remain
loadable with the previous restart-at-boundary behavior. CGB SCY's pending
two-T-cycle latch is preserved by save-state version 25 for the same reason:
restoring during a mode-3 write must not expose the new scroll value early.

Saves now capture live SB/SC rather than their backing I/O cache, so saving
immediately after an external peer edge (before the receiver's bus tick)
preserves the actual partial byte. No payload/version change is required.
[DMG replacement serial validation](dmg-boot-serial-validation.md) covers its
first-transfer phase, mixed boot/default links, interrupt timing and restoration;
it does not establish physical reset equivalence or title-level trading coverage.

## Accuracy status

The visual harness runs a ROM to a deterministic frame, writes a dependency-free
PPM capture, and compares every RGB pixel with the suite's reference PNG. A
failure keeps both the captured frame and a magenta difference image under the
build directory's `visual-results` folder.

The PPU emits pixels through a dot-stepped fetcher instead of looking up a tile
directly for each output pixel. The fetcher performs tile, low-bitplane,
high-bitplane, sleep, and push phases; feeds a 16-pixel background FIFO; applies
the initial `SCX` discard; restarts for the window; and pauses output for
selected sprite fetches. The first mode-3 tile fetch is discarded and tile zero
is fetched again, matching the hardware pipeline's observable register-sampling
sequence rather than reusing the visually identical speculative data. Tile-map
and tile bitplane data are read at their individual fetcher bus phases, including
the delayed high-bitplane read while the FIFO is blocked. Sprite pixels are
latched into a scanline buffer and mixed with background pixels as the FIFO is
popped. Sprite height is latched with the line's OAM selection, so mid-scanline
`LCDC.OBJ_SIZE` writes no longer change sprites that have already been selected.
Each queued object fetch tracks both pixel availability and its later hardware
cancellation boundary. Pixel-level deadlines model the object FIFO draining
over successive dots, so a mid-fetch OBJ disable can preserve the completed
prefix while cancelling only the unfinished tail;
the aborted handoff also contributes its eight-dot PPU stall. The two-phase
fetch queue and latched sprite height are preserved by save-state version 15,
so a state taken during mode 3 resumes deterministically. Disabling OBJ also
restores already-emitted pixels from a cancelled fetch to the exact background
sample that was present when the pixel left the FIFO. These per-pixel samples
are preserved by save-state version 17, keeping mid-scanline restores
deterministic when LCDC changes after a state is loaded. Object-pixel
cancellation deadlines are serialized in save-state version 18, so a restore
cannot change which suffix of a sprite remains visible. The
two partially off-screen DMG object positions (X=3 and X=4) use their shorter
four-dot handoff tail rather than the general cancellation window.

The visual gate covers native DMG and CGB Acid2, DMG software under the CGB
compatibility palette, Scribbl rendering and STAT timing, six Mealybug window
and WX cases captured at their `LD B,B` breakpoints, and two Gambatte
mid-scanline palette cases. The window pipeline now inserts the reactivation
color-zero pixel without consuming the queued window pixel, latches disable
requests through the next tile boundary, resumes background fetching, and can
restart on a later WX position using the next internal window row.
If a following WX write cancels a just-emitted reactivation pixel, the FIFO now
realigns without dropping the first queued window pixel.
DMG window-enable changes also latch a comparator already inside the queued
tile, cancel fetches during their first two pixels, insert the color-zero pixel
at the tile-name boundary, and delay off-screen-left disables through the next
full visible tile. `WX=0` now also pays its extra DMG activation dot when fine
`SCX` scrolling is active. The `WX=6` handoff is covered by the
`m3_wx_6_change` visual fixture: near-edge rewrites preserve the already
primed background prefix while advancing the window FIFO, and retargets at or
within the four-dot handoff latency miss the activation for that line. The
`WX=4`, `WX=5`, and `WX=6` Mealybug references now match exactly.
Later monochrome post-boot profiles reproduce the
registered-trademark tile that the boot ROM leaves at `$8190`, so edge tests do
not accidentally run against zero-filled startup VRAM.

The audio tests include explicit 48 kHz stereo waveform vectors for pulse, wave,
and noise fixtures on both DMG and CGB models under
[`tests/fixtures/audio`](../tests/fixtures/audio). The
vectors are quantized to one unit per 64 PCM levels so harmless low-bit
floating-point rounding does not make Linux and Windows disagree. They are the
reviewable software baseline; the existing Blargg sound ROMs still validate
CPU-visible APU behavior rather than analog PCM output. CMake copies the
baseline files beside `gameboy_apu_waveform_contract_tests`, so the same check
works from a Windows build or an arbitrary working directory.

For comparison against a recording from hardware or a trusted emulator, place
matching `dmg-pulse.txt`, `dmg-wave.txt`, `dmg-noise.txt`, `cgb-pulse.txt`,
`cgb-wave.txt`, and `cgb-noise.txt` files in
[`tests/fixtures/audio-external`](../tests/fixtures/audio-external) (or another
separate directory) and run the focused waveform contract:

```sh
GBB_AUDIO_REFERENCE_DIR=/path/to/reference \
GBB_AUDIO_REQUIRE_EXTERNAL=1 \
  build-sdl/gameboy_apu_waveform_contract_tests
```

Each file uses the `GBB audio waveform reference v1` text format. Its metadata
declares the sample rate, channel count, quantization, sample count, source,
comparison mode, and allowed `max_abs_error`/`rms_error`; the test reports the
first differing
sample when a fixture exceeds either limit. External files must include
`source=hardware` or `source=trusted-emulator` (the older `source=external`
spelling remains accepted for compatibility) when the strict external gate is
enabled. To capture the emulator's current output for inspection (not to
replace a trusted reference), use:

```sh
GBB_AUDIO_REFERENCE_CAPTURE_DIR=/tmp/gbb-audio-reference \
GBB_AUDIO_REFERENCE_DIR=/tmp/gbb-audio-reference \
  build-sdl/gameboy_apu_waveform_contract_tests
```

The conversion and tolerance workflow is provided by
[`scripts/audio_reference.py`](../scripts/audio_reference.py). It accepts
uncompressed 48 kHz, 16-bit stereo WAV by default so a bad capture setup
cannot be hidden by an implicit resample or channel conversion. SameBoy's
commonly used 96 kHz output is supported only with an explicit
`--downsample 2`; the converter applies a deterministic two-frame box average
before quantization. Use `--source trusted-emulator` and record the exact
SameBoy commit, model/revision, callback rate, fixture, alignment, and gain in
`--provenance`. Hardware captures use `--source hardware`. Capture at least
three takes, convert each one, and use `aggregate` to build a per-sample
median reference; never mix the two source classes. The aggregate reports
observed variation and writes `max_abs_error`/`rms_error` with a one-quantum
safety margin by default; use `--margin` to make that review decision explicit.
The complete procedure and provenance requirements are in
[`tests/fixtures/audio-external/README.md`](../tests/fixtures/audio-external/README.md).
The SameBoy release and immutable commit used by this workflow are pinned in
[`sameboy-reference-pin.json`](../tests/fixtures/audio-external/sameboy-reference-pin.json).

The release accuracy workflow runs the external gate automatically whenever
reviewed `*.txt` files are present in that directory. Six reviewed normalized
SameBoy references are checked in and therefore enable that CI gate; the
deterministic software fixtures remain a separate baseline. SameBoy is a
trusted digital reference only; it does not validate hardware DAC levels,
analog high-pass response, amplifier noise, or LCD/audio coupling. The
official SameBoy project documents revision-specific models and sample-
accurate audio output at [`sameboy.github.io/features`](https://sameboy.github.io/features/)
and exposes sample-rate/audio-recording APIs in its
[`Core API`](https://github.com/LIJI32/SameBoy/wiki).

The pinned SameBoy fixture producer and three-take captures have been exercised
locally. Direct PCM comparison shows a substantial mixer level/filter and
startup-window difference from GBB (SameBoy uses band-limited digital
synthesis), so the reviewed SameBoy files use `comparison=normalized`. The
normalized comparator removes each channel's DC mean and RMS scale after the
explicit 96 -> 48 kHz conversion; it remains sensitive to timing, duty-cycle,
wavetable, and LFSR shape while deliberately not claiming DAC gain or analog
filter agreement. The six reviewed references align a 16-frame startup trim
and use a three-unit normalized tolerance margin. Raw hardware captures continue to
use the default `comparison=raw` path for absolute-level validation.

The revision-by-revision capture review (including the pinned-model limitations
and the reasons no insensitive startup fixtures were promoted) is recorded in
[`sameboy-revision-matrix.md`](../tests/fixtures/audio-external/sameboy-revision-matrix.md).

SameSuite provides the complementary digital-APU research tests. It is an
opt-in CTest suite because its APU ROMs intentionally expose revision-specific
edge cases that are still exploratory even in established emulators. Build a
checkout with RGBDS, then configure GBB with
`-DGAMEBOY_SAMESUITE_DIR=/path/to/SameSuite`; run the suite with:

```sh
ctest --test-dir build-conformance -L samesuite-apu --output-on-failure
```

The runner uses SameSuite's Mooneye-compatible result registers and selects DMG
for its two pre-CGB DIV-trigger ROMs, exact supported revisions for explicit
CGB tags, AGB for `-A`, and CGB-E for untagged digital APU tests. Unsupported
CGB-A/B/D tags are visible as skipped direct tests or unsupported report rows. This suite is diagnostic until its
revision-specific failures are resolved; it is not included in the release
gate by default.

The opt-in `scripts/samesuite_alignment_reference.py` narrows the CH1/CH2
alignment failures using four individually hashed ROMs from pinned bundle v7.0
and SameBoy 1.0.3 (`208ba4afabffab9edde416f2dbb8ae459e34adb8`). It runs the
unmodified tests on CGB-E with the same owned CGB boot image in both cores.
Each test switches to double CPU speed. Both explicit result protocols and
complete 48-byte WRAM curves are collected twice; a separate frame-16 capture
must follow the protocol completion clock. GBB's frozen completion-register
signature is also checked. CPU T-cycles and SameBoy's 8-MHz clocks remain in
separate fields and are compared only within their own emulator.

```sh
python3 scripts/samesuite_alignment_reference.py \
  --rom-root /external/game-boy-test-roms-v7.0/same-suite \
  --runner ./build/gbb_test_runner \
  --sameboy-capture /external/sameboy-cgb-capture \
  --output /external/samesuite-alignment-results
```

Build the reference adapter as documented in
[the GBVisualizer reference guide](gbvisualizer-reference.md); the pin descriptor
is `tests/fixtures/external-reference/samesuite-alignment.json`. ROM hashes are
checked before execution, outputs require a fresh directory, and no external
source/ROM/assets are bundled. Reports retain commands, binary/boot/ROM hashes,
protocol clocks, repeated curves and differing sample indices. The reference
executable must be built against the pinned SameBoy Core revision; its binary
hash is recorded, while the script does not infer a library revision from that
hash.

Before the 2026-10-16 clock correction all four tests passed in SameBoy and failed in GBB, with repeatable
protocols and curves. Each curve has three 16-sample groups, using 0/1/3 NOPs to
vary either channel-trigger placement (`align`) or NR52 enable placement
(`align_cpu`). Within a group, the delay before the PCM read ranges from 0 to
15 NOPs. CH1 amplitude is 08 and CH2 amplitude is 80 in PCM12. The first nonzero
sample positions, numbered from zero, were:

| Test group variable | GBB, both channels | SameBoy, both channels |
| --- | --- | --- |
| Channel-trigger phase | 11 / 11 / 11 | 13 / 12 / 12 |
| NR52 enable phase | 11 / 11 / 11 | 13 / 13 / 13 |

CH1 and CH2 agree exactly after normalizing the high nibble. For trigger-phase
tests the differing indices are 11, 12, 27 and 43; for enable-phase tests they
are 11, 12, 27, 28, 43 and 44. The variable shift points to the APU-enable-relative
clock phase as a useful next hypothesis; a uniform trigger-delay adjustment
would not express all these observations. These are register-amplitude timing
measurements, separate from analog waveforms and from the SGB SPC700 driver.

The full comparison returns **1** with `qualification=false` unless
both conformance protocols pass and both curves match. Contract tests cover pins,
PCM fields, complete pass/fail signatures, fail-closed reports and hash rejection
before execution. Optional native tests require `GBB_TEST_RUNNER`,
`GBB_SAMEBOY_CGB_CAPTURE` and `GBB_SAMESUITE_ROM_DIR`; they check repeated frozen
curves, cross-channel symmetry and successful comparisons. CTest registers
`gameboy_samesuite_alignment_reference_contract`.

The independently authored `scripts/cgb_pulse_phase_probe.py` now varies NR52
enable and trigger phases separately over 0..3 NOPs, at both CPU speeds and for
both pulse channels. Each of the 64 cases restarts NR52/DIV for each of 32 PCM
observations. It uses frequency 2047, duty 50%, volume 8 and straight-line code;
timer, interrupts and LCD remain disabled until the bounded log is complete.
PCM reads finish 12 + 4*n CPU T-cycles after the trigger, and NR52 status is
recorded separately. Guard/completion checks and active-channel status reject
incomplete logs; two captures per core check repeatability. No upstream program
or expected-results table is used to build the controls.

Before correction, all 32 normal-speed curves matched; all 32 double-speed
curves differed. At normal speed the first nonzero observation was index 4 in
both cores. At double speed it was index 10 in GBB, compared with 11 for even
trigger padding and 12 for odd trigger padding in SameBoy. Moving enable timing
relative to DIV did not affect these curves. Both channels matched after nibble
normalization. This independently confirmed the enable-relative clock phase.

CGB-E/AGB inactive pulse triggers now round the initial countdown to the
1-MHz clock established by NR52 enable, replacing the fixed inactive-channel
phase adjustment on that path. The clock advances even with channels disabled
or presentation audio muted. Active retrigger alignment is covered by the
follow-up correction below; other revision paths retain their existing
behavior. All 64 authored cases now match, as do the complete
48-byte curves and explicit pass protocols of the four pinned SameSuite tests.
The full SameSuite report improves from 36 pass / 40 fail to 55 pass / 21 fail;
six unsupported revisions and two informational entries remain unchanged.
All 19 status changes are failures becoming passes, including one AGB frequency
change test. These are reference comparisons, not physical hardware validation
or qualification of the SGB SPC700 sound driver.
The measured curves, changed case IDs, source/executable hashes and successful
168-case conformance result are recorded in
`tests/fixtures/external-reference/cgb-pulse-phase.json`.

Save states retain the two-bit clock phase in previously unused bits 3-4 of the
APU sequencer byte, preserving the existing layout. Old states restore phase
zero because they did not record it. Regression contracts restore before a
trigger at all four phases for both channels, and verify subsequent PCM edges;
direct core contracts also cover muted output and batched disabled-channel
clocking. CTest registers `gameboy_cgb_pulse_phase_probe_contract` for the
offline tools, with an optional complete paired native matrix.

The follow-up `scripts/samesuite_frequency_reference.py` pins the unmodified
`channel_1_freq_change_timing-cgbDE.gb` from the same v7.0 bundle. It compares
all 16 packed immediate/late PCM observations and repeated explicit pass/fail
protocols against SameBoy 1.0.3, using CGB-E and the same owned boot. Eight
observations run at normal speed and eight at double speed; CGB-D is not
substituted or claimed. The shared capture code checks a frozen completion
signature and captures after protocol completion. Before correction only
observation 10 differed: GBB recorded `0f` and SameBoy `00`. Normal-speed
observations already matched.

`scripts/cgb_pulse_frequency_probe.py` independently isolates the boundary with
both pulse channels, frequency-high writes, frequency-low writes and an
unchanged-frequency high-register control, at both CPU speeds. Each of the 12
cases sweeps 64 write delays, starting from frequency 2044, duty 12.5% and
volume 15. PCM12 is read 12 and 96 CPU T-cycles after each write; NR52 is checked
separately. Timer, interrupts and LCD stay disabled during measurement. Before
correction, only the two double-speed high-register cases differed, at delay
indices 48 and 56; both low-register and unchanged-frequency controls matched.
All observations repeated and both channels agreed after nibble normalization.

CGB-E frequency-high writes now retain the reload collision through the
current NR52-relative 1-MHz interval, with the countdown still anchored to the
original clock edge. Frequency-low writes retain the single-clock collision;
AGB and the other hardware profiles keep their existing path. APU clock phase
now advances at each cycle in the detailed path and by the full span in the
batched path, so window closing is independent of tick granularity and muted
audio. The existing serialized reload flag and clock phase preserve this
window across save/load without a wire-format change.

All 12 authored cases and the pinned frequency observations/protocols now match.
The full SameSuite report improves from 55 pass / 21 fail to 56 pass / 20 fail,
with no previous pass lost; six unsupported revisions and two informational
entries remain unchanged. In particular, the separate AGB frequency-write test
still passes. Direct contracts bracket the window at offsets 0..4 for both
channels, both registers and CGB-E/AGB, using single-cycle and batched ticks.
Save/load contracts restore inside and immediately outside the window.
These remain reference comparisons, separate from physical hardware
qualification and SGB SPC700 audio. The pin is
`tests/fixtures/external-reference/samesuite-frequency.json`; measured before/
after evidence is `tests/fixtures/external-reference/cgb-pulse-frequency.json`.

The opt-in `--lifecycle` frequency matrix now checks 48 additional cases on
the unchanged `b31fff5` core: both channels, both initial CPU speeds and
high/low/unchanged-frequency/no-write operations, following an active retrigger,
a CPU-speed switch, or a switch then an active retrigger. Every case sweeps 64
delays. The no-write operation replaces LDH with three NOPs of equal CPU cost;
it does not touch either frequency register. Initial and per-observation KEY1
witnesses verify actual speed and a cleared prepare bit, independently of the
requested ROM variant. Four-byte PCM12/PCM12/NR52/KEY1 records occupy exactly
C100..C1FF, followed by the C200 guard. Completed logs are frozen before the
LCD is enabled for capture. NR52/DIV are reset for each observation, and switch
cases restore the initial CPU speed before the next reset.

All 192 executions repeated with valid records and requested speed changes.
Six of 48 cases matched SameBoy; 42 differed. At normal speed, retrigger-only
low-register, unchanged-frequency and no-write cases matched for both channels;
the high-register cases differed. All double-speed retrigger-only cases and all
switch cases differed. CH1 and CH2 were identical after nibble normalization.
Even the double-speed retrigger-only no-write control differed at indices 28,
36, 49 and 57: first nonzero immediate/late observations occurred at 49/28 in
GBB and 50/29 in SameBoy. The original 12 cases still match, and their ROMs
remain byte-identical to the recorded pin hashes.

These controls show that frequency-write latch timing alone cannot explain
the lifecycle discrepancies. STOP-transition clocks and retrigger phase need
separate isolation before further corrections. No core timing is changed by
this matrix, no hardware baseline is qualified, and mismatches still return
exit 1. Per-case hashes, differing indices and first differing observations
are recorded in `tests/fixtures/external-reference/cgb-pulse-frequency-lifecycle.json`.
The subsequent `scripts/cgb_pulse_retrigger_probe.py` isolates active restart
timing with equal-cost no-retrigger controls and no frequency writes or STOP
after the measured operation. It covers both channels and CPU speeds, varying
the initial trigger-to-operation gap over 0/1/2/3/8/32 NOPs. Each of 48 cases
samples 64 independent read delays, with constant frequency 2044, duty 12.5%
and volume 15. PCM reads finish 12 + 4*n CPU T-cycles after the second trigger
or equal-cost control; NR52 and KEY1 are recorded separately. Short gaps vary
the trigger's clock phase, while longer gaps also check retained duty position.

Before correction 36/48 isolated cases matched: all normal-speed cases and
all no-retrigger controls. All 12 double-speed active-retrigger cases differed.
For either channel, first nonzero sample indices were:

| Gap in NOPs | GBB before | SameBoy / GBB after |
| --- | --- | --- |
| 0 | 54 | 56 |
| 1 | 54 | 55 |
| 2 | 54 | 56 |
| 3 | 54 | 55 |
| 8 | 46 | 48 |
| 32 | 22 | 24 |

CGB-E active retriggers now use one 1-MHz startup tick followed by alignment
to the NR52-relative clock, retaining duty position. The inactive path still
uses two ticks. AGB retains its previous active delay and frequency-write path;
other revision paths are unchanged. All 48 isolated curves now match and repeat.
The lifecycle matrix improves from 6/48 to 16/48 matches with no previously
matching case lost: every retrigger-only case now matches, and all 32 remaining
differences involve a speed switch. This does not resolve STOP-transition
clocking or qualify physical hardware behavior.

The full SameSuite run retains all 84 statuses: 56 pass, 20 fail, six unsupported
and two informational. All 168 conformance tests still pass. Direct contracts
check both channels, CGB-E/AGB, muted output and single-cycle/batched warm-up;
save/load restores before a retrigger with varied clock and duty phases without
a format change. Before/after hashes, sample differences and case counts are
recorded in `tests/fixtures/external-reference/cgb-pulse-retrigger.json`.
The subsequent `scripts/cgb_stop_apu_probe.py` adds active, configured-but-not-
triggered (`armed`) and powered-off (`off`) APU controls around STOP. Armed
channels are triggered afterward; off controls enable/configure/trigger the
APU afterward. Single-NOP controls keep the initial speed and do not perform
STOP's DIV reset. NOP matches this core's nominal four-T-cycle STOP instruction
path, without assuming equivalence of transition time or clock effects. Each exact
program is compared between cores, at both initial CPU speeds, for both channels and pulse
periods 16 and 28, retaining 12.5% duty and volume 15. The non-power-of-two
period helps distinguish pulse-phase offsets hidden by the period-16 control.

All 48 cases collect 128 independent PCM12/NR52/KEY1/DIV/TIMA/IF tuples, with
TIMA seeded to 0x30 and TAC=0x04 (the slow timer). DIV/TIMA/IF reads finish 60/80/100
CPU T-cycles after PCM. No interrupt is serviced; the LCD remains off until
the complete C100..C3FF log is frozen, with its adjacent C400 guard intact.
KEY1 witnesses confirm initial/final speeds and a cleared prepare bit. Switch
cases restore initial speed before resetting the next experiment. Reports
separate PCM agreement from DIV/TIMA/IF agreement, masking unused IF high bits.

All 192 captures repeat with valid records and speed witnesses:

| Operation / APU during operation | Cases | PCM matches | Timer matches | Complete matches |
| --- | --- | --- | --- | --- |
| NOP, all APU states | 24 | 24 | 24 | 24 |
| Switch, active | 8 | 0 | 0 | 0 |
| Switch, armed | 8 | 8 | 0 | 0 |
| Switch, powered off | 8 | 8 | 0 | 0 |

DIV and low IF trajectories agree in all 48 cases. In every switch case,
all TIMA observations are 0x30 in GBB and 0xB0 in SameBoy, independently of APU
state. PCM agrees when the channel starts after the switch. The active-channel
PCM mismatch is identical across channels; circular alignment on the sample
grid gives these equivalent shifts of SameBoy relative to GBB:

| Transition | Pulse period | Sample shift | Equivalent APU clocks modulo full pulse cycle |
| --- | --- | --- | --- |
| Normal to double | 16 | 4 | 8 modulo 128 |
| Normal to double | 28 | 68 | 136 modulo 224 |
| Double to normal | 16 | 1 | 4 modulo 128 |
| Double to normal | 28 | 9 | 36 modulo 224 |

These are phase equivalences at the post-switch sample resolution, not absolute
transition durations. The witnesses separate timer-transition accounting from
already-active channel phase, but do not establish the exact STOP pause or
which clocks run during it. No CPU/APU timing changes are made in this step.
The core remains `226742c`; evidence and per-case hashes are in
`tests/fixtures/external-reference/cgb-stop-apu.json`. Existing harness budgets
remain unchanged; these longer controls explicitly request larger bounded
budgets. The subsequent instruction-window measurements below resolve the
reference intervals before changing the CPU/APU model.

`scripts/cgb_stop_timing_probe.py` first measured a single STOP/NOP operation and
resumed instruction on the unchanged `9b579d8` core. This is the pre-transition
baseline. The optional reference
adapter's `--pc-clock-window` mode uses public execution callbacks and accumulated
`GB_run` 8-MHz clocks. It records at most eight callback entries, plus KEY1,
DIV, TIMA, PCM12 and BC witnesses. Timestamps identify the API call containing
the callback, not a physical opcode-fetch edge. GBB uses its existing first-PC
witnesses at operation entry and after the first resumed instruction, with
explicit Mooneye completion. Thus an early PC advance alone cannot qualify
as completed resumption. CPU T-cycles and reference 8-MHz clocks stay separate;
the GBB comparison conversion explicitly assumes its current atomic STOP.

All 20 cases repeat, and all register-effect comparisons agree. The ten NOP
controls match in time; all ten switch cases differ. For a first resumed NOP
(or equal-cost INC B), the reference intervals are:

| Transition | Entry to first resume callback | Entry through first resumed instruction | First resume call gap | Later NOP call gap |
| --- | --- | --- | --- | --- |
| Normal to double | 131,088 | 131,096 | 8 | 4 |
| Double to normal | 262,150 | 262,166 | 16 | 8 |

Every value in this table is in reference 8-MHz ticks. Results are identical
with active, armed and powered-off APU states. GBB accounts for only eight
CPU T-cycles across operation plus resumed NOP, equivalent to 12 8-MHz ticks
under its current two-instruction speed partition. NOP-only controls calibrate
to 16 ticks at normal speed and eight at double speed.

The resumed INC B changes B from 0x10 to 0x11 exactly once in both cores, with one
callback per instruction. The two-cycle resumed `LD B,0x11` also agrees in register
effect; its first-resume call gaps are 12/24 ticks for normal-to-double/double-to-
normal, versus nominal 8/16. Together these controls locate a gap equivalent
to one additional machine cycle on the first resumed instruction, rather than
an instruction replay or a permanent new-speed error. Later NOP cadence is
nominal. TIMA still changes from 0x30 to 0xB0 across switches in the reference.

The intervals are consistent with a long new-speed clock interval plus
direction-dependent boundary overhead, but these API observations do not by
themselves prescribe hardware clock gating. No CPU/APU timing or save-state
layout changes are made in this step. Per-case intervals, callback records,
ROM/executable/library hashes and limits are recorded in
`tests/fixtures/external-reference/cgb-stop-timing.json`.

The CGB-E profile (including the `cgb` alias) now stages that transition. After
the old-speed STOP fetch, 131,072 new-speed CPU clocks advance the timer and
peripherals without fetching instructions. A normal-to-double boundary adds
12 new-speed clocks with DIV held; the first resumed instruction adds four
clocks with DIV held in either direction. The boundary model is constrained
by both pulse periods, active/armed/off APU controls and the DIV/TIMA witnesses;
it is an independently authored reference model, not hardware qualification.
The first resumed instruction executes once and subsequent cadence is nominal.
Other hardware revisions retain their existing transition behavior.

Each settling step consumes four CPU clocks, allowing frames and captures to
proceed and interrupt requests to accumulate until resumption. Save-state
version 44 appends the countdown, resumption flag and normalized bus clock;
checkpoints cover the long pause, short boundary and first resumed instruction.
Invalid countdowns reject transactionally. Versions 1-43 remain loadable,
without inventing a transition for their saved atomic STOP.

All 48 STOP/APU cases now match PCM and DIV/TIMA/IF observations, compared
with 24 full matches in the atomic baseline. All 48 frequency lifecycle cases
also match, up from 16 retrigger-only matches; both matrices repeat and retain
channel-pair agreement. All 84 SameSuite statuses are unchanged, and all 168
conformance ROMs pass. The authored ROMs and independently built reference
captures are summarized with hashes in
`tests/fixtures/external-reference/cgb-stop-transition.json`.

The timing probe's version-2 report uses a direct bus clock accumulated at the
actual CPU speed. NOP controls and all 20 register effects still match.
The switch windows are 131,100/262,164 8-MHz ticks through a resumed NOP,
compared with reference API-call boundaries at 131,096/262,166. Those residual
+4/-2-tick differences remain explicit; callback boundaries are not hardware
fetch timestamps. Next resolve that boundary anchoring and validate LCD-on
PPU/bus behavior before extending the staged model to other revisions.
LCD-off PCM fixtures do not validate the LCD-on VRAM/OAM locking behavior
[described in Pan Docs](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md#ff4d--key1spd-cgb-mode-only-prepare-speed-switch).

A private commercial-cartridge follow-up separates fast-startup state from
runtime timing. Super Mario Bros. Deluxe and Shantae both receive the native
DE/HL handoff above when booted through the original reference or the same
GBB replacement image. Correcting fast-startup DE/HL leaves their reviewed
600-interval images unchanged. With the same replacement boot in both cores,
STOP begins at matching elapsed bus clocks, but the first resumed instruction
still finishes four 8-MHz ticks later in GBB. The subsequent LCD/interrupt
schedule diverges further. Repeating the authored 20-case STOP matrix retains
ten matching NOP controls and twenty matching register effects, with the
existing switch-boundary differences intact. These observations locate a
remaining runtime question; they do not establish its hardware cause or
qualify the outstanding screenshots. Running the same boot image also does
not establish identical undefined RAM contents or every peripheral phase.
No fitted frame/time shift or CPU timing
adjustment is accepted as a consequence of the register correction.

The independent `cgb_lcd_startup_probe.py` now narrows that investigation with
24 authored cartridges. Each disables LCD/APU/timer/interrupts, clears its WRAM
log, selects normal or double speed, and resets DIV before enabling `LCDC=87`.
It observes the first two VBlanks or mode-2 conditions either by polling with
IE/IME disabled or by an interrupt handler. The shared logger records a BC work
counter, LY, STAT mode, IF low bits, DIV and KEY1 speed. Handler/logging time is
part of the workload; these are not physical edge timestamps. Three pre-enable
NOP delays vary the DIV phase without fitting an offset between cores.

The pinned reference comparison repeats every capture twice and checks the
frozen log at completed PPU frames 4 and 8:

| Observation | Normal speed | Double speed |
| --- | --- | --- |
| VBlank polling | 6/6 match | 6/6 match |
| VBlank IRQ | 6/6 match | 6/6 match |
| STAT mode-2 polling | 6/6 match | 6/6 match |
| STAT mode-2 IRQ | 0/6 match | 6/6 match |

All 48 comparisons repeat and satisfy the authored completion, LY/mode,
request/acknowledgement and speed constraints; all logs remain frozen. In the
normal-speed STAT IRQ cases, GBB records BC counters 17/25 while the reference
records 16/24, across all three delays and both checkpoints. Other recorded
fields agree. The tool therefore returns failure, with `qualification=false`;
its offline tooling tests do not certify reference parity. Evidence and source
fingerprints are in
[`cgb-lcd-startup.json`](../tests/fixtures/external-reference/cgb-lcd-startup.json).
Polling agreement at this sampling granularity does not prove identical
request-edge timing. Next distinguish a first mode-2 request-edge shift from
CPU interrupt-recognition timing with a finer request/dispatch phase sweep.
No CPU/PPU timing, commercial screenshot baseline or release gate changes are
made on the strength of this counter difference.

The finer `cgb_stat_request_phase_probe.py` uses thirteen post-enable CPU-NOP
delays for separate primary IF, STAT-mode and LY reads. The common delay is
432 PPU dots before the variable NOPs and the read instruction; every variable
NOP adds four CPU clocks (four dots normally, two at double speed). Later
fields in a sample are separate reads at later times, not a simultaneous PPU
snapshot. Four further controls assert software STAT IF with LCD and STAT
sources disabled and IE/IME already armed; the first handler records a
foreground BC counter and an explicit handler guard. They cannot complete
through the foreground path without actually servicing the interrupt.

Before correction, 82/86 comparisons matched the pinned reference. All primary
LY/mode samples and all eight software-request controls agreed, but four
double-speed records differed in IF. For the primary IF sweep, the reference
first exposed STAT at phase 7, while GBB exposed it at phase 8. The other
three differences were later IF reads within records. At normal speed both
primary IF sweeps first exposed it at phase 2.

This exposed a concrete accounting error, independent of STAT arbitration:
`MemoryBus::tick` rounded every double-speed batch down separately. An IF read
advances `3 + 1` CPU clocks, so those calls produced only one PPU/cartridge dot
instead of two. Peripheral conversion now carries the fractional dot using
the existing 8-MHz normalized bus clock. The APU retains its separate alignment
phase; CPU timer/serial clocks are not rescaled. No save-format change is
needed. CGB0, CGB-C, CGB-E and the alias have direct instruction/split-tick,
save/load, warm-reset and cold-initialization contracts. The added instruction
contract rejects the pre-fix implementation.

After correction all 86 comparisons repeat, satisfy the authored constraints
and match, including the phase-7 double-speed IF sample. Evidence is recorded
in [`cgb-stat-request-phase.json`](../tests/fixtures/external-reference/cgb-stat-request-phase.json).
The original 48-comparison LCD-startup probe still matches 42/48: its six
normal-speed STAT IRQ counter differences remain. Neither this software
reference agreement nor the matching software requests qualifies every
hardware-generated interrupt-recognition boundary. Next measure first-vector
entry across different foreground instruction alignments; do not compensate
the commercial screenshots with a frame offset.

DIV/APU edges are dispatched at their timer-cycle boundary rather than being
queued until the end of a bus batch. The APU also models the hardware rule that
enabling it while the DIV/APU input is high skips the first falling-edge event;
the pending phase is retained in save states. This is covered by the core timer
tests and the corresponding SameSuite DIV-trigger ROMs. A suppressed first edge
is also treated as a non-length step when NRx4 enables a length counter: the
one-tick counter receives its extra clock and is reloaded by a simultaneous
trigger. This matches SameSuite's DMG `div_write_trigger_10` case; the ordinary
two-tick high-start case remains covered separately. The CGB-E/AGB inactive
square-channel path uses the NR52-relative alignment described above, including
the long-period `channel_[12]_volume_div` cases. CGB-E active restarts use the
clock alignment described above; other profiles retain their established timing.

Square duty writes now use a latched duty value: writes made while a channel is
active take effect at the next waveform boundary, while writes made while it is
inactive are applied for the next trigger. The latched and pending values are
stored in save-state version 19, and trigger suppression plus the
CPU-to-APU half-cycle phase are stored in version 20, so restoring during a duty
transition, period reload, or speed-switch half-cycle remains deterministic.
The CPU-to-APU phase is stable during normal-speed execution and advances only on alternating CGB
double-speed half-cycles; this also works when bus ticks are split across
individual CPU accesses.

Frequency writes that land on a waveform reload now update the active period at
that boundary; otherwise the current countdown is preserved. Revision-specific
restart and envelope-glitch behavior remains tracked separately, while the
double-speed 1 MHz phase boundary is now covered by the CGB contract tests.
The current implementation preserves the existing audio regressions while
covering the stable startup, divider, reload-boundary, and speed-switch timing
cases.

The mode-3 timing model now carries the hardware distinction needed by these
edge cases: DMG and early CGB revisions re-sample SCY during both bitplane
fetches, while CPU GBC D and later use the tile-name sample only; CGB writes
also pass through the documented two-T-cycle latch. The in-flight SCY latch is
serialized so a restore cannot change a partially fetched tile. Object
cancellation now invalidates both the queued pixel and its cancellation
deadline, preventing stale output-pipeline state from leaking into a later
LCDC transition. The remaining revision-specific framebuffer references are
kept as diagnostic fixtures until the CPU C/D profiles are fully matched
pixel-for-pixel.

CGB HBlank DMA now consumes each HBlank edge at dot granularity. Previously a
large peripheral tick could collapse multiple PPU HBlank notifications into one
bitmask, causing one or more requested 16-byte blocks to be skipped. The core
regression suite covers a batched tick that crosses two HBlanks and verifies that
both blocks are copied while the transfer remains active for the requested count.
Starting HBlank DMA with the LCD disabled now performs exactly one immediate
block, matching the CGB register behavior; cancellation leaves the inactive
transfer status at `0x80` and does not copy a second block. HDMA source and
destination low nibbles remain masked by the register write path.

PPU VRAM arbitration follows the internal pixel-transfer boundary rather than
the one-dot-later CPU-visible STAT mode. This closes the boundary where a CPU
write could otherwise land after the fetcher had claimed VRAM but before STAT
reported mode 3. The contract suite now checks this separately from the
existing OAM handoff behavior.

The external runner keeps a full per-case log beside generated captures and
selects the actionable result line for the summary table. This makes timing
failures distinguishable from timeouts and preserves the register/video/audio
state printed by the runner for the next accuracy investigation.

For a focused timing investigation, the runner can emit one record after each
CPU step. `--trace-apu PATH` records the APU registers, divider, PCM12/PCM34,
and program counter; `--trace-ppu PATH` records LCDC/STAT, LY/LYC, scroll and
window positions, VRAM bank, IF, and the program counter. The same ROM can be
run through `scripts/differential_test.py` with two runner-compatible
executables to compare result status, traces, or `--frame` output and produce
a PPM difference image.

Machine-test failures also include a structured `RESULT` record with the
expected and observed Mooneye registers plus the first result-buffer bytes.
This is especially useful for AGE ROMs, whose detailed observations are left
in memory rather than sent over serial.

Window comparator positions are normalized at the visible left edge for
`WX<7`, including writes made while the current window tile is still queued.
The core suite now exercises every `WX=1..6` value with a distinct first-tile
column pattern, guarding the visible-edge comparator and source-column mapping
independently of the external framebuffer fixtures.
The `WX=6` handoff is covered by the exact Mealybug reference in the visual
release gate; the core `WX=1..6` loop independently checks the visible-edge
source-column comparator for every off-screen-left value.

For timing investigations, set `GBB_TRACE_WX` to a file path before running an
emulator or test runner (or set it to `1`/`stderr` to write to standard error).
The opt-in trace records each visible mode-3 dot together with `LY`, `WX`,
output position, window source position, fetch state, activation/retrigger
state, and window cancellation/resume events. It is disabled by default and
has no output or file side effects unless the variable is set.

Run the exact CI baseline locally with:

```sh
cmake -S . -B build-conformance \
  -DGAMEBOY_BUILD_SDL=OFF \
  -DGAMEBOY_TEST_ROM_DIR=/path/to/game-boy-test-roms-v7.0
cmake --build build-conformance
ctest --test-dir build-conformance -L conformance --output-on-failure
```

Run only the exact framebuffer comparisons with:

```sh
ctest --test-dir build-conformance -L visual --output-on-failure
```


The first-vector follow-up (`scripts/cgb_stat_vector_probe.py`) records BC and
the interrupt's stacked return PC before terminating the first handler. Its
first vector instruction copies B to A; a jump to the terminal logger leaves
BC and the stacked address unchanged. The logger then pops that address into
DE. DIV, LY, STAT, IF and KEY1 are read sequentially afterwards: they are not
simultaneous edge timestamps. Completion is reachable only through the handler.

The public evidence in
`tests/fixtures/external-reference/cgb-stat-vector.json` covers 64 authored
cartridges: hardware mode-2 STAT or software IF with LCD/STAT sources off,
`INC BC; JR` or the original `INC BC; LD A,D; OR A; JR NZ` foreground,
eight post-trigger NOP phases, and both speeds. The same owned boot and
cartridges run in GBB and pinned SameBoy 1.0.3, with two takes per core at
completed PPU frame 4. All observations repeat and satisfy the authored
structural constraints. Exactly 48/64 comparisons match: all 32 software
controls and 16/32 hardware STAT cases. Nine normal-speed and seven
double-speed hardware cases differ, exclusively in BC and/or the stacked
return PC. In particular, the original normal-speed phase-zero loop preserves
the earlier BC=17 versus 16 distinction, with return PCs 0x1005 versus 0x1004.
The earlier matching double-speed loop therefore did not establish parity
across foreground alignments.

These architectural witnesses narrow the remaining investigation to hardware
STAT request/recognition relative to CPU instruction boundaries. They do not
separate sub-instruction request timing from interrupt sampling, or establish
which implementation matches physical hardware. The next useful control is
an equal-cost foreground IF-read sweep around those same boundaries, followed
by comparison of the internal request edge and interrupt sampling against the
reference. No CPU/PPU timing, commercial screenshot baseline or release gate
has been changed on this evidence alone. The research CLI retains exit 1 and
`qualification: false` for the measured mismatch.


The complementary `scripts/cgb_stat_boundary_read_probe.py` disables service
without changing setup duration: EI is replaced by a four-cycle NOP while IE=2
is retained and the initial DI remains effective. It unrolls the two foreground
patterns with taken JR +0 instructions, preserving nominal timing and register
and flag effects. Three loop counts around `floor(452 * speed_factor / loop_cost)`,
eight post-LCD NOP phases and every instruction slot define a common grid;
there are no per-core offsets or fits. The primary IF read starts at the end of
that prefix. Later observations record BC, STAT, LY, IF, DIV and KEY1; these
reads happen sequentially and cannot be interpreted as a simultaneous snapshot.

All 288 normal/double-speed comparisons match pinned SameBoy. Every case has
two repeatable captures per core at completed PPU frame 4, with 1,152 raw states
individually checked against the analyzer and source ROM hashes. At each speed,
19 primary reads report no STAT request and 125 report a pending STAT request;
the sweep therefore exercises both sides of the observable transition. Exact
BC counts validate prefix execution. Source fingerprints and all observations
are recorded in
[`cgb-stat-boundary-read.json`](../tests/fixtures/external-reference/cgb-stat-boundary-read.json).
The paired CLI exits 0 for this measured scope, retaining `qualification: false`.

This strengthens the CPU-visible IF-read controls but does not resolve the
16/64 first-vector differences. A CPU read consumes time and is sampled at a
bus phase; agreement can conceal a difference between physical request-edge
and read-sampling phases. The next diagnostic should anchor the accepted LCDC
write, first internal STAT request and interrupt dispatch on the same clock
axis, explicitly separating instruction callback boundaries from bus-access
phases. No CPU/PPU timing, private screenshot baseline or publication gate was
changed by this experiment; the unresolved release validation stays on hold.


The common-clock follow-up (`scripts/cgb_stat_clock_probe.py`) anchors both
cores immediately before the authored instruction at PC=0x1000. Every event
uses normalized 8-MHz clocks relative to that boundary; no offsets are fitted.
The existing GBB control-write observer timestamps accepted LCDC writes.
The separate pinned SameBoy internal-ABI adapter reads `cycles_since_run`
inside its LCD-status callback and adds the sum of preceding `GB_run` clocks.
Read/write/execution callbacks and instruction-step boundaries observe IF
without advancing time. An IF rise is reported as
`(last_clear_observation, first_pending_observation]`; callback observations do
not claim to locate the physical PPU edge within that interval.

The 64 earlier cases plus a pure-NOP IRQ calibration at each speed produce
66 comparisons and 396 bounded traces. Two observer-enabled runs per core
repeat. Final registers, the WRAM witness, normalized clock and serialized
state fingerprints agree with an observer-disabled run in every case.
SameBoy serializes an unused host-initialized RTC epoch for these ROM-only
cartridges. Only its eight timestamp bytes are masked in the copied serialized
buffer before fingerprinting; the emulator's timestamp and all other state
are untouched. An independent eight-run inspection found that this field alone
varied before masking. GBB fingerprints its entire serialized state.

The observed LCD-write phase difference is four CPU clocks at both speeds:

| Event, relative 8-MHz clocks | GBB normal | SameBoy normal | GBB double | SameBoy double |
| --- | ---: | ---: | ---: | ---: |
| Accepted LCD-enable write | 40 | 32 | 20 | 16 |
| NOP first-pending IF interval | (936, 944] | (928, 936] | (920, 924] | (916, 920] |
| NOP dispatch start | 944 | 936 | 924 | 920 |
| NOP dispatch end | 984 | 976 | 944 | 940 |
| NOP stacked return PC | 0x1075 | 0x1074 | 0x10E6 | 0x10E5 |

All 34 hardware cases show the same accepted-write separation. In the NOP
calibration, request intervals relative to the accepted LCD write agree:
(896, 904] normally and (900, 904] at double speed. Both cores begin service at
the first pending NOP boundary and take 20 CPU clocks for dispatch. In the
original normal-speed phase-zero loop, the reference is already pending at
relative clock 936, while GBB is still clear at 936. GBB executes another
`INC BC`, reaches BC=17 and dispatches at 952; SameBoy dispatches at 936 with
BC=16. Their intervals are disjoint on the shared instruction-origin axis.
This is direct evidence of a request-visibility separation preceding dispatch,
so a dispatch-only correction would not address the observed sequence.

The first-vector opcode callback is deliberately separate: GBB calls it after
the opcode fetch cycle, whereas SameBoy calls it before flushing that fetch's
pending cycle. In the NOP calibration those callbacks occur at 992/976 normally
and 948/940 at double speed. These numbers must not be compared as matching
physical-fetch phases or used to add another arbitrary timing compensation.

Exactly 48/66 architectural witnesses match: every software-request control
matches, the original 16 hardware mismatches persist, and both NOP return PCs
differ by one. The paired tool retains exit 1 and `qualification: false`.
Source hashes, per-case summaries and representative full timelines are in
[`cgb-stat-clock.json`](../tests/fixtures/external-reference/cgb-stat-clock.json).
The LCD accepted-write phase is now the concrete correction target, with bus
read-phase controls required alongside it: prior CPU-visible IF-read agreement
cannot independently certify asynchronous request timing. The next step is to
validate LCDC write timing across instruction forms and coordinate any fix with
IO read sampling and conformance tests, rather than shifting STAT edges alone.
No production CPU/PPU timing, private baseline or release gate has changed;
publication remains on hold.


The subsequent LCD bus-phase experiment tests four write addressing forms
against the same pinned Core, plus three IF-read forms padded before the read
to have the same 16-clock duration and final memory cycle. All eight write
cases expose a four-CPU-clock accepted-write separation; all 78 read cases and
52 cross-form relations already agree. The authored cartridges contain no
proprietary logo or artwork. Their source and before/candidate observations are
in [`cgb-lcd-bus-phase.json`](../tests/fixtures/external-reference/cgb-lcd-bus-phase.json).

A general native-CGB IO experiment sampled IO at the start of its final cycle,
paired read and write changes, and retained the existing interrupt stack-write
phase. It matched all eight writes, all 78 reads, all 66 first-vector cases and
all 48 LCD-startup comparisons. The 4,928 hardware-model cases had zero
regressions. However, the broader validation rejected it: one of 271 public
contracts failed because the DMA snapshot before RET was no longer at the
recorded boundary, and a previously exact private title comparison diverged
at all three capture checkpoints. No expected results were relaxed to make
these changes pass.

The private regression persists after applying the same diagnostic startup
reset to both cores (APU off, LCD restart, DIV reset, explicit JOYP/IE/IF). This
is a diagnostic change to initial conditions, not a replacement reference or
an approved baseline. Under that control the previous CPU gives three exact
images; the general IO and PPU-read variants differ by 52, 374 and 329 pixels.
A narrower LCD/IF-only variant restores those three exact images but matches
only 79/86 previously passing request/read-phase controls. Keeping the STAT
and LY read changes matches 86/86 but retains the private regression. Thus the
observed LCD-write separation alone does not establish a safe correction of
the coupled CPU/PPU interface. Early-write/read timing that is correct for the
first mode-2 witness is insufficient evidence for later STAT/LY polling.

The experimental IO timing changes were reverted. The general and two narrowed patches
are retained under `tests/fixtures/research/` solely to reproduce these rejected
experiments; they are never compiled by the build. The public fixture explicitly
sets `candidate_accepted: false` and records the rejection. Private screenshots,
ROMs, original boot firmware and private baseline hashes are not included.

The rejected candidate's full private run completed all 100 ROMs and 300
captures and differed from the approved baseline at 45 snapshots across 26
ROMs. Its initial reference image counts used the unsynchronized helper and
are superseded by the capture correction documented below; they do not
validate production HEAD. Original-boot handoffs also expose cartridge-dependent DIV values that
our fixed fast-start state does not reproduce, but the uniform-startup control
shows that startup differences alone cannot excuse the new runtime regression.
Ordinary HBlank/VBlank STAT and LY controls remain useful follow-up coverage,
retaining the existing first-line controls and private counterexample. The
release gate remains on hold and its baseline is unchanged.


A separate native interrupt-fetch correction resolves the architectural
mismatch without moving IO accesses or PPU edges. This core samples bus data
at the end of a fetch cycle. When a native-CGB request arrives during that
cycle, it now discards the prefetched opcode, restores its original PC for the
stacked return address, and consumes the fetch as the first four of the twenty
entry clocks. It does not execute that instruction or report it in executed
CPU history. Existing monochrome/compatibility recognition and interrupt
priority arbitration remain unchanged. No new persistent CPU state or save
version is needed. A host-only IRQ observer records the recognition point and
whether the fetch was already consumed; it does not alter emulation.

The final paired runs match 64/64 vector cases, 66/66 common-clock witnesses
including both NOP calibrations, 48/48 LCD-startup cases, 86/86 request-phase
controls and all 78 equal-cost read cases. The eight write-form architectural
witnesses also match, while the raw internal LCD-write phase separation remains
visible. Eighteen common-clock cases recognize the request after a discarded
fetch; all other cases retain their earlier recognition point. In the normal
phase-zero example, both dispatch intervals are 936..976 relative 8-MHz clocks
and both stack PC=0x1004 with BC=16. GBB observes the request during its fetch
at 944; the reference begins with it pending at 936. Those sample/callback
phases are explicit, not fitted offsets. Forcing all internal bus timestamps
to match is unnecessary for matching the architectural event.

Direct CGB0/CGB-C/CGB-E/alias tests cover STAT and timer requests during the
fetch at both native speeds, plus compatibility controls. They verify the
20-clock entry, single stacked original PC, untouched BC, excluded discarded
instruction, observer-disabled equivalence and save/load replay. The old
recognition algorithm fails all sixteen native boundary witnesses. CLI history
also excludes the discarded opcode. The hardware matrix retains 4,928 cases
with zero regressions; the full headless contracts validate the final build.
The general IO alternatives above remain rejected; the narrower IRQ correction
also preserves the private uniform-startup counterexample at three exact
snapshots. Historical before/candidate records remain in the fixtures.

The private elapsed-clock reference helper had a separate capture defect:
it wrote pixels before synchronizing SameBoy's deferred PPU work. Reading LY
only while subsequently printing metadata was too late. The public adapter
`scripts/sameboy_elapsed_capture.c` now flushes that work before writing pixels.
An independently authored ROM reproduces 47 changed pixels at one of eight
fixed clock targets, with unchanged elapsed clocks and legacy metadata and
two repeatable synchronized captures. Five malformed target lists fail closed.
This is a capture correction, not a time shift or change of palette. All 45
commercial reference targets were rerun twice with identical target/actual
clocks, PC, LY and LCDC to the unsynchronized run. The earlier unsynchronized
image-match counts are superseded.

With the retained fetch correction and synchronized reference, all 100 private
ROMs complete their 300 captures. The approved baseline still differs at 45
snapshots across 26 ROMs. Thirty now match the independent reference exactly;
fifteen remain unresolved across ten ROMs. These are private-input checks,
not publicly reproducible conformance results. An already-unresolved Robopon
capture changes from four to twelve differing pixels at the same reference
clock; it remains unqualified. No private baseline was updated and publication
remains on hold. Next isolate the remaining startup/peripheral-state and
framebuffer differences, retaining original-boot handoff evidence and the
synchronized capture anchor. Matching this focused IRQ scope does not qualify
those remaining commercial snapshots or the release as a whole.

The next controlled comparison uses the same independently authored boot in
both cores for the nine remaining CGB ROMs, at the fourteen unresolved clock
targets. Every target repeats twice in each core; PC, AF, BC, DE, HL, SP and
visible DIV/LCDC/LY agree at handoff. This does **not** establish identical
hidden peripheral or uninitialized memory state. Robopon's twelve-pixel
disagreement disappears under this startup control. The other thirteen captures
still differ, including the five-frame Conker and two-frame Bionic Commando
drift. Thus matching those handoff registers alone does not explain the
remaining differences. The separate SGB Donkey Kong case is excluded from this
native CGB comparison. These private checks neither replace the original-boot
results nor reduce the release's fifteen unqualified snapshots; its approved
baseline remains untouched.

`cgb-elapsed-anchor.json` records a public calibration using only the authored
frame-anchor ROMs and owned boot. Five fixed elapsed-clock samples, both CPU
speeds, optional LCD-enable delay and two takes per core produce eighty
captures. Fourteen of twenty paired images match exactly. All twenty agree on
LY and completed-frame count; none uses a fitted clock or frame offset.

Three differences retain first-frame presentation after LCD enable. For the
normal/no-delay case at 900,000 clocks, the bottom thirty rows differ (4,800
pixels); at 900,512 clocks, 4,755 pixels differ. The double/delayed case at
1,200,000 clocks differs at 15,365 pixels. Inspection of the pinned reference's
`GB_display_vblank` shows that it clears first-frame presentation output at
the first VBlank after enable. GBB keeps the preceding framebuffer contents.
This reference presentation behavior must be distinguished from the deferred
PPU synchronization defect already fixed in the adapter.

The other three differences each involve two adjacent pixels at an active
drawing boundary: normal/no-delay at 1,600,000 clocks (x=37..38, LY=111),
normal/delayed at 900,000 clocks (x=5..6, LY=16), and double/no-delay at
2,000,000 clocks (x=27..28, LY=98). The first and last occur after six and eight
completed frames respectively, so initial presentation cannot explain them.
Their cause remains unqualified. The new probe exits 1 for the recorded
14/20 result; a successful capture or repeatable mismatch never qualifies
parity. CPU/PPU timing and capture contents are unchanged in this investigation.
Next isolate pixel-emission and palette-write phases with authored, steady-state
controls, retaining first-frame presentation as a separate witness before
revisiting the commercial mismatches. No release or baseline update is justified
by these controls alone.

The follow-up `cgb-pixel-frontier.json` expands this to 238 paired visible-row
samples over 34 authored ROMs. Thirty-two first-frame controls vary native
speed, all SCX fine-scroll values and marker red=1/2. Both colors are written
before LCD enable. Every sample remains before the first normal VBlank, so the
VBlank palette handler has not executed. Two steady-state controls retain the
earlier normal/speed-switched marker transitions. Seven fixed absolute clock
targets per ROM are repeated twice per core (952 captures). Actual elapsed
clocks, LY and completed-frame counts agree in every paired sample.

Forty-four rows match because neither core has emitted a pixel yet. Four
samples show a one-pixel reference lead where only the reference has started
drawing; 190 show a two-pixel lead. Both initialized colors produce identical
frontier positions within each core. All fourteen steady-state samples retain
the two-pixel lead. Thus active palette writes, first-frame presentation at
VBlank and a particular fine-scroll setting are unnecessary to reproduce this
raw framebuffer difference. These observations do not establish which core
matches hardware or separate LCD-write, line-start and pixel-output phases.

An isolated experiment changed only native CGB `startup_delay_` from 12 to 10
dots. It retained the 44 matching rows, but all other 194 still differed by
one pixel. It also failed the existing CGB contract with `Save state contains
invalid PPU timing state`: the earlier transfer completion produces timing
outside the current serializer's accepted range. The PPU timing contract alone
passed, illustrating why a single focused contract is insufficient. This
candidate was rejected without changing the serializer to accommodate it.
The public patch and required base hash preserve the experiment; production
source, the normal build library and private baselines were never modified.

The next target is to measure first pixel, last pixel and mode-3 VRAM/palette
access boundaries in one authored witness. That can distinguish raw output
phase from CPU-visible transfer length before attempting another correction.
The original fifteen private screenshots remain unqualified and release
publication remains on hold. A closer pixel frontier alone cannot qualify
save-state behavior or the release.

The combined `cgb-pixel-access.json` witness now measures actual executed
VRAM and BG-palette reads/writes alongside the pixel frontier and CPU-visible
STAT mode. It covers native CGB-E at both speeds, ordinary line-one mode-3
entry/exit, eleven phases per boundary and four access operations (176 ROMs).
The tile and palette color under test are unused by the constant red marker.
Read results come from CPU A after the instruction; write acceptance comes
from the raw stored byte. Host reads never attempt the tested write. All
clocks are normalized 8-MHz values relative to the same PC=1000 boundary.

An initial quiet-NOP calibration failed closed: intermediate reference LY/STAT
reads forced incremental rendering instead of its unobserved batched path.
At normal/end/VRAM-read pad170, final registers, output frontier and visible
bytes agreed, but three copied serialized bytes differed (`fetcher_y`,
`last_tile_data_address` and `last_tile_index_address`). These renderer fields
are not excluded from the state comparison or assumed harmless. The owned ROM
builder and failed calibration fingerprints preserve this counterexample.

The accepted measurement protocol uses ROM-authored STAT reads at equal cost
to three NOPs, preventing whole-transfer batching in both snapshot and end-only
runs. Both forms restore A=91 before the tested access. Each case runs twice
with snapshots and once end-only in each core, then repeats the executed-access
check with equal-duration NOP padding and no intermediate host snapshots.
All 176 cases repeat and retain identical final serialization within each
core (only the unused reference host RTC timestamp is masked in the copied
buffer). Every NOP control returns the same access result as its polling form.
This is 1,408 executions, with no production CPU/PPU changes.

Before the native access correction, the cores agreed on 166 executed results
and differed on ten. Each entry
below represents a read/write pair:

| Speed | Boundary | Access | GBB | Pinned reference |
| --- | --- | --- | --- | --- |
| Normal | Mode-3 entry | VRAM | blocked | allowed |
| Double | Mode-3 entry | VRAM | blocked | allowed |
| Double | Mode-3 entry | BG palette | blocked | allowed |
| Normal | Mode-3 exit | BG palette | allowed | blocked |
| Double | Mode-3 exit | BG palette | allowed | blocked |

For example, the normal VRAM-read pair executes over clocks 1088..1104.
GBB returns FF; the reference returns the initialized A5. The normal palette
write at 1432..1456 stores 91 in GBB but retains 03 in the reference, even
though both report mode 0 at the ending snapshot. The double-speed palette
exit pair occurs at 1420..1432. These are executed instruction results, not
inferred access rules based only on a sampled STAT mode. First/last pixel
brackets are retained alongside them; their instruction-sized intervals must
not be represented as exact per-dot edges.

All full-window pixel and mode timelines still differ somewhere. The paired
CLI therefore exits 1, independently of the 166 matching access results.
Matching the reference does not alone establish hardware correctness. The next
implementation target is native VRAM-entry and BG-palette entry/exit sampling,
with read/write symmetry, speed and save/load controls retained. Object-palette
accesses, other CGB revisions and broader fine-scroll/window/sprite effects
remain outside this witness. The fifteen private release screenshots and
publication hold are unchanged; no baseline refresh was performed.

The retained correction resolves those ten executed-access differences without
changing the pixel pipeline or interrupt dispatch. Native CGB CPU VRAM reads
and writes still reach the selected bank at the ordinary dot-80 handoff, while
direct/debug and compatibility arbitration keep their existing rules. CPU
FF69/FF6B data accesses now sample before their last machine cycle; all four
clocks of that cycle remain in the instruction. Normal-speed palette entry
also respects the internal transfer gate before STAT's visible mode bits
change; double speed retains the visible-mode gate at this earlier sampling
phase. Blocked writes still increment and wrap their index. Diagnostic IO
writes remain recorded exactly once at the actual CPU access phase.

The new full paired run matches 176/176 executed BG-palette/VRAM results on
CGB-E, with repeated snapshots, identical end-only serialization and equal-cost
NOP access controls. Additional end-only model substitutions match 176/176 each
on CGB0 and CGB-C (528 total paired access cases). The frozen fixture retains
the previous source revision, initial ten mismatches and original summary.
Local CPU witnesses add both BG/OBJ palette ports, indices 2/63, both speeds,
entry/exit points and full serialized replay on CGB0/CGB-C/CGB-E/the CGB alias,
plus the AGB0/AGB startup-compatibility profiles (600 native witnesses).
Separate monochrome/compatibility witnesses preserve their handoff behavior.
The independent executed-access grid directly measures BG data; OBJ uses the
shared palette gate and has local CPU/save-state coverage rather than a separate
independent matrix. No persistent state field or save-state version is added.

The 4,928-case model matrix reports zero new regressions. All 100 private ROMs
complete their 300 captures, with every pixel hash and capture metadata row
identical to the previous core. This preserves the existing independent result
of thirty exact reference matches and fifteen unqualified screenshots across
ten ROMs among the forty-five baseline changes. The twenty elapsed-clock and
238 pixel-frontier paired rows also remain identical after rerunning their
complete grids; their earlier source hashes are retained explicitly.
All 274 selected public headless contracts pass with no skipped tests. The
expanded native/compatibility unit contract also passes; relinking it against
the previous CPU/PPU/bus implementation fails 504 access/IO-trace assertions.

An additional end-only startup sweep shifts the authored schedule by the
shortened 452-dot first line, using `startup_scenarios()` ROMs in CGB-E.
Before/current/reference runs total 528 executions over 176 cases. The initial
core matched 166; the ordinary-line correction matched 174. The remaining pair
was normal-speed VRAM read/write at startup pad12 (dot 80): GBB returned FF or
retained A5 where the reference read A5 or stored 5A. These differences predated
the ordinary-line correction; its historical results remain in the fixture.

A separate CPU startup exception now allows those two accesses at normal
speed, while retaining double-speed blocking, direct/debug arbitration and
ordinary-line behavior. All 176 startup access results now agree on CGB-E;
additional end-only substitutions match 176/176 each on CGB0 and CGB-C.
The local contract adds 144 startup witnesses over both banks, both speeds,
dots 79/80/81, reads/writes and serialized replay on all six native profiles.
Six additional DMG/MGB/CGB compatibility controls retain startup blocking.
Disabling only the new startup exception makes 24 native assertions fail.
These are startup-compatibility checks for the AGB profiles, not independent
AGB hardware validation. CPU clocks and the renderer remain unchanged.
The repeated startup snapshots equal each core's end-only serialized state,
and all 176 equal-cost padding controls agree. After this startup correction,
the 4,928-case hardware matrix still has zero new regressions; all 300 private
captures and their metadata, twenty elapsed-clock rows and 238 frontier rows
remain identical to the preceding correction. All 274 selected public
headless contracts pass again with no skipped tests.

The mode/pixel timelines are still different, so the combined research CLI
continues to exit 1 despite matching every executed access. The release remains
on hold with its baseline unchanged. Next isolate ordinary-line
pixel-emission phase while retaining the matching access gates as constraints. Moving output or shortening mode 3
cannot be justified by the access results alone.

The follow-up `cgb-pixel-phase.json` brackets first/last pixels and STAT
mode-3 entry/exit on startup line zero and ordinary line one. Eighty owned
ROMs vary both CPU speeds, all eight background fine-scroll values, two
post-enable polling phases, left/middle windows, and left/middle transparent
objects with OBJ display enabled or disabled. Background and window controls
have empty OAM; all setup happens while LCD is off. The unused tile/palette
sentinels and red/white frontier encoding remain unchanged. These are pixel
and STAT observations, not additional executed VRAM/palette access sweeps.

All eighty cases repeat and preserve complete end-only serialization within
each core. Four equal-cost LDH-versus-HL STAT polling controls also preserve
LY/mode/frontier at all 242 shared clock snapshots, with repeat and end-only
checks. The full protocol takes 492 executions using the existing bounded
adapters and pinned SameBoy 1.0.3. Edge intervals are open-left/closed-right
in elapsed 8-MHz clocks, with no fitted offset. Frontier differences use only
joint samples on the same visible line, with both cores actively drawing.

For all sixteen empty-OAM background cases at normal speed, the reference
leads by four interior pixels on startup and two on line one. The sixteen
double-speed cases show leads of two and zero respectively. This does not
establish a universal pixel delay: first-line behavior and CPU speed must be
kept separate, and the earlier elapsed-clock/steady-state controls remain
independent constraints.

The object controls isolate two further disagreements. In all sixteen paired
controls, reference startup edge records with an enabled transparent object
equal empty-OAM records; GBB's do not. On ordinary line one, all sixteen
reference disabled-OBJ edge records equal enabled-OBJ records. GBB instead
matches empty OAM in all sixteen. This supports investigating native CGB
object fetches separately from display enable and from startup OAM selection;
it is software-reference evidence, not independent hardware validation.

No complete pixel or mode timeline agrees across both lines in any of the
eighty cases. The new research CLI therefore exits 1; malformed/incomplete or
observer-dependent measurements exit 2. Public contracts check the retained
disagreements, live two-line edges, polling-form controls, provenance and
fail-closed validation. Production timing, saved state and the private release
baseline were unchanged by that initial measurement. The executed-access
follow-up below isolates native OBJ-disabled fetch scheduling.

The executed-access follow-up, `cgb-object-access.json`, tests 512 owned CGB-E ROMs:
both native CPU speeds, left/middle transparent objects, SCX 0/7, VRAM reads
and writes at eight ordinary-line completion dots (244..272), and four display
histories. These keep OBJ off/on, disable it during the fetch window, or enable
it after the fetch. Equal-cost ROM-authored STAT polls preserve a common clock
schedule. Actual access bytes are compared, including reference boundary reads
of `00`; that value is retained rather than classified as a normal accepted
or blocked sentinel. Two observed takes and an end-only take per core check
complete serialized-state equivalence, for 3,072 executions.

The original implementation matched 402/512. A broad candidate also disabled
native OBJ-off cancellation and matched 488/512, but introduced four new
double-speed read/write disagreements at dot 264. It was rejected. The public
patch, base-source hashes and four counterexamples preserve this experiment;
it is not part of the build. Removing the cancellation behavior without also
resolving the transfer boundary is not a validated correction.

The retained change is narrower: ordinary native CGB fetch scheduling and
object-data gathering no longer depend on display enable. Monochrome and CGB
compatibility arbitration, startup selection, and OBJ-off cancellation remain
unchanged. It matches 466/512, fixing 64 access results without a newly
mismatching case. The four histories now match 122/128 (off), 122/128 (on),
100/128 (disable-during) and 122/128 (enable-after). The remaining 46 results
remain explicit disagreements, so the access research CLI still exits 1.

The repeated 80-ROM pixel-phase sweep now has identical ordinary-line
enabled/disabled edge records within each core for all sixteen object
controls. Its original observations and source hashes remain under
`historical_before`; startup and cross-core pixel/mode differences remain
unqualified. Local native lifecycle witnesses cover six profiles, both speeds,
left/middle objects, six ordinary-line dots, pending-fetch save/load replay,
late enable and warm reset (144 pairs). Their startup histories are identical
to isolate ordinary-line behavior. The previous fetch implementation fails
240 assertions, including 24 colored-cache witnesses covering both VRAM banks
and mid-sprite late enable. Removing only hidden data gathering also fails all
24 colored-cache checks. No persistent state field or version changes.
AGB profiles provide startup compatibility coverage, not independent AGB
hardware validation.

The 4,928-case hardware matrix has zero new regressions. All 100 private ROMs
complete 300 captures with identical pixels and timing metadata. The 176
ordinary access, 238 pixel-frontier and twenty elapsed-clock paired rows remain
identical after rerunning the complete grids. Their earlier source hashes are
retained explicitly. All 276 selected public headless contracts pass with no skipped tests.
The original release hold and private baseline remain unchanged.

Next isolate the native object-transfer boundary, including `00` readback and
the double-speed dot-264 gate, before changing cancellation behavior. A closer
framebuffer or a larger total match count cannot justify those four regressions.

The next `cgb-vram-tail.json` sweep separates stored CPU data from fetch-side
readback. It contains 496 owned CGB-E ROMs and 2,976 executions: both speeds,
both CPU VRAM banks, stored sentinels A5/3C, CPU addresses 8100/8201, background
tile byte pairs 0000/AA55/FFFF, two palette indices and both background banks.
Additional controls fill the unfetched bank with high byte 96 and vary SCY
0/3/7 with row-coded tile bytes and tile two at off-screen map column 20.
Normal-speed accesses complete at scheduled dots 260/264/268; double speed
adds 262/266. These use the previous authored instruction schedule, with
actual elapsed 8-MHz instruction clocks validated in both cores.

Every background color is the same red marker. LY/mode/frontier timelines
remain identical within all sixteen data-variation timing groups, including
across the 448 basic and 48 row/prefetch measurements. All ROM bytes and traces
were revalidated against the final generator before freezing the joined
evidence. Each observed take repeats and equals its end-only serialized state;
the host observation does not change emulated state.

At the tested normal-speed dot-264 boundary, the reference returns the byte
at the background prefetch high-plane address in the CPU-selected VRAM bank,
instead of either requested CPU address's stored sentinel. AA55 tile data
returns 55 when the CPU and background select the same bank. Filling the
other bank with 96 makes a CPU read from that bank return 96, rather than a
fixed cross-bank zero. Palette selection does not change these results.
Row-coded data follows background rows 1/4/0 for SCY 0/3/7. Replacing map
column 20 with tile two selects D2/E3 according to the CPU bank, distinguishing
the off-screen prefetch from the last visible tile. This is evidence for an
address collision, not a universal constant-zero blocked-read rule.

All tested double-speed dot-264 reference reads remain FF despite the varied
data. An FF result alone is ambiguous: normal-speed FFFF data also returns FF
at the collision. The frozen record classifies numerical FF separately from
stored/other data and does not automatically call every FF read blocked.
GBB still returns its stored byte at both dot-264 boundaries. The new grid
therefore matches 336/496 and retains 160 disagreements. The earlier, distinct
512-case object-access grid remains at 466 matches; production is unchanged.

The headless contract checks live bank/address/row controls, complete-state
observer equivalence, the retained reference correlations and rejection of
unexpected timing changes or incomplete measurements. All six related CGB
probe contracts pass. The research CLI still exits 1 for cross-core data
disagreements and 2 for invalid or observer-dependent evidence. These are
pinned SameBoy 1.0.3 CGB-E observations, not independent hardware validation.
Next model and validate this address collision and the double-speed gate
across broader transfer phases and models before changing cancellation.
Saved-state layout, private baselines and the release hold remain unchanged.

### Private capture event investigation (2026-10-19)

The fifteen unqualified release snapshots remain unapproved. The following
experiments do not replace their original-boot results, change an expected hash,
or qualify a release. Production CPU, PPU and memory behavior is unchanged.

The separate `gbb_lcd_event_capture` and optional pinned SameBoy adapter
`scripts/sameboy_lcd_event_capture.c` observe LCDC writes, visible LY changes,
VBlank entry and frame-counter notifications. `--events PATH` creates an
exclusive JSONL file, limited to 262,144 events and 200,000,000 normalized 8-MHz
clocks. Frame callbacks are not treated as proof of an identical PPU phase.
Instruction/idle polling and reference callbacks carry containing clock
intervals; they are not mislabeled as exact physical edge timestamps.
`compare_lcd_event_traces.py` reports the first differing event in each category,
without fitted offsets, frame shifts, or tolerant image comparisons. A
non-overlapping observation interval identifies a discrepancy to investigate,
not automatically its cause. A missed short LY pulse can also change the
observed event sequence.

Both cores use CGB-E, the identical owned 256-byte boot, no input or battery
file, disabled color correction, and the same elapsed-clock targets after boot
unmap at PC=0100. Handoff PC/AF/BC/DE/HL/SP and visible DIV/LCDC/LY match.
`--gbb-power-on-memory` explicitly controls the reference's cold WRAM, HRAM,
VRAM, OAM, palettes and ordinary cartridge SRAM before executing the boot.
This is an experiment using GBB's documented defaults, not a claim about a
hardware SRAM power-on pattern or complete hidden peripheral/RTC equivalence.
The option is restricted to CGB-E and excludes MBC7's different erased EEPROM.
Separate experiments change SRAM or HRAM alone. Every full-control target has
two repeatable observed takes and an unobserved take with identical final
pixels and CPU/PPU metadata. LY is synchronized before reading reference
pixels. Instruction-end overshoot remains explicit.

Confirmed startup causes and timing defects:

- **Cartridge SRAM initialization differs.** GBB starts ordinary SRAM at 00;
  the pinned reference loads a new cartridge's SRAM as FF. Conker's first
  divergent data read sees these values at A000 near 500,560 elapsed clocks.
  Changing only reference SRAM to 00 removes its five-frame deficit. The small
  residual phase/image disagreement remains. Wario Land 3's first differing
  data read is likewise in SRAM; SRAM-only control removes both unresolved
  images and the one-line capture disagreement. Its full-control frame counts
  and VBlank notification intervals agree through frame 427.
- **Pokémon Puzzle Challenge also depends on SRAM startup.** The original
  approved 600/900 hashes do equal the original-start reference. With only
  reference SRAM initialized to 00, both new GBB images match exactly in the
  same-owned-boot experiment. HRAM-only control does not resolve them; its
  earlier divergent HRAM read is not sufficient evidence of the image cause.
  This demonstrates why the original hash match alone does not establish
  equivalent initial conditions. It does not isolate the production
  baseline-to-new-code change or authorize either expected image.
- **Robopon's residual owned-boot disagreement depends on HRAM startup.**
  Its first differing read is FF86 near 221,784 clocks. HRAM-only control
  removes the final image disagreement. No hardware-default change follows
  from this observation.
- **General-purpose VRAM DMA copies without CPU stall time in GBB.** In
  Bionic Commando, the first large clock separation occurs across its first
  128-block transfer, near 2,247,292 GBB clocks. Reference execution charges
  transfer time while GBB copies synchronously without ticking. The next
  LCD enable occurs at 2,520,700 in GBB versus the reference callback interval
  2,583,368..2,583,380. The next VBlank/frame notification is at
  2,652,004..2,652,020 versus 2,714,684..2,714,700. This identifies a concrete
  runtime defect before the final two-frame gap; it does not claim that one
  correction has already made the commercial captures match.
- **Native CGB LY=153 readback differs.** The reference returns visible LY=0
  while still in VBlank on the physical last line; GBB retains 153 until the
  frame wraps. The authored witness reproduces this independently of the
  commercial ROMs. It is separate from DMA time and from SRAM-dependent
  execution paths. The exact model/speed boundary needs focused qualification
  before changing production behavior.

The public `cgb_lcd_event_probe.py` authors independent SRAM/HRAM branch
witnesses and six DMA/control pairs (1, 2 and 128 blocks, both CPU speeds).
Normal-speed reference delays are 72/136/8200 normalized clocks; double-speed
ones are 68/132/8196. GBB's measured additional delay is zero in all six.
These include the pinned reference's setup/alignment behavior, not just the
nominal byte-copy time. [Pan Docs](https://gbdev.io/pandocs/CGB_Registers.html#transfer-timings)
independently documents CPU suspension and the speed-independent transfer
rate. All authored cases repeat, including passive-observer controls.
The public fixture contains only authored-ROM evidence. Seven explicit expected
failures assert the reference DMA time and early LY=0 behavior, rather than
asserting GBB's known incorrect result. A corrected case becomes an unexpected
success requiring review. The live comparison tool exits 1 while the six DMA
pairs differ; passing the surrounding contracts does not qualify parity.

Remaining full-memory-control image observations:

| ROM | Capture interval(s) | Result / remaining question |
| --- | --- | --- |
| Conker's Pocket Tales | 600, 900 | Frame counts agree; 139/83 differing pixels, confined to rows 47..49. Captured VRAM, OAM and palettes agree. First disjoint VBlank/frame interval occurs at notification index 159, around 30.7 million clocks. Residual runtime phase cause remains open. |
| Bionic Commando: Elite Forces | 600, 900 | Two-frame deficit persists in the reference; confirmed missing GBB DMA stalls must be addressed and rerun. |
| Super Mario Bros. Deluxe | 600 | LY and frame count agree; 160 differing pixels are exactly row 35. All captured VRAM/OAM/palette bytes agree. GBB is late in that line while the reference is in mode 3 near its beginning: matching LY alone did not establish capture-phase equality. First disjoint VBlank interval is notification index 2. The precise source of the residual phase drift remains open. |
| Wario Land 3 | 300, 900 | Exact images with SRAM-only control; original-start snapshots remain unqualified. |
| Pokémon Puzzle Challenge | 600, 900 | Exact images with SRAM-only control; original-start snapshots remain unqualified. |
| Shantae | 300, 600 | 371/178 differing pixels. VRAM bank 0 and palettes agree, but 211 attribute bytes in bank 1 and 27 OAM bytes differ. Identify the first differing write/DMA or interrupt event; matching LY/frame count does not establish equivalent game state. |
| Dragon Warrior Monsters 2 | 900 | 325 differing pixels. VRAM and palettes agree; 28 OAM bytes differ. LY differs by one under this control, despite agreeing in the original-start comparison. Sprite-update/interrupt phase remains a hypothesis. |
| Robopon | 900 | Exact image with HRAM-only control; original-start snapshot remains unqualified. |
| Tetris DX | 600 | Exact image and equal frame count with full cold-memory control. Its specific minimal startup dependency still needs isolation. |

Six of fourteen CGB images match under full memory control. These are different
initial conditions, so the release still has fifteen unqualified original-start
captures. The separate SGB Donkey Kong image is not covered by a native-CGB
memory control. A same-owned-SGB-boot attempt does not meet the equivalent
handoff prerequisite: registers and visible DIV/LCDC/LY match, but GBB reaches
handoff at 3,911,840 normalized clocks versus 18,799,328 in the reference. At
the 600 target GBB counts 536 frames versus 529, rather than the original-start
537 versus 529. Reference SRAM-only control still gives 529. SGB host/JOYP
bootstrap timing must be isolated before interpreting this as a renderer
regression; these unmatched-start results do not qualify a comparison. No single
palette conversion, capture flush, or global timing adjustment is established
as the cause of the remaining images.

Reproduce the authored checks with the headless tests build:

```sh
cmake -S . -B build -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build --target gameboy_lcd_event_capture
python3 tests/cgb_lcd_event_probe_tests.py build/gbb_lcd_event_capture
# Optional, user-supplied clean SameBoy 1.0.3 checkout and built static library:
cc -O2 -I/path/to/SameBoy scripts/sameboy_lcd_event_capture.c \
  /path/to/SameBoy/build/lib/libsameboy.a -lm -ldl -o /tmp/sameboy-lcd-events
python3 scripts/cgb_lcd_event_probe.py --gbb-capture build/gbb_lcd_event_capture \
  --sameboy-capture /tmp/sameboy-lcd-events --output /tmp/new-lcd-event-evidence
```

The pinned reference revision is `208ba4afabffab9edde416f2dbb8ae459e34adb8`.
Private event traces and memory/image artifacts remain outside the repository;
no proprietary ROM, boot firmware or approved baseline hashes are added here.

### General-purpose CGB VRAM DMA timing correction

The confirmed GDMA defect above is now corrected. Writing FF55 with bit 7
clear starts a timed transfer instead of immediately copying all blocks.
The engine samples and commits a byte every two PPU dots, independently of
CPU speed. It includes four normalized setup ticks and four final alignment
ticks in normal speed. A single block therefore costs 72 normalized ticks in
normal speed and 68 in double speed; 128 blocks cost 8200/8196. All six
independently authored DMA/control pairs now match the pinned reference in
elapsed time, with repeatable captures and observer-disabled equivalence.
The original failing observations remain in `cgb-lcd-event-probe.json`;
`cgb-gdma.json` records the correction separately. The six DMA assertions are
ordinary passing tests; the separate native LY=153 witness remains an explicit
expected failure. Neither fixture qualifies general PPU or hardware parity.

The CPU waits in four-T-cycle steps without fetching instructions, advancing
IME delays or servicing pending interrupts. Timers, PPU, APU, serial and OAM
DMA continue running. A transfer armed by the first write of `LD [FF55],SP`
also waits before the second access, with wait time charged separately from
the instruction's nominal cycle budget. Save-state version 45 appends four
bytes for the DMA phase, remaining byte ticks, block offset and sampled data.
Partial transfers restore their exact byte/peripheral continuation; malformed
phases reject transactionally. Versions 1..44 remain readable, and migration
contracts retain their intended field mutations with the new tail layout.
The replacement-boot reset clears the pending engine. Existing CPU-only
post-boot reset semantics are not redefined by this correction.

Direct contracts exercise 1/2/128 blocks, both CPU speeds, six native model
profiles, selected VRAM bank, byte visibility and latching, pending timer
interrupts, timer/PPU progress, partial restore, legacy v44 migration,
transactional rejection and a transfer armed during an instruction. They also
pass under ASan/UBSan. This work does not qualify HBlank-DMA suspension,
DMA/OAM collisions, rendering-period corruption, or unusual instruction
prefetch interactions with code running from VRAM. Those require separate
witnesses; no image-specific clock or palette adjustment is applied.

All fourteen native private targets were repeated twice with event observation
and once without, at the same elapsed targets and controlled startup memory
used in the preceding investigation. Ten images now match exactly. Conker's
two residual images and Mario Deluxe's scanline mismatch disappear. Bionic's
two-frame deficit disappears: its 600 image matches, and its 900 image retains
two adjacent pixels at x=83..84, LY=111, at identical actual reference clocks.
That remaining pixel frontier is not fitted away. Shantae retains 371/178
pixels and Dragon Warrior Monsters 2 retains 325. Their graphics-state causes
remain open, as does the separate native LY=153 discrepancy.

The original-start 100-ROM regression still produces all 300 captures.
Only five captures change from the pre-correction core: Mario Deluxe 600,
Conker 600/900 and Bionic 600/900. The other 295 remain byte-identical.
The unchanged approved baseline rejects 44 snapshots across 26 ROMs, down
from 45. Fresh original-start reference runs at the corrected actual clock
targets repeat twice: Bionic 600/900 differ by one/zero pixels, respectively;
Conker 600/900 retain 3278/2687 and Mario Deluxe 600 retains 1907 under the
unmatched original startup conditions. Exact controlled-start images do not
approve these original-start snapshots or eliminate their startup dependency.
No private baseline is modified and release validation remains unsuccessful.

The existing non-DMA research fixtures retain their original recorded images,
reference hashes and historical source fingerprints. Their additional
`runtime_source_sha256` profiles identify the corrected core used by the live
controls, rather than relabeling old observations as new measurements.

The broader local validation executes 304 registered checks, including private
ROM/audio checks that are conditionally registered when these local images are
present. After correcting the splash migration fixture's version-tail offsets
and rerunning it, 294 checks pass and three network checks skip in this
sandbox. Seven private audio-pin checks still fail: the two whole-host title
checks, isolated APU title playback, and four native replay timing profiles.
These expected PCM values are not changed or approved. The shared SGB1
whole-host failure is reproduced on committed `98afae3` using the same private
inputs: before and after WAV bytes are identical, with 3,214,261 samples,
5,483 GB frames and identical processor/input/SOUND counters over 60 million
host steps. This establishes that particular mismatch predates GDMA; it does
not independently validate the old audio pins or resolve the other diagnostic
profiles. Their reference audit remains separate outstanding work.

### Native CGB follow-up: audio audit, LY153 and SVBK (2026-10-19)

This follow-up starts from committed GDMA correction `6cc410a`; its immediate
pre-GDMA control is `98afae3`. New changes are uncommitted. All experiments use
local, bytes-only ROM loading, without importing adjacent battery files. No
approved screenshot or PCM pin is changed, and no NAS deployment, remote test
transaction, release or publication is performed.

#### Classification of the seven private audio failures

All seven unmodified Python tests were invoked against both builds, using the
same test scripts, private images, input script, arguments and 60,000,000-step
bounds. The control was built from an isolated `git archive 98afae3` source tree.
Tests, subprocess output, WAVs and JSON were retained under the ignored local
`build-cgb-followup-evidence/audio/` directory. Its `spec.json` contains the
original CTest commands; each `result.json` records every actual invocation,
exit code and failing assertion. `classification.json` joins the two runs.
Timing benchmark fields are not compared as emulated state.

| Test (`gameboy_` prefix) | Before GDMA | After GDMA | Classification |
| --- | --- | --- | --- |
| `sgb_host_local_titles` | SGB1 native pin rejects A | Same assertion; byte-identical A | Pre-existing |
| `sgb_host_combined_local_titles` | Native SNES pin rejects A | Same assertion; byte-identical A | Pre-existing |
| `snes_apu_audio_engine_local_titles` | Both scheduler paths agree on A; pin rejects it | Same assertion; both WAVs byte-identical to control | Pre-existing |
| `sgb_local_native_frame_replay` | Native PCM pin rejects B | Same assertion; byte-identical B | Pre-existing |
| `sgb_local_native_ppu_dma_replay` | Native PCM pin rejects C | Same assertion; byte-identical C | Pre-existing |
| `sgb_local_native_host_bus_replay` | Native PCM pin rejects D | Same assertion; byte-identical D | Pre-existing |
| `sgb_local_native_reference_clock_replay` | Native PCM pin rejects E | Same assertion; byte-identical E | Pre-existing |

The measured before/after WAV fingerprints are observations, **not approved
replacement expectations**:

| ID | Bytes | SHA-256, identical before and after |
| --- | --- | --- |
| A | 12,857,088 | `78b5c10c242e51fbcc0619ba0e6c56da4a99a27ef564bf6d7dbe5f486866e8f0` |
| B | 11,067,804 | `782fbd7ebe2a04b9bf0c6d40ed36ba81ed0a98d3f190ff57a6383a04f5f23432` |
| C | 12,859,484 | `4b11ffaf054fbdab08ce42b7ea3bdde181c343a693043b42a3b6fc32fcf18725` |
| D | 12,850,704 | `1f663035b0e98032886ed63abf9a75572d343c088cf7b2ddf70ead2421b25f34` |
| E | 12,866,812 | `05da712c9933ddec0e1ed243d6bc6f1f46f6288399a9a95538b0b95c235b9d0f` |

Each of the four native replay profiles also produces byte-identical boot
JSON and APU-bus JSON before/after. Their input, ready-read, cold-boot and
applicable upload/SOUND assertions pass before reaching the PCM rejection.
The whole-host SGB1 run retains its previously recorded 3,214,261 samples and
5,483 GB frames. The isolated APU engine and established fractional scheduler
agree with each other, including before GDMA. This excludes GDMA as the cause
of these seven observed failures; it does not identify the historical offending
commit or establish that the pins are wrong. Shared GB/LCD/host input and SOUND
scheduling remains a candidate subsystem. An isolated DSP or APU defect is not
established by this audit.

The tests stop at their first rejected pin. Later model, combined-output,
restoration and scalar branches that are not reached are not being declared
validated. No test assertion is weakened or removed, and none of these seven
failures is skipped or approved.

#### Confirmed native last-line defects and combined correction

The previous implementation never updated LYC coincidence on ordinary native
CGB VBlank lines 145..153. It also retained readable LY=153 for the entire
physical last line. These are distinct from the internal scanline counter and
from frame completion, which occurs at VBlank entry on line 144.

`scripts/cgb_ly153_probe.py` authors two bounded, logo-free ROMs with 288 primary
CPU reads: LY, full STAT and IF; LYC=0/152/153; both CPU speeds; common NOP
schedules around the last-line boundary. Samples are written by the emulated
CPU into WRAM and consumed only at terminal PC=7000. Neither adapter polls PPU
registers between instructions. Thus a host diagnostic read cannot move or
flush the sampled CPU observation. Both cores execute identical owned boot and
ROM bytes, with no input or battery file. Every run repeats independently.
An additional two ROMs check 24 STAT/IF observations after settled last-line
LYC rewrites. Normalized terminal clocks are retained, including the existing
four-tick double-speed terminal difference in the rewrite witness; no per-core
offset is fitted. These are instruction-phase experiments, not an assertion
that every hidden startup state or global clock epoch is identical.

The retained correction does the following in GBB's existing dot convention:

- Native readable LY changes to zero after the dot-4 boundary (counter 5),
  while internal scanline 153 and VBlank remain active. The monochrome and
  CGB compatibility paths are not redefined by this native-only correction.
- Native VBlank comparison samples the new line at counter 1. On physical
  line 153 it samples zero separately at counter 9. Blank-dot batching stops
  before these events, so scalar and batched stepping request the same IRQ.
- Settled LYC writes after that zero-comparison transition use zero as the
  comparator value. Rewriting an already matching LYC does not invent an
  interrupt edge; writing 153 cannot spuriously compare equal to visible zero.
- The shared STAT line retains mode-one blocking and edge-triggered behavior.
  CPU/interrupt handling is unchanged. An IRQ raised during GDMA remains pending
  until the transfer releases the CPU. Last-line readback/comparison neither
  increments frame count nor starts another visible scanline.

The combined software-visible correction raises the authored comparison from
159/288 to **288/288 exact CPU values**, with all 24 settled-write observations
matching the pinned SameBoy `208ba4afabffab9edde416f2dbb8ae459e34adb8` reference.
The original early-LY assertion becomes an ordinary passing test. The original
failing evidence remains intact; `cgb-vblank-followup.json` records new results
separately. Reference implementation code is not imported into GBB.

The components must be validated together. A discarded coincidence-only
experiment left LY reads at 153 while requesting the zero-comparison IRQ.
Its controlled Shantae captures worsened from 371/178 to 5,872/5,868 differing
pixels. Restoring early LY readback in the combined experiment returns them to
371/178. This rejects the incomplete change; it does not establish that the
remaining Shantae discrepancy is a renderer bug.

Independent hardware qualification remains limited. The public Gambatte ly0
fixtures named for CGB-CPU-04C improve from 19/63 to **52/63**, with no previously
passing case lost. A separate SameBoy CGB-C run obtains 56/63, retaining seven
hardware-expectation disagreements. GBB's run uses post-boot initialization;
the reference run uses the owned boot. These are not equivalent startup paths,
so their residual difference is not automatically a reference-emulator defect.
All eleven remaining GBB disagreements and all seven reference disagreements
are retained in local `ly0-final.json` and `ref-ly0.json` reports.

[The Cycle-Accurate Game Boy Docs, sections 8.9.3–8.9.4](https://raw.githubusercontent.com/AntonioND/giibiiadvance/master/docs/TCAGBD.pdf)
distinguish visible LY, comparison state and physical VBlank, with tables at
CPU-clock sampling granularity. They support separating these states; they do
not independently qualify every single-dot boundary in GBB's counter convention.
Host reference polling and CPU instruction sampling also have different phase
semantics. Exact physical-edge qualification, LYC writes overlapping the
transition, CGB compatibility mode, native mode changes at frame wrap and
IF-write/late-retrigger races remain open. There is no general LY/STAT hardware
parity claim.

#### Confirmed SVBK readback defect

The first controlled Dragon Warrior Monsters 2 register disagreement occurs
at PC=03A8, reading FF70: GBB returns F9 while the reference returns F8. An
independent authored witness writes SVBK=0/1/2/7/FF/F8, checks register readback,
reads both D000 and its F000 echo, then writes through the bank-one alias.
All nineteen observations repeat and now match the reference exactly.

[Pan Docs' SVBK specification](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md)
distinguishes the writable three-bit register from the mapped bank: zero maps
bank one. GBB had normalized the register itself to one. It now retains the
raw three-bit latch and applies the zero-to-one alias only when accessing WRAM.
Upper write bits remain ignored, and selected-bank data and echo mapping remain
unchanged. No cold-register initialization policy is changed: an exploratory
pre-write read under the owned boot differed between the cores, and that
undefined-start observation is not treated as a hardware-default measurement.

Version 46 changes the valid range of the existing serialized bank field to
include raw zero; no payload bytes are added. Versions 1..45 remain loadable.
A version-45 bank-one state keeps its historical F9 readback; the lost distinction
between old zero/one writes cannot be reconstructed. Zero in a version-45
payload and out-of-range banks remain invalid and reject transactionally.
Version-46 zero states round-trip the latch, data and bank-one alias exactly.

#### Remaining commercial synchronization leads

Bounded instruction comparisons retain a short tail around the first observed
disagreement rather than writing complete instruction traces. With controlled
memory and the same owned boot, the first clock difference in Shantae is at
STOP, PC=7DAC: 132,816 normalized clocks in GBB versus 132,824 in the reference.
Architectural registers still agree there. The first instruction-stream
separation is later at VBlank recognition: GBB has executed the handler's first
instruction while the reference executes foreground PC=0B32. Instruction-end
observations bracket interrupt recognition; they are not physical edge stamps.
A phase difference across speed switching or interrupt recognition is a
hypothesis requiring an authored LCD-on speed-switch witness, not a correction
justified by a final screenshot.

After the SVBK correction, Dragon Warrior Monsters 2's first register difference
moves from FF70 to a STAT read at PC=120A: mode 2 versus mode 3. A first-VBlank
interrupt clock difference of eight normalized ticks precedes that read. This
confirms that the earlier SVBK mismatch has been removed; it does not prove that
SVBK caused the 325-pixel OAM-dependent image disagreement.

Pokémon Puzzle Challenge's original approved images still agree with an
original-start reference, while SRAM-controlled, owned-boot comparisons agree
with the current images. That remains evidence of an initial-state dependency,
not permission to choose or replace a baseline. Its bounded instruction trace
also first separates in clock time at STOP, PC=09C2, then in a VBlank polling
loop. A transient instruction-phase difference is not sufficient to explain a
final capture that agrees after explicit memory control. Original-start SRAM,
HRAM and boot prerequisites remain separate from renderer qualification.

The final repeated controlled capture run still matches **10/14 images**:
Conker 600/900, Mario Deluxe 600, Bionic 600, Wario 300/900, Puzzle Challenge
600/900, Robopon 900 and Tetris DX 600. Bionic 900 retains two adjacent differing
pixels; Shantae 300/600 retains 371/178, and Dragon Warrior Monsters 2 900 retains
325. Frame counts agree in all fourteen cases. Two observed takes and an
unobserved take produce identical GBB images and metadata at the original
normalized-clock targets. No frame offset or tolerant pixel comparison is used.

Fresh read-only graphics-memory dumps also reproduce the prior distinction:
Shantae has 211 differing VRAM-bank-one bytes and 27 OAM bytes at both targets,
while bank zero and both palettes agree. Dragon Warrior Monsters 2 has 28
OAM differences with identical VRAM and palettes. Puzzle Challenge has identical
VRAM, OAM and palettes at both controlled targets; its freshly repeated reference
memory dumps also agree with each other. These are differing game/graphics
states before final pixel comparison. They do not isolate a pure renderer defect
or exclude an additional rendering issue.

All 100 original-start ROMs again complete their 300 captures. **All 300 images
are byte-identical to the committed GDMA implementation.** Consequently the
same strict approved hashes reject 44 captures across 26 ROMs. This is a local
reproduction with the existing catalog association, not a deployed private-gate
run or new commit-identity qualification. The gate, baseline, serialization and
release hold remain unchanged. Local evidence is retained under the ignored
`build-cgb-followup-evidence/graphics/` directory. Interrupted and discarded
coincidence-only experiments have separate names and are not final evidence.

#### Reproduction and validation scope

The headless release build uses tests on, SDL off and release IPO off for the
new local build. The isolated pre-GDMA control uses the same compiler and
Release configuration with IPO off; the original `6cc410a` audio runner used
IPO on. Exact audio equality and identical failures are established across
those optimization settings, not assumed. The final broader suite runs the
new IPO-off binaries. The two original audio binary paths and all exact private
input arguments are retained in the local audit manifests.

```sh
cmake -S . -B build-cgb-followup -DCMAKE_BUILD_TYPE=Release \
  -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF \
  -DGAMEBOY_ENABLE_RELEASE_IPO=OFF
cmake --build build-cgb-followup --parallel 4
ctest --test-dir build-cgb-followup \
  -LE 'private|sgb-firmware-extended|performance' --output-on-failure --parallel 4

# New focused contracts plus the existing GDMA/save-state/STAT/PPU contracts:
ctest --test-dir build-cgb-followup \
  -R '^gameboy_(cgb_vblank_contract|cgb_vblank_probe_contract|gdma_contract|save_state_contract|stat_irq_contract|ppu_timing_contract|cgb_lcd_event_probe_contract)$' \
  --output-on-failure --parallel 2

# Optional user-supplied pinned reference, built independently:
cc -O2 -I/path/to/SameBoy scripts/sameboy_ly153_capture.c \
  /path/to/SameBoy/build/lib/libsameboy.a -lm -ldl -o /tmp/sameboy-ly153
python3 scripts/cgb_ly153_probe.py --gbb build-cgb-followup/gbb_ly153_capture \
  --sameboy /tmp/sameboy-ly153 --output /tmp/new-ly153-evidence
python3 scripts/cgb_svbk_probe.py --gbb build-cgb-followup/gbb_ly153_capture \
  --sameboy /tmp/sameboy-ly153 --output /tmp/new-svbk-evidence

# Hardware-tagged local public fixtures; still exits 1 for the eleven failures:
python3 scripts/validate_stat_irq.py --probe build-cgb-followup/gbb_stat_irq_probe \
  --rom-directory /path/to/gambatte/ly0 --model cgb-c --output /tmp/new-ly0.json

cmake -S . -B build-cgb-followup-asan -DCMAKE_BUILD_TYPE=Debug \
  -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF \
  -DGAMEBOY_ENABLE_RELEASE_IPO=OFF -DGAMEBOY_ENABLE_SANITIZERS=ON
cmake --build build-cgb-followup-asan --parallel 3 --target \
  gameboy_cgb_vblank_contract_tests gameboy_gdma_contract_tests \
  gameboy_save_state_contract_tests gameboy_ppu_timing_contract_tests \
  gameboy_stat_irq_contract_tests
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir build-cgb-followup-asan \
  -R '^gameboy_(cgb_vblank_contract|gdma_contract|save_state_contract|ppu_timing_contract|stat_irq_contract)$' \
  --output-on-failure --parallel 2
```

The new direct contract covers scalar/batched VBlank comparisons, shared STAT
blocking, physical frame wrap, LCD disable/restart, subphase save/load, deferred
GDMA IRQ dispatch, every SVBK write byte on four model profiles, zero-latch
save/load, legacy version-45 acceptance/rejection and partial GDMA reading the
bank-one alias. The live Python contract compares every CPU phase and settled
LYC write strictly with recorded independent reference values. No known
incorrect result is substituted for a reference assertion. Existing research
fixtures retain their historical measurements and source fingerprints; only
explicit live-runtime source profiles advance.

ASan/UBSan pass all five selected contracts, including the new native VBlank
and SVBK checks. Leak detection is disabled for this run. The final alias/DMA
integration case is also rerun in release and under ASan/UBSan after being added.
The 63-case hardware sweep still exits 1 and does not count as a passing suite.
The original release hold is not cleared by a passing authored probe.

During evidence collection `/tmp` filled, interrupting a build and capture run.
All new evidence was moved into the ignored workspace directory, with a `/tmp`
symlink retained for exact command paths. A complete rebuild and fresh capture
run replace those interrupted results. No partial output is counted as a pass.

Additional public graphics/timing checks use the supplied local test-ROM bundle
without importing it into the repository. CGB Acid2 at sixteen PPU frames is
pixel-identical before/after, matches the independent owned-boot reference and
matches its distributed PNG exactly. Eight native AGE LY/LCD-alignment/STAT
cases were repeated with the same post-boot runner settings on both commits:
`ly-cgbE` changes from failure to pass; the other seven remain failures, and
no passing case is lost. In particular, CGB-C LY, the two LCD-alignment cases
and the four STAT-mode cases remain unqualified. This gives independent
revision-specific support for the CGB-E LY readback correction without claiming
that broader LCD alignment or mode transitions are fixed.

A further startup sensitivity control explicitly sets reference SVBK=1 before
the owned boot, matching GBB's existing cold latch, in addition to the WRAM,
SRAM, HRAM, OAM, VRAM and palette controls. Two reference takes at each of the
five remaining Shantae, Dragon Warrior Monsters 2 and Puzzle Challenge targets
are byte-identical to the earlier reference images. This newly identified cold
register difference does not explain these controlled capture disagreements.
It does not establish every unobservable startup latch as equivalent, and it
does not change either emulator's production reset defaults.

The final broad headless run selects **306 registered tests: 296 pass, three
network checks skip, and the same seven classified private audio tests fail**.
There are no additional failures or timeouts. CTest correctly exits 8. The
skipped checks are LAN discovery, end-to-end TCP link and real TCP link harness
in this sandbox. All six existing CGB access/frontier research controls, the
4,928-case model matrix, GDMA timing/partial-transfer/save-state contracts and
PPU/STAT contracts pass. The direct VBlank/SVBK contract and the live authored
probe contract pass. The final added bank-zero/partial-GDMA case also passes
its separate release and ASan/UBSan reruns. Broad output and its complete
machine-readable status list are retained in `ctest-broad.log` and
`validation-summary.json` under the ignored evidence directory.

This is the same selection scope as the preceding broad investigation, plus
the two new contracts. Long `sgb-firmware-extended` matrices, performance gates,
GUI/platform builds and ThreadSanitizer are not rerun here. The private audio
failures, eleven Gambatte failures and seven selected AGE failures remain
explicit failed results. No aggregation changes their status to success.

Changed production files are `include/gameboy/ppu.hpp`, `src/ppu.cpp`,
`src/ppu_timing.cpp`, `src/memory_bus.cpp`, `src/save_state_bus_read.cpp` and
`src/save_state_container.hpp`. `CMakeLists.txt` registers the new contracts and
probe. Four new research scripts/adapters, two new test files and the new
`cgb-vblank-followup.json` hold authored evidence. The existing CGB and LCD-event
contracts strengthen SVBK/early-LY expectations; seven existing research JSONs
advance only explicitly labeled live source profiles. `CHANGELOG.md` and this
document describe the changes. Everything in this follow-up remains uncommitted.

Next isolate LCD-on speed-switch and VBlank interrupt-recognition phases with
an authored bounded witness, retaining the matched memory and SVBK startup
controls. Independently qualify CGB-C/early-model LCD alignment, transition-time
LYC writes and IF-write races before broadening hardware claims. The historical
SGB PCM-pin divergence needs its own reference-backed input/SOUND/APU timeline
audit; these unchanged outputs must not be approved as new expectations merely
because their failures predate GDMA. Baseline review and release approval remain
separate outstanding work.

### LCD-on speed switching and first-VBlank recognition (2026-10-19)

This investigation starts from `e774b00`, with the preceding GDMA, LY153 and
SVBK work already committed. Changes in this section remain uncommitted. No
approved image/PCM baseline, private workflow, NAS deployment, transaction lock,
or release gate is changed. Historical SGB/audio failures are outside the
investigation; their existing classification above remains in force.

#### Confirmed defect: native first-VBlank mode/request phase

The native PPU published LY=144, mode 1, its LYC comparison and the VBlank
request together at physical line counter 144/dot 0. Those observations need
separate phases. An independently authored CPU witness reproduces the error
with **no LCD-on speed switch**, so this defect is not attributable to the STOP
pause constant. Disabling IME isolates readable IF from CPU interrupt dispatch.

`scripts/cgb_switch_vblank_probe.py` supplies 32 VBlank-entry ROMs: LY, STAT,
IF and an interrupt's stacked return PC; four NOP phases at both speeds. All
observations are written by emulated CPU instructions into WRAM. Identical ROM
and owned-boot bytes execute on both cores; no host PPU polling is involved in
these assertions, and every capture repeats. A double-speed setup switches with
the LCD **off**, then disables/re-enables it before the measured first VBlank.
Thus STOP's old endpoint clock difference cannot be confused with a measured
LCD-on transition. The reference is the same pinned SameBoy 1.0.3 commit used
above. It is an independent software observation, not a hardware oracle.

At phase zero, the old implementation's IF sample 15 (zero-based) is E1,
against E0 in the reference; the corresponding STAT sample is 81 against 80.
LY samples agree. At each speed the old interrupt witness stacks 104B while
the reference stacks 104C: one foreground NOP is suppressed too soon. The
normal-speed old witness ends eight normalized ticks before the reference.
After correction the CPU values and stacked PCs agree in all 32 cases; no
post-hoc clock offset, screenshot tolerance, or fitted frame count is used.

The correction retains physical LY and the display-frame completion/capture
boundary, but performs native mode-1 entry, VBlank IF generation and the new
line's coincidence sample on the next PPU counter dot. Blank batching explicitly
stops before that dot. The old HBlank/shared STAT source remains held until
handoff, so an already asserted shared wire does not invent another STAT edge.
IF still requests independently of IE/IME. CPU prefetch, EI delay, HALT,
interrupt arbitration and dispatch logic are **unchanged**: correcting the PPU
source phase corrects the witnessed interrupt return address without adding a
CPU delay. The counter convention is an implementation coordinate; this does
not establish single-dot physical hardware timing across every clock alignment.

Independent support comes from the local Gambatte hardware-tagged CGB-CPU-04C
fixtures. All eight `enable_display/frame{0,1}_m1stat{,_ds}_{1,2}` observations
now pass, up from four. The four early-edge cases now read hardware-expected
80 instead of 81. Four additional `lcd_offset` mode/read/request checks also
become correct. Across the selected 22 first-VBlank checks, agreement improves
from **12/22 to 20/22**, with no passing observation lost. Two LCD-offset cases
remain wrong (C4 against C0); they are not accepted or hidden. The last-line
63-case suite discussed below is a different selection and does not improve.

[AGE's hardware-tested STAT schedules](https://github.com/c-sp/age-test-roms/blob/1f5bc10e2cb60b86c19f8d0287ff78f410c4f639/src/stat-mode/stat-mode.inc)
and [TCAGBD section 8.10](https://raw.githubusercontent.com/AntonioND/giibiiadvance/master/docs/TCAGBD.pdf)
separate LY, mode and request observations; TCAGBD's double-speed line-144 table
also retains mode zero for the earliest sample. Its coarser tables do not
qualify every dot or alignment. No emulator implementation code is copied.

Keeping a readable mode-zero interval on physical line 144 also requires
excluding it from immediate HBlank DMA eligibility. Eligibility now requires a
visible physical line as well as mode zero, retaining LCD-off behavior. A
focused test starts HDMA in that exact interval, verifies that it waits through
VBlank, restores its state, and verifies transfer at the next visible HBlank.
This preserves [the documented exclusion of VBlank from HBlank DMA](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md#bit-7--1--hblank-dma).

No state fields or version are added: existing physical line, dot and mode
encode the pending edge. New boundary states round-trip exactly. An old state
already reporting mode 1 at line 144/dot 0 must not request VBlank again; the
edge checks the retained mode before generating the request. Existing legacy
save-state, partial-GDMA and SVBK migration contracts remain required.

#### Speed-switch observations and remaining qualification limits

Twenty additional authored ROMs compare STOP with NOP, both directions, LCD
off and LCD on at three fixed instruction delays or after polling LY=144. Delay
labels (`pad0`, `pad30`, `pad70`) describe the instruction schedule, not an
assumption that all profiles/speeds are in the same PPU mode. LYC=FF avoids
conflating the unrelated startup coincidence observation with STOP. JOYP,
IE/IF, LCD, timer settings and sampled WRAM are explicit. CPU samples KEY1,
DIV, TIMA, LY, STAT, IF and execution counters after resumption.

All twenty sampled-value vectors agree with the reference. In particular,
KEY1 changes speed and clears its preparation latch, the resumed INC C executes
once, and the slow timer advances by 128 increments during the long transition.
The LCD-on results do **not** identify a separate long pause or show that the
PPU should stop: LY advances and VBlank requests accumulate while foreground
fetch is suspended. Direct integration tests also enable IME, retain a real
VBlank through the transition, and dispatch only after suspension ends. Save/load
at the final settling step produces exactly the uninterrupted resumed state.

The unadjusted endpoint clocks retain the old discrepancy: normal-to-double
GBB endpoints are four 8-MHz ticks later, including with the LCD off. For a
setup switch followed by a double-to-normal switch the final net difference is
two ticks, versus four after the setup-only NOP control. These are API/instruction
endpoint measurements, not physical STOP fetch timestamps. No additional
constant, conditional game workaround, or change to DIV/TIMA gating is made.
The previously measured 131,072-new-speed-clock interval is retained.

The public documentation is not completely consistent here. The current
[Pan Docs KEY1 section](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md#ff4d--key1spd-cgb-mode-only-prepare-speed-switch)
states a shorter pause and divider gating; AGE's
[hardware-verified TIMA test](https://github.com/c-sp/age-test-roms/blob/1f5bc10e2cb60b86c19f8d0287ff78f410c4f639/src/speed-switch/spsw-tima.inc)
explicitly tests a running timer during the transition and expects 80 at 4 kHz.
Its CGB-B/C and CGB-E edge schedules differ. The programming manual linked by
[AGE's speed-switch warning](https://github.com/c-sp/age-test-roms/blob/1f5bc10e2cb60b86c19f8d0287ff78f410c4f639/src/speed-switch/caution/WARNING.md)
also motivates the oscillator-stabilization pause. These are reasons to preserve
the measured distinctions and obtain stronger edge witnesses, not substitute a
new global pause from one conflicting source. LCD-on VRAM/OAM lock freezing,
serial/OAM-DMA gating during settling, unusual IE/JOYP combinations and the
cautionary early-interrupt-exit cases are not hardware-qualified by these CPU
register observations. They remain outside the implemented correction.

In bounded diagnostic instruction-step traces, the normal-speed corrected GBB
run reaches physical LY=144/mode 0 at clock 9,055,016, samples the pending IRQ
at 9,055,024 during the discarded fetch at 104C, and reaches vector 0040 at
9,055,056. The reference API enters that dispatch step at 9,055,016 and also
ends it at 9,055,056 with stacked PC=104C. Its lazily updated internal PPU
snapshots and before-opcode callbacks are different observation coordinates.
They must not be used as equal physical edge stamps. The CPU-authored read
sweep and hardware result bytes, rather than a forced overlap of those internal
snapshots, justify the correction. Double-speed terminal clocks still retain
the four-tick LCD-off setup difference. Full electrical edge timing remains
unqualified.

#### Residual Gambatte classification: all eleven still fail

The original 63-case CGB-C ly0 selection remains **52/63**, before and after.
It is repeated twice with the same owned boot on both cores, as well as with
GBB's original post-boot path. All GBB result bytes are unchanged by the boot
choice or correction. SameBoy still obtains **56/63** under that matched boot.
Thus the earlier unequal boot paths do not account for these result-byte
failures. This does not prove all hidden hardware startup state equal.

The table omits the common `lycint152_` prefix and `.gbc` suffix. Expected values
come from the hardware-tagged filenames, not from accepting reference output.
Read locations are the failing test's final relevant CPU observation, measured
on the post-boot GBB run. They are **not claimed to be the first underlying
hardware divergence**: no hardware waveform is available. Their full clocks,
ROM hashes and model identities are retained in
`tests/fixtures/external-reference/cgb-speed-vblank-failures.json`.

| Case | Hardware expected | GBB before/after | SameBoy | Observed PC; physical LY:dot | Classification / unresolved mechanism |
| --- | --- | --- | --- | --- | --- |
| `ly0stat_ds_2_cgb04c_outC1` | C1 | C0 / C0 | C1 | 11BD; 0:0 | Native frame-wrap mode readback, not first VBlank; exact source phase unresolved |
| `ly153_3_dmg08_cgb04c_out00` | 00 | 99 / 99 | 00 | 1068; 153:4 | CGB-C early LY readback; revision boundary differs from current CGB-E schedule |
| `lyc0flag_ds_3_cgb04c_outC4` | C4 | C0 / C0 | C4 | 12A0; 1:0 | Visible-line coincidence release, separate from LY153 zero sample |
| `lyc0irq_late_retrigger_2_dmg08_cgb04c_outE0` | E0 | E2 / E2 | E0 | 1003; 153:56 | STAT acknowledgment/source retrigger timing; exact first erroneous edge unresolved |
| `lyc0irq_late_retrigger_ds_2_cgb04c_outE0` | E0 | E2 / E2 | E0 | 1003; 153:34 | Same category, double speed; shared root cause not yet demonstrated |
| `lyc153flag_3_dmg08_cgb04c_outC1` | C1 | C5 / C5 | C1 | 1068; 153:8 | Last-line comparator-release phase |
| `lyc153irq_late_retrigger_2_dmg08_cgb04c_outE0` | E0 | E2 / E2 | E2 | 1003; 153:48 | Both cores disagree with hardware; not a reference-derived expected replacement |
| `lyc153irq_late_retrigger_ds_2_cgb04c_outE0` | E0 | E2 / E2 | E0 | 1003; 153:26 | STAT acknowledgment/source timing; unresolved |
| `m0irq_1_dmg08_cgb04c_outE0` | E0 | E2 / E2 | E0 | 1116; 0:252 | First visible-line HBlank source/read timing |
| `m2irq_1_dmg08_cgb04c_outE0` | E0 | E2 / E2 | E0 | 10D7; 0:0 | Frame-wrap mode-two source timing |
| `m2irq_ds_1_cgb04c_outE0` | E0 | E2 / E2 | E0 | 11BB; 0:0 | Frame-wrap source, double speed; not automatically the same defect as normal speed |

Seven reference failures remain explicitly recorded, including six cases GBB
passes. Matching the reference wholesale would lose hardware agreement on some
IF-write/retrigger cases. None of these eleven failures is skipped, re-pinned,
or merged into a presumed speed-switch root cause. Several normal-speed cases
execute no STOP at all. CGB-C readback at 153:4 is independently corroborated by
the AGE test below; a revision-specific follow-up is still needed rather than
moving the already-qualified CGB-E threshold globally.

#### Residual AGE classification: all seven selected failures reproduced

Public AGE source expectations were inspected at commit
`1f5bc10e2cb60b86c19f8d0287ff78f410c4f639`. The table records the first differing
CPU read against each ROM's hardware-verified expected array. Indices are
zero-based. Clocks delimit that GBB instruction in normalized 8-MHz units since
post-boot initialization; they are not fitted to a reference epoch. Test result
arrays are checked as well as the final Fibonacci-register protocol. Each
source-derived expected array is also located byte-for-byte in its supplied
compiled ROM; the recorded offset prevents silently comparing a different
source revision to the local fixture.

| Test / model | First expected → actual | First read evidence | Finding | After |
| --- | --- | --- | --- | --- |
| `ly-dmgC-cgbBC` / C | 00 → 99, index 21 of 72 | PC 17F4, FF44; [824664,824680], physical 153:4, no STOP | One CGB-C LY153 readback discrepancy, corroborating Gambatte; early-revision qualification remains open | Fail |
| `lcd-align-ly-cgbBC` / C | 00 → 99, index 21 of 360 | PC 178A, FF44; [824664,824680], 153:4, no STOP | Starts with that same readback discrepancy; **321** mismatching reads total also include the unsupported CGB-C staged transition/alignment behavior | Fail |
| `lcd-align-ly-cgbE` / E | 00 → 01, index 129 of 360 | PC 1944, FF44; [9273100,9273108], physical 1:0; 27 prior STOPs overall, three since this LCD enable | **46** differing reads; LCD-on multi-switch alignment and model-specific boundary/glitch behavior remain unresolved | Fail |
| `stat-mode-cgbE` / E | 80 → 83, index 48 of 480 | PC 144C, FF41; [1230536,1230560], physical 0:252, no STOP | First-line mode-3/HBlank read phase (SCX=4), independent of speed switching; five differing reads total | Fail |
| `stat-mode-dmgC-cgbBC` / C | 80 → 83, index 48 of 480 | PC 144C, FF41; [1230536,1230560], physical 0:252, no STOP | Same first observable error, three differences total; revision-specific remaining mode behavior prevents equating the entire tests | Fail |
| `stat-mode-ds-cgbBCE` / C | 83 → 80, index 85 of 864 | PC 16F1, FF41; [2047156,2047168], physical 1:254, one prior STOP | SCX-dependent mode-3/HBlank boundary at double speed; 37 differences; LCD was enabled **after** switching, so this is not an LCD-on STOP effect | Fail |
| `stat-mode-ds-cgbBCE` / E | 83 → 80, index 85 of 864 | PC 16F1, FF41; [2187596,2187608], physical 1:254, one prior STOP | Same first observed error and 37 differing reads; full causal equivalence not established | Fail |

The selected `ly-cgbE` remains passing (72/72 expected reads). Overall the
original eight-case AGE selection remains **1/8**. The new VBlank correction
fixes none of those seven complete ROM verdicts; some test arrays contain
multiple independent errors. Final screenshots or a single aggregate failure
must not be used to infer a common defect.

Ten additional native speed-switch cases are run on their named supported
CGB-C/E profiles. DIV passes on both. STOP-prefetch passes on E and fails on C.
Mode-zero alignment fails on both. Revision-specific TIMA and channel-two
length-counter delay cases fail on both. The combined eighteen-case selection
therefore remains **4 pass / 14 fail**, before and after. These extra failures
are reported, not silently added to the passing-contract count. CGB-C retains
its existing atomic transition implementation: extending the E-only staged
model to C without qualifying its timer and interrupt edges is not justified.

Both emulators are also checked with the same owned boot. SameBoy passes
`ly-cgbE`, the CGB-C LY case, both DIV cases, both STOP-prefetch cases, both
mode-zero speed-switch cases, native E STAT mode and both double-speed STAT
mode cases. It fails both LCD-alignment variants, native C STAT mode, both
revision-specific TIMA cases and both channel-length cases: **11/18**. GBB's
protocol results remain 4/18 under that boot. In particular the hardware TIMA
and LCD-alignment assertions must not be replaced by SameBoy results. The
reference comparison strengthens several leads, but does not resolve the
hardware-model discrepancies by itself.

#### Reproduction, validation and retained evidence

The new direct contract covers both CGB-C and CGB-E at both speeds,
scalar/batched PPU stepping, the line-144/dot-0 state and next-dot edge, shared
STAT blocking, IF clearing, LCD disable, HDMA eligibility/waiting, GDMA and HALT
interrupt deferral, and pending VBlank after both speed-switch directions.
It includes exact state equality after boundary and transition restoration,
plus a legacy base-codec state whose mode-one edge has already fired at dot
zero; advancing it must not request VBlank again.
The new Python contract strictly compares all 52 authored CPU-value vectors
against independently measured reference values and repeats every execution.
The combined authored matrix improves from **40/52 to 52/52**. Clock differences
remain recorded separately, never accepted as precise hardware timing pins.

All six live one/two/128-block GDMA/control comparisons repeat and still
match the reference exactly (72/136/8200 normalized ticks normally and
68/132/8196 at double speed). Observer-disabled takes retain identical capture
state/output. The old 288 LY153 reads and 24 settled LYC-write observations remain strict
passing reference assertions. Historical reference measurements and original
source hashes are retained. Existing research fixtures advance only their
explicit `runtime_source_sha256` profile; the prior LY153 fixture now separates
that current-runtime profile from its historical measurement provenance too.
No approved private baseline or expected audio output is updated.

All local evidence is under the ignored `build-cgb-switch-evidence/` directory:
`authored-before-final/`, `authored-final-hdma/`, `gambatte-final.json`,
`gambatte-owned-reference.json`, `age-final-hdma/report.json`,
`age-first-differences.json`, `age-reference.json`, `gambatte-tails/`,
`hardware-reads/`, bounded `trace-*.txt`, and the trace-adapter sources used for
the diagnostic observations. These temporary traces contain bounded hardware
test observations; no full commercial instruction trace is written. The tracked
`cgb-vblank-entry.json` and `cgb-speed-vblank-failures.json` retain the authored
before/after comparisons and residual-case matrix without copying external ROMs.

```sh
cmake -S . -B build-cgb-followup-evidence/build \
  -DCMAKE_BUILD_TYPE=Release -DGAMEBOY_BUILD_TESTS=ON \
  -DGAMEBOY_BUILD_SDL=OFF -DGAMEBOY_ENABLE_RELEASE_IPO=OFF
cmake --build build-cgb-followup-evidence/build --parallel 4
ctest --test-dir build-cgb-followup-evidence/build \
  -LE 'private|sgb-firmware-extended|performance' --output-on-failure --parallel 4

# Optional pinned reference built independently; reuse existing read-only adapters.
python3 scripts/cgb_switch_vblank_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_ly153_capture \
  --sameboy /path/to/independently-built-sameboy-ly153 \
  --output /tmp/new-switch-vblank-evidence

# Still exits 1: all eleven residual disagreements remain reported.
python3 scripts/validate_stat_irq.py \
  --probe build-cgb-followup-evidence/build/gbb_stat_irq_probe \
  --rom-directory /path/to/gambatte/ly0 --model cgb-c \
  --output /tmp/new-cgb-c-ly0-report.json

cmake -S . -B build-cgb-followup-evidence/asan \
  -DCMAKE_BUILD_TYPE=Debug -DGAMEBOY_BUILD_TESTS=ON \
  -DGAMEBOY_BUILD_SDL=OFF -DGAMEBOY_ENABLE_RELEASE_IPO=OFF \
  -DGAMEBOY_ENABLE_SANITIZERS=ON
cmake --build build-cgb-followup-evidence/asan --parallel 3 --target \
  gameboy_cgb_vblank_entry_contract_tests gameboy_cgb_vblank_contract_tests \
  gameboy_cgb_speed_switch_contract_tests gameboy_gdma_contract_tests \
  gameboy_save_state_contract_tests gameboy_stat_irq_contract_tests \
  gameboy_ppu_timing_contract_tests gameboy_timer_contract_tests
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir build-cgb-followup-evidence/asan \
  -R '^gameboy_(cgb_vblank_entry_contract|cgb_vblank_contract|cgb_speed_switch_contract|gdma_contract|save_state_contract|stat_irq_contract|ppu_timing_contract|timer_contract)$' \
  --output-on-failure --parallel 2
```

ASan/UBSan pass **8/8** selected contracts, including the final HDMA entry
regression. The subsequently added legacy already-fired PPU edge subcase also
passes its separate Release and ASan/UBSan reruns. Leak detection is disabled. The headless Release build completes.
Python compilation, evidence JSON parsing and `git diff --check` pass. One
partial broad run was deliberately interrupted before rebuilding the HDMA
eligibility integration correction; it is not a final validation result.

CGB Acid2 at sixteen PPU frames is byte/pixel-identical to the pre-investigation
capture, the independently rerun SameBoy capture and the distributed reference
PNG. The fourteen controlled commercial targets repeat with identical GBB
images and metadata in two observed and one unobserved take. Their pixel
results remain 10/14 exact: Bionic 900 has two adjacent differences, Shantae
300/600 has 371/178, and Dragon Warrior Monsters 2 900 has 325. Frame counts
agree with the reference in all fourteen. This is a regression control, not a
new root-cause claim for those graphics discrepancies. The complete 300-image
private catalog and remote gate are not rerun here; 44 rejected captures across
26 ROMs remains the preceding strict-baseline result, not a fresh gate pass.

The long extended SGB firmware matrices, performance gates, ThreadSanitizer,
GUI/platform builds and hardware-device execution are not repeated in this
headless timing investigation. Network checks retain the sandbox limitations
reported above. The seven historical private SGB/audio failures retain their
existing failing assertions and historical classification; their PCM pins and
audio implementation are not investigated or modified in this task.

The next timing work should separate three independently observable problems:
qualify CGB-C LY153/comparator/frame-wrap boundaries with revision-specific
CPU schedules; isolate SCX-dependent first-line and double-speed mode-3 tails;
and build a minimal three-switch LCD-on witness for AGE's alignment/glitch
sequence. Resolve STOP fetch/hold/resumption phase against hardware before
changing the pause model or extending the E-only staged transition to C.
A bounded commercial instruction comparison is also repeated with the earlier
controlled adapters. Shantae and Puzzle Challenge still first separate in clock
accounting at STOP. Dragon Warrior Monsters 2 no longer has the earlier
first-VBlank eight-tick instruction-stream separation: the compared instruction
clocks/registers agree until step 709,623 (35,030,008 normalized ticks), where
its STAT read at 07F1 returns 84 against 85. That points at a later mode-zero
versus mode-one observation with visible LY=0, rather than establishing a pure
renderer defect. This bounded host-observer comparison is a lead; it neither
qualifies a physical frame-wrap edge nor changes the unchanged 325-pixel result.

STAT acknowledgment/IF-write/retrigger races need independent source and CPU
sampling witnesses; the remaining cases cannot be justified as one generic
VBlank-recognition delay. The existing release hold and baseline review remain
separate work.

The final broad run selects **308 tests: 298 pass, three network checks skip,
and the same seven historical private SGB/audio checks fail; no new failure or
timeout is introduced**. CTest correctly exits 8 after 806.65 seconds. Compared
with the preceding 306-test run, the two new contracts account for the increase
from 296 to 298 passes. The skipped tests are LAN discovery, end-to-end TCP link
and real TCP link harness. The known failures are
`sgb_host_local_titles`, `sgb_host_combined_local_titles`,
`snes_apu_audio_engine_local_titles`, `sgb_local_native_frame_replay`,
`sgb_local_native_ppu_dma_replay`, `sgb_local_native_host_bus_replay` and
`sgb_local_native_reference_clock_replay` (all have the `gameboy_` prefix).
They reject their existing PCM assertions; none is waived or reclassified.
The complete per-test status list and output are retained in
`build-cgb-switch-evidence/validation-summary.json` and
`ctest-broad-final.log`. The 4,928-case hardware-model matrix, existing GDMA,
partial-transfer/save-state, CPU/interrupt, timer, PPU/STAT and all existing
live CGB research contracts pass. The external hardware disagreements remain
explicit failed research results separately from that CTest contract count.

Changed production code is confined to `src/ppu_timing.cpp`. The additional
files are `CMakeLists.txt`, `CHANGELOG.md`, this document,
`scripts/cgb_switch_vblank_probe.py`, the new direct/Python contracts,
`cgb-vblank-entry.json`, `cgb-speed-vblank-failures.json`, and runtime-only
provenance profiles for five existing pixel/access fixtures and the prior
LY153 fixture/test. There are sixteen modified/new files. Existing public APIs,
state version 46, CPU speed-switch constants and audio code are unchanged.
All changes remain uncommitted; nothing is pushed, published or approved as a
private baseline.

### Three-switch and revision-specific PPU follow-up (2026-10-19)

The initial checkpoint is HEAD `e774b00` plus the sixteen pending files from
this preceding investigation. GDMA is committed in `6cc410a`; LY153 and SVBK
are committed in `e774b00`. Only first-VBlank entry/HDMA eligibility is pending
production code at this checkpoint. All sixteen changed/new files, their
SHA-256 hashes, a binary diff, an archive and baseline binaries are preserved
locally in ignored `build-cgb-phase-evidence/checkpoint/`. Semantic review
confirms that six historical reference JSON files change only explicit runtime
provenance, retaining all historical measurements. No unrelated/generated
file, approved baseline or private infrastructure change is present.

#### Three-switch result before further PPU corrections

The unmodified AGE `lcd-align-ly-cgbE` ROM is traced on CGB-E using the same
owned boot on both cores. Bounded optional trace adapters record STOP entry,
its step end, settling-countdown completion, first-resumed-instruction boundaries,
LCD enable and CPU reads. Register observations include KEY1, DIV's full
counter, TIMA, IF, IE, STAT, physical and visible LY, the PPU counter coordinate,
PC and the result-array destination. CGB CPU T-cycles and normalized 8-MHz
clocks remain distinct. SameBoy's internal `cycles_for_line` is a different
coordinate from GBB's dot; those numbers are retained without treating them
as identical hardware timestamps. Callback and public `GB_run` boundaries
are labeled separately. Both observed/plain terminal state hashes, registers,
1024 WRAM bytes and endpoint clocks agree independently within each core.
Only the copied reference save-state buffer's unused host RTC timestamp is
masked, as in the earlier pinned observer. No emulated state is patched.

The first failing block has three switches since its LCD enable (overall
switches 25..27, LCD epoch 18, result destination C080). In normalized ticks:

| Switch | Direction | GBB entry / first resumed instruction end | SameBoy entry / first resumed instruction end | Window difference |
| --- | --- | --- | --- | --- |
| 25 | normal to double | 17,624,732 / 17,755,836 | 17,624,708 / 17,755,808 | +4 |
| 26 | double to normal | 17,755,868 / 18,018,040 | 17,755,840 / 18,018,014 | -2 |
| 27 | normal to double | 18,018,104 / 18,149,216 | 18,018,078 / 18,149,186 | +4 |

GBB's entry physical LY:dot coordinates are 0:40, 143:404 and 123:194;
settling ends at 143:382, 123:150 and 113:76. KEY1 is prepared before each
STOP and selects the opposite speed; DIV resets at STOP and advances during
the established long interval, with the existing held edge cycles. TIMA is
zero and disabled in this AGE sequence. IE is zero, so the pending VBlank
request (IF=E1 here) cannot cause a CPU dispatch. The PPU advances throughout
CPU suspension. Consequently an interrupt-recognition delay does not explain
this particular first failing block.

The three complete windows accumulate +6 normalized ticks against the
reference; prior epochs already have clock differences, so raw absolute
endpoint differences must not be mistaken for this block's drift. First
hardware-expectation divergence remains the read at PC=1944, array index 129:
GBB reads LY=1 at physical line 1/dot 0 instead of expected 0. SameBoy reads
zero at this sample, but fails subsequent samples in the same block. AGE's
hardware table explicitly expects an alignment-dependent `LY & (LY+1)` glitch.
It is therefore not evidence for adjusting a global STOP constant until one
final LY byte matches. No per-switch hardware waveform identifies an exact
first electrical transition; CPU-read expectations and independent software
window durations are different evidence. The cause of the missing glitch,
its CPU/PPU alignment relation and the residual STOP boundary accounting remain
unresolved. No speed-switch constant or CPU timer gating is changed.

The trace sources and controls are retained for reproducibility. Early local
v1/v2 timestamp experiments are discarded: timestamps outside `GB_run` must
not add its retained `cycles_since_run` a second time. The final read-only
observer reproduces the v3 STOP durations above, with separate inside/outside
clock handling. Intermediate attempts to force PPU synchronization with public
register reads changed deferred serialized PPU state on other test cases and
were rejected. The final observer reads raw, potentially deferred reference
PPU fields; actual executed CPU reads are its synchronized witnesses. It passes
observed/plain controls on all selected LY/STAT/three-switch cases. Reference
`cpu_t=0` means unavailable; only normalized 8-MHz clocks are compared across
cores. These diagnostic corrections do not change either emulator.

#### Confirmed revision boundaries and corrections

The checkpoint broad run reproduces **298 passed, three network skips and the
same seven historical SGB/audio failures** (308 selected, 646.35 s, CTest exit
8). No correction was made before that reproduction completed. The pending
VBlank/HDMA diff and all previously committed GDMA/LY153/SVBK work are retained.

Two bus-visible defects are independently qualified by AGE's pinned,
hardware-derived schedules. AGE source is pinned at
`1f5bc10e2cb60b86c19f8d0287ff78f410c4f639`; the expected arrays are also
verified to occur verbatim in the unchanged local test ROMs. SameBoy is pinned
at `208ba4afabffab9edde416f2dbb8ae459e34adb8` (1.0.3, observer ABI 15).

1. **CGB-C normal-speed LY153 readback.**
   [AGE's LY schedule](https://github.com/c-sp/age-test-roms/blob/1f5bc10e2cb60b86c19f8d0287ff78f410c4f639/src/ly/ly.inc)
   and its CGB-B/C hardware wrapper expect zero at the read ending at GBB's
   physical 153:4 (PC 17F4, result index 21). GBB instead returned 99. The
   Gambatte `lycint152_ly153_3_dmg08_cgb04c_out00` case independently reports
   the same error at PC 1068. CGB-E correctly returns 99 at that phase. An
   authored 288-read sweep per revision also shows that CGB-C's double-speed
   LY reads already agree with the reference. The correction therefore changes
   **only CGB-C normal-speed LY bus readback**, to the counter-dot-4 boundary;
   double-speed C, E/alias, CGB0 and AGB retain their existing boundary. Physical
   LY remains 153, the mode remains VBlank, and the comparator is unchanged.
   This qualifies the observable bus schedule, not a universal model of early
   CGB silicon or its unsupported staged speed transition.
2. **CGB-E frame-wrap mode readback.**
   [AGE's STAT schedule](https://github.com/c-sp/age-test-roms/blob/1f5bc10e2cb60b86c19f8d0287ff78f410c4f639/src/stat-mode/stat-mode.inc)
   explicitly distinguishes CGB-E's retained mode 1 from CGB-B/C's intervening
   mode 0 in normal speed. GBB incorrectly returned mode 0 on E at physical
   0:0. Two normal-speed reads (indices 381/417, PC 167E) and two double-speed
   reads (729/765, PC 1A27) now return the hardware-expected mode 1. Internal
   STAT mode-2 source timing, physical wrap, next-dot mode 2, VBlank IF and
   frame-ready timing are unchanged. The correction applies to E and its
   existing `cgb` alias. CGB-C, CGB0, AGB and monochrome compatibility do not
   inherit an unqualified revision change. In particular, C's double-speed
   frame-wrap disagreement remains open.

The exact C/E profiles are derived during both post-boot and power-on bus
initialization. They are not new serialized machine state. The existing
no-argument PPU LY API remains available; bus reads supply the current CPU
speed to its additional overload. Save-state version 46 and its binary layout
are unchanged. I/O trace records also use the owning bus speed so their LY fields
cannot contradict CPU readback at the revised boundary. The new revision
contract covers both speeds, literal/batched
peripheral clocks, an executed LDH read, physical LY/mode/frame invariants,
owned-boot configuration and both version-46 and version-45 state loads.
The isolated checkpoint build fails the new readback assertions; the corrected
build passes. No CPU instruction duration or speed-switch constant changes.

The normal-speed C/E STAT HBlank mismatch previously described as SCX=4 was
mislabelled: index 48 belongs to **SCX=1**. The other startup differences are
SCX=5 and SCX=9 (fine scroll 1). The observed bytes, PCs and counters in the
preceding evidence were correct; the SCX interpretation is corrected here.

#### STAT source versus acknowledgment: bounded first differences

Four unchanged Gambatte late-retrigger ROMs now have bounded traces after the
first PC=1000, retaining CPU IF reads, LYC/IF writes, vector-step boundaries
and intervals over which IF changes. `--stat-window` uses existing debug
interfaces. Intervals bracket an event within a CPU step; they are not falsely
presented as its exact electrical edge. Both cores pass repeated observed/plain
serialized-state, register, WRAM and clock checks for all four cases.

For normal-speed `lyc0irq_late_retrigger_2`, both cores write LYC=0 at normalized
clock **9,061,856**, explicitly set IF at **9,062,536**, and finish the next
STAT entry at **9,062,592**. IF has been cleared at that boundary in both.
GBB then raises STAT during the vector JP in **(9,062,592, 9,062,624]**; the
reference retains IF clear. At PC 1003 / 9,062,688, GBB reads E2 versus the
hardware-expected/reference E0. At entry completion GBB's comparator flag is
still clear at physical 153:8, whereas the reference's materialized raw state
already retains coincidence. Thus this normal-speed divergence occurs after
identical CPU-entry clocks; a generic interrupt-recognition delay is not the
explanation. Comparator/source phase versus acknowledgment overlap remains
unresolved without a qualifying hardware edge witness.

For normal-speed `lyc153irq_late_retrigger_2`, entry also completes at the same
clock in both (9,062,576). Both subsequently read **E2**, but hardware expects
**E0**. This reference disagreement is preserved. The two double-speed cases
retain a four-normalized-tick prior alignment difference, so equal absolute
clocks must not be fitted by subtracting an offset. Existing CGB-C coincidence
readback differences remain separately observable: LYC=152 at physical 153:0
in normal speed; LYC=153 at 153:8; and LYC=152/153 at 153:2 in double speed.
The authored C sweep improves from 280/288 to 283/288 only because three LY
reads are corrected; its five comparator/IF disagreements remain. E remains
288/288. A bus IF read can lag an already-pending internal request; bit readback,
source level, acknowledgment and CPU recognition must not be conflated.

No STAT suppression window, shared-line equation or coincidence phase is
changed on this evidence. Existing settled-LYC-write, IF-clear/shared-source,
GDMA-deferred interrupt and save/load contracts remain strict.

#### SCX-dependent HBlank: paired bus observations

`scripts/cgb_hblank_phase_probe.py` authors a scroll-only grid: SCX 0..7,
startup/next line, both speeds, no window/objects, IE=0, LYC=FF and the same
owned boot. STAT and VRAM are sampled in separate, otherwise equivalent
instruction schedules. There are **1,216 paired schedules** across C/E, each
repeated with and without observation. A contract verifies that executed CPU
samples reach the declared physical line/dot schedule. The dot-independent
[Pan Docs rendering description](https://gbdev.io/pandocs/Rendering.html)
provides context, not exact revision-specific edge expectations.

Sixteen paired schedules differ from SameBoy; they form these groups, on both
revisions:

| CPU schedule | SCX / GBB counter dot | STAT mode GBB / reference | VRAM GBB / reference | Interpretation |
| --- | --- | --- | --- | --- |
| Startup, normal | 1:252, 5:256 | 3 / 0 | FF / 00 | First-line fine-scroll handoff; both mode and access differ |
| Next line, normal | 3:256, 7:260 | 0 / 0 | 5A / 00 | Transfer-tail bus data/address conflict, distinct from mode readback |
| Next line, double | 1:254, 3:256, 5:258, 7:260 | 0 / 3 | 5A / FF | Odd fine-scroll boundary; both mode and access differ |

The normal-mode startup and double-speed mode differences also occur in AGE's
hardware-derived tables. The reference-only transfer-tail returned data is
not promoted to hardware truth. These observations narrow the problem beyond
STAT alone, but do not establish whether fetcher/output-tail timing, CPU bus
sampling or PPU clock alignment is the root cause. No fine-scroll-specific
constant, pixel FIFO change or HDMA offset is introduced. Window and object
interactions still require qualification; the existing broader pixel/access
contracts and Acid2 are retained as independent regression controls.

#### Before/after external and commercial evidence

| Selection | Checkpoint | Corrected | Classification |
| --- | --- | --- | --- |
| Gambatte original CGB-C LY0 | 52/63 | **53/63** | LY153 normal-speed case corrected; other ten failures unchanged |
| Gambatte first-VBlank | 20/22 | **20/22** | Two prior LCD-alignment failures remain |
| AGE original native C/E | 1/8 | **2/8** | CGB-C LY now passes; six failures remain |
| AGE expanded native C/E | 4/18 | **5/18** | Same new pass; thirteen failures remain |
| AGE C/E normal STAT, differing bytes | 3 / 5 | **3 / 3** | E frame-wrap reads corrected; SCX startup discrepancies remain |
| AGE C/E double STAT, differing bytes | 37 / 37 | **37 / 35** | E frame-wrap reads corrected; C wrap and odd-SCX tails remain |
| AGE E LCD-aligned LY, differing bytes | 46 | **46** | Three-switch alignment/glitch unresolved; SameBoy also differs at nine samples |
| Authored E LY153 / settled LYC writes | 288/288; 24/24 | **288/288; 24/24** | Preserved |
| Authored C LY153 | 280/288 | **283/288** | Five comparator/IF observations unresolved |
| Authored E VBlank/STOP CPU windows | 52/52 | **52/52** | Preserved; clock differences remain separate |
| Live GDMA timing | 6/6 | **6/6** | Normal 72/136/8200, double 68/132/8196 normalized ticks preserved |
| Acid2 | Exact | **Exact** | Zero differing pixels against checkpoint, SameBoy and suite PNG |
| Controlled commercial captures | 10/14 exact | **11/14 exact** | DWM2 900 corrected; three pre-existing capture discrepancies remain |

AGE's remaining expanded failures are both LCD-alignment cases, both normal
STAT cases, both double-speed STAT cases, both speed-switch mode-0 cases,
C STOP-prefetch, C/E TIMA, and C/E channel-2 length timing. E LY, C LY, both
DIV tests and E STOP-prefetch pass. None is newly failing. The channel-2 cases
are recorded as part of the existing selection; no audio implementation is
investigated or modified. The remaining ten Gambatte identifiers are the
preceding eleven-case table minus `ly153_3`; their expected bytes remain intact.
SameBoy still fails the normal CGB-C wrap expectations that distinguish C/E,
and the normal LYC153 late-retrigger hardware expectation.

All fourteen commercial captures repeat twice with events and once without;
state/capture metadata and image bytes agree within each current take. Dragon
Warrior Monsters 2 at 900 intervals improves from 325 differing pixels to
**zero**. A fresh SameBoy capture is repeated twice at the original unchanged
126,403,224-tick target and is byte-identical to GBB. Remaining differences are
Bionic Commando 900 (two pixels), Shantae 300 (371), Shantae 600 (178).
Super Mario Bros. Deluxe and Pokémon Puzzle Challenge retain exact images,
although polling PC and some instruction-boundary overshoot/dot values shift.
Those raw changes are retained, not hidden by a changed capture target. No
other controlled image worsens. The full 300-capture catalogue and strict
private gate are **not** rerun or approved here; the last established strict
baseline result remains 44 rejected captures across 26 ROMs.

The CGB-C LCD-alignment ROM is independently retraced with the same owned
boot. Its differing read count changes **321 to 320**. After the fixed sample
at index 21, the first mismatch is now index **40**, PC **186D**: GBB reads
LY=0A at physical 10:140 / normalized clock 10,425,736; hardware expects 00,
and the reference reads 00 at 10,556,820. This is after its first speed switch.
The 131,084-tick difference exposes GBB's existing unstaged CGB-C transition;
it does not qualify an E-like pause constant for C. SameBoy itself still has
12 mismatching C hardware-table samples. No C staged-transition implementation
is inferred from matching a final LY byte.

There is also an earlier software-boundary witness in the E test: the very
first STOP begins at 10,416,424 on both implementations. The first resumed
instruction ends at 10,547,536 in GBB and 10,547,532 in SameBoy (+4 normalized
ticks). STOP-step ends differ too, but those endpoints represent different
prefetch/pipeline partitions and are not electrical speed-change timestamps.
This earlier difference precedes the three-switch failing block. Hardware's
CPU-read glitch expectations, rather than matching software step partitions,
remain the qualification target.

The bounded DWM2 instruction comparison is repeated after the mode correction:
**947,950 executed-instruction register observations agree** through the
unchanged 50,000,000-normalized-tick target, covering the previous first
register disagreement at observation 709,623 / PC 07F1 (STAT 84 versus 85).
The two endpoint images also agree. The bounded driver does not report its
clock-only accumulator on successful completion, so this is register/image
agreement, not a claim that every instruction timestamp has been validated.
No complete CPU trace is written to disk.

#### Final validation, reproducibility and review boundaries

The headless Release build uses `GAMEBOY_BUILD_TESTS=ON`,
`GAMEBOY_BUILD_SDL=OFF`. The full 310-test audit initially gives **298 passes,
three network skips, and nine failures** in 832.57 s. Seven are exactly the
checkpoint's historical SGB/audio failures. The other two are strict source
fingerprint checks in the GDMA and elapsed-capture research fixtures; all their
live behavioral checks pass. Their explicit **runtime** fingerprints are
updated to the current bus/header, preserving the original source fingerprints
and every historical observation. Both contracts then pass their strict rerun
(2/2, 8.28 s). No expected CPU value, image, audio result, tolerance or failure
classification is changed.

After the final I/O-trace consistency correction, the complete relevant native
CGB/PPU/CPU/timer/STAT/GDMA/save-state selection passes **54/54** in 48.13 s.
This includes the 4,928-case hardware-model matrix, partial GDMA replay, both
new contracts and all existing live CGB research contracts. ASan/UBSan pass
**9/9** after rebuilding every selected target (76.64 s), including the new
revision contract and its trace/legacy-state cases. Leak detection is disabled.
Across the broad audit and corrected strict reruns, the final result is
**300 passing checks, three skips and only the seven established SGB/audio
failures**. This is a cumulative result, not a claim that the initial broad
invocation exited successfully; its exit status remains 8. A follow-up broad
name-based timing filter also selected the historical native SGB PPU/DMA audio
replay; it still fails its existing PCM assertion. The final exact CGB selection
above has no suppressed failure or skip.

The unchanged historical failures are:

- `gameboy_sgb_host_local_titles`
- `gameboy_sgb_host_combined_local_titles`
- `gameboy_snes_apu_audio_engine_local_titles`
- `gameboy_sgb_local_native_frame_replay`
- `gameboy_sgb_local_native_ppu_dma_replay`
- `gameboy_sgb_local_native_host_bus_replay`
- `gameboy_sgb_local_native_reference_clock_replay`

They retain the earlier pre-existing classification against `98afae3` and
`6cc410a`; those old-commit audio investigations are not repeated here. No
SGB/audio implementation is modified. Skips remain LAN discovery, end-to-end
TCP link and real TCP link harness. No newly introduced behavioral regression
or final test timeout is found. Extended SGB/private matrices, TSan, GUI/platform
builds, physical hardware and a new 300-capture private gate are not run in this
focused investigation.

Exact commands (replace external checkout/input paths as appropriate):

```sh
cmake -S . -B build-cgb-followup-evidence/build \
  -DCMAKE_BUILD_TYPE=Release -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF \
  -DGAMEBOY_ENABLE_RELEASE_IPO=OFF
cmake --build build-cgb-followup-evidence/build --parallel 4
ctest --test-dir build-cgb-followup-evidence/build \
  -LE 'private|sgb-firmware-extended|performance' --output-on-failure --parallel 4
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_(cgb.*|gdma_contract|ppu.*|stat_irq.*|timer_contract|cpu_contract|save_state.*|hardware_model.*)$' \
  --output-on-failure --parallel 4

# Optional pinned SameBoy 1.0.3 observer; reads headers/ABI, not core source.
cc -O2 -DGB_INTERNAL -I/path/to/SameBoy scripts/sameboy_cgb_phase_trace.c \
  /path/to/SameBoy/build/lib/libsameboy.a -lm -ldl -o /tmp/sameboy-cgb-phase
python3 scripts/cgb_phase_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy /tmp/sameboy-cgb-phase --model cgb-e \
  --rom /path/to/age-test-roms/lcd-align-ly/lcd-align-ly-cgbE.gb \
  --output /tmp/new-cgb-three-switch-research
# Repeat with cgb-c and lcd-align-ly-cgbBC.gb for the early revision.
python3 scripts/cgb_phase_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy /tmp/sameboy-cgb-phase --model cgb-c --stat-window \
  --rom /path/to/gambatte/ly0/lycint152_lyc0irq_late_retrigger_2_dmg08_cgb04c_outE0.gbc \
  --output /tmp/new-cgb-stat-research
python3 scripts/cgb_hblank_phase_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy /tmp/sameboy-cgb-phase --output /tmp/new-cgb-hblank-research
python3 scripts/validate_stat_irq.py \
  --probe build-cgb-followup-evidence/build/gbb_stat_irq_probe \
  --rom-directory /path/to/gambatte/ly0 --model cgb-c \
  --output /tmp/new-cgb-c-ly0-report.json

cmake -S . -B build-cgb-followup-evidence/asan -DCMAKE_BUILD_TYPE=Debug \
  -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF \
  -DGAMEBOY_ENABLE_RELEASE_IPO=OFF -DGAMEBOY_ENABLE_SANITIZERS=ON
cmake --build build-cgb-followup-evidence/asan --parallel 3 --target \
  gameboy_cgb_vblank_entry_contract_tests gameboy_cgb_vblank_contract_tests \
  gameboy_cgb_revision_boundary_contract_tests gameboy_cgb_speed_switch_contract_tests \
  gameboy_gdma_contract_tests gameboy_save_state_contract_tests \
  gameboy_stat_irq_contract_tests gameboy_ppu_timing_contract_tests gameboy_timer_contract_tests
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir build-cgb-followup-evidence/asan \
  -R '^gameboy_(cgb_vblank_entry_contract|cgb_vblank_contract|cgb_revision_boundary_contract|cgb_speed_switch_contract|gdma_contract|save_state_contract|stat_irq_contract|ppu_timing_contract|timer_contract)$' \
  --output-on-failure --parallel 2
```

The exact 18-case AGE selection can be reproduced with the existing external
suite API (expected failures remain failures):

```python
from pathlib import Path
import sys
sys.path.insert(0, 'tests')
import run_external_suites as suites
rom_root = Path('/path/to/age-test-roms')
out = Path('/tmp/new-age-cgb-selection'); out.mkdir(exist_ok=False)
runner = Path('build-cgb-followup-evidence/build/gbb_test_runner').resolve()
cases = suites.age_cases(rom_root, dict(max_cycles=50000000, gate='research'))
cases = [c for c in cases if c.rom.parts[-2] in
         ('ly', 'lcd-align-ly', 'stat-mode', 'speed-switch')
         and c.model in ('cgb-c', 'cgb-e') and not c.compatibility_colors]
for case in cases:
    result = suites.run_case(case, runner, out)
    print(result.case_id, result.status)
```

All locally retained commands/results are under ignored
`build-cgb-phase-evidence/`: checkpoint archive, `ctest-final.log`,
`provenance-recheck.log`, `cgb-contracts-final.log`, `asan-review-tests.log`,
`age-final/`, `gambatte-final.json`, `gambatte-vblank-final.json`,
`three-switch-review-final/`, `stat-windows-final/`, `cgb-c-align/`,
`ly-models-traced-after/`, `hblank-grid-qualified-observer/`, `gdma-final/`,
`acid2/`, `controlled/`, `dwm2-live/` and `instructions/`. Public test ROMs and
private screenshots remain local, never bundled into the source changes.
Python compilation, C/C++ builds, JSON parsing and diff whitespace checks pass.
Semantic review verifies that all eight changed tracked research JSONs and
both initial untracked research evidence bodies retain their original
measurements and source fingerprints, apart from explicit runtime metadata.

The final working tree has **27 modified/new files**, grouped for review:

- Production: `include/gameboy/ppu.hpp`, `src/memory_bus.cpp`, `src/ppu_timing.cpp`.
- Build/documentation: `CMakeLists.txt`, `CHANGELOG.md`, `docs/accuracy.md`.
- Diagnostic sources: `scripts/cgb_switch_vblank_probe.py`,
  `scripts/cgb_phase_probe.py`, `scripts/cgb_hblank_phase_probe.py`,
  `scripts/cgb_phase_trace.h`, `scripts/gbb_cgb_phase_trace.cpp`,
  `scripts/sameboy_cgb_phase_trace.c`.
- Contracts: `tests/cgb_vblank_probe_tests.py`,
  `tests/cgb_vblank_entry_contract_tests.cpp`,
  `tests/cgb_switch_vblank_probe_tests.py`,
  `tests/cgb_revision_boundary_contract_tests.cpp`, `tests/cgb_phase_probe_tests.py`.
- Historical runtime metadata in `tests/fixtures/external-reference/`:
  `cgb-elapsed-anchor.json`, `cgb-gdma.json`, `cgb-object-access.json`,
  `cgb-pixel-access.json`, `cgb-pixel-frontier.json`, `cgb-pixel-phase.json`,
  `cgb-vblank-followup.json`, `cgb-vram-tail.json`.
- Initial pending research evidence in that same directory:
  `cgb-speed-vblank-failures.json`, `cgb-vblank-entry.json`.

Suggested independently reviewable commit boundaries, **not executed**:

1. The prior native VBlank/line-144 HDMA correction, its authored entry/STOP
   evidence and contracts. GDMA and earlier LY153/SVBK changes already have
   commits and should not be duplicated.
2. The new qualified CGB-C LY bus and CGB-E wrap-mode corrections, derived
   profiles, I/O trace consistency and direct current/legacy-state contract.
3. The bounded STOP/STAT/revision/HBlank research tools, their controls and
   this follow-up evidence. Runtime fingerprints and relevant documentation
   should accompany each split and be regenerated against each commit's own
   source state so every intermediate commit remains testable.

The next evidence target is a hardware-derived reduced three-switch witness
that separates STOP fetch, divider hold, PPU alignment and resumed-instruction
phases, including C/E differences and AGE's LY-glitch samples. Independently
qualify the C STAT-source/acknowledgment overlap and the paired odd-SCX access
boundary before changing comparator, CPU acknowledgment, pixel tail or HDMA
scheduling. Full private-baseline review remains separate. No commit, push,
publication, private infrastructure operation or approved-baseline update is
performed.

### Local validated checkpoint (2026-10-20)

The preceding proposed checkpoint is now preserved locally. GDMA and the
original LY153/SVBK correction were already committed as `6cc410a` and
`e774b00`. The remaining PPU corrections, direct contracts, authored VBlank
probe and historical runtime provenance form one coherent implementation
checkpoint: their shared source fingerprints make an artificial per-hunk
split less useful. Bounded STOP/STAT/HBlank research adapters and the preceding
investigation notes form a separate diagnostics/documentation checkpoint.
All 27 files were checked byte-for-byte against the retained review inventory;
no generated ROM, capture, temporary build or unrelated file is included.
The unchanged working implementation repeats all **54/54** focused contracts
(49.11 s) before checkpointing. These are local commits only. New three-switch
research remains outside this checkpoint and will remain uncommitted.

### Reduced LCD-on three-switch witness (2026-10-20)

The validated checkpoint is preserved in two **local-only** commits:
`0b32beb04b281310171af523ea8ae86d55726d2b` contains the native first-VBlank,
line-144 HDMA and C/E register-phase corrections, contracts, authored VBlank
probe and matching runtime provenance. `f2082a37ff4dfee359848b4a8a8d332071e1f09a`
contains the bounded research adapters and preceding investigation notes.
The pre-existing GDMA and original LY153/SVBK commits remain `6cc410a` and
`e774b00`. Their work is not duplicated. The checkpoint changes are grouped
around shared PPU source/fingerprint dependencies rather than artificially
staging incompatible provenance. All 27 pending files matched the retained
SHA256 review inventory; no generated artifact was staged. Status was clean
after the second commit. No history was amended, reset or overwritten, and
nothing was pushed. The research described below remains **uncommitted**.

#### Reproduction and reduction

The unchanged `lcd-align-ly-cgbE.gb` again fails its Fibonacci-register protocol.
Its first wrong hardware-table read remains index 129, PC **1944**: expected
LY=00, observed 01 at physical **1:0**, normalized clock **18,187,348**. The
reference reads 00 at instruction-end clock 18,187,318. The original ROM is
not patched. Both observed runs repeat and their complete serialized-state
hashes agree with the observer-disabled take within each implementation.

`scripts/cgb_three_switch_probe.py` independently assembles a small ROM-only
witness. It sets DI, a known stack, IE=0, STAT sources off, LYC=0 and TAC=0,
sets pending IF=1, enables LCDC=81, and executes exactly three repetitions of
JOYP=30 / KEY1=01 / STOP 0. It then waits **9312 machine cycles**, calls the
read routine, reads LY, stores it, waits **213 machine cycles**, and reads LY
again. The long delay is an independently authored counted BC loop (7*N+2
machine cycles plus NOP padding), not AGE's delay implementation. Only the
public instruction schedule and hardware-derived expectation are used.
The executable main body is 82 bytes and the two-read routine is 218 bytes;
the generated ROM is padded to 32 KiB with an original header and no assets.
Earlier AGE blocks, its result compaction and graphics are unnecessary.

The schedule comes from [AGE's pinned LCD-alignment test](https://github.com/c-sp/age-test-roms/blob/1f5bc10e2cb60b86c19f8d0287ff78f410c4f639/src/lcd-align-ly/lcd-align-ly.inc):
row 16, `TEST 3,(456*41-72)/2`, samples 128 and 129, expected **00,00**.
The E wrapper records a physical CGB-E / CPU-CGB-06 pass on 2022-03-13.
The reduction itself has **not** been tested on hardware, so equivalence to
that qualification must not be assumed solely from source arithmetic.
Instead, both cores are run against the unchanged original first. The reduced
witness reproduces its actual read values **and every relative read timestamp**
for the selected block. Its eight-read extension independently preserves all
eight original observations and relative timestamps in each implementation.
This proves the reproduced software failure is the same observed sequence;
it does not identify an electrical edge or independently qualify the new ROM.

Relative to the first STOP's software instruction boundary, the first two
read-instruction ends are **561748 / 562616** normalized 8-MHz ticks in GBB
and **561742 / 562610** in SameBoy. Reduced PCs are **0300 / 03D7**; the latter
maps to original PC=1944. GBB samples physical 0:22 then 1:0 and returns 0,1.
No previous 24 STOPs or long-running initial DIV value are required to obtain
this result. Both use the same owned boot (SHA256
`c8937124cd7dcafc036dcad3ad46008ea57b4e76abfa3da6012ff8bdbd7687d0`), native
model, deterministic input and identical generated instructions. Undefined
power-on memory is not treated as universally equal between implementations;
this witness uses an explicit stack and initialized result writes only.

The full row retains the important independent-reference disagreement:

| Source | Eight LY bytes, hexadecimal |
| --- | --- |
| AGE hardware table | 00 00 00 02 80 98 00 00 |
| GBB, original and reduction | 00 01 02 03 90 99 00 01 |
| SameBoy, original and reduction | 00 00 01 02 90 99 00 00 |

The hardware table explicitly identifies an `LY & (LY+1)` glitch. SameBoy
matches the first failing GBB byte but does not reproduce the later glitch
samples either. A shorter pause that merely makes the second byte zero would
not demonstrate correct LY bus behavior for this row. No STOP constant,
register comparator, PPU pipeline, divider gating or CPU resume path is changed.

#### Per-switch observations and hypothesis controls

The bounded `--switch-window` observer extension records selected suspended
CPU steps, including divider rollover and the final held cycles. It preserves
the 2048-event limit. The reference additionally uses its public memory-read
callback, returns the already computed value unchanged, and performs no new
bus read. Raw reference LY/dot fields remain deferred internal coordinates;
they must not be compared as synchronized physical dots. Actual CPU-read
values and bus-callback timestamps are separately labeled. Observer/repeat/plain
serialized-state and result checks guard all matrix runs. No full CPU trace is
written to disk.

This reduced GBB trace uses normalized ticks from its first STOP boundary.
Each tuple is physical LY:dot. KEY1 alternates 7F->FE, FF->7E, 7F->FE.
STAT at the entries is 84,80,83; IE remains 00 and IF remains E1 in this case.

| Switch / PC | Speed | Entry tick / LY:dot | STOP-step end | Suspension end / LY:dot | First resumed instruction end |
| --- | --- | --- | --- | --- | --- |
| 1 / 017E | normal->double | 0 / 0:40 | 8 / 0:44 | 131092 / 143:382 | 131104 |
| 2 / 0188 | double->normal | 131136 / 143:404 | 131140 / 143:406 | 393284 / 123:150 | 393308 |
| 3 / 0192 | normal->double | 393372 / 123:194 | 393380 / 123:198 | 524464 / 113:76 | 524480 |

CPU PCs stay 0180,018A,0194 throughout their suspensions; no foreground or
interrupt instruction executes there. CPU T-cycle suspension counts remain
131084,131072,131084, giving 131084,262144,131084 normalized ticks at the new
speed. DIV resets to zero at the STOP step, advances during the long interval,
wraps at 65536, and is zero at each settling end. The normal->double last
12 T-cycles and first resume machine cycle retain the existing divider hold.
Selected intermediate samples show 32768-count progression. Normal speed has
one PPU dot per CPU T-cycle, double speed one per two T-cycles; the sampled
physical coordinates account for the four-dot-shorter initial LCD line. The
PPU continues and wraps during suspension. This is consistency evidence for
the current clock accounting, not a hardware measurement of pause duration.

The corresponding reference entry-to-resumed-instruction windows still differ
by **+4,-2,+4** normalized ticks (GBB minus reference), accumulating +6 over the
three windows. The reduced third resumed instruction is LD BC,d16 rather than
AGE's PUSH AF; its nominal length changes both endpoint windows equally, and
subsequent complete read schedules still match their respective original run.
The original whole-test first STOP also retains the earlier +4 software-window
difference before the first hardware-table error. API step partitions and
prefetch phases do not establish which electrical edge is wrong.

At the reduced failing reference read, the new pass-through bus callback sees
LY=0 at **562606** normalized ticks from first STOP, four ticks before its
instruction-end observation at 562610. GBB's own LD A,[DE] samples after its
second machine-cycle tick, at 562616. The reference's raw internal scanline field is
1 at its callback, but readable LY is 0 and becomes 1 by instruction
end. This narrows the software sampling/alignment evidence; it is not proof of
a universal ten-tick hardware error. The reference still misses other hardware
bytes, and a hardware bus/PPU-phase witness is still required.

| Independent control, CGB-E | GBB two bytes | SameBoy two bytes | Supported conclusion |
| --- | --- | --- | --- |
| Three switches | 0,1 | 0,0 | Reproduced target failure |
| Reset DIV before LCD enable | 0,1 | 0,0 | Arbitrary prior DIV value is not required |
| Slow timer enabled | 0,1 | 0,0 | Disabled TAC is not required |
| LCD disabled | 0,0 | 0,0 | LCD/LY progression is necessary; software STOP-window differences remain |
| One switch, same wait/read code | 30,31 | 30,31 | Control passes reference; not assigned a new hardware expectation |
| Two switches, same wait/read code | 51,52 | 51,52 | Control passes reference; not proof of a common defect for all STOPs |
| Read one M-cycle earlier | 0,0 | 0,0 | Two-dot read placement brackets the disagreement |
| Read one M-cycle later | 0,1 | 0,1 | Disagreement is confined to this read boundary |
| Actual CPU DIV readback | 91,95 hex | 91,95 hex | High-byte DIV agrees; no proof of full divider-phase parity |
| Actual slow TIMA readback | A4,A5 hex | A4,A5 hex | Coarse timer progression agrees in this witness |
| Actual KEY1 readback | FE,FE hex | FE,FE hex | Preparation clears and final double speed agrees |
| Actual IF readback | E1,E1 hex | E1,E1 hex | No interrupt dispatch can explain this IE=0/DI failure |
| Actual STAT readback | 86,80 hex | 86,84 hex | Coincidence/read phase differs at the same boundary too |

The CGB-C matrix is explicitly separate: GBB returns 41,42 for the base
witness versus reference 0,0. Its existing atomic/unstaged transition skips
the long pause; the slow TIMA read control returns 24,25 hex versus A4,A5.
DIV still reads 91,95 in both, demonstrating that divider wrap can conceal
missing full periods. The unchanged hardware-derived DIV suite passes on
both revisions, while their TIMA suites still fail. Thus DIV agreement alone
cannot qualify a transition. C/E timer edge schedules differ in AGE; an E
pause cannot simply be applied globally. No new C-specific pause is inferred.

The [Pan Docs KEY1 description](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md#ff4d--key1spd-cgb-mode-only-prepare-speed-switch)
is rechecked: its short divider-held pause still disagrees with AGE's
hardware-derived running-TIMA expectation discussed above. It supplies no
per-switch waveform for this three-switch schedule. Hardware-revision-specific
oscillator, timer-edge and LCD-read phases remain unresolved hypotheses.

#### Reproduction commands and validation

```sh
# Existing headless Release build and optional pinned SameBoy static library.
cmake --build build-cgb-followup-evidence/build --target gameboy_cgb_phase_trace
cc -O2 -DGB_INTERNAL -I/path/to/SameBoy scripts/sameboy_cgb_phase_trace.c \
  /path/to/SameBoy/build/lib/libsameboy.a -lm -ldl -o /tmp/sameboy-cgb-phase
python3 scripts/cgb_phase_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy /tmp/sameboy-cgb-phase --model cgb-e \
  --rom /path/to/age-test-roms/lcd-align-ly/lcd-align-ly-cgbE.gb \
  --output /tmp/new-original-three-switch
python3 scripts/cgb_three_switch_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy /tmp/sameboy-cgb-phase \
  --original-report /tmp/new-original-three-switch/report.json \
  --output /tmp/new-reduced-three-switch
# Exit 1 preserves the unresolved hardware-derived mismatch; 2 is invalid
# research input/observation. Exit 0 requires both models/cores to match the row.
python3 tests/cgb_phase_probe_tests.py \
  build-cgb-followup-evidence/build/gbb_cgb_phase_trace
```

Every control runs twice observed and once plain, on CGB-C and CGB-E (28 paired
cases, 168 process takes). The hardware-derived failure remains an explicit
exit-1 research result, not a passing pin for wrong LY. The ordinary deterministic
contract tests exercise bounded construction, unchanged state, suspended PC,
CPU/PPU clock accounting and read spacing without labeling incorrect LY values
as correct. The extension changes diagnostic utilities only; production CPU,
PPU, DMA, timers, interrupts, save-state layout and public emulator APIs remain
byte-identical to the checkpoint.

The starting and final results of this investigation are:

| Validation | Starting checkpoint | Final research state |
| --- | --- | --- |
| Gambatte original / CGB-C | 53/63 | 53/63, same ten failures |
| Gambatte focused VBlank / CGB-C | 20/22 | 20/22, same two failures |
| AGE original / native C/E | 2/8 | 2/8, same six failures |
| AGE expanded / native C/E | 5/18 | 5/18, identical per-case verdicts |
| Focused project contracts | 54/54 | 54 passing after one unchanged timeout rerun |
| Selected ASan/UBSan contracts | 9/9 | 9/9, 113.20 s |
| Diagnostic unit/integration tests | 4/4 | 6/6, 4.185 s; also 6/6 under ASan/UBSan, 46.802 s |
| Live authored GDMA comparisons | 6/6 | 6/6, 72/136/8200 and 68/132/8196 ticks |
| Acid2 | Pixel-exact | Exact to checkpoint and distributed reference PNG |
| Controlled commercial images | 11/14 exact | 11/14 exact; all three takes per target agree |
| Broad selected project suite | 300 pass / 3 skip / 7 historical fail | 300 pass / 3 skip / 7 historical fail, single complete invocation |

The focused final invocation initially passed 53/54 with one 60-second timeout
in `gameboy_cgb_pixel_access_probe_contract` while broad/capture checks ran
concurrently. The unchanged test passes its isolated rerun in **34.14 s**
(34.17 s invocation), without increasing its timeout or weakening any check.
The same contract also passes in the broad run. The pre-checkpoint 54/54
invocation took 49.11 s; the contended final invocation took 125.44 s and exited
8. This transient resource-related timeout is disclosed rather than labeled
an initial all-pass run. No reproducible new behavior failure is observed.
The broad invocation takes **796.36 s** and exits **8** for its seven historical
failures, retaining all assertions:

- `gameboy_sgb_host_local_titles`
- `gameboy_sgb_host_combined_local_titles`
- `gameboy_snes_apu_audio_engine_local_titles`
- `gameboy_sgb_local_native_frame_replay`
- `gameboy_sgb_local_native_ppu_dma_replay`
- `gameboy_sgb_local_native_host_bus_replay`
- `gameboy_sgb_local_native_reference_clock_replay`

Their established pre-existing classification is retained; no audio root-cause
investigation or SGB implementation change is made. Skips are LAN discovery,
end-to-end TCP link and real TCP link harness. The commercial GBB outputs are
repeated twice observed and once plain against retained independently captured
SameBoy images at the unchanged controlled-start targets. Dragon Warrior
Monsters 2 at 900 remains exact. Bionic Commando at 900 still differs by two
pixels; Shantae at 300/600 still differs by 371/178. All fourteen images are
byte-identical to the preceding validated implementation. A fresh full
commercial reference catalogue or private gate is not run or approved.
The earlier 947,950-instruction DWM2 register comparison is retained evidence,
not falsely reported as repeated here. The current Acid2 image equals both the
retained checkpoint and distributed PNG; its earlier SameBoy equality is
retained evidence, not a fresh reference Acid2 execution.

Commands for the repeated validation are the headless/focused/sanitizer commands
in the preceding section. In addition:

```sh
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_cgb_pixel_access_probe_contract$' --output-on-failure --parallel 1
cmake --build build-cgb-followup-evidence/asan --target gameboy_cgb_phase_trace
ASAN_OPTIONS=detect_leaks=0 python3 tests/cgb_phase_probe_tests.py \
  build-cgb-followup-evidence/asan/gbb_cgb_phase_trace
python3 scripts/cgb_lcd_event_probe.py \
  --gbb-capture build-cgb-followup-evidence/build/gbb_lcd_event_capture \
  --sameboy-capture /path/to/pinned/sameboy-lcd-events \
  --output /tmp/new-live-gdma-research
```

All evidence is retained under ignored `build-cgb-three-switch-evidence/`:
`original-protocol/`, `original-e/`, `reduced-bus-final/`, `age/`,
`gambatte.json`, `gambatte-vblank-raw.json`, `checkpoint-contracts.log`,
`contracts-final.log`, `timeout-recheck.log`, `broad.log`, `asan.log`,
`asan-observer-tests.log`, `probe-tests-reviewed.log`, `gdma/`, `acid2/` and
`controlled/`. Pinned AGE support files were fetched as public test material
and checked against Git blob hashes in its retained pinned tree. Only reference
headers/API declarations and behavioral callbacks were used; no reference
emulator implementation was read or copied. Python, C11 and C++17 syntax and
diff whitespace checks pass. Leak detection is disabled for sanitizer runs.
Physical hardware, extended private/SGB matrices, TSan and platform/GUI builds
are not exercised here. The approved 300-image baseline is unchanged, as are
NAS deployment, locking, release procedures and remote branches.

Remaining uncommitted changes are limited to this document,
`scripts/cgb_three_switch_probe.py`, the bounded extensions to
`scripts/cgb_phase_probe.py`, `scripts/gbb_cgb_phase_trace.cpp`,
`scripts/sameboy_cgb_phase_trace.c`, and `tests/cgb_phase_probe_tests.py`.
There is no production-code diff against the checkpoint and nothing staged.
No experimental commit is created.

The next qualification target is this reduced ROM's LY-read bus phase on
physical CGB-E and CGB-C, preferably including the complete eight-sample row
and the +/- one-machine-cycle controls. Distinguish the oscillator/STOP edge,
DIV/TIMA edges, LCD phase and LY bus-latch glitch before changing any pause
length or global read sampling. A correct implementation must explain the
hardware AND-glitch values as well as the first zero byte. Revision-specific
C suspension, finer timer edges, STAT retrigger/acknowledgment and SCX HBlank
boundaries remain separate unresolved defects. No universal timing correction
is supported by the current evidence.

### Controlled graphics discrepancies: HBlank DMA suspension (2026-10-20)

This investigation begins at local checkpoint `f2082a3`, retaining `0b32beb`
and the earlier GDMA/LY153/SVBK corrections. The six existing uncommitted
three-switch files were archived and their SHA256 values verified before any
edit. Their source bytes are preserved; this section is appended to the
existing document. No commit, push, publication, NAS deployment, transaction,
locking or release-gate operation is performed. The unresolved STOP constants
and complete STOP implementation remain byte-identical to the checkpoint.

#### Conditions and observation controls

All controlled comparisons use the same private input bytes, native CGB-E,
owned boot and elapsed 8-MHz targets after boot unmap at PC=0100. No adjacent
battery file is read or written. The reference is pinned SameBoy 1.0.3 commit
`208ba4afabffab9edde416f2dbb8ae459e34adb8`, internal ABI 15. Its undefined
memory is initialized with the existing explicit `gbb-cold-memory-v1` control
before any boot instruction; this is an experimental control, not a claim of
measured hardware power-on RAM. Color correction is disabled. The boot SHA256
remains `c8937124cd7dcafc036dcad3ad46008ea57b4e76abfa3da6012ff8bdbd7687d0`.

The new bounded graphics adapters accept at most eight increasing targets,
bounded by 200 million normalized ticks. They save RGB output, VRAM banks 0/1,
OAM and both palette RAMs, plus a serialized state and selected registers.
They support the controlled ROM-only/MBC5 native-CGB profile, excluding RTC and
other controller startup assumptions. Exclusive file creation preserves prior
evidence. No full CPU trace is written. Extra state/memory inspection is
checked against an immediate second serialization, two observed executions,
and a plain execution without the extra artifacts. Full state hashes, CPU and
register observations, clocks and RGB output agree within each core. Repeated
memory/state artifacts also agree byte-for-byte. Only the unused host RTC epoch
is masked in the reference's diagnostic state copy; emulated state is not
modified. The reference uses the ordinary capture-time LY synchronization,
never extra per-instruction PPU synchronization for graphics inspection.

Our own v46/47 PPU codec is inspected offline to expose FIFO contents, selected
objects, fetch state and output position without adding public core APIs or
loading/mutating the state. The reference exposes raw fields from its pinned
headers. Reference dot/fetcher enums and our counters are not assumed to be
identical hardware coordinates. `cpu_t=0` in reference records means unavailable;
shared timestamps are normalized 8-MHz units. Public API declarations and
headers, not reference-emulator implementation source, are used.

#### Bionic Commando: two live-scanout pixels, unchanged renderer

The exact 900-interval controlled target is **63,862,764** normalized ticks.
Both implementations stop at that actual clock with **415 completed frames**,
LY=111 and LCD mode 3. GBB's PC is 03DA, PPU dot counter 174; the reference's
software PC is 03DB and its synchronized internal line counter is 182. These
software coordinates are reported separately rather than fitted together.

The only different pixels are **(83,111)** and **(84,111)**, zero based:

| Pixels | GBB RGB | Reference RGB | RGB555 |
| --- | --- | --- | --- |
| (83,111), (84,111) | 189,189,189 | 214,214,214 | retained 5EF7 versus current 6B5A |

Both have SCX=SCY=0, WX=A6, WY=8F, LCDC=E7, STAT=8B, VBK=FE,
BGPI=OBPI=C0. All **16,672 graphics-memory bytes** agree: both complete VRAM
banks, all OAM, and both complete palette RAMs. Our pipeline has no selected
object on line 111 and is not using the window; WY=143 prevents window output
there. These pixels are background, not an OBJ-priority/window/color-conversion
failure. Their background map entry is **99AA**, tile **C3**, attribute **00**,
VRAM bank **0**, tile row bytes at **8C3E/8C3F**, both **00**. The decoded color
is background palette **0**, color **0**, whose current word is **6B5A**.

Our actual output position is **83**, with five queued background pixels,
fetch phase 1, tile C3/attribute 00. Thus pixels 83 and 84 have not yet been
replaced in this scanout. The reference reports output position 85, three
background FIFO entries and the same tile/attribute/zero bitplanes. Its fetcher
enum 5 is not equated to our enum 1. Its pixel output has already replaced the
two cells. The old gray remains in GBB's retained framebuffer at the current
scanout frontier; it is not the result of mapping identical current palette
words to different RGB values.

Earlier/later bounded captures move the difference with the frontier:

| Target | Different coordinates |
| --- | --- |
| 63862732 | x=67..68, y=111 |
| 63862748 | x=75..82, y=111 |
| 63862764 | x=83..84, y=111 |
| 63862780 | x=91..98, y=111 |
| 63862796 | x=99..100, y=111 |
| 63862956 | none |
| 63863020 | none |

Instruction-boundary overshoot is retained in each capture record, so the
varying width is not treated as a fixed pixel offset. At the last two targets,
both are still on LY=111 with 415 completed frames and mode 0. GBB dots are
270/302; the reference's raw counter is deferred to zero in HBlank. Fresh
three-take state-neutral captures confirm both images and all graphics memory
are exact after this scanline finishes. Capturing at the original target still
has the original two differences before **and** after the HDMA correction.

This establishes a partial-frame output/frontier discrepancy, not a completed
background/OBJ composition defect. It does **not** qualify either emulator's
individual pixel-emission edge against physical hardware. No fixed two-pixel
shift, fetcher offset, color patch, completed-frame substitution or capture-target
change is applied to make the original comparison pass. A CPU-synchronized
hardware pixel-output witness is still needed to correct that edge defensibly.

#### Shantae: real graphics-state drift, not identical-state rendering

Both unchanged controlled targets reproduce on the checkpoint and improve with
the correction:

| Target / interval | Completed frames; LY | Checkpoint different pixels | Corrected different pixels | Region before correction |
| --- | --- | --- | --- | --- |
| 21068272 / 300 | 135; 18 | 371 | 0 | x=19..41, y=62..94 |
| 42135468 / 600 | 285; 18 | 178 | 0 | x=94..116, y=61..94 |

The regions follow the character's OBJ art rather than a stationary window or
background boundary. At both endpoints SCX=SCY=0, WX=7, WY=144, LCDC=E7,
STAT=C3, BGPI=OBPI=C0. The window does not cover the visible picture. Before
correction GBB's VBK is FF, while the reference's actual bank selection reads
FE. After correction both read FE. The reference's unused raw FF4F cache byte
is not substituted for its actual bank latch in this comparison.

At **both** original endpoints, VRAM differs in **211 bytes** and OAM in
**27 bytes**, while BG and OBJ palette RAMs agree. At 300, for example, current
OAM record 0 is `4A 2B 01 00` in GBB versus `49 24 01 08` in the reference:
position and OBJ tile-bank selection differ. Corrected GBB has the reference
record, and every other graphics byte agrees too. These endpoint OAM examples
show application-state drift; they are not claimed to be the exact OAM record
that generated a pixel retained from the preceding scanout.

That distinction matters: current LY=18 is above the differing y=61..94
regions. Those pixels retain the preceding picture. Earlier snapshots of its
actual scanout explain the apparent palette contradiction:

| Earlier 300-target checkpoint | LY | Image differences so far | VRAM / OAM / OBJ-palette byte differences |
| --- | --- | --- | --- |
| 20967000 | 61 | 0 | 211 / 20 / 10 |
| 20980000 | 75 | 192 | 211 / 20 / 10 |
| 20998000 | 95 | 371 | 211 / 20 / 10 |
| 21068272 | 18, following scanout | 371 | 211 / 27 / 0 |

BG palette RAM remains equal. At the earlier LY=75 checkpoint, OBJ palette 0
color 2 is **580D** in GBB versus **540C** in the reference, decoding to
**(107,0,181)** versus **(99,0,173)**. Palette 1 colors 1/2 are **7FEF/263F**
versus **7BCE/221E**, decoding to **(123,255,255)/(255,140,74)** versus
**(115,247,247)/(247,132,66)**. Palette 2 color 1 is **001F** versus **001E**,
or **(255,0,0)** versus **(247,0,0)**. These are actual different palette words
when the pixels are drawn, not a different 5-to-8-bit conversion of equal data.
Later palette equality cannot retroactively repaint retained framebuffer rows.
The alternating OBJ banks and positions also differ: earlier record 0 is
`49 24 01 08` versus `49 23 01 00`. The 600 capture has mostly displaced
colored/black edges with equal colors, consistent with its position/tile-state
difference after the fade. There is no global color-conversion correction.

Full per-pixel coordinates and RGB pairs are emitted by the reproducible
research command to `report.json`; all 371 and 178 points are retained locally.
They are not installed as commercial screenshot expectations. The earlier
snapshots bracket production of the differences: no image difference before
the character's rows, then 192, then all 371, retained unchanged at the original
capture. Extra snapshot scheduling is checked against the standalone original
endpoint image instead of assuming that reference synchronization is inert.

#### Confirmed defect and minimal correction

The checkpoint's `transfer_hdma_block()` copied sixteen bytes immediately and
never suspended the CPU. Its HBlank notification schedule was present, but its
CPU hold and byte transaction were missing. The first relevant Shantae command
writes **CF** to FF55 at post-write PC **0A96**, normalized GBB clock
**2,365,608**, during VBlank at physical 147:66. This requests **80 blocks**.
It waits for visible HBlanks, then the CPU incorrectly continues alongside the
instant copies. This is independent of the unresolved speed-switch constants.

A bounded old/new instruction comparison finds the first corrected CPU-clock
event at observation **317,539**, executed PC **0855** (CALL), beginning at
**2,372,344**. The checkpoint ends it at **2,372,368**, the correction at
**2,372,436**, exactly **68** normalized ticks later. PC/SP/AF/BC/DE/HL agree
there; the delay begins in the first visible-line HBlank intersecting that
instruction. Only a twelve-instruction tail is retained. This brackets the
first missing CPU hold, not an invented electrical edge timestamp. Existing
cross-core STOP/API boundary differences remain separate observations.

Progressively earlier original-state snapshots have equal VRAM/OAM through
2.6 million ticks; at 3 million ticks three VRAM bytes already differ, then
211 VRAM/27 OAM bytes at both requested endpoints. The locator originally
finds a later divergent interrupt/control-flow observation after the accumulated
missing holds. It is supporting diagnostic evidence, not a hardware timestamp
qualification or a reason to change global interrupt timing.

Independently authored fixed-work/control ROMs reproduce the defect without
Shantae. IE/STAT/TAC are disabled, source bytes are explicitly initialized in
ROM, and FF55 is armed while the LCD runs. Each pair executes identical CPU
work except for an inert control register versus FF55. Both normal/double
speeds and native CGB-C/E are checked, repeated twice observed and once plain.
All sixteen checkpoint delays are **zero**; the corrected sixteen delays all
match the independent reference:

| Blocks | Normal-speed additional 8-MHz ticks | Double-speed additional ticks |
| --- | --- | --- |
| 1 | 72 | 68 |
| 2 | 144 | 136 |
| 80 | 5760 | 5440 |
| 128 | 9216 | 8704 |

The missing **5,440** ticks for Shantae's double-speed 80-block request explain
the large CPU/PPU progress discrepancy. This agrees with [Pan Docs' HBlank DMA
CPU-suspension description](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md#bit-7--1--hblank-dma).
No timing constant is fitted to a commercial screenshot. HBlank now arms the
existing, independently measured general-VRAM-DMA byte engine for one block,
then releases it until the next HBlank. Source sampling, byte commits and
normal-speed final alignment use the existing engine. The CPU's remaining
instruction clocks cannot overlap the hold: while HBlank DMA is armed, its
access/internal clocks are advanced individually and a newly seized block is
completed before the next CPU clock. Timers, PPU and other peripherals continue;
no instruction observer, IME-delay update or interrupt dispatch executes inside
the DMA wait. General DMA still continues across its full block count.

The initial candidate, which only waited at the end of a whole CPU access,
passed single-block and double-speed cases but undercounted later normal-speed
holds (136 instead of 144 for two blocks). That candidate is not retained.
Preserving the remaining CPU clocks, rather than adjusting a pause constant,
fixes all sixteen fixed-work observations. Both corrected Shantae endpoints
now have zero image differences and zero differences in all 16,672 graphics
bytes against fresh repeated reference executions.

Save-state version **47** keeps the existing byte layout, while allowing its
byte-engine fields to represent an in-flight HBlank block. Older formats
remain readable; a v46 waiting HBlank request continues identically. A forged
v46 state carrying the newly meaningful simultaneous HBlank/byte-engine phase
is rejected transactionally, preserving the older format's invariants. New
normal-speed tail phases with pending future HBlank blocks are validated.
Tests cover byte latching/visibility, current and legacy replay, both speeds
and C/E, CPU fetch suppression, timer progression, IRQ deferral and resumption.
The new regression fails against the preserved checkpoint library at the
instant-copy assertion and passes against the correction.

Existing CGB tests retain their data/bank/status/cancellation checks. They now
explicitly assert that an armed block is initially pending and allow the timed
block to complete before checking its full data. The batched-tick case still
crosses and validates two separate HBlanks. These changes correct old
instantaneous-copy assumptions; no assertion, expected color, image tolerance
or private gate is relaxed. Historical research fixtures retain every recorded
measurement and original source fingerprint; only eight explicit runtime
source profiles change. A semantic JSON comparison verifies this separation.
The new `cgb-hdma.json` contains authored CPU-delay evidence, not private ROM
assets or approved snapshot hashes.

#### Validation and baseline separation

All four earlier Shantae scanout checkpoints were repeated with the correction:
each now has **zero** differing pixels and **zero** differing graphics-memory
bytes. Adding those intermediate snapshots leaves the original endpoint image
byte-identical in both cores, before and after the correction. This rules out
extra capture-time synchronization as the source of the improvement.

| Validation | Validated checkpoint | This investigation |
| --- | --- | --- |
| Controlled commercial images against SameBoy | 11/14 exact | **13/14 exact**; Shantae 300/600 corrected, Bionic 900 still two pixels |
| Shantae graphics memory, both original endpoints | 238 different bytes each | **0 each**, including both banks, OAM and both palette RAMs |
| Authored HBlank DMA fixed-work/reference matrix | 0/16 matching holds | **16/16**, CGB-C/E, both speeds, 1/2/80/128 blocks |
| Live authored GDMA comparisons | 6/6 | **6/6**, all measured delays unchanged |
| Gambatte original / CGB-C | 53/63 | **53/63**, same ten failures and observation bytes |
| Gambatte focused VBlank / CGB-C | 20/22 | **20/22**, same two failures and cycle counts |
| AGE original / expanded CGB selections | 2/8; 5/18 | **2/8; 5/18**, identical case verdicts |
| Focused contracts | 54 passing | **57 passing**, including three new contracts |
| Selected ASan/UBSan contracts | 9/9 | **12/12**, no sanitizer failures |
| Broad selected suite | 300 passed, 3 skipped, 7 historical failures | **303 passed, 3 skipped, the same 7 historical failures** |
| CGB Acid2 | Pixel-exact | Pixel-exact to checkpoint and distributed reference PNG |

The 55-contract run (including the native HBlank DMA contract) passed in
66.09 seconds. The three new contracts together passed in 27.87 seconds;
their overlap is one test, so the combined focused selection has 57 distinct
passing contracts. The final 313-case broad run includes all of them and took
781.74 seconds. The ASan/UBSan selection took 285.51 seconds with leak detection
disabled. It adds the HBlank DMA, native CGB and graphics-probe contracts to the
previous nine, including partial transfer replay. The large Python HBlank
DMA/reference-fixture matrix was run natively, not under sanitizers.

All 42 controlled GBB image artifacts (14 targets, two observed takes and one
plain take) were compared byte-for-byte to the checkpoint. Only the six files
for the two corrected Shantae targets changed; the other **36** are identical.
There are no newly failing selected contracts, AGE/Gambatte cases, commercial
captures or timeouts. Dragon Warrior Monsters 2 at 900 remains exact. Fresh
SameBoy graphics/state captures were made for both affected titles and the
bounded scanout grids. The other commercial references and SameBoy Acid2
equality remain retained evidence, not a newly executed full reference suite.

The broad run still explicitly fails these seven historical SGB/audio tests:

```text
gameboy_sgb_host_local_titles
gameboy_sgb_host_combined_local_titles
gameboy_snes_apu_audio_engine_local_titles
gameboy_sgb_local_native_frame_replay
gameboy_sgb_local_native_ppu_dma_replay
gameboy_sgb_local_native_host_bus_replay
gameboy_sgb_local_native_reference_clock_replay
```

Their historical classification comes from the earlier isolated old-commit
audio audit; this task reruns them without investigating or modifying audio.
The three skipped cases are LAN discovery, end-to-end TCP link and the real
TCP link harness. The broad suite is therefore **not** reported as fully green.

A separate bounded, read-only comparison used the locally cached approved
private baseline and its original production capture conditions: automatic
model, ordinary post-boot initialization, `--cycle-frame-capture`, one clean
bytes-only cartridge load per interval. These are different conditions from
the controlled owned-boot elapsed-time reference experiment above.

| Approved private baseline, original production conditions | Before | After |
| --- | --- | --- |
| Shantae 300 / 600 / 900 | Reject / reject / match | Reject / reject / match |
| Bionic Commando 300 / 600 / 900 | Match / reject / match | Match / reject / match |

Thus **3/6** affected production captures match before and after. Controlled
SameBoy agreement does not authorize the two Shantae baseline replacements.
ROM identity was checked against the local manifest; case identity was joined
using the existing capture audit's baseline hashes, not guessed by ordering.
The approved baseline file's SHA256 is unchanged before/after the comparison.
No full 300-capture private catalogue or private CI gate was rerun. The previous
44 rejected images across 26 ROMs remain historical global results, not a new
global count. No NAS deployment, transaction lock, ledger, release or baseline
approval was performed.

#### Reproduction, files and remaining limitations

Use a new output directory for each invocation. The following commands assume
the headless Release/ASan builds and pinned SameBoy library described above;
the reference adapters only read its declarations/headers and link its library.
Private ROM paths below must point to the unchanged locally owned cartridges.

```sh
cmake --build build-cgb-followup-evidence/build --parallel 4
cc -O2 -I/path/to/SameBoy -Iscripts scripts/sameboy_graphics_capture.c \
  /path/to/SameBoy/build/lib/libsameboy.a -lm -ldl -o /tmp/sameboy-graphics
cc -O2 -DGB_INTERNAL -I/path/to/SameBoy scripts/sameboy_cgb_phase_trace.c \
  /path/to/SameBoy/build/lib/libsameboy.a -lm -ldl -o /tmp/sameboy-cgb-phase

python3 scripts/cgb_hdma_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy /tmp/sameboy-cgb-phase --output /tmp/new-hdma-reference
python3 scripts/cgb_graphics_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_graphics_capture \
  --sameboy /tmp/sameboy-graphics --boot build-cgb-switch-evidence/boot.bin \
  --rom /path/to/Shantae.gbc --targets 21068272,42135468 \
  --output /tmp/new-shantae-graphics
python3 scripts/cgb_graphics_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_graphics_capture \
  --sameboy /tmp/sameboy-graphics --boot build-cgb-switch-evidence/boot.bin \
  --rom /path/to/Bionic-Commando-Elite-Forces.gbc \
  --targets 63862764,63862956,63863020 --output /tmp/new-bionic-graphics
# Repeat Shantae with 20967000,20980000,20998000,21068272 for prior scanout.
# Repeat Bionic with 63862732,63862748,63862764,63862780,63862796 for the frontier.

ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_(cgb.*|gdma_contract|hdma_contract|ppu.*|stat_irq.*|timer_contract|cpu_contract|save_state.*|hardware_model.*)$' \
  --output-on-failure --parallel 3
ctest --test-dir build-cgb-followup-evidence/build \
  -LE 'private|sgb-firmware-extended|performance' --output-on-failure --parallel 4
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir build-cgb-followup-evidence/asan \
  -R '^gameboy_(cgb_vblank_entry_contract|cgb_vblank_contract|cgb_revision_boundary_contract|cgb_speed_switch_contract|cgb_contract|cgb_graphics_probe_contract|gdma_contract|hdma_contract|save_state_contract|stat_irq_contract|ppu_timing_contract|timer_contract)$' \
  --output-on-failure --parallel 2
```

Gambatte's original 63-case and AGE's exact 18-case reproduction recipes remain
in the preceding sections. This run uses the same inventories, models and
50-million-cycle AGE bound. The focused VBlank inventory is exactly the 22
filenames retained in `gambatte-vblank.json`; each is run as
`gbb_stat_irq_probe ROM cgb-c`, with expected bytes taken from its filename.
Their results **and** reported cycles agree with the checkpoint's raw records.
The fresh live GDMA comparison uses the earlier `cgb_lcd_event_probe.py` recipe.
Acid2 uses the existing external-suite capture recipe and distributed PNG.
The locally retained `controlled.py`, `run_age.py` and `private_baseline.py`
record the exact catalogue/manifest joins and subprocess arguments; they are
temporary evidence, not portable scripts or installed private test assets.

Evidence is retained under ignored `build-cgb-graphics-evidence/`, notably
`starting-files.tar.gz`, `starting-inventory.json`, `starting-pixels.json`,
`graphics-{15,20}-{before,after}/`, `bionic-phase/`, `bionic-settled-final/`,
`shantae-prior-scanout{,-after}/`, `first-hdma-clock-divergence.json`,
`hdma-checkpoint/`, `hdma-reference-final/`, `controlled/`, `gdma-live/`,
`private-baseline{,-before}/`, `age/`, `acid2/`, `gambatte*.json`,
`historical-fixture-review.json`, `selection-verdict-review.json`,
`final-preservation-review.json`, `contracts.log`, `new-contracts.log`,
`broad.log` and `asan.log`. Full CPU traces and commercial assets are not added
to the repository.

Changed-file inventory for this investigation:

| Files | Purpose |
| --- | --- |
| `src/cpu.cpp`, `src/memory_bus.cpp` | Timed HBlank byte transaction and CPU suspension |
| `src/save_state.cpp`, `src/save_state_container.hpp` | v47 validation, unchanged layout, legacy loading |
| `tests/hdma_contract_tests.cpp`, `tests/cgb_hdma_probe_tests.py`, `tests/fixtures/external-reference/cgb-hdma.json` | Deterministic current/legacy byte/IRQ contracts and sixteen independent delay observations |
| `scripts/cgb_hdma_probe.py` | Bounded authored fixed-work/control ROM comparison |
| `scripts/graphics_capture.h`, `scripts/gbb_graphics_capture.cpp`, `scripts/sameboy_graphics_capture.c`, `scripts/cgb_graphics_probe.py`, `tests/cgb_graphics_probe_tests.py` | Read-only bounded graphics/state/FIFO research and observation guards |
| `tests/cgb_contract_tests.cpp`, `CMakeLists.txt` | Preserve data checks with timed completion; build/register three new contracts |
| Eight `tests/fixtures/external-reference/cgb-*.json` runtime profiles | Runtime-source hashes only: elapsed-anchor, gdma, object-access, pixel-access, pixel-frontier, pixel-phase, vblank-followup, vram-tail |
| `docs/accuracy.md`, `CHANGELOG.md` | Evidence, limitations and confirmed behavior |

The six pre-existing research/documentation files were preserved. The previous
accuracy document is an exact prefix; the other five files are byte-identical
to the starting archive. HEAD is still `f2082a3`; all this task's changes remain
unstaged and uncommitted. The entire STOP opcode case is byte-identical to HEAD,
including its unresolved speed-switch constants. Public emulator APIs and PPU
rendering source are unchanged.

Python/JSON parsing for every changed or untracked relevant source/fixture,
C++17 syntax for both new native tools/contracts, C11 reference-adapter syntax,
and diff whitespace checks pass. The reference's headers emit their existing
multi-character-magic warnings; there are no adapter syntax errors.

The sixteen exact delay comparisons are independent-emulator observations,
not a new hardware qualification of every HDMA edge. HALT/STOP-specific DMA
gating, OAM-DMA collisions and arbitrary HBlank eligibility edges need their
own hardware witnesses; this task does not claim to resolve them. The ten
Gambatte and thirteen expanded AGE failures remain open. The three-switch
hardware observation at PC 1944 still reads LY=1 instead of 0; it is not tuned
to the reference or fixed by this change. Bionic's partial-scanout frontier
needs a hardware-derived CPU/pixel-output witness before changing fetcher
timing. Physical hardware, extended private/SGB matrices, TSan and platform/GUI
builds were not exercised here. Existing approved baselines remain unchanged.

### HDMA checkpoint and Bionic scanout-observation audit (2026-10-20)

The starting 30 tracked/untracked files matched the preceding investigation's
SHA256 inventory exactly and were archived before editing. No generated
captures, ROMs, states, reference binaries or temporary research programs are
staged. Two local checkpoints now preserve the validated work:

| Commit | Contents |
| --- | --- |
| `adfa3ecf9cc697a1bff8e0ae2a1d682d536d7715` | Timed HBlank DMA/CPU suspension, v47 semantics, native and independent-reference contracts, cancellation/restart and legacy audit coverage, runtime-only provenance profiles and changelog |
| `becb444ed24d569b217addac36888acc2256032c` | Bounded graphics adapters/comparison tool, observation-neutrality contracts, CMake registration and the preceding HDMA investigation notes |

Selective CMake/documentation staging leaves the unrelated earlier three-switch
research intact and uncommitted. The first commit is also exported into an
isolated directory and built/tested without those working-tree changes. These
are local commits only: no push, tag, release, deployment, lock or baseline
approval is performed. This new audit section and reduced pixel-output witness
remain reviewable working-tree research, outside the checkpoints.

#### HDMA review and save-state version 47 decision

The original running-instruction HDMA paths retain their validated timing. The
HBlank notification arms one timed byte transaction, the existing general DMA
engine samples/commits bytes and performs its existing final alignment, and
the CPU finishes the hold before consuming its remaining instruction clocks.
General DMA still runs through the entire block count. At CPU-step boundaries
inside a hold, no opcode fetch, instruction callback, IME-delay update or IRQ
dispatch occurs. Timer/PPU/APU activity continues through the ordinary bus tick;
pending interrupt dispatch resumes after release.

All sixteen independent timing observations reproduce: CGB-C/E, both speeds,
1/2/80/128 blocks. An individual block costs 72 normalized ticks at normal
speed (36 CPU T-cycles), or 68 at double speed (68 CPU T-cycles). These remain
reference measurements, not new physical-hardware waveforms. There is no
observed C/E difference in this authored inventory, rather than a claim that
all revisions share every DMA corner case.

The native contract now additionally compares a held CPU against a control bus
advanced by exactly the returned elapsed CPU clocks: divider, PPU dot/scanline,
APU clock state/half-clock phase and newly generated native CGB samples agree.
Host audio queues are drained before the comparison because they are not
serialized. This tests native peripheral progression, not historical SGB audio.

Cancellation between completed blocks stops subsequent copies and suspensions;
save/load preserves that cancelled state. Restarting with explicit source and
destination addresses copies only the newly requested block and leaves earlier
committed bytes intact. The existing cancelled-status value is preserved as a
regression contract, not newly qualified against hardware. Register writes
cannot reconfigure an in-flight byte engine through the CPU while it is held.
HALT/STOP-specific DMA gating, OAM-DMA collisions and arbitrary eligibility
edges remain outside the qualified inventory. No STOP constant or gating change
is inferred from these tests.

**Retain version 47.** The binary layout and payload length are unchanged from
v46: the last four fields still hold phase, byte ticks, byte index and latched
data. Their allowed meanings changed. A pending HDMA request may now coexist
with phase 1/2, or the normal-speed phase-3 tail may coexist with future HDMA
blocks. The old v46 decoder explicitly rejected these combinations. Labelling
such states v46 would violate its format invariants even though field offsets
match. The version boundary makes that semantic extension explicit and causes
older readers to reject unsupported newer states cleanly.

Compatibility evidence includes:

- Twelve native v44/v45/v46 continuation combinations: C/E and both speeds,
  after one block is committed with two pending. The source of that committed
  block is changed before saving, so replay would detect a duplicate copy.
  The v44 representation omits the four-byte engine tail, as that version did.
  All load with the same current state and continue identically over enough
  PPU time for the pending blocks, at both speeds.
- Sixteen **genuine v46 snapshots** written by the preserved `f2082a3` library,
  rather than produced by changing a version byte: waiting, one block
  committed, cancelled and completed, C/E and both speeds. New loading and
  reserialization preserve every payload byte and length; only the container
  version changes. Two current readers replay 800 steps deterministically.
  Pending requests complete; cancelled ones remain cancelled. Committed bytes
  are not copied again. State/library SHA256 values are retained locally.
- Existing current partial-byte and tail round trips, transactional rejection
  of invalid downgraded v46 in-flight combinations, GDMA partial-transfer
  contracts and the broader older-format save-state tests still pass.
- The final audit additionally loads 32 v45/v46 general-DMA combinations:
  C/E, both speeds, four byte-engine checkpoints and both legacy versions.
  Setup, latched-byte and normal-speed tail phases retain their existing
  meaning and deterministic continuation. This coverage is part of the
  uncommitted extended native contract, not an amended checkpoint.

An old instantaneous transfer is already reflected in its saved VRAM and
advanced addresses/count. Loading does not invent a retrospective CPU hold or
recopy that block. Future blocks follow the corrected timing model. This is
deterministic backward loading, not a promise to reproduce the old timing bug's
future execution. Versions before v47 remain readable; no approved state
fixture or screenshot is regenerated to hide an incompatibility.

#### Confirmed wait-step clock accounting defect, uncommitted correction

A final audit of early returns exposed a separate software accounting error.
When a block starts inside `idle(4)` during HALT or a staged speed-switch wait,
the bus advances through the newly armed hold, but those branches previously
returned **4** and added only **4** to `total_cycles()`. Ordinary instructions
already include `dma_wait_cycles_`; the early returns omitted it. This is a
reproducible disagreement between the core's own elapsed-clock interfaces,
independent of a hardware-qualified pixel-emission edge.

| CGB-E control | Checkpoint returned CPU T-cycles | Actual normalized ticks | Correct returned CPU T-cycles |
| --- | --- | --- | --- |
| Normal-speed HALT, HBlank starts in step | 4 | 80 | 40 |
| Double-speed HALT, HBlank starts in step | 4 | 72 | 72 |
| Normal-to-double staged switch wait | 4 | 72 | 72 |
| Double-to-normal staged switch wait | 4 | 80 | 40 |

Eight 100-step C/E controls cover HALT and a requested switch in either starting
speed. Six have an accounting mismatch before the correction and none after.
The current CGB-C profile does not enter the CGB-E-style staged suspension;
its two switch controls are ordinary resumed execution, rather than fabricated
additional failing cases. No revision's switch duration is altered.

The correction adds the existing `dma_wait_cycles_` to the affected early-return
value and total, including the shared deferred-HALT branch. It performs no
additional bus ticks and changes no clock-gating decision, DMA scheduling,
timer progression, PPU advancement, speed-switch countdown or timing constant.
In all eight old/new controls, the complete serialized payloads are
byte-identical after 100 steps **except** the documented eight-byte CPU total
counter (payload offsets 24..31). This isolates the change to elapsed-time
reporting instead of inferring that from matching screenshots.

The same four CGB-E controls linked against the real pre-HDMA `f2082a3`
library show no accounting mismatch. The missing wait accounting is therefore
introduced by the timed HDMA path, not reclassified as a historical unrelated
failure. Its correction is validated before leaving this investigation.

A new native HDMA regression fails against the actual `adfa3ec` library and
passes with the correction. It checks returned clocks, total-cycle increments,
bus clocks and saved/restored continuation, without requiring that hardware
permit a transfer during HALT or STOP. The unresolved hardware gating question
remains separate: whichever clocks the current model actually advances must
be accounted for consistently. The new assertion does not canonize the
existing overlap schedule as a hardware oracle. The earlier committed
checkpoints remain intact; this correction, regression and seven runtime-only
CPU source fingerprints are **uncommitted**. No further state-version change
is needed: the existing counter's value is corrected, without a new layout or
newly valid phase representation.

#### Bionic: bounded first-divergence and reference observation probes

Fresh captures reproduce both original cells at target **63862764**:
**(83,111)** and **(84,111)**, GBB **189,189,189** versus SameBoy
**214,214,214**, corresponding to retained **5EF7** versus current **6B5A**.
Both actual clocks are 63862764, completed-frame count 415 and LY 111, mode 3.
All 16,672 graphics-memory bytes still agree. FIFO output positions are 83
and 85, respectively; no sprite/window participates. At targets 63862956 and
63863020 both have output all 160 pixels and are exact, including memory.

An earlier bounded grid starts at GBB dot 80 of the same scanline. Instruction
overshoot is recorded separately for each core. Equal requested targets are
not automatically equal actual endpoints: for example, target 63862608 stops
at 63862608/63862616 and differs in six cells, which cannot establish a six-dot
hardware defect. At **63862636**, both actual clocks are equal and cells
**(19,111)/(20,111)** differ by the same two gray values. GBB's debug dot is
110 and output count 19; the reference's raw counter is 118 and output count
21. This is the earliest *measured equal-clock discrepant endpoint* in these
bounded grids, not a claim to locate the first electrical pixel edge or first
divergence across all 415 prior frames. Different dot-counter definitions and
software PC/prefetch boundaries remain explicitly separate.

A reference-only probe exposes another important boundary. Immediately before
the ordinary capture-time FF44 read at the original target, SameBoy has
**186 deferred display clocks**, raw line counter **89** and raw position
**240**. That last value is an internal phase/sentinel, not 240 emitted visible
pixels. The FF44 read flushes the deferred work: pending clocks become **0**,
counter **182**, visible output position **85**. It changes **85 RGB cells**
without an additional `GB_run` or CPU-clock advance. Synced and raw variants
each repeat twice observed and once plain. They are intentionally different
observation semantics, not two interchangeable hardware screenshots.

The normal capture path still performs its existing synchronization, and no
production capture semantics are changed. Removing the reference read would
expose stale output, not prove GBB correct. Conversely, the synchronized host
buffer is not itself a CPU-readable hardware register. This probe establishes
lazy reference materialization; it does **not** prove that this mechanism alone
accounts for the remaining two cells after synchronization.

#### Reduced witness and hardware-evidence boundary

`scripts/cgb_pixel_output_witness.py` independently assembles a 32-KiB ROM-only
native-CGB input. It disables LCD/interrupts/timer/sound, clears both VRAM banks,
selects BG-only output with zero scroll, and renders several **5EF7** gray
pictures. A VBlank palette write changes BG color zero to **6B5A**. It then
executes only cartridge-authored STAT reads and branches. There are no objects,
window, DMA, ambiguous tile attributes, palette writes during mode 3, or
undefined VRAM dependencies. Normal and double-speed variants are observed on
CGB-E; startup speed switching is not retimed.

The initial five bounded snapshots are extended to seven, starting before
the first emitted pixels and ending in HBlank on line 111. Each core repeats
twice observed and once plain, including full state
hashes, memory and RGB. GBB's visible changed-prefix length equals its decoded
emitted-pixel counter at every sample. All graphics memory agrees between
cores. The final normal-speed reduction brackets the first observed separation
between **1974528** (zero pixels in both) and **1974552** (5 versus 7): the
first measured differing cells are **(5,111)/(6,111)**. Both endpoints use equal
actual clocks and LY=111/mode 3. This 24-tick bracket is an instruction-boundary
observation, not a claim about the exact electrical edge between them.

| Actual normalized clock, both cores | GBB dot; mode | Current-color pixels, GBB / reference | Different pixels |
| --- | --- | --- | --- |
| 1974528 | 84; 3 | 0 / 0 | 0 |
| 1974552 | 96; 3 | 5 / 7 | 2 |
| 1974576 | 108; 3 | 17 / 19 | 2 |
| 1974648 | 144; 3 | 53 / 55 | 2 |
| 1974720 | 180; 3 | 89 / 91 | 2 |
| 1974888 | 264; 0 | 160 / 160 | 0 |
| 1974936 | 288; 0 | 160 / 160 | 0 |

The double-speed requested targets 2105760/2105792/2105824/2105856/2106048
produce 6/0/0/6/0 differing cells, with actual clocks differing by +8 or -4
ticks between cores. Those are explicitly **not** equal-clock pixel-edge
comparisons. Both have output all 160 cells at the HBlank sample and match.
The final seven-target double-speed series at
2105644/2105668/2105692/2105764/2105836/2106004/2106052 has zero differing pixels
at every point, but GBB's actual endpoint is four normalized ticks later each
time. Equal pixels at unequal clocks do not qualify equal-clock emission.
Normal-speed reproduction suffices to exclude Bionic-specific art, stale
initialization and DMA as necessary ingredients of this frontier discrepancy;
it does not identify a universal two-pixel hardware offset.

Each speed also exports a `hardware-marked.gbc` variant. It writes **91** to
cartridge address **A000** immediately after LCD enable and **6B** to **A001**
after the VBlank palette change. The ROM-only cartridge has no RAM at these
addresses; the external write strobes provide a potential logic-analyzer
anchor, not a software-readable pixel latch. These extra instructions change
the schedule, so the unmarked variants' absolute targets are not applied to
them. Both marked variants settle to the expected uniform current gray under
both emulators. They have zeroed logo fields and require a homebrew loader;
they are not claimed to boot as ordinary retail cartridges. A physical run
must record hardware revision and loader/boot conditions, capture the bus
markers and LCD data/clock together, and count actual output edges. No such
hardware result is present or fabricated here.

There is no CPU-readable framebuffer in the [documented memory
map](https://github.com/gbdev/pandocs/blob/master/src/Memory_Map.md).
[Pan Docs describes progressive LCD output and indirect raster observations
using BGP writes](https://github.com/gbdev/pandocs/blob/master/src/Rendering.md).
The BGP technique there applies to monochrome/compatibility mode. Native CGB
palette RAM has different mode-3 restrictions; that technique is not silently
generalized to this native-CGB gray frontier. Register accessibility, mode
boundaries and completed raster effects are hardware-observable; an arbitrary
host array write boundary is not a hardware register observation. An LCD
data/clock capture synchronized to a cartridge event could qualify the native
edge, but no such waveform or connected hardware is available here.

Four existing CGB-C compatibility-mode Mealybug raster-effect inputs were also
run at their authored LD B,B breakpoint. They still differ from upstream's
expected PNGs by **830** (`m3_lcdc_bg_map_change2`), **2742**
(`m3_lcdc_tile_sel_change2`), **567** (`m3_scy_change2`) and **5308**
(`m3_bgp_change`) pixels. Every GBB image is byte-identical when rerun with the
pre-HDMA `f2082a3` binary: these are newly examined **pre-existing** differences,
not regressions caused by this task. Their completed raster effects are useful
future indirect targets, but neither their mode nor provenance qualifies this
native CGB-E edge. The [upstream README explicitly distinguishes emulator
expected PNGs from blurry device photographs](https://github.com/mattcurrie/mealybug-tearoom-tests#usage).
The local bundle supplies PNGs, not cycle-synchronized native pixel waveforms;
those PNGs are not relabelled as raw hardware captures. No photograph is claimed
as a newly inspected or pixel-exact oracle.

**No new pixel-output production correction is justified.** Capture semantics,
CPU endpoint alignment and internal materialization remain plausible sources;
a genuine emission/fetcher timing error is not excluded. There is no evidence
here for changing palette conversion, shifting pixels, clipping sprites,
patching a commercial ROM, adding a PPU timing constant, or replacing the live
framebuffer with a completed one. The reduced witness has
`qualification=false` and `hardware_expected_frontier=null`. It is a precise
software reproduction awaiting hardware qualification, not a completed
hardware-derived regression oracle.

#### Checkpoint validation and reproduction

| Selection | Before | After audit/checkpoint |
| --- | --- | --- |
| HDMA independent-reference matrix | 16/16 | 16/16 |
| Live GDMA comparisons | 6/6 | 6/6 |
| Focused contracts | 57 pass | 57 pass, including extended native HDMA assertions; 158.15 s |
| Selected ASan/UBSan | 12/12 | 12/12, including extended HDMA assertions; 310.74 s |
| Gambatte original / VBlank | 53/63; 20/22 | Same values, cycles and verdicts |
| AGE original / expanded | 2/8; 5/18 | Same verdict for all 18 expanded cases |
| Controlled commercial | 13/14 exact | Same 14 metadata rows and all 42 GBB image bytes |
| Shantae 300/600 | 0/0 differing pixels | 0/0 |
| Bionic 900 | 2 differing pixels | Same two cells |
| CGB Acid2 | Exact | Exact to checkpoint and distributed PNG |
| Broad suite | 303 pass, 3 skip, 7 historical failures | Same, 313 selected; 884.33 s |
| Bounded original-production approved baseline | 3/6 match | 3/6 match, same verdicts |

This table records the completed checkpoint audit before the additional
wait-step accounting correction. Its repeated post-correction results are
recorded below separately; pre-correction sanitizer/broad results are not
substituted for that validation.

There are no newly passing AGE/Gambatte cases and no newly failing selected
regressions or commercial images. The additional HDMA audit assertions and
genuine-v46 replay pass; the reduced witness faithfully reproduces the unresolved
frontier. The broad run still explicitly fails the same seven SGB/audio tests
listed in the preceding investigation; none is suppressed, reclassified or
investigated. The three skips remain the existing unavailable network checks.
The four additional Mealybug observations above remain reported as pre-existing
failures outside this 313-case selection. The full 300-image private catalogue
and private gate were not rerun. The bounded six-case approved-baseline file is
read-only and its SHA256 is unchanged; no deployment or transaction is touched.
ASan/UBSan leak detection remains disabled. Physical hardware, TSan,
platform/GUI and extended private matrices were not exercised.

The preceding headless/focused/broad/sanitizer and HDMA/GDMA/graphics commands
apply unchanged. For the new authored reproduction:

```sh
python3 scripts/cgb_pixel_output_witness.py \
  --gbb build-cgb-followup-evidence/build/gbb_graphics_capture \
  --sameboy /path/to/pinned/sameboy-graphics \
  --output /tmp/new-pixel-output-witness
python3 scripts/cgb_graphics_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_graphics_capture \
  --sameboy /path/to/pinned/sameboy-graphics \
  --boot build-cgb-switch-evidence/boot.bin \
  --rom /path/to/Bionic-Commando-Elite-Forces.gbc \
  --targets 63862576,63862592,63862600,63862608,63862616,63862764,63862956,63863020 \
  --output /tmp/new-bionic-line-start
# Earlier equal-clock endpoint: repeat with targets
# 63862620,63862624,63862628,63862632,63862636,63862640,63862644,63862648.
ctest --test-dir /tmp/gbb-hdma-adfa3ec-review/build \
  -R '^gameboy_(hdma_contract|cgb_hdma_probe_contract)$' \
  --output-on-failure --parallel 2
```

For the reference observation audit, build two experimental copies of our own
`sameboy_graphics_capture.c`: one omits **only** the capture-time FF44 read
(retaining handoff synchronization), and the other logs `display_cycles`,
`cycles_for_line` and `position_in_line` immediately before/after that same
read. Neither changes the reference library or copies its implementation.
Run each through `cgb_graphics_probe.capture` at 63862764, preserving its
observed/repeat/plain guards. The exact generated adapter sources, compile
commands and byte artifacts are local evidence; neither raw variant changes
the installed capture tool or becomes a hardware expectation.

All new evidence is ignored under `build-cgb-frontier-review-evidence/`:
the starting archive/inventory, `hdma-live/`, `legacy-hdma.cpp`, the genuine
`v46-states/` and their SHA256 manifest, `legacy-reader-full.log`,
`checkpoint-{configure,build,tests}.log`, `bionic-line-start/`,
`bionic-first-equal-clock/`, `bionic-{sync-audit,unsynced}/`,
`reduced-frontier{,-final}/`, `marked-variants/`, `mealybug-indirect/`, `controlled/`, `private-baseline/`,
`age/`, `acid2/`, `gambatte*.json`, `gdma-live-final/`, `focused.log`,
`broad.log` and `asan.log`. The working-tree changes for this audit are the
reduced witness, this appended section, the CPU early-return accounting
correction, its extended native HDMA contract and seven runtime-only CPU source
fingerprints. The earlier native legacy/peripheral/cancellation tests are
preserved in `adfa3ec`; all six earlier research/documentation files remain
intact. The only new production diff against the checkpoints is elapsed-clock
accounting in `src/cpu.cpp`, with no memory-bus or PPU change. Remaining
priorities are hardware qualification
of the reduced native-CGB frontier and, independently, the unresolved AGE
three-switch/STAT/HBlank cases. Speed-switch constants remain unchanged.

#### Post-accounting-correction validation

The complete headless build was rebuilt after the six-line CPU correction.
All repeated selections below use that implementation. The final extended
native HDMA contract, including the extra legacy-GDMA phase combinations, also
passes separately in Release and ASan/UBSan; it does not add a new CTest name.

| Selection | Final result | Change from checkpoint |
| --- | --- | --- |
| Eight elapsed-clock controls | 0 mismatches | Six corrected; two CGB-C resumed-switch controls unchanged |
| Real-v46 HDMA snapshots | 16 accepted, exact payload/length, deterministic replay | Unchanged compatibility |
| Additional v45/v46 partial GDMA cases | 32 accepted with exact replay | Added coverage; no format change |
| Focused contracts | 57 pass, 185.82 s | Same verdicts, additional clock/replay assertions pass |
| Selected ASan/UBSan | 12/12, 356.05 s | Same verdicts; final extended HDMA contract also passes |
| Authored live HDMA / GDMA | 16/16; 6/6 | Same delays |
| Gambatte original / VBlank | 53/63; 20/22 | Identical observation bytes and cycles |
| AGE original / expanded | 2/8; 5/18 | Identical verdicts for all 18 cases |
| Commercial controlled | 13/14 exact | All 14 metadata rows and 42 GBB image artifacts unchanged |
| Acid2 | Exact to checkpoint and distributed PNG | Byte-identical image |
| Approved baseline, bounded affected titles | 3/6 match | All six image hashes and verdicts unchanged |
| Broad suite | 303 pass, 3 skip, 7 historical SGB/audio failures; 851.28 s | Same seven failures, no new regression/timeout |

The post-fix broad run exits nonzero because those seven failures remain real
failures; nothing converts it into a successful gate. No newly passing
hardware-derived AGE/Gambatte ROM is claimed. The new passing regression is
elapsed-clock accounting, and the newly added compatibility checks pass. No
hardware pixel-edge correction is implemented. The four extra Mealybug
reference-image differences remain separately classified as pre-existing under
their stated compatibility-mode/boot/palette conditions; those upstream initial
conditions have not been independently equalized into a native-CGB oracle.

The first-commit isolated build passes both its native HDMA contract and its
reference-fixture Python contract (2/2, 22.76 s), without the uncommitted
three-switch changes. The new elapsed-clock regression fails when linked to
that checkpoint library, as intended. The actual v46 writer and the fresh
current reader remain distinct executables linked to their respective core
libraries. No approved fixture, screenshot, reference timing measurement or
test assertion is relaxed.

Reproduce the new before/after regression using the isolated `adfa3ec` export
described above and the current test source:

```sh
c++ -std=c++17 -O2 -Iinclude -Isrc tests/hdma_contract_tests.cpp \
  /tmp/gbb-hdma-adfa3ec-review/build/libgameboy_core.a -pthread \
  -o /tmp/hdma-accounting-before
/tmp/hdma-accounting-before # Expected failure: wait-step elapsed clocks.
cmake --build build-cgb-followup-evidence/build --parallel 4
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_hdma_contract$' --output-on-failure
ASAN_OPTIONS=detect_leaks=0 \
  build-cgb-followup-evidence/asan/gameboy_hdma_contract_tests
```

The unchanged focused/broad/sanitizer recipes in the previous investigation were
also rerun. Post-fix logs/reports are prefixed `accounting-` in the ignored
evidence directory, including `accounting-{focused,broad,asan}.log`,
`accounting-hdma-live/`, `accounting-gdma-live/`, `accounting-age/`,
`accounting-controlled/`, `accounting-private-baseline/`, `accounting-acid2/`,
`accounting-gambatte*.json`, `accounting-legacy-reader.log`,
`accounting-state-review.json`, `accounting-first-pixel/`,
`wait-accounting-pre-hdma.log` and `compatibility-final-{native,asan}.log`.
The final runtime-source JSON review preserves every historical measurement
and source pin; seven runtime CPU fingerprints alone change. Both local commits
remain untouched. The new accounting correction, its tests/provenance metadata,
the reduced witness and these audit notes remain uncommitted for review.

### CPU suspension clock accounting and HALT/VRAM-DMA gating (2026-10-20)

The sixteen starting files matched the preceding audit's SHA256 inventory.
They were archived before editing under `build-cgb-dma-gating-evidence/`.
All six earlier research/documentation inputs are preserved; the earlier
pixel-frontier experiment remains outside these corrections. The accounting
checkpoint is `7e04c2183d6896d37dba9876c6529b16ad9ac30e`; the HALT checkpoint is
`fb9f69490b1b6301183bd062e2714d88ef270364`. These are local commits only. No baseline approval,
remote operation, deployment, lock, release procedure or SGB audio change is
part of this investigation.

#### Clock domains and the confirmed accounting correction

`Cpu::step()` returns its CPU T-clock budget, and `total_cycles()` accumulates
that same budget. For running instructions, interrupt entry, HALT and staged
speed-switch waits, the budget includes elapsed DMA holds. It is not a count
of executed instruction clocks alone. `step_cycles_` records the nominal
instruction/access clocks; `dma_wait_cycles_` records additional hold clocks.
Only their sum belongs in the returned value and total. Neither accumulator
is another request to tick peripherals.

Bus time has separate coordinates:

- `debug_bus_cycles()` measures CPU-domain clocks actually passed to the bus
  within the current diagnostic lifetime; it is not a serialized clock epoch.
- `debug_normalized_clocks()` uses 8.388608-MHz half-dot ticks, named `8mhz`
  in the research schemas. One normal-speed CPU T-clock contributes two;
  one double-speed T-clock contributes one. A PPU dot is two such ticks.
  This normalized epoch is serialized by the current format.
- PPU/cartridge clocks retain the double-speed half-dot phase. APU clocking
  and its retained phase follow the existing peripheral conversion; timer/DIV
  clocks follow CPU T-clocks except explicit timer holds and DIV resets.
- A STOP instruction that changes speed uses the old speed for its fetch.
  Conversions across a switch must sum the individual clock segments; using
  only the final KEY1 speed is invalid.
- **Ordinary, unprepared STOP is an existing exception:** a stopped poll with
  no enabled pending interrupt returns/adds 4 budget clocks but performs no
  bus tick. Twenty polls credit 80 while normalized clocks, DIV, APU and
  waiting HDMA remain unchanged. This bounds host polling; it does not mean
  the stopped oscillator ran for 80 T-clocks. CPU-budget capture and maximum
  cycle limits retain that convention. The controlled reference captures use
  normalized bus time, separately from production CPU-budget captures.

Three early-return branches omitted `dma_wait_cycles_`: HALT idle, the shared
late-STAT HALT sample, and staged speed-switch idle. The correction changes
only return values and total accounting. Ordinary instruction/IRQ paths
already included the extra clocks; a step beginning with an active byte
transfer already returns its one elapsed four-clock slice. No second bus tick,
new wait, countdown change, STOP constant or peripheral adjustment is added.

The current regression linked to the isolated real `adfa3ec` library fails;
it passes with the accounting checkpoint. Eight C/E, initial-speed and
HALT/requested-switch controls reproduce six accounting failures before and
zero after. CGB-C's requested switches resume immediately in the current
profile, so those two controls are not mislabelled staged-switch failures.
The before/after payload comparison again agrees in every byte except the
CPU total-counter field (payload offsets 24..31, masked only in diagnostic
copies). The two already-correct controls remain identical. Normal-speed HALT
previously reported 4 while advancing 40 CPU T-clocks / 80 normalized ticks;
double-speed HALT reported 4 while advancing 72 / 72. Their corrected reports
are 40 and 72. This isolates the accounting fix from the separate gating fix.
`Emulator::step()` and the core's frame-budget caller do not independently tick
the bus/APU, so correcting the reported budget cannot double-advance them.

#### Confirmed HALT gating defect and independent witnesses

[Pan Docs' HBlank DMA description](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md)
identifies HALT as suspending pending HBlank transfers. The hardware-verified
[Mealybug `hdma_during_halt-C` test](https://github.com/mattcurrie/mealybug-tearoom-tests/blob/70e88fb90b59d19dfbb9c3ac36c64105202bb1f4/src/dma/hdma_during_halt-C.asm)
provides CPU-readable LY, STAT, FF55 and VRAM observations, including IME-off
and IME-on wake-up. This evidence qualifies the pause rule without making
SameBoy the hardware oracle.

GBB previously scheduled a new block on every eligible PPU HBlank notification
without considering HALT. Its byte engine then correctly stalled an already
halted CPU, copying data that should still be pending. The first divergent
operation is that new block request, before the later screenshot or FF55 read.
The correction passes a per-call eligibility argument from the CPU's actual
HALT state into a private bus ticking helper. PPU notifications/interrupts and
ordinary peripheral clocks are unchanged. Public `MemoryBus::tick(unsigned)`
retains its API and independent-bus behavior. There is no persistent gating
flag, exception cleanup requirement, new serialized field or state-version bump.

The independently authored `scripts/cgb_dma_halt_probe.py` input starts two
blocks in line 1 Mode 2, enters HALT, wakes on line-3 coincidence, then samples
FF55 and VRAM before and after two further HBlanks. A first draft starting in
LCD startup allowed a block before HALT even in the reference, so it was not
used as an oracle. The final witness deliberately avoids that startup edge.
Eight combinations (C/E, normal/double speed, IME off/on) give:

| CPU-readable observation | Accounting-only GBB | Corrected GBB | SameBoy 1.0.3 |
| --- | --- | --- | --- |
| FF55 immediately after wake | FF (both blocks copied) | 01 (both pending) | 01 |
| First destination byte after wake | 5A | 00 | 00 |
| FF55 after two subsequent HBlanks | FF | FF | FF |
| First destination byte afterward | 5A | 5A | 5A |

Every case repeats twice observed and once plain, with equal full state and
result hashes within each core. ROM/boot/adapter identities are retained;
the ROM is independently written and contains no proprietary boot assets.
The untouched prebuilt Mealybug input improves **20/40 -> 40/40** hardware-table
bytes on both CGB-C and CGB-E. Its published table, not a screenshot comparison,
is the expected result. Rebuilding the upstream source with installed RGBDS
was blocked by its old assembler syntax; the existing distributed binary was
executed instead, and its SHA256 is recorded. No upstream test source is edited.
The separate Mealybug `hdma_timing-C` remains **41/48** on both models before
and after, including its double-speed and DIV observations.

A bounded native observer records PC, suspension flags, returned and total CPU
clocks, actual bus clocks, normalized ticks, physical/readable LY, dot/mode,
STAT, DIV/TIMA, KEY1, IF/IE/IME and serialized DMA phase/ticks/byte index.
It produces 98 event records per build, not a full instruction trace. In the
normal-speed HALT control, step 61 crosses the line-1 HBlank boundary: the old
step ends at dot 292, returns 40 and decrements FF55 to 00; the corrected step
ends at dot 256, returns 4 and leaves FF55=01. In double speed the corresponding
step 122 ends at dot 288/254, returns 72/4 and decrements/preserves FF55. The
observation brackets the scheduling divergence inside a CPU step; it does not
claim an independently measured sub-T-clock hardware edge.

#### HALT/STOP interactions and save-state scope

The new native contract covers:

- Eight real HALT controls: no opcode fetch across multiple HBlanks, pending
  blocks/data preserved, and divider/APU/PPU progression equal to a no-DMA
  clock control. IME-off wake retains IF; IME-on wake services it once.
- The HALT bug remains running execution and therefore permits HBlank DMA.
  General DMA blocks fetching the HALT opcode until its whole request finishes.
- Thirty-two active partial-byte combinations across C/E, both starting speeds,
  running/HALT/STOP/requested-switch states and GDMA/HDMA. They preserve PC,
  pending IRQ, suspension countdown, returned/total/actual clocks and full
  save/load continuation. HDMA releases after one block; GDMA completes all
  requested blocks. Host-injected active-DMA/STOP combinations test legal state
  interpretation; they are not a physical way for a stopped CPU to write FF55.
- Thirty-six v44/v45/v46 waiting-DMA suspension combinations round-trip and
  continue identically under v47. CGB-C requested-switch controls are again
  resumed execution rather than a fabricated staged hold.
- The accounting checkpoint also adds 32 v45/v46 partial GDMA combinations.
  All sixteen genuine v46 snapshots from the independent old writer still
  preserve payload length/data and replay deterministically. Existing byte
  visibility, partial HDMA/tail, cancellation/restart and IRQ contracts pass.

Version **47 is retained**. HALT, STOP, pending DMA and staged suspension were
already represented. Eligibility derives from the restored CPU flag on each
step, rather than requiring a new serialized latch. Earlier v47 semantic
extensions for active timed HDMA remain necessary; no old state is relabelled
or silently rejected. Older supported formats continue through the existing
save-state suite; the new suspension matrix specifically covers v44–46, not
every possible combination of all 47 format versions.

Several boundaries remain unqualified and are deliberately unchanged:

1. A timer-wake variant resumes in HBlank. GBB's first FF55/VRAM reads are
   `[01,00]`; SameBoy gives `[00,5A]`, apparently starting one block in the
   current HBlank. All eight combinations reproduce this bus-visible
   difference; both later finish. A further variant records STAT and LY
   through CPU instructions before FF55. Six combinations read mode 0, LY=1
   in both cores; the two normal-speed IME-on reference runs instead read
   mode 2, LY=2 while GBB still reads mode 0, LY=1. For those two cases the
   first measured CPU-visible disagreement is already STAT/LY. Interrupt
   entry and transfer scheduling therefore need separate edge controls;
   equal host-side dot coordinates are not assumed. The published hardware test wakes in Mode 2
   and does not settle this resumption edge. No catch-up transfer is invented
   merely to match the reference. Qualifying this CPU-readable witness on
   physical CGB-C/E is the next DMA investigation.
2. Ordinary STOP wake remains simplified; the eight before/after controls are byte-identical against `adfa3ec`. With P1=10 and an A-button falling
   edge, IF requests joypad; GBB stays stopped with IE=0 and wakes with IE=10.
   This observation is repeated on both models and speeds. The hardware
   [STOP documentation](https://github.com/gbdev/pandocs/blob/master/src/Reducing_Power_Consumption.md)
   describes input-line wake-up; GBB's IE-filtered implementation therefore
   needs a separate STOP entry/wake witness. Its entry cases, oscillator
   restart latency and speed-switch interaction are not resolved here. No
   blanket STOP timing or interrupt-rule replacement is inferred.
3. Overlapping timed DMA and staged speed-switch waits are deterministic in
   the current scheduler, but their physical overlap/countdown and DIV-hold
   rules are not hardware-qualified by these tests. The unresolved AGE
   three-switch constants and LY observation at PC 1944 remain unchanged.
4. Cancellation/LCD transitions retain the already validated running-CPU
   contracts. Host bus writes while halted/stopped do not constitute evidence
   that hardware software can change LCDC or cancel a transfer in that state.

#### Validation and reproduction

| Selection | Starting checkpoint | Final result |
| --- | --- | --- |
| Focused contracts | 57 pass | 59 pass, 114.43 s (two additional contracts) |
| Selected ASan/UBSan | 12/12 | 14/14, 405.11 s; unchanged assertions/timeouts |
| Live HDMA / GDMA | 16/16; 6/6 | 16/16; 6/6 |
| LY153 / LYC writes | 288/288; 24/24 | 288/288; 24/24 |
| Gambatte original / VBlank | 53/63; 20/22 | 53/63; 20/22; identical values/cycles |
| AGE original / expanded | 2/8; 5/18 | 2/8; 5/18; identical 18 verdicts |
| CGB Acid2 | Pixel-exact | Pixel-exact to checkpoint and distributed PNG |
| Controlled commercial captures | 13/14 exact | 13/14; all 14 metadata rows and 42 GBB images unchanged |
| Bionic interval 900 | Two pixels | Same two pixels; rendering unchanged |
| Shantae intervals 300/600 | Exact | Exact |
| Cached approved baseline, six bounded original-condition captures | 3/6 | 3/6; all six hashes unchanged |
| Broad headless selection | 303 pass, 3 skip, 7 historical failures | 305 pass, 3 network skips, 7 unchanged historical failures; 1052.82 s |

The first concurrent sanitizer run passed 13 contracts but timed out the new
eight-case ROM probe at its existing 120-second limit. The unchanged probe
passed alone in 94.15 seconds; the full fourteen-contract sequential rerun
passes in 405.11 seconds, including the probe in 70.34 seconds. No assertion,
case selection or timeout is relaxed.

The two additional passing contracts are the native suspension/DMA matrix and
its independently authored bus-readable ROM/observer checks. There is no new
hardware-derived AGE or Gambatte pass. Bionic's internal framebuffer boundary
is still not a physical pixel-output oracle. The full 300-capture private gate
is not rerun; reference agreement is not approved-baseline agreement.

The broad selection deliberately remains nonzero for these same historical
SGB/audio failures, without investigating or modifying their implementation:
`gameboy_sgb_host_local_titles`, `gameboy_sgb_host_combined_local_titles`,
`gameboy_snes_apu_audio_engine_local_titles`,
`gameboy_sgb_local_native_frame_replay`,
`gameboy_sgb_local_native_ppu_dma_replay`,
`gameboy_sgb_local_native_host_bus_replay`, and
`gameboy_sgb_local_native_reference_clock_replay`.
The three network checks retain their environment-driven skips.

Reproduce the standalone accounting red/green check by linking the current
`tests/hdma_contract_tests.cpp` separately to an isolated `adfa3ec` library and
the accounting checkpoint. For HALT gating, the new native contract and the
four-byte ROM result both fail against the accounting-only checkpoint; the
ROM's old results are `[FF,5A,FF,5A]` in all eight cases. Current commands:

```sh
cmake -S . -B build-cgb-followup-evidence/build \
  -DCMAKE_BUILD_TYPE=Release -DGAMEBOY_BUILD_TESTS=ON \
  -DGAMEBOY_BUILD_SDL=OFF -DGAMEBOY_ENABLE_RELEASE_IPO=OFF
cmake --build build-cgb-followup-evidence/build --parallel 4
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_(cgb.*|dma_cpu_state_contract|gdma_contract|hdma_contract|ppu.*|stat_irq.*|timer_contract|cpu_contract|save_state.*|hardware_model.*)$' \
  --output-on-failure --parallel 3
python3 scripts/cgb_dma_halt_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy build-cgb-three-switch-evidence/sameboy-phase-bus \
  --output /tmp/new-halt-dma-comparison
python3 scripts/cgb_hdma_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy build-cgb-three-switch-evidence/sameboy-phase-bus \
  --output /tmp/new-hdma-comparison
ctest --test-dir build-cgb-followup-evidence/build \
  -LE 'private|sgb-firmware-extended|performance' \
  --output-on-failure --parallel 4
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir build-cgb-followup-evidence/asan \
  -R '^gameboy_(cgb_vblank_entry_contract|cgb_vblank_contract|cgb_revision_boundary_contract|cgb_speed_switch_contract|cgb_contract|cgb_graphics_probe_contract|cgb_dma_halt_probe_contract|dma_cpu_state_contract|gdma_contract|hdma_contract|save_state_contract|stat_irq_contract|ppu_timing_contract|timer_contract)$' \
  --output-on-failure --parallel 1
```

The ignored evidence root contains starting archives, isolated before/after
accounting payloads, native gating traces, all eight paired observed/plain
HALT captures, the untouched hardware-table comparison, timer-wake and STOP
input witnesses, genuine-v46 replay, live GDMA/HDMA/LY153/SVBK reports, commercial
and bounded approved-baseline comparisons, AGE/Gambatte/Acid2 output, build,
focused/broad/sanitizer logs and provenance-only JSON reviews. Historical
reference source pins and measurements remain unchanged; eight runtime source
profiles alone gain the current CPU/bus/helper fingerprints. No test expected
image or audio output is changed. TSan, GUI/platform builds and physical
hardware are not exercised. The only production changes in these checkpoints
are CPU returned-clock accounting and HALT eligibility for new HBlank blocks.

Checkpoint inventory: the accounting commit contains `src/cpu.cpp`, the extended
`tests/hdma_contract_tests.cpp`, and seven runtime provenance profiles. The HALT
commit contains `src/cpu.cpp`, `src/memory_bus.cpp`,
`include/gameboy/memory_bus.hpp`, CMake registration,
`scripts/cgb_dma_halt_probe.py`, `tests/dma_cpu_state_contract_tests.cpp`,
`tests/cgb_dma_halt_probe_tests.py`, and eight runtime provenance profiles.
The documentation checkpoint includes only this new investigation section.
The remaining worktree is intentionally the earlier research/documentation
changes in `docs/accuracy.md`, `scripts/cgb_phase_probe.py`,
`scripts/gbb_cgb_phase_trace.cpp`, `scripts/sameboy_cgb_phase_trace.c`,
`tests/cgb_phase_probe_tests.py`, `scripts/cgb_three_switch_probe.py`, plus the
existing `scripts/cgb_pixel_output_witness.py`. No unresolved timing experiment
is staged as a production correction.

### Timer-triggered HALT wake in HBlank: arbitration investigation (2026-10-20)

Starting checkpoint: `78d19dfa683b911c91261f7a8195e05ae35882fa`, with
`7e04c21` accounting and `fb9f694` HALT gating intact. The seven starting
worktree files were inventoried by SHA256 and archived before editing in
`build-cgb-timer-wake-evidence/starting-files.tar.gz`. The six non-document
inputs remain byte-identical, including the pixel-output witness; this section
is appended to the original documentation. **There is no production correction
or new local commit in this investigation.** No private baseline, deployment,
locking, release, speed-switch constant, rendering or audio code is changed.

#### Reduced input, controls and observation scope

`scripts/cgb_timer_halt_probe.py` independently authors a 32-KiB native-CGB ROM:
LCD off, interrupts/timer initially disabled, optional prepared speed switch,
known DMA source/destination bytes, LCD on, wait for LY=1, request two HBlank
blocks, reset DIV, set TMA=0 and TAC=5, then HALT. The IME-on variant enables
interrupts beforehand and uses a RETI-only timer handler. The ROM records
STAT, LY, FF55 and VRAM after wake, and FF55/VRAM again at LY=5. It contains
no commercial input or reference implementation code.

The inactive control writes the same immediate to FF75 instead of FF55,
preserving the instruction schedule without arming DMA. The timer-masked
control uses IE=2 and line-3 coincidence as its eventual wake source: timer
IF still becomes pending, but cannot itself wake HALT. This provides a finite
negative control rather than making an IE=0 ROM hang indefinitely.

The 96-case matrix covers CGB-C/E, normal/double speed, IME off/on, active and
inactive HDMA, five nominal timer placements (before HBlank, entry, middle,
late, after), plus the masked middle controls. Position names are input
descriptions, not assertions about hardware timing. Results:

| Controls / cases | Equal CPU-readable results against SameBoy |
| --- | --- |
| No HDMA, including timer-masked controls | 48/48 |
| HDMA active | 26/48 |
| All timer-masked controls, with/without HDMA | 16/16 |
| Entire matrix | 74/96 |

The 22 disagreements comprise eight entry, eight middle and six late HDMA
cases. Before/after controls agree. The two normal-speed IME-on late cases
also agree: by resumption, the reference no longer starts the missed block
in the old HBlank. C/E produce identical verdicts in this matrix. Agreement
on both emulator profiles does not independently qualify physical CGB-E.

Each canonical input repeats twice observed and once plain, checking complete
same-core state/result hashes and trace repeatability. Rich observers additionally
match the unmodified core's state/result hash for all sixteen original controls;
13,668 step/instruction observations agree between the isolated instrumented
and ordinary GBB builds. Fifty-six additional boundary traces match their
canonical state hashes. Instrumentation is bounded to 8,192 records and 4,096
normalized ticks after the DIV-reset opcode; it never edits emulated fields.
No full commercial CPU trace is written.

Both cores use the same independently authored replacement boot, SHA256
`c8937124cd7dcafc036dcad3ad46008ea57b4e76abfa3da6012ff8bdbd7687d0`.
SameBoy remains pinned to 1.0.3, commit
`208ba4afabffab9edde416f2dbb8ae459e34adb8`. Normalized clock units are
8.388608-MHz half dots: two per normal-speed CPU T-clock, one per double-speed
T-clock. Timings below are rebased at acceptance of the DIV-reset opcode,
**not** global boot time or the actual DIV write. The write occurs at +16
normalized ticks normally and +8 in double speed. Existing speed-switch
startup differences are not subtracted from a purported universal boot epoch.

GBB's scratch observer hooks its own bus ticks, fetch/read/write boundaries,
HALT exit and IRQ acknowledgment without changing their order. Reference
observation uses public execution/read/write callbacks, raw ABI-15 header
state, and read-only wrappers around unchanged `GB_advance_cycles` calls.
The reference is separately compiled without inlining/LTO to retain those
boundaries; all sixteen complete state/result comparisons remain identical
to the pinned ordinary build. No reference emulator implementation body was
read or copied. Raw deferred reference PPU counters are not compared to GBB's
physical dots. Host-side FF50 checks are excluded from CPU-read events.

#### Exact events, and what does not follow from them

The normal-speed middle input, IME off, gives:

| Event | GBB normalized offset | SameBoy normalized offset |
| --- | --- | --- |
| Overflow visible, TIMA=00, no timer IF | 624 | 624 at the reference clock-call boundary |
| Reload/IF pending visible | 632 | 632 at the reference clock-call boundary |
| Internal HALT flag clears | 632 | 640 |
| First resumed opcode bus read, F0 at PC 01A7 | 640 | 640 |
| First DMA source read | No current-HBlank block | 644 |
| STAT bus read | 656: 80 | 728: 80 |
| LY bus read | 696: 01 | 768: 01 |
| FF55 bus read | 736: 01 | 808: 00 |

GBB's per-T observations show overflow at divider 304 and reload/IF at 308;
reload delay is 4,3,2,1,0. At reload it is LY=1, physical dot 368, mode 0,
TMA=00, TAC=FD, IE=04, IF=E4, two waiting blocks and no active byte phase.
The timer request and the next CPU HALT sample are separate operations at
the same clock boundary. SameBoy snapshots bracket its timer internals by
the original clock-call size; this is not a new sub-T-cycle hardware measurement.

The **first transfer-related bus divergence** is the reference's source
request at +644; GBB has no such transfer. The first differing software-read
value in this input is FF55=01 versus 00. The earlier internal HALT flag
disagreement is not itself proof of an incorrect wake delay: without DMA,
both fetch F0 at +640 and make the subsequent register reads at identical
timestamps. Moving GBB's wake by four CPU clocks would shift a matching
control. The instruction callback reports acceptance after fetch, not fetch
start; with HDMA, the reference accepts the prefetched F0 at +712 instead
of GBB's +640.

Double speed similarly exposes overflow at +568, IF at +572, GBB HALT exit
at +572 and reference HALT exit/first opcode read at +576. The reference's
first source read is +580 and its accepted opcode is delayed by 68 normalized
ticks; normal speed's delay is 72. GBB's first STAT/LY/FF55 reads are
+584/+604/+624; the reference gives +652/+672/+692. The first two values
agree and FF55 differs. These are existing transfer durations, not proposed
wake-up offsets.

IME-on must be distinguished from those controls. Normally, GBB recognizes
the timer at +632, writes the return-address high/low bytes at +656/+664,
clears IF at +664 and reaches PC=0050 at +672. Its handler opcode read is
+680. The reference reads and discards the main opcode at +640, writes
stack bytes at +664/+672, exposes cleared IF/IME and vector PC at +676,
then reads the handler opcode at +680. Its first DMA byte request follows
at +684 and the handler is accepted at +752. These stack-write/prefetch
differences also occur in the no-DMA control, despite equal executed-opcode
and later register-read timestamps. They are **reference microcycle
differences, not hardware-qualified GBB defects**. The first reference bus
event absent from GBB's IME-on entry is the discarded main fetch at +640;
the first stack-write timing disagreement follows at +656.

In double speed the analogous GBB stack writes/IF clear are +584/+588 and
+588; reference writes are +588/+592 and cleared IF/vector are visible at
+594. Both read the handler opcode at +596. The reference starts byte reads
at +600 and accepts that opcode at +664. IRQ stack activity therefore precedes
the first DMA byte in these reference traces; raw `hdma_active` eligibility
already being set does not mean bytes or CPU suspension began there.

For normal-speed IME-on, the first post-HALT STAT read itself differs:
GBB +728=80 versus reference +800=82, then LY +768=01 versus +840=02.
The reference's extra DMA hold crosses the line boundary. This accounts for
the previously observed readback difference without altering LY or STAT.
It does not settle which interrupt microcycle is hardware-correct.

#### Hardware-derived evidence and rejected shortcut

[Pan Docs' timer pipeline](https://github.com/gbdev/pandocs/blob/master/src/Timer_Obscure_Behaviour.md)
separates overflow from the later reload/IF request;
[HALT](https://github.com/gbdev/pandocs/blob/master/src/halt.md) separates
IE/IF wake from IME-controlled servicing. The
[HBlank DMA description](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md)
supports pausing transfers in HALT and their subsequent resumption. It does
not provide a complete timer-wake/interrupt/last-dot arbitration table.

Additional unchanged Gambatte hardware inputs were found in the existing
local corpus. Public test assembly was read at archive commit
`efa674a9327ce598bd24585d38d85f744436b7c6`, under `test/hwtests` only;
emulator implementation sources were not used. Test-source/ROM hashes are
recorded in `hardware-input-provenance.json`. These filenames qualify
`cgb04c`; CGB-E execution is an additional observation, not a new hardware table.

| CGB04C hardware fixture | Required | Checkpoint | Isolated wake catch-up | SameBoy |
| --- | --- | --- | --- | --- |
| `hdma_m1halt_m0unhalt_hdma5` | FF | 00 | FF | FF |
| `hdma_m2halt_m0unhalt_hdma5` | FF | 00 | FF | FF |
| `hdma_m3halt_m0unhalt_ly_1` | 02 | 02 | 02 | 02 |
| `hdma_m3halt_m0unhalt_ly_2` | 03 | 02 | 03 | 03 |
| `hdma_ei_m3halt_m0unhalt_ly_1/2` | 02 / 03 | 02 / 03 | 02 / 03 | 02 / 03 |
| `late_hdma_vs_tima_scx1_1/2` | 1234 / 11E9 | 1234 / 1234 | 1234 / 1234 | 11E9 / 11E9 |
| `late_hdma_vs_tima_scx1_halt_1/2` | 1234 / 11C9 | 1234 / 1234 | 1234 / 1234 | 11C9 / 11C9 |

GBB's ten results are unchanged under post-boot versus the owned replacement
boot and identical on C/E. The first two FF55 tests demonstrate a missed
same-HBlank resumption. The LY case is consistent with the resulting missing
hold. The four precedence cases must not be combined into a claim that the
reference is correct: each core passes two, **different**, required results.
Their VRAM result word is read through the debug VRAM interface at the
source-defined PC=7000 result routine, without changing LCD or memory.

The confirmed scheduling mechanism is that `tick_cpu_clocks` consumes an
HBlank notification during HALT but does not retain its transfer eligibility;
leaving HALT does not re-evaluate a missed current-HBlank block. The isolated
experiment starts one at wake (after interrupt entry for IME-on). It improves
the six wake fixtures from 3/6 to 6/6 but leaves precedence at 2/4. It is not
installed in `src/` and is not committed.

`repeated_witness()` is a counterexample to accepting that shortcut: normal
speed, IME off, TMA=FE, initial TIMA=F3, clear IF and enter HALT again after
the first FF55 read. Both wakes occur in line-1 HBlank. Reading FF55 after
each wake and then LY gives:

| Core / variant | First FF55, second FF55, LY |
| --- | --- |
| No-DMA control, both cores | FF, FF, 01 |
| Current GBB | 01, 01, 01 |
| Unconditional catch-up experiment | 00, FF, 02 |
| SameBoy | 00, 00, 01 |

The shortcut copies a second block in the same HBlank. The repeated input
has no physical hardware result table, so the reference observation is not
promoted to an oracle. It nevertheless rejects the proposed shortcut as an
unqualified general fix. A safe design must represent whether this HBlank's
request was missed or consumed, expire its eligibility at the proper boundary,
and arbitrate fetch/interrupt entry. V47 has no dedicated missed-window latch;
a new persistent latch would require an explicit serialization/legacy audit,
not a hidden bit or a transient callback flag. No such semantic extension is
made while last-dot and interrupt precedence remain unqualified.

#### Deterministic coverage and validation

The new `gameboy_timer_halt_hdma_contract` covers 128 native combinations:
C/E, both speeds, IME off/on, HDMA/control, timer IE masked/enabled and four
DIV phases. It checks FF->00 overflow, four-T-clock reload/IF, no fetch/IRQ
during HALT idle, IE masking, one acknowledged service or retained IME-off
IF, first executed PC, returned/total/normalized/DIV clocks, pending blocks,
and complete subsequent save-state equality. Its assertions do not approve
a particular same-HBlank arbitration schedule.

V47 replay covers pre-overflow, all four pending-reload alignments, IF pending
while still HALTed, post-wake/vector entry and first opcode. Applicable waiting
states also load v44/v45/v46 conversions and continue identically. Partial
active HDMA is constructed through a host bus write/tick at a legal transfer
phase and tested with native v47 only; it is not a claim to restore a C++ CPU
instruction call stack mid-step or to downgrade timed HDMA to an older format.
The sixteen genuine v46 files from the old independent writer also pass.
The save format remains 47, with no serialized field or meaning changed.

| Validation | Starting result | This investigation |
| --- | --- | --- |
| Existing focused contracts | 59 pass | 59 pass, 291.26 s |
| New timer/HALT contract | Not present | 128 cases pass; CTest 43.51 s |
| Existing ASan/UBSan contracts | 14/14 | 14/14, 478.89 s |
| New timer/HALT ASan/UBSan contract | Not present | All 128 cases pass in an isolated sanitized executable; no findings |
| Mealybug HALT/HDMA | 40/40 C/E | 40/40 C/E |
| Mealybug separate HDMA timing | 41/48 C/E | 41/48 C/E |
| Live authored HDMA / GDMA | 16/16; 6/6 | 16/16; 6/6 |
| LY153 / LYC observations | 288/288; 24/24 | 288/288; 24/24 |
| Gambatte original / VBlank | 53/63; 20/22 | 53/63; 20/22; all VBlank values/cycles identical |
| AGE original / expanded | 2/8; 5/18 | 2/8; 5/18; all 18 verdicts identical |
| Acid2 | Pixel-exact | Pixel-exact to distributed PNG |
| Controlled commercial captures | 13/14 | 13/14; only Bionic 900's same two pixels differ |
| Existing broad 315-test selection | 305 pass, 3 skip, 7 historical failures | 305 pass, 3 skip, same 7 failures; 1463.63 s |

The new contract passes separately from that original broad selection, giving
306 passing contracts across the two runs. There is no newly passing hardware
test in production and no newly introduced production failure. The extra
Gambatte fixtures expose previously unselected failures, not regressions in
this unchanged core. Commercial comparison freshly executes all 14 GBB targets
twice observed and once plain; retained pinned SameBoy images supply the
reference. The 42 images and metadata agree with the previous checkpoint.
Reference agreement is not approved-private-baseline agreement; neither the
private full gate nor a new baseline approval is attempted here.

The same seven historical failures remain explicitly visible:
`gameboy_sgb_host_local_titles`, `gameboy_sgb_host_combined_local_titles`,
`gameboy_snes_apu_audio_engine_local_titles`,
`gameboy_sgb_local_native_frame_replay`,
`gameboy_sgb_local_native_ppu_dma_replay`,
`gameboy_sgb_local_native_host_bus_replay`, and
`gameboy_sgb_local_native_reference_clock_replay`.
Their implementation and expected audio are not investigated or changed.
`gameboy_lan_discovery`, `gameboy_link_end_to_end_tcp` and
`gameboy_real_link_harness_tcp` retain environment-driven network skips.

Reproduce with the existing headless build and local public test corpus:

```sh
cmake -S . -B build-cgb-followup-evidence/build \
  -DCMAKE_BUILD_TYPE=Release -DGAMEBOY_BUILD_TESTS=ON \
  -DGAMEBOY_BUILD_SDL=OFF -DGAMEBOY_ENABLE_RELEASE_IPO=OFF
cmake --build build-cgb-followup-evidence/build \
  --target gameboy_timer_halt_hdma_contract_tests --parallel 2
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_timer_halt_hdma_contract$' --output-on-failure
c++ -std=c++17 -g -fsanitize=address,undefined -fno-omit-frame-pointer \
  -Iinclude -Isrc tests/timer_halt_hdma_contract_tests.cpp \
  build-cgb-followup-evidence/asan/libgameboy_core.a -pthread \
  -o /tmp/timer-halt-asan
ASAN_OPTIONS=detect_leaks=0 /tmp/timer-halt-asan
python3 scripts/cgb_timer_halt_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy build-cgb-three-switch-evidence/sameboy-phase-bus \
  --output /tmp/new-timer-halt-matrix
python3 scripts/validate_stat_irq.py \
  --probe build-cgb-followup-evidence/build/gbb_stat_irq_probe \
  --rom-directory /tmp/gbb-release-test-roms/gambatte/ly0 --model cgb-c \
  --output /tmp/new-original-gambatte.json
ctest --test-dir build-cgb-followup-evidence/build \
  -LE 'private|sgb-firmware-extended|performance' --output-on-failure --parallel 2
```

`build-cgb-timer-wake-evidence/` retains input pins, boot/ROM generators,
bounded rich observer source/builds, canonical and instrumented state hashes,
`boundary-matrix/report.json`, `boundary-traces/report.json`,
`event-summary.json`, the uninstalled counterexample experiment,
`gambatte-initial/`, `mealybug.json`, live timing reports, AGE/Gambatte logs,
commercial comparisons and focused/broad/sanitizer logs. The rich reference
clock-call wrapper is only reliable with separately compiled non-inlined
objects; the first aggregate/LTO wrapping attempt did not observe all calls
and is not used as timing evidence.
`bash build-cgb-timer-wake-evidence/build-observers.sh` reproduces the rich
observer objects from the pinned local reference checkout; its GBB/reference
instrumentation generators reproduce all four instrumented source files
byte-identically. Run a rich adapter with `ROM OWNED_BOOT cgb-c|cgb-e`, adding
`--plain` for its control. `scripts/cgb_timer_halt_probe.py` accepts ordinary
phase adapters instead, so its 96-case comparison does not require private
member access or the rich instrumentation.

New reviewable work is limited to this appended documentation, the research
ROM generator, its native timer/replay contract and CMake registration.
The earlier seven worktree files are preserved. No unresolved experiment is
staged or committed. The next accuracy target is a hardware-derived table for
repeated wake-ups, expiry across the last HBlank dots, and stack/IF ordering
against a pending transfer, followed by a serialized once-per-window design.
The AGE three-switch and Bionic pixel-frontier limitations remain unchanged.

### HALT-entry-aware HBlank DMA resumption (2026-10-20)

Checkpoint: `78d19dfa683b911c91261f7a8195e05ae35882fa`. This investigation
preserves the ten initial worktree files in
`build-cgb-eligibility-evidence/starting-files.tar.gz`, with SHA256 inventory and
complete initial diff alongside it. Nothing is staged, committed or pushed.
The previous section remains a record of the *previous* no-production-change
investigation; this section supersedes its proposed blanket catch-up experiment.
The six unrelated research inputs and the existing timer-ROM generator remain
byte-identical to the starting inventory. The existing 128-case timer/HALT
contract is extended only for the new save-state schema and explicit legacy
conversion policy. Approved baselines and private infrastructure are untouched.

#### Confirmed mechanism and narrower correction

HALT correctly suppresses new PPU HBlank transfer notifications, but the old
scheduler permanently lost an opportunity even when HALT ended within that
HBlank. The timer event, IF visibility and first resumed opcode fetch already
agreed with the reference. They are not moved by this correction. In normalized
8.388608-MHz half-dot ticks relative to the DIV-reset instruction, the
normal-speed IME-off owned witness gives:

| Event | Checkpoint | Corrected GBB | SameBoy 1.0.3 |
| --- | --- | --- | --- |
| Timer IF becomes visible | +632 | +632 | +632 |
| First resumed opcode bus read | +640 | +640 | +640 |
| First DMA source latch/read | absent in this HBlank | +644 | +644 |
| First FF55 sample | +736: `01` | +808: `00` | +808: `00` |

The GBB latch coordinate is observed in our isolated byte-engine trace; the
reference coordinate comes from its memory-read observer. Internal raw PPU
coordinates and scheduler flags are retained separately and are not treated as
hardware registers. The CPU total-cycle accumulator commits at step return; normalized event time
is authoritative within a step. CPU instruction observers run after waits in this core, so
an instruction-observer timestamp must not be mislabeled as its bus fetch.
Read-only hooks live in ignored isolated objects, not the production scheduler.
All sixteen rich single/repeated-wake combinations have repeat/plain guards,
and GBB's split-clock trace agrees with an uninstrumented-core continuation.

A universal "remember every suppressed HBlank" latch is **not** supported.
The 73 public Gambatte HDMA/HALT inputs distinguish HALT entered during Mode 0
from HALT entered outside it. The first latch design regressed
`hdma_late_m0halt_1`, `hdma_late_m0halt_ds_1`, and
`hdma_late_m0halt_lcdoffset3_1` (all `cgb04c_out00`). An illustrative trace enters
HALT at physical line 1, dot 452 after the first block was already consumed,
then wakes in line 2 HBlank: blindly remembering the latter notification copies
an additional block contrary to the published result. That design is rejected.

The retained narrow model records **HALT-entry context and a once-qualified
wake grant**, not a queue of old line notifications:

1. Real HALT entry arms resumption only with waiting HDMA, LCD on, and entry
   outside an eligible HBlank. HALT-bug entry does not arm it.
2. While HALT remains active, new blocks remain suppressed. Existing timed DMA
   and peripheral progression are unchanged.
3. At actual HALT exit, the context is qualified against the **current physical
   HBlank**. A wake after expiry cannot obtain the previous line's grant.
4. A grant obtained before expiry survives the resumed fetch or interrupt
   entry even if that short sequence crosses the scanline boundary. The first
   resumed/handler fetch consumes it once and starts the timed engine before
   executing the fetched opcode. Cancellation or LCD disable can revoke it.
5. Starting any block clears the bit before activating the timed engine.
   A second HALT entered inside that HBlank cannot rearm it. Normal PPU
   notifications remain the mechanism for subsequent eligible lines.
6. No ungranted old HBlank identity survives. If HALT spans multiple lines,
   only the currently eligible line at wake can be considered. Once granted,
   transfer progress is distinct from eligibility; its first source byte and
   completion may legitimately follow the physical boundary.
7. FF55 start/cancel, LCD disable and reset clear stale context. Existing
   explicit FF55-start/cancellation behavior is otherwise retained. Software
   explicitly restarting DMA during Mode 0 is outside the repeated-HALT
   one-block invariant; Pan Docs warns that starting HDMA then is unsafe.

CPU-readable Mode 0 alone cannot define expiry: the PPU deliberately retains
Mode-0 readback briefly at a new physical scanline's dot zero. The availability
predicate also requires its internal timing mode to remain Mode 0. Removing
that physical guard loses the hardware passes
`hdma_late_m0halt_2_cgb04c_outFF` and its double-speed counterpart.

A second intermediate model checked expiry at the later fetch, improving
44/73 to 54/73 without regressions. The adjacent hardware inputs
`hdma_late_m0unhalt_2_cgb04c_outFF` and its double-speed counterpart falsify
that later sampling point: they expect the already-granted block to proceed.
An isolated variant sampling physical availability at HALT exit passes both,
retains all 54 prior passes and leaves all 44 original passes intact. This
variant is the final correction, reaching 56/73. No arbitrary offset or general
interrupt-dispatch change is introduced. In the owned late normal-speed
IME-off input, wake occurs at +792, physical line 1 dot 452; the fetch ends at
+800 after physical wrap. Permission is already reserved at wake, so the first
source read at +804 belongs to the granted block, not a new line's opportunity.

#### Hardware evidence, repeated wakes, and remaining arbitration questions

The public test source inventory is pinned to Gambatte-Speedrun commit
`efa674a9327ce598bd24585d38d85f744436b7c6`, under `test/hwtests/dma/`.
Only hardware-test assembly, expected filename bytes and ROMs are examined;
no reference-emulator implementation is copied or consulted. Each of the 73
inputs reaches its `.text@7000` result routine; source and ROM hashes accompany
`qualified-hardware.json`. The table describes `cgb04c` hardware. Running the same
inputs on GBB's CGB-E profile is an additional model control, not independent
CGB-E hardware qualification.

| HDMA/HALT hardware selection | Before | Corrected | Previously passing regressions |
| --- | --- | --- | --- |
| 73 cases, CGB-C | 44/73 | 56/73 | 0 |
| Same inputs, CGB-E model control | 44/73 | 56/73 | 0 |

Newly correct published cases are the normal/double-speed `late_m0halt_2` and `late_m0unhalt_2`,
`late_m3halt_m0unhalt_scx1_{1,2,3}`, `late_m3halt_m0unhalt_scx2_{1,2}`,
`m1halt_m0unhalt_hdma5`, `m2halt_m0unhalt_hdma5`, and
`m3halt_m0unhalt_ly_2`. FF55 cases now return `FF` instead of `00`; the latter
LY case returns 3 instead of 2. The 17 remaining failures are listed with
expected/observed bytes in `qualified-hardware.json`; they remain failures.

The owned ROM regression covers single and repeated wakes for C/E, both speeds
and both IME states. All 16 assertions fail against the frozen checkpoint;
the naive catch-up core fails all eight repeated-wake subcases, whereas the
correction passes all sixteen. The repeated generator clears the first IF
before rearming TIMA; earlier exploratory output without this clear is
superseded. With HDMA, the first and second FF55 samples both remain `00`.
For example, the normal-speed IME-off input wakes at +408 and +632; it starts
one block after the first fetch, samples FF55 at +504 and +656, and does not
start a second block on the second wake.

The 96-case original reference matrix improves from 74/96 to **96/96**
matching CPU-readable result vectors. The intermediate after-fetch qualification
model reached 94/96: C/E double-speed, IME-on late wake still differed. Sampling
the grant at HALT exit resolves both without moving TIMA, HALT wake or general
interrupt entry. Eight additional rich late-boundary traces repeat observed,
repeat and plain and agree with the uninstrumented core's same-core state hash.
This is independent-reference agreement, not a direct measurement of every
subcycle on physical hardware; the published byte tables establish the
adjacent boundary ordering, not a complete analog bus trace.

The additional 144-case research matrix intentionally probes repeated wakes,
late-fetch expiry, SCX=7, window/sprite penalties and real IRQ stack writes to
FF55/LCDC. It is **not a hardware oracle**: **132/144** CPU-readable vectors
agree with SameBoy. The intermediate after-fetch variant reached 102/144;
qualifying at wake resolves all 30 of its late-expiry disagreements, including
the window/sprite cases. The remaining twelve comprise eight stack-alias cases
and four inactive IME-off repeated-wake controls. All twelve disagreeing result
vectors are byte-identical against the checkpoint under the identical new
inputs; details are in `initialized-research-classification.json`. The inactive
controls expose a pre-existing HALT/interrupt observation question rather than
a DMA-block count. These disagreements remain visible, not converted into an
all-pass reference assertion.

The inactive-control follow-up identifies a concrete pre-existing bus-address
divergence around the second HALT. With normalized normal-speed timing, both
cores overflow TIMA at +528 and expose timer IF at +536 after the rearm write
at +520. GBB leaves HALT and reads FF55 at +560. The reference takes its HALT-bug
path: its F0 opcode is reused as the LDH immediate, reads **FFF0** at +552, and
then executes byte 55 as an opcode. Thus the old second result was not an FF55
sample and depended on uninitialized HRAM (different observer binaries returned
different data). The repeated witness now initializes FFF0 to **A6** by CPU
software while LCD is off. Four guarded rich traces then produce stable
`[FF,FF,01]` in GBB versus `[FF,A6,01]` in the reference, with the different
actual read addresses recorded. This isolates HALT-entry/recognition at the
TIMA-reload boundary from DMA and from initial-memory contents; it does **not**
establish which HALT behavior is hardware-correct. No general HALT change is
made. The updated witness is rerun against the frozen checkpoint, naive
catch-up, current core and sanitizer adapter; the initial 96 inputs and all
seven pre-existing research files remain byte-identical.

IRQ arbitration remains deliberately separate: the existing dispatcher performs
its stack writes before the handler fetch, where the deferred DMA check runs.
Its high/low write coordinates differ from the reference, and the reference
has a discarded fetch absent from GBB's old entry sequence. An interrupt stack
write to FF55 yields GBB `80` versus reference `FF`; a stack write disabling
LCDC yields `[01,00,01]` versus `[00,5A,01]`. Cancellation and LCD-off policy are
not changed to imitate these observations. The unit-level cleanup controls are
explicitly host-constructed; they do not pretend software can write registers
while its CPU remains halted. Real stack-write ROMs provide the separate CPU
traffic observations. The unresolved speed-switch constants are unchanged;
this investigation does not hardware-qualify speed-switch/expiry overlap.

#### Save-state version 48: necessary history, not an inferred flag

The new bit is genuinely persistent. Two deterministic histories have identical
PC, current PPU line/dot/mode, CPU totals, DIV/timer/interrupt state, DMA
source/destination/count and complete VRAM contents. Every byte of their old
serialized payload is identical. One history already consumed its block and
entered HALT in Mode 0; the other entered HALT before HBlank and must resume
one block. At the next wake, the correct FF55 values differ (`00` versus `FF`).
The native contract constructs these aliases with explicitly initialized WRAM
and VRAM on both models and speeds. A frozen genuine v47 writer independently
produces four identical-history snapshots. Current state therefore cannot
reconstruct this fact safely from existing fields.

Version **48** appends one strict boolean after the unchanged four timed-DMA
bytes. All pre-v48 payload bytes retain their positions. Native saves restore
both histories exactly, including the context surviving IRQ dispatch before
the handler fetch. Invalid booleans, context without waiting HDMA, context
while DMA is active, and context with LCD off are rejected atomically by the
loader; normal fixture coverage exercises existing rejection paths too.
Versions 1–47 remain loadable, with the missing context explicitly defaulted
to false. This preserves the old current-HBlank behavior instead of inventing
history; subsequent ordinary HBlank transfers still proceed. An older reader
cannot load v48. This compatibility limitation is intentional and documented.

All sixteen genuine v46 snapshots preserve their original payload bytes,
load into v48 with an inactive added bit, and replay 800 steps deterministically
without repeating committed blocks. The four genuine v47 alias snapshots also
preserve every payload byte and replay with the conservative legacy decision.
The serialized CPU HALT state already distinguishes an unqualified waiting
context from a grant preserved after HALT exit/IRQ entry; no second added bit
is needed. Current/legacy tests cover applicable v44–47 waiting, canceled and active states;
active timed HDMA remains illegal before v47. Legacy fixture constructors now
remove the added byte explicitly instead of merely changing a version header.
The graphics-state research decoder accepts v48's unchanged PPU prefix.
No format-version reduction, blanket acceptance of malformed states or
assertion relaxation is used.

#### Reproduction and review boundaries

```sh
cmake -S . -B build-cgb-followup-evidence/build \
  -DCMAKE_BUILD_TYPE=Release -DGAMEBOY_BUILD_TESTS=ON \
  -DGAMEBOY_BUILD_SDL=OFF -DGAMEBOY_ENABLE_RELEASE_IPO=OFF
cmake --build build-cgb-followup-evidence/build --parallel 2
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_(hdma_eligibility_contract|cgb_hdma_eligibility_probe_contract|timer_halt_hdma_contract)$' \
  --output-on-failure --parallel 1
python3 scripts/cgb_hdma_eligibility_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy build-cgb-three-switch-evidence/sameboy-phase-bus \
  --output /tmp/new-hdma-eligibility-research
python3 scripts/cgb_timer_halt_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy build-cgb-three-switch-evidence/sameboy-phase-bus \
  --output /tmp/new-original-timer-halt-research
python3 scripts/validate_stat_irq.py \
  --probe build-cgb-followup-evidence/build/gbb_stat_irq_probe \
  --rom-directory /tmp/gbb-release-test-roms/gambatte/ly0 \
  --model cgb-c --output /tmp/new-gambatte-ly0.json
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_(cgb.*|dma_cpu_state_contract|gdma_contract|hdma.*|ppu.*|stat_irq.*|timer.*|cpu.*|save_state.*|hardware_model.*|boot_splash|cartridge_extra_contract)$' \
  --output-on-failure --parallel 1
ctest --test-dir build-cgb-followup-evidence/build \
  -LE 'private|sgb-firmware-extended|performance' \
  --output-on-failure --parallel 2
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir build-cgb-followup-evidence/asan \
  -R '^gameboy_(cgb_vblank_entry_contract|cgb_vblank_contract|cgb_revision_boundary_contract|cgb_speed_switch_contract|cgb_contract|cgb_graphics_probe_contract|cgb_dma_halt_probe_contract|cgb_hdma_eligibility_probe_contract|dma_cpu_state_contract|gdma_contract|hdma_contract|hdma_eligibility_contract|timer_halt_hdma_contract|save_state_contract|stat_irq_contract|ppu_timing_contract|timer_contract)$' \
  --output-on-failure --parallel 1
```

New output directories must not already exist. Research comparison exit status
only establishes a valid bounded run and observation guards, not hardware
qualification or release approval. SameBoy remains pinned to
`208ba4afabffab9edde416f2dbb8ae459e34adb8` (1.0.3), owned boot SHA256
`c8937124cd7dcafc036dcad3ad46008ea57b4e76abfa3da6012ff8bdbd7687d0`.
The isolated checkpoint executable uses its frozen original headers/library;
new `MemoryBus` layout must never be combined with an old static library.

Reviewable implementation is limited to private DMA methods/state in
`memory_bus.hpp`/`memory_bus.cpp`, the resumed-fetch and real-HALT hooks in
`cpu.cpp`, physical HBlank availability in `ppu_timing.cpp`, and the v48
codec/container. Supporting changes are two new eligibility contracts, their
bounded ROM generator, CMake registration, the shared legacy fixture conversion
helper, existing tests' schema-tail adjustments, and the graphics research
reader's accepted version. Nine public reference profiles update **only** their
runtime-source SHA256 maps; historical reference pins, expected results and
asset hashes are unchanged. No expected image, ROM baseline or audio result is
updated. Seven pre-existing research files are byte-identical to the initial
inventory. The existing documentation prefix is preserved verbatim.

The next hardware work should investigate the remaining 17 transition/IRQ
failures and independently repeat the adjacent `m0halt_2`/`m0unhalt_2` inputs on
identified C/E hardware before making a broader revision-specific claim.
Treat stack-alias cancellation/LCD-disable and the now-bounded inactive
repeated-HALT recognition case as separate CPU/timer questions. The unresolved AGE three-switch and
Bionic internal framebuffer-frontier questions remain unchanged. Physical
hardware, TSan and desktop/mobile platform builds are not exercised here.

#### Final-scheduler validation receipts

The intermediate runs are retained alongside the final `qualified-*` reports,
not substituted for them. Early compatibility runs exposed legacy test fixtures
that changed a version header without removing the new byte; those fixtures
and exact tail offsets were corrected, retaining their original hardware and
malformed-state assertions. The initial after-fetch expiry hypothesis in the
new witness was replaced by two distinct hardware-supported checks: wake just
before physical expiry obtains a grant; wake just afterward does not. This is
not a relaxation of a pre-existing hardware expectation. The final native
witness has 72 combinations and explicitly saves/replays after IRQ entry,
before a granted handler fetch, including a grant crossing physical line wrap.

| Check | Starting result | Final scheduler |
| --- | --- | --- |
| Expanded focused CTest selection | earlier focused selection 59 passing | 67/67 passing |
| Timer/HALT and eligibility native controls | 128 prior controls | 128 + 72 passing |
| Owned single/repeated-wake assertions | 16 fail at checkpoint; naive catch-up fails 8 repeated cases | 16/16 pass |
| Published Gambatte HDMA/HALT inputs | 44/73 | 56/73, no lost passes (C/E model runs) |
| Original 96-case timer/HALT reference vectors | 74/96 | 96/96 |
| Additional boundary/repeated/stack vectors | research selection | 132/144; remaining 12 unchanged against checkpoint |
| Mealybug HALT/HDMA | 40/40 | 40/40 on each model |
| Mealybug separate timing table | 41/48 | 41/48 on each model, unchanged failures |
| Live timed HDMA / GDMA | 16/16 and 6/6 | 16/16 and 6/6 |
| LY153 / LYC-write observations | 288/288 and 24/24 | 288/288 and 24/24 |
| Original Gambatte LY / selected VBlank | 53/63 and 20/22 | 53/63 and 20/22 |
| AGE original / expanded | 2/8 and 5/18 | 2/8 and 5/18; all 18 expanded verdicts unchanged |
| CGB Acid2 | exact | exact distributed reference PNG |
| Controlled commercial reference captures | 13/14 | 13/14; all 42 observed/repeated/plain images byte-identical to prior checkpoint captures |
| Genuine legacy snapshots | 16 v46 | 16 v46 + 4 genuine v47 aliases preserve payload and replay deterministically |
| ASan + UBSan selection | 14/14 | 17/17; updated initialized-ROM contract also rerun successfully |
| Broad selected suite | 305 pass, 3 skip, 7 historical failures | 308 pass, 3 network skips, the same 7 historical failures (318 total) |

The focused selection is expanded, so 67 versus 59 is not eight new hardware
passes. The broad selection adds three registrations, including the preserved
previously uncommitted 128-case contract. Commercial comparison uses a freshly
rebuilt adapter pinned by hash throughout the run (`final-controlled/`);
intermediate adapter runs are not used as final validation. Bionic Commando
still differs only at the same two pixels; Shantae remains exact. Independent
reference agreement does not authorize approved-baseline replacement. The
approved private baseline/gate is not rerun or changed by these receipts.

The seven historical broad-suite failures remain classified as pre-existing:

```text
gameboy_sgb_host_local_titles
gameboy_sgb_host_combined_local_titles
gameboy_snes_apu_audio_engine_local_titles
gameboy_sgb_local_native_frame_replay
gameboy_sgb_local_native_ppu_dma_replay
gameboy_sgb_local_native_host_bus_replay
gameboy_sgb_local_native_reference_clock_replay
```

Their SGB/audio implementation and expectations are not investigated or modified.
The three unavailable network contracts are LAN discovery, end-to-end TCP link,
and the real-link TCP harness. Full test output, skips and nonzero exit codes
remain in the raw CTest logs; no assertion, baseline or gate is relaxed.

Changed-file inventory at this checkpoint (40 paths, including initial work):

- Production: `include/gameboy/memory_bus.hpp`, `src/cpu.cpp`,
  `src/memory_bus.cpp`, `src/ppu_timing.cpp`, `src/save_state.cpp`,
  `src/save_state_container.hpp`.
- Build/documentation: `CMakeLists.txt`, `docs/accuracy.md`.
- New coverage/tools: `scripts/cgb_hdma_eligibility_probe.py`,
  `tests/cgb_hdma_eligibility_probe_tests.py`,
  `tests/hdma_eligibility_contract_tests.cpp`,
  `tests/save_state_dma_test_helpers.hpp`.
- Existing compatibility coverage: `tests/boot_splash_tests.cpp`,
  `tests/cartridge_extra_contract_tests.cpp`,
  `tests/cgb_revision_boundary_contract_tests.cpp`,
  `tests/cgb_speed_switch_contract_tests.cpp`,
  `tests/cgb_vblank_contract_tests.cpp`, `tests/dma_cpu_state_contract_tests.cpp`,
  `tests/gdma_contract_tests.cpp`, `tests/hdma_contract_tests.cpp`,
  `tests/save_state_contract_tests.cpp`, `tests/stat_irq_contract_tests.cpp`,
  and the initial `tests/timer_halt_hdma_contract_tests.cpp`.
- Graphics codec reader: `scripts/cgb_graphics_probe.py`.
- Runtime-only fingerprints under `tests/fixtures/external-reference/`:
  `cgb-elapsed-anchor.json`, `cgb-gdma.json`, `cgb-object-access.json`,
  `cgb-pixel-access.json`, `cgb-pixel-frontier.json`, `cgb-pixel-phase.json`,
  `cgb-vblank-entry.json`, `cgb-vblank-followup.json`, `cgb-vram-tail.json`.
- Seven byte-identical initial research inputs: `scripts/cgb_phase_probe.py`,
  `scripts/gbb_cgb_phase_trace.cpp`, `scripts/sameboy_cgb_phase_trace.c`,
  `tests/cgb_phase_probe_tests.py`, `scripts/cgb_three_switch_probe.py`,
  `scripts/cgb_pixel_output_witness.py`, `scripts/cgb_timer_halt_probe.py`.

The initial documentation prefix is byte-identical. Generated ROMs, traces,
private screenshots, frozen libraries and snapshots stay in ignored evidence
directories. HEAD remains `78d19df`; the index is empty and all 40 worktree paths
remain uncommitted (32 tracked modifications and eight untracked files).

Final validation: the clean final-scheduler ASan/UBSan selection passes all
17 contracts; its raw CTest transcript and the initialized-witness sanitizer
rerun contain no sanitizer findings (LeakSanitizer disabled as in prior runs).
The final full selected native run reports 308 passed, three network skips,
and exactly the seven listed historical SGB/audio failures; CTest retains its
nonzero exit status. There are no newly failing contracts or new timeouts.
`final-audit.json` checks all 318 outcomes, all 67 focused and 17 sanitized
outcomes, the additional initialized-witness reruns, immutable starting work,
all source fingerprints and the empty index. Python syntax, CMake configure,
headless native/sanitizer builds and `git diff --check` pass. Native and
sanitizer repeated-wake regressions remain 16/16 after HRAM initialization;
the same updated input still fails 16 subcases at the checkpoint and eight
repeated-wake subcases in the naive implementation. No experimental timing
constant, renderer correction, approved baseline or private CI change is made.

### HDMA/v48 checkpoint review and TIMA/HALT boundary follow-up (2026-10-20)

#### Checkpoint review scope

The incoming HEAD is `78d19df`. The complete 40-path starting worktree is
preserved in `build-cgb-halt-reload-review/starting-files.tar.gz`, with its
SHA256 inventory and diff. Review covers the six production files, codec
reader, compatibility fixtures, new native eligibility contract, ROM-backed
wake contract, 128-case timer/HALT contract and their CMake registrations.
No new production correction is required by this review.

HALT-entry context is recorded only for real HALT with waiting HDMA, LCD on,
and entry outside physical HBlank. Wake qualifies the context against physical
HBlank before IRQ entry; a granted request is consumed exactly once after the
resumed/handler fetch, before opcode execution. Starting a block, cancellation,
FF55 restart, LCD disable and reset clear the bit. Repeated entry within the
same HBlank cannot arm another grant. Physical expiry and the retained
CPU-readable mode-zero edge remain distinct. A granted or already active block
may finish across physical line wrap. GDMA and the existing byte engine are
unchanged. CPU returned cycles, totals, normalized clocks and DIV are checked
for exactly-once wait accounting on both speeds and C/E profiles.

The new native negative controls cover canceled, LCD-off and active-byte-engine
states on each model and speed: twelve otherwise valid snapshots with an
impossible grant must reject atomically. The existing malformed-boolean and
identical-v47-payload history tests remain intact. Version 48 is necessary:
present PPU/DMA state alone cannot distinguish consumed from unconsumed history.
Its one bit is sufficient together with the existing CPU HALT state. Legacy
v44-v47 conversions and genuine v46/v47 snapshots conservatively restore no
missing grant. This guarantees supported loading and deterministic continuation
under the current runtime, not exact historical execution where the old format
never recorded the required history. Earlier supported formats retain their
existing compatibility tests.

Save/replay observations are at public CPU-step or host-controlled peripheral
boundaries. They include HALT, timer reload, a qualified grant after IRQ entry,
active DMA, consumption and expiry. Saving inside a synchronous C++ execution
callback does not serialize the host call stack and is not claimed as a new
supported mid-instruction restore facility.

Nine public-reference JSON diffs update only runtime source SHA256 pins;
historical measurements, expectations and source provenance are identical.
The accidental formatting-only rewrite of `cgb-vblank-followup.json` was reduced
to its three intended runtime-pin replacements without changing JSON meaning.
No approved private baseline is edited. The prospective core commit was also
built from a clean HEAD archive with only its explicit 29 paths, independently
of the six unrelated research/adapter changes left outside the checkpoint.

The fresh receipt is `build-cgb-halt-reload-review/checkpoint-audit.json`.
All 67 focused contracts pass within the selected broad run: 308 passed,
three network skips and exactly the seven historical SGB/audio failures
listed above, with CTest exit 8 retained. All 17 ASan/UBSan contracts pass;
the complete raw transcript has no sanitizer findings (LeakSanitizer remains
disabled as in the established selection). No timeout, assertion or baseline
is changed. There are no newly failing cases. Local checkpoint hashes are
recorded below; unresolved TIMA/HALT research is kept outside those commits.

Fresh independent validation reproduces 96/96 original timer/HALT vectors,
132/144 expanded vectors, 56/73 published HDMA/HALT bytes per model, 40/40
Mealybug HALT/HDMA observations per model, 16/16 HDMA timing cases, 6/6 GDMA
cases, 288/288 LY153 and 24/24 LYC observations. All 18 AGE verdicts and the
original/VBlank Gambatte results remain 5/18 and 53/63, 20/22 respectively;
the original AGE subset remains 2/8. Acid2 is exact against the distributed PNG.
The 14 controlled commercial captures retain 13 exact SameBoy matches and the
two-pixel Bionic Commando difference; all 42 observed/repeated/plain images
are unchanged from the incoming implementation. No private-baseline decision
is inferred from reference agreement.

The clean prospective core snapshot passes 12/12 selected contracts. Adding
only the separate supporting tools and registrations, while keeping HEAD's
phase adapters and helper, passes both the 16-case ROM regression and the
128-case timer/HALT contract. Thus neither proposed commit depends on the
unrelated uncommitted three-switch or pixel-output research. Fresh frozen-core
controls fail 16/16 owned assertions at `78d19df`, and the naive catch-up binary
fails the eight repeated-wake assertions. The retained implementation passes
these guards without adjusting any timing constant.

Local core checkpoint: `492e275cc17597e785fd4bc1afe3dec0905d78be` — HALT-aware resumption,
v48 history, 72 native eligibility/replay controls plus twelve invalid-context
controls, compatibility fixture migration and unchanged historical provenance.
The separate supporting checkpoint contains only the owned wake probes,
the 128-case contract, ROM-backed regression and this associated evidence.

#### Local checkpoint completion and reduced TIMA/HALT witnesses

The reviewed correction is now preserved in local commits:

- `492e275cc17597e785fd4bc1afe3dec0905d78be`: the six production files,
  v48 codec reader, native eligibility/replay/rejection contract, legacy
  fixture migrations, core registration and runtime-only source pins.
- `deb70697c446d349ba2293295047e48ddd8cc40e`: the owned timer/eligibility
  probes, ROM-backed wake regression, 128-case timer/HALT contract, supporting
  registrations and only the directly associated HDMA/v48 accuracy notes.

The first commit's 29-file snapshot passes its independent headless build and
12 selected contracts. The supporting snapshot passes its two added contracts
using HEAD's adapters, without the unrelated uncommitted adapter extensions.
The ten existing compatibility-test migrations are kept with v48 because
splitting the format change from those old-tail fixtures would break the tests.
No commits are amended. Nothing is pushed, published or tagged. The six
unrelated research files and the earlier uncommitted documentation prefix
remain byte-identical; the previously untracked timer generator is preserved
unchanged in the directly dependent supporting checkpoint.

The first follow-up re-runs the original four inactive repeated-HALT controls
against freshly linked checkpoint frontends, including observed/repeated/plain
and unsplit-core guards. Their meaningful three-byte vectors remain
`[FF,FF,01]` in GBB and `[FF,A6,01]` in SameBoy for both C/E models and speeds.
Other uninitialized result-buffer bytes are not compared across cores. Normal
speed still differs at the C001 write at +576 (`FF` versus `A6`), after timer
rearm at +520, overflow at +528 and IF visibility at +536. Double-speed's
second HALT is observed at +520, followed by the data reads at +532 (reference
FFF0) versus +536 (GBB FF55). These traces retain all timer, CPU, DMA and PPU
fields; they do not move the original timer or wake events.

`scripts/cgb_tima_halt_boundary_probe.py` reduces the inactive issue to a
**61-byte CPU witness**, one HALT, LCD off, no DMA, IME off and IE=4. Its
owned ROM initializes FFF0=A6 and the three WRAM result bytes, resets DIV/TMA,
sets TIMA=FF and TAC=05, inserts two NOPs, then executes `HALT; LDH A,(FF55)`.
It records the LDH result, IF and TIMA at C000..C002. No first HALT, HBlank
notification, commercial image, random HRAM byte or screenshot is necessary.
One NOP earlier and one NOP later are distinct neighboring controls, not
adjustments to emulator timing. The result is an observation, not an asserted
hardware-correct value.

Normalized time is **8.388608-MHz half-dot ticks**, rebased at the accepted
DIV-reset opcode. A normal-speed CPU T-cycle is two ticks; double-speed is one.
Actual DIV write follows the origin by +16/+8 respectively. CPU totals commit
at step return; event clocks inside a step must not be replaced by the old
accumulator. The reference run API returns normalized clocks, whereas GBB
step returns CPU T-cycles; those numbers are not directly equated.

| Reduced IME-off event | GBB normal speed | SameBoy normal speed |
| --- | --- | --- |
| TIMA write | +80: FF | +80: FF |
| TAC write | +120: 05 | +120: 05 |
| HALT opcode read at 0182 / overflow observation | +144, TIMA=00, IF=E0 | +144, TIMA=00, IF=E0 |
| Timer IF observed | +152: E4 | +152: E4 |
| Post-HALT operand/data callbacks at +168 | ROM 0184: 55 | FFF0: A6 |
| FF55 data read | +176: FF | absent; F0 was reused as its immediate |
| Same-address architectural result write | +192: C000=FF | +192: C000=A6 |

Both store `[E4,03]` as the later IF/TIMA bytes. Double-speed has the same
ordering at half these relative coordinates: overflow +72, IF +76, reference
FFF0 read +84, GBB FF55 read +88, and differing C000 write +96. C/E results
agree within each core. The timer endpoints agree; finer reference-internal
reload phases are raw enum observations, not directly equated to GBB's delay
counter. The hardware-visible question is the selected operand/result, not an
emulator's private HALT boolean.

The reference also reports repeated/look-ahead opcode-memory callbacks around
HALT. Multiple callbacks at one timestamp are **not proof of multiple physical
cartridge bus cycles**. The first unequivocal architectural consequence is the
different byte written to the same WRAM location. No physical pin trace was
captured, so callback chronology is kept separate from hardware measurements.
This narrows the competing hypotheses to pending-interrupt sampling and the
HALT/prefetch decision; it does not establish which core is hardware-correct.

With IME on, an ordinary RETI control exposes a second consequence: GBB pushes
the instruction after HALT, while the reference pushes HALT itself. The latter
returns to HALT and has not completed by the fixed +512 observation bound.
An initial research-driver assumption that every unmasked case must finish by
that bound was invalid; its failed assertion and raw traces remain in
`minimal-matrix.log`. The bound and process timeouts are **not increased**.
The revised research classification records unfinished outcomes explicitly;
none is silently counted as a successful instruction-result comparison.

The optional `--ime --stack-signature` variant records the first IRQ-pushed
return-PC bytes using an owned ISR and branches to the same observation marker
instead of RETI. This reveals the first interrupt decision without waiting for
another timer overflow. For two-NOP normal-speed inputs, both high stack writes
at +176 are 01; the low write to FFFC at **+184** differs: GBB=85, reference=84
(return PCs 0185 versus 0184). With double-speed, the low write at **+92** is
8C versus 8B (018C versus 018B). Both C/E profiles reproduce it. In twelve
stack-signature controls (models, speeds and one/two/three NOPs), only the four
two-NOP cases disagree; both neighboring phase controls agree. This uses a
normal HRAM stack, not FF55/LCDC stack aliases. It therefore does not resolve
or reclassify the eight existing IO-stack arbitration differences.

#### Hardware evidence and limits of the HALT conclusion

The public hardware-test source checks remain separate from emulator agreement:

- [Mooneye TIMA reload](https://github.com/Gekkio/mooneye-test-suite/blob/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/timer/tima_reload.s)
  tests the four-T-cycle zero/reload interval. It does not inspect a HALT
  arriving at that reload boundary.
- [Mooneye IME-off HALT timing](https://github.com/Gekkio/mooneye-test-suite/blob/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/halt_ime0_nointr_timing.s)
  uses VBlank and checks resumed timing; it does not determine this timer/HALT
  entry collision's operand reuse.
- [Mooneye IME-on HALT timing](https://github.com/Gekkio/mooneye-test-suite/blob/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/halt_ime1_timing.s)
  verifies interrupt service before the post-HALT instruction but does not
  inspect the pushed PC for this adjacent reload phase.
- [Pan Docs](https://github.com/gbdev/pandocs/blob/master/src/halt.md) describes pending IE/IF and the HALT bug, but that general rule
  alone does not qualify the exact within-machine-cycle recognition boundary.

Fresh runs of ten available Mooneye reload/write-lock/DIV/HALT/interrupt cases
pass on both cores for C/E, with repeat checks: **20/20 per core**. Their ROM
hashes are recorded in `mooneye/report.json`; these are the local public binary
corpus, not falsely claimed to match the source-built pinned fixture hashes.
The three published Gambatte pending-IF/EI/HALT controls also return 3F, F1 and
0A in both cores, on C/E: **6/6 per core**. Their `cgb04c` expectations qualify
CGB-C; the CGB-E runs are model controls. These checks establish ordinary
behavior around the issue but do not decide between the two reduced outputs.

The owned ROM continues after the observer's LD B,B marker into a tiny readout
postamble: eight cells display C000, MSB left, black=1/white=0. This permits a
physical CGB-C/E check without reading an emulator framebuffer or attaching a
CPU debugger. In stack mode it displays the low return-PC byte. The postamble
is verified against its recorded software result, not treated as a hardware
oracle. No physical CGB execution result is available in this environment.

Example owned-ROM reproduction (choose new output files; existing files are
never overwritten):

```sh
python3 scripts/cgb_tima_halt_boundary_probe.py \
  --output /tmp/gbb-tima-halt-p2.gbc --padding 2
python3 scripts/cgb_tima_halt_boundary_probe.py \
  --output /tmp/gbb-tima-halt-stack-p2.gbc --padding 2 \
  --ime --stack-signature
# Add --double-speed; use --padding 1 and --padding 3 as adjacent controls.
python3 build-cgb-halt-reload-review/run-current-inactive.py
python3 build-cgb-halt-reload-review/run-minimal.py
python3 build-cgb-halt-reload-review/run-stack-signature.py
```

Isolated frontend sources, compiler logs, normalized traces, repeat/plain
receipts and adapter hashes are retained under
`build-cgb-halt-reload-review/`. Our CPU/memory hooks are built from checkpoint
source copies, never installed into production. Reference observers use only
headers/APIs and already-built pinned objects; no reference implementation is
read or copied. The generator and this follow-up documentation remain
uncommitted. No general interrupt, HALT, timer, DMA, rendering, audio or
speed-switch timing behavior is changed after the HDMA checkpoint.

#### Follow-up classification, validation and remaining work

The full new **144-case reduced research sweep** covers C/E, both speeds,
IME off/on, IE masks 0/2/4/6, one/two/three NOPs, LCD off, LCD on without DMA
and LCD on with pending DMA. Each case has observed/repeated/plain guards and
an unsplit-current-core comparison. `minimal-matrix/report-reviewed.json`
classifies outcomes without promoting uncompleted captures into passed results:

| New research outcome | Cases | Meaning |
| --- | --- | --- |
| Both complete, equal three-byte vectors | 40 | Reference agreement only |
| Both complete, different vectors | 24 | Unqualified reference differences |
| Both remain halted with timer masked | 48 | Bounded IE-mask controls; no completed result |
| Both remain halted at the bound with timer enabled | 16 | No completed result; not counted as passing instruction vectors |
| Different completion/HALT outcomes at the bound | 16 | IME-on middle-phase control-flow differences |

Thus 64 pairs complete, and **40/64** result vectors agree. The raw report's
104/144 equality count includes bounded endpoint agreements; it is **not** a
104/144 hardware-pass claim. The reviewed classification preserves the original
driver outcome field for audit and separates the two kinds of observation.
No process timeout or +512 emulated observation bound is increased.

Of the 24 completed differences, sixteen are middle-phase operand-reuse cases
(the LCD/IE companion controls repeat the same question). Eight additional
pending-DMA differences are kept separate: normal-speed IME-off phase three
observes a later TIMA read; normal/double-speed IME-on phase one and double-speed
IME-off phase one differ in FF55. All eight reproduce **byte-identically at
`78d19df`**, using the identical owned ROM, model, boot and result marker;
`pending-boundary-before.json` records this comparison. For example, normal
IME-off phase three starts GBB's byte-engine phase at +264, observes TIMA at
+336=06, while the reference reads TIMA at +264=03 and first reports a source
read at +276. These are later first-HBlank/DMA scheduling observations, not
proof of a defect in the new wake grant. Their hardware correctness is
unsettled and they are not merged into the inactive HALT recognition hypothesis.

The four reduced operand signatures and four middle-phase return-PC signatures
also reproduce against the frozen pre-correction core (`minimal-before.json`).
No newly introduced production regression is demonstrated. The original
expanded 132/144 selection and its twelve disagreements remain unchanged;
these new inputs are an additional research selection, not replacements for
those assertions or for any hardware fixture.

All twelve stack-signature controls retain same-core observed/repeated/plain
identity, and their observed state also agrees with a separately linked
unmodified checkpoint core. Eight reduced operand/stack witnesses pass under
ASan/UBSan with native-state equality and no findings. The readout postamble
shows the recorded software byte in **24/24** completed display controls
(models, speeds, phases, operand/stack modes). These are checks of the witness,
not physical hardware evidence. The complete focused sanitizer selection is
still **17/17**, with LeakSanitizer disabled as documented above.

| Established regression selection | Incoming HDMA/v48 implementation | Revalidated checkpoint / after research |
| --- | --- | --- |
| Focused contracts | 67/67 | 67/67 |
| Native timer/HALT cases | 128/128 | 128/128 |
| Native eligibility/replay controls | 72/72 | 72/72, plus 12 invalid-context rejection controls |
| Original / expanded reference research | 96/96, 132/144 | 96/96, 132/144 |
| Published HDMA/HALT bytes | 56/73 per model | 56/73 per model; original 44/73 remains the pre-correction comparison |
| Mealybug HALT/HDMA / separate timing | 40/40, 41/48 | unchanged on C/E |
| Live HDMA / GDMA | 16/16, 6/6 | unchanged |
| LY153 / LYC | 288/288, 24/24 | unchanged |
| Gambatte original / VBlank | 53/63, 20/22 | unchanged |
| AGE original / expanded | 2/8, 5/18 | unchanged |
| CGB Acid2 | pixel-exact | pixel-exact distributed PNG |
| Commercial reference captures | 13/14 exact | 13/14 against pinned SameBoy captures; all 42 GBB images unchanged |
| Genuine v46 / v47 snapshots | 16 + 4 | payload/default/replay checks pass |
| Focused ASan/UBSan contracts | 17/17 | 17/17; eight additional sanitized witnesses also clean |
| Broad selected suite | 308 pass, 3 skip, 7 historical failures | same 318 outcomes; no new failure |

The seven SGB/audio failure names remain the historical list above; their
implementation and expectations are untouched. All three network skips remain
visible. The broad command excludes `private|sgb-firmware-extended|performance`
labels as in the established checkpoint selection; this is not a claim that
every long firmware matrix was rerun. Raw CTest exit 8 is preserved. No new
hardware test is reported as fixed by this follow-up, and no existing hardware
failure is suppressed. No production source changes occur after the two local
checkpoint commits, so the completed checkpoint suite remains applicable;
only owned witnesses, observation tooling and documentation follow them.

Final uncommitted inventory: the original `docs/accuracy.md` prefix and four
phase-helper/adapter/test modifications, the original three-switch and
pixel-output scripts, plus the new `scripts/cgb_tima_halt_boundary_probe.py`.
The index is empty. Generated ROMs, trace hooks, reference objects, screenshots
and snapshot receipts remain in ignored evidence directories. Approved private
baselines, NAS/deployment/release infrastructure and all remote refs are
untouched.

Recommended next evidence: run the one/two/three-NOP operand and stack-signature
ROMs on identified physical CGB-C and CGB-E units, at both speeds. Record the
first output byte (or both stack bytes through a hardware harness) alongside
ROM hashes and unit revisions. A physical result at the middle phase can
qualify whether IF recognition precedes HALT retirement or whether HALT has
already retired and resumes normally. Only then add a hardware-derived
expectation and consider a minimal CPU correction. The existing AGE
three-switch, Bionic scanout-frontier and IO-stack arbitration questions remain
separate. No timing constant is tuned to SameBoy.

Twelve unique hardware-ready operand/stack ROMs (three phases at each speed)
are generated through the actual CLI in `build-cgb-halt-reload-review/hardware-ready/`.
Their manifest pins every ROM and the witness source by SHA256, identifies
CGB-C/E applicability, and leaves the physical result explicitly unknown.
The final audit is `build-cgb-halt-reload-review/final-review-audit.json`.
The seven historical broad-suite assertion messages, including their PCM
hashes, are also identical to the incoming checkpoint receipt.

### Bootable, photographable HALT/TIMA hardware suite V2 (2026-10-20)

This section corrects the previous “hardware-ready” claim. The old twelve
`build-cgb-halt-reload-review/hardware-ready/` ROMs are **not physically bootable**:
all 48 logo bytes at 0104–0133 are zero. Correct header/global checksums, a
32-KiB size, C0 flag, ROM-only mapper and JP 0150 do not compensate for that.
The source inherited `cgb_frame_anchor_probe.probe_rom()`'s deliberately
emulator-only empty-logo header. Earlier replacement-boot/readout checks did
not authenticate the logo. That validation gap, rather than a flash-cartridge
failure or evidence about HALT recognition, explains the startup failure.
The old files are retained untouched as evidence, not redistributed as working
hardware tests. Their hashes are recorded in the original-code fixture.

#### Generator, structural validation and preservation

`scripts/gb_hardware_rom.py` now provides an explicit canonical hardware header:
JP 0150/NOP at 0100, the standard 48-byte interoperability logo already used by
this project's cartridge implementation/tests, a short variant title and GBB2
manufacturer tag, CGB-only C0, ROM-only 00, size 00 (32 KiB), no SRAM/SGB, and
recomputed header and global checksums. No proprietary boot code is introduced.
The standard is documented in [Pan Docs' cartridge header specification](https://gbdev.io/pandocs/The_Cartridge_Header.html).
CGB boot authentication tests only part of the logo; our structural validator
requires **all 48 correct bytes** and additionally checks the global checksum.
Those are deliberately different checks.

Every single-ROM generation and every member of the suite is validated before
it can be reported as successful. Validation checks the complete header
metadata, the executable DI/LD SP entry, exact measured code, interrupt vectors,
completion marker and jump, renderer, font, map and DMA probe data. Recomputing
checksums after corrupting these fields cannot evade validation. Suite readback
requires exactly the twelve variant names, checks every ROM against its options
and manifest SHA-256, and rejects extra/missing files or a bad SHA256SUMS list.
The artifact directory contains only owned test ROMs, manifest, checksum list
and hardware instructions; no firmware or commercial ROM is included.

The new `gameboy_cgb_hardware_rom_contract` exercises all twelve headers and
original instruction/PC fixtures, hundreds of malformed-image checks (including
all-zero logos with valid checksums), size/checksum/entry/code overwrites, suite
readback/tampering, and cold replacement boot plus all displayed pixels on both
revision profiles. Installed RGBDS `rgbfix` 1.0.1 independently fixes/verifies all
twelve temporary copies with `-v`; none changes a byte.
`tests/fixtures/cgb-halt-tima-measurements.json` was captured **before editing**
the incoming generator. It pins owned instruction bytes, ISR bytes, marker PCs
and old ROM hashes, not hardware result expectations.

The timing-sensitive prefix at 0150 through its LD B,B marker is byte-for-byte
unchanged for all twelve variants. Stack ISR bytes and addresses are unchanged.
Only the header and code/data **after** measurement change: marker+1 now jumps
to the owned result renderer at 3000; font/map are at 4000/4400. Destination and
version metadata, title, checksums, and the postamble change as documented.
No graphics initialization, extra interrupt enable, or additional timing work
is inserted into the measured prefix. Its existing SP, LCD/APU/timer/IE/IF,
HRAM FFF0=A6, result-WRAM, KEY1/STOP (fast variants) and DIV/TMA/TIMA setup is
preserved. The hardware workflow requires normal-speed entry from a cold CGB
boot; cartridge launchers that bypass/reset hardware differently are recorded
separately, and displayed KEY1 exposes the resulting CPU speed.

Fresh bounded comparisons of original versus repaired ROMs give **48/48 exact
same-core observations** (12 variants x C/E x GBB/SameBoy): full normalized
traces, observed CPU/bus/interrupt/timer fields, cycle counters, completion and
result vectors agree. ROM-dependent save-state hashes are intentionally not
claimed identical. Full-boot result vectors additionally agree with these
owned-boot vectors in **48/48** comparisons. The code fixture provides an
independent byte/PC guard against changing the witness to obtain a result.

| Middle-phase event (DIV instruction epoch, normalized half-dot ticks) | Normal | Double |
| --- | --- | --- |
| TIMA overflow (both cores) | +144 | +72 |
| Timer IF visibility (both cores) | +152 | +76 |

The middle-phase operand still reads FF55/FF in GBB versus FFF0/A6 in SameBoy.
The normal-speed middle stack return PC remains 0185 versus 0184, and the double
stack middle remains 018C versus 018B. These are **unqualified emulator
observations**, not physical expectations or reasons to change CPU timing.

#### Post-measurement screen and full-boot checks

The old eight-cell readout is replaced by an independently drawn 5x7 font and a
stable black-on-white screen: `GBB HALT TIMA V2`, speed/operand-or-stack/phase,
`MEASUREMENT DONE`, and `OBSERVATION ONLY`. Operand variants display VALUE,
stored IF/TIMA, an explicitly **inferred** FF55/FFF0/UNKNOWN address, FF55 sampled
after measurement, and KEY1. Stack variants display the complete four-digit
return PC and raw high/low bytes, plus KEY1. The FFF0 inference relies on its
known A6 sentinel; this is not an electrical bus recording. No PASS/FAIL label
or SameBoy-derived hardware oracle is used.

After results have been stored, the renderer disables the timer and interrupts,
resets SP, conditionally cancels active HDMA, waits for VBlank before disabling
an enabled LCD, initializes both VRAM banks/attributes, loads its owned font/map
and palette, draws stored values, re-enables LCD, and only then writes its
three-byte presentation-ready marker. Conditional FF55 cancellation avoids
starting a GDMA by writing zero when DMA was inactive, strictly after the
measurement. The test checks two completed display frames and every RGB pixel
against the expected glyphs and captured numeric bytes, not only a WRAM flag.
A stalled boot or incomplete measurement never counts as a successful screen.

Private local 2,304-byte firmware inputs were available (not embedded,
disassembled, copied into artifacts, or saved in emulator states):

* C profile input `cgb_boot.bin`, SHA-256
  `b4f2e416a35eef52cba161b159c7c8523a92594facb924b3ede0d722867c50c7`.
* E profile input `cgbE_boot.bin`, SHA-256
  `c56299bedd56debdbf36442238636bf5887a65c5173b33995682052353804da9`.

These names/hashes identify validation inputs, not a newly verified provenance
of a physical CPU dump. Both observers start at PC0000; neither overrides PC
to 0100 or 0150. Separate receipts record boot unmap/PC0100 handoff, program
entry, stored measurement, and complete result presentation. SameBoy 1.0.3
(`208ba4afabffab9edde416f2dbb8ae459e34adb8`, ABI 15) loads the full boot directly
through its public API. The owned observer uses only public headers/APIs and
already-built reference objects; no implementation code is copied.

**GBB limitation:** its production loader accepts only a 256-byte boot image.
For the full private CGB boot check, `cgb_full_boot_build.py` generates a copy of
our memory-bus source with a test-only 0200–08FF boot overlay while boot remains
mapped, linked in an isolated adapter against the unmodified core. The first
256 bytes use the existing boot interface; 0100–01FF remains cartridge ROM;
guest FF50 unmaps both regions. This is explicitly an **isolated full-boot
validation build**, not a claim that stock GBB can load a 2,304-byte image.
The ordinary headless contract separately tests stock GBB's bundled replacement
boot from PC0. No production mapping, scheduler, state format or public API is
changed. The adapter never serializes firmware in a save state.

Results: **24/24** full private-boot, measurement, text and pixel checks per core
(12 variants x C/E); **24/24** additional stock GBB replacement-boot cases.
Full-boot negative controls independently reject an all-zero logo with repaired
checksums and a bad header checksum on both profiles in both cores: **8/8**
stop before cartridge handoff, measurement or presentation. The new reusable
`--negative-controls` driver reproduces this fail-closed boot check.
No physical Game Boy Color was available: physical execution is **not claimed**.

| Variant | GBB C/E stored result | SameBoy C/E stored result | Header / full boots / screen |
| --- | --- | --- | --- |
| normal-operand-p1 | `FF / E4 / 03` | `FF / E4 / 03` | valid / completed / exact text pixels |
| normal-operand-p2 | `FF / E4 / 03` | `A6 / E4 / 03` | valid / completed / exact text pixels |
| normal-operand-p3 | `A6 / E4 / 03` | `A6 / E4 / 03` | valid / completed / exact text pixels |
| normal-stack-p1 | `0184` | `0184` | valid / completed / exact text pixels |
| normal-stack-p2 | `0185` | `0184` | valid / completed / exact text pixels |
| normal-stack-p3 | `0185` | `0185` | valid / completed / exact text pixels |
| double-operand-p1 | `FF / E4 / 03` | `FF / E4 / 03` | valid / completed / exact text pixels |
| double-operand-p2 | `FF / E4 / 03` | `A6 / E4 / 03` | valid / completed / exact text pixels |
| double-operand-p3 | `A6 / E4 / 03` | `A6 / E4 / 03` | valid / completed / exact text pixels |
| double-stack-p1 | `018B` | `018B` | valid / completed / exact text pixels |
| double-stack-p2 | `018C` | `018B` | valid / completed / exact text pixels |
| double-stack-p3 | `018C` | `018C` | valid / completed / exact text pixels |

Operand triples are VALUE / IF / TIMA. Stack columns are full return PC. Tables
record software evidence, not expected hardware values. The metadata templates'
00/0000 placeholders likewise are not numerical expectations.

#### Reproduction, artifacts and regression results

Fresh suite (old invalid files remain untouched):
`build-cgb-hardware-header-review/hardware-suite-v2/`.
Its `manifest.json` includes all twelve filenames/variants, CGB requirements,
32768-byte sizes, full SHA-256 values, individual structural check results,
display templates and interpretation. `SHA256SUMS` provides the copy-time
integrity list; `hardware-testing.md` accompanies the files.
The maintained instructions are [CGB HALT/TIMA hardware testing](cgb-halt-tima-hardware.md),
including launch/boot limitations, DONE versus startup failure, photographable
values, repeat testing, CPU-package revision identification, which.gb caveats,
and a table for submitting CGB-C/E/unknown-revision observations. Shell color
and motherboard code alone are not accepted as C/E identification.

```sh
python3 scripts/cgb_tima_halt_boundary_probe.py --suite-output NEW_HARDWARE_DIRECTORY
python3 scripts/cgb_tima_halt_boundary_probe.py --validate-suite NEW_HARDWARE_DIRECTORY
cmake -S . -B build-cgb-followup-evidence/build -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build-cgb-followup-evidence/build --target gameboy_cgb_hardware_boot -j 2
ctest --test-dir build-cgb-followup-evidence/build -R '^gameboy_cgb_hardware_rom_contract$' --output-on-failure
python3 scripts/cgb_full_boot_build.py --core-build build-cgb-followup-evidence/build --output-dir NEW_OVERLAY_DIRECTORY
python3 scripts/cgb_hardware_boot_check.py --adapter NEW_OVERLAY_DIRECTORY/gbb_cgb_full_boot \
  --suite NEW_HARDWARE_DIRECTORY --output NEW_GBB_REPORT_DIRECTORY \
  --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin --negative-controls
# Against locally built pinned SameBoy Core objects:
cc -std=c11 -D_GNU_SOURCE -DGB_INTERNAL -O2 -I/tmp/gbb-release-sameboy \
  scripts/sameboy_cgb_hardware_boot.c /tmp/gbb-timer-reference-objects/Core/*.c.o \
  -lm -lpthread -o NEW_SAMEBOY_ADAPTER
python3 scripts/cgb_hardware_boot_check.py --core sameboy --adapter ./NEW_SAMEBOY_ADAPTER \
  --suite NEW_HARDWARE_DIRECTORY --output NEW_SAMEBOY_REPORT_DIRECTORY \
  --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin --negative-controls
```

Local evidence is under `build-cgb-hardware-header-review/`: `gbb-final/`,
`sameboy-final/`, their per-case JSON/PPM/stderr and negative-control reports;
`measurement-equivalence.json` and full before/after traces;
`boot-environment-equivalence.json`; original files/diff/hash inventory and
preservation audit; native and sanitizer logs. The retained reproduction driver
`compare-measurements.py` compares original/repaired inputs using the existing
owned-boot bounded observers; it does not load or serialize private firmware.

| Validation | Result in this task |
| --- | --- |
| Whole hardware suite and independent RGBDS check | 12/12 valid, unchanged by rgbfix |
| Existing focused native contracts | 67/67 passed (138.80 s) |
| New hardware-ROM contract | 4 Python tests passed; includes 24 cold boots and pixel screens |
| Exact original instruction / ISR / PC fixtures | 12/12 |
| Same-core old/new bounded event/result comparisons | 48/48 identical |
| Owned-boot versus full-boot measurement vectors | 48/48 identical |
| Full private-boot checks, GBB isolated / SameBoy native | 24/24 + 24/24 |
| Invalid logo/header boot controls | 8/8 rejected before cartridge handoff |
| Existing selected ASan/UBSan contracts | 17/17 passed (903.89 s), raw log has no findings |
| New ROM/display tests against sanitized core | 4/4 passed (58.00 s), 24 boot/screens, no findings |
| Python compile, C/C++ observer builds | passed |
| Physical hardware execution | unavailable; explicitly pending |

The 67 existing contracts include timer/HALT (128 combinations), CPU interrupt
and accounting, HBlank eligibility/replay, GDMA/HDMA, save-state v48 and legacy
compatibility, and CGB/PPU/LYC/STAT/VBlank timing coverage. Their exact CTest
selection is recoverable from `focused.log`. The sanitizer selection contains
17 relevant contracts, including timer/HALT, DMA state, HDMA eligibility,
save-state and CGB speed switching; LeakSanitizer is disabled in this environment
as previously documented. The new standalone sanitized display run also uses
`UBSAN_OPTIONS=halt_on_error=1`. No timeouts or expectations are relaxed.
The broader 308-pass/3-network-skip/7-historical-SGB-audio-failure selection is
**the previous checkpoint result, not rerun here**. No SGB/audio code, expected
PCM values or historical-failure classification is changed. Gambatte/AGE,
commercial baselines and unresolved timing/rendering hypotheses are not revised
by a ROM-header/presentation repair. Production `src/` and `include/` have no
changes from HEAD.

Incoming work was archived before edits. Six pre-existing phase/research helper
files remain byte-identical, and this document retains its complete incoming
prefix. Only the target TIMA ROM generator, appended investigation notes,
headless test registration, new owned header/display/boot-validation tools,
regressions and physical instructions change. Generated ROMs and private boot
inputs are excluded from source changes. The index remains empty: nothing is
committed, pushed, published, tagged, or released; private baselines and NAS/CI
infrastructure remain untouched.

Next step: run the validated V2 twelve-ROM set on identified physical CGB-C and
CGB-E hardware, record full screens/ROM hashes/launcher details, and qualify the
middle-phase operand and return-PC observations before considering any HALT or
TIMA production correction. The boot repair itself supplies no hardware oracle.

### Physical V2 HALT/TIMA observations and recognition-phase correction (2026-10-20)

The user reports that all twelve V2 ROMs completed on one physical Nintendo
Game Boy Color and that the result screens were photographed. The transcribed
values are preserved independently in
`tests/fixtures/hardware/cgb-halt-tima-v2-unknown-revision.json`. **The CPU
revision is unknown.** CGB-C/E labels below identify emulator configurations,
not two physically tested console revisions. The original photographs were
not attached or available by local path when these results were recorded;
no photograph is claimed to have been inspected or archived. Photo paths,
cartridge model/firmware, measurement date, repeats and cold/menu launch details
were requested and remain unknown until supplied. Preserve originals and add
hash/provenance receipts separately instead of rewriting this transcription.
The fixture's original digest is pinned by the physical contract; numerical
changes require a documented transcription correction, not emulator output.

#### Physical observations and exact binary identity

All twelve local images are the unchanged hardware-tested V2 suite in
`build-cgb-hardware-header-review/hardware-suite-v2/`. The full manifest and
SHA256SUMS were revalidated. No ROM or physical expectation was regenerated
from SameBoy. Tests can construct the owned ROM bytes only when their complete
SHA-256 equals this exact physical-suite identity. The physical-to-local-file
linkage is the user's report of using this suite; an independent flash-storage
hash receipt has not been provided. The old generation manifest's
`physical_hardware_tested=false` records its pre-measurement generation context
and is deliberately not retroactively edited.

Every screen reported `MEASUREMENT DONE`; all stack screens also reported
`CAPTURED FIRST IRQ`. Normal KEY1 was 7E, double KEY1 FE. Operand IF/TIMA were
E4/03 in every phase. Values below are **user-transcribed physical observations**.
FF55/FFF0 are **inferences** from VALUE and the known HRAM A6 sentinel; no external
bus analyzer captured the physical read address. Return PC is reconstructed
from the test ISR's stored CPU-pushed bytes, not a pin trace.

| Exact V2 ROM | Physical VALUE / inferred address or return PC (HI LO) | KEY1 | SHA-256 |
| --- | --- | --- | --- |
| normal-operand-p1.gbc | `FF / FF55; IF=E4, TIMA=03` | `7E` | `4bbbc76e74427a4e2eadef56ec6f0cc36de480b02b68ff98a8a79dc7d5b9a1a4` |
| normal-operand-p2.gbc | `A6 / FFF0; IF=E4, TIMA=03` | `7E` | `1af5a1bbc8dcd1b86cd74dde34929bf051f78980492e9cc6587c0b389967a77b` |
| normal-operand-p3.gbc | `A6 / FFF0; IF=E4, TIMA=03` | `7E` | `aab6abb9f11e740cad8f49450a9250fbeec2995f0044341ffacdca490d3e4a44` |
| normal-stack-p1.gbc | `0184 (01 84)` | `7E` | `176e0580c4b47a04924c07cb866ed3a57fd763597338c436e9df6f80562ffb54` |
| normal-stack-p2.gbc | `0184 (01 84)` | `7E` | `7542f01a0c254e3663f412aeff01abe07bc6683538004a6cb3d274e5efa8c0dd` |
| normal-stack-p3.gbc | `0185 (01 85)` | `7E` | `52cb6149034ab4f995c43d14288023da072c144aa68a7df10c9c3b9598546757` |
| double-operand-p1.gbc | `FF / FF55; IF=E4, TIMA=03` | `FE` | `8d5997af54bb6334e8581c632d08b1e10a03552eb5d2a9ae28032a1ec1143704` |
| double-operand-p2.gbc | `A6 / FFF0; IF=E4, TIMA=03` | `FE` | `291e962ed5d1effcdb7ba6f11654f0b9c233ad1d1872abcb7d9899e82d97de5e` |
| double-operand-p3.gbc | `A6 / FFF0; IF=E4, TIMA=03` | `FE` | `cfc5f31c55dbc706474140ec83c0430c02fbeaa93627cdf000d83e912339b36b` |
| double-stack-p1.gbc | `018B (01 8B)` | `FE` | `15c1d8d2b6b6e63593b6b7e2b15ff2f25b41cd98568509bbd09d64b3bc23f8e7` |
| double-stack-p2.gbc | `018B (01 8B)` | `FE` | `3956acdff246eb61a04d78949fb3196d52a0011168cc2bd77cb3d10e3ab2f4b6` |
| double-stack-p3.gbc | `018C (01 8C)` | `FE` | `87aecbd5a8e087f9ee153edf76eccf523a96c682e7c6fb3546321451e6b4b41f` |

#### Repeated cold-boot comparison

Both cores execute the actual V2 files from PC0000 with the same private CGB
boot-image inputs and model settings as the header review. Each report checks
FF50 unmapping/PC0100 handoff, entry0150, stored measurement, completion marker,
two finished result frames, all displayed text and every screen pixel. GBB uses
the explicitly isolated full-CGB-boot mapping adapter described in the previous
section; stock GBB still has its 256-byte loader limitation. SameBoy 1.0.3
(`208ba4afabffab9edde416f2dbb8ae459e34adb8`, ABI15) loads the full images directly.
No PC0100/0150 shortcut is used for these runs. Private boot bytes are never
copied into artifacts or serialized as states. The boot input hashes remain
`b4f2e416a35eef52cba161b159c7c8523a92594facb924b3ede0d722867c50c7`
and `c56299bedd56debdbf36442238636bf5887a65c5173b33995682052353804da9`.

Each value in the following table is identical on the separately tested C/E
emulator profiles. Operand triples are VALUE/IF/TIMA, stack values full return
PC. Agreement means agreement with this one unit's transcription, not separate
physical qualification of both revisions.

| Variant | Physical | GBB before | GBB corrected | SameBoy | Agreement before / after / SameBoy |
| --- | --- | --- | --- | --- | --- |
| normal-operand-p1 | `FF/E4/03` | `FF/E4/03` | `FF/E4/03` | `FF/E4/03` | yes / yes / yes |
| normal-operand-p2 | `A6/E4/03` | `FF/E4/03` | `A6/E4/03` | `A6/E4/03` | no / yes / yes |
| normal-operand-p3 | `A6/E4/03` | `A6/E4/03` | `A6/E4/03` | `A6/E4/03` | yes / yes / yes |
| normal-stack-p1 | `0184` | `0184` | `0184` | `0184` | yes / yes / yes |
| normal-stack-p2 | `0184` | `0185` | `0184` | `0184` | no / yes / yes |
| normal-stack-p3 | `0185` | `0185` | `0185` | `0185` | yes / yes / yes |
| double-operand-p1 | `FF/E4/03` | `FF/E4/03` | `FF/E4/03` | `FF/E4/03` | yes / yes / yes |
| double-operand-p2 | `A6/E4/03` | `FF/E4/03` | `A6/E4/03` | `A6/E4/03` | no / yes / yes |
| double-operand-p3 | `A6/E4/03` | `A6/E4/03` | `A6/E4/03` | `A6/E4/03` | yes / yes / yes |
| double-stack-p1 | `018B` | `018B` | `018B` | `018B` | yes / yes / yes |
| double-stack-p2 | `018B` | `018C` | `018B` | `018B` | no / yes / yes |
| double-stack-p3 | `018C` | `018C` | `018C` | `018C` | yes / yes / yes |

GBB improves from 8/12 to 12/12 unique physical variants, or 16/24 to 24/24
profile runs. SameBoy is 12/12 (24/24 profiles). The hardware result, rather
than SameBoy agreement, now supplies the expected values in the contract.
The new comparison utility refuses wrong hashes, incomplete boot stages,
missing/duplicated variants or model identities and never writes the dataset.
Confidence is bounded by the reported physical transcription, missing original
photographs, unidentified unit and absent physical bus timing.

#### Both phase signatures locate the HALT retirement boundary

An extra NOP moves HALT itself by **one byte**. Interpret return PC relative to
that opcode before treating the two raw tables as distinct timing boundaries:

| Speed / phase | Stack ROM HALT PC | Physical return PC | Return minus HALT | Operand VALUE |
| --- | --- | --- | --- | --- |
| Normal P1 | 0183 | 0184 | +1 | FF |
| Normal P2 | 0184 | 0184 | 0 | A6 |
| Normal P3 | 0185 | 0185 | 0 | A6 |
| Double P1 | 018A | 018B | +1 | FF |
| Double P2 | 018B | 018B | 0 | A6 |
| Double P3 | 018C | 018C | 0 | A6 |

The raw PC changes between P2/P3 because HALT moved. **Both semantic signatures
mark the P1/P2 retirement transition**: a fully entered HALT resumes normally
(P1), while a request caught during recognition retains HALT as the interrupt
return address (IME=1) or suppresses the successor opcode's PC increment
(IME=0). This relationship is checked independently against the pinned ROM code
and original physical records. The model is a general native-CGB transition,
not a table of ROM-specific outcomes; DMG/compatibility behavior is unchanged.
The unknown unit and two reference profiles support this correction, but they
do not establish a complete CGB0/C/E/AGB silicon-revision survey. Additional
identified hardware remains necessary for revision-specific qualification.

The following are **emulated normalized half-dot coordinates**, not physically
measured electrical edges. The epoch is the accepted DIV-reset instruction;
normal-speed T-cycles span two ticks and double-speed T-cycles one.

```text
Normal ticks:           136         144         152
Timer:                   FF --------> 00 --------> IF=E4
                                      overflow    reload/request
P1 HALT opcode read:      H ---------- recognition: no IF ---> sleep, then wake
P2 HALT opcode read:                   H ---------- recognition: IF pending
P3 HALT opcode read:                               H (IF already pending)

Double ticks:            68          72          76
Timer:                   FF --------> 00 --------> IF=E4
P1 / P2 / P3:            H           H           H
Recognition result:     +1 PC       held PC     held PC   (stack signature)
Operand selection:      FF55        FFF0        FFF0      (inferred physically)
```

#### First divergent CPU operation and minimal correction

Fresh exact-V2 bounded traces repeat the previous timer agreement: overflow
+144 and IF visible +152 normal, +72/+76 double. The first faulty model decision
is **+152/+76 P2 HALT recognition**. GBB had already declared HALT retired at
its opcode read (+144/+72), so the subsequent request took the ordinary wake
path. That path advanced PC through the successor opcode and, with IME=1,
pushed the successor rather than HALT. These effects disagree with the physical
operand and stack signatures. The timer reload, DIV, IF and speed constants
are not responsible and are not moved.

The corrected CPU retains a `halt_entry_pending_` phase for the first native
CGB recognition/fetch cycle. It keeps DMA HALT gating active during that cycle.
If IE&IF remains clear, the speculative read is discarded, PC is unchanged,
and subsequent sleep/wake uses the existing path. If a request is pending:

* IME=0 executes the fetched successor without its PC increment, so LDH's
  immediate repeats F0 and selects FFF0/A6.
* IME=1 discards the successor fetch, preserves its elapsed clocks, and dispatches
  with the HALT address on the stack. This step may return 24 T-cycles (the four
  recognition clocks plus ordinary 20-cycle dispatch); elapsed clocks are not
  duplicated or hidden. A request already caught by the existing prefetched
  interrupt path retains that path.

No timer-specific condition, ROM ID, expected byte, arbitrary timing constant,
PPU offset, DMA scheduling change or reference-emulator implementation is used.
The isolated pre-production CPU experiment already matched 24/24 full-boot
profile observations and preserved the HDMA selection before this transition
was installed in production. The failing physical contract was run against
unchanged `deb7069`: exactly eight profile assertions fail (the four P2 variants
on both profiles). The same pinned contract passes after correction.

| Normal P2 operation | GBB before | Corrected GBB / reference behavior |
| --- | --- | --- |
| HALT opcode read, IME=0 | +144: ROM0182=76 | +144: ROM0182=76 |
| First recognition boundary | +152: ordinary retired-HALT wake | +152: look-ahead ROM0183=F0, resolve pending request |
| +160 read | ROM0183=F0 as advancing opcode | ROM0183=F0 as repeated immediate |
| First unambiguously different read-address callback | +168 ROM0184=55 | +168 HRAMFFF0=A6 |
| Data read from FF55 | +176: FF | absent from the LDH measurement |
| Result write | +192: C000=FF | +192: C000=A6 |
| IME=1 interrupt recognition / return PC | +152: 0185 | +152: 0184 |
| High stack write | +176: FFFD=01 | +176: FFFD=01 |
| Low stack write | +184: FFFC=85 | +184: FFFC=84 |

The interrupt rows use the separate stack ROM, whose HALT is at0184; operand
rows use the operand ROM, whose HALT is at0182. Double-speed coordinates halve
these values. The first omitted/look-ahead read is a **model observation**;
reference duplicate callbacks at one tick are not proof of physical pin cycles.
The physical screens establish the selected value and pushed PC, not these
absolute timestamps. The correction explains both outcomes while leaving the
stored IF/TIMA and result-store alignment intact.

The read-only rich observer records PC, SP, opcode/operand/stack addresses and
values, IME/IE/IF, timer reload phase, HALT/recognition state, CPU totals and
normalized peripheral time. All 24 corrected profile cases have exact
observed/repeated/plain/unmodified-core guards. Diagnostic runs use the labeled
owned 256-byte PC0 boot; full authentic-image boot checks are separate. No
firmware state is serialized by those full-boot checks.

#### Save-state v49 and compatibility

The new recognition phase is persistent across CPU-step/save boundaries and
cannot be safely inferred from PC, HALT, current IF or the last step's clocks:
an initial recognition cycle and a later four-clock sleep poll can share these
fields but require different continuation. v49 appends **one CPU boolean after
the existing v48 DMA-history boolean**, preserving all preceding field offsets.
Fresh HALT snapshots retain it; stable HALT, HALT-bug, IRQ entry, ordinary
running, reset and speed suspension clear it as appropriate. Invalid booleans
or pending recognition on non-native/non-halted/STOP/HALT-bug/speed-suspension
states reject transactionally. No DMA/PPU/timer state encoding changes.

Versions 1–48 remain loadable. Missing CPU recognition phase defaults explicitly
to **already-entered HALT**, preserving historical continuation. v48 retains
its HDMA grant exactly; v44–47 retain the prior conservative DMA-history default.
An old snapshot captured immediately after HALT cannot encode the new phase,
so exact replay as a freshly saved v49 first-recognition state is **not claimed**.
A deterministic test demonstrates that limitation: a native pending-entry P2
continues to A6 while the corresponding legacy already-entered control gives
FF. Native v49 replay and legacy-default replay are tested separately.

Eight **genuine v48 snapshots**, emitted by the preserved incoming core before
any production edits, cover HALT entry and subsequent wake/dispatch states.
Each loads with its complete old payload unchanged plus the false CPU phase;
two independent continuations agree at every step/state check. Sixteen genuine
v46 snapshots and four genuine v47 snapshots retain their original payloads and
explicit defaults and pass continuation checks. Native phase tests cover both
speeds/models/IME choices, before and after recognition, and malformed-state
rollback. Existing DMA/HALT replay retains v48 and older coverage with explicit
legacy controls rather than silently dropping a live recognition phase.

The first focused run exposed six migration assumptions: snapshot-inspector
version acceptance; splash/STAT tail offsets; fixture-created fresh HALT states
being passed off as legacy stable sleep; and a VBlank fixture that advanced
peripherals for a frame while leaving CPU recognition unclocked. The fixtures
now retire the recognition cycle before those peripheral-only/stable-HALT
setups, explicitly clear missing state in legacy controls, and address the
correct tail bytes. Their behavioral assertions are retained. The graphics
inspector accepts the unchanged PPU layout in v49. All six reruns pass.
Public external-reference fixtures change **only runtime source hashes** after
revalidation; original expected observations, historical hashes and rejected
experiments remain unchanged. Approved private baselines are not modified.

#### Reproduction and evidence

```sh
python3 scripts/cgb_tima_halt_boundary_probe.py --validate-suite build-cgb-hardware-header-review/hardware-suite-v2
python3 tests/cgb_physical_halt_tests.py build-cgb-followup-evidence/build/gbb_cgb_hardware_boot -v
ctest --test-dir build-cgb-followup-evidence/build \
  -R '^gameboy_(cgb_physical_halt|cgb_halt_entry|timer_halt_hdma|hdma_eligibility|dma_cpu_state|save_state)_contract$' \
  --output-on-failure
# Compile the isolated private full-boot observer without modifying production mapping:
python3 scripts/cgb_full_boot_build.py --core-build build-cgb-followup-evidence/build \
  --output-dir NEW_BOOT_OBSERVER_DIRECTORY
python3 scripts/cgb_hardware_boot_check.py --adapter NEW_BOOT_OBSERVER_DIRECTORY/gbb_cgb_full_boot \
  --suite build-cgb-hardware-header-review/hardware-suite-v2 --output NEW_BOOT_REPORT_DIRECTORY \
  --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin
# Compare already recorded full-boot receipts; output must not exist:
python3 scripts/cgb_physical_halt_compare.py --suite build-cgb-hardware-header-review/hardware-suite-v2 \
  --gbb-before build-cgb-physical-halt-review/gbb-before/report.json \
  --gbb-after build-cgb-physical-halt-review/gbb-after/report.json \
  --sameboy build-cgb-physical-halt-review/sameboy/report.json --output NEW_COMPARISON.json
```

The preserved starting diff/files, red/green contract logs, full-boot before/
after/reference reports, read-only trace builders and repeated/plain guards,
8+16+4 genuine legacy snapshot receipts, and all reference/regression commands
are under `build-cgb-physical-halt-review/`. The structured comparison is
`hardware-comparison-with-pc.json`. Full-boot inputs stay private; no reference
implementation code, commercial ROM or firmware is introduced into source.

Regression results are recorded below after the complete audit. No commit,
push, baseline approval, publication, tag, release or private infrastructure
change is part of this investigation.

General context comes from [Pan Docs' HALT description](https://gbdev.io/pandocs/halt.html)
and the public [Mooneye IME=0 timing control](https://github.com/Gekkio/mooneye-test-suite/blob/main/acceptance/halt_ime0_nointr_timing.s)
and [IME=1 control](https://github.com/Gekkio/mooneye-test-suite/blob/main/acceptance/halt_ime1_timing.s).
These describe pending IE/IF, the HALT bug and ordinary wake/dispatch behavior;
they do not independently measure this exact P2 reload edge. The new physical
transcription supplies that edge's architectural outcomes. Fresh runs of ten
available Mooneye HALT/reload/DIV/interrupt cases on C/E remain **20/20 per core**,
with repeated-output guards, and the three published Gambatte pending-IF/EI/HALT
controls remain **6/6**. Public binary hashes are pinned to the local corpus;
they are not misidentified as source-built fixture hashes.

#### Completed regression audit

| Selection | Incoming checkpoint | Corrected / revalidated |
| --- | --- | --- |
| Physical V2 variants (unknown revision) | GBB 8/12; SameBoy 12/12 | GBB 12/12; SameBoy 12/12, separately 24/24 C/E profile runs per core |
| Physical contract red/green | eight P2 profile assertions fail | all 24 profile assertions pass; four evidence/phase/schema/runtime Python checks pass |
| Focused native CTest contracts | 67 existing + prior header contract | **70/70**, final clean run, 153.04 s |
| Native timer/HALT combinations | 128/128 | 128/128, native v49 plus applicable v44–48 replay |
| HDMA eligibility/replay/rejection | 72 + 12 | preserved; new CPU-phase replay/rejection coverage added |
| Original timer/HALT reference selection | 96/96 | 96/96 |
| Expanded reference selection | 132/144 | **136/144**; four inactive repeat controls now agree; all eight other differences are byte-identical |
| Published HDMA/HALT selection | 56/73 per model | 56/73 per model, all 146 result bytes unchanged |
| Mealybug HALT/HDMA | 40/40 per model | 40/40 per model; separate timing control remains 41/48 |
| Live HDMA / GDMA | 16/16 / 6/6 | 16/16 / 6/6 |
| LY153 / LYC-write observations | 288/288 / 24/24 | 288/288 / 24/24 |
| Mooneye reload/HALT/IRQ controls | 20/20 per core | 20/20 per core with repeats |
| Published pending-IF/EI/HALT controls | 6/6 | 6/6 |
| Gambatte original / VBlank | 53/63 / 20/22 | 53/63 / 20/22; original result bytes unchanged |
| AGE original / expanded | 2/8 / 5/18 | 2/8 / 5/18; all 18 statuses and observed-result details unchanged |
| Acid2 | pixel-exact | pixel-exact distributed reference PNG |
| Controlled commercial captures | 13/14 exact against reference | 13/14; all 42 repeated/observed/plain GBB images byte-identical to checkpoint |
| Genuine old snapshots | 16 v46 + 4 v47 | all preserved; **8 genuine v48** snapshots additionally load/default/replay correctly |
| Selected ASan/UBSan contracts | 17/17 | **20/20**, 1223.87 s; no findings in raw log |
| Broad selection | 308 pass, 3 skip, 7 historical failures | 321 cases: **311 pass, 3 skip, 7 historical failures after six fixture retests** |

Newly passing physical cases are normal/double operand-P2 and stack-P2. The four
new reference agreements are `repeat-0-0-0` and `repeat-1-0-0` on each C/E profile;
they remain labeled software-reference comparisons, not four additional
physical measurements. The eight remaining expanded cases involve the existing
IO-stack/DMA/LCD arbitration question and are not silently reclassified.
No unrelated rendering or AGE speed-switch correction is introduced.

The complete broad run's raw result is **305 passes, 13 failures, 3 skips** and
exit **8**, in 1252.22 s. Six of those failures were the v49 diagnostic/fixture
migrations described above. All six passed their explicit rerun, and the final
70-contract run including them is clean. The original broad failure log,
full 321-case raw log and all rerun logs remain archived; the effective
311/3/7 result does not pretend the first raw invocation was green. Three
additional contracts account for the increase from 318 to 321 cases.
The three LAN/TCP checks retain their environment-dependent network skips.
No timeout limit, hardware expectation or gate is relaxed.

All seven remaining historical SGB/audio failures retain both their original
assertion messages and every reported PCM digest:

* `gameboy_sgb_host_local_titles`
* `gameboy_sgb_host_combined_local_titles`
* `gameboy_snes_apu_audio_engine_local_titles`
* `gameboy_sgb_local_native_frame_replay`
* `gameboy_sgb_local_native_ppu_dma_replay`
* `gameboy_sgb_local_native_host_bus_replay`
* `gameboy_sgb_local_native_reference_clock_replay`

No audio implementation or expected result is investigated or altered.
ASan uses `ASAN_OPTIONS=detect_leaks=0` as required by this environment and
`UBSAN_OPTIONS=halt_on_error=1`; the raw log is audited rather than relying
only on CTest process status. Python syntax, headless native and sanitizer
builds, independent reference adapter builds, LF checkout attributes for the
pinned physical JSON, and `git diff --check` pass.

`build-cgb-physical-halt-review/final-audit.json` records every changed-file
hash, preserved incoming-file identity, exact hardware comparison, complete
failure/skip classification and raw PCM-signature equality. The public
external-reference JSON differences are solely current runtime source hashes;
all historical observation values and original source hashes are preserved.
The V2 generator/header/font and all tested ROM bytes are unchanged. Fifteen
of eighteen incoming work files remain byte-identical; this accuracy document
and hardware instructions retain their complete incoming prefixes, and CMake
retains the prior registrations while adding the new contracts. Nothing is
staged or committed. Only CPU recognition/serialization production files
change; timer, PPU, APU and memory-bus/DMA source remain untouched. There is no
private-baseline, NAS, deployment, release or remote-ref operation.

Remaining work: obtain and hash the original photographs; record launch and
cartridge provenance; identify the CPU marking; repeat on independently
identified CGB-C/E units. The existing AGE three-switch, Bionic two-pixel
scanout-frontier, and eight IO-stack reference discrepancies remain separate
investigations. The legacy first-recognition-phase information gap remains
explicitly documented rather than guessed away on v48 load.


### Final HALT/TIMA/v49 audit (2026-10-20)

This audit starts at `deb70697c446d349ba2293295047e48ddd8cc40e` and preserves
all 49 incoming changed/untracked paths in
`build-cgb-halt-final-audit/starting-files.tar.gz`, `starting.diff` and
`inventory.json`. Earlier red runs remain under
`build-cgb-physical-halt-review/`; no historical receipt is overwritten.
Only the validated HALT/TIMA/v49 work and its direct prerequisites are eligible
for local checkpoint commits. Unrelated phase, pixel-output and three-switch
research remains outside the commits.

#### Production review

The faulty path was `Cpu::step()`'s ordinary `halted_` wake and immediate IRQ
branch: the preceding HALT decode had already retired the opcode. A timer
request appearing in the first recognition cycle therefore followed the
already-sleeping path. `execute_instruction()` now resolves that native-CGB
cycle with a non-advancing read, before ordinary resumed-fetch DMA consumption.
A clear IE&IF discards the read and retains sleep; IME=0 decodes without the
opcode PC increment; IME=1 retains the recognition clocks and stacks the HALT
address. Reset and interrupt entry clear the phase. The existing pending-at-HALT
HALT-bug path remains separate. Ordinary running, DMG/compatibility execution,
STOP and speed-switch constants retain their preceding paths.

The correction contains no timer identity, test address, expected value or ROM
match. Timer reload, IF generation, PPU, APU and DMA implementation sources are
unchanged. Step returns include dispatch and DMA waits exactly once; tests
compare CPU totals, normalized clocks and DIV progression in both speeds.
The physical screens support the architectural PC/value decision, while the
+152/+76 retirement and +168/+84 divergent read coordinates remain emulator
trace observations. Unknown physical revision and unavailable photographs
remain explicit limitations; no new photographic or pin-level evidence is
claimed.

#### Mandatory six-fixture migration audit

These are the six failures in the preserved first broad run, not six updated
hardware expectations. Original files are available through `git show deb7069`
and the saved initial diff. The old failing log and separate green reruns are
retained. No observed hardware value, external-reference result byte, pixel
expectation or timing constant changes.

| Fixture / case | Original expectation or setup | Updated expectation or setup | Independent justification and retained assertions |
| --- | --- | --- | --- |
| `scripts/cgb_graphics_probe.py::gbb_pipeline`, graphics contract | Accept codec 46/47/48 | Accept 46/47/48/49 | v49 appends one CPU byte, leaving the located PPU block, memory and framebuffer unchanged. Full-block uniqueness/content checks and every expected pixel remain identical. |
| `tests/boot_splash_tests.cpp::same_hardware` and malformed/legacy presentation | Presentation tail offset 44; compare final 5 bytes | Offset 45; compare final **6** bytes | Layout is presentation/mapper/transition+clock/DMA/grant/**recognition**. The earlier migration missed extending the final comparison; this audit restores all four DMA bytes plus both HALT fields. Malformed flag remains `80`; legacy target remains v41; hardware equality, audio and rollback assertions remain. |
| `tests/stat_irq_contract_tests.cpp::test_save_and_reset` | 44 appended bytes; zero diagnostic-clock range `[end-13,end-5)` | 45 appended bytes; range `[end-14,end-6)` | The same acknowledgment byte is mutated to `2`, and exactly the same eight normalized-clock bytes are excluded for v41. IRQ acknowledgment, exact remaining payload equality and `normalized_clocks == 2 * legacy_step_cycles` remain asserted. |
| `tests/cgb_vblank_entry_contract_tests.cpp::recognition` | HALT opcode, then advance peripherals nearly a frame without CPU recognition | First require one 4-T-cycle recognition step with CPU still halted, then perform the same peripheral-only positioning | The test intends stable HALT, independently distinguished from fresh recognition by physical P1/P2 results. LCD is initialized after the new setup step, preserving the VBlank epoch. Expected dispatch remains **20**, with the same PC, IF and mode observations; no 24-cycle expectation is substituted. |
| `tests/dma_cpu_state_contract_tests.cpp::legacy_suspension` | Treat freshly executed HALT as legacy-representable; v44–47 conversions | Require stable HALT after 4 recognition clocks before peripheral setup; extend conversions through v48 | Older states do not encode a fresh recognition cycle. Native fresh-HALT behavior is tested separately. Original exact upgraded-state equality, elapsed clocks and 150-step continuation checks remain; STOP/speed-switch setup is unchanged. |
| `tests/hdma_eligibility_contract_tests.cpp::invalid_contexts` / `histories_and_legacy` | Last payload byte is DMA grant; pre-v48 projection strips one byte | DMA grant is penultimate; projection strips CPU phase then grant; explicit legacy control clears only unavailable CPU phase | The grant still must be `0/1`, invalid `2` still rejects atomically, all pre-v48 bytes still compare exactly, and native FF55 outcomes remain **00 versus FF** for consumed/unconsumed histories. The extra projection is labeled v49 CPU state, not a changed DMA outcome. Legacy v47 still conservatively invents no grant. |

All six migrations are justified by byte layout or an explicit stable-HALT
precondition, not by adopting the corrected core's output as a reference. The six
original fixtures also pass against a fresh isolated `deb7069` core built with
its archived source/headers (`original-six-fixtures.log`). The preserved first
v49 run still records their failures before migration; neither receipt is
replaced by the green reruns. The
HDMA history pair has a fresh CPU phase in the consumed branch and a retired
phase in the missed branch; both retire before the later timer wake. The
pre-v48 projection deliberately removes both unavailable fields, while the
native continuation still checks the distinct transfer decisions. v49 CPU
information loss has its own physical-boundary replay test.

Additional v49 format migrations move rare-mapper and speed-switch tail
locations by one byte, and `dma_test::legacy` refuses to silently discard a
pending recognition phase. The timer/HALT replay contract uses explicit legacy
controls and retains native v49 replay. Eight public reference manifests change
only `runtime_source_sha256`; all original expected observations and historical
source hashes compare equal after removing that one metadata field
(`reference-fixture-identity-audit.json`). Approved private baselines are untouched.

#### Save-state review and additional validation

v49 adds exactly one canonical boolean after the v48 DMA-history byte. The
recognition test now checkpoints before HALT and after each host-visible timer,
recognition and dispatch step. Both speeds/models and IME settings replay full
CPU/timer/PPU/DMA payloads and elapsed clocks exactly. Invalid boolean, running,
STOP, established HALT bug and speed-resumption combinations reject without
changing the recipient. v48 and older explicitly default to already-entered
HALT; v47 and older also retain the existing conservative DMA-history default.
No missing history is inferred from current PC, IF or PPU mode.

Saving inside an individual CPU bus access or halfway through atomic interrupt
entry is not supported by the public step-boundary API. Tests cover the boundary
before recognition and after completed entry, plus existing partially advanced
DMA checkpoints, rather than claiming an unavailable mid-instruction save API.
Older GBB versions are not expected to read v49. A fresh native P2 state and its
legacy projection intentionally continue differently (A6 versus FF), documenting
why exact fresh-HALT replay cannot be promised for formats lacking this field.

The genuine v48 writer was also rebuilt against the isolated `deb7069` headers
and library and re-emitted all eight snapshots byte-identically to the retained
originals (`reproduced-v48.json`). These cover normal-speed CGB-C operand-P2 and
double-speed CGB-E stack-P2 at four successive HALT/wake boundaries. No private
firmware is used by that writer. Sixteen genuine v46 and four genuine v47
inputs retain their original hashes and pass payload/default/continuation
checks; native and explicitly converted legacy controls cover both speeds on
both profiles. The archive retains each input SHA-256 in
`genuine-snapshot-manifest.json`.


Audit commands (headless, no publication or private-infrastructure mutation):

```sh
cmake --build build-cgb-followup-evidence/build -j 4
ctest --test-dir build-cgb-followup-evidence/build \
  -LE 'private|sgb-firmware-extended|performance' --output-on-failure -j 2
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 \
  ctest --test-dir build-cgb-followup-evidence/asan \
  -R '^gameboy_(cgb_(vblank_entry|revision_boundary|vblank|halt_entry|physical_halt|hardware_rom|dma_halt_probe|hdma_eligibility_probe|graphics_probe|speed_switch)|stat_irq|timer|timer_halt_hdma|ppu_timing|save_state|gdma|hdma|hdma_eligibility|dma_cpu_state|cgb)_contract$' \
  --output-on-failure -j 2
python3 scripts/cgb_timer_halt_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy build-cgb-three-switch-evidence/sameboy-phase-bus --output NEW_96_REPORT
python3 scripts/cgb_hdma_eligibility_probe.py \
  --gbb build-cgb-followup-evidence/build/gbb_cgb_phase_trace \
  --sameboy build-cgb-three-switch-evidence/sameboy-phase-bus --output NEW_144_REPORT
```

Use fresh output directories. The public physical and header contracts use owned
replacement boot from PC0; the separate full-boot comparisons use the unchanged
private input hashes and an isolated mapping overlay, not firmware bundled in
the repository. The original checkpoint was rebuilt from `git archive deb7069`
with its own headers and library. Only the project-owned boot observer/mapping
helper was supplied to that archived source; its CPU/codec/memory sources were
verified byte-identical to the commit. `isolated-checkpoint-provenance.json`
records source/library/observer identities. The full-boot comparison verifies
all twelve hashes, boot stages and result screens on each profile.

The first unrestricted CTest invocation accidentally selected 519 cases,
including unrelated long SGB firmware matrices. It was interrupted before
completion and retained as `interrupted-all519-broad.log`; it is not counted as
a completed validation. The documented 321-case selection was then rerun with
unchanged labels, assertions and timeouts, retaining all seven historical audio
failures. An isolated header-tool dependency trial initially lacked the copied
hardware-testing document; the complete prerequisite set subsequently passed
all four header/presentation checks against the pre-fix core. Both trial logs
are preserved.


#### Completed final validation and local checkpoint

The clean broad run completed in 1440.99 host seconds: **311 passed, 3 network
skips, 7 historical failures**, exit 8. This is one complete 321-case run after
the fixture audit, not a success inferred from partial reruns. All seven
historical assertion messages and reported PCM digests match the preceding
receipts. There are no newly failing cases. Network skips remain LAN discovery,
end-to-end TCP and the real-link TCP harness under restricted networking.

| Selection | Validated incoming implementation | Final audit |
| --- | --- | --- |
| Exact physical V2 ROMs | corrected GBB 12/12 per profile | 12/12 on each C/E emulator profile; SameBoy also 12/12 |
| Fresh isolated pre-fix build | expected four P2 failures | 8/12 per profile; other eight variants unchanged, identical V2 SHA-256s |
| Six original migration fixtures | valid before v49 | 6/6 against archived `deb7069`; corrected versions pass in focused/broad runs |
| Focused native contracts | 70/70 | 70/70, 449.01 host seconds; strengthened replay and splash comparison included |
| Selected ASan/UBSan | 20/20 | 20/20, 991.68 host seconds; final expanded phase/rejection contract additionally passes sanitized |
| Timer/HALT native combinations | 128/128 | 128/128, native v49 and explicit v44–48 controls |
| Original / expanded timer-HALT reference | 96/96 / 136/144 | 96/96 / 136/144; all vectors and ROM hashes unchanged |
| Hardware-derived HDMA/HALT | 56/73 per model | 56/73 per model, all 146 result bytes unchanged |
| Mealybug HALT/HDMA | 40/40 per model | 40/40 per model; separate timing table remains 41/48 |
| Live HDMA / GDMA | 16/16 / 6/6 | 16/16 / 6/6 |
| LY153 / LYC writes | 288/288 / 24/24 | 288/288 / 24/24 |
| Gambatte original / VBlank | 53/63 / 20/22 | 53/63 / 20/22 |
| AGE original / expanded | 2/8 / 5/18 | 2/8 / 5/18, unchanged case details |
| Mooneye HALT/timer/IRQ and published HALT/EI controls | 20/20 per core and 6/6 | Same results, repeated-output guards |
| CGB Acid2 | pixel-exact | pixel-exact against distributed reference PNG |
| Controlled commercial captures | 13/14 exact | 13/14; all 42 observed/repeated/plain images byte-identical |
| Genuine compatibility inputs | 16 v46, 4 v47, 8 v48 | All load/default/replay checks pass; v48 inputs independently re-emitted byte-identically |
| Broad selection | 311 pass, 3 skip, 7 historical failures | Same results, clean complete run |

The historical failures remain visible and unmodified:

```text
gameboy_sgb_host_local_titles
gameboy_sgb_host_combined_local_titles
gameboy_snes_apu_audio_engine_local_titles
gameboy_sgb_local_native_frame_replay
gameboy_sgb_local_native_ppu_dma_replay
gameboy_sgb_local_native_host_bus_replay
gameboy_sgb_local_native_reference_clock_replay
```

Local checkpoint **`83a61da52417bdae46695a79cff93ccb13949779`** preserves the production correction,
v49 codec, immutable physical fixture, independently generated bootable witness,
required boot/readout tools and direct regression coverage. These form one
buildable commit: the new physical contract requires the previously untracked
owned header/measurement/display tools and hardware-testing instructions.
The staged diff was reviewed and passed whitespace checks. No generated ROM,
private firmware, private capture, unrelated phase/pixel/three-switch research,
or approved baseline was staged. Production code was unchanged during this
final audit; its additional edits strengthen only tests and documentation.
Nothing was pushed, tagged or published.

The complete source/diff inventory, six-fixture audit, full CTest logs,
independent pre-fix/full-boot comparisons, genuine snapshot manifests, guarded
reference runs and final machine-checked receipt remain in
`build-cgb-halt-final-audit/`. Its `final-audit.json` checks the preceding
historical failures rather than interpreting CTest exit 8 as success.

#### Eight remaining discrepancies, classified after the checkpoint

Only after the local correction commit was created, the remaining eight
expanded-matrix cases were examined. Each vector below is the CPU-read triple
**`FF55 / VRAM[9000] / LCDC`**, in hexadecimal. The first numeric field chooses
normal/double speed; the final digit chooses the IRQ high-byte stack target:
0 = FF55 (`SP=FF56`), 1 = LCDC (`SP=FF41`). The low byte goes to FF54 or FF3F.

| Exact case / emulator profile | GBB | SameBoy | First known reference callback divergence | Classification / suspected area |
| --- | --- | --- | --- | --- |
| `cgb-c / stack-0-0` | `80 / 00 / 91` | `FF / 00 / 91` | discarded ROM01A9 fetch at +640 in reference, absent in GBB | Reference-only; IRQ bus ordering plus FF55 cancellation/GDMA arbitration |
| `cgb-c / stack-0-1` | `01 / 00 / 01` | `00 / 5A / 01` | same +640 callback | Reference-only; IRQ IO ordering plus LCD-disable/HDMA grant retention |
| `cgb-c / stack-1-0` | `80 / 00 / 91` | `FF / 00 / 91` | discarded ROM01B0 fetch at +576 in reference, absent in GBB | Reference-only; IRQ bus ordering plus FF55 cancellation/GDMA arbitration |
| `cgb-c / stack-1-1` | `01 / 00 / 01` | `00 / 5A / 01` | same +576 callback | Reference-only; IRQ IO ordering plus LCD-disable/HDMA grant retention |
| `cgb-e / stack-0-0` | `80 / 00 / 91` | `FF / 00 / 91` | same +640 callback | Reference-only; IRQ bus ordering plus FF55 cancellation/GDMA arbitration |
| `cgb-e / stack-0-1` | `01 / 00 / 01` | `00 / 5A / 01` | same +640 callback | Reference-only; IRQ IO ordering plus LCD-disable/HDMA grant retention |
| `cgb-e / stack-1-0` | `80 / 00 / 91` | `FF / 00 / 91` | same +576 callback | Reference-only; IRQ bus ordering plus FF55 cancellation/GDMA arbitration |
| `cgb-e / stack-1-1` | `01 / 00 / 01` | `00 / 5A / 01` | same +576 callback | Reference-only; IRQ IO ordering plus LCD-disable/HDMA grant retention |

**No exact physical oracle exists for any of these eight cases.** Their
hardware correctness is inconclusive. Both profiles produce identical vectors,
which is an emulator observation rather than evidence of identical silicon.
These values and hashes also agree with the preserved pre-physical-correction
research; none is introduced by the HALT retirement fix.

Fresh bounded traces use the unchanged ROM binaries, the same owned boot,
4096 normalized half-dot ticks and fewer than 8192 records per input. Each
observed trace repeats exactly, matches its plain result/state hash and clock,
and matches the canonical expanded-matrix checkpoint. GBB additionally matches
an unmodified, unsplit-clock control. The freshly linked reference observer uses
only owned callbacks and raw pinned ABI-15 fields with unchanged external core
objects; no reference implementation body is read or copied. Traces and their
full identities are in `remaining-traces-qualified/`, with structured decisions
in `remaining-eight-classified.json`. An initial adapter trial expected a
completion marker printed only by the GBB frontend; the qualified guard checks
the actual LD B,B callback and canonical endpoint in each core. That trial is
retained and is not counted as validation.

The reload-boundary HALT correction is not active at these wake decisions:
GBB resolves their initial recognition with IF still clear at **+136 normal /
+68 double**, long before timer IF becomes visible at **+632 / +572**. The
new phase is already false when stable HALT ends. This distinguishes the eight
cases from physical P2, whose request arrives during the first recognition
cycle.

All eight retain timer-IF visibility at +632 normal or +572 double in both
cores. The first differing recorded CPU bus callback is the reference's
unexecuted successor fetch at +640/+576. GBB's IRQ high stack byte is written
at +656/+584; the reference records its final value at +664/+588. Low stack
bytes follow at +664/+588 versus +672/+592. This same microsequence difference
exists in controls without differing final values; it does not establish that
changing general interrupt dispatch would resolve every DMA/IO side effect.

| Software case, each profile | GBB first FF55 read | Reference first FF55 read |
| --- | --- | --- |
| normal / FF55 stack target | +696: 80 | +832: FF |
| normal / LCDC stack target | +696: 01 | +768: 00 |
| double / FF55 stack target | +604: 80 | +736: FF |
| double / LCDC stack target | +604: 01 | +672: 00 |

The FF55 family cancels the deferred grant in GBB and retains its existing
cancellation-status convention; the reference subsequently transfers both
blocks. The LCDC family clears the deferred opportunity on LCD disable in GBB;
the reference subsequently completes one block. These are distinct IO/DMA
questions; their superficially similar final triples do not prove one defect.
In double-speed LCDC cases the reference callback additionally reports value
81 at +586 before 01 at +588. That callback sequence is not evidence that the
physical CPU drove 81 onto its data pins. Reference raw deferred PPU positions,
pre-write versus post-write snapshots and callback multiplicity are not treated
as physical bus measurements.

**No further production correction is made or committed.** Resolving these
questions needs a separate hardware witness: preserve the original setup and
IRQ sequence, compare WRAM stack, FF55 stack and LCDC stack at both speeds,
with active/inactive-DMA controls of identical instruction lengths. Store the
same first FF55/VRAM/LCDC reads safely before any presentation work, plus
KEY1, LY/STAT, IF/TIMA, known initial DMA length and completion status. Use a
handler that does not RETI through IO; reset SP only after the captured result.
Then safely freeze/cancel outstanding DMA and present the recorded values with
an owned post-measurement renderer. Actual write-address timing remains an
inference without an external bus analyzer. Expected physical values must stay
unknown until measured; no PASS/FAIL against SameBoy should appear.

The current eight research ROMs have empty logo headers and are **not hardware
artifacts**. A separate, newly hash-pinned hardware suite must use the existing
strict header generator and standalone result screen without changing the
original twelve V2 binaries or their immutable observations. Record original
photographs, flashcart/launch metadata and verified CPU markings; leave unknown
revision explicitly unknown. Identified C/E repeats would distinguish silicon
from emulator-profile differences. The unresolved AGE three-switch timing,
Bionic two-pixel scanout frontier and historical SGB/audio failures remain
separate investigations.

A clean `git archive 83a61da` extraction also passes all four public physical
contract checks and all four header/presentation checks against the compiled
matching committed core. Its phase helpers contain none of the uncommitted
three-switch extensions. This verifies that the new hardware regression
contracts do not depend on the preserved unrelated research files. The two
logs are `committed-physical-contract.log` and `committed-header-contract.log`.


### Physical IO-stack witness development (2026-10-20)

This task begins at `c1d2e70bfc835ca18af380e6a275bddb0344aed3` and changes
only owned hardware-test generation, observers, tests and documentation.
Production CPU/PPU/timer/DMA/interrupt behavior and save-state **v49** are
unchanged. No commits, pushes, releases, private baseline approvals or NAS/CI
operations are part of this task. The seven incoming dirty paths are archived
under `build-cgb-io-stack-hardware/preserved/`, with initial hashes in
`starting-state.json`. The twelve previously hardware-tested V2 images and
physical evidence dataset remain separate and unchanged.

#### Questions, not hardware conclusions

The eight prior software discrepancies comprise two IO targets at two speeds,
repeated on two emulator profiles. They therefore require four primary ROMs,
not eight hardware-revision-labeled ROMs. The original unmodified research
traces place the first differing callback at DIV-epoch +640 half-dot ticks
(normal) / +576 (double), involving a SameBoy discarded successor fetch. Their
later high/low interrupt writes differ by one CPU machine cycle. These are
**prior emulator trace observations**, not fresh physical bus measurements or
proof that the discarded fetch causes the IO effects.

* FF55 hypothesis: a high interrupt stack byte `01` can cancel pre-armed HDMA,
  or start GDMA if inactive. The following low write changes FF54, potentially
  relocating the destination before or after DMA bus ownership. Cancellation
  status latching/remaining-count semantics are a separate question from IRQ
  entry timing.
* LCDC hypothesis: the high `01` write disables the LCD while HDMA eligibility
  exists; a pending transfer may be consumed or discarded in different scheduler
  orders. Ordinary software-LCDC controls separate that from a generic LCD-off
  behavior. No hardware-correct ordering has yet been established.
* WRAM controls capture the architectural pushed return bytes. They cannot
  directly expose a discarded ROM fetch or pin-level read/write timing. These
  ROMs alone cannot establish every internal bus phase without additional
  indirect hardware evidence or a bus analyzer.

The documentation consulted was the primary Pan Docs
[CGB DMA interface](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md),
[interrupt interface](https://github.com/gbdev/pandocs/blob/master/src/Interrupts.md)
and [LCDC interface](https://github.com/gbdev/pandocs/blob/master/src/LCDC.md).
Those general interfaces do not resolve this specific IRQ/DMA arbitration
boundary. No reference implementation code was copied.

#### Compact experimental design and exact sequence

The final suite has **20 ROMs**: ten independent conditions at each CPU speed.
Six conditions per speed form WRAM/FF55/LCDC × HDMA active/inactive controls;
the others are WRAM IME-off, FF55 with LCD initially off, and ordinary FF55/LCDC
software writes. Both emulated CGB-C/E profiles execute identical ROM binaries;
the physical console revision remains **unknown**. There is no new physical
observation or expected hardware value in this suite.

The full physical boot enters `0100: JP 0150`, followed by DI/LD SP,FFFE and a
startup trampoline at 2600. Startup waits for VBlank if LCD is enabled, disables
LCD, initializes bank/control state, zeros bank-0 VRAM 9000–90FF and WRAM result
cells, and seeds DFFC/DFFD=CC. It draws no text. It returns to the original
main-program address. An early 3-byte IE-clear store is replaced by a 3-byte
SP load: **12 rather than 16 CPU T-cycles**, before LCD enable and DIV reset.
Startup clears IE, and original main setup later explicitly establishes IE=04,
IF=00, TMA=00 and TAC=05. This setup difference is not concealed as an identical
boot environment.

The main-program PC addresses, DIV-reset-through-HALT bytes, EI/NOP placement
(except the explicitly IME-off controls), and original ISR observation sequence
are retained. Normal successor PC is **01A9**, double **01B0**. IRQ stack plans:

| Stack | Initial SP | High target / byte | Low target / byte |
| --- | --- | --- | --- |
| WRAM | DFFE | DFFD / 01 | DFFC / A9 normal, B0 double |
| FF55 | FF56 | FF55 / 01 | FF54 / A9 normal, B0 double |
| LCDC | FF41 | FF40 / 01 | FF3F / A9 normal, B0 double |

IO write addresses/bytes are code-derived plans, **not externally captured bus
measurements**. The WRAM high/low bytes are actual CPU reads of the pushed
signature. IO variants do not RETI through IO registers. Only timer IE is set;
IME=0 controls still permit HALT wake, and execute no interrupt stack writes.
Software controls explicitly write high then low with ordinary LDH instructions,
so their execution timing is intentionally different from IRQ entry. LCD-off
controls replace the six-byte LY=1 wait with six NOPs; they are not nominally
in the same HBlank.

The first three reads/stores remain FF55, CPU-visible VRAM[9000], LCDC, with no
new diagnostics in between. They are followed by JP 2200 and sequential reads
of KEY1, LY, STAT, IF, IE, TIMA, DIV, TMA, TAC, DFFC, DFFD. Fourteen captured
bytes occupy C000–C00D. These are sequential samples, not simultaneous edge
snapshots. A marker at 2800 precedes the renderer at 3000.

Only then does recovery disable timer/IRQs, cancel **active** HDMA, and disable
LCD safely in VBlank if still on. Separate POST samples of 9000/90A0/90B0 are
stored at C020–C022 before graphics memory is cleared. They may include transfers
occurring after the primary reads and must never be called the original IRQ-edge
memory state. The renderer initializes both VRAM banks, owned font/palette and
screen, reads only stored evidence, enables LCD, then marks C010–C012=D0,4E,02.
Every screen has an ID/speed, category, MEASUREMENT DONE, raw fields, inferred
write plan and explicitly labeled POST values. There is no PASS/FAIL label.
The intentional experimental LCDC disable is one-shot; the hardware guide
records Pan Docs' non-VBlank LCD-disable caution.

#### Cartridge generation, artifacts and reproducibility

`gb_hardware_rom.py` is reused unchanged: standard interoperability logo from
this project's approved header utility, canonical entry/CGB metadata, ROM-only
32-KiB declaration, header/global checksums and executable entry validation.
New validation additionally checks every executable/data section, non-overlap,
the exact owned image, complete 20-file inventory, manifest identities and
SHA256SUMS. Zero-logo and repaired-checksum corruption regressions cover every
variant. Generation fails closed and refuses an existing output directory.
No proprietary firmware or commercial ROM is included.

Final artifact directory:
`build-cgb-io-stack-hardware/hardware-suite-v1/`, containing twenty `.gbc` files,
`manifest.json`, `SHA256SUMS`, `hardware-testing.md`, a blank physical results
template, and separate JSON/Markdown emulator comparisons. Earlier developmental
images without POST sampling remain under `preliminary-without-recovery-samples/`
and are **not** the final flashcart suite. The owned-image identity fixture
`tests/fixtures/cgb-io-stack-hardware-v1.json` pins all final hashes, successor PCs,
DIV-through-HALT bytes and primary read bytes; it contains no physical oracle.

Reproduce from the repository root (new output directories only):

```sh
python3 scripts/cgb_io_stack_hardware.py --suite-output build-cgb-io-stack-hardware/hardware-suite-v1
python3 scripts/cgb_io_stack_hardware.py --validate-suite build-cgb-io-stack-hardware/hardware-suite-v1
cmake -S . -B build-cgb-followup-evidence/build -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build-cgb-followup-evidence/build --target gameboy_cgb_io_stack_boot gameboy_cgb_hardware_boot -j 4
python3 scripts/cgb_full_boot_build.py --core-build build-cgb-followup-evidence/build --output-dir build-cgb-io-stack-hardware/full-boot-final --io-stack
cc -std=c11 -D_GNU_SOURCE -DGB_INTERNAL -DGBB_IO_STACK_OBSERVER -O2 -I/tmp/gbb-release-sameboy scripts/sameboy_cgb_hardware_boot.c /tmp/gbb-timer-reference-objects/Core/*.c.o -lm -lpthread -o build-cgb-io-stack-hardware/sameboy-io-stack-boot-final
python3 scripts/cgb_io_stack_boot_check.py --adapter build-cgb-io-stack-hardware/full-boot-final/gbb_cgb_io_stack_boot --suite build-cgb-io-stack-hardware/hardware-suite-v1 --output build-cgb-io-stack-hardware/gbb-final --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin
python3 scripts/cgb_io_stack_boot_check.py --adapter build-cgb-io-stack-hardware/sameboy-io-stack-boot-final --core sameboy --suite build-cgb-io-stack-hardware/hardware-suite-v1 --output build-cgb-io-stack-hardware/sameboy-final --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin
python3 scripts/cgb_io_stack_compare.py --suite build-cgb-io-stack-hardware/hardware-suite-v1 --gbb-report build-cgb-io-stack-hardware/gbb-final/report.json --sameboy-report build-cgb-io-stack-hardware/sameboy-final/report.json
```

The local reference checkout/objects are independently built SameBoy 1.0.3,
commit `208ba4afabffab9edde416f2dbb8ae459e34adb8` (ABI 15). Adapt local paths;
these commands do not fetch reference implementation or firmware. Both cores
start at PC0 with matching private, full 2304-byte boot images for each profile.
GBB uses the existing isolated 0200–08FF boot-mapping adapter; no production
source is changed and no PC is overridden. Firmware hashes only are recorded:
CGB `b4f2e416a35eef52cba161b159c7c8523a92594facb924b3ede0d722867c50c7`,
CGB-E `c56299bedd56debdbf36442238636bf5887a65c5173b33995682052353804da9`.

All **20/20 structural checks** and **40/40 ROM/profile checks per core** pass
on the final binaries: boot unmapping and 0150 entry, measurement completion,
two complete result frames, every character and all 23,040 displayed pixels,
identical repeated runs, unchanged original captured cells after display, and
identical measurement clocks/records with presentation bypassed. A separate,
clearly diagnostic primary-only image bypasses the extension after the original
three reads; those three results remain identical in all 80 core/profile cases.
The physical suite hashes and diagnostic-image hashes are recorded separately.
Reports also verify KEY1 speed and configured IE/TMA/TAC. No normal cartridge
boot or logo check is bypassed in these full-boot runs. Public replacement-boot
CTest checks explicitly do not independently authenticate the logo.

#### Software observations, not expected hardware outcomes

The following triples are FF55 / CPU-read VRAM[9000] / LCDC. Each row is identical
in NORMAL and DOUBLE, on both CGB-C/E profiles (four software configurations).
All fourteen primary/extended fields and POST samples remain available in the
machine-readable comparison. Twenty of forty paired profile cases agree in all
reported fields; twenty differ. These are retained differences, not failed
structural/boot/display validation.

| Scenario | GBB | SameBoy |
| --- | --- | --- |
| WRAM IRQ active | 00 / 5A / 91 | 00 / 5A / 91 |
| WRAM IRQ inactive | FF / 00 / 91 | FF / 00 / 91 |
| FF55 IRQ active | 80 / 00 / 91 | FF / 00 / 91 |
| FF55 IRQ inactive | FF / 5A / 91 | FF / 00 / 91 |
| LCDC IRQ active | 01 / 00 / 01 | 00 / 5A / 01 |
| LCDC IRQ inactive | FF / 00 / 01 | FF / 00 / 01 |
| WRAM no IRQ active | 00 / 5A / 91 | 00 / 5A / 91 |
| FF55 IRQ LCD-off | 80 / 5A / 01 | 81 / 5A / 01 |
| FF55 software | 80 / 5A / 91 | 81 / 5A / 91 |
| LCDC software | 00 / 5A / 01 | 00 / 5A / 01 |

New control evidence narrows independent questions:

* FF55 IRQ **inactive** completes with FF in both cores, but GBB POST is
  5A/00/00 and SameBoy POST is 00/5A/5A in normal speed. Double shifts the
  planned low destination byte to B0. Thus checking only 9000 loses evidence
  of a relocated transfer. This supports investigating GDMA bus ownership versus
  the low FF54 stack write; it does not decide hardware correctness.
* FF55 IRQ **active** leaves GBB POST 00/00/00 versus SameBoy 00/5A/5A normal.
  Cancellation/arbitration remains unresolved.
* FF55 ordinary-software and LCD-off controls preserve a status difference
  80 versus 81 even when both show primary VR=5A and POST=5A/00/00. A purely
  interrupt-entry explanation is therefore insufficient for every difference;
  remaining-count/status-latch semantics need independent physical observation.
* LCDC IRQ active gives GBB POST=00/00/00 versus SameBoy=5A/00/00. Inactive and
  ordinary-software LCDC controls agree. This isolates an IRQ-entry/pending-DMA
  interaction, without proving a shared cause with FF55 or a specific bus edge.
* WRAM pushed bytes agree: 01/A9 normal, 01/B0 double. No-IRQ and IO cases retain
  the seeded CC/CC WRAM signature, as distinguished from inferred IO writes.

#### Final ROM inventory (SHA-256)

| ID | Filename | SHA-256 |
| --- | --- | --- |
| 01-N | `normal-wram-irq-active.gbc` | `6b6b8fecf8348ee53cfef50ec5739268a3b24a1ec655291500a67277c995a3c9` |
| 02-N | `normal-wram-irq-inactive.gbc` | `2bca5dddaf82f4cd4fdd4b21cd574d4aa49a45ac78ecb47b5b0fd3eef4d5d1fd` |
| 03-N | `normal-ff55-irq-active.gbc` | `6cd08d6e2ac52051a5dbafb1012d60ddfe96ee7471525625098512b406bb5f12` |
| 04-N | `normal-ff55-irq-inactive.gbc` | `fc58180cfe70c58c566eff3e001fb7d43c34967cbc3b5fa3eec05be51c054fd6` |
| 05-N | `normal-lcdc-irq-active.gbc` | `e51fc20a4531a0b1d3e0703f6834693540bf580790a87bc5ae11a7f483dab089` |
| 06-N | `normal-lcdc-irq-inactive.gbc` | `5e4ea3db237b9148a6a789fa260740316bca58562ca078acf6eead815c5de11c` |
| 07-N | `normal-wram-noirq-active.gbc` | `a63fe2e5052e67f3bf65e4930c4afaea885cec07bc7e3e17dc4d187a7008e19f` |
| 08-N | `normal-ff55-irq-lcdoff.gbc` | `43c49ba700969943711cc6e965c7d18e21048ab41db360bd89206144c78f3021` |
| 09-N | `normal-ff55-software.gbc` | `ca45f39a86e3805c20cf1920dad05266623f2e653b9e20a4e759681d21c95616` |
| 10-N | `normal-lcdc-software.gbc` | `219ec52838cd5fae93f02d99d1c653819f742259c3a5aa256e4a48dc71f7ad9d` |
| 11-D | `double-wram-irq-active.gbc` | `07f467465e814ffa9107d979f7a303a481be8fd4eb69024725022a27f88c93aa` |
| 12-D | `double-wram-irq-inactive.gbc` | `bb1083acc935b91a830088ba85a518ef564c5f42c7380d5b580215f99ac2de50` |
| 13-D | `double-ff55-irq-active.gbc` | `50c2fef50d0bf828ff7cc063b0954ef36504990a7fa39b5c77b101f78d5f0c57` |
| 14-D | `double-ff55-irq-inactive.gbc` | `02c27ea4b09a76d8729733d50f597ef38aae7c81b0f480546896065b8e921958` |
| 15-D | `double-lcdc-irq-active.gbc` | `519f69a7e381315383606fc8094f70161b3136ea44ca969e028c21ff8dfbf790` |
| 16-D | `double-lcdc-irq-inactive.gbc` | `8df34308cd728edbaeda2e55ab9adcc97f92fbb1bd92b82394cb39ed3199c93f` |
| 17-D | `double-wram-noirq-active.gbc` | `f9500a1b1d1738b3784f2dfc9c5b0529f6513760d616fa299413b5340b55105a` |
| 18-D | `double-ff55-irq-lcdoff.gbc` | `25107864afd9d47fe5fa6b6b54aed96ab633c58741610e92a59f568a5133df0d` |
| 19-D | `double-ff55-software.gbc` | `1e1224b0c4f66a2a9be7b2138c7690d2bc5b3a3162165d2bc3108ff465786689` |
| 20-D | `double-lcdc-software.gbc` | `7de8a470cd19a7763c7ca13a7899cc128d0f90a64390a15463c7d82e2d75ed33` |


#### Physical deployment and remaining evidence

Follow [the hardware testing guide](cgb-io-stack-hardware.md). Start with WRAM
controls, then active FF55/LCDC and inactive counterparts, then repeat in DOUBLE
and run the remaining controls. Copy only the final twenty ROMs, preserve their
hashes, cold-launch with cheats/resume/alternate boot disabled, photograph the
entire readable DONE screen, and transcribe every field. Repeat at least twice;
retain all inconsistent outcomes. Populate a **copy** of the blank template with
physical observations and original photographs; never copy emulator outcomes
into it. CPU revision stays unknown unless verified independently from reliable
CPU identification/package evidence, not shell color. No physical execution of
this new suite has occurred in this workspace. These experiments cannot directly
capture discarded ROM reads or establish nanosecond bus ordering.


#### Regression audit and test grouping

The native relevant selection passed **24/24 existing contracts**; the final
new hardware-generation unit contract and six family/profile boot groups pass
**7/7**, for **31 distinct passing relevant CTests**. Existing coverage includes
HALT/TIMA physical V2 contracts, HALT entry/fetch, timer/interrupt/CPU execution,
128 timer/HALT/HDMA cases, HDMA eligibility/replay/cancellation, DMA CPU states,
GDMA/HDMA, PPU timing/STAT, CGB revision/VBlank and save-state compatibility.
The original V2 hardware-ROM contract still checks all twelve images and their
result screens. No assertions were changed in any existing test source.

The ASan+UBSan build passed **19/19 existing relevant contracts** (including the
128-case contract, 663.94 seconds). Its initial new aggregate hardware-suite
contract timed out at the existing **180 seconds** while serializing all ROMs;
that failure log is preserved as
`sanitizer-initial-19-pass-aggregate-timeout.log`. Coverage is now partitioned
into WRAM/FF55/LCDC × CGB-C/E groups, plus the structural/unit contract. Every
original assertion, repeat, primary-only guard and pixel check remains; no
limits were raised. The final **7/7** groups pass, with the longest group
**97.61 seconds**, yielding **26 distinct passing relevant sanitizer CTests**.
An additional final structural rerun verifies the stricter comparison/setup
validation. There are no unresolved test failures in the final selection.

Exact selections and retained receipts:

```sh
ctest --test-dir build-cgb-followup-evidence/build --output-on-failure -j 4 -R '^gameboy_(cgb_(io_stack_hardware|physical_halt|hardware_rom|halt_entry|dma_halt_probe|hdma_eligibility_probe|hdma_probe|timer_boundary_probe|halt_wake_probe|vblank_entry|revision_boundary|vblank)|timer_halt_hdma|timer|gdma|hdma|hdma_eligibility|dma_cpu_state|stat_irq|ppu_timing|save_state|cpu_execution|cpu_register|cpu_alu|cpu_cycle_accounting).*contract$'
ctest --test-dir build-cgb-followup-evidence/build --output-on-failure -j 3 -R '^gameboy_cgb_io_stack_'
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir build-cgb-followup-evidence/asan --output-on-failure -j 2 -R '^gameboy_(cgb_(physical_halt|hardware_rom|halt_entry|vblank_entry|revision_boundary|vblank)|timer_halt_hdma|timer|gdma|hdma|hdma_eligibility|dma_cpu_state|stat_irq|ppu_timing|save_state|cpu_execution|cpu_register|cpu_alu).*contract$'
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir build-cgb-followup-evidence/asan --output-on-failure -j 2 -R '^gameboy_cgb_io_stack_'
```

Results are under `build-cgb-io-stack-hardware/`: `native-initial-25.log`,
`native-final-suite.log/.xml`, `native-final-structure.log`, the preserved initial
sanitizer log, `sanitizer-final-suite.log/.xml` and
`sanitizer-final-structure.log`. Python compilation, `git diff --check`, all
20 SHA256SUMS and exact image/measurement identity checks pass. Fresh full-boot
receipts are `gbb-final/report.json` and `sameboy-final/report.json`; only these
final-suite hashes feed `hardware-suite-v1/emulator-comparison.json`.

The broad 311-pass/3-network-skip/7-audio-failure run is the **preceding checkpoint**,
not a new full-suite run in this test-development task. The seven historical
failures remain explicitly pre-existing and untouched:
`gameboy_sgb_host_local_titles`, `gameboy_sgb_host_combined_local_titles`,
`gameboy_snes_apu_audio_engine_local_titles`,
`gameboy_sgb_local_native_frame_replay`,
`gameboy_sgb_local_native_ppu_dma_replay`,
`gameboy_sgb_local_native_host_bus_replay`, and
`gameboy_sgb_local_native_reference_clock_replay`.
No SGB/audio assertions, expected values or implementation files were edited.
No unrelated extended matrices, private deployment transactions or approved
capture baselines were run or modified.

#### Changed-file inventory and handoff

Task changes are `CMakeLists.txt`, `scripts/cgb_full_boot_build.py`,
`scripts/gbb_cgb_hardware_boot.cpp`, `scripts/sameboy_cgb_hardware_boot.c`, the four
new `scripts/cgb_io_stack_{hardware,result,boot_check,compare}.py` files,
`tests/cgb_io_stack_hardware_tests.py`, the owned-image identity fixture,
`docs/cgb-io-stack-hardware.md`, and this appended documentation. The observer
extension is compile-time opt-in; the existing V2 protocol is retained.
The six incoming research files are byte-identical; the incoming documentation
is retained byte-for-byte as a prefix. Nothing is staged or committed.
Production source/header files and the physical V2 fixture have no diff.

Next evidence is physical execution of the final suite, ideally all twenty
cases with at least two cold repeats and photographs. The strongest new control
is FF55 IRQ inactive: it distinguishes a destination-shift effect from simply
missing DMA at 9000. Compare cancellation status separately using the ordinary
FF55 and LCD-off cases. Keep LCDC IRQ arbitration and generic interrupt discarded
fetch timing separate until hardware evidence links them. POST covers three
selected addresses, not a whole-VRAM dump; for double speed the second shifted
block at 90C0 is not directly sampled. No production correction is warranted
from these software-only observations.

All twenty final image hashes also reproduce in an isolated temporary source
copy using the committed HEAD phase helper instead of the incoming dirty
phase helper; see `clean-phase-reproduction.json`. The new suite does not
depend on the pre-existing uncommitted phase research.


### 2026-10-25 — Physical IO-stack V1 evidence and bounded cancellation correction

This investigation began at `c1d2e70bfc835ca18af380e6a275bddb0344aed3`
(parent hardware HALT/TIMA correction `83a61da`). Eighteen tracked/untracked
paths were already dirty. Their bytes, the original suite assets, and the
pre-change observer/library were preserved under
`build-cgb-io-stack-physical-review/`; see `starting-state.json`, `incoming/`
and `pre-change-binaries.json`. No reset, commit, push, tag, publication,
approved-baseline change or private-infrastructure operation was performed.

#### Physical reference and provenance

The [new immutable physical fixture](../tests/fixtures/hardware/cgb-io-stack-v1-unknown-revision.json)
preserves all twenty user-supplied photograph transcriptions. Its SHA-256 is
`53a1de2ab5389f715f2e93127bd5a070aa6354f8845b5d1d9c71ceab1541e27b`.
Each record contains the display ID, scenario, speed, original photograph
filename, complete intended ROM SHA-256, primary triplet, KEY1 and completion.
The [hardware guide](cgb-io-stack-hardware.md#physical-observations-received-on-2026-10-25)
lists every photo/result mapping and the before/after emulator comparison.

Original images were not located in accessible attachments, workspace, Pictures
or Downloads. They were **not independently inspected, hashed or archived**.
The user reports all twenty re-examined enlarged images readable and all screens
show MEASUREMENT DONE. The earlier overlapping-text claim is withdrawn. No
renderer or ROM change was made in response to it.

This is one unit of **unknown CPU revision**, one reported completed photographed
run per case. Cold-repeat consistency is not established. No CGB-C/E identity is
inferred from shell, values or emulator agreement. Local suite hashes match the
original manifest, but photographs cannot independently establish the executed
binary's identity. The fixture explicitly records the intended association and
that limitation. Missing secondary values remain unknown; no emulator output was
substituted for a hardware measurement.

POST is verified against the unchanged renderer's actual instructions and exact
ROM bytes: sequential reads **9000, 90A0, 90B0**, after recovery cancels active DMA
and disables LCD, before font/VRAM clear. Preserve both raw sequences:

| ID | Primary physical VR | Physical raw POST | GBB before/after POST | SameBoy POST |
| --- | --- | --- | --- | --- |
| 04-N | 00 | 00 5A 5A | 5A 00 00 | 00 5A 5A |
| 14-D | 00 | 00 00 5A | 5A 00 00 | 00 00 5A |

These later samples do not replace primary VR:00 or directly measure the memory
state at interrupt entry. The physical write plan/address timing remains inferred;
there is no external bus-analyzer record.

#### Fresh exact-binary comparisons

The **unchanged** twenty V1 binaries were executed before production edits in
both GBB and SameBoy, CGB-C and CGB-E separately. Reports are `before-gbb/report.json`
and `before-sameboy/report.json`. Each core/profile run starts at PC0 with lawful
private CGB firmware, requires FF50 handoff/cartridge entry/measurement/presentation,
repeats the screen, checks every displayed pixel and compares measurement-only
and primary-only observation guards. GBB's missing extended boot mapping is
handled by the existing isolated owned-source overlay, not a production change.
Firmware stays private; no firmware instructions or bytes are added to evidence.
SameBoy is the retained pinned 1.0.3 reference frontend, not a physical oracle.

The after build repeats the same forty GBB core/profile runs with the same images
and firmware; `after-gbb/report.json` contains all stage and guard checks. All
120 before/after/reference records pass those checks. `physical-before-after.json`
combines them without overwriting the original suite's historical emulator report.
Both profiles produce the following primary triplets at each speed:

| Scenario (normal / double ID) | Physical | GBB before | GBB after | SameBoy |
| --- | --- | --- | --- | --- |
| WRAM IRQ active (01 / 11) | 00/5A/91 | 00/5A/91 | 00/5A/91 | 00/5A/91 |
| WRAM IRQ inactive (02 / 12) | FF/00/91 | FF/00/91 | FF/00/91 | FF/00/91 |
| FF55 IRQ active (03 / 13) | 81/5A/91 | 80/00/91 | 81/00/91 | FF/00/91 |
| FF55 IRQ inactive (04 / 14) | FF/00/91 | FF/5A/91 | FF/5A/91 | FF/00/91 |
| LCDC IRQ active (05 / 15) | 00/5A/01 | 01/00/01 | 01/00/01 | 00/5A/01 |
| LCDC IRQ inactive (06 / 16) | FF/00/01 | FF/00/01 | FF/00/01 | FF/00/01 |
| WRAM IME-off active (07 / 17) | 00/5A/91 | 00/5A/91 | 00/5A/91 | 00/5A/91 |
| FF55 IRQ LCD-off (08 / 18) | 81/5A/01 | 80/5A/01 | 81/5A/01 | 81/5A/01 |
| FF55 software write (09 / 19) | 81/5A/91 | 80/5A/91 | 81/5A/91 | 81/5A/91 |
| LCDC software write (10 / 20) | 00/5A/01 | 00/5A/01 | 00/5A/01 | 00/5A/01 |

GBB improves **10/20 → 14/20 primary triplets per profile**; SameBoy reproduces
18/20. These counts concern only the supplied triplets. All KEY1 values agree:
7E normal, FE double. Agreement between software profiles does not identify the
physical revision or prove revision independence. Six primary cases and the two
reported POST sequences remain wrong in each GBB profile.

#### Confirmed correction: FF55 cancellation status

`MemoryBus::write_hdma_register` previously replaced every active-cancellation
count with one, causing FF55 to read 80 regardless of written low bits. The
isolated physical software-write observation distinguishes **write 01 → read 81**;
IRQ-with-LCD-off corroborates it. The cancellation branch now latches the written
length bits using the existing inactive-count representation, instead of forcing
one. Existing write 00 → 80 behavior remains covered. Other written lengths have
not been independently qualified on physical hardware.

This is a register-status correction. CPU, PPU, timer and interrupt scheduling,
DMA transfer duration, speed-switch constants and graphics are unchanged. The
new sixteen-case C/E × normal/double × pre/post-block × 00/01 cancellation
contract fails when linked against the preserved pre-change library, and passes
with the corrected library. It checks no phantom transfer, no added DMA wait,
consistent elapsed clocks and deterministic native/legacy replay. Original red
hardware/cancellation runs are retained in `red-physical.log`,
`red-physical-cases.json` and `red-cancel-contract.log`.

New strict physical contracts execute **all twenty observations** per profile,
compare primary, KEY1 and reported POST independently, and retain every assertion.
The immutable fixture's completeness, SHA, ROM identity, provenance and mutation
rejection are separately tested. The six remaining primary and two POST assertions
per profile fail normally; they are not skipped, marked WILL_FAIL or rewritten to
agree with an emulator. New tests expose established defects, not introduced
production regressions.

#### First divergent software events and unresolved arbitration

Bounded traces were built from owned source copies under `traces/`, never applied
to production. They start full boot but arm logging only for the owned measurement;
4096 normalized half-dot ticks / 8192 events bound output. Observed, repeated,
plain-instrumented and unmodified executions agree in complete final-state hash
and measured bytes. `trace-summary.json` contains 48 guarded summaries. All
following ticks are **emulator callback times relative to acceptance of the
DIV-reset opcode**, not physical bus measurements or simultaneous CPU snapshots.
C/E software profiles show the same relevant ordering.

| Event, normal (double) | Pre-change / cancellation-only GBB |
| --- | --- |
| TIMA overflow | +624 (+568) |
| Timer IF visible; IRQ recognition | +632 (+572) |
| FF55 software first DMA source | +644 (+580) |
| Software cancellation write 01 to FF55 | +744 (+660) |
| Software FF55 status read | +808 (+692), changes only 80 → 81 |
| Active IRQ high stack write FF55 or LCDC | +656 (+584) |
| Active IRQ low stack write FF54 or FF3F | +664 (+588) |
| Active IRQ FF55 read | +696 (+604); no prior DMA block |
| Inactive IRQ high FF55 write | +656 (+584) |
| Inactive IRQ first DMA source | +660 (+588) |
| Inactive IRQ low FF54 write | +800 (+720), delayed by GDMA |
| Inactive IRQ FF55 read | +832 (+736) |

At IRQ recognition GBB is at physical LY=1 / mode 0, dot 376 normal and
314 double, TIMA=00 with reload lock active, IE=04, IF=E4 and IME=1. The active
FF55 high write is at dot 388/320 and low FF54 at 392/322. The code-derived
pushed bytes are 01 then A9/B0, targeting FF55 then FF54; these are traced or
planned writes, not externally captured pins. LCDC's high write targets FF40
with 01; its post-write callback already shows LY=0/dot=0 because LCD is now off.
Write-begin and post-write events are both retained, avoiding confusion between
pre-write LCD state and the callback's updated state. In inactive FF55 cases,
the delayed low write reaches LY2/mode2/dot4 normal or LY1/mode0/dot388 double.
The subsequent primary reads therefore are not evidence of blocked mode-3 VRAM;
the observed destination history remains the separate issue. The trace carries
DIV/TIMA/reload phase, IF/IE/IME, CPU step total, pending grant and DMA phase/bytes;
CPU total is step accounting, not a per-callback instruction-retirement clock.

The earliest confirmed status defect is the cancellation write's forced low-bit
loss. Old/corrected transfer/peripheral timestamps otherwise agree. Hardware only
supplies the eventual measured bytes; it does not independently timestamp these
callbacks.

The **active IRQ** path qualifies deferred HDMA on HALT exit, but dispatch precedes
the resumed opcode path that consumes it. A stack write to FF55/LCDC clears the
pending grant before the handler fetch, and no current block reaches VRAM. Fixing
status alone correctly leaves the primary VR mismatch visible. LCDC software and
inactive controls match, so the evidence specifically implicates this pending
DMA/IRQ interaction rather than general LCD-disable behavior.

Three isolated scheduling experiments consume the deferred grant before the
initial IRQ wait, midway through that wait, or immediately before the stack
writes. **All three** produce 18/20 triplets per profile and fit the published
HDMA/HALT fixtures equally; their first-source timestamps differ. The available
final physical fields cannot choose the correct cycle or full arbitration rule.
The before-stack candidate's first source callback is +652 normal / +584 double;
its active FF55 and LCDC cases match, while inactive FF55 still differs. Other
placements give different start clocks and the same measured outcomes, so this
is not an independently measured hardware timestamp. No experiment is adopted. Moving general interrupt entry merely to match SameBoy
would also miss physical FF55-active results, where SameBoy is wrong.

The **inactive FF55 IRQ** path is separate: the high stack write starts GDMA and
GBB's next idle waits for it before the low FF54 write. Both blocks consequently
land at the old destination before FF54 changes it. Physical primary/POST and
SameBoy show a different destination history, consistent with changed ordering,
but final values do not establish the exact hardware write-burst/start-sampling
schedule. No general CPU stack-write or GDMA-arbitration change is made.

Potential additional witnesses should be separately versioned ROMs, preserving
V1: compare IRQ entry, ordinary PUSH and two explicit stores with initially
inactive FF55; sample destination markers 9000/90A0/90B0/90C0, source progress,
FF55 and stack signature immediately and after recovery. Sweep active-grant
FF55/LCDC write timing, and qualify cancellation 00/01/02/7F before/after a block.
A controlled hardware-readable DMA/PPU effect or external bus evidence may be
needed to distinguish pre-write DMA placements; a final screen alone cannot do
so. Do not invent expected physical values for these new measurements.

#### Save-state and reference-fixture compatibility

Version **49 is unchanged**. The existing serialized remaining-block counter
already represents canceled counts greater than one; no extra persistent state
or reinterpretation is required. The new contract checks cancellation replay in
native v49 and applicable v44–48 conversions, both speeds/profiles and before/
after a committed block. Genuine historical states additionally replay: sixteen
v46, four v47 and eight v48 snapshots. v48 defaults the absent HALT phase as
previously documented. Legacy canceled states load their stored count; a historic
format/save that discarded cancellation bits cannot reconstruct the lost write
history, and exact corrected hardware-history replay is not claimed for it.

Six external-reference JSON fixtures pin runtime source identity. Only
`runtime_source_sha256["src/memory_bus.cpp"]` changes from
`b4a4c5ef9dcf1761cf49259388ca6ba7a11ba23cc9ee9a657de8de954d46e2ce` to
`cb73b0783ce881fe4eaa0784893720c6f8573c0b5ed07680db1a881529f1ba07`:
`cgb-gdma`, `cgb-object-access`, `cgb-pixel-access`, `cgb-pixel-phase`,
`cgb-vblank-followup`, `cgb-vram-tail`. Original historical source hashes, hardware/
reference observations, rejected evidence and every expected result are unchanged.
The six source-pin changes are single-line diffs. Archived originals and semantic
audit are `before-provenance/` and `provenance-refresh.json`. Their six Python
contract groups pass after that metadata-only refresh.

#### Reproduction

Use an existing lawful private boot image for the full-boot commands; none is
bundled. Reports are outside the immutable V1 artifact directory.

```sh
cmake -S . -B build-cgb-followup-evidence/build -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build-cgb-followup-evidence/build -j4
python3 scripts/cgb_io_stack_hardware.py --validate-suite build-cgb-io-stack-hardware/hardware-suite-v1
python3 scripts/cgb_full_boot_build.py --core-build build-cgb-followup-evidence/build --output-dir build-cgb-io-stack-physical-review/after-full-boot --io-stack
python3 scripts/cgb_io_stack_boot_check.py --adapter build-cgb-io-stack-physical-review/after-full-boot/gbb_cgb_io_stack_boot --suite build-cgb-io-stack-hardware/hardware-suite-v1 --output build-cgb-io-stack-physical-review/after-gbb --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin
python3 scripts/cgb_io_stack_observations.py --report build-cgb-io-stack-physical-review/after-gbb/report.json --output build-cgb-io-stack-physical-review/after-gbb-physical.json
python3 tests/cgb_io_stack_physical_tests.py --adapter build-cgb-followup-evidence/build/gbb_cgb_io_stack_boot --suite build-cgb-io-stack-hardware/hardware-suite-v1 --report build-cgb-io-stack-physical-review/strict-current.json PhysicalIOStack.test_all_twenty_physical_observations
ctest --test-dir build-cgb-followup-evidence/build --output-on-failure -j4 -LE 'private|sgb-firmware-extended|performance'
```

The strict hardware command deliberately returns nonzero for the remaining
measured discrepancies. The retained pre-change full-boot executable is
`build-cgb-io-stack-physical-review/gbb_cgb_io_stack_boot`; the unchanged reference
is `sameboy-io-stack-boot-final`. Run the same checker with `--core sameboy` for
that executable. No old hardware expectation is regenerated from either core.
Public hardware tests were restored from CI's hash-verified v7.0 corpus
(SHA-256 `b9a9d7a1075aa35a3d07c07c34974048672d8520dca9e07a50178f5860c3832c`).
Published Gambatte DMA binaries rebuilt from the pinned test-only assembly
reproduce all 146 expected ROM hashes. No reference-emulator implementation was
copied. The retained `/tmp` cache was absent; restored public data lives under
this investigation's ignored directory. No commercial ROM/firmware is added.


#### Regression results and disposition

| Selection | Before | Cancellation-only after |
| --- | --- | --- |
| New physical V1 primary triplets | GBB 10/20, SameBoy 18/20 per C/E profile | GBB **14/20**, SameBoy unchanged; 40 exact-image profile executions per core/build |
| Reported V1 POST | GBB 0/2, SameBoy 2/2 per profile | unchanged; raw late samples stay separate |
| Prior physical V2 HALT/TIMA | 12/12 per profile | **12/12 per profile** after private full boot and complete screen verification |
| New FF55 cancellation/replay contract | fails against preserved old library | 16/16 C/E/speed/phase/value combinations; applicable v44–49 replay |
| Existing focused contracts | 70/70 | 70/70 in broad/targeted aggregate |
| Incoming V1 header/boot contract groups | 7/7 | 7/7 |
| Native timer/HALT and HDMA eligibility | 128 cases and established replay checks pass | unchanged |
| Original / expanded timer-HALT reference | 96/96 / 136/144 | **96/96 / 136/144**; four unresolved FF55 status rows change 80→81, no formerly equal case becomes unequal |
| Published HDMA/HALT | 56/73 per profile | 56/73; all 146 result bytes unchanged |
| Mealybug HALT/HDMA | 40/40 per profile | 40/40; separate timing selection 41/48 unchanged |
| Live HDMA / GDMA | 16/16 / 6/6 | 16/16 / 6/6, observer guards retained |
| LY153 / LYC writes | 288/288 / 24/24 | 288/288 / 24/24 |
| Gambatte original / VBlank | 53/63 / 20/22 | same original bytes, focused observations and cycles |
| AGE original / expanded | 2/8 / 5/18 | all 18 expanded verdicts and detailed observations unchanged |
| Genuine v46 / v47 / v48 snapshots | 16 / 4 / 8 replay | all replay; old absent-phase defaults retained |
| CGB Acid2 | pixel-exact | pixel-exact against distributed reference PNG |
| Controlled commercial images | retained 13/14 reference agreement | all **42** GBB before/after/repeat images byte-identical to the retained checkpoint |

The commercial check freshly runs nine local titles at fourteen controlled
capture points, including Shantae, Dragon Warrior Monsters 2 and Bionic Commando.
Bionic's known two pixels remain unchanged. Old reference screenshots from `/tmp`
were unavailable, so 13/14 is the **retained** independent-reference result, not
a claim of a new live SameBoy commercial run. `commercial/report.json` explicitly
records `fresh_sameboy_comparison: false`; no approved-baseline file is touched.

The complete available broad selection has **332 tests**. Raw initial run:
**318 passed, 3 network skips, 11 failures**. Besides the seven unchanged historical
SGB/audio failures and two new strict physical-contract groups, one pixel-access
group hit its existing 60-second limit under concurrent load and one object-access
group read the old runtime source pin. A sequential targeted rerun, with the same
time limits and refreshed identity-only metadata, passes both (22.74 / 24.92 s).
All six source-provenance groups also passed independently. Effective combined
result: **320 passed, 3 skipped, 9 failed**. This remains a failing suite: the two
strict groups each expose six primary and two POST mismatches in addition to the
seven historical audio failures. No assertion, timeout or expected result is
weakened. Three skipped network tests cannot acquire their required networking in
this environment; they retain their existing skip behavior.

Historical failures, still present with identical assertion text and exposed PCM
digests compared against the preserved HALT/TIMA checkpoint:

* `gameboy_sgb_host_local_titles`
* `gameboy_sgb_host_combined_local_titles`
* `gameboy_snes_apu_audio_engine_local_titles`
* `gameboy_sgb_local_native_frame_replay`
* `gameboy_sgb_local_native_ppu_dma_replay`
* `gameboy_sgb_local_native_host_bus_replay`
* `gameboy_sgb_local_native_reference_clock_replay`

No audio implementation or expectation is investigated or changed. Broad and
rerun records are `broad.log`, `broad.xml`, `native-rerun.log`, `native-rerun.xml`.


The first ASan/UBSan selection ran thirty groups: **25 passed**, the two strict
physical groups failed the same measured assertions, and three groups timed out
under concurrent load (FF55 C/E boot groups at 180 s; VBlank probe at 120 s).
A sequential eight-group follow-up passed all eight at their **unchanged** limits:
FF55 C/E 81.12/82.80 s, VBlank 93.37 s, plus the five checkpoint groups outside the
initial selection. Across **35 distinct groups: 33 pass, 2 strict physical groups
fail**, with **no sanitizer findings**. All twenty previously validated sanitizer
contracts pass. The existing 128-case timer/HALT contract also passes under
sanitizers (990.24 s in the initial contended run). No timeout was raised.

Raw and follow-up reports are `asan.log/.xml` and `asan-followup.log/.xml`;
`sanitizer-selection.json` lists all 35 exact CTest names. To reproduce, configure
`GAMEBOY_BUILD_TESTS=ON`, `GAMEBOY_BUILD_SDL=OFF`,
`GAMEBOY_ENABLE_SANITIZERS=ON`, build, and run those names serially with
`ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1`. The two remaining
physical contracts deliberately return nonzero. Final Python evidence/negative
report-validation tests and `py_compile` pass; `git diff --check` passes.

#### Working-tree inventory and remaining decision

The final work remains **uncommitted and unstaged**. HEAD is still `c1d2e70`.
There are thirty dirty tracked/untracked paths: eighteen were already present;
fifteen incoming paths remain byte-identical, while CMake and these two guides
are extended/updated. The incoming accuracy document is preserved verbatim as a
prefix. The six pre-existing research files, including the pixel-output hardware
witness and three-switch probe, are unchanged. All 26 original V1 suite assets
and the original V2 suite assets retain their archived hashes.

Changes made by this task are:

* Production: `src/memory_bus.cpp`, only the FF55 active-cancellation count latch.
* Tests/build: `CMakeLists.txt`, `tests/cgb_ff55_cancel_contract_tests.cpp`,
  `tests/cgb_io_stack_physical_tests.py`. Existing assertions are untouched.
* Evidence/tooling: `scripts/cgb_io_stack_observations.py`, the new physical JSON
  under `tests/fixtures/hardware/`, and that directory's `README.md`.
* Six one-line runtime-source pins under `tests/fixtures/external-reference/`,
  listed above; no observed or expected hardware values change.
* Documentation: this appended accuracy section and `docs/cgb-io-stack-hardware.md`.

Preserved incoming changes also include the IO-stack generator/result/boot/
comparison tools, owned-image identity fixture, existing IO-stack tests, full-boot
observer/build extensions and research phase tools. They are not discarded or
silently attributed to the cancellation fix. Generated traces, source-copy
experiments, ROMs, public corpus, private-input hashes and test reports stay in
ignored build directories; none is staged. The final structured inventory is
`build-cgb-io-stack-physical-review/final-audit.json`.

No speculative DMA/IRQ scheduling candidate is adopted. Physical references
remain strict, including the six unresolved primary triplets and two POST
sequences per software profile. Priority for further work is an independent
inactive-FF55 high/low-write witness with destination markers, then a controlled
pending-HDMA/IRQ phase sweep that can discriminate the three currently equivalent
pre-write placements. Preserve the current suite and collect repeats/original
photographs with binary/checksum and console provenance. This is a bounded
status correction and an explicit unresolved-arbitration record, not a completed
hardware-accuracy resolution.


The investigation is paused for release preparation. Continue from the
[durable IO-stack checkpoint](cgb-io-stack-continuation.md), which preserves
the full physical table, reproduction commands and parked scheduling experiments.


## 2026-10-25 — Release-relative SGB regression repair; IO-stack work stays parked

The [0.36.5 release-regression audit](release-regressions-0.36.5.md) replaces the
assumption that seven audio failures were acceptable historical release behavior.
They predated GDMA work, but fresh isolated **published v0.36.1 passes all seven**.
Fresh `f38d070` and RC2 runs fail their unchanged pins; the adjacent `4039af7`
passes native replay and complete SGB1/SGB2 host/restore tests. The first bad
startup change applied synthetic DMG/CGB WRAM to `cold-sgb-v1`. A controlled
first-bad build restoring only SGB cold WRAM recovers the native WAV pin.

Local `9421213` restores that playback input in `initialize_sgb_power_on()`,
including ICD resets, and adds a cold-state assertion which fails against RC2.
DMG/CGB RAM patterns, CPU/timer/DMA/APU timing, battery storage and save-state v49
are unchanged. All seven original audio tests now pass, including complete host,
combined/scalar, reusable APU and four native replay paths. Six reference JSON
changes update only the runtime MemoryBus source digest; all historical hashes,
hardware observations, expected data and ROM identities remain unchanged.
This is a deterministic profile compatibility repair, not a measured SGB SRAM
image or a claim that the original PCM difference was a DSP arithmetic defect.

The separate 05-N/15-D LCDC outcome loss is bracketed at `7e04c21` → `fb9f694`,
well before HALT retirement `83a61da`. Read-only step traces show the older core
transferring while still halted (normal-speed step 40: 40 clocks/dot 292/00/5A;
new 4 clocks/dot 256/01/00). The older final field agreement is fortuitous:
its Mealybug hardware table is only 20/40, versus 40/40 after gating, on both
profiles. Correct pending-HDMA/IRQ/LCDC resumption remains unqualified. No parked
schedule is adopted, no HALT gating is reverted, and the physical assertions
remain strict. The physical console revision and photographed binary identity
remain unknown; original photographs remain external evidence.

Fresh qualification: **346/348 passes, two unchanged physical groups fail,
zero skips** (331 native + seven audio + ten portable SDL cases). Public
conformance is 168/168; explicit external audio gate 1/1; selected ASan/UBSan is
35/37 with leaks enabled, the same physical failures and no sanitizer findings.
All 28 genuine v46–48 snapshots replay; v49 round trips and conservative legacy
restoration remain unchanged. Live HDMA/GDMA remains 16/16 and 6/6,
LY153/LYC 288/288 and 24/24, timer/HALT matrices 96/96 and 136/144,
hardware HDMA/HALT 56/73 per profile and Mealybug HALT/HDMA 40/40.
CGB Acid2 is exact; fourteen fresh commercial images are unchanged, retaining
13/14 independent-reference agreement and the untouched Bionic frontier edge.
These do not replace unavailable strict approved-baseline validation.

The audit links exact commands, first-bad/positive controls, full raw test logs,
source hashes, packaged Linux/native Windows checks and the final artifact
validation report under `build-release-regression-0.36.5/`. Six incoming research
paths remain byte-identical. The deferred three-switch, pixel-output and IO-stack
experiments stay outside production. No publication or NAS action is performed.

## 2026-10-26 — IO-stack investigation resumed; discriminating hardware witnesses

The user's instruction supersedes the release-preparation pause. The
[resumed investigation report](cgb-io-stack-resumed-investigation.md) records
all twenty unchanged V1 results and hashes, separate primary/POST observations,
read-only bounded traces, fresh historical controls and full validation.
No production timing correction is adopted without discriminating evidence.

Current full-boot GBB remains 14/20 primary triplets per profile; SameBoy is
18/20 and also fails physical FF55 IRQ active. The same six primary and two
POST comparisons remain unresolved per profile. The unknown physical revision,
one photographed execution per test, unavailable original photographs and
unverified photographed binary identity remain explicit limitations.

Three isolated pre-write HDMA schedules still give identical final observations
while their first DMA source reads differ: +636/+644/+652 normal-speed and
+576/+580/+584 double-speed normalized ticks. No one schedule is thereby
hardware-qualified. Current IRQ entry omits the normal opcode path's pending
HDMA consumption before side-effecting stack writes. Inactive FF55 additionally
drains newly armed GDMA before the low FF54 write. These are confirmed GBB
paths; the hardware-correct arbitration boundary remains undetermined.

Fresh detached `7e04c21`/`fb9f694` comparisons reproduce LCDC agreement lost
when HDMA during HALT was suppressed. Reverting that behavior would again lose
20 of 40 Mealybug observations on each profile. HALT retirement `83a61da` is
not the first bad change. The supported gating and SGB cold-RAM repair remain.

The separately versioned [sixteen IO-pair ROMs](cgb-io-pair-hardware.md) are
complete at `build-cgb-io-stack-resume/hardware-suite-v2/`. They compare IRQ,
PUSH, separate stores and low-first stores with the same 01C0 byte pair at both
speeds, distinct source blocks and separate destination markers. All headers,
checksums and entry points validate. GBB and SameBoy each pass 32/32 full-boot,
repeat, observation-guard and pixel-level display qualifications. Clean committed
tool dependencies reproduce the exact pinned bytes. No physical expectations
are generated and no new physical execution is claimed. Start with inactive
PUSH 02-N/10-D, then the matching controls; photograph all fields and POST.

Fresh established qualification remains 346 passed / two strict physical groups
failed, no skips. The added generator contract passes, giving a union of
**347/349**, with the same failures. Seven repaired SGB/audio cases are 7/7;
public conformance 168/168. Selected ASan/UBSan remains 35/37, leaks enabled,
the same physical failures and no findings. Genuine v46–48 snapshots are
28/28; native v49/replay contracts pass, without serialization changes.
Timer/HALT matrices are 96/96 and 136/144; live HDMA/GDMA 16/16 and 6/6;
LY153/LYC 288/288 and 24/24; hardware HDMA/HALT 56/73 and Mealybug HALT 40/40
per profile. Gambatte is 53/63 and 20/22; AGE expanded 5/18, original 2/8.
Acid2 is exact. Fourteen commercial images remain unchanged, retaining 13/14
reference agreement; this is not a fresh SameBoy or strict approved-baseline run.
The approved private baseline and serialized runner prerequisites are absent.

New production behavior is blocked on the discriminating physical measurement;
release qualification remains blocked, not waived. No candidate, push, tag,
deployment, baseline change or remote workflow is created. Diagnostic/evidence
work is preserved separately from unqualified production hypotheses.

## 2026-12-12 — CGB interrupt stack and VRAM DMA arbitration

SameBoy 1.0.3 (`208ba4afabffab9edde416f2dbb8ae459e34adb8`) guides the
arbitration change while further console measurements are pending. The previous
investigation preserved the physical V1 results, including the active FF55 case
that SameBoy misses. The original ROMs and physical fixture still supply the
strict acceptance criteria.

When a pending HDMA block survives HALT, interrupt entry now gives it the bus
after the first entry machine cycle, before the return address reaches the I/O
registers. This is the slot corresponding to the resumed fetch used in the
IME-off path. The earlier experiments established that all three tested
placements produce identical V1 active outcomes. This fix uses the existing
resume boundary. V1 measurements cannot resolve the exact first DMA read cycle.

A high stack write can request GDMA through FF55. The CPU now lets the low stack
write complete before the transfer starts, so FF54 can set the destination.
The two writes share this rule in interrupt entry, PUSH, call and restart.
Separate stores and the existing `LD [a16],SP` timing retain their individual
bus behavior. The CPU holds the start locally inside the stack operation. Once
control returns to the host, the existing DMA state describes the entire pending
transfer. Save format v49 and all 28 saved v46–48 replay checks pass. The new
PUSH regression exercises both speeds, distinct source and destination bytes,
and restoration at the pending GDMA boundary. It fails on the previous core.

| Original V1 case (both speeds and profiles) | GBB before | GBB after / recorded physical result |
| --- | --- | --- |
| FF55 IRQ active | `81/00/91` | `81/5A/91` |
| FF55 IRQ inactive | `FF/5A/91` | `FF/00/91` |
| LCDC IRQ active | `01/00/01` | `00/5A/01` |

Values are immediate FF55, VRAM[9000] and LCDC reads. Separately, the normal
inactive IRQ POST reads `00 5A 5A` and double speed reads `00 00 5A` in the
original order 9000/90A0/90B0. The remaining fourteen primary results per
profile are unchanged. Both strict contracts pass with the original fixture.
Full boot reproduces all 20 primary and both POST observations on each emulated
profile. The recorded physical console revision is unknown.

A guarded emulator trace places the first resumed HDMA source read at
+644 half-dot ticks in normal speed and +580 in double speed, relative to
DIV-reset instruction acceptance. In the inactive IRQ case the FF54 write
moves from +800/+720 to +664/+588. The first subsequent DMA write goes to
90A0/90B0 at +672/+596. Instrumented and uninstrumented end states agree.

The V2 suite finishes all 32 full boots on the revised core. Twenty-eight
ROM/profile pairs agree with SameBoy for the primary and POST fields. The four
active FF55 IRQ pairs retain GBB's `81/5A/91`; SameBoy produces `FF/00/91`.
The V2 ROMs have no recorded physical results. The expanded timer/HALT matrix
improves from 136/144 to 140/144 with the same four active-FF55 differences.
Mealybug HALT remains 40/40 per profile, the separate timing table remains
41/48, and the Gambatte HDMA/HALT selection remains 56/73 per profile with the
same values. All fourteen bounded commercial captures are byte-identical to
the previous local comparison. The public conformance selection passes 168/168.
The established native selection passes 331/331, Linux SDL checks pass 10/10,
and the seven title-audio and replay tests pass 7/7. The witness generator
contract brings the local qualification union to 349/349. CGB Acid2 is
pixel-exact. The selected ASan/UBSan contracts pass 37/37
with leak detection enabled after an isolated VBlank probe rerun. Its initial
120-second timeout is preserved in the first log. The rerun completes in 53
seconds with the original limit.

Reproduce the strict contracts and the stack write regression with:

```sh
ctest --test-dir build-cgb-io-stack-fix --output-on-failure -R '^gameboy_(cgb_io_stack_physical_cgb-[ce]_contract|gdma_contract|hdma_eligibility_contract)$'
```

Full-boot reports, probe comparisons, CTest logs and raw measurements are under
`build-cgb-io-stack-fix/`. The public workflow pause is independent of the CGB
contracts. `GBB_PRIVATE_ROM_REGRESSION=true` enables private dispatch for main
and releases. With the variable unset, the release workflow records the pause,
verifies the tag commit and checks all matching platform builds and assets.
