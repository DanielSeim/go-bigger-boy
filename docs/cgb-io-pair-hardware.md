# CGB IO write-pair hardware witnesses V2

These sixteen original, bootable ROMs collect **new evidence**, not new expected
hardware results. Keep the existing twenty V1 ROMs and physical transcription
unchanged. No production CPU/DMA timing correction is implied by this suite.

The unresolved question is whether an interrupt entry or ordinary PUSH can finish
its two stack writes before a newly requested GDMA seizes the CPU, and whether
pending HBlank work precedes a side-effecting post-HALT stack write. Existing V1
results constrain these effects but do not uniquely locate a DMA source read
among otherwise commuting interrupt idle cycles. This suite does not claim to
measure that invisible boundary or guarantee distinction of all three schedules.

## Smallest useful comparisons

Both speeds deliberately use **01C0** for the IRQ return PC and the BC value for
PUSH. Thus every high-then-low pair writes **01 to FF55 and C0 to FF54**, or 01 to
LCDC and C0 to FF3F. The normal/double comparison no longer confounds CPU speed
with V1's different low return-PC byte (A9/B0). Write plans are inferred from the
owned instruction sequence; no external bus analyzer is used.

| IDs normal / double | Scenario | Purpose |
|---|---|---|
| 01-N / 09-D | FF55 inactive, timer IRQ | Reproduce IRQ GDMA with the fixed destination byte |
| 02-N / 10-D | FF55 inactive, PUSH BC | Distinguish general paired-stack-write behavior from IRQ-specific scheduling |
| 03-N / 11-D | FF55 inactive, separate LDH stores | Ordinary instruction-boundary control, high then low |
| 04-N / 12-D | FF55 inactive, LD [FF54],SP | Positive destination control: low C0 first, then high 01 starts GDMA |
| 05-N / 13-D | FF55 active, timer IRQ | Pending HBlank work versus cancellation by IRQ |
| 06-N / 14-D | FF55 active, PUSH BC | Same written pair after IME-off HALT wake |
| 07-N / 15-D | LCDC active, timer IRQ | Pending HBlank work versus LCD disable by IRQ |
| 08-N / 16-D | LCDC active, PUSH BC | Same LCDC write through an ordinary stack instruction |

Active separate-store and WRAM-stack controls already exist in V1 and are not
redundantly expanded here. IRQ, PUSH and separate instructions are **not cycle
equivalent**. Comparing them tests a mechanism; it does not establish a sub-cycle
schedule merely from matching final bytes. No hardware values are prefilled.

## Measurement and display

Source 2000..203F has four distinct blocks: 5A, 6B, 7C, 8D. Initially VRAM
9000..90FF is zero. Two-block DMA begins at destination 9000. FF54=C0 can move it
to 90C0. The source markers distinguish relocated source blocks from the untouched
destination. These are first-byte samples; they do not prove that every byte
of a block completed or determine the timing of individual bus cycles.

The immediate fields remain **FF55 / CPU-read VRAM[9000] / LCDC**, in that order.
They are saved before path tagging, diagnostic extensions or rendering. KEY1,
LY/STAT, IF/IE and timer samples follow and are sequential, not a simultaneous
snapshot. **POST 9000 / 90C0 / 90D0** is sampled separately after cancellation
and LCD disable, before graphics memory is cleared. Never substitute POST for
the immediate VR reading. CPU VRAM reads can be blocked in Mode 3.

`PATH=49` records reaching the IRQ capture path; `PATH=4D` records the main path.
`GUARD=A5` is the final stored measurement byte.
These are software completion markers, not observed IO stack bytes. The ROM shows
`MEASUREMENT DONE` after safe display recovery. For an IRQ scenario an unexpected
PATH is important evidence: record it and do not turn it into an assumed PASS.
Do not interpret a blank screen, missing DONE or missing guard as a numeric result.

