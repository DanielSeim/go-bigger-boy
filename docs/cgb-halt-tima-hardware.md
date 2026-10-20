# CGB HALT/TIMA hardware observations, suite V2

These twelve owned 32-KiB CGB-only ROMs collect observations, not emulator
PASS/FAIL verdicts. V1 files from `build-cgb-halt-reload-review/hardware-ready`
have invalid logo headers: do not use them. No boot firmware is distributed.

## Prepare and run

Generate into a new directory and validate before copying:

```sh
python3 scripts/cgb_tima_halt_boundary_probe.py --suite-output build-cgb-hardware-header-review/hardware-suite-v2
python3 scripts/cgb_tima_halt_boundary_probe.py --validate-suite build-cgb-hardware-header-review/hardware-suite-v2
cd build-cgb-hardware-header-review/hardware-suite-v2
sha256sum -c SHA256SUMS
```

Copy all twelve `.gbc` files, `manifest.json`, and `SHA256SUMS` onto the flash
cartridge's storage using its documented procedure. Preserve filenames. Use a
compatible cartridge configured for ROM-only 32-KiB CGB software. Disable cheats,
patching, save-state auto-resume, and fast/alternate boot options. Record the
cartridge model and firmware version. Cold-launch each ROM on an actual Game Boy
Color; if the cartridge menu bypasses the console boot sequence, record that
limitation. Where available, use a single-ROM cartridge mode that permits the
console's normal boot ROM and logo authentication.

The normal console logo sequence should finish, followed by a stable white
screen with black text headed `GBB HALT TIMA V2`. The filename's speed, operand
or stack variant, and phase must agree with the displayed variant. Photograph
the entire screen. Repeat each ROM at least twice from a cold launch. A missing
logo, frozen logo, blank screen, or absence of `MEASUREMENT DONE` does **not**
establish a completed measurement. Do not interpret such failures as numeric
results. All twelve supplied variants are intended to finish; experimental
masked controls generated separately may intentionally stay halted.

## Read the screen

All numbers are hexadecimal. `MEASUREMENT DONE` means the program stored its
observation and reached the post-measurement display; it does not mean PASS.

* Operand variants: `VALUE` is the first post-HALT LDH value, `IF` and `TIMA`
  are subsequent stored reads. `ADDR INFERRED` distinguishes `FFF0` (initialized
  to A6) from `FF55` (inactive DMA status). This is a value-based inference,
  **not** an electrical bus-address recording; ambiguous observations show
  `UNKNOWN`. `FF55 NOW` is read after the measurement, before display setup.
* Stack variants: `RETURN PC` is the first timer interrupt's CPU-pushed return
  address, reconstructed from the stored high and low bytes. `HI LO` shows both
  raw bytes. The ISR captures these before returning and jumps to the display.
* `KEY1` is captured after the measurement. Its bit 7 should be zero for NORMAL
  and one for DOUBLE. This also helps expose an unsuitable cartridge launcher
  that started the ROM in double speed. Other KEY1 bits are not a verdict.
* P1/P2/P3 differ by one NOP each. Do not substitute results from one phase for
  another, or compare operand and stack variants as if they were identical.

The measurement turns off the LCD/APU, disables and configures interrupts and
timer, sets SP and WRAM results, initializes HRAM FFF0, and resets DIV/TMA before
starting TIMA. It assumes the normal cold CGB boot's normal-speed CPU entry.
No graphics setup or display interrupts are added before measurement. Font,
tile maps, both VRAM banks, palette, LCD enable, and completion marker are set
up only after results are stored. Timer interrupts are then disabled and the
result remains visible until reset/power-off.

## Identify the console and submit observations

