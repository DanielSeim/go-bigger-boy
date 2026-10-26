# CGB IO-stack investigation resumed, 2026-10-26

The investigation was resumed explicitly before further release preparation.
Starting HEAD is `ffaa145793bce5768da692c93a04f60f47ebf120`, branch `main`.
**No production correction is justified yet. The six primary discrepancies and
separate POST discrepancies remain release blockers.** No new candidate, gate
waiver, remote action or baseline update is made.

## Preserved evidence and source

The six incoming research paths in the [continuation checkpoint](cgb-io-stack-continuation.md)
remain byte-identical. `build-cgb-io-stack-resume/starting-state.json` records their
hashes. Production `src/` and `include/` are unchanged. In particular, `9421213`
(SGB cold WRAM), `57746ab` (FF55 status), `83a61da` (HALT retirement/v49), and
`fb9f694` (HDMA HALT gating) remain applied. New work consists of owned witness
ROM generation, validation, diagnostic evidence and documentation.

The immutable physical fixture remains
`tests/fixtures/hardware/cgb-io-stack-v1-unknown-revision.json`, SHA-256
`53a1de2ab5389f715f2e93127bd5a070aa6354f8845b5d1d9c71ceab1541e27b`.
All twenty original V1 images passed header and manifest checks without
regeneration. Their hashes match the fixture's **intended suite association**.
Photographs do not independently establish executed binary identity. Originals
were not found here; they remain external evidence, with the supplied
transcription, one reported completed run per image and an unknown CPU revision.
No revision or repeatability is inferred from emulator agreement.

The [durable evidence directory](research/cgb-io-stack-resume/) contains compact
before/after/reference observations, bounded trace event summaries and hashes,
historical comparisons and validation. Raw JSONL, JUnit XML, stdout/stderr and
all source-copy experiments are retained under `build-cgb-io-stack-resume/`.
Earlier red runs and three archived schedules in
`docs/research/cgb-io-stack-checkpoint/` are untouched.

## All twenty unchanged V1 observations

Each row below was freshly executed through a full boot in GBB and SameBoy, on
both CGB-C and CGB-E software profiles. The primary triplets agree between those
profiles, but that does not identify the physical unit. The before/after columns
are identical because production remains unchanged. These are immediate,
sequential CPU reads of **FF55 / VRAM[9000] / LCDC**. Complete per-profile data,
ROM hashes and photograph mappings are in [v1-comparison.json](research/cgb-io-stack-resume/v1-comparison.json).

| ID | Physical | GBB before | GBB after | SameBoy | Photograph |
|---|---|---|---|---|---|
| 01-N | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_121416.jpg |
| 02-N | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | 20261025_121437.jpg |
| 03-N | 81 / 5A / 91 | 81 / 00 / 91 | 81 / 00 / 91 | FF / 00 / 91 | 20261025_121133.jpg |
| 04-N | FF / 00 / 91 | FF / 5A / 91 | FF / 5A / 91 | FF / 00 / 91 | 20261025_121158.jpg |
| 05-N | 00 / 5A / 01 | 01 / 00 / 01 | 01 / 00 / 01 | 00 / 5A / 01 | 20261025_121312.jpg |
| 06-N | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | 20261025_121335.jpg |
| 07-N | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_121503.jpg |
| 08-N | 81 / 5A / 01 | 81 / 5A / 01 | 81 / 5A / 01 | 81 / 5A / 01 | 20261025_121223.jpg |
| 09-N | 81 / 5A / 91 | 81 / 5A / 91 | 81 / 5A / 91 | 81 / 5A / 91 | 20261025_121248.jpg |
| 10-N | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 20261025_121356.jpg |
| 11-D | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_120954.jpg |
| 12-D | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | 20261025_121024.jpg |
| 13-D | 81 / 5A / 91 | 81 / 00 / 91 | 81 / 00 / 91 | FF / 00 / 91 | 20261025_120629.jpg |
| 14-D | FF / 00 / 91 | FF / 5A / 91 | FF / 5A / 91 | FF / 00 / 91 | 20261025_120658.jpg |
| 15-D | 00 / 5A / 01 | 01 / 00 / 01 | 01 / 00 / 01 | 00 / 5A / 01 | 20261025_120823.jpg |
| 16-D | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | 20261025_120846.jpg |
| 17-D | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_121052.jpg |
| 18-D | 81 / 5A / 01 | 81 / 5A / 01 | 81 / 5A / 01 | 81 / 5A / 01 | 20261025_120724.jpg |
| 19-D | 81 / 5A / 91 | 81 / 5A / 91 | 81 / 5A / 91 | 81 / 5A / 91 | 20261025_120758.jpg |
| 20-D | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 20261025_120912.jpg |