The setup waits for VBlank before its initial LCD disable, initializes its own
memory/registers, and does not draw text. Padding is only LCD-off, before the LY
wait and DIV-reset epoch. HALT is at 01BF, its successor 01C0 in every image. The
established DIV/TMA/TIMA/TAC/HALT instruction sequence is unchanged. IRQ writes
use SP=FF56 or FF41; PUSH uses the same SP/BC. Separate stores use a safe WRAM
stack. The low-first control sets SP=01C0 and performs no calls/interrupt dispatch
until the renderer restores SP. The result record is C000..C00D, path scratch
C030, display-ready marker C010..C012 and late POST C020..C022.

## Generate, validate and copy

```sh
python3 scripts/cgb_io_pair_hardware.py --suite-output build-cgb-io-stack-resume/hardware-suite-v2
python3 scripts/cgb_io_pair_hardware.py --validate-suite build-cgb-io-stack-resume/hardware-suite-v2
cd build-cgb-io-stack-resume/hardware-suite-v2
sha256sum -c SHA256SUMS
```

Generation refuses invalid headers/checksums, overlaps, changed timing bytes or
missing executable sections. Every image is 32 KiB, ROM-only, CGB-only, with the
project's approved header logo and a normal JP 0150 entry. No boot firmware or
commercial ROM is supplied. `manifest.json` pins filenames/hashes/plans;
`physical-results-template.json` is deliberately blank. Emulator comparisons are
separate predictions and must not be transcribed as physical observations.

Use a compatible flash cartridge, with cheats/patches/auto-resume disabled.
Record its model/firmware and whether its launcher performs normal logo/boot
validation. Cold-launch each image and photograph the **entire** stable screen.
Start with **02-N, 10-D**, then the corresponding low-first and IRQ controls.
Continue with the remaining rows. Prefer two independent cold launches; retain
all inconsistent results and repeat them rather than selecting a preferred run.
Copy the manifest/checksums with your notes so the intended binary is identified.

Transcribe ID, all displayed fields, PATH/GUARD and POST into a copy of the blank
template. Keep the original photographs unchanged, one record per launch.
Leave CPU revision **unknown** unless independently established from the actual
CPU package marking and its provenance. Shell color or emulator agreement is
not revision evidence; opening the console is not required for this suite.

The LCDC cases intentionally disable the LCD during the measured interval, once
per run. Do not run them as continuous stress loops. Reset or power off after
photographing the completed screen. Initial setup and later recovery use safe
VBlank shutdown when the LCD is on; moving the experimental write would change
the question. See the existing [hardware guide](cgb-io-stack-hardware.md).

## What additional evidence can establish

If IRQ and PUSH both relocate an inactive transfer but separate stores do not,
that supports a general paired-write/CPU-suspension boundary. If only IRQ differs,
it points to interrupt-specific sequencing. Partial marker blocks would instead
require examining byte visibility/register sampling. These are conditional
interpretations, **not invented outcomes**. The active pairs test whether the
same distinction explains cancellation and LCD disable or needs a separate fix.

A full bus trace or another independently qualified indirect observable may still
be needed to locate the exact source-read clock within equivalent pre-write idle
slots. Do not choose one of the old schedules solely because this suite agrees.

## Software qualification

The prepared suite passed full private CGB boot execution, repeated cold starts,
stored-evidence/primary-only guards and every displayed pixel in GBB and pinned
SameBoy 1.0.3, on both emulated profiles: 32/32 records per emulator. This does
not establish physical accuracy. See the
[investigation report](cgb-io-stack-resumed-investigation.md) for exact commands,
predictions, validation and limitations. `emulator-comparison.json` in the
artifact directory is explicitly separate from the blank physical template.

The private boot images and any diagnostic-only ROM derivatives are excluded
from the hardware package. Boot adapters and matching source builds are needed
to reproduce software qualification; the physical ROMs need only a CGB and
flash cartridge.