Do not infer CGB-C/E from shell color, case label, serial number, or motherboard
revision alone. The CPU package marking (for example `CPU CGB C` or `CPU CGB E`)
is the direct revision evidence. Record its exact text and, if safely accessible,
a photograph. Opening a console should be left to someone equipped to do it
without damage. A versioned hardware-identification ROM such as
[which.gb](https://github.com/mattcurrie/which.gb) can supply a preliminary
identification; its author documents detection limitations. Record the method
and leave the revision `unknown` if unconfirmed. The
[Mooneye device inventory](https://github.com/Gekkio/mooneye-test-suite#test-environment)
illustrates why CPU and board revisions must be recorded separately.

Provide a results table plus photographs, manifest and hashes:

| ROM filename | SHA-256 | CPU marking / identification method | Flashcart / firmware | Cold boot and logo? | DONE? | VALUE / IF / TIMA / inferred address OR RETURN PC / HI LO | KEY1 | Photo | Repeat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

Keep CGB-C, CGB-E and unknown-revision observations separate. Report unusual
colors, incomplete screens, repeatability differences, or startup failures too.
No physical CGB execution is claimed by software generation or emulator checks.

## Structural checks and firmware boundary

Generation validates every output and writes a manifest only for the complete
twelve-ROM set. It checks the standard header logo (the same interoperability
data already present in this project's cartridge tests), entry JP 0150,
CGB flag C0, ROM-only type 00, size code 00, header and global checksums,
reserved header metadata, executable measurement and presentation sections.
The [cartridge header specification](https://gbdev.io/pandocs/The_Cartridge_Header.html)
explains why valid checksums alone cannot establish bootability. GBB's bundled
replacement boot deliberately omits logo authentication; it cannot independently
validate that particular requirement. Genuine firmware used privately for boot
checks must remain outside this artifact directory and must not be redistributed.

## Repeat software boot validation (developers)

The public headless contract needs no private firmware:

```sh
cmake -S . -B build-hardware-check -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build-hardware-check --target gameboy_cgb_hardware_boot
ctest --test-dir build-hardware-check -R '^gameboy_cgb_hardware_rom_contract$' --output-on-failure
```

This starts at PC0 using GBB's bundled replacement boot and checks all twelve
ROMs on both revision profiles, including every displayed pixel. It explicitly
does not authenticate the logo in the boot code; the structural validator does.

For full private CGB boot images, the normal GBB loader's 256-byte interface
cannot map the additional CGB 0200–08FF region. The **isolated validation build**
below adds that mapping to a generated copy of our memory-bus source. It leaves
the production library, timing implementation, APIs and state format unchanged.
It begins at PC0, unmaps only on guest FF50, and never saves firmware in a state
file. Supply your own lawful 2,304-byte images; no firmware is downloaded:

```sh
python3 scripts/cgb_full_boot_build.py --core-build build-hardware-check --output-dir /tmp/gbb-full-boot
python3 scripts/cgb_hardware_boot_check.py \
  --adapter /tmp/gbb-full-boot/gbb_cgb_full_boot \
  --suite build-cgb-hardware-header-review/hardware-suite-v2 \
  --output /tmp/gbb-genuine-boot-results \
  --boot-c /path/to/private-cgb-boot.bin --boot-e /path/to/private-cgb-e-boot.bin \
  --negative-controls
```

Use new output directories. This verifies header rejection controls (zero logo
with repaired checksums, and a bad header checksum), boot unmapping/entry,
measurement storage, completion, displayed values and every framebuffer pixel
after two complete display frames. It records hashes, not firmware content.

The owned `scripts/sameboy_cgb_hardware_boot.c` adapter uses public Core APIs
from pinned SameBoy 1.0.3 (`208ba4afabffab9edde416f2dbb8ae459e34adb8`, ABI 15).
Link it against that independently built core, then run the same Python driver
with `--core sameboy`, `--adapter /path/to/adapter`, private boot paths, and a new
output directory. SameBoy loads the full boot image directly. See the detailed
build command and recorded results in `docs/accuracy.md`. Agreement is not a
hardware oracle: retain disagreements for comparison with photographed hardware.

## First reported physical V2 results (2026-10-20)

The user reports completion of all twelve ROMs on one physical Nintendo Game
Boy Color, with photographed result screens. The console's CPU revision is
**unknown**, and the original photographs have not been attached or located
in this checkout. Measurement date, cartridge/firmware and repeat/launch details
are also pending. These are preserved user transcriptions, not independently
reviewed photographs. See the immutable
[physical dataset](../tests/fixtures/hardware/cgb-halt-tima-v2-unknown-revision.json)
and its [provenance policy](../tests/fixtures/hardware/README.md).

All screens showed `MEASUREMENT DONE`; stack screens showed
`CAPTURED FIRST IRQ`. Normal KEY1=7E, double KEY1=FE. All operand IF=E4 and
TIMA=03. The six reported operand VALUEs are FF,A6,A6 at both speeds; inferred
addresses are FF55,FFF0,FFF0. Stack return PCs are 0184,0184,0185 normal and
018B,018B,018C double. The dataset records all twelve full ROM SHA-256 hashes.
No physical bus analyzer was used; inferred addresses remain labeled as such.

The raw stack table needs the exact ROM context:

| Phase | Normal HALT PC / return PC | Double HALT PC / return PC | Return minus HALT |
| --- | --- | --- | --- |
| P1 | 0183 / 0184 | 018A / 018B | +1 |
| P2 | 0184 / 0184 | 018B / 018B | 0 |
| P3 | 0185 / 0185 | 018C / 018C | 0 |

Each extra NOP shifts HALT by one byte. Relative to HALT, both the operand and
stack observations locate the P1/P2 retirement boundary. The latest GBB
correction reproduces the twelve recorded results on both emulated revision
profiles. This establishes agreement with this unidentified unit's reported
observations, not separate physical CGB-C and CGB-E qualification. Full timing
traces, comparisons and save-state implications are in `docs/accuracy.md`.

Do not regenerate or overwrite the tested V2 files to update these results.
The manifest's `physical_hardware_tested=false` records its historical generation
context. New photographs or confirmed CPU revisions should be added as separate
hash/provenance receipts linked to the original dataset. Keep originals
unmodified; record any transcription correction with its source and reason.
The next useful evidence is the original screen photographs, flashcart details,
and identification/repeats on known CGB-C and CGB-E consoles.