GBB remains **14/20 per profile**, SameBoy **18/20**. SameBoy also disagrees
with physical FF55 IRQ active. Neither reference output nor these agreement
counts establish overall hardware accuracy.

POST is separately read after cancellation/LCD recovery, ordered **9000,90A0,90B0**:

| ID | Physical primary VR | Physical POST | GBB POST, unchanged | SameBoy POST |
|---|---|---|---|---|
| 04-N | 00 | 00 5A 5A | 5A 00 00 | 00 5A 5A |
| 14-D | 00 | 00 00 5A | 5A 00 00 | 00 00 5A |

Do not replace primary VR=00 with a late marker. V1 uses the same 5A source
byte throughout, so it cannot identify every transferred byte or block index.
The A9/B0 return-PC low-byte difference also changes the destination between
speeds independently of CPU timing.

## Confirmed software paths; unresolved hardware arbitration

The read-only, bounded observer was run against fresh source copies of current
HEAD. Every case's observed/repeated/plain/unmodified final state, clock count
and stored observations agree. The full-boot mapping overlay is isolated; no
production mapping, CPU schedule or timer constant changes.

Normalized timestamps below are **emulator half-dot clocks relative to the
DIV-reset instruction observer**, not direct physical bus measurements. Both
software profiles give these timings. The old discarded-fetch comparison is
reference evidence, not proof that a particular physical bus read occurred.

| V1 scenario | Normal-speed first relevant accesses | Double-speed accesses | Confirmed GBB consequence |
|---|---|---|---|
| FF55 IRQ active | high write FF55=01 at +656, low FF54=A9 at +664 | +584 / +588, low=B0 | No source read before cancellation; qualified HALT opportunity is cleared |
| FF55 IRQ inactive | FF55=01 +656, first source +660, first VRAM commit +664, low FF54=A9 delayed to +800 | +584 / +588 / +592 / +720 | Newly armed GDMA drains before the second stack write; 9000 already contains 5A |
| LCDC IRQ active | FF40=01 +656, FF3F=A9 +664 | +584 / +588 | LCD disable clears the unconsumed opportunity before any block executes |

`Cpu::step()` qualifies a pending opportunity on HALT exit, then calls
`Cpu::service_interrupt()` for IME-enabled dispatch. The normal opcode path
calls `resume_hblank_dma()` after its fetch; the interrupt path does not.
FF55 and LCD-off writes clear the saved grant. This precisely identifies why
GBB misses the active cases. It does **not** establish the correct first DMA
read clock during interrupt entry.

The inactive case is different. The high-byte stack write arms GDMA.
`Cpu::idle()` invokes `wait_for_gdma()` before the low-byte cycle, and
`MemoryBus::write_hdma_register()` rejects writes during active transfer phases.
Current GBB thus cannot relocate the initial bytes via FF54 before copying.
The physical immediate and POST values require a different externally visible
ordering, but do not uniquely distinguish a deferred start, a CPU write already
in flight, or a different register-sampling boundary. Applying a generic
paired-write rule or an IRQ-only exception now would select an unqualified
mechanism. No such production experiment is adopted.

Fresh source-copy runs of the existing three hypotheses confirm the ambiguity:

| Hypothesis, never production | First normal-speed source read | First double-speed source read |
|---|---|---|
| IRQ start | +636 | +576 |
| After first IRQ machine cycle | +644 | +580 |
| Before high stack write | +652 | +584 |

