# CGB IO-stack investigation continuation

**2026-12-12:** SameBoy now guides the arbitration fix while new physical
measurements are pending. The unchanged V1 suite passes all twenty primary and
both POST observations on each emulated profile. See [the fix and validation](accuracy.md#2026-12-12--cgb-interrupt-stack-and-vram-dma-arbitration).
The sections below preserve the pre-fix state, original observations, and
commands for reproducing the earlier failure.

**Resumed on 2026-10-26 at the user's explicit instruction.** This supersedes
the 2026-10-25 release-preparation pause. Release preparation remains blocked on
the strict physical contracts. No experimental IRQ/DMA schedule is applied.
Production retains the hardware-supported FF55 cancellation-status correction.

The [resumed investigation](cgb-io-stack-resumed-investigation.md) records fresh
full-boot comparisons, bounded traces, the historical HALT-gating control and
complete validation. The [sixteen IO-pair witnesses](cgb-io-pair-hardware.md)
are now implemented, structurally validated and software-qualified. Their
physical expectations remain blank; new hardware execution is the dependent
next step, not an approval to adopt a speculative schedule.

## Release regression follow-up

The [0.36.5 regression audit](release-regressions-0.36.5.md) independently
reproduces 05-N/15-D at released and RC2 endpoints. The adjacent transition is
`7e04c21` (passes) → `fb9f694` (fails), before HALT/TIMA `83a61da`. Reverting
that HALT gating would reduce the unchanged Mealybug table from 40/40 to 20/40
per profile. The exact safe IRQ/DMA schedule remains unqualified; none of the
three parked experiments is applied. These are release regressions, not waived
hardware assertions. The SGB cold-WRAM restoration in the release audit is
separate and does not alter CGB arbitration or physical observations.
It is preserved in local commit `9421213`; all seven unchanged private audio
contracts pass. The all-twenty physical records, their ROMs, primary/POST
interpretation and all three parked schedules remain unchanged.

## Resume here

1. Inspect Git status and preserve user work. Read this document, the
   [detailed evidence](accuracy.md#2026-10-25--physical-io-stack-v1-evidence-and-bounded-cancellation-correction)
   and [hardware guide](cgb-io-stack-hardware.md). Check the candidate validation
   report under `build-release-candidate-0.36.5/` before assuming release success.
2. Verify the unchanged V1 suite using its manifest/SHA256SUMS and the ROM hashes
   below. Validate the immutable physical fixture. Do not replace V1 ROMs.
3. Reproduce the passing cancellation contract and failing all-20 physical groups
   using the commands below. Keep raw failures and primary/POST separate.
4. Review the archived scheduling patches as hypotheses, not accepted fixes.
5. Use the separately versioned IO-pair suite in
   `build-cgb-io-stack-resume/hardware-suite-v2/`. Start with 02-N/10-D
   (inactive PUSH), then IRQ, separate-store and low-first controls. Record new
   physical results independently; do not substitute emulator predictions.
   The original V1 ROMs, physical fixture and historical failing outputs remain
   authoritative and unchanged. See the linked guide for all sixteen hashes,
   comparison reports and the blank recording template.

## Implementation and source identities

Starting branch `main`, HEAD `c1d2e70bfc835ca18af380e6a275bddb0344aed3`.
`83a61da` contains the hardware-validated HALT/TIMA correction and save-state v49;
`492e275` / `deb7069` contain exactly-once deferred HDMA and bounded wake probes;
`7e04c21` / `fb9f694` cover DMA wait accounting and suppression during HALT;
`adfa3ec` implements timed HDMA and partial-transfer replay. `57746ab` preserves the validated FF55 correction and replay contract locally.
Subsequent release-preparation commit hashes and the exact build source are
recorded in the candidate manifest.

The new `src/memory_bus.cpp::write_hdma_register` cancellation branch latches the
written length bits in the existing inactive count: **01→81**, preserving 00→80.
Other cancellation values still need physical qualification. CPU/PPU/timer,
interrupt/DMA scheduling and speed-switch constants are unchanged. Save-state
version remains **49**, including supported legacy loads and conservative defaults
for absent HALT phases. Older formats cannot recreate recognition/history fields
that they never stored; older GBB versions need not load v49 states.

## Sources, tests and evidence

* Physical reference: `tests/fixtures/hardware/cgb-io-stack-v1-unknown-revision.json`,
  SHA-256 `53a1de2ab5389f715f2e93127bd5a070aa6354f8845b5d1d9c71ceab1541e27b`.
* Original suite: `build-cgb-io-stack-hardware/hardware-suite-v1/manifest.json`,
  `SHA256SUMS`, twenty `.gbc` files and historical comparison/template.
  `tests/fixtures/cgb-io-stack-hardware-v1.json` pins owned-image identities.
* Generation: `scripts/cgb_io_stack_hardware.py`, `scripts/gb_hardware_rom.py`;
  renderer `scripts/cgb_io_stack_result.py`. Neither V1 bytes nor renderer changed.
* Comparison: `scripts/cgb_io_stack_observations.py`, `scripts/cgb_io_stack_compare.py`,
  `scripts/cgb_io_stack_boot_check.py`; observers `scripts/gbb_cgb_hardware_boot.cpp`
  and `scripts/sameboy_cgb_hardware_boot.c`, opt-in `GBB_IO_STACK_OBSERVER`;
  isolated boot mapping builder `scripts/cgb_full_boot_build.py --io-stack`.
* Regression files: `tests/cgb_ff55_cancel_contract_tests.cpp`,
  `tests/cgb_io_stack_physical_tests.py`, `tests/cgb_io_stack_hardware_tests.py`.
* Previous twelve-case evidence: `tests/fixtures/hardware/cgb-halt-tima-v2-unknown-revision.json`;
  V2 binaries `build-cgb-hardware-header-review/hardware-suite-v2/`;
  generator `scripts/cgb_tima_halt_boundary_probe.py`,
  `tests/cgb_physical_halt_tests.py`, `tests/cgb_halt_entry_contract_tests.cpp`.
* Complete local evidence: `build-cgb-io-stack-physical-review/` with
  `starting-state.json`, `incoming/`, `pre-change-binaries.json`, `final-audit.json`,
  `before-gbb/`, `before-sameboy/`, `after-gbb/`, `traces/`, `trace-summary.json`,
  `expanded144-before/`, `expanded144-after/`, `variants/`, raw XML and test logs.
* Durable owned-data subset: [checkpoint directory](research/cgb-io-stack-checkpoint/).
  `physical-before-after.json` preserves every separate speed/profile/software
  result; original `red-physical.log`, `red-physical-cases.json`,
  `red-cancel-contract.log` preserve failures. `SHA256SUMS` pins the archive.
  Rebuild/observer recipes are documentation-only `.txt` files, never built by
  production. They contain no proprietary implementation or firmware.
* The six incoming research paths remain uncommitted and byte-identical:
  `scripts/cgb_phase_probe.py`, `scripts/gbb_cgb_phase_trace.cpp`,
  `scripts/sameboy_cgb_phase_trace.c`, `tests/cgb_phase_probe_tests.py`,
  `scripts/cgb_three_switch_probe.py`, `scripts/cgb_pixel_output_witness.py`.
  A complete durable `preexisting-research.patch` in the checkpoint directory
  records these changes against c1d2e70 (zero context; use `git apply --unidiff-zero`).
  Review and verify the base before applying to a later tree.

Preserve/back up the local raw directory privately; commercial captures and private
inputs are not public release assets. The tracked subset preserves the essential
owned failing evidence if ignored directories disappear. No approved private ROM
baseline is changed or included.

## Physical provenance

One Nintendo Game Boy Color, CPU revision **unknown**, one photographed completed
run per case. Repeated cold launches are unverified. The user reports individually
enlarged, readable images and MEASUREMENT DONE on every screen. Normal KEY1=7E,
double KEY1=FE. Original photographs were not found in accessible workspace,
attachments, Pictures or Downloads; they were not independently inspected, hashed
or archived. Image hashes remain unknown. The withdrawn overlapping-text claim
is not a reason to change the renderer. Local ROM hashes verify the **intended**
suite association; photographs do not independently establish executed binary
identity. Neither shell color nor emulator agreement establishes CPU revision.

## Complete physical table and software comparison

Hexadecimal primary fields are FF55 / immediate CPU-read VRAM[9000] / LCDC.
At each speed the software triplets agree between emulated CGB-C and CGB-E;
full separate profile records are retained in `physical-before-after.json`.
This does not prove hardware revision independence. Counts apply only to these
triplets: GBB **10/20→14/20 per profile**, SameBoy **18/20**. SameBoy also disagrees
with hardware on FF55 IRQ active and must not be used as its expected result.

| ID | Photo | Intended ROM SHA-256 | Hardware | GBB before → after | SameBoy |
|---|---|---|---|---|---|
| 01-N | 20261025_121416.jpg | `6b6b8fecf8348ee53cfef50ec5739268a3b24a1ec655291500a67277c995a3c9` | 00/5A/91 | 00/5A/91 → 00/5A/91 | 00/5A/91 |
| 02-N | 20261025_121437.jpg | `2bca5dddaf82f4cd4fdd4b21cd574d4aa49a45ac78ecb47b5b0fd3eef4d5d1fd` | FF/00/91 | FF/00/91 → FF/00/91 | FF/00/91 |
| 03-N | 20261025_121133.jpg | `6cd08d6e2ac52051a5dbafb1012d60ddfe96ee7471525625098512b406bb5f12` | 81/5A/91 | 80/00/91 → 81/00/91 | FF/00/91 |
| 04-N | 20261025_121158.jpg | `fc58180cfe70c58c566eff3e001fb7d43c34967cbc3b5fa3eec05be51c054fd6` | FF/00/91 | FF/5A/91 → FF/5A/91 | FF/00/91 |
| 05-N | 20261025_121312.jpg | `e51fc20a4531a0b1d3e0703f6834693540bf580790a87bc5ae11a7f483dab089` | 00/5A/01 | 01/00/01 → 01/00/01 | 00/5A/01 |
| 06-N | 20261025_121335.jpg | `5e4ea3db237b9148a6a789fa260740316bca58562ca078acf6eead815c5de11c` | FF/00/01 | FF/00/01 → FF/00/01 | FF/00/01 |
| 07-N | 20261025_121503.jpg | `a63fe2e5052e67f3bf65e4930c4afaea885cec07bc7e3e17dc4d187a7008e19f` | 00/5A/91 | 00/5A/91 → 00/5A/91 | 00/5A/91 |
| 08-N | 20261025_121223.jpg | `43c49ba700969943711cc6e965c7d18e21048ab41db360bd89206144c78f3021` | 81/5A/01 | 80/5A/01 → 81/5A/01 | 81/5A/01 |
| 09-N | 20261025_121248.jpg | `ca45f39a86e3805c20cf1920dad05266623f2e653b9e20a4e759681d21c95616` | 81/5A/91 | 80/5A/91 → 81/5A/91 | 81/5A/91 |
| 10-N | 20261025_121356.jpg | `219ec52838cd5fae93f02d99d1c653819f742259c3a5aa256e4a48dc71f7ad9d` | 00/5A/01 | 00/5A/01 → 00/5A/01 | 00/5A/01 |
| 11-D | 20261025_120954.jpg | `07f467465e814ffa9107d979f7a303a481be8fd4eb69024725022a27f88c93aa` | 00/5A/91 | 00/5A/91 → 00/5A/91 | 00/5A/91 |
| 12-D | 20261025_121024.jpg | `bb1083acc935b91a830088ba85a518ef564c5f42c7380d5b580215f99ac2de50` | FF/00/91 | FF/00/91 → FF/00/91 | FF/00/91 |
| 13-D | 20261025_120629.jpg | `50c2fef50d0bf828ff7cc063b0954ef36504990a7fa39b5c77b101f78d5f0c57` | 81/5A/91 | 80/00/91 → 81/00/91 | FF/00/91 |
| 14-D | 20261025_120658.jpg | `02c27ea4b09a76d8729733d50f597ef38aae7c81b0f480546896065b8e921958` | FF/00/91 | FF/5A/91 → FF/5A/91 | FF/00/91 |
| 15-D | 20261025_120823.jpg | `519f69a7e381315383606fc8094f70161b3136ea44ca969e028c21ff8dfbf790` | 00/5A/01 | 01/00/01 → 01/00/01 | 00/5A/01 |
| 16-D | 20261025_120846.jpg | `8df34308cd728edbaeda2e55ab9adcc97f92fbb1bd92b82394cb39ed3199c93f` | FF/00/01 | FF/00/01 → FF/00/01 | FF/00/01 |
| 17-D | 20261025_121052.jpg | `f9500a1b1d1738b3784f2dfc9c5b0529f6513760d616fa299413b5340b55105a` | 00/5A/91 | 00/5A/91 → 00/5A/91 | 00/5A/91 |
| 18-D | 20261025_120724.jpg | `25107864afd9d47fe5fa6b6b54aed96ab633c58741610e92a59f568a5133df0d` | 81/5A/01 | 80/5A/01 → 81/5A/01 | 81/5A/01 |
| 19-D | 20261025_120758.jpg | `1e1224b0c4f66a2a9be7b2138c7690d2bc5b3a3162165d2bc3108ff465786689` | 81/5A/91 | 80/5A/91 → 81/5A/91 | 81/5A/91 |
| 20-D | 20261025_120912.jpg | `7de8a470cd19a7763c7ca13a7899cc128d0f90a64390a15463c7d82e2d75ed33` | 00/5A/01 | 00/5A/01 → 00/5A/01 | 00/5A/01 |

The immutable fixture maps each ID to its ROM filename/scenario. IDs 01–10 are
normal, 11–20 double, covering the same ten scenarios. Missing secondary values
remain unknown.

## POST remains separate

The unchanged renderer reads **9000, 90A0, 90B0** sequentially after cancellation
and LCD disable, before font/VRAM clear. These late samples never replace primary
VR:00 or establish interrupt-entry memory state.

| ID | Photo | Primary VR | Physical raw POST | GBB before/after POST | SameBoy POST |
|---|---|---|---|---|---|
| 04-N | 20261025_121158.jpg | 00 | 00 5A 5A | 5A 00 00 | 00 5A 5A |
| 14-D | 20261025_120658.jpg | 00 | 00 00 5A | 5A 00 00 | 00 00 5A |

## Confirmed findings and unresolved mechanisms

**Confirmed:** active cancellation forced every count to one, losing the written
low bit. Physical software-write and LCD-off controls independently support 01→81.
Status correction alone does not explain active IRQ VRAM differences.

**Software-traced, exact hardware schedule unresolved:** IRQ dispatch bypasses
the resumed-opcode path that consumes the HALT-qualified HDMA grant; FF55/LCDC
stack writes clear it before handler fetch. Inactive FF55's high stack write
starts GDMA, which GBB completes before the low FF54 write, retaining the old
destination. Physical primary/POST fields discriminate outcomes, not exact bus
cycles. No direct external bus trace exists.

Normal overflow/IF/IRQ callbacks are +624/+632/+632; double +568/+572/+572.
Active IRQ high/low writes are +656/+664 normal, +584/+588 double, with no DMA.
Inactive FF55 DMA source read is +660/+588 before low write +800/+720.
These are normalized half-dot emulator ticks from DIV-reset opcode acceptance,
not physical pin timestamps. The observer is bounded and checked against repeated,
plain-instrumented and unmodified final state hashes.

## Parked experiments — never production fixes

| Schedule | Original local location | Durable patch | Placement |
|---|---|---|---|
| irq-start | `build-cgb-io-stack-physical-review/variants/irq-start/` | `research/cgb-io-stack-checkpoint/irq-start.patch` | before initial IRQ idle |
| irq-after-first-cycle | `build-cgb-io-stack-physical-review/variants/irq-after-first-cycle/` | `research/cgb-io-stack-checkpoint/irq-after-first-cycle.patch` | after first four IRQ idle clocks |
| irq-before-stack | `build-cgb-io-stack-physical-review/variants/irq-before-stack/` | `research/cgb-io-stack-checkpoint/irq-before-stack.patch` | after initial idle, before high stack write |

All three produce 18/20, fixing active FF55/LCDC outcomes while inactive FF55
still differs. All fit available published fixtures; differing first-source
clocks prevent selecting a unique schedule from final fields. The before-stack
candidate reads its first source at +652 normal / +584 double. No candidate is
adopted. `variants/baseline/` is original, `variants/cancel/` cancellation-only.
`traces/{baseline,cancel,irq-before-stack}/` contain the observation guards.
The older naive catch-up experiment that duplicated a block in one HBlank remains
rejected. Do not resurrect it or general interrupt refactoring merely to match
SameBoy. Checkpoint `.txt` recipes record exact original inputs and bounds.

## Exact reproduction and tools

Validated host: CMake 4.2.3, GCC/G++ 15.2.0, Python 3.14.4, C++17 project.
SameBoy 1.0.3 at `208ba4afabffab9edde416f2dbb8ae459e34adb8`, internal ABI 15.
Headless tests need no SDL. Full boot needs lawful private CGB/CGB-E firmware,
which is not supplied. Both emulators start PC0 and require boot handoff, program
completion and pixel-verified result presentation. GBB's missing extended mapping
is isolated in the existing observer overlay, never production.

```sh
cmake -S . -B build-io-resume -DCMAKE_BUILD_TYPE=Release -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build-io-resume --parallel 2
python3 scripts/cgb_io_stack_hardware.py --validate-suite build-cgb-io-stack-hardware/hardware-suite-v1
ctest --test-dir build-io-resume -R '^gameboy_cgb_(ff55_cancel|physical_halt|io_stack_physical.*)_contract$' --output-on-failure
python3 scripts/cgb_full_boot_build.py --core-build build-io-resume --output-dir build-io-full --io-stack
python3 scripts/cgb_io_stack_boot_check.py --adapter build-io-full/gbb_cgb_io_stack_boot --suite build-cgb-io-stack-hardware/hardware-suite-v1 --output build-io-full/results --boot-c /private/cgb.bin --boot-e /private/cgb-e.bin
python3 scripts/cgb_io_stack_observations.py --report build-io-full/results/report.json --output build-io-full/physical-comparison.json
```

The two physical groups fail normally: six primary and two POST assertions per
profile. Do not weaken, skip, relabel or mark WILL_FAIL. Previous broad result:
320 passes / 3 network skips / 7 historical SGB audio failures / 2 physical groups;
sanitizers 33 passes / 2 physical groups, no findings, after unchanged-limit
reruns. Revalidate for any new candidate; retain raw tooling/timeouts separately.

Use the same checker with `--core sameboy` and the reference observer compiled
with `GBB_IO_STACK_OBSERVER` / `GB_INTERNAL`. Retained executable:
`build-cgb-io-stack-physical-review/sameboy-io-stack-boot-final`. Pre-change GBB
observer/library are alongside it, hash-pinned in `pre-change-binaries.json`.
A genuine old rebuild needs old bus source and old library: do not accidentally
link the current bus overlay into a purported before comparison. No firmware
is embedded in the documented builders.

## Next minimal hardware witness — proposal only

In a new versioned suite, compare timer IRQ entry, ordinary PUSH and explicit
high/low stores with initially inactive FF55 and destination markers at
9000/90A0/90B0/90C0. Capture immediate FF55/VRAM/LCDC, source/destination progress,
available stack signature and late POST separately. Include speed and active/
inactive controls. Only then consider a pending-HDMA/LCDC phase sweep; qualify
00/01/02/7F cancellations before/after a block. Do not invent expected physical
values. A hardware-readable indirect timing effect or external bus evidence may
be needed to distinguish the three pre-write schedules. Record cold repeats,
original photographs, exact ROM/checksum/flashcart settings and independently
identified CPU package markings if available; revision may remain unknown.
