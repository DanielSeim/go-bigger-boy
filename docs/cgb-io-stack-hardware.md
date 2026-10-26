# CGB interrupt IO-stack hardware suite V1

The investigation was resumed on 2026-10-26. See the
[fresh comparisons and unresolved arbitration evidence](cgb-io-stack-resumed-investigation.md)
and the separately versioned [IO-pair V2 physical-testing guide](cgb-io-pair-hardware.md).
V1 ROMs and physical expectations below remain unchanged. V2 has no physical
results yet and must not replace this evidence.

These twenty owned ROM-only 32-KiB CGB ROMs collect independent observations.
Twenty completed physical runs have now been reported by the user (2026-10-25).
The immutable photo transcription and limitations are recorded below. GBB and
SameBoy outputs remain separate software measurements. No boot firmware or
commercial ROM is included.
The previously tested twelve HALT/TIMA V2 ROMs and physical dataset are unchanged.

## Prepare and test

```sh
python3 scripts/cgb_io_stack_hardware.py --suite-output build-cgb-io-stack-hardware/hardware-suite-v1
python3 scripts/cgb_io_stack_hardware.py --validate-suite build-cgb-io-stack-hardware/hardware-suite-v1
cd build-cgb-io-stack-hardware/hardware-suite-v1
sha256sum -c SHA256SUMS
```

Copy the `.gbc` files onto a compatible flash cartridge using its documented
procedure. Keep the manifest/checksums and blank `physical-results-template.json`
with your evidence. Disable cheats, patches, auto-resume and alternate boot.
Record the flashcart and firmware. Use normal console boot/logo authentication
where supported; record if the flashcart menu bypasses it. Cold-launch each ROM.
The suite assumes native CGB mode and normal-speed cartridge entry; DOUBLE
variants perform their own LCD-off speed switch. Do not use a DMG or GBA as a
substitute for CGB observations.

Start with `normal-wram-irq-inactive` and `normal-wram-irq-active`. Then run
`normal-ff55-irq-active` and `normal-lcdc-irq-active`, their inactive controls,
and the matching double-speed cases. Finish the no-IRQ, LCD-off and software
controls. Run all twenty at least twice from a cold launch. A successful run
shows the normal logo followed by black text on white, `GBB IO STACK V1`, a
numeric ID/speed and `MEASUREMENT DONE`. Missing DONE, blank/frozen screens or
startup failures are incomplete measurements, not numeric results.