All three yield the same high/low stack-write times (+728/+736 normal,
+652/+656 double) and the same stored active FF55/LCDC primary outcomes. They
leave inactive FF55 wrong. Moving a block among these otherwise commuting idle
slots cannot be qualified by the final values alone. Their exact source copies,
plain/observed executables and raw traces remain in
`build-cgb-io-stack-resume/variants/` and `traces/`. The original patch proposals
remain in the older checkpoint; none is applied or committed as a fix.

The available Gambatte destination-write tests exercise ordinary instruction
boundaries; their reporter PUSH instructions do not make them FF55/FF54 stack
arbitration tests. The relevant Mealybug and public HALT/DMA observations remain
required controls. [Pan Docs](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md?plain=1)
describes DMA suspension and resumption at HALT, but does not specify the paired
stack-write boundary needed here. No reference implementation code was copied.

## Historical LCDC control

Detached worktrees at `7e04c21` and `fb9f694` were created without touching the
working tree. Their core sources and headers were checked against the retained
builds before freshly linking the boundary and Mealybug probes. The first
normal-speed differing step is still halted: old returns 40 CPU clocks and
reaches LY1/dot292 with FF55=00/VRAM=5A; new returns 4 and reaches dot256 with
01/00. In double speed the analogous values are 72/dot288 versus 4/dot254.
The old implementation starts HDMA during HALT, explaining its later LCDC
triplet agreement. Mealybug is **20/40 before, 40/40 after, on both profiles**.
Reverting `fb9f694` is therefore not a valid repair. HALT retirement `83a61da`
is later and is not the origin of this change.

## Prepared discriminating hardware suite

The [IO-pair V2 guide](cgb-io-pair-hardware.md) documents sixteen original ROMs,
eight scenarios at each speed. Output is
`build-cgb-io-stack-resume/hardware-suite-v2/`, with manifest, SHA256SUMS,
blank physical-results template, guide and separate emulator predictions.
The new identity fixture `tests/fixtures/cgb-io-pair-hardware-v2.json` pins every
image without inventing physical expectations.

Both speeds use HALT at 01BF and the same 01C0 pair: IRQ return PC or BC for
PUSH. Inactive IRQ/PUSH, separate high-then-low stores and low-first
`LD [FF54],SP` distinguish a general paired-write boundary from an IRQ-specific
one. Active FF55 and LCDC IRQ/PUSH pairs test whether the same distinction
explains their side effects. Distinct source markers 5A/6B replace V1's constant
source. New POST addresses are **9000,90C0,90D0**, not V1's A0/B0.

All sixteen headers, logo, ROM-only/CGB metadata, checksums, entry points,
section overlap checks, timing bytes and identity pins pass. Clean committed
tool dependencies produce identical bytes, independently of the six incoming
research modifications. Both emulators complete **32/32 ROM/profile full boots,
repeats, primary-only guards and pixel-exact readable result screens**. These
are real full boot-image executions, with private images supplied locally and
never packaged. GBB's extended CGB boot window is a source-copy observer adapter;
production behavior is untouched. SameBoy is pinned to 1.0.3,
`208ba4afabffab9edde416f2dbb8ae459e34adb8`.

These are predictions at both speeds/profiles, not physical expected values:

| V2 scenario | GBB primary | SameBoy primary | GBB POST | SameBoy POST |
|---|---|---|---|---|
| Inactive IRQ | FF/5A/91 | FF/00/91 | 5A 00 00 | 00 5A 6B |
| Inactive PUSH | FF/5A/91 | FF/00/91 | 5A 00 00 | 00 5A 6B |
| Inactive separate stores | FF/5A/91 | FF/5A/91 | 5A 00 00 | 5A 00 00 |
| Inactive low-first word store | FF/00/91 | FF/00/91 | 00 5A 6B | 00 5A 6B |
| Active FF55 IRQ | 81/00/91 | FF/00/91 | 00 00 00 | 00 5A 6B |
| Active FF55 PUSH | 81/5A/91 | 81/5A/91 | 5A 00 00 | 5A 00 00 |
| Active LCDC IRQ | 01/00/01 | 00/5A/01 | 00 00 00 | 5A 00 00 |
| Active LCDC PUSH | 00/5A/01 | 00/5A/01 | 5A 00 00 | 5A 00 00 |

Start physical execution with **02-N / 10-D (inactive PUSH)**, then corresponding
IRQ/store/low-first controls. Record the complete screen and distinct late
markers, preferably from repeated cold launches. If PUSH relocates the transfer
like IRQ, that supports a general paired-write boundary; if not, an IRQ-specific
mechanism remains plausible. No outcome is assumed. The active pairs provide
separate controls. This suite does not guarantee distinguishing all three
internally different pre-write schedules: another independently qualified
indirect observable or external bus measurement may still be necessary.

## Regression and save-state results

Production is unchanged, so fresh runs reuse the verified current-HEAD core
builds, not hypothetical scheduler binaries. GCC15.2 Release/IPO and the existing
Ubuntu24.04 GCC13.3 portable build are distinguished in the machine report.
Python is 3.14.4 and CMake/CTest 4.2.3. The new headless CMake test also runs
against clean committed generator dependencies.

| Selection | Starting checkpoint | Fresh result |
|---|---|---|
| Established qualification union | 346 pass, 2 fail, no skips | Same; plus one new generator contract passes: **347 pass / 2 fail / 349 total** |
| Seven repaired SGB/audio cases | 7/7 | **7/7**, unchanged assertions and private inputs |
| Selected ASan/UBSan | 35 pass / 2 physical failures | Same, no findings; leaks enabled |
| Public conformance | 168/168 | 168/168 |
| Previous physical HALT/TIMA | 12/12 per profile | Physical contract passes; no changed fixture |
| Original / expanded timer-HALT | 96/96 / 136/144 | Same |
| Live HDMA / GDMA | 16/16 / 6/6 | Same |
| LY153 / LYC | 288/288 / 24/24 | Same |
| Hardware-derived HDMA/HALT | 56/73 per profile | Same |
| Mealybug HALT / timing | 40/40 / 41/48 per profile | Same |
| Gambatte original / VBlank | 53/63 / 20/22 | Same bytes and focused cycle counts |
| AGE expanded | 5/18 | Same identifiers, verdicts and observations; original 2/8 retained |
| Genuine v46/v47/v48 snapshots | 16+4+8 pass | All 28 pass |
| CGB Acid2 | Pixel-exact | Pixel-exact distributed reference |
| Controlled commercial images | 13/14 retained reference agreement | Fourteen fresh images unchanged; no fresh SameBoy rerun |
| Portable SDL UI/performance/visual | 10/10 | 10/10; native performance/visual cases also pass |

The two strict failing groups remain
`gameboy_cgb_io_stack_physical_cgb-c_contract` and
`gameboy_cgb_io_stack_physical_cgb-e_contract`. Their six primary and separate
POST failures are not skipped, weakened or relabeled. There are no new
production regressions. Public/reference research failures remain visible in
reports; no passing summary is substituted for them.

ASAN_OPTIONS is `detect_leaks=1:halt_on_error=1:strict_string_checks=1`;
UBSAN_OPTIONS is `halt_on_error=1:print_stacktrace=1`. This is the existing
**37 selected contracts**, not every project test under instrumentation. The
new pure-Python generator test is not sanitizer-instrumented.

Save-state **v49 is unchanged**; no new execution state or speculative scheduling
semantics are introduced. Native v49 round trips, DMA/HALT/interrupt replay and
malformed-state contracts pass. Genuine v46/47/48 payload preservation and
conservative default checks pass; missing historical recognition/opportunity
fields still cannot imply exact replay of information never stored. Nothing
claims older GBB can read v49.

Strict approved private validation cannot run: the approved baseline repository
and `baselines/frame-sha256.json`, `/staging`, serialized private-runner
transaction environment, service credentials and originating public-run
identity are absent. Local commercial images and audio inputs do not replace
that gate. No NAS transaction, deployment or private gate code was touched.

## Reproduction and next action