The LCDC experiments deliberately disable LCD operation during an active
scanline, exactly the condition being investigated, once per run. Pan Docs
[cautions against disabling LCD outside VBlank](https://github.com/gbdev/pandocs/blob/master/src/LCDC.md#lcdc7--lcd-enable).
Setup and result recovery wait for VBlank when the LCD is on; the experimental
LCDC write itself cannot be moved to VBlank without changing the question.
Do not run these as continuous stress loops. Photograph the stable result
screen, then reset or power off.

## What each control separates

Each scenario has NORMAL and DOUBLE variants; CPU revision does not duplicate
the ROMs. Separate CGB-C/E emulator reports use the same binaries.

| Scenario (per speed) | Question |
| --- | --- |
| WRAM IRQ active / inactive | Generic interrupt entry and stack signature, with/without HDMA |
| FF55 IRQ active / inactive | High interrupt stack write to FF55, and low write to FF54 |
| LCDC IRQ active / inactive | High interrupt stack write to FF40, low write to FF3F |
| WRAM no-IRQ active | Timer wakes HALT with IE=04, IME=0; no interrupt stack writes |
| FF55 IRQ LCD-off | Same IO target while no visible HBlank can occur |
| FF55 / LCDC software | Explicit high-then-low LDH writes after an IME=0 wake; not interrupt entry |

The inactive control writes the same byte to FF75 instead of starting HDMA,
preserving instruction size/timing. In the FF55 inactive case, the interrupt's
01 write can **start GDMA**; inactive means no pre-armed HDMA, not an absence of
all DMA side effects. IE is always 04 during measurement; no-IRQ
means IME=0, **not** IE=0 (which would intentionally never wake this HALT).
LCD-off removes the LY=1 wait, replacing its six bytes with NOPs. Its timing
environment is deliberately different and must not be compared as an identical
HBlank. Software-write controls use ordinary instructions and different timing;
their role is to isolate register semantics, not emulate an interrupt bus cycle.

## Read and preserve the screen

All displayed numbers are hexadecimal. Transcribe every field, numeric ID,
speed, filename and SHA-256. Photograph the whole screen with a legible filename
in the accompanying record. Keep original images unedited and give each cold
repeat its own record. Record the logo and DONE separately. If observations
differ, repeat three times and keep all results; do not select a preferred value.

* FF55, VR and LCDC are the first three sequential CPU reads, in that order.
  VR is **CPU-read VRAM[9000]**, which may be inaccessible in mode 3. Zero does
  not alone prove no transfer: the low IO stack write also changes FF54 in the
  FF55 family. Source 2000–201F contains 5A; bank-0 VRAM 9000–90FF starts zero.
* KEY1, LY, STAT, IF, IE, TIMA, DIV, TMA and TAC follow sequentially, after an
  unconditional JP to the extension. They are not simultaneous snapshots of
  the first three reads or the interrupt edge. Do not infer exact bus cycles
  solely from the displayed LY/STAT/TIMA values.
* WRAM HI LO reads DFFD/DFFC after these fields. Both start CC; only WRAM-stack
  IRQ cases push a real return PC there. For IO-stack cases this sentinel is
  not a captured IO stack value or return PC.
* POST shows 9000, 90A0, 90B0, in that order, sampled **after** recovery cancels
  active DMA and disables the LCD, before graphics memory is cleared. These
  stable reads can reveal a relocated destination. They are a separate late
  observation: additional DMA may have occurred since the primary reads, so
  POST must not be presented as memory state at the interrupt edge.
* WRITE PLAN INFERRED / HI / LO / IRQ PC PLAN are **code-derived**, not bus
  measurements. They show the intended high/low target and byte values if the
  planned successor PC is stacked. IO writes cannot be recovered by reading
  back the modified IO stack. WRAM controls independently expose actual pushed
  bytes. Software variants write the printed pair explicitly. No-IRQ variants
  perform no planned IO write.

FF55 bit 7 set means inactive; FF can mean completion, while 80 can mean one
remaining block canceled. Interpret FF55 together with the source/destination,
VR read, LCDC and control results. These meanings follow the documented
[DMA register interface](https://github.com/gbdev/pandocs/blob/master/src/CGB_Registers.md#ff55--hdma5-cgb-mode-only-vram-dma-lengthmodestart);
precise IRQ/DMA arbitration at these boundaries remains the experiment.

After storing all fourteen bytes, the renderer disables IRQs/timer, cancels
only active HDMA, waits for VBlank if LCD is still enabled, and initializes
both graphics banks, its own font/palette and display. Captured cells C000–C00D
are never overwritten. A separate C010–C012 display marker is set only after
LCD enable; POST lives separately at C020–C022. No diagnostic reads or text drawing precede the original three
observations. Hardware setup initializes deterministic VRAM/WRAM and controls;
the measured DIV-reset-through-HALT sequence and IRQ read order are preserved.
The physical startup trampoline replaces the early LCD-off sequence with a
safe VBlank wait, initializes memory without drawing text, then returns at the
original PC. A same-size SP load replaces an early IE-clear store (12 instead
of 16 CPU T-cycles, before LCD enable and DIV reset). Later setup explicitly
sets IE/IF. Main addresses, successor PC, measured timer sequence and original
IRQ observation instruction order are retained. These setup changes establish
the new standalone experiment; old software-only probe hashes are not hardware
reference hashes.

## Record hardware identity

Leave CPU revision `unknown` unless independently identified. Console shell,
color and board revision do not establish CGB-C/E. Record exact CPU package
marking and a photograph if safely accessible; do not open the console merely
to guess. Keep marking, board, identification method, flashcart and firmware
separate. The suite is useful with unknown revision. Submit manifest/hashes,
unmodified photographs and a copy of the blank results template populated only
with physical observations. Emulator results belong in their separate report.

## Developer validation

```sh
cmake -S . -B build-hardware-check -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build-hardware-check --target gameboy_cgb_io_stack_boot
ctest --test-dir build-hardware-check -R '^gameboy_cgb_io_stack_hardware_contract$' --output-on-failure
python3 scripts/cgb_full_boot_build.py --core-build build-hardware-check --output-dir /tmp/io-full-boot --io-stack
python3 scripts/cgb_io_stack_boot_check.py --adapter /tmp/io-full-boot/gbb_cgb_io_stack_boot \
  --suite build-cgb-io-stack-hardware/hardware-suite-v1 --output /tmp/io-gbb-results \
  --boot-c /path/to/private-cgb.bin --boot-e /path/to/private-cgb-e.bin
```

Replacement boot tests start at PC0 but do not authenticate logos. Private full
boot validation uses the existing isolated 0200–08FF mapping adapter, never a
production change. Supply lawful private firmware; never copy it into the suite.
Build `scripts/sameboy_cgb_hardware_boot.c` with `-DGBB_IO_STACK_OBSERVER` against
pinned SameBoy 1.0.3 (`208ba4afabffab9edde416f2dbb8ae459e34adb8`, ABI 15), then
run the same checker with `--core sameboy` and both private boots. All runs begin
at PC0 and require guest FF50 unmapping and cartridge entry. Repeats check the
whole screen and every pixel; a measurement-only host observation checks that
the renderer changes neither the saved evidence nor its capture clock. Numeric
differences are reported, not treated as validation failures or hardware truth.


## Physical observations received on 2026-10-25

The [immutable reference](../tests/fixtures/hardware/cgb-io-stack-v1-unknown-revision.json)
contains the twenty photo-to-test mappings, full intended-ROM SHA-256 hashes,
completion flags, KEY1 and the two separately reported POST sequences. Its file
SHA-256 is `53a1de2ab5389f715f2e93127bd5a070aa6354f8845b5d1d9c71ceab1541e27b`.
The originals were not located in accessible attachments, workspace, Pictures
or Downloads: **they were not independently inspected, hashed or archived here**.
This is the user's photo transcription from one unit, revision **unknown**, with
one completed photographed run per case. Repeated cold launches remain a future
check. No CPU revision is inferred from the shell or emulator agreement.

The user re-examined all twenty images individually at enlarged resolution and
reports the identifiers and primary fields readable. The earlier overlapping-text
claim is withdrawn; no renderer changes or replacement ROMs were made.
All local V1 ROM hashes match the existing manifest and identity fixture; this
verifies their intended association. The photographs cannot independently prove
which ROM binary the flash cartridge executed. Image hashes remain unknown.

All numbers below are hexadecimal, in `FF55 / CPU-read VRAM[9000] / LCDC` order.
GBB before/after and SameBoy were freshly executed using the unchanged V1 images
and full private CGB boots from PC0, separately in both CGB-C/E software profiles.
The primary triplets coincide between the profiles for these runs. This does not
establish revision independence on physical hardware. Normal KEY1 is 7E and
double KEY1 FE in every supplied observation and software run.

| ID | Physical | GBB before | GBB after | SameBoy | Photograph |
|---|---|---|---|---|---|
| 01-N | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_121416.jpg |
| 02-N | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | 20261025_121437.jpg |
| 03-N | 81 / 5A / 91 | 80 / 00 / 91 | 81 / 00 / 91 | FF / 00 / 91 | 20261025_121133.jpg |
| 04-N | FF / 00 / 91 | FF / 5A / 91 | FF / 5A / 91 | FF / 00 / 91 | 20261025_121158.jpg |
| 05-N | 00 / 5A / 01 | 01 / 00 / 01 | 01 / 00 / 01 | 00 / 5A / 01 | 20261025_121312.jpg |
| 06-N | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | 20261025_121335.jpg |
| 07-N | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_121503.jpg |
| 08-N | 81 / 5A / 01 | 80 / 5A / 01 | 81 / 5A / 01 | 81 / 5A / 01 | 20261025_121223.jpg |
| 09-N | 81 / 5A / 91 | 80 / 5A / 91 | 81 / 5A / 91 | 81 / 5A / 91 | 20261025_121248.jpg |
| 10-N | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 20261025_121356.jpg |
| 11-D | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_120954.jpg |
| 12-D | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | FF / 00 / 91 | 20261025_121024.jpg |
| 13-D | 81 / 5A / 91 | 80 / 00 / 91 | 81 / 00 / 91 | FF / 00 / 91 | 20261025_120629.jpg |
| 14-D | FF / 00 / 91 | FF / 5A / 91 | FF / 5A / 91 | FF / 00 / 91 | 20261025_120658.jpg |
| 15-D | 00 / 5A / 01 | 01 / 00 / 01 | 01 / 00 / 01 | 00 / 5A / 01 | 20261025_120823.jpg |
| 16-D | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | FF / 00 / 01 | 20261025_120846.jpg |
| 17-D | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 00 / 5A / 91 | 20261025_121052.jpg |
| 18-D | 81 / 5A / 01 | 80 / 5A / 01 | 81 / 5A / 01 | 81 / 5A / 01 | 20261025_120724.jpg |
| 19-D | 81 / 5A / 91 | 80 / 5A / 91 | 81 / 5A / 91 | 81 / 5A / 91 | 20261025_120758.jpg |
| 20-D | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 00 / 5A / 01 | 20261025_120912.jpg |

Counts cover these primary triplets only: GBB **10/20 → 14/20 per profile**;
SameBoy **18/20 per profile**. Every photograph reports MEASUREMENT DONE.
The four newly matching GBB cases are 08-N, 09-N, 18-D and 19-D. The unresolved
cases are 03-N, 04-N, 05-N, 13-D, 14-D and 15-D. In particular, physical FF55 IRQ
active is 81/5A/91, which disagrees with **both** pre-change emulators.

### Separate POST observations

The unchanged renderer reads **9000, 90A0, 90B0**, in that order, after recovery
has canceled any active DMA and disabled LCD, before clearing VRAM. These are
sequential later CPU reads, not a snapshot at the primary measurement time.
The generator and every exact ROM's emitted renderer bytes were checked.

| ID | Primary physical VR | Physical raw POST | GBB before/after POST | SameBoy POST |
|---|---|---|---|---|
| 04-N | 00 | 00 5A 5A | 5A 00 00 | 00 5A 5A |
| 14-D | 00 | 00 00 5A | 5A 00 00 | 00 00 5A |

Do not substitute a POST byte for the earlier VR:00. Unreported secondary fields
remain unknown. The destination shifts are consistent with the FF54 stack write
in the software trace, but the physical screen alone does not timestamp that
write or directly expose the internal bus ordering.

### Supported correction and next measurements

Cancellation used to force FF55 status 80 for every active cancellation. The
isolated software-write cases directly distinguish write 01 → read 81; LCD-off
IRQ controls corroborate it. The correction latches the written length bits in
the existing canceled-count field. Existing write 00 → 80 behavior is retained;
other cancellation values still need physical qualification. CPU/DMA clocks,
interrupt arbitration, renderer, ROMs and save-state version 49 are unchanged.

The remaining active-IRQ cases suggest an HDMA block precedes the side-effecting
stack writes. Three different pre-write scheduling placements all fit the current
physical final results and existing hardware-derived tests. That does not identify
an exact hardware bus cycle, so none is adopted. The inactive-FF55 cases separately
expose GDMA execution before the low FF54 stack write in GBB. They require an
independent write-order/arbitration witness before changing interrupt dispatch.

Keep this suite unchanged. For new, separately versioned ROMs, collect cancellation
00/01/02/7F before and after a block; compare IRQ entry, ordinary PUSH and explicit
high/low stores using destination markers at 9000/90A0/90B0/90C0; sweep pending HDMA
around LCDC/FF55 writes. Record the immediate triplet and late POST independently.
Do not populate hardware expectations from either emulator. Repeat cold launches,
retain originals and record the actual ROM checksum/flashcart settings. CPU package
markings may establish revision if safely accessible; shell color does not.


The investigation is paused for release preparation. Continue from the
[durable IO-stack checkpoint](cgb-io-stack-continuation.md), which preserves
the full physical table, reproduction commands and parked scheduling experiments.