```sh
python3 scripts/cgb_io_stack_hardware.py --validate-suite build-cgb-io-stack-hardware/hardware-suite-v1
python3 scripts/cgb_full_boot_build.py --core-build build-release-regression-0.36.5/native --output-dir build-cgb-io-stack-resume/full-boot --io-stack
# Use a NEW output directory; original evidence must not be overwritten.
python3 scripts/cgb_io_stack_boot_check.py --adapter build-cgb-io-stack-resume/full-boot/gbb_cgb_io_stack_boot --suite build-cgb-io-stack-hardware/hardware-suite-v1 --output NEW-V1-GBB --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin
python3 scripts/cgb_io_stack_observations.py --report NEW-V1-GBB/report.json --output NEW-V1-PHYSICAL.json
python3 scripts/cgb_io_pair_hardware.py --suite-output NEW-IO-PAIR-SUITE
python3 scripts/cgb_io_pair_hardware.py --validate-suite NEW-IO-PAIR-SUITE
python3 scripts/cgb_io_pair_boot_check.py --adapter build-cgb-io-stack-resume/full-boot/gbb_cgb_io_stack_boot --suite NEW-IO-PAIR-SUITE --output NEW-PAIR-GBB --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin
python3 scripts/cgb_io_pair_boot_check.py --core sameboy --adapter build-cgb-io-stack-physical-review/sameboy-io-stack-boot-final --suite NEW-IO-PAIR-SUITE --output NEW-PAIR-SAMEBOY --boot-c roms/cgb_boot.bin --boot-e roms/cgbE_boot.bin
python3 tests/cgb_io_pair_hardware_tests.py
ctest --test-dir build-cgb-io-stack-resume/generator-cmake -R '^gameboy_cgb_io_pair_hardware_contract$' --output-on-failure
ctest --test-dir build-release-regression-0.36.5/native --tests-from-file "$PWD/docs/research/cgb-io-stack-resume/native-selection.txt" --output-on-failure
ctest --test-dir build-release-regression-0.36.5/native --tests-from-file "$PWD/docs/research/cgb-io-stack-resume/seven-audio-selection.txt" --output-on-failure
ctest --test-dir build-release-regression-0.36.5/native -L conformance --output-on-failure
```

The full `qualification-union.txt` also includes ten SDL cases and the new
generator test; use a current SDL-enabled build for that whole list or the
disjoint headless/portable/generator split recorded here. Ubuntu's CTest 3.28
uses the exact-name regular expression of `portable-selection.txt` rather than
the newer `--tests-from-file` flag. Missing tests must not be
silently counted as passes. The original selected names, raw JUnit hashes and
37 sanitizer names are preserved alongside the evidence. For full boot,
caller-supplied private firmware is required; it is not an artifact dependency
shipped to users. `run-live-references.py`, `portable-captures.py` and the legacy
witness sources/commands in the ignored evidence roots retain exact current
local reproduction details.

The dependent production correction remains blocked on discriminating physical
execution. Complete witness ROMs, a blank template and a concise guide are ready;
no new measurement is fabricated and no experimental schedule is committed.
After hardware resolves the write-pair question, qualify the general transition,
add before/after replay coverage, and rerun the strict gates. Release qualification
and mandatory private validation still follow a verified correction, not a new
candidate name for the unchanged failures.

## Local preservation and hardware delivery

Local `d3de10aef98a7388b1d886cc7ffb280c0b739193` preserves the reviewed witness
generator, boot/display qualification tool, sixteen identity pins, four structural
unit tests, headless CMake registration and hardware guide. This is a diagnostic
commit, not a production arbitration fix. The associated evidence/documentation
commit is recorded in Git history and the final local audit. No speculative
CPU/MemoryBus source copy is staged.

The local hardware-only archive is
`build-cgb-io-stack-resume/cgb-io-pair-hardware-v2.zip`, SHA-256
`66d607cffa246405cc1743db7b4b21c3c1c0ab94fe049b2eabff34b90c282611`.
Extraction, all sixteen headers/identities, archive entries and byte equality
were checked. Its 24 files contain only the sixteen owned ROMs, manifest,
checksums, guides, blank physical template, software predictions and qualification
metadata. Private boot images, commercial ROMs, trace executables and
diagnostic-only ROM derivatives are excluded. This is a physical-evidence
collection package, not a new GBB release candidate.
