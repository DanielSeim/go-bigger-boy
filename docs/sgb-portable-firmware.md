# Portable Super Game Boy replacement firmware

The goal is a clean-room firmware set for SGB1 and SGB2 that a Super Nintendo
emulator can boot in place of the original program and bootstrap ROMs. The same
program must drive the SNES PPU, ICD2, controllers, and SPC700 through their
hardware interfaces. The replacement menus, graphics and sounds use
independently authored assets.

For standalone use, choose the [NTSC or PAL archive](#build-and-load) and
the board profile supported by the emulator. Each archive includes the
SNES program, Game Boy bootstrap and SPC700 IPL. Save-state behavior is
qualified with the matching replacement images for that emulator.

The first milestone runs an owned cartridge from a cold start, displays a
centered 160×144 viewport through the SNES PPU, and forwards all eight Game Boy
buttons from SNES controller 1. The current program also receives ICD2 packets
and executes palette, tile attribute, screen-mask and game border commands.
The source lives in
[`firmware/sgb/portable/`](../firmware/sgb/portable/). The existing
GBB audio prototype and frontend firmware selection retain their established
behavior.

## Compatibility status

| Function | Status | Evidence or open work |
| --- | --- | --- |
| Standalone boot and Game Boy input | Verified on both models | [All-open bsnes](#bsnes-with-all-three-replacement-images), [Mesen](#mesen-211-viewport-and-input), and [ares with the open IPL](#ares-with-all-three-replacement-images) cover NTSC and PAL. An emulator must support selecting these program and bootstrap images. |
| Game palettes, attributes, borders and masks | Verified for authored cartridges | [Display qualification](#display-command-qualification), [game borders](#game-supplied-borders), and [26 automatic title matches](#license-independent-lookup-for-the-known-title-table). The [NTSC viewport witness](#ntsc-bank-wrap-follow-up) matches the original's update counts. The [PAL witness](#pal-viewport-uploads-after-line-226) reaches 179 of 179 updates on both boards in bsnes and Mesen. Full retail palette coverage remains open. |
| Multiplayer and link | Controller routing verified. Serial link partially verified. | [Controller routing](#multiplayer-controller-routing) and [SGB2 serial link](#sgb2-link-connector). Native hardware and broader multi-emulator link qualification remain open. |
| Resident music and effects | Playback and SOUND selection verified for authored replacements | [Resident music](#resident-music-selections) and [effect indices](#full-effect-index-range). The assets are original compositions and effects. |
| Uploaded music, samples and effects | Verified for authored scores and selected commercial smoke checks | [Upload qualification](#spc700-screen-transfers), [63 counted-repeat intervals](#reusing-the-wide-phrase-address-plane), [solo timing](#solo-score-startup), and [remaining audio work](#remaining-work). Exact mixing, timing and broader title coverage remain open. |
| Settings, palette editor and drawing | Core controls verified | [Settings](#settings-panel), [palette editing](#custom-palette-editing), [local decimal passwords](#local-decimal-palette-passwords), [mouse](#mouse-in-the-settings-panel), and [drawing](#drawing-overlay). The decimal panel uses explicitly supplied mappings. Dense one-pixel drawings can reach the character limit. |
| Cartridge application code | Verified for authored transfers and selected entry points | [RAM transfers](#ram-transfers-and-cartridge-code) and [callable SNES routines](#cartridge-callable-snes-routines). Broader takeover and commercial behavior remain open. |
| Reset and save states | Verified in bsnes and Mesen. Viewport, input and authored audio replay verified in ares. | [LCD recovery and saved state](#lcd-lifecycle-and-save-state-recovery) covers both boards. Mesen also checks the timing of restored DSP writes. |
| Cartridge battery saves | Verified across fresh launches | [Battery-backed cartridge checks](#cartridge-battery-saves) pass in all-open bsnes and ares v147 on both boards and region builds. |
| Cartridge peripherals | MBC3 clock persistence verified in bsnes. GBB mapper contracts pass. | [Timer-only MBC3](#timer-only-mbc3-cartridges) covers both boards and regions. [GBB firmware playback](sgb-host.md#experimental-desktop-playback) also covers MBC5 rumble and Game Boy Camera. Physical accessories and other external-core configurations remain open. |
| Physical SGB1 and SGB2 | Unverified | The current evidence comes from emulator runs. |

The standard archives boot without proprietary firmware on the qualified
emulator configurations. They are usable for ordinary cartridge play.
Physical scanout, exact uploaded-score timing and broader cartridge
coverage still limit the compatibility claim.

### Cartridge command coverage

| ID | Command | Qualification |
| --- | --- | --- |
| `00–03` | `PAL01`, `PAL23`, `PAL03`, `PAL12` | [Direct colors and shared backdrop](#display-command-qualification) |
| `04–07` | `ATTR_BLK`, `ATTR_LIN`, `ATTR_DIV`, `ATTR_CHR` | [Attribute placement, including continuation packets](#tile-attribute-qualification) |
| `08–09` | `SOUND`, `SOU_TRN` | [Resident scores and effects](#resident-music-selections), [uploaded data and executables](#spc700-screen-transfers). Uploaded music still has timing and mix differences. |
| `0A–0B` | `PAL_SET`, `PAL_TRN` | [Stored palettes](#stored-palette-transfers) |
| `0C` | `ATRC_EN` | [Attraction controls and reset](#user-borders-and-attraction-mode) |
| `0D`, `18` | `TEST_EN`, `OBJ_TRN` | [Unused retail slots](#unused-retail-command-slots). The fixture checks unchanged video and subsequent valid command delivery. |
| `0E`, `19` | `ICON_EN`, `PAL_PRI` | [Menu and palette ownership controls](#settings-panel) |
| `0F–10`, `12` | `DATA_SND`, `DATA_TRN`, `JUMP` | [WRAM, entry points and selected commercial takeover paths](#ram-transfers-and-cartridge-code). [Stable screen transfers](#stable-data_trn-across-request-phases) meet the checked five-VBlank checkpoint on both boards and regions. Rapidly changing payloads and overlapping packets expose timing differences. |
| `11` | `MLT_REQ` | [One-, two- and four-controller routing](#multiplayer-controller-routing) |
| `13–14` | `CHR_TRN`, `PCT_TRN` | [Game-supplied tiles, map, palettes and priority](#game-supplied-borders) |
| `15–16` | `ATTR_TRN`, `ATTR_SET` | [Stored attributes and selection](#stored-attribute-files) |
| `17` | `MASK_EN` | [Freeze, blanking, color zero and resume](#display-command-qualification) |

The table covers the documented retail IDs. The linked observations give
the tested payloads and profiles for each command. [SGB command list](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=132).

## Build and load

Install Python 3, cc65 (`ca65`, `ld65`), and RGBDS (`rgbasm`, `rgblink`). The
first qualification used Ubuntu's cc65 `2.19-2build1` and RGBDS `1.0.1`.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/game-border-final
(cd build-sgb-portable/game-border-final && sha256sum -c SHA256SUMS)
```

The builder creates a fresh directory with these files.

| File | Purpose |
| --- | --- |
| `sgb1.program.rom`, `sgb2.program.rom` | Raw 256 KiB and 512 KiB LoROM program images |
| `sgb1.boot.rom`, `sgb2.boot.rom` | Existing 256-byte GBB Game Boy-side bootstrap images |
| `sgb1.sfc`, `sgb2.sfc` | Corresponding program image followed by the 256-byte Game Boy bootstrap |
| `spc700.rom` | Existing 64-byte GBB IPL for consumers with configurable SPC700 startup |
| `viewport.gb` | Owned 32 KiB monochrome Game Boy fixture with model and button markers |
| `battery.gb` | Owned MBC1 fixture with an 8 KiB battery-backed record, display marker and erase controls |
| `display-commands.gb` | Owned GB fixture for direct palettes, the four mask modes and packet framing |
| `menu-commands.gb` | Owned GB fixture for palette priority, user controls and the packet lock |
| `attribute-commands.gb` | Owned GB fixture for assigning the four palettes to viewport tiles |
| `attribute-divider.gb` | Owned GB fixture for splits on or beyond the last visible row or column |
| `palette-transfer.gb` | Owned GB fixture for loading and selecting stored palettes through the screen |
| `attribute-files.gb` | Owned GB fixture for transferring and applying stored tile maps |
| `attribute-only.gb` | Owned GB fixture for applying a stored attribute file with PAL_SET before PAL_TRN |
| `masked-palettes.gb` | Owned GB fixture for direct and stored game palettes under all three active masks |
| `border-commands.gb` | Owned GB fixture for tile and map transfers, overlapping border pixels and mask modes |
| `lcd-lifecycle.gb` | Owned GB fixture for display retention with LCD off and full-frame recovery |
| `resident-music.gb` | Owned SOUND requests for all fifteen resident IDs, with restart, stop and mute controls |
| `uploaded-music-duet*.gb` | Owned two-track scores covering notes, rests and the first-ending-track rule |
| `uploaded-music-solo-*.gb` | Owned scores for either solo channel, inherited timing and finite calls |
| `uploaded-music-multi*.gb` | Owned same-tick and independent voice changes, plus a late malformed track |
| `uploaded-music-pending-*.gb`, `uploaded-music-final-*.gb` | Prepared notes held across patterns or at score completion |
| `uploaded-music-fade.gb` | Captures fade-out, silence and fade-in after a native-format upload |
| `header-*.gb` | Valid monochrome and damaged variants of the display command fixture |
| `manifest.json`, `SHA256SUMS` | File sizes and SHA-256 checksums |

Use `--firmware-only` for the seven emulator images plus their manifest
and checksums. The program, boot and IPL bytes match a full suite built
with the same options. Build the full suite to run the supplied cartridge
qualification.

After hosted qualification succeeds, the **qualified-sgb-firmware**
Actions artifact contains the NTSC, PAL and corresponding source archives
with `SHA256SUMS`. The workflow extracts the regional archives and
compares all seven images against the exact suites used by the tests.
Choose one regional archive and load its board image using the emulator
instructions below. [Portable firmware qualification runs](https://github.com/DanielSeim/go-bigger-boy/actions/workflows/sgb-portable-qualification.yml).

The `4833db3e` images include wrapped score transposition and the
fixed-point pitch calculation. The local archives are in
`build-sgb-portable/pan-direction-v1/pitch-transpose-exports/`.
Rebuilding the enclosed source reproduces all 14 regional firmware
files and their manifests. All four bsnes PCM checks and Mesen 2.1.1
pan-boundary replays pass on the same images with the open IPL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `12a84e679680a1e88ca12f8d2d515ab5ef7fd496aea55607a23ad071263adb71` |
| `sgb-firmware-pal.tar.gz` | `1891f8c16426da54bc74afec0362c518812a8c7836a6daf3e58622ffb036c64b` |
| `sgb-firmware-source-4833db3e.tar.gz` | `9a1a64dd7fcf5a092c9b36e9165efd94a19420b4bab7a4100a15273adca484cb` |

The `dc31e993` images include the
[fixed-point pitch correction](#derive-the-fixed-point-pitch-rule-from-authored-notes).
Local archives are in `build-sgb-portable/pan-direction-v1/pitch-law-exports/`.
The enclosed source reproduces all 14 regional firmware files. Each
image matches the full suite used by the local checks below.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `c508d147c9fbb0758a20612cab11a5b9319314c2d1e85f2d0daf4fe4a3b7bfc5` |
| `sgb-firmware-pal.tar.gz` | `8bdaab516cc8005cae44104535ed87b665b3ea64010b2a5b2f60f1861119c43b` |
| `sgb-firmware-source-dc31e993.tar.gz` | `dfc1441b319463ccc2505544653dde65891544098ecddc2c6d0a51b9c57622e4` |

The `0632ffaf` images include the
[portable score pitch correction](#correct-the-portable-scores-note-scale-and-its-fine-tuning-bounds).
The local source and regional archives are in
`build-sgb-portable/pan-direction-v1/pitch-scale-exports/`.
Rebuilding from the enclosed source reproduces all 14 regional firmware
files and their manifests. Each image matches the corresponding full
test suite. On all four profiles, ares v147 passes cold boot, all eight
buttons, viewport restore and clean quit using the open IPL.
All 16 fresh-process ares battery checks pass, including the PAL SGB2
retry after a read-stage timeout. All 19 hosted jobs pass with 998
cases per region. Its pitch reports and three archives match the
local copies.
[Hosted qualification for these firmware images](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52392991358).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `095231e3cf37257a29b07e8cdf49ac020bb85623bae6ac4e2bd2150ed95d5019` |
| `sgb-firmware-pal.tar.gz` | `1812d119091a3131a149d4a9408c697c723e9ede83cfef55b5dcff2de69c3701` |
| `sgb-firmware-source-0632ffaf.tar.gz` | `b3cccdd76ed55ea525b2610222aab39e1acd971baa2a3b67681221af53a7a3fa` |

The `06fbd3e0` images include the
[uploaded tuning product correction](#preserve-the-low-word-of-an-uploaded-tuning-product).
The local source and regional archives are in
`build-sgb-portable/pan-direction-v1/pitch-wrap-exports/`.
Rebuilding from the source archive reproduces all 14 regional
firmware files. Four ares v147 runs with the open IPL complete
all 16 battery-write, read, erase and empty-state checks. The same
four profiles also pass boot, all eight buttons and viewport replay.
Mesen replays the pan boundary on each profile and all 20 stable
screen transfers match at the fifth guest VBlank.
All 19 hosted jobs pass, including 998 cases per region and all four
native DSP tuning checks. Both hosted regional archives are byte-identical
to the local archives below. The hosted source archive is for workflow
commit `eb179230` and hashes to
`44f70f71040135f2a54ee81fbca53071003bb5af0998ec95b6c1d52d1107184d`.
[Hosted qualification for these firmware images](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52385538383).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `19bf76c999bd2cf9ec6da73eb1c9c079fc5e61348eab1dd3042b15430a37b9d0` |
| `sgb-firmware-pal.tar.gz` | `1c4376d3ca25eb10a66bd9c3a46a78bcf7098f5d1e68f788864d4cf9d0b31b4d` |
| `sgb-firmware-source-06fbd3e0.tar.gz` | `a4746821f2c31c4b73da1906877fa65dac09103dfad3a1cc580508f1d3bc3adf` |

The `ae552d1d` standalone images also
[retain the reached pan at pattern boundaries](#end-a-running-pan-fade-at-a-pattern-boundary).
The reproducible archives and checksums are in
`build-sgb-portable/pan-direction-v1/pattern-exports/`.
All seven files per region match the full test suite and a rebuild
from the enclosed source. All 19 hosted jobs pass, including 998
cases per region. Its 80 pattern-boundary observations and three
archives match the local results. [Hosted qualification for this commit](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52379981368).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `dff3804197c1d1cc9474333ed561f8532d5aee8d4a30eb138f013f749a440914` |
| `sgb-firmware-pal.tar.gz` | `d7be0cb53beca3205b9a4f511060198dc55863432347ab4f657fbd4870b1b447` |
| `sgb-firmware-source-ae552d1d.tar.gz` | `1704566cabbad65de00c3a88e20a7cde7cb21d1e7854dd4c45866cde6b822a52` |

The `c029e99f` images [keep zero-slope pan fades active](#a-pan-fade-with-zero-slope-keeps-its-deadline)
and publish their assignments at solo ties and rests. The regional
archives and source are in
`build-sgb-portable/pan-direction-v1/continuation-exports/`.
The source archive reproduces all 14 regional firmware files.
The extracted images pass ares v147 boot, eight forwarded buttons,
viewport replay and all 16 fresh-process battery stages. Open-IPL
Mesen 2.1.1 passes pan and long repeat replay on each profile.
All 20 stable screen transfers match the authored pattern at the
fifth guest VBlank. The exact binaries pass 12 targeted all-open bsnes
PCM scenarios. The GBB host reproduces both SGB2 cable directions
and live DMA replay on both regional exports.

The 32 new native cases, all 20 steady pan sweeps, the eight selected
long-score contracts and four ASan/UBSan solo continuation runs pass.
The sanitizer runs disable leak detection. The frozen and mixed-gain
observations remain covered separately by the score checks.
The hosted qualification passes all 19 jobs, including 998 of 998
cases per region. Its three archives are byte-identical to the local
exports. All 24 timed pan reports match the local results. Twelve
local commercial cartridge checks boot, accept input, update the
viewport and produce audio. [Hosted qualification for this commit](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52374204594).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `77b37e64f1f39f338457fb08afe34caf12aacb7d6add50d95cac371b602071ce` |
| `sgb-firmware-pal.tar.gz` | `0412463d83c9a1f5ea1a14ff66f443e8a5e8bfac077158ad001899931043e24b` |
| `sgb-firmware-source-c029e99f.tar.gz` | `e2764a7470e25ff033a40a07208c1e4736acb3e2bee2ff37e2fffd316641adf4` |

The `9c18a006` images include [the stereo gain update](#stereo-gain-across-pan-positions-and-levels).
The local NTSC, PAL and source archives are in
`build-sgb-portable/pan-gain-shape-v1/exports/`. Extracting and
rebuilding the source reproduces all 14 regional firmware files.
The same files match the hosted qualification build. The extracted
archives pass ares v147 cold boot, eight forwarded buttons, viewport
replay and all 16 fresh-process battery stages with the open IPL.
Mesen 2.1.1 with the open IPL passes the live SOUND checks and
reproduces 3,509 and 3,510 timed DSP writes during counted-loop
restore in NTSC and 4,096 on each PAL board. The GBB host reproduces
the SGB2 cable exchange and paired restore with both clock owners.
Four ASan/UBSan gain sweeps pass with leak detection disabled. The
48 one- and two-tick fade checks preserve note, tie and rest behavior
in both schedulers. The 12 bounded commercial checks across Kirby's
Dream Land 2, Mole Mania and Mario's Picross record four to seven
distinct viewports and audible output at their final checkpoint.
The reports are in `build-sgb-portable/pan-gain-shape-v1/`.
All 19 hosted jobs pass, including 998/998 tests per region.
All 32 hosted gain reports reproduce the local DSP observations
and meet both bounds where specified. The two 11-case score-timing
reports match the local results. The downloaded archives match
the locally rebuilt archives byte for byte.
[Download the tested NTSC, PAL and source archives](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52365752038#artifacts).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `61636916602f51e161f1c13431a87ed1bbf3d4de73ae8cb39353353b4c9d1d80` |
| `sgb-firmware-pal.tar.gz` | `96abef821c2b80631438d2d9784ea04e112c6a7f8438aab2ed8467b7ec0b345f` |
| `sgb-firmware-source-9c18a006.tar.gz` | `fa22ced76162da6846741eec4f978754324c6b5f348ec0470c922bee4bf02bf7` |

The `f8bcedb6` images include [the earlier wide-repeat read allowance](#read-allowance-at-the-first-admitted-wide-repeat).
The archives are in
`build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/compact-history-v1/cross-read-budget-v1/extended-history-v1/first-wide-read-v1/exports/`.
Both extracted regions pass ares v147 cold boot, eight forwarded buttons,
viewport replay, clean quit and all 16 fresh-process battery stages with
the open IPL. The source archive reproduces both suites byte for byte.
All eight bsnes viewport and border checks pass. At both settle points
NTSC shows 179 and 178 updates in board order. Both PAL boards show 179.
Six of the eight runs sample a different counter at one or more points
than the preceding binaries. All eight start with the same counter.
Stock bsnes v115 and Mesen 2.1.1 pass startup, viewport, input and reset
on all four profiles. The open-IPL Mesen tests also pass all 20 stable
screen transfers and the four timed DSP restore checks.
Configured builds on all four profiles pass 257 local password
checkpoints each, including export and exact reimport, and select all
32 supplied presets. The standard archives use the authored RGB555
editor and independently authored palettes.
The 12 bounded commercial checks across Kirby's Dream Land 2, Mole
Mania and Mario's Picross record four to seven distinct viewports and
audible PCM through the final input release. The reports preserve
hashes and scalar observations. All 16 cartridge entry tests also pass.
The full suite manifests hash to
`5680d5f9037768226fc0aec1214517ae3f38e6696a42a2da0371cce087821879`
for NTSC and
`fd49346eac056ccedb8308ef5641b27b0ce6abd8e107e185c552a80125811202`
for PAL. Each records 494 firmware or authored fixture files.
All 19 hosted jobs pass, including the 998-case matrix in each region.
The downloadable archives match the local files byte for byte.
[Download the tested NTSC, PAL and source archives](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52359147342#artifacts).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `cc32a092e93a4c767a58045f254e4f56e7783e20f43e0af50e1a3f43264e55f9` |
| `sgb-firmware-pal.tar.gz` | `544e76dd01ca9a0f831b0ef1aa1889b3cd227068b1ce1e67a621cb4f250f0927` |
| `sgb-firmware-source-f8bcedb6.tar.gz` | `1096d60e5adacabfaba86e8d203817b9635905e4f596311690d379f6064fd65b` |

The `c2d8a039` regional archives include [63 counted-repeat history entries](#reusing-the-wide-phrase-address-plane).
They are under
`build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/compact-history-v1/cross-read-budget-v1/extended-history-v1/exports/`.
The extracted images match the checked suites. Both boards and regions
pass ares v147 cold boot, eight forwarded buttons, viewport replay,
clean quit and four fresh-process battery stages each. All eight bsnes
cadence runs pass the viewport and border checks. At both settle points
NTSC shows 179 and 178 updates in board order. Both PAL boards show 179.
The source archive reproduces both suites byte for byte.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `c6aaafdccd8ae70777d4119dba8fa717276bcfb195ba4717cb131d6cdc0d4e2e` |
| `sgb-firmware-pal.tar.gz` | `9ea36eee0b4081ae5afc44bdbecc4fc7d8a4a7d19beba7cc07ce875d01b0f0e2` |
| `sgb-firmware-source-c2d8a039.tar.gz` | `79e6d5f1187bbc8b53eda5e46f11e41ea8955a9e9cc8f6ce74c82cfecb92bb6c` |

The full suite manifests hash to
`6201efa988893ebf9cfe71ca0b697c417f2563e4685861afd5981cf247a05132`
for NTSC and
`1aa7ff5246130d362ec1c22db16eeefb7a24d067178906984961d4e320054ab0`
for PAL. Each records 493 firmware and authored fixture files.
The hosted run passed all 19 jobs and all 996 cases per region. Its
three downloadable archives match the local files byte for byte.
All 28 hosted native repeat reports match the local DSP observations
and final parser state. [Download the 63-entry milestone](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52354650751).

The `06f340ae` archives add [the counted-repeat read renewal](#read-renewal-for-a-crossed-counted-repeat).
The source archive reproduces both suites byte for byte. The regional
archives and checksums are under
`build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/compact-history-v1/cross-read-budget-v1/exports-06f340ae/`.
The extracted images pass ares v147 cold boot, all eight forwarded
buttons, deterministic viewport replay, clean quit and all 16
fresh-process battery stages with the open IPL.
The same images pass 16 cartridge entry tests in all-open bsnes,
20 stable 4 KiB screen transfers in Mesen and 22 pinned solo timing
checks in GBB. The eight full-pixel cadence runs in each of bsnes and
Mesen retain 179 updates on both PAL profiles and NTSC SGB1 and
178 on NTSC SGB2.
Individual sampled frame counters can move with the audio startup
phase. The checks verify the complete viewport and border.
Twelve local title checks for Kirby's Dream Land 2, Mole Mania and
Mario's Picross record four to seven distinct viewports each and
final PCM peaks of 9,446–19,238. The reports retain hashes and scalar
observations for those bounded input sequences.
Stock bsnes v115 passes startup, all eight forwarded inputs, reset
and resident audio on the four profiles with its integrated boot
images. Stock Mesen 2.1.1 passes each startup, viewport and button
checkpoint before and after reset. The open-IPL harness also exercises
the replacement SPC700 IPL independently.
The optional decimal editor also passes 257 checkpoints per profile
using the local measured shade table. It reimports the generated
password to the same four colors. All four local preset runs select
32 menu presets and apply preset 6 to the authored startup header.
The measured table and configured test images stay local.

The hosted run at `a042be44` passed all 19 jobs and all 990 cases in
each region. The downloaded regional archives match the local archives
byte for byte. Rebuilding the downloaded source archive reproduces both
tested suites, including their manifests, byte for byte. The hosted
source archive has SHA-256
`c02f9ee7f1f0f877e18291cbd86786c5e7eba2013b404d1bbdb61b70c476feac`.
[Download the qualified firmware and source](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52346458303).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `a5ea1824cac64a695213cf1e921d184a7081cec532bee951aff8730343381ec5` |
| `sgb-firmware-pal.tar.gz` | `18c41641c820ec2b16c0b73eb790378f4ad6afc8a9976e59f80ee44d342ae429` |
| `sgb-firmware-source-06f340ae.tar.gz` | `1d229c370a1d84f3bf9eb98fbb8aa859eb84567399abe8c5ed6d1b1bb8c94437` |

The full manifest hashes are
`7253e528d7a1376b643559c708878c742e0f9580c04dd867675425655f0c2fb2`
for NTSC and
`1fab5aa54790660f12ec77857c49c5a8b8ee4def80ac88fa03594cc76411a5de`
for PAL. Each suite records 490 firmware and authored fixture files.

The `0d06e637` archives add [28 counted-repeat intervals](#retaining-28-counted-intervals).
The source archive reproduces both suites byte for byte. The regional
archives and checksums are under
`build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/compact-history-v1/exports-0d06e637/`.
The extracted images pass ares v147 cold boot, all eight forwarded
buttons, viewport save replay, clean quit and all 16 battery stages.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `4c2bb0e9fd64ba95f7c6c5a854b94fb697fd6cf2a0da9ec519127fa3161cdd07` |
| `sgb-firmware-pal.tar.gz` | `c182cb2feb84b34c72e7d960f0d70b12b97f1e0968d08dda978ed35a7fda9ab1` |
| `sgb-firmware-source-0d06e637.tar.gz` | `634682aea9fa8c0447fb4950ad9276957fe3f025116b769b8c27ed59f205e6a2` |

The full manifest hashes are
`b963bad6a3a62276bb5bc813efc85a950e73492fd60bb01e16bd44f1a192f39f`
for NTSC and
`ad88b2500bff3296479638d5dd348dadd2b9278c08640e44971b6eaff303e1b8`
for PAL. The build reproduces 489 manifest entries plus the manifest and
its checksum list in each region.

The `24fbb667` archives add [the uploaded-note velocity adjustment](#uploaded-note-velocity-interpolation).
The source archive reproduces both 489-file suites. Each extracted
profile passes ares v147 boot, all eight forwarded inputs, viewport
replay, clean quit and all four battery stages with the open IPL.
Eight bsnes cadence runs match the `f287504f` pixel and timing checks.
Mesen 2.1.1 reproduces the same full-history timed write counts after
save and restore on all four profiles.
The hosted run completed all 19 jobs and all 984 cases in each region.
Its regional archives match these files byte for byte.
[Hosted velocity qualification and archives](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52341173865).
The archives and hashes are under
`build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/steady-gain-followup/exports-24fbb667/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `f7ec8b28d515edbe1783d06a9beecadcdcf8ddf91d9d383c049be57b684aaab6` |
| `sgb-firmware-pal.tar.gz` | `91b43628810e7728482d8af709560a2c82f867530ab2261f181c0097decdadf1` |
| `sgb-firmware-source-24fbb667.tar.gz` | `b9909b9d9ec57e889280191127962c1841f676d79436fbf6ebbbe6555aec78b2` |

The full suite manifest hashes are
`0259acdcf544cca784004cf94a6c17d628bfb535f02e49fe23c72dfdeb57f5c7`
for NTSC and
`99046016eabcb5ef73dc1281b09eba4f47b2c9b9e06dd1b6a718660f3230bd26`
for PAL.

The `f287504f` programs add [full counted-repeat history](#crossing-the-full-counted-repeat-history)
to both boards. The source archive rebuilds both 489-file suites byte for
byte. Each extracted profile passes ares v147 cold boot, all eight
forwarded inputs, viewport replay and all four battery stages with the
open IPL. The firmware archives and hashes are under
`build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/exports-f287504f/`.
The hosted run completed all 19 jobs and all 984 cases in each region.
Its regional archives match these files byte for byte.
[Hosted qualification and archives](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52336224484).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `aa784b11e4fa092e01e0a80ab25f043d0d5c5cbe1f0ab979e7a1f553679facdb` |
| `sgb-firmware-pal.tar.gz` | `e537c79695c0c4396a9c9fcad7cd94b8b67c48415bee77c829003636e2db1708` |
| `sgb-firmware-source-f287504f.tar.gz` | `75b70a42ced67e6467f296605cac96b69156bb5fec71ac50678751b47bd88520` |

The full suite manifest hashes are
`de1f7bbc5eada440e6684ea802c6b194929b477f4767f07f12c17349ab99f333`
for NTSC and
`499f84f49760a3731437e0890bddc6448d49ba6e2e0cec8c5af5cfc32f419e89`
for PAL.

The `20e7b453` programs also include the [solo score startup correction](#solo-score-startup).
The matching source archive reproduces both 487-file suites. Each
extracted profile passes ares v147 cold boot, all eight forwarded inputs,
pixel-exact viewport replay, clean quit and all four battery stages with
the open IPL. All 16 cartridge JUMP checks pass in all-open bsnes.
The archives and hashes are under
`build-sgb-portable/pal-viewport-followup-v1/audio-remaining/exports-20e7b453/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d7c935c7f4adb0fcb90cf92ef788369a81aeb3f5d0bb9b7f58574732237e8ca1` |
| `sgb-firmware-pal.tar.gz` | `6527e8a2a4dfa22a40623fcfea549ea54c9b02a4f200bcf42ea32a708df9ecf1` |
| `sgb-firmware-source-20e7b453.tar.gz` | `3e59501255991f5d807740d86dfb2df3855f6e0ce0de566b961c26929fa61031` |

The full suite manifest hashes are
`b8c25aad3fac025ab5b066308d93ecee8d101d8ac182f5fae78d0d8ff24eae37`
for NTSC and
`ea28025403820c3c094be0a4b0656ae6818d1360c00063afdeefe2a0863a5975`
for PAL. [Hosted qualification for `20e7b453`](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52331039727).

The `3254359b` programs include the [uploaded note-release correction](#articulation-across-varied-durations)
and both [late PAL viewport fixes](#pal-viewport-uploads-after-line-226).
Their source archive rebuilds both full suites byte for byte.
Ares v147 with the open IPL verifies boot, all eight forwarded inputs,
viewport save replay and all 16 fresh-process battery checks on the
extracted archives. Mesen 2.1.1 with the open IPL delivers 179/178
updates in NTSC and 179/179 in PAL across 179 sampled intervals, in
board order. All samples check the full viewport and border.
Mesen also replays 848/857 timed DSP writes in NTSC and 1,026/1,027
in PAL across a saved counted repeat. The 16 cartridge JUMP checks
pass in all-open bsnes. The Space Invaders Arcade replay matches
all 88 saved viewport checkpoints and the startup PCM peaks. Link
replay, live-DMA link replay and the four paired gate controls pass
ASan and UBSan with `halt_on_error=1` and leak detection disabled.
The archives and hashes are under
`build-sgb-portable/pal-viewport-followup-v1/audio-remaining/releases/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `4fd9fe1301a663b96d022ab60a80f4a747b70e925e6ca3e6a3acdb4d85de64b0` |
| `sgb-firmware-pal.tar.gz` | `d626b27bfde8c4d3b7baf5558ff6813e8369dbed85e867c8cc801dd46f2c9606` |
| `sgb-firmware-source-3254359b.tar.gz` | `71b9d5530a265d2efe0a9aee7e922c3399eeb1b1d7d8b263f1fd2a273f01720c` |

The full suite manifest hashes are
`f8fddbd350a2724bc09cc99ffb84aed8acd402c4dd6a0c33a8ec712b705050dc`
for NTSC and
`f84c0d2a9bed29ebbb52f1ab0c319bf166f2767119a066d95f425c52cbeb021e`
for PAL. The hosted workflow passed all 18 jobs, including both
980-case regional suites, all 16 cartridge checks and the eight
viewport cadence checks. [Hosted qualification for `3254359b`](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52325052722).

The `6fcb3f0f` programs include both [late PAL viewport fixes](#pal-viewport-uploads-after-line-226).
The extracted source archive rebuilds both full suites byte for byte.
The NTSC archive is identical to `9a360b63`. The two regions contain
their seven emulator images, manifests and checksums under
`build-sgb-portable/pal-viewport-followup-v1/final-exports/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `a9879a284c2bf732e338fb1392052fc001d1f61a47080d5f84a04eefe7cbd1fb` |
| `sgb-firmware-pal.tar.gz` | `c4401283bff7db81c0dc2ab50e66366c5378a8f75b027f379e861d67a4a1e8b7` |
| `sgb-firmware-source-6fcb3f0f.tar.gz` | `b169b50c420cd58b44c02711b0da14dc403dd75f6f0a7bfe7c52e97c63570813` |

The `9a360b63` archives include both cartridge return conventions and
the zero NMI pointer behavior. The extracted source archive rebuilds
both full qualification suites byte for byte. All-open bsnes passes the
16 cartridge cases and all-open ares v147 passes cold boot, input,
viewport replay and all 16 fresh-process battery stages on all four
profiles. The battery checks use the extracted regional archives.
[Cartridge return and NMI tests](#far-jump-through-a-bank-zero-return-trampoline).

The hosted qualification passes 980 of 980 cases in each region and
all 16 cartridge checks. The merged manifests match the local
reproducible builds. The hosted NTSC cadence checks match all four
local counter traces and verify every viewport and border pixel.
[GitHub qualification](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52310130176).

The archives and `SHA256SUMS` are under
`build-sgb-portable/cartridge-null-nmi-v1/exports/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `a9879a284c2bf732e338fb1392052fc001d1f61a47080d5f84a04eefe7cbd1fb` |
| `sgb-firmware-pal.tar.gz` | `e73a4d4bdbb0a262df716768b1b581a0d4752305263f56e9e4725763c048e872` |
| `sgb-firmware-source-9a360b63.tar.gz` | `ad2cff05e99adbffcde18016ed2cfc3b7cee791bf8d6a50346d731b8ff2c971c` |

The standard `ca19b98d` images include the
[guarded NTSC viewport receiver](#viewport-update-cadence) and
[recover the last rows across a full turn of the ICD bank ring](#ntsc-bank-wrap-follow-up).
The regional archives build reproducibly from the source archive.
Both board images in the NTSC archive pass cold boot, all eight forwarded
buttons, pixel-exact viewport replay, clean quit and all four battery
stages in all-open ares v147. The PAL archive is byte-identical to the
one qualified at `5c224246`.

The archives and `SHA256SUMS` are under
`build-sgb-portable/cooperative-promotion-v2/ntsc-viewport-followup/archives-ca19b98d/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `9ab1f6e64011a47e4f12ca26735080847ca352529de0ddb2962aff21e908ece0` |
| `sgb-firmware-pal.tar.gz` | `d5b6886d1f906f0d28d351da4bc087ad30b3cccf7cf3a42035076fbf1b1bf6fc` |
| `sgb-firmware-source-ca19b98d.tar.gz` | `7d4506a3d650804b38a255813f0a22edc6a69b69de22af01de86fdef0a5eeb0d` |

The previous `5c224246` images and their ares qualification remain in
`build-sgb-portable/cooperative-promotion-v2/ntsc-viewport-v1/archives-5c224246/`.

The standard `9584e6aa` images support
[four-command counted repeats](#four-command-counted-repeat-witness)
and reproduce the two high pitches measured in the linear control.
The source archive reproduces both complete 485-file suites byte for
byte. Each regional archive contains the corresponding seven emulator
images. All four extracted profiles pass cold boot, eight-button input,
viewport save-state replay and hotkey shutdown in all-open ares v147.
They also pass all 16 battery-write, relaunch, erase and empty-state
checks across fresh ares processes.
The files are in
`build-sgb-portable/cooperative-promotion-v2/cross-four-fit-v1/archives-9584e6aa/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `037513b80caabad93ce6a6e21c354aa4756553b84c232336d0d4f7e57d34a3b8` |
| `sgb-firmware-pal.tar.gz` | `2108d7bdea9253985243b5702297927b66d5bcc5f7d21f952310d85aa5f8c4fd` |
| `sgb-firmware-source-9584e6aa.tar.gz` | `c31195de0b74f84fd7c33477959df3e0c593ee1c8d147803eda38d2a71695522` |

The preceding `c815ab1c` images recover
[retained NTSC viewport rows across an unseen VBlank alias](#retained-rows-across-the-icd-vblank-alias).
The source archive reproduces both qualification suites byte for byte.
Each regional archive contains the corresponding seven emulator images.
The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-c815ab1c/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `27789712d31048359595c8e70bd4af17d5f909e8d8538176d1fb1eaf6923bf44` |
| `sgb-firmware-pal.tar.gz` | `48f5cf0c31f5f3bce3fececafbd95725f20f3b4b7024c7a2e9e3d202002162f0` |
| `sgb-firmware-source-c815ab1c.tar.gz` | `b33381c2150f4cc29e7c7e9f12c6edfabd5851428682ba00a9b51f071bec00f6` |

The preceding `6d80f8f3` images clear
[counted-repeat history between score passes](#repeat-history-between-score-selections).
Their regional archives come from the same images used in qualification.
The source archive reproduces both complete 483-file suites byte for byte.
The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-6d80f8f3/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `9f96cc88a07971eb694fbc3d93c42ae4fbd8a90738fd66c982ab3bc4bd443dc0` |
| `sgb-firmware-pal.tar.gz` | `dfe7e5b306c39629eb7403277465b2737645796df51977d4704807c9319e9544` |
| `sgb-firmware-source-6d80f8f3.tar.gz` | `8ef98ae9e0ca327bc56c3712c0206f8d765c6b3e3923b57c9e807f20d4991e42` |

The preceding `e071d5a9` images support
[counted loops spanning three phrase commands](#counted-loops-across-three-commands).
The regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the corresponding qualification
suite. The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-e071d5a9/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `bda5f666ec48bd1b1681c0b50c6173f38999208d6294e24ecbeb7dc2e4eb0c95` |
| `sgb-firmware-pal.tar.gz` | `3500804a4f37beeec8aaf1318a31284f88cbba25c312ddf56b1bf43fe1ed632d` |
| `sgb-firmware-source-e071d5a9.tar.gz` | `69f62bce7c3db5027bb686101fb314c3460edf2e8c2586d3f8afb0ab770ca3e4` |

The preceding `afe94df1` images support
[terminal loops with an interior target](#terminal-loops-with-an-interior-target).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-afe94df1/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `e60874fe8226c7530ff2e73640a5c3bceaeb13ef511fa2accdb8289a9ef2ada7` |
| `sgb-firmware-pal.tar.gz` | `b5cfaba5aa16cbda74966c6cf987dae14bade3f55954e9e24115c100feadbdcc` |
| `sgb-firmware-source-afe94df1.tar.gz` | `24f8c50efe906bc8693ef462b2693f00e7df079dff18c8383617591257cc9bdf` |

The preceding `ce6ede71` images support
[counted crossings with an interior target](#counted-crossings-with-an-interior-target).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-ce6ede71/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `a9f4dc76849b8a95aa38ce13eec9c1f9e7f6e6767b8c0f5388086545a16f94e3` |
| `sgb-firmware-pal.tar.gz` | `67e0500d110b9e79c808e7e84d118a20d14c0e7a731fc74edb24da637fda199b` |
| `sgb-firmware-source-ce6ede71.tar.gz` | `694df73515ba74bfceaa7047ff724e4865b6bdebb18d009b8a2f0e0b977384bc` |

The preceding `7dd02828` images support
[counted crossings that take the earlier jump](#counted-crossings-that-take-the-earlier-jump).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-7dd02828/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `8ac1690e7a40dc691b405172bc1c4b0120a0cc728f907f6b86909c6ec64fd5ea` |
| `sgb-firmware-pal.tar.gz` | `dbaac93d1f08228dcdad1f358f077aebefc7ac66e3e33982a55f2f23b1b655f1` |
| `sgb-firmware-source-7dd02828.tar.gz` | `9180821d39d6de59919484c2cb89f48ecaf7a1a61f763c0f80d68506cd07d391` |

The standard `3e38cbb0` images support the
[shared countdown across two wide phrase commands](#terminal-loops-that-include-a-counted-repeat).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-3e38cbb0/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `7ed2fe999d6c66782e9e7254156c42ae8d95f46e03200131654646c4712c4709` |
| `sgb-firmware-pal.tar.gz` | `263bfba36b216d06c71b4cf1d173ba54b212aa871ec394eb8cced9b3167d6c04` |
| `sgb-firmware-source-3e38cbb0.tar.gz` | `b5b421f699c7ee274bb91d790847869683509cca9576b90dda1cab2e4c1a971d` |

The standard `bda7cf2d` images play
[terminal loops that include a counted repeat](#terminal-loops-that-include-a-counted-repeat).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-bda7cf2d/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d3ab3bf8758833da4627fad978006bf9634f0ea5dc49aff62f3e2360456855ed` |
| `sgb-firmware-pal.tar.gz` | `dccaeff0af5413afd0066d1fa89d393135603300551d7de6fecb0191ef11004c` |
| `sgb-firmware-source-bda7cf2d.tar.gz` | `95041b0eaddb478582cf60b1d87551904de80169dc06b8b6ce518c448477358d` |

The standard `d58524ca` images
[end score validation at an empty channel table](#end-validation-at-the-empty-channel-table).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-d58524ca/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `ad8c36206f1e5a8bfc27605dfd6611819175965290d59809dc917ea05286b885` |
| `sgb-firmware-pal.tar.gz` | `021d5083a0c28e9b934ff6a32a2992811025192c148f9fa9848b27d761260074` |
| `sgb-firmware-source-d58524ca.tar.gz` | `782a568a029deaa55ac19377b1eb7dc0525ff9e8e8784a243a3994dd54c34640` |

The preceding `2645ad80` images play
[terminal loops after a counted repeat](#terminal-loops-after-a-counted-repeat).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-2645ad80/`.
Donkey Kong v1.1, Kirby's Dream Land 2 and Mole Mania also pass the
bounded input and audio smoke check in all-open bsnes on all four
profiles. The 12 reports keep cartridge and program hashes, viewport
hashes and PCM peaks in `phrase-counted-then-terminal-final-v1/commercial-smoke/`.
These runs cover startup and the scripted input sequence.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `52eab857a041cc2f58396310a12b2f6fa8ee9123bb23bbd4df6b01a5747af5db` |
| `sgb-firmware-pal.tar.gz` | `c80a0be4fb686fcd60434299d6bf934e0c7e8ec865a2d193b198df7d5e3da0e7` |
| `sgb-firmware-source-2645ad80.tar.gz` | `22331f410a38b70525faedbaa2a7fd358bdfa9a2c9e41889f1c54cfd6bbe54b8` |

The preceding `1b27f86f` images play
[sequential counted repeats after a long prefix](#sequential-counted-repeats-after-a-long-prefix).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-1b27f86f/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `e45621f3abdfb03326e627ddd6ea20a081df6d2c3e37a69450056c89ba26f7d9` |
| `sgb-firmware-pal.tar.gz` | `e432276c79ee1c4b29ad5292385bb5d7d6f706f796c0b6ad89641f1f7a9c45d8` |
| `sgb-firmware-source-1b27f86f.tar.gz` | `28ed3ef53a2c22ebb5474670e1089a0095ab4f63673d7c111866fe450fa02000` |

The preceding `3e1283de` images finish the current uploaded song at
[a pattern with no active channels](#a-pattern-with-no-active-channels).
Both regional archives reproduce from the checkout and extracted source.
All seven images in each archive match the full validation suite. The files
are in `build-sgb-portable/cooperative-promotion-v2/archives-3e1283de/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `e82061e7fb9d6670239f609b9aacf2a9fdb4e314b1658c5c59d6c1bd8b6216c8` |
| `sgb-firmware-pal.tar.gz` | `305eaeb48c605f1311ef3d795b9ad2d702ec0767af47da027c77dc183799a3a3` |
| `sgb-firmware-source-3e1283de.tar.gz` | `d85ae866a86aeaf4fa308592e427371c89cb621493e3b830cc5831d1ca00bc08` |

The preceding `21439119` images play an authored
[finite counted repeat after phrase 320](#a-counted-repeat-late-in-a-linear-phrase-list).
Both regional archives reproduce from the checkout and extracted source.
All seven images match their full suites and pass open-IPL boot and
save replay in ares v147 and Mesen 2.1.1 on both boards and regions.
The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-21439119/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `7703b777ee996f5289f9b1af9e614779e2915214b4b624bd2aa21e001d8cf5f3` |
| `sgb-firmware-pal.tar.gz` | `63dc122029fc36c6249188d611d1c6874164c7da933ca870537dd592e9b0fee8` |
| `sgb-firmware-source-21439119.tar.gz` | `6806abef8de09bd2a1cfe7278d6c61637c2112bc0e71a7ed87e45fd1aa107351` |

The preceding `ca6f7d39` images play authored
[terminal loops after a 384-entry traversal](#terminal-loops-after-a-long-linear-prefix).
The seven emulator images match the full test suites. Both regional
archives reproduce byte for byte from the checkout and extracted source.
Ares v147 and Mesen 2.1.1 qualify cold boot, input and save replay on
both boards and both regions with the open IPL. The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-ca6f7d39/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `71387f3c565a553c45e724b47b3a4b20d1c3a8120d3be2f9cf902efc6ca55494` |
| `sgb-firmware-pal.tar.gz` | `1fe86e658bc873eabd74d79349152dffb6d5b67b28e993210d7506b8348837e0` |
| `sgb-firmware-source-ca6f7d39.tar.gz` | `c8187f22da89c45bd5f412e92e9435cf815a6d9f328f3b0c324a4b25c6f207ac` |

The preceding `f4c6ef91` images play the authored
[512-phrase linear score](#longer-linear-phrase-lists) and keep
the 16,640-read bound. The two regional archives reproduce from the
checkout and extracted source. All seven emulator images match the
corresponding full suites. Ares v147 and Mesen 2.1.1 pass cold boot
and save-state replay with all three open images on each board and
region. The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-f4c6ef91/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `4e60ef1be5cb3dfb1b55ead222eec866704c8b1e96c32af4f4eb94246ec60a05` |
| `sgb-firmware-pal.tar.gz` | `e089fb6d58d3ba4e00cea70641a3f34c5a115163801bd117d67baf4c46a5015b` |
| `sgb-firmware-source-f4c6ef91.tar.gz` | `27842bbe6f22ef957e004c0357a6a2d326326e580827f3865143b7dd1883997a` |

The preceding `eaf20bc2` images play the authored
[8,200-note repeated score](#read-budget-reference). They validate up to
16,384 checked reads per traversal and reject the over-limit control
before it plays a note. The archives reproduce from both the checkout
and the extracted source bundle, and the seven emulator images match
their full suites. The four ares v147 and four Mesen 2.1.1 profiles
pass the standalone boot and save-state checks with the open IPL.
The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-eaf20bc2/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `5a6173e4c8e7813a858ca2c07482e357b5aa529ec57102edcbd7fd9c10f6099f` |
| `sgb-firmware-pal.tar.gz` | `49538978622a3d1f05c5820f4681592ff8b0e9dac801872504e12f5912c78f37` |
| `sgb-firmware-source-eaf20bc2.tar.gz` | `5ca05595cb4ee337d301c9a7c95763199462c9b12ed297cff94aad6fe8630411` |

The preceding `c1bdd7ec` images play authored scores with
[up to 255 phrase entries](#255-phrase-entries), including a loop
after the 254th entry. Both regional archives reproduce byte for byte
from both the checkout and the extracted source bundle. All seven
firmware images match the independently exercised test suites for ares
v147 and Mesen 2.1.1. The files are in
`build-sgb-portable/cooperative-promotion-v2/archives-c1bdd7ec/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d441e878e459e5a043f77bf51220667fd1d7c64867899fe49a27f8930a5ed516` |
| `sgb-firmware-pal.tar.gz` | `22e985003b022bf485251f8a9bd1098b4cdee07d463c0832704ddac13f5ba498` |
| `sgb-firmware-source-c1bdd7ec.tar.gz` | `b6d3a2b4b36fa5d47e48ff67cd17aad07e875e8136088f7ce487b974fad73d7b` |

The preceding `3a8d9bae` images play the authored
[4,101-note call and tie witness](#streamed-solo-gates) beyond the
former 4,096-position tie map. They retain the 8,192-read safety bound.
The archives are in
`build-sgb-portable/cooperative-promotion-v2/archives-3a8d9bae/`.
Builds from the checkout and extracted source reproduce both regional
archives byte for byte. All seven files in each region match the full
test suite's firmware. Ares v147 and Mesen 2.1.1 qualify cold boot and
save-state replay with all three replacement images on both boards
and in both regions.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `a7b3f0a4ba54c38f65ab3314dda45ade12c3c174ef93b257813d93d88e70f7b5` |
| `sgb-firmware-pal.tar.gz` | `6c7cc8a2a2c36002a0d758444d39b65a3f32bb63daeb0b6fbe0578ef9478d067` |
| `sgb-firmware-source-3a8d9bae.tar.gz` | `1ead190ab7e9bc35f6c6afc801d21caa3fed6aa7884b37caec4d14d66b956a6f` |

The preceding `8ebdb3da` images play the authored
[7,800-note score](#long-linear-scores-and-the-read-budget) on both
boards and in both regions. The archives are in
`build-sgb-portable/cooperative-promotion-v2/archives-8ebdb3da/`.
Builds from the checkout and extracted source reproduce both regional
archives byte for byte. All seven emulator images match the corresponding
full-suite build. On all four extracted profiles, ares v147 verifies
cold boot, eight buttons, viewport replay and clean quit with the open
IPL. Mesen 2.1.1 reproduces the viewport and 15 timed DSP writes after
restore on each profile. Reports are under `wide-linear-score-v1/`
beside the archive directory, in `package-open-ares/` and
`package-verified/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `8f3d0871d6f861d25ee74101823f2228e31156d3c9b8f38cea032feffcb14df9` |
| `sgb-firmware-pal.tar.gz` | `ab58423425f16dcbeb782f5740867f7561a9fe53b193c874fec66702c5cb0f88` |
| `sgb-firmware-source-8ebdb3da.tar.gz` | `9fd277cf7ea4b0773b6e4e1faa109f0fd36cd62f358d5e31345b63194d87afcf` |

The preceding `a97a9620` images include the four-player request correction
and play uploaded scores with
[up to 128 phrases](#longer-phrase-lists-and-late-loop-targets) and
[4,095 timed events with full solo tie history](#solo-ties-across-the-full-event-range).
They keep [modulation state independent across the eight DSP voices](#independent-modulation-on-all-dsp-voices).
The archives are in
`build-sgb-portable/cooperative-promotion-v2/archives-a97a9620/`.
Independent builds from the checkout and extracted source reproduce both
regional archives byte for byte. All seven files in each region match
the corresponding full test suite's firmware. All four extracted
profiles pass ares v147 cold boot, eight buttons, pixel-exact restore and
clean quit with the open IPL. Mesen 2.1.1 reproduces the viewport and
15 timed DSP writes after state restore on each profile.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `3c2c394b711b107b38a740ed6a610a619ec489e1eeb4ef7980407d121613c427` |
| `sgb-firmware-pal.tar.gz` | `9e1080f9470773eccf7e36fea4bf44716e462c8f2602a6326207e5b0a5a1943d` |
| `sgb-firmware-source-a97a9620.tar.gz` | `a4b0244f82d8ad6e3cc5d6a099c1fbff69c36c684afd2fee29afe1654f521fcb` |

The `1db40fb0` checkpoint remains in
`build-sgb-portable/cooperative-promotion-v2/archives-1db40fb0/`.
All four extracted profiles of that build passed ares v147 cold boot,
eight buttons, pixel-exact restore and clean quit with the open IPL.

The preceding `164df43e` archives remain in
`build-sgb-portable/cooperative-promotion-v2/archives-164df43e/`.

The preceding `b9214627` archives with isolated voice state remain in
`build-sgb-portable/cooperative-promotion-v2/archives-b9214627/`.

The preceding `38d7c718` exports and checksums remain in
`build-sgb-portable/cooperative-promotion-v2/archives-38d7c718/`. That build
superseded `92141f32` by moving [code out of a live voice record](#separating-the-tie-writer-from-voice-state).

The preceding `5825c36f` images
[play uploaded scores through 1,536 events](#extending-the-table-up-to-the-phrase-history-boundary).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-5825c36f/`.
Independent builds from the checkout and extracted source reproduce both
regional archives byte for byte. All seven files in each region match
the corresponding full test suite's firmware. All four extracted
profiles pass ares v147 cold boot, eight buttons, pixel-exact restore and
clean quit with the open IPL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `ddcc152e14f927ca78279aae406da47e7e8174036367ff27db6168673adece5c` |
| `sgb-firmware-pal.tar.gz` | `9c1396d94cd25d1609c242e7604c11daa8b2b2a555b3e2b644f58cc548d5c688` |
| `sgb-firmware-source-5825c36f.tar.gz` | `b40bc9c3cfa1908f55c23ca2a0f0e7c51031153305158049798f42797f67b8b2` |

The `5f616d9c` build adds the
[four-player request correction](#original-program-controller-comparison).
It is in `build-sgb-portable/cooperative-promotion-v2/archives-5f616d9c/`.
The checkout and extracted source reproduce the same regional archives.
The seven emulator images match the full test suite in both regions.
All four extracted profiles pass ares v147 cold boot, eight buttons,
viewport save and restore, and clean quit using the open IPL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `88bad3ac6fcd478093c574546ec7485064c0872e76115733d60c5ed77fcbb70b` |
| `sgb-firmware-pal.tar.gz` | `28861e95b2f58cc15addd17decd7610afc714d8b356757e826bc6f1bdc1aadc2` |
| `sgb-firmware-source-5f616d9c.tar.gz` | `39ad98c1042f01204968a47708928151efa5d2912aa88edbdd3969779ab8a99e` |

The standard `50586211` images
[play uploaded scores through 1,408 events](#full-use-of-the-packed-tie-table).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-50586211/`.
Independent builds from the checkout and extracted source reproduce
both archives byte for byte. All seven files in each region match
the corresponding full test suite's firmware.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `18d378e4bc955e745ca67094af4adef21f7c06b1bdd69a5a933f089a953280ef` |
| `sgb-firmware-pal.tar.gz` | `ebc2b592232e3c3e8fb0c533c632f4a83b49d9d00f14d536f6a3b82ea1ba8076` |
| `sgb-firmware-source-50586211.tar.gz` | `657871a15df9eb5a1a3cd43dcd34b1a12ffbe4344eae49327ef8569f97746fa3` |

The standard `8049637f` images
[close the active editor when palette selection is locked](#locking-an-editor-already-in-use).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-8049637f/`.
Independent builds from the checkout and extracted source reproduce
the archives byte for byte. All seven files in each region match
the corresponding full test suite's firmware.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `ee5aeda457c00a1cbed4d265009bbe6d0591d6977c345d75f897bcb4b9d963c6` |
| `sgb-firmware-pal.tar.gz` | `2ff4e71123e9683bf259dee3afca12ae17c4b681a1e6fb741fd33396b5a9dde4` |
| `sgb-firmware-source-8049637f.tar.gz` | `6190ecc24deded70f36df0b4d1d62615d0b2cdc117121a378ba13ed3681aae27` |

The standard `80c9685b` images preserve the active user palette when
[a game locks palette selection](#palette-ownership-through-the-icon-lock).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-80c9685b/`.
Builds from the checkout and extracted source reproduce both archives
byte for byte. All seven images in each archive match the full regional
test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `57839ee7e85b0de188fdfab9aaeabd63933b98daec03bacee275c72fed695474` |
| `sgb-firmware-pal.tar.gz` | `acfe5c83e9961c93ab8aa28938c8932ad628415da2c6a2268e31dc0714bd11f7` |
| `sgb-firmware-source-80c9685b.tar.gz` | `5dea14082e35b8c5312dbca737c02c7e360b0dc454384d67a93b8d20fabf68a8` |

The standard `1cb4648c` images follow the
[gameplay palette shortcut rules during cartridge masks](#palette-shortcut-during-an-active-mask).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-1cb4648c/`.
Independent builds from the checkout and source archive generate
byte-identical regional archives. All seven files in each archive match
the corresponding fully built test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `62bd2fff9ed54d76b7f239839560c249022a3379a6672ae47b77c0f299995887` |
| `sgb-firmware-pal.tar.gz` | `4e275c9abf1174c66c6755a84bf37c079e8e9e2c88fa7d8abf03ce7a5b3c90a0` |
| `sgb-firmware-source-1cb4648c.tar.gz` | `198fee8fbee54a9c0852a89a256b436c7cddabcc06133dc058ab5de215ce3f54` |

The standard `35f29518` images handle
[transitions between active screen masks](#switching-between-active-masks).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-35f29518/`.
Two builds reproduce each regional archive. All seven extracted images
per region match the full test suite's firmware. All four board and region
profiles pass viewport, input and save replay in Mesen 2.1.1 and ares v147
with the open IPL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d8e7586436eb80c7665b2c1ff9c71377cf5681a0ab9a9adce7bbd6e1f90f4339` |
| `sgb-firmware-pal.tar.gz` | `14b55dbd3395fe6807b27b2d1a4780323b3d890e04953cbee5ee7de3cba34fb7` |
| `sgb-firmware-source-35f29518.tar.gz` | `51c1d75db43a262f83e4ba370e619dbda293fc8de4241c3f61e6826a116c63a1` |

The standard `7954cdbf` images use
[exact title fields for all 26 automatic startup palettes](#license-independent-lookup-for-the-known-title-table).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-7954cdbf/`.
Two builds from the source export reproduce each regional archive. All
seven extracted images per region match the full test suite's firmware.
The exact images pass cold boot, input and viewport state replay in
Mesen 2.1.1 and ares v147 using the open IPL on both boards in NTSC
and PAL. Mesen tests A. Ares tests all eight Game Boy buttons.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `c14f1cb12e161e1cbbc9f77be485c5c37bed0649fbd5aedb7a7caaa5114742bb` |
| `sgb-firmware-pal.tar.gz` | `a4a82845af7479631160b5ae855680551d468834e0eed62189ccc8a960d94110` |
| `sgb-firmware-source-7954cdbf.tar.gz` | `c67b02fbc7dfa7f882c8d806fc862da795404f5ab46492f83bef2fc9ebbd0a31` |

The standard `46cc22d3` images recognize both
[Mario Land startup titles across license headers](#cartridge-start-up-checks).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-46cc22d3/`.
Two builds from the source export reproduce each regional archive. All
seven extracted images per region match the full test suite's firmware.
The exact images pass cold boot, input and viewport state replay in
Mesen 2.1.1 and ares v147 using the open IPL on both boards in NTSC and PAL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d9cf71f7f8c602bde4c872032a51424e7f4290af5906d9e23e397a5481f45fa5` |
| `sgb-firmware-pal.tar.gz` | `488c54c88a8401a1e821fa0880e3843de1569189a234e0e2913d322ebe658d8c` |
| `sgb-firmware-source-46cc22d3.tar.gz` | `71b06eba095cfaefc089f6eb592cbb14c2fde7c52704d1cffbf4d3c32e9b0019` |

The standard `388a26d4` images hold
[pending game palettes under an active mask](#direct-palette-and-mask-commands).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-388a26d4/`.
Two builds from the source export reproduce each regional archive. All
seven extracted images per region match the full test suite's firmware.
The exact images also pass cold boot, input and viewport state replay in
Mesen 2.1.1 and ares v147 on both boards in NTSC and PAL using the open IPL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `5217858d7e1d7ff22d5a89d065baa11861243b1e71f6b7cec80435cda9e99322` |
| `sgb-firmware-pal.tar.gz` | `f90c588e9aa9a5442c46b38e42e198b34af05dd5f680f184942fef7466c58c31` |
| `sgb-firmware-source-388a26d4.tar.gz` | `56ad040f6c93d2e780c0379704a0d732deecd922a2200285273c796834dbd03a` |

The standard `95b686e3` images validate
[alternate BRR loops](#brr-loop-targets-within-an-uploaded-range).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-95b686e3/`.
Two builds from the source export reproduce each regional archive.
All seven extracted images per region match the full test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `b2787001a62b1d9ba31ff8e6859018a60e3c03d71ab3c949317d6eed0fc8f100` |
| `sgb-firmware-pal.tar.gz` | `2e7e04635ee474cfbeb08403f43009df4ac198e7622b02f1998bc95a49b26b6a` |
| `sgb-firmware-source-95b686e3.tar.gz` | `c363ededbb16658d1716c3e8e57b1419f8470588aefb45cd9b3ccb839c16d971` |

The standard `7363a7b1` images handle
[attribute dividers beyond the viewport](#attribute-dividers-beyond-the-viewport).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-7363a7b1/`.
Two builds from the source export reproduce each regional archive.
All seven extracted images per region match the full test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d1be01293517a1f50cb78bc572b6d7b060c7a6db91e739a35794da2721b7fd3d` |
| `sgb-firmware-pal.tar.gz` | `a683b84d8f2e5fa704b1ea489a7c46b5d7207e4a83ee29ce8bb0908ec65e3164` |
| `sgb-firmware-source-7363a7b1.tar.gz` | `4d9f34cc7202ab1e5be0c1e8012397ae3810952392a73b41a32a9d6f576eb4be` |

The standard `83a9d2d2` images support
[adding samples to an existing catalog](#adding-a-sample-to-a-bound-catalog).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-83a9d2d2/`.
Two builds from the source export reproduce both archives. All seven
extracted images per region match the full test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `97b6e2edb237e2f2c644386964f66224ffdf111ce6900d9dd9cde8abaa99d5d7` |
| `sgb-firmware-pal.tar.gz` | `95aca19eaa9f7ff45a9591f0ddf041d4de59fdf384a365d617be79bbd1415bd8` |
| `sgb-firmware-source-83a9d2d2.tar.gz` | `9c780b8bbb115ca6988094c067edee8f056818661644902d03ac82a340e1fcb2` |

The standard `57166bf0` images support
[BRR loops stored in a separate sample upload](#brr-loops-in-separate-uploaded-ranges).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-57166bf0/`.
Two builds from the source export reproduce both archives. All seven
extracted images per region match the full test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d12c285b0e450d2965952a9950443a196a2b0b3a675ec87dd04ab6d5e68979f6` |
| `sgb-firmware-pal.tar.gz` | `de4e899c7c0de5dedc2160bc22845824b91c10c7eb4a979e30cede5f23c92ab5` |
| `sgb-firmware-source-57166bf0.tar.gz` | `3f11284c194e6e38fd42cf7e77434724f5eae6d3079e05e2a557ed8c9a4c9a2c` |

The standard `d2ee743a` images include
[BRR loop-bit compatibility](#brr-loop-bits-before-the-end-block).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-d2ee743a/`.
Two independent builds from the source export reproduce each binary
archive. All seven extracted images per region match the full test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `f15f1e388260d6983f6efccb4cb9fc0e18ccbd696f21fb4521f03d9593f6a581` |
| `sgb-firmware-pal.tar.gz` | `f014050cd070509f159cb37dda304c76c527153ba3972302d37d02e2e268c3c3` |
| `sgb-firmware-source-d2ee743a.tar.gz` | `d0147f832e1a3034602482d6ed0a3a276f92d23ed311cfdbb60ff574c3206c36` |

The standard `1dcd39e0` images include
[attribute rectangles beyond the viewport](#attribute-rectangles-beyond-the-viewport).
The archives are in `build-sgb-portable/cooperative-promotion-v2/archives-1dcd39e0/`.
Two independent builds from the source export reproduce each binary
archive. All seven images extracted from each match the full test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `27ecea7dd00d30e88d5ff43f5cb1b16279e9aef633d1c593b068ce526391217d` |
| `sgb-firmware-pal.tar.gz` | `7922fe007742549bf0f8933ad1a938baeea52d1d73815b5c615e3520ff9e4410` |
| `sgb-firmware-source-1dcd39e0.tar.gz` | `3285a53521cad901e63a7ab45fe5aa2592711f76977af908c8c9d721f2c50002` |

The standard `96283f70` images include
[sample patches within a replacement score upload](#patching-a-sample-in-a-replacement-score-upload).
Find them in `build-sgb-portable/cooperative-promotion-v2/archives-96283f70/`.
Two independent builds from the source export reproduce each regional
archive. All seven extracted images per region match the full test suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `c42b4e3e9fd72a14ccc4fe122f65ac7fb3c5ae33aefdfb916d1a8f31a0fd8cb3` |
| `sgb-firmware-pal.tar.gz` | `27d72b9c7876dc600d731654aad75a44fd3c1b153c3403bd3d7d88dec1c4e5f2` |
| `sgb-firmware-source-96283f70.tar.gz` | `48b54cef0af8e07ef0c991afea7f5eee3d0597beea3c8bf7da290b75062bce7e` |

The standard `1b6a1270` images include
[attribute selection without a stored palette bank](#stored-attribute-files)
and the earlier audio fixes. The archives are under
`build-sgb-portable/cooperative-promotion-v2/archives-1b6a1270/`.
The source archive includes the authored portable Game Boy fixtures.
Two builds reproduce both archives, and every extracted emulator image
matches its full qualification suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `3272854b56c3bd3fcca2146dad7662354044700d0c42b3208b4fdacb1f99b416` |
| `sgb-firmware-pal.tar.gz` | `46f69b08a121b6eedad53b14bc0cf4aa4662189403da1698cd4f773d626ba54a` |
| `sgb-firmware-source-1b6a1270.tar.gz` | `3b5742bf9713c815a68276bc5596f842295bd705845d780fe322a59c90fde9d7` |

The standard `980c004b` images include
[sample and instrument retention across score uploads](#reusing-uploaded-samples-in-a-replacement-score).
The reproducible archives are in
`build-sgb-portable/cooperative-promotion-v2/archives-980c004b/`.
Two builds from the source export reproduce both archives and all
seven extracted images match the corresponding qualification suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `58a1b72f2c89a0eff794fd30ec3347269e698809b1f3acabbae86da99bc5d3aa` |
| `sgb-firmware-pal.tar.gz` | `5f2e839c4dea7b838223225c1923e2f5c3e4ecea025125487526fd762aee753e` |
| `sgb-firmware-source-980c004b.tar.gz` | `5767d369a95f9d643706a6e7d9ad4c8d1a894fa4a2573cdab4aa8fc609bbe230` |

The standard `4148df24` images include the
[rejected-transfer recovery](#preserving-a-waiting-score-after-a-rejected-transfer).
The archives and checksums are in
`build-sgb-portable/cooperative-promotion-v2/archives-4148df24/`.
Two separate builds from the source export reproduce both archives.
Each extracted file matches the corresponding full qualification suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `8a9c9b7592a05ad3c3f49c11c879b7eaabd71b3b67a2603619c94a7a260a0cbe` |
| `sgb-firmware-pal.tar.gz` | `d0bb06c3a8f372aea36edf129b3ba54df05ff1693e45f0753e8fee7abb0ac79c` |
| `sgb-firmware-source-4148df24.tar.gz` | `ba4ebec8f96532633d82b475a42c4c7f6b72a3212554193e9dd3d4ef1462529c` |

The standard `f8f2d14` images include [earlier score-driver preparation](#preparing-the-score-driver-before-the-first-play)
for near-capacity and full-capacity sample uploads. The packages are in
`build-sgb-portable/cooperative-promotion-v2/archives-f8f2d14/`.
Two independent builds from the source archive reproduced both regional
archives. All seven extracted images per region match the full validation
suites in `full-cache-prefetch-trial/final-ntsc/` and `final-pal/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `f5ba2e76b200638396f3b4ecb69dc29d865478877a0cf2fac2b755c5d0ec6b3d` |
| `sgb-firmware-pal.tar.gz` | `ddf46cb49704add088ecf248b0eff5b449156e3cf1729895b7547d9a91d7232f` |
| `sgb-firmware-source-f8f2d14.tar.gz` | `97ea4280fc8cc55bcc714c13c744d2d3407faff7368c247de8fc00ceec66d1f8` |

The standard `d25c088` images include the
[40-tile one-pixel drawing pool and corrected slot conversion](#forty-one-pixel-characters).
The reproducible archives and checksums are in
`build-sgb-portable/cooperative-promotion-v2/archives-d25c088/`.
Two independent builds from the source archive produced identical
binary archives. All seven files in each archive match the full
regional validation suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `187fb729970055a117ca70015857c52810ff3c39876268faa5f385a31e1466b7` |
| `sgb-firmware-pal.tar.gz` | `7ad337b4ac54b87e403134f7679fc42aece0b926e1308f4eefa07a8715b68728` |
| `sgb-firmware-source-d25c088.tar.gz` | `16bfb9eb0267e0a02727044d78c49aabcd5959c51e539d25cecf5a9728ecb81a` |

The `62a4775` standard archives reuse [untouched driver cache pages](#reusing-the-untouched-part-of-the-driver-cache)
after a large sample upload. They are in
`build-sgb-portable/cooperative-promotion-v2/archives-62a4775/`.
Two builds from the extracted source reproduce each regional archive
byte for byte. All seven files in each archive match the full validation
suites under `fallback-retained-cache-trial/suite-ntsc/` and `suite-pal/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d0aa15e16b1d00e22c37e29bf8e00f99637ed60feb45cce55496d020175a9ac6` |
| `sgb-firmware-pal.tar.gz` | `6325d79526f03e64457958726b313f5fb033a1d169facea638b041d301d58776` |
| `sgb-firmware-source-62a4775.tar.gz` | `8142c9cc81937430a80ddda14c39ab27805134c49b885c5d9461fbb833712e60` |

The `4fc0875` standard archives include
[the faster cold-boot upload](#cartridge-start-up-checks).
They are in `build-sgb-portable/cooperative-promotion-v2/archives-4fc0875/`.
All seven images per region match two builds from the extracted source
archive and the full suites in `boot-ipl-byte-loop-trial/qualified-ntsc/`
and `boot-ipl-byte-loop-trial/qualified-pal/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `030fdcdeed206ac90f9ceec730b2a7fad436b6e965469215e137d31bb3360d77` |
| `sgb-firmware-pal.tar.gz` | `60651d6c763bc0fac119c9a8d4bf46041c3ee3295f41c2fa417e38abf698fd21` |
| `sgb-firmware-source-4fc0875.tar.gz` | `380e86e5ea6caf98814846a7792ba1188aed2b454230642b6aca5b3a8a7a7257` |

The preceding `655a940` standard archives include
[the faster acknowledged byte loop](#acknowledging-main-player-bytes-inside-the-slice).
They are in `build-sgb-portable/cooperative-promotion-v2/archives-655a940/`.
All seven images per region match two builds from the extracted source
archive and the full suites in `fallback-transfer-loop-trial/qualified-ntsc/`
and `fallback-transfer-loop-trial/qualified-pal/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `48b15fbd98898dd45c969a0916663265171bf377d71c26d4a696d9d119724f2c` |
| `sgb-firmware-pal.tar.gz` | `229bd3c00ac3bffd022fda90f6a51c86469699661b4e63bc53f4d1999bbb88f8` |
| `sgb-firmware-source-655a940.tar.gz` | `a44c01c19601caa0532a4c381a2bd841b33d94b72801da433e9680a2fc3193fc` |

The preceding `62ba9e2` standard archives include
[faster fallback installation](#shorter-replay-after-the-fall-back-to-ipl).
They are in `build-sgb-portable/cooperative-promotion-v2/archives-62ba9e2/`.
All seven images per region match two builds from the extracted source
archive and the full suites in `fallback-slice-trial/qualified-16-ntsc/`
and `fallback-slice-trial/qualified-16-pal/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `0444edeb56aa7a4f69bcf561cbf2293e847de3f547417ef5caf1e9098a85e00e` |
| `sgb-firmware-pal.tar.gz` | `0f2a22656d9d7fe4d6d06551c04e9f886388bb87eef7481e793962ce245677db` |
| `sgb-firmware-source-62ba9e2.tar.gz` | `8a576e0352409196e10780267460a3ff26ec129c9b8c0c96350d263e7774ab3a` |

The preceding `bd7dbe7` standard archives include
[boot-time installation of the score extension](#installing-the-score-extension-at-boot).
They are in `build-sgb-portable/cooperative-promotion-v2/archives-bd7dbe7/`.
Two builds from the extracted source reproduce all seven images per
region. The extracted archives match the images under
`boot-extension-trial/final-ntsc/` and `boot-extension-trial/final-pal/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `46b937bc90ca40205ac9e45bf25069b2988cca0935eb4b693e490366fb32ac2f` |
| `sgb-firmware-pal.tar.gz` | `31e966d97be74c16e0de8acc7b9713aa948532ac0347cd29030444273facfbe1` |
| `sgb-firmware-source-bd7dbe7.tar.gz` | `3bcfc1f5d22ac746f8954e3782a08790db8a9f87f1d44552fa3b4bc291ecde73` |

The preceding `1d695ee` standard archives
[keep the score cache above larger sample preloads](#keeping-the-score-cache-above-sample-preloads).
They are in `build-sgb-portable/cooperative-promotion-v2/archives-1d695ee/`.
Two builds from the extracted source reproduce each regional archive.
All seven extracted images per region match the full validation suites
under `high-cache-trial/suite-ntsc/` and `high-cache-trial/suite-pal/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `8b0b2d6ff31a68ccd3693bb2b861c75a8f1ba80348746aa57d0cab82af8387e4` |
| `sgb-firmware-pal.tar.gz` | `bcaaf9d6d782e7b3005ed89845e1e77ba55a49357f961130dcc17c66e107297f` |
| `sgb-firmware-source-1d695ee.tar.gz` | `df1ea29b4a891fbf882db990b06fa6a051e4f13980a470ca2cedebf6e7ecf615` |

The preceding `3185950` standard archives add
[fallback echo cleanup](#retiring-the-cache-after-a-large-sample-preload).
They are in `build-sgb-portable/cooperative-promotion-v2/archives-3185950/`.
Two builds from the extracted source reproduce each regional archive
byte for byte. All seven files match the corresponding full suite under
`exact-3185950/` and the images used for the focused emulator checks.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `4a89c0baccdaea33d5ab7cb0ee0d97f821df45cc40ce3825f7c415e4314a01eb` |
| `sgb-firmware-pal.tar.gz` | `06341990b17298fb304147230ee310f3cdcee52d812e765f0a58818ab12dc547` |
| `sgb-firmware-source-3185950.tar.gz` | `45cde9deb5c994ac8243c345fb96a4cc9c8d8e1757a3e616cf41445e00a1be9d` |

The preceding `1a0c3cf` standard archives restore
[short scores and rapid uploads](#cooperative-score-driver-promotion).
They are in `build-sgb-portable/cooperative-promotion-v2/archives-1a0c3cf/`.
Two builds from the extracted source reproduce each regional archive
byte for byte. All seven extracted images per region match the full
test suites under `exact-1a0c3cf/` in the same checkpoint.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d1dd3d644f881e840e92eb3c998a818a9c5fb29c7f4d83922ef35a5b47d6e730` |
| `sgb-firmware-pal.tar.gz` | `c6d80856196ae69e8640e792b613cd3ec861a772169cae0421e6a5b07d947024` |
| `sgb-firmware-source-1a0c3cf.tar.gz` | `1540289800aeb89777520981d9323bca4f69dd10f649266211a9b1660cf5357d` |

The preceding `3a3fb21` standard archives add
[in-place BRR sample updates](#updating-bytes-inside-a-loaded-sample).
They are in
`build-sgb-portable/active-catalog-v1/bound-replacement-probe/resident-brr-trial/archives-3a3fb21/`.
The extracted source reproduces all seven images per region, and
those images match the full cartridge suites.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `8ced85e0663226eaade6b86a65ad64a5fa9c8c9567e257d0cf1c292a40dc9886` |
| `sgb-firmware-pal.tar.gz` | `9ea1d03ed2789364b70e7f09e581cc37c419e048260ffe6b27df4abde4841336` |
| `sgb-firmware-source-3a3fb21.tar.gz` | `2a6bbc9e23a780325860be9592b2271b4eb864887009e27cadf7171cbfda7ba0` |

The preceding `04c3893` standard archives add
[catalog edits without a sample upload](#updating-a-catalog-without-reloading-samples).
They are in `build-sgb-portable/active-catalog-v1/bound-replacement-probe/archives-04c3893/`.
The source archive reproduces all seven images for each region. Each
binary archive matches the images used by the catalog checks.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `59ec8ce46bcc07003b6d962fcf2e264bf511ad11ac461fc98ac21228fbbc855c` |
| `sgb-firmware-pal.tar.gz` | `e7e3672fe9800ae0d1f90f7b175e1d2a9271d36fbc6be48e3881690e0c7da96d` |
| `sgb-firmware-source-04c3893.tar.gz` | `75d1d2989748d1be05f86b258200392cbad7e8a71744a7ab45f8f804db8caafe` |

The preceding `67ebbb2` standard archives add
[split sound catalogs after the first playback](#split-catalog-uploads-after-playback).
They are in `build-sgb-portable/active-catalog-v1/archives-67ebbb2/`.
Each regional archive matches all seven images rebuilt from the extracted
source. All four ares v147 profiles boot with the open IPL, accept all
eight inputs and reproduce the viewport after loading a save state. The
all-open bsnes viewport check keeps 180 coherent samples per profile
after a 650-field settle, with 149/159 distinct NTSC updates and 178/174
PAL updates in SGB1/SGB2 order. The older `b7fbd37` packages have a
separate qualification run.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `56515c3ccee7116d38b190b7d2fe1586923d21464400af20e22d67257b0059c4` |
| `sgb-firmware-pal.tar.gz` | `6bd3b37fb31b9335d7914342b07fd663a2372d8f372473b6b552cb667f79c00f` |
| `sgb-firmware-source-67ebbb2.tar.gz` | `f57f6459e5645a29472459d4734f17eedcbd59484c975a4447127c7ece193d11` |

The preceding `b7fbd37` standard archives restore
[rapid sound uploads](#rapid-uploads-during-the-cache-promotion) while
retaining both echo fixes. The archives and checksum list are in
`build-sgb-portable/echo-compound-v1/descriptor-echo-inhibit-v1/rapid-bsnes/deferred-promotion-trial/archives-b7fbd37/`.
The extracted source reproduces all seven images for each region. Every
image matches the manifest used for the focused emulator checks.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `440f05b9bf4ffd10ba373715915a7e65346c137352320960054c7170e90ea151` |
| `sgb-firmware-pal.tar.gz` | `ce1bd78a219895d808f43504513a753d67d12909b6fa60354447f09be27c3f4e` |
| `sgb-firmware-source-b7fbd37.tar.gz` | `b004ce20e9c13133df665efc3ef8568545890f899e96256727fdf05bd36c1166` |

The preceding `0d3ce15` standard archives protect
[sample uploads from the previous echo ring](#sample-uploads-into-the-previous-echo-ring).
The archives and checksum list are in
`build-sgb-portable/echo-compound-v1/descriptor-echo-inhibit-v1/archives-0d3ce15/`.
The extracted source reproduces all seven images for each region.
The focused checks pass. Two short-interval sample uploads were
silent on NTSC SGB1 in the broader qualification of these images.
[Rapid-upload investigation](#rapid-uploads-during-the-cache-promotion).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `677926c685e66308562328abc8c9490584abaa24a673ba6d290285c20f7d260e` |
| `sgb-firmware-pal.tar.gz` | `5e5904c08268cc940e380fcb33b78d59a0dc4d8607a0a18c670156ba12542f00` |
| `sgb-firmware-source-0d3ce15.tar.gz` | `ae73a543e7e5886b86b14696c1a04dd3e44e5d46d3010e0cbb7cb402c4ec92c9` |

The preceding `cd79f7a` standard archives clear the
[retired SPC driver cache before echo can use it](#retired-driver-cache-in-echo-ram).
The archives and checksum list are in
`build-sgb-portable/echo-compound-v1/cleared-cache-v1/archives-cd79f7a/`.
The extracted source reproduces all seven images for each region.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `e1a94bda356402178c9c8655685d63aafea2f0200a8ec766299d4c7ef52bbab4` |
| `sgb-firmware-pal.tar.gz` | `8f97dfab0e924fad87dbca1b1bdb40989d59259450aacf4c029bd2caf648eaa3` |
| `sgb-firmware-source-cd79f7a.tar.gz` | `23b638edf484b2413d55ddcf45cafa2a8f4e26f9d80e517afdaf8b651c8f5565` |

The previous `d759486` standard archives protect the
[echo ring when restarting a score](#restarting-a-score-while-its-previous-echo-ring-is-still-latched).
Both region archives reproduce all seven tested images when rebuilt
from the extracted source. The archives and checksum list are in
`build-sgb-portable/echo-compound-v1/score-restart-v2/archives-d759486/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `18a7e2bf9ba59416ad70ce51d76753b114be5a01484a5ff720fbae6450d02784` |
| `sgb-firmware-pal.tar.gz` | `1f57ec6f37026ce18dc3d9728b8c52bbbf6a0fb4a160b07553e2cb72c297e119` |
| `sgb-firmware-source-d759486.tar.gz` | `d0935d1dc16780b2ef08aa4282c2d14818d94112b6f7c35f20cdad639c1b2f5a` |

The previous `cbc66ab` standard archives apply the
[right-before-left echo return order](#stereo-return-order-during-a-resize).
Builds from the extracted source match all seven verified images for
each region. The archives and checksum list are in
`build-sgb-portable/echo-compound-v1/post-enable-mixer/guarded-inhibit/due-filter/right-return-first/archives-cbc66ab/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `ab2418615543a5d8347444cca2b63d9cfb6c30f4a69fe3183d2035d48ad9937b` |
| `sgb-firmware-pal.tar.gz` | `a17eb5887ca318072d56126a442ead52a9cd569759d8e7713370b14e673590cb` |
| `sgb-firmware-source-cbc66ab.tar.gz` | `dc1351b069654b4a06ca86fa0788943789dda4cc1eb762417034f42c5f3a1126` |

Source archive `sgb-firmware-source-1b43c8b.tar.gz` includes the
[override-aware decimal export](#local-decimal-palette-passwords).
It is stored under
`build-sgb-portable/decimal-export-v1/override-aware-verified/archives-1b43c8b/`
and hashes to `8e58531329852b81124365e07d412780dfd7ea025676d89f64a4f79809d23dac`.
The extracted source produces both standard archives byte for byte
against the `2c2b6c9` archive hashes below. Configured builds compile
local mappings supplied by the user.

The `2c2b6c9` images add [pre-key-on filter updates](#filter-changes-precede-the-due-note).
The binary and source archives are stored locally under
`build-sgb-portable/echo-compound-v1/post-enable-mixer/guarded-inhibit/due-filter/archives-2c2b6c9/`.
Extracted source reproduces all fourteen regional firmware images.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `67433f4a275b5e1f2fcd9dd5ac1c7a4c397c7b55f6d3f7bf8a549954d15ee7d1` |
| `sgb-firmware-pal.tar.gz` | `8a2ee7fbb08c2073ca59ff3045f8c896fc89f776fa6fa8596768a516cf4bf7cc` |
| `sgb-firmware-source-2c2b6c9.tar.gz` | `a3d161248c7917e6a2ad3e53c1890a50b5ca1aaf57c1b82b703b4fd224c8d307` |

All four profiles pass the twelve filter-order cases and eight extra
filter-ID controls in the GBB diagnostic host. Ares v147 with the
open IPL passes eight inputs and viewport replay on all four. Mesen
2.1.1 with the open IPL replays all 15 timed DSP writes on each
profile. All-open bsnes renders 180 coherent viewport samples per
profile, with distinct updates of 148 and 156 in NTSC and 177 each
in PAL across 179 intervals. Its paired echo resize and inhibit
playback checks pass on NTSC SGB2 and PAL SGB1. Five native emulator
contracts pass with ASan and UBSan, with leak detection disabled.
Run reports and hashes are in `due-filter/milestone-2c2b6c9-validation.json`
in the same evidence directory.

The full PAL SGB1 effect sweep also passes all 73 effects, the combined
effect and retrigger on these exact images. Both SGB1 regional effect
sweeps and attribute-file witnesses pass in the current batch. The full
regional inventories continue separately.

The `5ae2a6c` images include [the two-stage echo resize](#restoring-the-mixer-after-a-buffer-resize).
The two regional binary archives and corresponding source are in
`build-sgb-portable/echo-compound-v1/post-enable-mixer/guarded-inhibit/archives-5ae2a6c/`.
Builds from the extracted source reproduce all seven firmware images per
region. The extracted binaries match the full validation suites.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `a68445da899025bf62ae7f3f42977de72718684a5655ad0146de8f824953b44f` |
| `sgb-firmware-pal.tar.gz` | `b2b23d9c0c5fe93b664c26357a4b23cc7f455683bab2ab21b23b368f9cce64fd` |
| `sgb-firmware-source-5ae2a6c.tar.gz` | `4ce2a8c83bc8929a06c0caedd99c931089f69548c6652ad4c5a94e4b8fa290c1` |

On all four profiles, all-open ares v147 passes cold boot, eight input
presses and releases, and save replay. Mesen 2.1.1 with the open IPL replays
the viewport and all 15 timed DSP writes. Stock bsnes passes eight inputs
and reset using its built-in firmware resources. The all-open bsnes runs
pass eight paired echo playback checks and all 16 fresh-process battery
stages. All 180 scanout samples are coherent on each profile. The distinct
update counts over 179 intervals are 143 and 157 in NTSC and 177 and 175
in PAL, in board order. The exact-image runs are indexed in
`guarded-inhibit/milestone-5ae2a6c-validation.json` under the same evidence
directory. The complete 786-case all-open inventory per region is a
separate qualification. The all-effects runner reached its wall limit
under concurrent load. A separate exact-image NTSC SGB1 run completed
all 73 effects, the combined effect and retrigger checks in 606 seconds
of wall time and 227 seconds of CPU time. The PAL all-effects timeout
and the full inventory remain open.

The standard `520293a` images include
[echo sends during a pending or active return fade](#echo-send-while-a-return-fade-is-pending-or-active).
The seven emulator images for each region match the qualified full
suites when built from the extracted source. The regional archives,
matching source and checksums are in
`build-sgb-portable/echo-compound-v1/archives-520293a/`.
All 180 sampled fields remain pixel coherent in each bsnes run. The
distinct updates are 149 and 157 in NTSC and 175 and 176 in PAL, in
SGB1 and SGB2 order. The exact-image report index is
`build-sgb-portable/echo-compound-v1/milestone-520293a-validation.json`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `86091bb9ae5b51d24aabbff05ef858ec3da8aa1c666cda5954b0f0100ce6a5af` |
| `sgb-firmware-pal.tar.gz` | `c851c83bf9993acda50829483a528257917f7c8b30d6c0a7c50dd91487c65254` |
| `sgb-firmware-source-520293a.tar.gz` | `bedd47a0bcd4ac3de36364577fb4048abd3a699ed748c06ff2e994dcd2dec65e` |

The standard `f12316c` images include
[uploaded scores with up to 1,280 timed events](#extended-timed-event-history).
The two regional binary archives and their corresponding source archive
are in `build-sgb-portable/score-extension-v1/archives-f12316c/`.
Each firmware-only build from the source archive reproduces all seven
images used in its regional qualification suite. Both binary archives
extract with matching member checksums. The full-pixel bsnes cadence
sample still gives 146 and 159 distinct updates in NTSC and 174 and 178
in PAL across 179 intervals, in SGB1 and SGB2 order. The exact-image
reports and checksums are indexed in
`build-sgb-portable/score-extension-v1/milestone-f12316c-validation.json`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `ce396ffcc9c9b77138f75642a8beaf9f3eba478b723986d8615fede43914fe86` |
| `sgb-firmware-pal.tar.gz` | `3bf192910ad8eca8e4df12f718c33e8870a421e03ebf35c83748c1fe7eac53a7` |
| `sgb-firmware-source-f12316c.tar.gz` | `673b52e60d3be672f39d004326f203122f648d848d7b408d814b3e26c3ada461` |

The standard `d1a319c` images include
[viewport recovery across the ICD VBlank alias](#retained-rows-across-the-icd-vblank-alias).
The archives are in `build-sgb-portable/viewport-row-deadlines-v1/archives-d1a319c/`.
The source archive rebuilds all seven members for each region. They match
the full suites used for qualification. The full-suite manifest SHA-256
values are `666fe61d0050776a93f6bbd4ac700a3d9da0a09fdfda76ddf359df638455ab4f`
for NTSC and `fe3761c3ec57a9418528aaf406d189d377ab3871aa3d27f79e566404182f5dec`
for PAL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `7593418c7979bbb81690e03a567079ad0b4f77d22dc8add76d67a4c98771368a` |
| `sgb-firmware-pal.tar.gz` | `323f11a548db02ef6f3fe03028bf495bc38520170834749c104ae7e2cf2d102f` |
| `sgb-firmware-source-d1a319c.tar.gz` | `f4e8f187f2255dd751c96868b4890e03d3eeb55cf7530e0953a7eb1f518558f5` |

Both extracted binary archives pass inventory verification and match the
seven qualified images in their respective full suites. The exact
standard images pass twenty all-open bsnes display checks and eight ICD
ABI checks across both boards and regions. All four all-open ares runs
pass cold start, eight controller inputs and save-state replay. The
matching four Mesen runs reproduce the viewport and fifteen timed DSP
writes after restore. Native GBB verifies its six serial cases, including
the disconnected SGB1 line and SGB2 transfers under either clock source.
All four bsnes battery checks pass across fresh processes. With the local
palette options enabled, all four profiles pass 257 exact password checks
and reproduce all 32 user presets and the automatic Super Mario Land
palette.
Report and image hashes are indexed in
`build-sgb-portable/viewport-row-deadlines-v1/milestone-d1a319c-validation.json`.

The source export for `82caa02` includes
[decimal password generation with a local shade table](#local-decimal-palette-passwords).
The standard binary archives match the `0d8929e` builds byte for byte.
Both regions rebuild from the extracted source. The directory
`build-sgb-portable/decimal-export-v1/archives-82caa02/` contains the
two regional binary archives, the source archive, and `SHA256SUMS`.
The source archive SHA-256 is
`5f0cfa43c8491d91eb1b089dec3fa83a806e1f5d5c76f34511b4d90b80b8e285`.

The standard `0d8929e` images include the
[32-tile one-pixel drawing pool](#larger-one-pixel-character-pool).
All seven images per region match the full validation suites after
building from the extracted source. The binary archives include the
regional manifest and member checksums. They are in
`build-sgb-portable/pixel-pool-32-v1/archives-0d8929e/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `1b9816c6d3139e324bb4ee2af4b7266e096eaa63d144113818d19dda186bf3e0` |
| `sgb-firmware-pal.tar.gz` | `16b224185ef3f2e33905ae7636a60bc410238cd2e82c614172e3f62ea4857858` |
| `sgb-firmware-source-0d8929e.tar.gz` | `54fcd5e4a4b00f4746b6797129534a4a6eb98af1186484d08e3b23daa4575ed7` |

The standard `5f2737e` standalone images include the
[PAL viewport DMA schedule](#coherent-frames-and-missed-updates) and
[solo and paired voice-fade fixes](#running-voice-fades-across-paired-patterns).
The archives are in
`build-sgb-portable/viewport-phase-comparison-v1/archives-5f2737e/`.
Building the extracted source reproduces all seven images per region
from the tested full suites. The NTSC archive also matches the
`7369e9b` archive byte for byte.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `413dd7ae4c141834b6182d95d72b2f910b9a235548db7d5529e48f02dc423125` |
| `sgb-firmware-pal.tar.gz` | `2526cb6586be53e2075a8dad2ce0e0993d4874d4fca2df97d05c9866b0d1d73d` |
| `sgb-firmware-source-5f2737e.tar.gz` | `2c0c9ca7531d66dedaf7488c04a284ac64aeb837220ea6ed55b54fbdc90abc4d` |

With the earlier `7369e9b` images, the staggered score starts from cold
boot and plays through to silence in all-open bsnes on both boards in
both regions. Ares v147 executes the cartridge-owned SPC code and exits
through its quit hotkey on all four profiles. The reports are under
`build-sgb-portable/score-tail-fades-v1/paired-live/`.
The new PAL images also execute cartridge-owned SPC code in ares v147
and quit through the hotkey on both boards. Mesen 2.1.1 with the open
IPL passes PAL reset and timed sound replay for both boards.
GBB's portable palette, sound-hook and staged-asset contracts pass on
the new sources. The native serial, SGB host, SPC700, IPL and 65C816
contracts also pass. All four selected PAL bsnes capture and
packet-poll cases pass across the two boards, including the alias
and LCD-off controls. bsnes on the new PAL images restores five
framebuffer checkpoints and the audible effect on each board. The
older PAL images and new images both differ in PCM from the first
sample after state restore with this core.
Both exported PAL images also pass fresh-process battery write, read,
erase and final empty-state checks in all-open bsnes. Ares v147 restores
the exact saved viewport and forwards all eight buttons on both PAL
boards. The per-image reports are indexed by
`build-sgb-portable/viewport-phase-comparison-v1/milestone-5f2737e-validation.json`.
Both exported regions pass the native cable witness. SGB1 reads
`FF` from its disconnected serial line. Each SGB2 profile
exchanges the two distinct bytes with either peer supplying the
clock and replays the exchange from a three-bit snapshot.
Bounded private cartridge runs of Donkey Kong v1.1 and Kirby's Dream
Land 2 show changing viewports and audible output after input on all
eight board, region and cartridge combinations. The reports contain
hashes, input checkpoints and PCM peaks under
`build-sgb-portable/viewport-phase-comparison-v1/local-title-check/`.

The earlier `25d22d2` standalone images include
[resident playback between sound transfers](#loading-samples-before-the-score).
They are in `build-sgb-portable/spc-asset-order-v1/preload-cache/archives-25d22d2/`.
The source archive reproduces all seven images for each region. The
extracted binaries match the full validation suites.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `4ff74de65a595cdff6e8e87f2f25ef5293859c3dec234f3b2a642dc95b96a1fa` |
| `sgb-firmware-pal.tar.gz` | `8e3246a9687eacdbbf1b0a4316afe3e4e5a93965ac2d6f7a15adcd5af2cbcdb2` |
| `sgb-firmware-source-25d22d2.tar.gz` | `dde87702bb8224e7e7573ffec7bc36b87496e4367d9f816a9a3f13b25cd6205e` |

The four ares v147 runs with the open IPL execute cartridge-owned SPC
code and show the completion screen. All four quit through the emulator
hotkey. The all-open bsnes scanout sample retains 180 coherent fields
per profile, with 139/149 distinct NTSC updates and 160/162 PAL updates
after 250 settling fields, in SGB1/SGB2 order. The reduced reports and
input hashes are in `preload-cache/qualified/`.
The sound-transfer sequence including reset passes in all four profiles
with the all-open bsnes core at SHA-256
`6e86b4720be03777b1959ebdc88a32742a82eefd56063f9e80e7995712d5d483`.
A different open-boot core at SHA-256
`540bcc3b8054055c399e51912faaa1436d814eb6413abcea2a65ff977a05d0b2`
has silent audio after reset on the SGB1 NTSC sound witness, including
the preceding `8257dff` control. That build's reset behavior remains open.

The preceding `8257dff` standalone images are in
`build-sgb-portable/spc-asset-order-v1/archives-8257dff/`. Building the
extracted source reproduces all fourteen firmware files from the
corresponding NTSC and PAL full suites.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `af619d4903e0919c412fd314e2c3f92e9d2d3cec618806e40979b2990d4e4352` |
| `sgb-firmware-pal.tar.gz` | `54622f8e2d1d61134627ba63b4b44b4f9eb7351ebad488f28c3d202f922cb422` |
| `sgb-firmware-source-8257dff.tar.gz` | `696e7c03ce2231960f9a418aca5227f86c82e959449692b91f3683dd064e0caa` |

The standard `4299ab1` images and their source export are in
`build-sgb-portable/spc-port-ownership-v1/archives-4299ab1/`. Building
from the extracted source reproduces all seven images per region in
the corresponding full suites. The binary archives include the
manifest and member checksums. The source export includes instructions
for supplying local palettes. Private palette tables and original
firmware are absent from these archives.

The exact regional builds pass the 12 GBB sound-entry and port-ownership
cases and the combined palette build contract. Mesen also observes
exclusive cartridge port ownership on both boards in both regions.
All-open bsnes shows 180 coherent scanout samples per profile, with
141/148 distinct NTSC updates and 158/161 distinct PAL updates after
250 settling fields, in SGB1/SGB2 order. The earlier `3688f80` layout
passes all 12 bsnes resident audio, repeated sound transfer and native
score checks. Its separate ares takeover runs show the completion
backdrop and clean quit in all four profiles.
The combined preset and decimal editor checks also pass in bsnes on
the exact `4299ab1` layout. The ASan/UBSan GBB host reproduces the six
portable serial cases, including exact replay at the third bit on SGB2.
This run sets `halt_on_error=1` for both sanitizers and disables leak
detection. Results are in
`build-sgb-portable/spc-port-ownership-v1/link-reviewed/validation/`
and `build-sgb-portable/spc-port-ownership-v1/combined-qualified/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `62c2314b1e6440de4fcbcf895179bffaffcbbd8591f5b83299183b6b1b0648fb` |
| `sgb-firmware-pal.tar.gz` | `e20a635de64390ca7ba41c91689878e5fab3378bf4be74a4954f9cde3f068ed5` |
| `sgb-firmware-source-4299ab1.tar.gz` | `36b30d77e5aba299a5ee550c88a351b70cc504b60cd6771e5600e00da9d74a4c` |

The [cartridge sound-entry](#cartridge-callable-snes-routines) archives
are in `build-sgb-portable/spc-handoff-phases-v1/archives/`. The regional
archives reproduce the seven firmware images from the full
`af81753` suites. The source export builds the same seven images in
each region with cc65 and RGBDS.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `e750be41ef7bdfb535037835295f51ddc309ce47d055b57109e0503440547929` |
| `sgb-firmware-pal.tar.gz` | `75a6a3625950556ceb1f00f1994277c23edf048abb91f93ed0d0942d5712c890` |
| `sgb-firmware-source-af81753.tar.gz` | `9129a3c0624d0df66c9e4f4f75facdbed9e54d42c6f2bfd4a09a9ccc6d6666fb` |

The [1,024-event score](#wide-event-counts-and-loop-replay) exports are in
`build-sgb-portable/score-width-v1/archives/`. The source archive for
`b946fb8` reproduces both region archives byte for byte. All seven
images match the corresponding full test suite. The source archive
contains no cartridge images or firmware binaries.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `f11b7985b4ce174d21cd8e96b81b18fcef1572c6032f17fc6dbf1601828d5988` |
| `sgb-firmware-pal.tar.gz` | `19da3b2e10f39f27adec674f4707b1c144b475138335e93505140a5c2da8d7a6` |
| `sgb-firmware-source-b946fb8.tar.gz` | `72179e1ac30e4c159a201a86b1cae74d9791e71b29d49535e8ad8eac128cc1a4` |

The preceding [255-event score](#long-event-sequences-and-ties) exports are in
`build-sgb-portable/score-limits-v1/archives/`. The source archive for
`0a794fb` reproduces both region archives byte for byte. The seven
images in each archive match the full suite used in the emulator checks.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `c7d8bf310218e1221cebfabb5d260e3f8d20126722c92b8204e889c3948e5fc7` |
| `sgb-firmware-pal.tar.gz` | `cf7d95dada2f0e0188dca152eab81a647b979c95acf435aeff6a4c89431465a9` |
| `sgb-firmware-source-0a794fb.tar.gz` | `da6f94387addedf6fa1081b74273bb9db814f583f2fd62e34d7138371690c586` |

The [cartridge hook workspace](#cartridge-callable-snes-routines) exports
are in `build-sgb-portable/sound-hook-extension-v1/archives/`. The source
export for `ed536e7` reproduces both region archives byte for byte. All
seven files match the full suite for each region.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `497067876f63a3cc2fa52d7b5ea334e4232c2027a068c545613d157a3a6fb6d4` |
| `sgb-firmware-pal.tar.gz` | `4c2bfc338924b82d3f1d89fa103d48e85bc0aabd702e7b380606cc923daf5778` |
| `sgb-firmware-source-ed536e7.tar.gz` | `31c2f497b790f98654ce02b4e933dc65779b0bb48a235fd042abaae13f32f926` |

The NTSC and PAL full-suite manifests hash to
`0b25a60d733e606228c9bcf24bce9a6f75f1d0af18734e3f302a588dbc5e6523`
and `4f8aee76185d924d3580335e85fef5ddfe1ef889e81b909fc40cfb6cee8ad6d9`.

The [30-region sample catalog](#thirty-disjoint-sample-regions) exports
are in `build-sgb-portable/sparse-catalog-v1/archives/`. Two builds per
region, including a build from the extracted source archive for
`c6fda7c`, produce identical archives. All seven files per region match
the corresponding full suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `773d3efc81e4bee1d3765575a11703d5a5646b9075f04babccee3caf91f72e61` |
| `sgb-firmware-pal.tar.gz` | `d402a858e06a0e6555aa24051c8dc2e2bbc56f8070a11d195b9896707dfd5b86` |
| `sgb-firmware-source-c6fda7c.tar.gz` | `bedca35669ede3eb060b7ee71a8fb4032803d15d5add86b44a32567d421146e9` |

The NTSC and PAL full-suite manifests hash to
`4bf0586d66faa1053c7ef6e23faacf46df169f40ac542fc3255016eae718cfa7`
and `49ce63146837a5114b5a5f81e9e3ec976cc2d7c2b437d7483860d41723aa4afb`.

The [high-gain stereo pan](#high-gain-stereo-panning) exports are in
`build-sgb-portable/pan-soft-knee-v1/final/archives/`. The source archive
for `684c7d0` reproduces both region archives byte for byte. All seven
images per region match the full suites used for the emulator checks.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `2dfd0fa6c5173c6a9b4cac3c73a80492db869fef4dfa99041919b1f54749186e` |
| `sgb-firmware-pal.tar.gz` | `d061a0d8a6b167d6e5d7d7d504f8abd768c2b3173abcba521f5040804c714e0d` |
| `sgb-firmware-source-684c7d0.tar.gz` | `6cdd38fba2d54d8179a22e20861fd214519ccc097788eb02d4a53c407325c1ae` |

The NTSC full-suite manifest hashes to
`36be03daa04ed96ffdc8689e9f6f057027a39ea2f3d74629fe3c566dff0f985c`.
The PAL full-suite manifest hashes to
`229d77eccf968f59bd98b2186b5cd9c2863e942fb463f199ec98a4e69f09fd96`.

The [24-tile drawing](#larger-one-pixel-character-pool) exports with the
compact Undo routine are in `build-sgb-portable/pixel-pool-24-v2/archives/`.
Two firmware-only builds per region produce identical archives, and
all seven members match the corresponding full suite.
The NTSC and PAL full-suite manifests hash to
`7116c7f9946b088eac94bbc09eda2e4c6cfe5dd862b5a1514a233f86af1ebc3d`
and `e70422a49f1cea3d3b290a23c1320ecad4d249deba20c4b495a270e8034afd3f`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `5875094eada2d966223faa8077c374f701e176bf01635c66c926930cdfb94f95` |
| `sgb-firmware-pal.tar.gz` | `f3bd9d0ec055a1838afab5dd6701970c57e97ca5a4fe6f09c38e1877a72c6667` |
| `sgb-firmware-source-1f66005.tar.gz` | `cc4cc22acd405321282303863bf58473e5be7087762fe89b8338113b275d2efd` |

The extracted source archive for `1f66005` reproduces both updated
firmware archives byte for byte. It adds the palette build contract and
qualification-runner unit tests to the source export procedure below.

The preceding standard images and matching source archive
`sgb-firmware-source-7bd8285.tar.gz` remain in
`build-sgb-portable/pixel-pool-24-v1/archives/`. The v1 source archive
hashes to `4852661a4aa92388097ba87fb01b8f3fc4f937d8b0a4fe8dfdc66ea98a1e6939`
and reproduces both v1 firmware archives exactly.

The [tremolo delay](#tremolo-delay-on-note-onset) bundles are in
`build-sgb-portable/tremolo-delay-sweep-v1/final/archives/`.
Two firmware-only builds per region reproduce the archives byte for byte.
All seven extracted images match the full test suite for their region.
The NTSC and PAL full-suite manifests have SHA-256 values
`0cdc705609745a78880c5a275dc1a79f67425d425593700baaded5b5168a2143`
and `afe3c4cf095a7fd2962690d8dc22d3041fc8d6d6df8a70c31e5e775c3a4e7361`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `ea1ae5c548ecdcf893d65b02c6a24c3a0903fbad37fd340c5d70f328d19299d7` |
| `sgb-firmware-pal.tar.gz` | `4dde725ef263422bb8aaa97887d1b198e2839ec77e53e842c346f711c6a18bf4` |

A local distribution set in `build-sgb-portable/distribution-v1/`
pairs these binaries with `sgb-firmware-source-60f9e67.tar.gz`, the
build scripts, source and license for firmware commit `60f9e67`.
The source archive SHA-256 is
`828b3e5ec997c1edcc918080e4957f83bdd001e582a95b1d93d0682303266579`.
Builds from the extracted source tree reproduce the two firmware
archives and all seven member checksums. The verification used
Python 3.14.4, cc65 Ubuntu `2.19-2build1`, and RGBDS `1.0.1`.

```sh
git archive --prefix=gbb-sgb-firmware-source/ 60f9e67 LICENSE firmware scripts \
  tests/fixtures/sgb/portable docs/sgb-portable-firmware.md \
  | gzip -n > sgb-firmware-source-60f9e67.tar.gz
tar -xzf sgb-firmware-source-60f9e67.tar.gz
for region in ntsc pal; do
  python3 -B gbb-sgb-firmware-source/scripts/build_sgb_portable.py \
    "$region" --firmware-only --region "$region"
  (cd "$region" && sha256sum -c SHA256SUMS)
  tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner \
    -C "$region" -cf - . | gzip -n > "sgb-firmware-$region.tar.gz"
done
```

The preceding [paired score startup](#paired-score-startup) bundles are in
`build-sgb-portable/paired-catalog-clock-v1/archives/`. The regional
full-suite manifest SHA-256 values are
`4a8bdcdc2e0b17e2ba15d73e793b4971323c18c9e398c553a10156da1621476b`
and `1bbe93c1b8499c313bb54f2269f76f2445a9a1855b7b17d18440f54082a5a830`,
in NTSC/PAL order. Two separate firmware-only builds per region
reproduce the archives byte for byte. Each extracted image matches
the corresponding full-suite image.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `cd6bf929cf30a629136ccfce609dcc675430a99d682a7c53264c0574a7855887` |
| `sgb-firmware-pal.tar.gz` | `fc87446c4641dded4f444565e03f0ade24e459de61f042245866199c8198098a` |

Both exports pass cold boot, all eight forwarded inputs and
pixel-exact viewport replay in ares v147. Mesen 2.1.1 uses all-open
startup on both boards in both regions and replays all 15 timed DSP
writes in each sustained-effect check. The same images pass the
GBB local cable witness. The reports are in `ares/`, `mesen/` and
`link-{ntsc,pal}.log` beside the builds. The ares checker verifies
the region preference and the Mesen checker measures the master
clocks over eight fields. The 12 bsnes score checks exercise an
unchanged paired tempo, ordered voice gain, and an initial resting
peer on all four profiles. `bsnes-score-controls.json` retains the
reports after verifying each program and cartridge hash.

The preceding [drawing slot reuse](#drawing-slot-reuse) bundles are in
`build-sgb-portable/pixel-pair-packing-v1/checked/archives/`. Each contains
both board programs, Game Boy bootstraps and the open SPC700 IPL. Two
builds per region produce identical archives. The extracted images
match the corresponding regional test suites.

These exact exports pass the four fresh-process battery stages in
all-open bsnes on all four profiles. They also pass 24 commercial
smoke runs using four caller-owned cartridges. Both boards run in
all-open bsnes NTSC and PAL and in stock bsnes NTSC. Each run shows a
changing viewport and audible output after the final input release.
Final PCM peaks span 6,634–19,217. The `battery/` and `commercial/`
directories next to the archives retain the input hashes and reports.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `c9407a3b71eaad3ca9d93a8a7c83cf9e9bcd33915b5956607556068fe0bb5744` |
| `sgb-firmware-pal.tar.gz` | `8cf02baf6be265bd23c50b2214113fb212553748f825c1cf8b45088c5d850336` |

The preceding [uploaded-note articulation](#uploaded-note-articulation)
bundles are in `build-sgb-portable/score-gate-v1/refitted/archives/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `b0fd91616aa18ca51ba2a04a6d97f373464678c9854b4f7548c7c6c2116089ef` |
| `sgb-firmware-pal.tar.gz` | `14f916d3150c87bdc0065449716b18537e9c8c0476ce98d7ee9f89c4476316d6` |

Mesen 2.1.1 uses all-open startup on both boards in NTSC and PAL. Each
profile passes the viewport and input checks and repeats all 15 timed
DSP writes after restoring the live effect. Ares v147 passes all eight
button press and release checks and pixel-exact input replay on the four
profiles. All 12 selected bsnes cases pass for solo scores, paired ties
and tremolo. The full-suite manifest
hashes are `bfd19678cf36a1d917eba18225b95b39c0628d6caca833b8347adf5bfcb45896`
for NTSC and `ba60ac43987d28393b427409ac47094d37b9d4741e645be2c0ab47969038d9d1`
for PAL.

The preceding firmware-only bundles are in
`build-sgb-portable/tempo-square-tremolo-v1/archives/`.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d7e19886774f5b818c3c111340107d5be6a1de633384f96b3281275c62c98d0b` |
| `sgb-firmware-pal.tar.gz` | `b356455d12b2b62eb40436dd33b0966bea545caee855f78486a56dcdf3f25661` |

These builds use the revised [uploaded-score mixer](#uploaded-score-gain-and-pan).
Ares v147 passes both model markers, all eight button press and release
checks, and pixel-exact save replay in both regions. All 20 selected
all-open bsnes runs pass across the four profiles. They cover solo and
paired tremolo, independent voice fades, shared gain and mixer slides.
The same profiles pass all 16 paired zero-tempo PCM cases in bsnes and
startup, input and live-effect save replay in Mesen 2.1.1. The focused
GBB mixer checks cover ordered gain, solo and paired fades, pan
assignments, tremolo, and eight-voice scheduling. The complete
Libretro inventory remains separate from these targeted checks.

The exact mixer binaries also pass all 24 commercial startup and input
smoke runs. The four caller-owned cartridges run on both boards in
all-open bsnes NTSC and PAL and in stock bsnes NTSC. Each shows viewport
progression and audible final output with peak samples of 6,634–19,217.
The eight steady score sweeps per board compare 114 note onsets with
the caller-owned original programs. Both models have a total absolute
stereo gain error of 105 DSP register units and a maximum individual
error of four. Reports with firmware and cartridge hashes are in
`commercial/` and `steady/` beside the builds.

The preceding builds in `tempo-freeze-v2/archives/` first accept
[zero-tempo scores](#tempo-zero-and-host-commands).
Both boards pass all 16 authored tempo controls and 44 additional
tempo and polyphony cases in the GBB trace host. Eight all-open bsnes
tempo fade and assignment runs pass across NTSC and PAL. Mesen 2.1.1
passes cold boot, input and live-effect replay with the open IPL on
the four profiles, including 15 identical timed DSP writes per replay.
The separate paired zero-tempo PCM check passes all 16 cases in
all-open bsnes. At a peak threshold of 40, a frozen score is audible
for 88–89 NTSC fields or 73–74 PAL fields on each selection. The
steady and zero-then-set controls are audible for 16–17 NTSC fields
or 14 PAL fields. The updated checker uses a threshold of 8 to
track the longer, quieter tail of the revised mixer and directly
checks that the STOP interval returns to the idle PCM floor.

The preceding builds in `solo-gain-continuation-v2/archives/` keep solo song and voice fades running through
rests. The NTSC images pass 16 timed continuation cases and all 38
selected solo gain, mixer, tie and pattern-carry checks in GBB.
Both models and regions pass cold boot, input and live-effect replay
with the open IPL in Mesen. All eight targeted all-open bsnes runs for
solo song and voice fades pass across the same profiles. The exact
regional images come from `8655045`.

The preceding builds in `paired-gain-continuation-v5/` apply paired
song and voice fades at note, tie and rest boundaries. The exact NTSC
images pass 32 aligned and held-peer continuation cases and 138
selected mixer, boundary and polyphony checks in GBB. Both models and regions pass
cold boot, input and live-effect replay with the open IPL in Mesen.
All eight targeted all-open bsnes runs for paired song and voice
fades pass across the same four profiles. Reports are in `mesen/`
and `bsnes/` alongside the regional suites. The exact regional images
come from `aaa6a8e`. All 16 fresh-process bsnes battery stages pass.
Ares v147 passes the viewport and all eight controller inputs in those
four profiles. Pixel-exact save replay passes in all four, including
an isolated retry after one NTSC SGB2 load left the changed palette
visible. The failing log and successful retry are in `ares/`.

The preceding solo song and voice clock builds pass the same four
Mesen profiles and all eight targeted all-open bsnes solo-fade
runs. Their 12 matched 24-tick fade tests and eight short-onset
comparisons agree with the originals on timing within the tested
bounds and event ordering. The gain magnitudes still differ.
Reports are in `build-sgb-portable/solo-mixer-score-clock-v1/`.

The preceding builds use the score clock for pan fades after their first
step. They pass cold boot, input and live-effect replay with the open
IPL in Mesen on both models and regions, reproducing 15 timed DSP
writes per profile. All eight targeted all-open bsnes runs pass across
the same four profiles, covering solo and staggered mixer slides.
Reports are in `build-sgb-portable/pan-score-clock-v2/`. The eight NTSC
qualification shards pass 717 of 718 cases. The SGB2 drawing recovery
check reached the batch wall-clock limit.

The preceding `pan-onset-first-step-v2` builds pass the four Mesen
live-effect replays and eight all-open bsnes staggered fade and reverse
assignment checks. Those exact images also pass ares v147 viewport
boot, all eight forwarded inputs and pixel-exact save-state replay for
both boards and regions. The ares reports are in the preceding build's
`ares/` directory.

The previous one-tick builds pass the four Mesen live-effect replays
and 12 targeted all-open bsnes runs across both boards and regions.
These bsnes runs cover Kaeru startup and reset, paired mixer slides and
paired pan assignment. Reports are in
`build-sgb-portable/pan-unity-qualified-v2/`.

The earlier `border-theme-word-v1` SGB2 builds pass cold boot, input, reset and live-effect replay with
the open IPL in Mesen for both regions. Save and restore reproduce all
15 timed DSP writes. SGB1 is byte-identical to the preceding build.
That build passes the same four-profile live-effect replay and all 64
bsnes automatic-palette checks. Reports are in
`build-sgb-portable/border-theme-word-v1/`, `build-sgb-portable/title-policy-v5-mesen/` and
`build-sgb-portable/title-policy-v5-qualification/`.

The exact SGB2 archive images also pass ten targeted all-open bsnes
checks, five per region. These cover the default border, game border
banks, pixel drawing and Undo, automatic palette selection with the
alternate Kirby Pinball licensee, and cartridge WRAM.

The preceding `paint-sixteen-v1` bsnes all-row witness observes 142/154
coherent updates in NTSC and 161/159 in PAL over 179 intervals, in board order.
Every sampled frame contains one consistent set of row counters.
Reports are in `build-sgb-portable/paint-sixteen-v1-integrated/`.
All 24 exact bsnes menu, drawing, game-border and cartridge WRAM checks
pass. The seven targeted native GBB boot, ICD, CPU, SPC700, APU and DSP
contracts also pass. The SPC700 CPU contract passes under ASan/UBSan
with leak detection enabled.

Use the emulator-specific load instructions below.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/firmware-ntsc --firmware-only
(cd build-sgb-portable/firmware-ntsc && sha256sum -c SHA256SUMS)
```

The `startup-progress-v2` exports were rebuilt twice and compared with
their full suites. The manifest hashes are
`a2bba1a05bf2404a1a6bd19ece93f1c11442f569b3b37765667623d31032fa11`
for NTSC and
`f70d8f0dc9b2d831cc19c768a6a7ed2ab2deb6d91b9e306693044547f07e7fb2`
for PAL. The export directory contains the seven images and checksum files.
The local firmware archives in `startup-progress-v2-assembly-inventory/`
were extracted and compared against the respective export directories.
The later `transpose-voice-order-v2` archives in
`transpose-voice-order-v2-archives/` were verified the same way. Their
NTSC and PAL export manifests hash to
`3567fca1d9cde3bb1cc7a69402de7528a6c0e00ce4d7aa8107f516dba1fec1fb`
and `4f9558feee3839ab5fe638397d3af0741d31aa37d33737b6d4160e4932379064`.

The `call-replaces-return-v1` firmware-only archives include the later
credits, default frame, drawing and uploaded-score changes. Two independent
exports for each region match byte for byte. Extracted member checksums
also pass. These are local emulator test builds.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `4c06c4d4d67ff3a8d3e8e8437a7ecc2aa40b3539a2b82f8985b380b0bae33920` |
| `sgb-firmware-pal.tar.gz` | `84b4c3679797d343af62bcc7acb868f476e5218a7debc9e8d733ddbdbf69d38b` |

The local firmware archives in `retail-controller-mapping-final-archives/`
include both corrected controller layouts. Two independent exports per
region matched the qualified full-suite images and the extracted archives.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `e7a6ac2acbff6d04e44dcc39fe27c684b297f7113b940035056f48f15ae227c7` |
| `sgb-firmware-pal.tar.gz` | `b9369353e6f562f23cb175fe7fc381623b054fa7085e273cf3c6bbcb348a9c59` |

The newer `monochrome-title-palette-final-archives/` exports add nine
startup palette selections. Independent builds reproduce the exported
files and all extracted member checksums.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `031f375dc317165b52cb8e286a2c0a97afbd8ddbbf829780d4ecaeae3d50b6f1` |
| `sgb-firmware-pal.tar.gz` | `c0b3e357562972c2f49cd7866690bae5b1762869adfc4a13e61daab882d248d1` |

The `settings-cue-v1-archives/` exports add the two audible settings
transitions. The firmware-only builds and extracted files match across
independent rebuilds.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `98b4b203e80a04a592e8311d9da9358c3838dcaae8c26aa22119ea9de0ede26b` |
| `sgb-firmware-pal.tar.gz` | `e782ef3ab4d2241ccd4c2498ad1e0419c5a5fd157a2091d0c4fd1f279a11c5b9` |

The newer `paint-detail-v3-archives/` firmware exports include the 2×2
detail brush. Independent exports match the respective full-suite images
and the checksums in the extracted archives.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `2228c5e56f42c99eca7ed68205a626cce9dd384a7bb024f081c44504decc7b8e` |
| `sgb-firmware-pal.tar.gz` | `1028acf0d4aa7c9a76ae544a673997f0b6638daeb95a5175374b7866e27e91e5` |

The `low-wram-hook-v2-archives/` exports include the expanded cartridge
hook page. Two independent builds per region produced identical images.
The seven images in each extracted archive match its full suite.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `433c5aa610eabcb4d38ab554875b3b6e2a373f8d931a94d2338d74b99f3c985f` |
| `sgb-firmware-pal.tar.gz` | `b3f105824eb070d15e67df59aba88abfff733671a878694300c1b49ce56e4905` |

The `wram-mirrors-v1-archives/` exports add the cartridge WRAM mirror
correction. Two independent builds per region matched the program, GB
bootstrap and IPL images in the full suites and in the extracted archives.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `3b7b921e02071aae70a93a858907c2e732df736b4b859ec1074f24b11d206623` |
| `sgb-firmware-pal.tar.gz` | `08c9ba9675742bab3d2256e32871640e90628083ccb5c3f8a580c87cf4dbcef8` |

The `default-frame-colors-v1-archives/` exports add the SGB2 default
frame shortcut. Independent firmware-only builds match both full suites
and the seven checked images in each extracted archive.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `2c53e36a64f834860412be4109ed40bcacb082db70f9ba51fa4dd86739ed898d` |
| `sgb-firmware-pal.tar.gz` | `a31a81dd4d390d0af307a24830c1dc554082671c21dbf5cfc82d8a14fdd8ab99` |

The `palette-unmask-v1-archives/` exports include the mask-cancel
correction. Two independent builds per region match the full-suite
images. All seven member checksums validate after each archive is extracted.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `e2d4e32d8dc2b432c2873080e04d52e6f8282d184516f6e150816f5da4233347` |
| `sgb-firmware-pal.tar.gz` | `588ee4cd00ff8e8b47e7814de86627151800991dc9ea6b30907a9262cf816ec3` |

The `voice-fade-qualified-archives/` exports add
[ordered tempo commands](#consecutive-tempo-commands) and
[independent voice volume fades](#independent-voice-volume-fades).
The `voice-gain-order-v1-archives/` exports add
[ordered song gain](#ordered-song-gain) and
[ordered voice gain](#ordered-voice-gain).

The program headers carry the SGB cartridge type, separate board identifiers,
reset vectors and checksum/complement. The `042J` SGB2 serial and short title
strings are cartridge detection fields. The extended maker code is `00`.
Only the fixture's standard Game Boy cartridge header, including the logo
validation bytes already used by the project, uses commercial hardware format
data. The assembly, display pattern and executable images are original.

In **ares v147**, load the `.sfc` as a Super Famicom cartridge, then select
`viewport.gb` as its Game Boy cartridge. Both paths can also be supplied on the
command line. ares recognizes the 256-byte trailer as the SM83 boot image.
Use the standard SNES Gamepad on port 1. The upper-left viewport tile is light
gray for SGB1, dark gray for SGB2, and nearly black for an unexpected handoff.
Eight tiles below it respond to Right, Left, Up, Down, A, B, Select, and Start.

```sh
ares --system 'Super Famicom' --no-file-prompt \
  build-sgb-portable/game-border-final/sgb2.sfc \
  build-sgb-portable/game-border-final/viewport.gb
```

For a PAL image, put PAL first in the emulator's region preference or
pass `--setting 'Boot/Prefer=PAL, NTSC-J, NTSC-U, NTSC'`. The ares
checker reads the firmware's region byte and records the preference
used for that run. It does not measure ares's master clock.
[ares v147 region preference](https://github.com/ares-emulator/ares/blob/v147/desktop-ui/emulator/emulator.cpp#L35-L52).

Use the **Super Game Boy** subsystem in Libretro bsnes v115 with the same
`.sfc` and `viewport.gb`. bsnes selects SGB1 or SGB2 using the program metadata
and uses its embedded model-specific GB boot routine. Cores that accept
separate inputs can use the raw program and boot images. IPL selection depends
on the emulator. A [source build of bsnes with the open boot images](#bsnes-with-all-three-replacement-images)
can exercise the entire start-up path without relying on the core's embedded
GB bootstrap or IPL.

### Loading the archives in RetroArch

Open RetroArch's **Super Game Boy** subsystem, select the Game Boy
cartridge in its Game Boy slot and the extracted `sgb1.sfc` or `sgb2.sfc`
in its Super Game Boy slot, then start the subsystem. The tested
Libretro bsnes v115 build advertises the Game Boy slot first. Specify
the paths in that order on its command line. Other cores may advertise
different slots. [Libretro bsnes subsystem documentation](https://docs.libretro.com/library/bsnes/#subsystems).

```sh
retroarch -L /path/to/bsnes_libretro.so --subsystem sgb \
  /path/to/viewport.gb /path/to/extracted/sgb2.sfc
```

For a battery-backed cartridge, use bsnes's direct Game Boy loader.
Copy the chosen image into RetroArch's system directory as `SGB1.sfc`
or `SGB2.sfc`, select the matching **Preferred Super Game Boy BIOS**
core option, and load the Game Boy cartridge directly. Restart the
core after changing the option. The tested subsystem path writes a
file literally named `.srm` in the save directory. Multiple cartridges
using that directory can share that filename. If using the subsystem,
choose a separate save directory for each cartridge.
[Libretro bsnes direct loading](https://docs.libretro.com/library/bsnes/#subsystems) ·
[RetroArch subsystem save-name issue](https://github.com/libretro/RetroArch/issues/13746).

RetroArch 1.22.2 with the all-open bsnes core starts both `62a4775`
boards from each regional archive through both loading paths and exits
successfully after 260 fields. Each raw screenshot matches the expected
256×224 picture, including the board marker, viewport pixels and border.
The core reports 60.10 fields per second in NTSC and 50.01 in PAL.
The reduced observations and input hashes are under `build-sgb-portable/`
in `cooperative-promotion-v2/fallback-retained-cache-trial/retroarch-cold.json`
and `retroarch-direct-cold.json`.

Direct loading also preserves the authored MBC1 battery record on
both boards in NTSC and PAL. Each test writes with Start, verifies
the record in a fresh process, erases with Select, and verifies the
empty marker after another restart. All 16 stages pass. The four runs
write an 8 KiB `battery.srm` with the two expected record bytes before
the erase stage. The reduced reports are `retroarch-battery-direct-*.json`
beside the boot reports. A separate subsystem run on NTSC SGB1 verifies
the same four stages in an isolated directory and confirms its `.srm`
filename. The NTSC SGB2 subsystem run reaches the empty marker and
requires termination during frontend teardown.

RetroArch 1.22.2 also passes both loading paths with the exact `1cb4648c`
archives. All eight runs exit cleanly after 260 fields, verify all 57,344
picture pixels and report the expected 60.10 or 50.01 fields per second.
Direct loading passes all 16 battery stages on those same images. Each
profile writes the two expected bytes in an 8 KiB `battery.srm`, reads
them after a restart, erases the record and verifies the cleared marker
after a second restart. The two SGB2 battery attempts initially failed
to load because RetroArch read the preceding SGB1 core option from a
shared default profile. Using a fresh `XDG_CONFIG_HOME` and
`XDG_DATA_HOME` per profile resolves the failure with the same archives.
The boot reports, battery reports, small reproduction scripts and
initial failure log are under
`build-sgb-portable/cooperative-promotion-v2/mask-toggle-qualified/`.

### Older Libretro cores

The Debian bsnes-mercury Accuracy 094 core uses a different ICD scanout
model. It accepts both boards in both regions when the raw program is
paired with the matching open bootstrap named `sgb.boot.rom` in the
Libretro system directory. Its 512×224 output has doubled horizontal
pixels. After normalizing that output, all four viewport checks fail.
On NTSC SGB1, the 23,040 viewport pixels stay white through field 500
while the authored tile pattern is present in guest VRAM.
[Libretro bsnes-mercury setup](https://docs.libretro.com/library/bsnes_mercury_accuracy/#super-game-boy).

An instrumented SGB1 comparison records several bank changes within
each tile row on Mercury. For example, the status passes through
`48, 49, 4A, 4B, 48` without changing the row. The same sample on
bsnes v115 observes its bank advancing with the row. The Mercury
instrumentation accepts multiple isolated row reads, but its last
128 accepted rows reach only rows 0 through 3 and publish no complete
viewport. Waiting for the row number in a diagnostic image reaches
a multicolor viewport with incorrect rows. A sweep of fixed bank
offsets also fails full-pixel comparison. These experiments do not
establish a safe address selection rule for this core. The production
receiver keeps its bank-ownership checks. The hashes, patches and
reduced observations are in
`cooperative-promotion-v2/mercury-row-observation/` and the
`mercury-*.json` files in `boot-ipl-byte-loop-trial/`.

A control with `f287504f` uses the same authored cartridge and open
Game Boy bootstrap for both the replacement and caller-owned original
programs. After 150 fields followed by 40 fields with A held, the
normalized pictures are byte-identical before and after the press in
all four NTSC runs. This also happens with the original programs in
this Linux core configuration. The result remains outside portable
qualification. Libretro documents its Mercury SGB path as
Windows-only and warns about video and state behavior. Input hashes
and reduced pictures are recorded by digest in `mercury-control/`
under `build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/`.
[Libretro bsnes-mercury Accuracy support](https://docs.libretro.com/library/bsnes_mercury_accuracy/#super-gameboy).

In **Mesen 2.1.1**, select Super Game Boy as the Game Boy model and choose
the desired board. Place the program in its `Firmware` directory as
`SGB1.sfc` or `SGB2.sfc`, using the corresponding raw `.program.rom`.
Place the corresponding `.boot.rom` beside it as `sgb_boot.bin` or
`sgb2_boot.bin`. Load the Game Boy cartridge. The
[Mesen checker](#mesen-211-viewport-and-input) runs this setup with isolated
settings and verifies both firmware inputs.

For **GBB desktop**, pass the firmware export directory with `--sgb-firmware`
and select `--sgb-model sgb` or `--sgb-model sgb2`. GBB will load the raw
program and the exported `spc700.rom`. GBB also uses the exported GB
bootstrap if present. For SGB1, an existing `sgb.boot.rom` override takes
precedence over the export's `sgb1.boot.rom`. GBB's desktop view uses its
Game Boy renderer. Ares, bsnes and Mesen show the firmware's SNES graphics
and settings menus. GBB's bounded host selects PAL timing when the
loaded program declares region `02`. For external emulators, use the
matching region setting if the core does not select it automatically.

The drawing slot reuse images complete a 240-frame GBB desktop smoke
run on all four profiles with SDL dummy audio and software rendering.
Each run opens the audio device and reaches the normal smoke-test exit.
The concurrent runs do not sustain real time and report frequent audio
queue underruns. They establish startup and frame progression only.
Run the ROM from a temporary directory to keep its save and settings
separate. On Linux the dummy backends can be selected as follows.

```sh
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy SDL_RENDER_DRIVER=software \
  build/gbb /path/to/viewport.gb --sgb-firmware /path/to/pal-export \
  --sgb-model sgb2 --frontend-smoke-frames 240
```

The default image declares NTSC. Build with `--region pal` to produce the
same board programs with PAL metadata and checksums for an emulator that
selects video timing from the cartridge header. This is also useful for
testing SGB2 in a PAL SNES configuration. The physical SGB1 used the host
oscillator, while SGB2 has its own oscillator.
[Game Boy clock reference](https://gekkio.fi/files/gb-docs/gbctr.pdf#page=12).

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/pal-v1 --region pal
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/pal-v1 sgb1 build-sgb-portable/pal-viewport
```

bsnes reported 50.00698 Hz for both PAL images. The initial SGB1 port
briefly presented an incorrect tile row at viewport y=128 after Select
was released. All 160×8 pixels in that row were affected. Libretro state
inspection found the wrong two-plane tiles in WRAM at `$7E:3400`, before
presentation. Row 17 and the rest of the frame agreed with the cartridge.

The receiver now requires the next physical tile row before reading the
previous row. If it missed the transition, it keeps the last complete frame
and waits for the next row zero. The final row still uses the buffer change
because the ICD LCD row field saturates at 17 during VBlank. The ring bank
can have a different phase each Game Boy frame, so the receiver does not
assume a fixed bank for the last row. [ICD2 status and readout](https://gbdev.gg8.se/wiki/articles/ICD2).

```sh
python3 scripts/check_sgb_portable_scanout.py /path/to/bsnes_libretro.so \
  build-sgb-portable/pal-rowguard build-sgb-portable/pal-scanout
```

The regression checks full pixels at release and +1, +2, +3, +4, +8,
+16 and +32 SNES frames. The original PAL build is wrong at the first
three checkpoints. The guarded receiver passes the same sequence.

The first guard passed all 60 NTSC witnesses and 59 of 60 PAL witnesses.
The remaining PAL SGB2 `--wram` case exposed a separate race when selecting
the ICD ring bank. It failed after the bulk cartridge upload, at the far
jump. A saved state showed the first tile repeated through most of the first
two staged rows. The leading code bytes and the final sentinel still matched,
but the repeated tile replaced instructions in the body of the upload.
The receiver now confirms the status and selects the completed bank only
after configuring DMA. The same PAL SGB2 cartridge passes the far jump, its
subsequent mirrored transfer, and reset. The fixture and its assertions are
the same as in the failing run.

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/pal-row-resample sgb2 build-sgb-portable/pal-wram --wram
```

## bsnes with all three replacement images

Upstream bsnes reads the initial SPC700 PC from bytes 62–63 of its IPL image.
GBB's bounded APU starts at `$FFC0` directly. Earlier portable exports
contained zero padding in the two vector bytes. In upstream bsnes the old
image played effects from cold boot but lost audio after `retro_reset()` on
both boards. Keeping the same program and cartridge inputs, pointing the
vector to `$FFC0` restored audio. The loader's instructions and GBB port
timings match the previous build. [bsnes SPC startup](https://github.com/bsnes-emu/bsnes/blob/11fa5e7608b6cc887d900541feef38a5947a8c6f/bsnes/sfc/smp/smp.cpp).

This procedure builds a disposable upstream Libretro core. The preparation
script verifies the firmware manifest and substitutes the independently
authored GB bootstrap arrays and IPL array. The checker supplies the open
SNES program as cartridge content. No original program, guest boot image or
IPL is needed as an input to the resulting core.

```sh
suite="$PWD/build-sgb-portable/independent-boot"
python3 scripts/build_sgb_portable.py "$suite"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
revision=11fa5e7608b6cc887d900541feef38a5947a8c6f
curl -fsSL "https://codeload.github.com/bsnes-emu/bsnes/tar.gz/$revision" \
  | tar -xz -C "$scratch" --strip-components=1
python3 scripts/prepare_sgb_portable_bsnes.py "$scratch" "$suite"
make -C "$scratch/bsnes" -j3 target=libretro binary=library
core="$scratch/bsnes/out/bsnes_libretro.so"
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_libretro.py \
    "$core" "$suite" "$model" "$scratch/$model-viewport"
  for case in audio sound-transfers; do
    python3 scripts/check_sgb_portable_libretro.py \
      "$core" "$suite" "$model" "$scratch/$model-$case" "--$case"
  done
done
```

Using GNU C++ 15.2, both boards passed the full cold viewport, all eight
press/release pairs, reset, resident effects and score, and the two
successive guest sound uploads with an invalid upload between them. The
post-reset PCM peaks were 1,048 for the resident effect and 659 for the
resident score on both boards. The previous all-open build measured a
peak of 1 after reset in both checks. A stock build of the same upstream
revision passed the SGB1 effect check. The three open boot image hashes
come from the builder and are recorded alongside the core's reports.
The `startup-progress-v2` NTSC images present 143 and 151 coherent updates
out of 179 on SGB1 and SGB2 in this build. The all-row witness checks every
tile row at every interval. ares v147 passes the full viewport and all
eight button press/release pairs for both images. Its Xvfb teardown required
forced termination. The same images show 104 and 112 coherent updates in
Mesen 2.1.1 at its 250-field settle point. The GBB timed host checks the same
IPL, GB bootstrap and SNES program through one audible SOUND packet per board.

## ares with all three replacement images

The ares v147 desktop reads the Game Boy bootstrap from the `.sfc`
trailer. It loads the SNES audio IPL from the system resource, then
reads the reset vector from the final two bytes. When building ares
from source, replace `mia/Firmware/Super Famicom/ipl.rom` with
`spc700.rom` before compiling. The preparation script accepts the two
verified executables from Debian's `ares_147+dfsg-3_amd64.deb` and the
executable from Arch Linux's `ares-emu-148-2-x86_64.pkg.tar.zst`. It
validates the firmware manifest, checks the exact executable and resource
hashes, and creates a fresh local executable with only the 64-byte
resource substituted. The patched executable is for local qualification.
[ares v147 resource declaration](https://github.com/ares-emulator/ares/blob/v147/mia/resource/resource.bml) ·
[ares v147 SMP reset](https://github.com/ares-emulator/ares/blob/v147/ares/sfc/smp/smp.cpp).

```sh
suite="$PWD/build-sgb-portable/spc-handoff-phases-v1/checked-pal"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
python3 -B scripts/prepare_sgb_portable_ares.py \
  /path/to/ares-simd "$suite" "$scratch/ares"
xvfb-run -a -s '-screen 0 1280x720x24' \
  python3 -B scripts/check_sgb_portable_ares.py "$scratch/ares" \
  /path/to/ares/Database "$suite" sgb2 "$scratch/replay" --replay --boot-timeout 60
```

The exact `af81753` firmware passes cold boot, all eight pressed and
released buttons, pixel-exact restore and clean quit under Xvfb on both
boards and both regions. These runs use the open IPL, the open Game Boy
boot trailer and the open SNES program. The SIMD executable after
substitution hashes to
`1b2fde81ce1fa80e995d7b14d14b5109553f191974cb7f3c1788b3c19924a324`.
Reports are under
`build-sgb-portable/spc-handoff-phases-v1/functional/ares-open-ipl/`.
Four independent battery tests write, relaunch and read, erase, then
relaunch to check empty storage. All 16 stages pass using the same
patched ares executable and the same firmware. The reports are in the
sibling `ares-battery/` directory.

The `62a4775` archives pass cold boot, all eight forwarded inputs,
pixel-exact viewport replay and clean quit under ares v148 on both
boards and both regions. The four checks pass with the stock emulator's
IPL and repeat successfully with the open IPL. The open-IPL build also
passes all 16 fresh-process MBC1 battery stages. For this package use
`usr/bin/ares`, `usr/share/ares/Database` and the checker option
`--ares-version 148`. Its package SHA-256 is
`262c6ac057f831e024334da0aff4d790e763e93c247e4ab23b2dc80d25ebbc18`.
The local executable with the open IPL hashes to
`d8d5a525136e1debc22b953d83d6a1b1d5386a4d9a39e20d6f3f6981dc154c15`.
The matched reports are in `ares148-*` under
`build-sgb-portable/cooperative-promotion-v2/fallback-retained-cache-trial/`.
[Arch Linux ares v148 package](https://mirror.pkgbuild.com/extra/os/x86_64/ares-emu-148-2-x86_64.pkg.tar.zst).

The cartridge sound check builds a separate authored Game Boy ROM.
Its SNES hook calls the selected sound entry, waits for the uploaded
SPC program's port marker, and displays a green backdrop only after
the marker arrives. The ares checker prepares and removes its
temporary executable automatically. It verifies the full green
256×224 picture at 2× and quits through ares.

```sh
xvfb-run -a -s '-screen 0 1280x720x24' \
  python3 -B scripts/check_sgb_portable_ares_takeover.py \
  /path/to/ares-simd /path/to/ares/Database "$suite" sgb2 "$scratch/takeover.json" --alias
```

In the four open-IPL ares runs, SGB1 calls `$C573` and SGB2 calls
`$C576` in each region. The completion backdrop covers 229,376 pixels
at 2×. The JSON reports are in `functional/ares-takeover-final/` under
the same build.

## Implementation and external validation

The 65C816 reset handler establishes register widths, stack and bank state,
sets up a 2bpp SNES viewport, then releases the GB through ICD2. It observes
completed ICD rows, stages each 320-byte row in WRAM, and only presents a full
18-row frame. An early VBlank can upload the whole frame into an inactive SNES
VRAM tile set. A later start uses two half transfers across successive VBlanks.
The firmware switches the visible tile base after the last DMA. It maps the SNES auto-read
joypad bits into the ICD's active-low controller register. The eight-button
probe uses actual SNES input, GB JOYP reads, and tile updates through the PPU.

The test oracles check every pixel in the 256×224 picture, including the
model marker, all eight pressed and released input states, the viewport
placement and the surrounding frame. They map the four grayscale viewport
levels to shade indices to account for different emulator color conversion.
bsnes also resets the subsystem and compares the complete cold picture again.

```sh
suite=build-sgb-portable/game-border-final
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "build-sgb-portable/bsnes-$model"
  xvfb-run -a python3 scripts/check_sgb_portable_ares.py \
    /path/to/ares /path/to/ares/Database "$suite" "$model" \
    "build-sgb-portable/ares-$model"
done
```

The ares check uses Pillow, `xvfb-run`, and `xdotool`. It binds keys A–H
using the v147 Linux keyboard settings format in an isolated data directory.
Use an executable with its runtime libraries available on the loader path.
Both runners use fresh output directories and retain captures and a JSON report.
The `paint-clear-recover-v1` images pass all 17 cold and input picture
checks in ares v147 using their own GB boot trailers. Both ares processes
then time out during Xvfb teardown in this environment. The runner
preserves the completed witness report with a separate shutdown field
and returns a failure for the teardown timeout.
Both `paint-sixteen-v1` boards pass all 17 picture checkpoints in
ares with both region preferences and the supplied GB boot trailers.
Three processes require forced shutdown under Xvfb. The PAL SGB1 run
reports a teardown timeout after completing all checks. The reports
are in `build-sgb-portable/paint-sixteen-v1-ares/`.

The single-command Libretro qualification checks the manifest, raw LoROMs,
boot trailers and SHA-256 inventory before running the owned witnesses per
board. Each witness gets a separate report or a failure log.
The batch runner removes temporary captures after verifying each case.
Use `--keep-captures` to retain screen and PCM captures for investigation.
Use `--case-timeout SECONDS` if an emulator check needs more than the default
600 seconds of wall time. Timeouts still fail their case and leave a log.

```sh
python3 scripts/check_sgb_portable_suite.py /path/to/bsnes_libretro.so \
  build-sgb-portable/paint-wram-fix build-sgb-portable/qualification --jobs 4
```

For an execution environment with short jobs, run numbered shards. Each
validates the full input inventory, selects a disjoint share of its cases,
and records the firmware manifest hash, core hash and shard number.
Qualification requires complete coverage with the same hashes.
Use `--resume` with the same output directory to reuse passing reports.
This requires identical core and manifest hashes, Python checker sources
and case selection. The runner verifies the saved witness and all three
input hashes per case. Failed or incomplete cases run again. On Linux
the checkpoint file is locked while the runner is active. Marked
temporary capture directories from an interrupted run are cleared on
resume. Parallel shards use distinct output directories.

Use `--merge` with all of one region's reports-only shards to create a
single result. It checks case coverage, core and firmware identity,
matching checker source hashes and each passing case's report. A failed
case stays in the combined report and returns a failing exit status.

The [portable qualification workflow](../.github/workflows/sgb-portable-qualification.yml)
builds the authored NTSC and PAL inputs on Ubuntu 24.04 and runs eight
shards per region. Its input artifact records both manifests and the
shared all-open core hash. The initial workflow inherited bsnes's
`-march=native` flag. The resulting core raised an illegal-instruction
signal at an AVX-512 instruction while loading on a different CPU.
The workflow now builds with `local=false` and checks that every runner
can load the shared library before starting the cases. The formerly
failing PAL SGB1 attribute-divider case passes locally with the rebuilt
CI core. Both GitHub firmware suites reproduce the packaged inputs
byte for byte. The merge job verifies all reports, even when a shard
reports a case failure.

The [first complete run](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52269014423)
passes 980/980 cases in each region. It uses the firmware from
`9584e6aa` and the portable core with SHA-256
`5dad4748d2b6da4c3362e1beaf04e8c26ab144dccc2d6d2427db2d2c91c02e04`.
The 16 downloaded shard reports reproduce both GitHub merge reports
byte for byte when merged locally. The verified qualification and
input identity are under
`build-sgb-portable/cooperative-promotion-v2/cross-four-fit-v1/ci-4334-complete/`.

| Region | Cases passed | Merged report SHA-256 |
| --- | ---: | --- |
| NTSC | 980/980 | `925294f3af29e08ea42963df8799b90795a4b130a878c31515a4d2af12f64596` |
| PAL | 980/980 | `8ddc964317af1f2ce1f8e3df6b7a9b4fd24038f52c0d26b641799fe588f95fdf` |

```sh
root=build-sgb-portable/pixel-pair-packing-v1/checked
python3 scripts/check_sgb_portable_suite.py /path/to/bsnes_libretro.so \
  "$root/ntsc" "$root/qualification-ntsc.json" \
  --merge "$root"/qualification-ntsc-{1,2,3,4,5,6,7,8}
```

The eight shards per region for `pixel-pair-packing-v1/checked` cover
718 cases, and all 718 pass in each region on the all-open bsnes core. The first
merge rejected the LCD lifecycle report because the CLI selects it
as `lcd-lifecycle` and the report records `lcd`. The corrected merger
verifies that report's actual identity and all hashes without modifying
the completed reports. The merged files are `qualified-all-ntsc-canonical.json`
and `qualified-all-pal-canonical` in the same directory.
The later sound revisions have separate qualification runs.

The `sample-order-v2` bsnes v115 run passed 361 of 362 cases. Its
SGB1 effect sweep reached the 600-second runner limit and passed on a
dedicated rerun with the same firmware, cartridge and core hashes.
The later `full-samples-v1` images cold boot in ares v147 using their
own 256-byte boot trailers. Both pass the pixel-exact viewport and
eight button press and release checks.
The bsnes `full-samples-v1` inventory passed 334 cases in its first run.
The other 40 stopped at a missing Python import in the harness. All 40
passed a targeted rerun with the same core and firmware bytes after the
import was restored, covering all 374 cases across the two runs.

On the later `paint-clear-recover-v1` binaries, the standalone
qualification passed 443 of 444 cases. The only timeout was SGB1's
complete effect sweep. A dedicated rerun qualified the same core,
firmware and cartridge bytes, reporting all 75 sound observations.
This covers all 444 cases for that manifest. The newer
`boundary-echo-order-v2` and `mouse-palette-tools-v1` builds have separate
focused reports below.

The saved `startup-progress-final-ntsc` build passes all 480 cases in one
run using the all-open bsnes core. Its manifest SHA-256 is
`1b7a28c9074a8cb71594154cb97f31b1fee0e76ac6894a61747161489811d225`.
That build precedes the final WRAM relocation of the progress byte and
the later transpose, credits, border and drawing milestones. The result
qualifies those exact saved binaries. Later milestones retain their own
focused qualification results.

The saved `retail-controller-mapping-final` NTSC build has 501 of 502
passing checks in `retail-controller-mapping-final-ntsc-suite/report.json`.
The runner picked up a newer menu assertion for the last SGB2 menu case
while the suite was running. That assertion expects the settings cue,
added after the image was built. The same image and cartridge pass the
SGB2 menu case with the checker from `b71d49a`, as recorded in
`retail-controller-mapping-final-pinned-menu/sgb2-menu.json`. The original
failed report is retained. Use a fixed checkout of `scripts/` when running
a long inventory against an earlier build.

The exact NTSC `paint-detail-v3` programs pass all 522 cases with
the scripts pinned at `dabb445` and the all-open bsnes core. The report
is `paint-detail-v3-full-ntsc/report.json`. Its firmware manifest hashes
to `93dae66e337fda732b84ef95583de77bd3ad704fc523850085591edc6426e453`.
The later changes retain their own focused results.

The saved `song-gain-order-v1` NTSC inventory passes all 558 cases
with the all-open bsnes core. See
`build-sgb-portable/song-gain-order-v1-ntsc-libretro-full/report.json`.
Its manifest SHA-256 is
`5dcb77c79bf069503db15364c4567330012706c460d3cfe6499b779aa0947055`.
This checkpoint precedes the later voice, title and leading-tie changes.

Eight disjoint `pan-order-fast-v2` shards cover 334 cases per region on
the same all-open core. PAL passes all 334. NTSC passes 333 in the shards,
and its SGB1 drawing recovery timeout passes the unchanged case in a
dedicated rerun. The reports are under
`build-sgb-portable/pan-order-fast-v2-qualification-{ntsc,pal}-[1-8]/`
and `build-sgb-portable/pan-order-fast-v2-ntsc-sgb1-paint-recovery.json`.
These counts apply to the eight completed shards. The remaining shards
of either inventory have separate qualification status.

The PAL SGB1 effect sweep on the later `paint-sixteen-v1` images also
reaches the batch runner's time limit and passes when run on its own
with the same inputs. Its report is
`build-sgb-portable/paint-sixteen-v1-bsnes/pal-sgb1-all-effects.json`.

```sh
python3 scripts/check_sgb_portable_suite.py /path/to/bsnes_libretro.so \
  build-sgb-portable/paired-pitch-slide-v2 build-sgb-portable/qualification-01 \
  --jobs 3 --shard 1/16
```

### Mesen 2.1.1 viewport and input

Mesen loads the raw program and GB bootstrap through its system firmware
directory. The checker below copies the authored versions into an isolated
portable Mesen installation. It verifies the startup card, the full cold
viewport, the A marker and release. A separate cartridge encodes the guest
frame counter in all 18 rows. The Lua sampler counts SNES end-of-frame
events only. Mesen also emits Game Boy frame events, which may occur
before the host finishes presenting an image.

Pass `--open-ipl` to load the open SPC700 IPL through Mesen's Lua debugger
before the first instruction. The harness verifies all 64 bytes and sets the
SPC program counter from the image's reset vector. Mesen normally starts
its built-in loader at `$FFC5`, so copying the bytes alone skips the
replacement's register setup. The report checks that the first instructions
execute at `$FFC0`, `$FFC2` and `$FFC4`. This works with Mesen 2.1.1's
existing test runner and leaves the installed emulator untouched. Ordinary
Mesen startup uses its integrated IPL.
The checker sets the SNES region from the firmware manifest and verifies
it by counting master clocks over the final eight SNES fields. Both
`solo-volume-v1` boards pass startup, the complete viewport, button input,
release and IPL execution in each region. Both NTSC runs measure 2,858,928
clocks and both PAL runs measure 3,404,528 clocks. The checks cover the board
program and both boot images in all four cases.
[Mesen memory and state API](https://github.com/SourMesen/Mesen2/blob/2.1.1/UI/Debugger/Documentation/LuaDocumentation.json).

```sh
suite=build-sgb-portable/last-row-sentinel-v1
mesen=/path/to/Mesen
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_mesen.py "$mesen" "$suite" "$model" "$suite-mesen-$model"
  python3 scripts/check_sgb_portable_mesen.py "$mesen" "$suite" "$model" "$suite-mesen-rows-$model" --all-rows
  python3 scripts/check_sgb_portable_mesen.py "$mesen" "$suite" "$model" "$suite-mesen-open-$model" --open-ipl
done
```

For PAL, build a second suite with `--region pal` and use its directory in
the checker. The region proof runs before the emulator is stopped.

Pass `--replay` to save the complete emulated machine immediately after the
cold viewport checkpoint. The checker records a press and release of A,
restores the state in memory and repeats the input with the same SNES field
schedule. On the `title-policy-v4` images both SGB boards in both regions
produce byte-identical viewport and border pixels at the two replayed
checkpoints. The checker also verifies the button-dependent pixels against
the authored cartridge. The run exercises picture and input replay. PCM
replay remains open.

Pass `--sound-replay` to save the machine while the authored sustained
effect is playing. The checker confirms that it received a key-on before
the snapshot, then repeats the pitch-change and stop inputs after restore.
It compares every captured DSP register/value pair and its SNES master-clock
offset, along with both button-dependent pictures. The SGB1 and SGB2
`pan-assign-v2` results agree before and after the restore in both regions.
This verifies the SPC control stream for the witness. The emulator's
resampled audio output is outside this check.

```sh
python3 scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  build-sgb-portable/pan-assign-v2-ntsc sgb1 build-sgb-portable/mesen-dsp-replay-ntsc-sgb1 \
  --open-ipl --sound-replay
```

Pass `--reset` in a separate run to request a console reset after the
first press and release sequence. The witness verifies the SNES reset
event, then checks the second startup card, cold viewport and both button
states. The `pattern-carry-v2` archives pass on SGB1 and SGB2 in NTSC and
PAL. All four reset checks use Mesen's integrated SPC IPL. Four separate
`--open-ipl --replay` runs with the same images verify the replacement IPL
at boot and exercise state restore. The reports are in
`build-sgb-portable/pattern-carry-v2-mesen-*`.

```sh
python3 scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  build-sgb-portable/pattern-carry-v2-pal sgb2 build-sgb-portable/mesen-reset-pal-sgb2 --reset
```

On the Linux host used here Mesen's single-file distribution needed
`LD_PRELOAD="$(g++ -print-file-name=libstdc++.so.6)"` for its native runtime.
Mesen executable SHA-256
`ae43f1438282aaaff90a009aa8ada648bc5d631b070656285d7de9cbff513b41`.
The NTSC suite manifest SHA-256 is
`b96d20208665ffe33d71ba7eb4b8f8d92c6e0a5d4afbf82cbb8d47ea9337d1c5`.
[Mesen 2.1.1](https://github.com/SourMesen/Mesen2/releases/tag/2.1.1).

Before the fix, the SGB2 trace showed the correct active-low A value
`EF` written to `$6004`, but no new viewport reached the screen in the
traced input interval. At the end of row 17 the first `$6000` read returned
`90` and the read just before DMA returned `00`. Mesen had reset the row
number to zero while retaining the same write bank. The host discarded a
row that was still readable from the previous bank. The receiver now
allows this one transition for the final viewport row, and still checks
that the selected completed bank was not reclaimed during DMA. The
same trace now issues the row DMA at the transition and queues a complete
viewport on the next host blank. The earlier guard remains in effect for
all other changes.
[Mesen v2.1.1 SGB trace model](https://github.com/SourMesen/Mesen2/blob/2.1.1/Core/SNES/Coprocessors/SGB/SuperGameboy.cpp).

Both profiles pass the startup, viewport, press and release checks. Mesen
reports 91 and 90 coherent updates out of 179 host intervals on SGB1 and
SGB2. The preceding build reports 4 and 2 out of 179 with the same
cartridge and SNES-only sampler. Earlier mixed CPU callback samples are
unsuitable for checking the complete displayed image.
The same suite still passes all eight inputs and reset on bsnes v115,
with 144 and 152 coherent updates out of 179 on SGB1 and SGB2 respectively
after a 250-frame settle. The remaining Mesen cadence gap is open.
The later `mirrored-brush-final` images also pass all four viewport
checkpoints and give 106 and 117 coherent updates on SGB1 and SGB2.
The `score-word-v14` images pass all four checkpoints and give 117 and
118 coherent updates. The checker removes its temporary Mesen installation
after each run. Single-frame checkpoints are saved at the chosen path.
The all-row witness keeps its counter report and log. Pass `--keep-captures`
when the 180 sampled images are needed. Both `automatic-palette-v3` images
pass the all-row witness with 100 and 110 coherent updates and leave no
temporary images behind.

### Viewport update cadence

The NTSC viewport receiver can reserve the start of SNES VBlank for a
ready image. During the final visible lines, it uses DMA channel 5 to
copy retained ICD rows to the other staging buffer. It checks the
write bank again after each copy. At VBlank it checks the latched
beam position before writing the 5,760-byte viewport, then switches
the visible tile base after the upload. A late upload still uses the
two-field path. The blanking guard uses the non-overscan 224-line
window with refresh and the short scanline accounted for.
[SNES timing](https://snes.nesdev.org/wiki/Timing).

The first post-upload recovery can finish a final guest row even if
the upload hid the VBlank status. It requires a previous row 17
observation, an eligible write head in rows 0–2 and matching bank
progression. When the current write head's row field is saturated,
the earlier unsaturated status remains available to the following
recovery pass. The receiver abandons a row when its bank becomes the
write head. [ICD2 row ring](https://gbdev.gg8.se/wiki/articles/ICD2).

The fast path yields to pending packets and the ordinary layer,
controller and audio work. It restores the plain gameplay layer
selection when publishing the viewport. The SGB2 menu-command test
caught a settings overlay that remained visible at the first close
checkpoint before the layer writes were included.

The all-row fixture below compares 180 consecutive full viewport
images and every default border pixel. The test counts how often the
visible guest counter advances across 179 intervals.

| Checker and settling fields | Previous SGB1 / SGB2 | Updated SGB1 / SGB2 |
| --- | ---: | ---: |
| All-open bsnes v115, 650 | 147 / 161 | 176 / 177 |
| Mesen 2.1.1 with the open IPL, 250 | 146 / 154 | 173 / 175 |
| Mesen 2.1.1 with the open IPL, 650 | 144 / 156 | 173 / 175 |
| All-open bsnes v115, 250 | — | 176 / 177 |
| All-open bsnes v115, 2100 | — | 176 / 177 |

The earlier black-box reference sample after 650 bsnes fields has
179/178 updates, using tile-center checks because the retail image
has different edge placement. The replacement still repeats fields
at some guest/host phases. The NTSC qualification checks at least
170 updates at both 250 and 650 settling fields, complete row
coherence and the full default border on both boards. The PAL suite
rebuilds byte for byte.

With the optional decimal palette tables enabled, the additional
receiver exceeded the first ROM bank's layout limit. The viewport
and mask maps now occupy ROM bank three in those builds, with the
reset routine reading the initial map mirror and DMA sources from
that bank. The normal NTSC and PAL exports keep their original
binary layout, and the maximum-size palette build contract passes.

The exact NTSC suite manifest SHA-256 is
`674750aee393f4b63ef7276589adcdb3a5539427fb38183c1c0fc429394c3b8c`.
The authored cartridge, open IPL, region and emulator configuration
are recorded in the bounded reports under
`build-sgb-portable/cooperative-promotion-v2/ntsc-viewport-v1/`.

The remaining held fields have two demonstrated causes on this
fixture. In the SGB1 Mesen trace for field 693, recovering row 14
finishes after the next ICD status has become the saturated row 17
value. The receiver reaches the wrap with row 15 still pending. In
SGB2 field 699, capturing guest row 17 at the blanking boundary
leaves the first viewport DMA request on SNES line 228, where the
firmware uses the split path. Prioritizing an extra ICD read without
a beam check sometimes improved throughput, with stale final rows
or border damage at adverse phases. A bounded ordinary-poll recovery
trial retained coherent pixels and reached 177/178 in bsnes at 650,
with little improvement over the checked build. The branch retains
the qualified deadline and post-upload receiver. Physical scanout
and exact retail cadence remain open.

`5c224246` updates the retained-row origin after a verified copy under
an unsaturated head. The earlier origin can lag by four banks at the
next saturated read, where its bank can no longer distinguish row 17
from the VBlank head. The independent hidden row-alias witness passes
with the updated origin. The older diagnostic requiring a particular
row-16/17 pair on one SNES field continues to use its original offsets.
That exact pair occurs in its historical image and was absent in the
newer schedule sampled before the packet fix.

The same commit repairs command delivery during the beam wait. On the
CI bsnes revision, a successful read of `$6002` dequeues the packet into
the `$7000–$700F` latch. If the beam wait returned with the latch unread,
the next regular poll could see an empty queue or replace the latched
packet. The host now consumes the latched packet through the ordinary
receiver after the first successful ready read. This also handles the
ICD2 interface that keeps the flag set until `$7000` is read.
[ICD2 command flag](https://gbdev.gg8.se/wiki/articles/ICD2#%246002_read:_16-Byte_Packet_Available_Flag).

On the failing SGB1 echo-restart run, the trace records two SOUND
packets with bytes `41 00 00 00 01`, one `$7000` read and one command
pair reaching the SPC. With the correction both latch reads occur and
the second command pair uses tokens `03/04`. The failing SGB2 resident
run likewise dequeues the track `09` request and never reads it before
the next stop request. All 36 SOUND packets in that run are read after
the fix. The original PCM assertions pass for resident selection, fade
and resume, echo restart and echo preload replay with the exact CI
core. The speculative DSP-delay and audio-only polling trials are
outside the shipped firmware.

| Checker and settling fields | SGB1 updates / 179 | SGB2 updates / 179 |
| --- | ---: | ---: |
| All-open bsnes v115, 250 | 178 | 178 |
| All-open bsnes v115, 650 | 178 | 178 |
| All-open bsnes v115, 2100 | 179 | 177 |
| Mesen 2.1.1 with the open IPL, 250 | 175 | 176 |
| Mesen 2.1.1 with the open IPL, 650 | 176 | 176 |

All samples cover the entire 18-row viewport and default border.
The Mesen runs at 650 settling fields give the same counter series
with the emulator's default RAM initialization.
The remaining held fields include the SGB2 Mesen trace at field 699.
The guest's last row reaches the receiver near SNES line 223, and
the first VRAM DMA starts on line 228. The safe split upload keeps
the old picture visible until its second half is ready.
An isolated trial that also entered the beam wait with no queued
viewport and one row left captured that row through the prearmed
channel. At the 650-field settle it delivered 177/177 in bsnes and
175/176 in Mesen. It was kept as a diagnostic because the complete
viewport cadence was lower or equal across the four runs.

A second authored witness adds one SOUND request to the all-row
cartridge once its guest counter reaches 32. The bsnes runs at 650
settling fields deliver 178 updates on both boards while the active
resident score produces a peak of 659. Disabling the fast path for
the rest of the session after any SOUND request gave 140 and 156
updates in the same experiment. See `active-audio-cadence/` for the
cartridge source, image, counters and PCM statistics.

The updated NTSC manifest SHA-256 is
`35ea0c37013ba64814618c2c4e809790388bde1e3165992bd8b6ff7ceeda9f19`.
The PAL suite remains byte-identical with manifest SHA-256
`44ccafc381667b1a08ee6622e1f71d77344f7ec42318a5892cf5d1401eb563bb`.
The `packet-latch-*` reports and `latch-trace-*` traces are alongside
the earlier measurements.

The GitHub qualification for `5c224246` passed all 980 NTSC and 980 PAL
cases across 16 shards. Its all-open bsnes build reproduced 178/179
updates on both NTSC boards at both checked settle points. The
merged reports name the same two manifest hashes as the local builds.
[GitHub qualification](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52291752148).

The focused local qualification also passes 23 suite-runner tests,
nine native contracts and the four NTSC/PAL GBB link and live-DMA replay
checks under ASan/UBSan with leak detection disabled. The builds with
256 explicit palette overrides, 1,000 membership entries and 32 preset
tables pass the masked-palette witness on both boards and regions.
Mesen also replays 847 and 857 timed DSP writes exactly on SGB1 and
SGB2 in the NTSC counted-loop save-state witness.
All fourteen focused bsnes checks pass across both boards for menu
commands, multiplayer, mouse, borders, LCD lifecycle, save-state
replay and sound transfers. The Libretro replay check establishes
sound and picture recovery, with differences in PCM phase.

#### NTSC bank-wrap follow-up

A matched trace reproduced two ways the recovery loop dropped intact
rows. On Mesen SGB1, field 806 reaches an unsaturated row-16 head after
the viewport upload. Its latest unambiguous origin was row 13 in bank 1.
The write head subsequently reads `89`, row 17 in that same bank. The
bank difference alone is zero, but the row field proves the head made
one complete four-bank turn. The prior receiver abandons row 14. The
corrected receiver reconstructs head 17 and checks that row 14 is
within the three retained banks before copying.

On Mesen SGB2, field 726 shows a related case. After the row-15 transfer
the host sees explicit row 18 as `92`, then the same bank as the
VBlank alias `02`. The last unambiguous origin `72` was row 14 in
bank 2. The previous row-15 minimum rejected that origin. The bank
check now permits the complete four-bank progression from row 14
to the VBlank head. The existing pre-DMA validity and post-copy bank
checks still reject a bank reclaimed by the ICD.

| NTSC witness, 179 intervals | Previous SGB1 / SGB2 | Corrected SGB1 / SGB2 |
| --- | ---: | ---: |
| All-open bsnes, settle 250 | 178 / 178 | 179 / 178 |
| All-open bsnes, settle 650 | 178 / 178 | 179 / 178 |
| All-open bsnes, settle 2100 | 179 / 177 | 179 / 178 |
| All-open bsnes, settle 4000 | — | 179 / 178 |
| Mesen with the open IPL, settle 250 | 175 / 176 | 179 / 178 |
| Mesen with the open IPL, settle 650 | 176 / 176 | 179 / 178 |

Every replacement sample checks all 18 rows and the entire default
border. The locally supplied original firmware gives 179/178 at 650
and 2100 settling fields in stock bsnes with the same authored
cartridge. The original's tile edges require tile-center comparisons.
The SGB2 original and replacement can hold one field in different
positions. The SGB2 guest and SNES field clocks run at different
rates, so one repeated image in this window is consistent with the
expected clock ratio. [SGB2 clock](https://bsnes.org/articles/cartridges-boards).

Across 1,099 consecutive intervals starting after 250 fields, SGB1
improves from 1,093 updates to 1,099 and SGB2 from 1,091 to 1,092.
The original gives 1,099 and 1,092 in its own 1,099-interval run
starting after 650 fields.
The seven SGB2 holds are spaced 161 or 162 fields apart, consistent
with the difference between the roughly 59.73 Hz guest frame rate
and 60.10 Hz NTSC SNES field rate. The guarded final-row trial
completes the full DMA on field 699 in Mesen and moves the hold
from sample 700 to 701 without gaining a distinct image. The
older split upload remains appropriate when the final row misses
the full-transfer deadline. The original's early startup screen
prevents decoding the counter at the 250-field settle.

The NTSC manifest SHA-256 is
`5c8d3db672932fa0efb6dcb3143b1f45dbfcb8acb64fcaf4aace09605bb48797`.
The PAL suite is byte-identical to `5c224246`. The NTSC CI regression
now requires 179 updates on SGB1 and 178 on SGB2 at both settle points
with the same pixel and border assertions. The traces and alternate
schedule results are recorded in
`build-sgb-portable/cooperative-promotion-v2/ntsc-viewport-followup/`.
The GitHub run passed all 980 NTSC and 980 PAL cases. Its merged
reports match the locally rebuilt suite manifests. Each of the four
NTSC cadence reports matches the archived program and cartridge
hashes and meets the stronger update requirements.
[GitHub qualification](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52299326159).

The 23 suite-runner tests and nine native contracts pass. The four
previously failing NTSC sound witnesses pass with their original
assertions. The all-row cartridge that plays resident music still
reaches 179/178 on the two boards with a PCM peak of 659 on each.
NTSC link and live-DMA replay also pass ASan and UBSan with leak
detection disabled.
Mesen's hidden-alias diagnostic passes. The separate historical
row-16/17 assertion still sees no matching pair in its fixed trace
window. The run records 815 row DMA writes and retains the original
assertion and trace.

```sh
python3 -B scripts/build_sgb_portable.py ./viewport-ntsc --region ntsc
for model in sgb1 sgb2; do
  for settle in 250 650; do
    python3 -B scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
      ./viewport-ntsc "$model" "./cadence-$model-$settle" \
      --all-rows --check-border --min-updates 170 --settle-frames "$settle"
  done
  python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
    ./viewport-ntsc "$model" "./mesen-cadence-$model" --open-ipl --zero-ram \
    --all-rows --check-border --min-updates 170 --settle-frames 650 --timeout 420
done
```

`video-rate.gb` writes an eight-bit guest-frame counter into two widely spaced
tile rows during Game Boy VBlank. The bsnes runner samples 180 consecutive
SNES frames after startup, checks that the two counters agree, and verifies
the static pattern in every other tile. Repeated counters denote a held image.
The checker keeps the decoded counters in `report.json`. Pass
`--keep-captures` when the individual frame images are needed.
After decoding the counter at each tile's center, the checker now
verifies all 23,040 viewport pixels. A tail DMA that leaves part
of a tile stale can therefore fail even when the tile-center
sample and the decoded count agree.

The `5f2737e` builds pass this stronger assertion on all 180 sampled
fields per profile. All-open bsnes gives 139/147 distinct NTSC
updates and 173/175 PAL updates after 250 settling fields, in
SGB1/SGB2 order. An open-IPL Mesen rerun gives 176/174 PAL
updates after 279 settling fields. See the `full-pixel-cadence-*`
reports under `build-sgb-portable/viewport-phase-comparison-v1/`.
The original two-row cartridge also passes the full-pixel checker
on NTSC SGB2, with 149 distinct updates in the same window.

The separate `video-rate-all-rows.gb` witness puts the counter in all 18
tile rows. Four base-4 digits per row keep the cartridge's writes inside
its own VBlank. The checker verifies the counter and reference tiles in
every row. This catches a stale middle row even when the two original
markers agree. In bsnes v115 the two portable images each show 66
complete updates in 179 intervals. The privately supplied retail images
show 179 and 178 after 650 settling frames. All four runs keep the 18
counter rows internally consistent. The older two-row witness and its
unchanged ROM bytes remain available for historical runs.

With the same stock bsnes v115 core, cartridge and 650-field settle,
the original SGB1 and SGB2 again present 179 and 178 distinct updates.
The `5825c36f` builds present 148 and 156. The observers agree across
all 18 counter rows in every sampled field. This comparison checks the
center of every authored tile in both cases. The original SGB1 render
has a different edge placement and fails the exact replacement layout
check at viewport pixel `(8,7)`. The separate all-open check still
verifies every pixel of the replacement viewport on all four profiles.
The shared cadence checker exposes this comparison through
`--tile-centers`. Its default continues to check every viewport pixel.
Repeating the run on the `92141f32` binaries reproduces all 180 sampled
counters for each board. The reports are in `score-limit-1920/` under
`build-sgb-portable/cooperative-promotion-v2/`.

```sh
python3 -B scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  /path/to/portable-suite sgb1 cadence-reference --firmware /path/to/private-combined-images \
  --all-rows --tile-centers --settle-frames 650
```

#### Coherent frames and missed updates

##### PAL viewport uploads after line 226

On Mesen 2.1.1 at PAL SGB2 field 267, the firmware copies guest tile
row 17 on SNES line 225. The complete viewport enters the prepared
path after its NTSC full-upload cutoff. It sends a 2,880-byte first
half on line 229 and waits for the next field to send the tail, even
though PAL still has enough blanking for both halves. Fields 658
and 694 show the same deferred tail. All visible samples stay
coherent and the old image holds for a field.

Commit `d404350e` checks the PPU's region bit before applying an upload
deadline. When running on a PAL PPU it can start the interleaved two-half
upload before line 273. This reserves 19 scanlines for the first half
before the existing line-292 tail deadline. With 40 refresh clocks per
1,364-clock scanline, 18 full lines provide 23,832 available clocks
for 23,040 payload clocks plus setup. The tail still checks the beam
after recovering guest rows. Display switches to the new tile set
only after the second DMA completes. An NTSC PPU keeps the original
deadline even when the PAL build is forced onto that timing. Mouse
and pending controller gesture handling keep their existing split path.

With the fix, field 267 starts at line 229 as before, starts its tail
at line 248 and writes the new tile base on line 265. The exact
master clocks are 113,513,558, 113,539,108 and 113,562,966. A separate
trial attempted tail recovery only after the slow split path. Its
bsnes counts were 176/174 after 250 fields and 176/175 after 650,
so that trial stays outside the firmware.

The first fix leaves one Mesen SGB2 hold at each settle point. In
fields 411 and 802 the PPU enters VBlank before row 17 reaches the
ICD receiver. The handler sees no complete frame and returns to
polling. The final row's DMA starts on SNES line 232, and the
resulting frame waits for the next field.

Commit `6fcb3f0f` lets the PAL VBlank handler wait for a frame when
only row 17 is outstanding. The wait ends if the row cursor moves
away from 17 or the beam reaches line 269. The four lines before
the first-half cutoff cover the 320-byte row DMA and setup. The
existing bank checks still guard the row copy. Both formerly held
fields now read the last row on line 228, start the first half on
231 and switch the tile base on 267. The tail starts on line 249
in field 411 and line 250 in field 802. The bounded wait remains
disabled when mouse or controller gesture work needs priority.

| PAL, 179 sampled intervals | Previous SGB1/SGB2 | `d404350e` SGB1/SGB2 | `6fcb3f0f` SGB1/SGB2 |
| --- | ---: | ---: | ---: |
| All-open bsnes, settle 250 | 175 / 177 | 179 / 179 | 179 / 179 |
| All-open bsnes, settle 650 | 176 / 174 | 179 / 179 | 179 / 179 |
| Mesen with open IPL, settle 250 | — | 179 / 178 | 179 / 179 |
| Mesen with open IPL, settle 650 | — | 179 / 178 | 179 / 179 |

All reported cadence samples check every pixel of the 18-row viewport
and the complete default border. The hosted checks require 179
updates on both PAL boards at both settle points and preserve the
existing NTSC thresholds. The run passes 980 of 980 cases in each
region. The merged manifests and all eight cadence reports match
the local suite and program hashes. [Hosted qualification for `6fcb3f0f`](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52321049075).
Ares v147 with the open IPL verifies PAL cold boot,
all eight input press/release pairs, pixel-exact restore and clean
quit on both boards. GBB reproduces SGB2 link replay, including
live viewport DMA with either peer supplying the serial clock.
Mesen also restores frozen fill, mask cancellation and a palette
toggle on both final PAL images. All eight battery checks in ares
pass from the extracted PAL archive across fresh processes. The
bounded Space Invaders Arcade replay also matches all 22 earlier
viewport hashes per board and the PCM peaks at Arcade entry, using
a caller-owned cartridge. The reports retain scalar observations.
Fourteen focused all-open bsnes runs pass across the two PAL boards
for LCD lifecycle, reset and replay, sound transfers, mouse, menu
commands, the default border and masked palettes. The 23 suite-runner,
14 palette-build and five selected native contracts also pass.

The full suite manifest hashes are
`4575557673e75b92a47bc425f2968151fc3bb22ba2286faaa0043df64afc5150`
for NTSC and
`e169812bb65862a7bb75600c0687fae2a879ea4997a5955b02e26dd3318f6d1b`
for the final PAL suite. All NTSC files match the preceding suite. The trace, sample
reports and rejected trial are under
`build-sgb-portable/pal-viewport-followup-v1/`.

```sh
python3 -B scripts/build_sgb_portable.py ./pal-suite --region pal
for model in sgb1 sgb2; do
  for settle in 250 650; do
    python3 -B scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
      ./pal-suite "$model" "./pal-rate-$model-$settle" \
      --all-rows --check-border --min-updates 179 --settle-frames "$settle"
  done
done
```

##### Earlier viewport recovery experiments

The `pan-assign-v2` images keep all 18 rows coherent through 180
consecutive fields on both boards in each emulator and region below.
The eight-bit counter can still hold or skip a guest frame. In PAL the
guest can produce more than one frame between SNES fields.

| Engine | Region | SGB1 distinct updates / 179 | SGB2 distinct updates / 179 |
| --- | --- | ---: | ---: |
| All-open bsnes v115 | NTSC | 142 | 154 |
| All-open bsnes v115 | PAL | 162 | 163 |
| Mesen 2.1.1 with the open IPL | NTSC | 132 | 135 |
| Mesen 2.1.1 with the open IPL | PAL | 159 | 160 |

The later `pan-order-fast-v2` bundles give the same entire sequence of
180 counters on all four bsnes profiles. Mesen still gives 180 coherent
frames per profile, with 109/107 distinct NTSC updates and 158/162 in
PAL. That build changes only the SPC player. The cause of the Mesen
cadence difference is unverified.

The `paint-pixel-v4` images keep all 18 rows coherent through 180
consecutive fields in each bsnes run. After the same 250-field settle,
the distinct-update counts are 140/155 in NTSC and 166/160 in PAL, in
SGB1/SGB2 order. The results are in
`build-sgb-portable/paint-pixel-v4-settled-*.json`. The update counts
continue to vary with the build and region.
The `tail-pan-v9` images reproduce the entire sequence of 180 counters
on all four profiles. The matched reports are
`build-sgb-portable/tail-pan-v9-cadence-*.json`.

bsnes samples after 250 fields. Mesen samples from SNES field 280 through
459. The witness SHA-256 is
`098156a86a8f8793b2ad7c29b5eb8f41376c8c89a8044da5441445c0249d3254`.
A 12-field Mesen NTSC SGB1 bus trace at fields 250–261 reproduces a missed
update. At master clock 90,365,124 the host requests a full 5,760-byte VRAM
upload with row 8 next. After the upload, the ICD write head is on row 11
in bank 3. Row 8 is still in bank 0 at the request at 90,414,488, then the
write head advances to row 12 in bank 0, and the post-copy read at
90,417,176 rejects the reclaimed data. The receiver abandons that partial
frame and starts again on row 0. [ICD2 row ring](https://gbdev.gg8.se/wiki/articles/ICD2).

A trial removed late-active-display row deferral and yielded 145/150
distinct NTSC updates and 160/151 PAL updates in bsnes, in SGB1/SGB2 order.
A separate trial tried one ICD capture at VBlank before the prepared
viewport DMA. It yielded 125/141 in NTSC and 152/141 in PAL in bsnes and
117/130 in NTSC and 147/133 in PAL in Mesen. All rows remained coherent.
Both trials were reverted. The bounded result reports and trace are
under `build-sgb-portable/`, in `pan-assign-v2-cadence-*`,
`viewport-no-deferral-v1-*`, and `viewport-edge-row-v1-*`. High sustained
throughput near the ring-reclaim boundary remains open.

An isolated `83a9d2d2` trial precomputes the final WRAM row addresses
for one of the staging banks. The saved arithmetic does not give a
consistent gain. All 24 runs retain 180 coherent samples. The firmware
keeps its existing address calculation. The trial patch, inventories
and raw counter series are in
`build-sgb-portable/cooperative-promotion-v2/viewport-address-table-trial/`.

| Checker | Region | Settling fields | SGB1 control → trial | SGB2 control → trial |
| --- | --- | ---: | ---: | ---: |
| All-open bsnes v115 | NTSC | 250 | 146 → 147 | 152 → 154 |
| All-open bsnes v115 | NTSC | 650 | 143 → 138 | 157 → 156 |
| All-open bsnes v115 | PAL | 250 | 174 → 176 | 176 → 177 |
| All-open bsnes v115 | PAL | 650 | 176 → 176 | 175 → 177 |
| Mesen 2.1.1 with the open IPL | NTSC | 279 | 130 → 129 | 138 → 140 |
| Mesen 2.1.1 with the open IPL | PAL | 279 | 173 → 174 | 174 → 173 |

A third trial split the prepared VRAM upload when the ICD head was
ahead of the next row. Both halves stayed coherent. The split reduced
complete outputs to 128/140 in NTSC and 153/148 in PAL in bsnes, and
105/111 in NTSC and 155/146 in PAL in Mesen. The ready frame then needs
two host blanks even when a recovered row permits the next complete
guest frame. This trial was also reverted. Reports remain in
`build-sgb-portable/viewport-near-reuse-v1-*`.

A later trial checks the beam at line 225 and, within the first
64 dots, tries to copy the oldest completed guest row before the
full viewport DMA. All eight bsnes runs retain coherent rows. The
change gains at most four updates in the sampled intervals and
loses up to three elsewhere. The firmware keeps the committed
schedule. The patch, image manifests and bounded counter reports
are in `build-sgb-portable/viewport-oldest-first-v1/`.

| Region | Settling fields | SGB1 before → trial | SGB2 before → trial |
| --- | ---: | ---: | ---: |
| NTSC | 250 | 142 → 143 | 154 → 153 |
| NTSC | 650 | 139 → 138 | 146 → 145 |
| PAL | 250 | 161 → 160 | 159 → 163 |
| PAL | 650 | 161 → 158 | 157 → 161 |

A separate trial reserved a DMA channel for recovery after a viewport
upload. It skipped the screen-transfer setup, selected the destination
from the viewport row table, and preserved both write-head checks.
The eight bsnes runs gain one to six complete updates. Mesen also
improves on three profiles and loses six updates on NTSC SGB2.
All successful runs contain 180 coherent samples. The PAL SGB2 Mesen
control reaches the emulator's 120-second limit in the shared run.
Its exact-input rerun completes with 130 updates. The trial remains
outside the firmware. The patch and reports are in
`build-sgb-portable/viewport-retained-channel-v1/`.

| Engine | Region | Settle fields | SGB1 before → trial | SGB2 before → trial |
| --- | --- | ---: | ---: | ---: |
| bsnes v115 | NTSC | 250 | 142 → 145 | 154 → 155 |
| bsnes v115 | NTSC | 650 | 139 → 142 | 146 → 151 |
| bsnes v115 | PAL | 250 | 161 → 163 | 159 → 162 |
| bsnes v115 | PAL | 650 | 161 → 167 | 157 → 160 |
| Mesen 2.1.1 | NTSC | 279 | 110 → 129 | 144 → 138 |
| Mesen 2.1.1 | PAL | 279 | 152 → 162 | 130 → 139 |

The `paired-gain-continuation-v5` archive images yield 142/149 NTSC
updates and 166/162 PAL updates in all-open bsnes after 250 settling
fields, in SGB1/SGB2 order. All 180 samples per profile have coherent
18-row counters and the expected non-counter tiles. The captured
counter series and binary hashes are in that build's `scanout/`.

The `viewport-late-publish-v1` trial drains available ICD rows until
SNES scanline 226 before starting the prepared full upload. The
matched NTSC bsnes control and trial each produce 180 coherent
pictures per profile. After 250 settling fields, complete updates
change from 142 to 139 on SGB1 and 153 to 148 on SGB2. After 650 fields
they change from 139 to 134 and from 146 to 139. Delaying the upload
within that window gives the game more time before DMA and still
reduces total delivery. The firmware retains the earlier schedule.
The experimental patch, manifest and reports are in
`build-sgb-portable/viewport-late-publish-v1/`.

The separate `viewport-pal-window-v1` trial uses the live region bit
in `STAT78` and allows a full transfer before line 277 in PAL. It
retains at least 35 full blank lines and leaves the NTSC deadline at
line 227. Both cores show coherent frames throughout the observation.
The larger window helps all four bsnes samples, gives no gain on
SGB1 in Mesen and reduces SGB2 updates there. The current firmware
keeps its existing deadline. [SNES frame and DMA timing](https://snes.nesdev.org/wiki/Timing) ·
[PPU region status bit](https://snes.nesdev.org/wiki/PPU_registers).

| PAL checker | Settling fields | SGB1 control → trial | SGB2 control → trial |
| --- | ---: | ---: | ---: |
| All-open bsnes v115 | 250 | 157 → 162 | 162 → 165 |
| All-open bsnes v115 | 650 | 161 → 163 | 158 → 164 |
| Mesen 2.1.1 with the open IPL | 279 | 158 → 158 | 165 → 162 |

The matched control uses `tempo-freeze-v2/pal`. The trial's
`experiment.patch`, full-suite manifest and six pairs of reports
remain in `build-sgb-portable/viewport-pal-window-v1/`.

The `viewport-inactive-half-v1` experiment uploads the first nine
rows from an incomplete WRAM stage into inactive VRAM during an
otherwise unused VBlank. It drops the partial upload on capture
restart and switches the visible tile set only after both halves.
The trial produces 180 coherent samples in each all-open bsnes
run at both 250 and 650 settling fields.

| Region | Settling fields | SGB1 control → trial | SGB2 control → trial |
| --- | ---: | ---: | ---: |
| NTSC | 250 | 141 → 138 | 150 → 152 |
| NTSC | 650 | 141 → 140 | 153 → 154 |
| PAL | 250 | 157 → 165 | 162 → 161 |
| PAL | 650 | 161 → 158 | 158 → 159 |

The firmware retains its earlier schedule. The patch and matched reports are in
`build-sgb-portable/viewport-inactive-half-v1/`.

A separate trial split an early upload into two parts within one VBlank
and let the ICD receiver recover rows between those parts. The tail
falls back to the next field when the remaining budget is too small.
The samples after 250 settling fields keep all 18 rows coherent.
Complete updates fall from 140 to 92 on NTSC SGB1, 152 to 89 on
NTSC SGB2, 158 to 92 on PAL SGB1 and 162 to 93 on PAL SGB2.
A 150-field SGB1 trace in GBB finds both halves in
one field only twice, with no ICD row DMA between them. The trial
usually falls back to two fields and stays outside the firmware.
Its patch and reports are in `build-sgb-portable/viewport-interleaved-v1/`.

The cadence checker now verifies the library's reported video
region and field rate against the program's header, then records
both in each report. The control core reports about 60.099 fields
per second for NTSC and 50.007 for PAL. Cases with invalid region
bytes or impossible minimum update counts fail before creating a
capture directory.

The `viewport-phase-comparison-v1` bus traces add the host field,
line, horizontal master clock and WRAM port address to each DMA
request. They use the same all-row cartridge for the original
SGB1 and the `fb4c8d1` replacement. From 30 fields after the first
row read, the original requests 120 full uploads over 120 host
fields. The replacement requests 85 full uploads and five halves.
At replacement field 86, the full upload begins at SNES line 226,
horizontal clock 900 and guest LY 1. The next ICD read arrives
406,590 master clocks later and writes guest row zero to WRAM
`$2000`. The two WRAM stages were full at the preceding guest
wrap. Remembering the new row zero while they are full changes
that wait to 49,994 clocks in the trial. It still reduces observed
scanout throughput.

| bsnes v115, 250 settling fields | SGB1 NTSC | SGB2 NTSC | SGB1 PAL | SGB2 PAL |
| --- | ---: | ---: | ---: | ---: |
| `fb4c8d1`, core `540bcc` | 142 | 153 | 163 | 162 |
| Record a wrap while the stages are full, core `540bcc` | 140 | 150 | 162 | 160 |
| `fb4c8d1`, core `6e86b4` | 139 | 147 | 164 | 155 |
| Prefer the newest full stage, core `6e86b4` | 139 | 151 | 162 | 159 |
| Capture rows while awaiting ordinary pads, core `6e86b4` | 138 | 151 | 164 | 161 |
| Try an interleaved upload only at the early NTSC beam position, core `6e86b4` | 142 | 151 | — | — |
| Also check that NTSC beam position before regular polling, core `6e86b4` | 138 | 149 | — | — |
| Borrow two bottom lines with forced blank, core `6e86b4` | 134 | 145 | — | — |
| Borrow two bottom lines and interleave ICD reads, core `6e86b4` | 115 | 110 | — | — |

Each run keeps 180 coherent scanout samples. The table counts distinct
updates over 179 intervals. The trials remain outside the firmware.
The bounded GBB NTSC traces for the two interleave trials contain no viewport
tail request after line 243. Those tests therefore do not establish an
effective NTSC interleave. The early polling trial also retains the
previous cartridge-transfer timing concern.
The host trace records requests even outside modeled VBlank. It
has no SNES pixel renderer. A request at line 224 in the trace does
not justify moving the portable VRAM transfer ahead of VBlank.
The original-program trace and the replacement experiments are under
`build-sgb-portable/viewport-phase-comparison-v1/`.
[SNES VRAM access window](https://snesdev.org/wiki/Reading_and_writing_PPU_memory).

The later all-mirror Mesen trace from fields 650–661 resolves the
original SGB1's display access at that boundary. It writes `80` to
`$01:2100` on line 223, requests the 5,760-byte VRAM and 144-byte
OAM transfers on line 224 or 226, and restores `0F` on line 260
or at the next field start. All twelve observed full uploads in
that slice occur during forced blank. The replacement requests ten
full uploads on lines 225–226 over the same numbered fields and
makes no display-blank writes in that window. These are emulator
bus observations. The resulting edge pixels on physical hardware
remain unverified.
Both forced-blank trials borrowed only two bottom lines. A single
full transfer and a split with intervening ICD reads each reduced
complete outputs on both boards. The original's wider schedule
also changes when capture resumes and groups an OAM upload with
the viewport. The production NTSC schedule remains in use.

#### Retained rows across the ICD VBlank alias

The NTSC `c815ab1c` firmware also recovers a retained bottom row when
it sees the write head change directly from visible rows 15–17 to the
zero alias. It uses the previous visible row and modulo-four bank advance
to qualify the end-of-frame head. The existing distance bound and the
pre- and post-DMA write-head checks still apply. The inferred head is
kept until the last retained row has been processed. The PAL archive
keeps its existing recovery path and matches the preceding PAL suite
byte for byte. The change leaves the duration and timing of VRAM writes
in place. [ICD2 row status and buffer lifetime](https://gbdev.gg8.se/wiki/articles/ICD2#Registers).

In Mesen 2.1.1 at host field 650, the new NTSC SGB1 regression sees
`8B` followed directly by `00` at master clock 232,246,326, with guest
row 17 pending. It requests that row from bank 3 at 232,247,578. The
previous image runs to the same observation bound without a qualifying
DMA. Both use `video-rate-all-rows.gb` with SHA-256
`098156a86a8f8793b2ad7c29b5eb8f41376c8c89a8044da5441445c0249d3254`.
The trace proves the observed firmware path in Mesen. The public ICD2
description covers the saturated VBlank status, and physical timing
remains unmeasured here.

| Emulator and settling fields | SGB1 before → after | SGB2 before → after |
| --- | ---: | ---: |
| All-open bsnes, 250 | 144 → 150 | 159 → 164 |
| All-open bsnes, 650 | 144 → 146 | 159 → 163 |
| Mesen 2.1.1 with the open IPL, initial default-RAM runs at 650 | 126 → 140 | 132 → 149 |
| Mesen 2.1.1 with the open IPL and zero RAM requested, 650 | 102 → 110 | 114 → 111 |

Each run compares all 180 sampled viewport images. Every counter has 18
coherent rows and every non-counter tile has the expected pixels. Counts
are complete updates out of 179 intervals. The exploratory build that
also changed PAL yielded mixed results, including a one-update drop on
PAL SGB2 at 650 fields in bsnes, so the exported change is NTSC-only.
Repeated default-RAM Mesen launches vary even for the same image. The
explicit zero-RAM runs still give mixed NTSC update counts. The observed
row recovery supports the change independently of the cadence counts.

The cadence checkers can also verify the default border on every sample.
All eight board, region and emulator combinations pass at the 650-field
settle point with the recorded default RAM settings. The bsnes counts
are 146/163 in NTSC and 176/177 in PAL, in board order. The new checker
rejects an earlier forced-blank trial on the first sample at bottom-left
pixel `(0,223)`. The 21 Python tests include a border check that detects
corruption on all four sides while allowing the guest viewport to vary.

All 22 focused bsnes checks pass on the NTSC images for viewport and
input, startup, menus, commands, masked palettes, borders, LCD recovery,
WRAM transfers, mouse, replay and sound transfers. Both NTSC profiles
also pass viewport, eight-button input and replay in ares v147 with
the open IPL. GBB verifies the disconnected SGB1 serial line in both
regions and reproduces both SGB2 clock-owner exchanges after restoring
mid-byte or during a live viewport DMA.
The four fresh-process battery runs also pass all 16 write, read,
erase and empty stages. Six NTSC cartridge smoke runs with the same
local cartridge hashes show input progression and audible output.
Of 42 timed viewport hashes, 39 match the preceding representative
run. The functional checks admit timing-dependent pictures.

The before/after bus reports, full scanout results and replay reports are under
`build-sgb-portable/cooperative-promotion-v2/viewport-hidden-alias-v1/`.
The NTSC suite manifest SHA-256 is
`d4980465b16c444d2104b15ab83d03983f5cb7c0d5816cc00de4e8f0dba42e0e`.

```sh
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/ntsc-suite sgb1 hidden-alias --open-ipl --hidden-row-alias --timeout 420
python3 -B scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  /path/to/ntsc-suite sgb1 cadence --all-rows --check-border --settle-frames 650
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/ntsc-suite sgb1 cadence-mesen --open-ipl --all-rows --check-border \
  --zero-ram --settle-frames 650 --timeout 420
```

The all-row witness also exposes a separate receiver failure after the
viewport DMA. In Mesen 2.1.1 at observed NTSC SGB1 field 678, the
first two recovery reads copy rows 14 and 15. The next status changes
from `89` to `92`, then to `02`. The latter two values share write
bank 2. The preceding receiver abandons rows 16 and 17 even though their
banks are still available. The final candidate observes `92` at master
clock 242,304,398 and `02` at 242,305,886. It requests row 16 from
bank 0 at 242,306,198 and row 17 from bank 1 at 242,310,908. These are
emulator observations using the open IPL and the authored counter
cartridge. The public ICD description documents a saturated row 17
during VBlank. [ICD2 status and readout](https://gbdev.gg8.se/wiki/articles/ICD2#Registers).

The receiver uses the explicit row 18 as the recovery head when it sees
that value. If only the row bits change while the write bank stays the
same, it can finish the two retained rows before returning to row zero.
Bank reuse during DMA still rejects a copy. The staged frame becomes
ready only after all 18 rows complete. Screen transfers keep their
existing last-row rule. The optional decimal builds move two routines
later in the same bank to keep the cartridge-facing addresses fixed.
The full configuration contract exercises both regions with a full
local shade table, 256 overrides, presets and a custom palette.

| NTSC all-row capture | SGB1 control → updated | SGB2 control → updated |
| --- | ---: | ---: |
| All-open bsnes v115, settle 250 | 142 → 146 | 155 → 159 |
| All-open bsnes v115, settle 650 | 135 → 140 | 154 → 157 |
| Mesen 2.1.1 with the open IPL, settle 279 | 126 → 129 | 134 → 142 |

The PAL counterparts present 174/178 distinct updates in bsnes at
settle 250, 174/176 at settle 650 and 174/175 in Mesen at settle 279,
in SGB1/SGB2 order. The preceding PAL counts at settle 250 in bsnes
are 174/177. In Mesen they are 177/173. The capture phase shifts
between builds. The PAL results establish full pixel coherence
throughout the sample. Both PAL and NTSC boards reproduce 15 timed
DSP writes after in-memory state restore in Mesen with the open IPL.

Each run compares all 180 scanout samples pixel for pixel. It measures
complete visible updates even when a repeated field retains a coherent
picture. The private SGB1 comparison requests 48 full uploads in the
same 48-field trace window. Its field-678 sequence selects the first
retained bank after lifting forced blank at line 260 and requests its
final row at 242,304,056. The remaining throughput gap includes a
separate write-bank deadline. For example, on the old portable image
in field 650, row 4 becomes the active write bank during its read and
the receiver rightly discards it. Resolving the alias leaves that
deadline and the blanking schedule in place.

With the later `2c2b6c9` images, the same Mesen trace sees 37 SGB1 and
43 SGB2 full-upload requests over fields 650–697. The private SGB1
reference requests 48. In portable SGB1 field 651, row 4 is still
pending when the DMA request selects bank 2 at master clock 232,646,200.
The next status read, at 232,648,888, shows bank 2 being written. The
receiver leaves the row pending and discards the incomplete stage. The
reference requests the matching bank at 232,644,420. Other observed
late requests affect four rows on SGB1 and three on SGB2 in this
window. These are emulator observations of DMA requests and status
reads. They do not measure an exact latch edge on the physical ICD2.
Compressed traces and the input hashes are under
`due-filter/viewport-deadlines/` beside the archive evidence.

Two local trials retained all 18 rows in every sampled bsnes picture.
Moving recovery before the tile-base switch changed the 650-field
settled update counts from 139 to 139 on SGB1 and from 159 to 158 on
SGB2. A shorter first-row path gave 146 and 161 in that window,
and 153 and 157 after 250 fields, against 148 and 156. In Mesen,
the shortened path requests 36 full SGB1 uploads in the matched trace
window against 37 on the current firmware. Its slowest first recovery
still misses row 4 in field 651. The trial moves that particular full
upload 684 master clocks later and the row request 310 clocks later.
The reduced setup time did not absorb the change in starting phase.
Both trials remain outside the distributed firmware.

A separate early VBlank dispatch trial checks for a completed picture
before the ordinary host poll. It takes the early path only with no
pending packet, sound transfer, display edit or manual input sequence.
It preserves the normal upload and row validation. The 250-field
settled bsnes samples rise from 148/156 to 151/161. At 650 fields
they rise from 139/159 to 145/159. In the 48-field Mesen window,
SGB1 requests 40 full uploads against 37 and the logged late row
reads fall from five to two. The row-4 request in field 651 moves
464 master clocks earlier and still encounters bank reuse. This supports
reducing work before the full upload, with exact DMA and controller
ordering still subject to qualification. The isolated patch, manifests,
trace and cadence results are under `viewport-deadlines/early-vblank-dispatch/`.

The candidate retains the ordinary poll whenever the SPC handshake,
attribute work, a packet or a display operation is pending. The 25
observed early-path requests on SGB1 use a complete 5,760-byte stage
and commit the tile base after the DMA. The same candidate trace has
39 full requests and three late rows across 48 fields. At 250 and 650
settling fields in bsnes, SGB1 reaches 151 and 145 updates. Its matched
control reaches 148 and 139. SGB2 reaches 160 and 159 against 156 and 159.
All samples have 18 coherent rows. The PAL suite is byte-identical.

The longer Mesen run finds a phase-dependent regression. After 279
settling fields SGB1 moves from 120 to 133 updates and SGB2 moves from
130 to 129. After 650 fields SGB1 moves from 121 to 104 and SGB2 moves
from 106 to 100. Every sampled frame remains coherent.
The early-dispatch patch stays outside the production source. Eight
Libretro functional checks still pass on the candidate, including
input, mouse, LCD recovery, display and cartridge transfers, and audio.
The GBB serial witness completes on both boards and replays the
SGB2 exchange with each clock owner. Those checks establish
functionality for these cases. They leave the cadence regression visible.
The exact candidate patch and reports are in
`viewport-deadlines/early-vblank-candidate/`.

```sh
trace_dir=build-sgb-portable/echo-compound-v1/post-enable-mixer/guarded-inhibit/due-filter/viewport-deadlines/early-vblank-candidate
python3 -B scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  "$suite" sgb1 cadence-650 --all-rows --settle-frames 650
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  "$suite" sgb1 mesen-cadence-650 --all-rows --open-ipl --settle-frames 650 --timeout 420
python3 -B scripts/check_sgb_portable_vblank_path.py \
  "$trace_dir/sgb1-mesen-path.csv.gz"
```

The bounded Mesen regression checks the consecutive 320-byte DMA
requests for rows 16 and 17 on either side of the alias, using the
unchanged counter cartridge. It also checks the selected banks.
Use the full-pixel cadence checker to qualify the rendered viewport.
The before/after traces, trial patches and exact-image reports are in
`build-sgb-portable/viewport-row-deadlines-v1/`.

A later NTSC trial uses the existing split publish path when a second
complete frame is waiting in WRAM. The shorter first DMA gives the ICD
write head time to advance before the tail publishes. On `655a940`, the
matched all-open bsnes sample after 250 fields drops from 147/152 to
145/150 distinct updates in SGB1/SGB2 order. After 650 fields it changes
from 141/156 to 140/156. All samples preserve coherent rows. The trial
remains separate from the firmware. The patch and matched reports
are under `cooperative-promotion-v2/viewport-short-tail-trial/`.

A separate retained-stage experiment uses the proof that row 17 was
previously copied to qualify recovery at a suspected wrap. The same
250-field controls change from 147/152 to 146/154, and the 650-field
controls change from 141/156 to 145/157. All pictures stay coherent in
bsnes. The mixed result and small gain leave the committed receiver
in place. The patch, image hashes and reports are under
`cooperative-promotion-v2/viewport-retained-resume-trial/`.

The ordinary-poll trial recovers a skipped visible row while its bank
could still be retained. Screen transfers and the VBlank alias keep
their established paths. In bsnes with `4fc0875` as the control, all
180 full-pixel samples per run stay coherent. At the 250- and 650-field
settle points, both NTSC boards and PAL SGB1 reproduce all counters
exactly. PAL SGB2 drops from 176 to 174 updates at the 250-field point
and stays at 176 at the 650-field point. This does not support changing
the receiver. The patch, image checksums and paired counter reports
remain in `cooperative-promotion-v2/viewport-poll-skipped-row-trial/`.

A later NTSC trial runs the first half of a complete upload before
line 226, recovers retained ICD rows, and resumes the second half if
the beam is still before line 243. It uses the existing two-field
fallback when the tail cannot fit. All 180 samples in each run are
pixel coherent. Against `62a4775`, the 250-field results drop from
146/152 to 119/111, and the 650-field results drop from 144/156 to
113/120, in SGB1/SGB2 order. The extra capture time between halves
does not compensate for the deferred commits in this schedule. The
firmware retains its full NTSC transfer path. The exact patch, hashes
and paired reports are in `cooperative-promotion-v2/viewport-early-complete-half-trial/`.

The prearmed-row trial gives ordinary viewport rows a dedicated DMA
channel with a fixed ICD source, bank and WRAM destination port. Each
copy still sets its row length and WRAM address, selects a retained
bank and verifies the write head. Screen transfers keep channel zero.
This tests whether shorter setup can recover otherwise missed rows.

| Checker and settling fields | NTSC SGB1 | NTSC SGB2 | PAL SGB1 | PAL SGB2 |
| --- | ---: | ---: | ---: | ---: |
| bsnes v115, 250 | 146 → 146 | 152 → 152 | 174 → 177 | 176 → 179 |
| bsnes v115, 650 | 143 → 148 | 157 → 156 | 176 → 177 | 175 → 178 |
| Mesen 2.1.1 with the open IPL, 279 | 127 → 119 | 127 → 134 | 173 → 171 | 174 → 167 |

Each pair uses the same authored cartridge and counts complete updates
over 179 intervals. All 24 runs verify 180 complete pictures. The PAL
bsnes gains reverse in Mesen. NTSC SGB1 also loses eight updates in
Mesen. The firmware keeps the existing receiver. Exact inputs, the
patch and reports are in `cooperative-promotion-v2/viewport-prearmed-row-dma/`.

The later NTSC trace on `92141f32` records two distinct limits. In
Mesen's field 660, SGB1 starts a full viewport DMA on line 226 at
master clock 235,813,150 and switches the tile base on line 261.
Recovery requests guest row 6 from bank 2 at 235,862,562. Its next
ICD status read observes the same bank as the write head. Across
fields 650–697 the trace records six such reclaimed reads per board.
An earlier VBlank poll shifts the full transfers principally to
line 225. In bsnes it still delivers only 146/154 updates after
650 settling fields, against 148/156 on the controls.

An isolated NTSC trial starts two half-viewport transfers under
forced blank and services at most one retained ICD row between
them. bsnes then presents 172/171 updates after the same 650-field
settle. The 18 viewport rows remain coherent, but the full-screen
startup and menu tests catch a black pixel at the bottom of the
border. Delaying forced blank to the last visible line's HBlank
gives 166/167 updates in bsnes and 109/121 in Mesen. The Mesen
controls give 101/110 in the same window. In the revised schedule,
Mesen observes some 52,644-clock transfers clear forced blank on
line 1 or 2. The full-screen tests catch top-border corruption in
menu, LCD recovery and cartridge transfer checkpoints.
Neither schedule is included in the exported firmware.

Three follow-up trials bound the tail or reduce the midpoint work.
With a conservative beam check before the optional row, bsnes presents
151/156 updates after 650 settling fields, and both menu checks pass.
Prearming both halves and deferring a late tail to the next field
delivers 123/119 updates. Using a dedicated ICD row channel and
rejecting the early path once VBlank begins delivers 155/157 in
bsnes and 120/109 in Mesen. Both bsnes menu checks pass on the
dedicated-channel trial. The latter Mesen result loses one SGB2 update
against the matched control. These trials remain separate from the
firmware.

The patches, input manifests, full-pixel reports and bounded
Mesen CSV traces are in
`build-sgb-portable/cooperative-promotion-v2/viewport-queued-wrap-v2/`.
The next schedule has to qualify both the ICD bank lifetime and the
SNES beam deadline while preserving the previous visible tile set
until all 5,760 bytes have reached the inactive set.
[ICD2 timing](https://gbdev.gg8.se/wiki/articles/ICD2#Timing) ·
[SNES scanlines and VBlank bandwidth](https://snes.nesdev.org/wiki/Timing).

On the full-tie-history checkpoint, a new NTSC trial starts both halves
on the first available blank field and permits one 320-byte ICD read
between them. The 48-field SGB1 Mesen trace issues 14 midpoint reads.
Only three same-field tail requests occur. In field 650 the midpoint
read starts on line 243 and the guard defers the tail. The horizontal
deadline admits 24 same-field tail requests in its corresponding trace.
Its conservative midpoint guard permits zero intervening reads there.
The trace records 34 tile-base commits, compared with 35 in the control.
These are counts of register writes. The rendered counter series
separately measures distinct complete frames.

| NTSC schedule in bsnes v115 | SGB1 at 250 / 650 | SGB2 at 250 / 650 |
| --- | ---: | ---: |
| Committed full transfer | 140 / 148 | 153 / 156 |
| Early split with line-only guard | 101 / 106 | 102 / 103 |
| Early split with conservative horizontal guard | 135 / 136 | 138 / 146 |
| Early split only with two rows pending | 138 / 141 | 149 / 152 |
| Read a pending row before the full transfer | 129 / 125 | 139 / 142 |
| Shorter retained-row setup after the full transfer | 143 / 146 | 153 / 157 |

All samples above have 180 coherent viewport images. Broader
split guards and a guarded forced-blank tail also fail to recover the
control rate. The default firmware retains its ordinary VBlank
transfer. The new patches, manifests, traces and matched reports are in
`build-sgb-portable/cooperative-promotion-v2/viewport-beam-guard-v1/`.

```sh
suite=build-sgb-portable/viewport-row-recovery
python3 -B scripts/build_sgb_portable.py "$suite"
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  "$suite" sgb1 "$suite-row-recovery" --row-recovery --open-ipl --timeout 420
for board in sgb1 sgb2; do
  python3 -B scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
    "$suite" "$board" "$suite-$board-cadence" --all-rows --settle-frames 650
done
```

PAL gives the plain viewport enough blanking time to run the ICD
receiver between the two 2,880-byte writes to the hidden tile set.
The early prepared path checks the live PPU region, copies the
first half, lets the bounded receiver drain retained rows, then
checks the beam before the second half. It starts the tail only
before line 292. At least 19 complete lines remain on a 312-line
PAL field, with 25,156 master clocks available after refresh for a
23,040-clock payload and setup. If that window closes, the existing
split state keeps the old visible tiles until the next VBlank.
NTSC does not use this path. Mouse and pending controller sequences
keep their existing shorter transfer, and active screen transfers,
settings and other display layers keep their usual ordering.

| All-row capture | SGB1 control → interleaved | SGB2 control → interleaved |
| --- | ---: | ---: |
| bsnes v115, settle 250 | 164 → 173 | 155 → 175 |
| bsnes v115, settle 650 | 164 → 176 | 160 → 177 |
| Mesen 2.1.1 with the open IPL, settle 279 | 159 → 176 | 161 → 176 |

Each run keeps 180 coherent scanout samples. In the corresponding
120-field GBB timing window, fields with both viewport halves
increase from 109 to 118 on SGB1 and from 109 to 114 on SGB2.
The last observed tail request starts at line 256. The visible
scanout still occasionally holds a guest frame, and the achievable
rate depends on guest and host phase. Evidence is under
`build-sgb-portable/viewport-phase-comparison-v1/pal-middle-*`.
Both PAL boards pass the 170-update floor on the rebuilt images.
The same images pass mouse, LCD disable/re-enable, valid and
truncated six-frame score banks, and active upload in bsnes.
Mesen reproduces the startup and button checkpoints after reset
and replays the timed DSP writes on both boards. The NTSC suite
rebuilds byte for byte with this change.

```sh
suite=build-sgb-portable/pal-viewport
python3 -B scripts/build_sgb_portable.py "$suite" --region pal
for model in sgb1 sgb2; do
  python3 -B scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-cadence" --all-rows --settle-frames 250 --min-updates 170
done
```

```sh
for region in ntsc pal; do
  for model in sgb1 sgb2; do
    suite=build-sgb-portable/pan-assign-v2-$region
    python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "$suite-$model-bsnes-cadence" --all-rows --settle-frames 250
    python3 scripts/check_sgb_portable_mesen.py /path/to/Mesen \
      "$suite" "$model" "$suite-$model-mesen-cadence" --all-rows --open-ipl
  done
done
```

| Firmware | SGB1 updates / 179 intervals | SGB2 updates / 179 intervals |
| --- | ---: | ---: |
| Original, private black-box reference after 650 settling frames | 179 | 178 |
| `d71a672` after 150 settling frames | 61 | 60 |
| Guarded full DMA after 150 settling frames | 69 | 67 |

At lines 225–226 the firmware can publish all 5,760 bytes in one DMA. The
bound leaves at least 35 full VBlank lines on NTSC. At 1,324 available master
clocks per line after refresh, those lines provide at least 46,336 clocks
against 46,080 for the payload. This leaves 256 clocks for the bounded setup,
DMA alignment and tile-base switch. The short line still fits. The firmware
checks the high bit of the latched vertical counter so late PAL lines cannot
alias an early NTSC start. [SNES timing](https://snes.nesdev.org/wiki/Timing).

Starting through line 227 in a trial increased the counter rate but corrupted
the bottom rows in the full-picture witnesses. The WRAM queue trial also
overlapped the cartridge's `$7E:B000–BFFF` area and failed the mirrored code
transfer. The released layout keeps cartridge ownership of that area. The
remaining cadence difference includes missed ICD rows while the host is busy
and stays visible in the regression report. [ICD2 row ring](https://gbdev.gg8.se/wiki/articles/ICD2).

Both images passed the strict cadence check with a 64-update floor. The
previous images missed that floor. Both also passed the full-picture
viewport, commands, LCD lifecycle, borders, WRAM and sound-transfer checks
in NTSC bsnes. The separate PAL builds passed viewport, LCD lifecycle and
WRAM on both models. GBB reproduced all five cartridge WRAM markers on both
NTSC images.

The longer DMA could also delay manual mouse serial reads until the SNES
input frame ended. The unchanged one-frame motion fixture reproduced this
on SGB1 after the full-DMA change. When a mouse is detected, both profiles
use the shorter transfer and reserve time for its serial read. The fixture
passes on both profiles in NTSC and PAL. With ordinary gamepad input the
same 64-update floor still passes, at 66 and 67 updates for SGB1 and SGB2.

After publishing a frame and servicing the controller, the firmware can
recover early rows from the four-bank ICD ring. It derives the bank for
each missing row from the current write row and bank. It can recover at
most three completed rows before the write head catches up to the oldest
one, and abandons the attempt if the status changes during DMA setup.
Screen transfers still require a fresh capture. The all-row witness
increases from 66 to 70 complete updates on both boards in NTSC bsnes.
The retail rate remains 179 and 178. The firmware uses the existing
staging area and keeps the cartridge's entire work RAM allocation.
The same build passes 14 NTSC bsnes checks covering viewport, LCD lifecycle,
WRAM, borders, sound upload, mouse and drawing on both boards. The PAL
build passes 8 checks for viewport, LCD lifecycle, WRAM and mouse. All five
cartridge WRAM markers agree in the GBB diagnostic host on both profiles.
[ICD2 row ring](https://gbdev.gg8.se/wiki/articles/ICD2).

The bounded GBB host can record the DMA request clock and register
parameters with `--host-dma-schedule`. This CSV includes one record per
selected channel and caps the run at 262,144 records. The request happens
before DMA alignment and setup. The capture records bus scheduling and can
be correlated with external video. GBB's bounded SNES host has no SNES
pixel renderer.

On the owned all-row fixture both original programs alternate two WRAM
source locations for a full 5,760-byte VRAM upload and request a 144-byte
OAM upload alongside it. Both resume individual 320-byte ICD reads about
50,500–51,000 SNES master clocks later and can read three retained rows
with request intervals around 3,870 clocks. The preceding portable
programs used one WRAM stage and frequently took two VBlanks to publish
a frame. The trace establishes the different schedules without requiring
proprietary ROM content in the test artifacts.

For row-clock comparisons add `--icd-dma-timing` to `--ppu-dma-timing`
in the GBB diagnostic. ICD-to-WRAM bytes then use the same eight-master-clock
DMA slots, setup and refresh accounting as the timing-only PPU channels.
The host still reads every ICD byte at its own timestamp and writes it through
the 17-bit WRAM port. The option leaves the default host and its saved states
unchanged. An authored 65C816 contract checks the read clocks, channel order,
completed byte counts, WRAM wrap and CPU resumption with both destinations
in a single request. The six selected host, boot and audio contracts passed,
as did the 65C816 contract under ASan/UBSan with leak detection disabled.
[ICD2 row DMA timing](https://gbdev.gg8.se/wiki/articles/ICD2#Timing).

On `percussion-due-v2` and the unchanged all-row cartridge, GBB records
complete viewport uploads in 74 and 80 of 150 sampled fields for SGB1 and
SGB2. The original software requests complete uploads in all 150 sampled
fields on each board. The samples begin 30 fields after the first 320-byte
ICD transfer. Field and line numbers are those of GBB's bounded timing
model. They do not establish the originals' physical VRAM write window.
Both original and replacement traces reach their instruction bounds.

```sh
suite=build-sgb-portable/percussion-due-v2
out=build-sgb-portable/icd-dma-timing-repro
mkdir -p "$out"
printf 'GBB SGB input v1\n0 none\n' > "$out/input"
build/gameboy_snes_65c816_apu_trace "$suite/sgb1.program.rom" "$suite/spc700.rom" \
  --sync-gb-sgb1 "$suite/video-rate-all-rows.gb" "$suite/sgb1.boot.rom" \
  --instruction-limit 2600000 --input-script "$out/input" --native-gb-input \
  --ppu-dma-timing --icd-dma-timing --host-bus-timing --core-apu-engine \
  --host-dma-schedule "$out/sgb1-portable.csv"
```

For private comparisons supply the corresponding legally obtained program,
IPL and Game Boy boot images, keep the same cartridge and use a 10,500,000
instruction bound to allow the original startup sequence.

GBB's `$2137` latch now accounts for the two six-clock dots on an
ordinary NTSC scanline. At master clock 1296, `$213C` reports dot 323.
At clock 1315, it reports dot 327. On the 1360-clock line 240 in the
other field, the same clocks report dots 324 and 328 because all dots
are four clocks. The CPU contract executes the latch and both counter
reads for eight clock positions on each line shape. It caught the
old uniform division before the correction. The change is confined
to the reported H counter and leaves DMA and scanline clocks as they
were. [SNES dot and scanline timing](https://snes.nesdev.org/wiki/Timing).

```sh
ctest --test-dir build --output-on-failure -R '^gameboy_snes_65c816_trace_contract$'
```

The replacement now collects the next image while a completed image
waits to be published. One stage is contiguous at `$7E:2000`. The
other holds nine rows at `$7E:A000` and nine at `$7E:F000`.
Starting a screen transfer discards both viewport stages before reusing
`$7E:F000`. The cartridge keeps its documented WRAM, including
`$7E:B000–BFFF` and all of bank `$7F`. The split staging areas can
feed the same VRAM destination through two consecutive DMA channels.
The host changes the visible tile set only after both parts arrive.

The regular gameplay path starts the upload before display edits, with
the same conservative full-transfer scanline cutoff. An ICD row that
arrives near the start of SNES VBlank can wait in the ring while the
ready image uploads. When an upload ends, the host rechecks the ICD
write head and copies at most three retained rows. If their bank is
already being overwritten, it waits for the next row zero.

In the all-row NTSC bsnes witness, the two stages and earlier upload
raise throughput from 70 to 114 and 120 updates out of 179 intervals.
All 180 sampled frames have consistent counters in all 18 rows. The
independently observed retail rates remain 179 and 178. A full upload
that ended after VBlank exposed a missed SGB2 button release. The host
now reads the completed automatic latch even at that boundary. Manual
mouse reads and pending shoulder sequences retain the shorter DMA path.
Both NTSC viewport checks pass with the original input sequence.
The same binaries passed the ares v147 cold-boot and eight-button
viewport check with the open boot trailer. GBB reproduced all five
cartridge WRAM markers for both profiles.
[SNES DMA setup and channel order](https://snes.nesdev.org/wiki/DMA_registers).

The wider bsnes suite caught eight stale pixels in the SGB1 settings
viewport. After a capture position had been invalidated, the DMA
recovery path could infer a wrap from the sentinel `FF` status. Recovery
now requires a previously observed row near the end of the frame.
The unchanged settings witness passes on both boards. The all-row
witness reaches 117 and 120 complete updates with that guard.

The next build prepares the full transfer's source and count in channels
6 and 7 when the viewport becomes ready. Channel zero remains available
for ICD reads. Ordinary play can start the prepared DMA shortly after
VBlank begins. Mode changes and timing-sensitive input can still use the
split transfer path. A full upload now tries to recover the ICD rows
before processing the automatic controller result. GBB's DMA capture
includes the current physical GB line, selected ICD bank and complete
bank mask at the request. The annotated trace shows that the previous
post-upload controller work delayed the first recovered row by several
thousand master clocks on otherwise comparable uploads.

The recovery path handles a late-row ambiguity when the ICD value
saturates through Game Boy VBlank. It advances from a previously
observed row in 14–16 by the modulo-four bank difference. The ordinary
receiver handles a prior observation outside that range. Each recovered
row still rechecks the write head before issuing DMA. This preserves the
capture guard against reusing a stale bank.

The exact NTSC `viewport-prearm-v3` build gives 133/179 on SGB1 and
131/179 on SGB2, with no mixed rows in the 360 checked frames. Moving the
late-row deferral one line earlier reduced the rate on both boards.
Another trial exposed a real WRAM-bank bug in the prearm routine when it
programmed the second channel with zero instead of `7E`. The all-row
witness detected the old and corrupted second half, and both PAL button
checks failed. The final routine explicitly sets the DMA source bank.
The exact NTSC build passes 22 bsnes checks across both boards, including
LCD lifecycle, input, menus, credits, borders, cartridge WRAM, sound
transfers, mouse and framebuffer replay. The bsnes replay still reports
a PCM difference after restoration. The separate PAL images pass eight
viewport, LCD, mouse and WRAM checks, and GBB reports all five expected
WRAM markers on both NTSC images.
[ICD2 status and readout](https://gbdev.gg8.se/wiki/articles/ICD2#Registers).

On the later `drawing-visibility-v1` build, the all-row witness gives
132/179 and 133/179 complete updates. The matching GBB DMA trace shows
viewport uploads interrupted by guest frame boundaries as well as by
ordinary active rows. An experiment admitted a wrap from row 14 and
checked the modulo-four bank progression against the new row. It
retained visual coherence but lowered throughput to 131/179 and 132/179,
with some captured guest counters advancing by three between updates.
The portable source keeps the prior recovery policy. Exact phase,
transfer scheduling and retail frame cadence remain open.

The `viewport-head-retry-v1` build gives the post-DMA recovery loop one
retry when the write head changes while it programs the ICD read. The
loop recomputes the original row's distance from the new write head and
still rejects banks outside the three completed rows. It retains the frame
wrap guard and the check immediately before DMA. A second failed setup
abandons the partial frame. Screen-transfer capture keeps its existing path.

| Settling frames | Previous SGB1 | Updated SGB1 | Previous SGB2 | Updated SGB2 |
| ---: | ---: | ---: | ---: | ---: |
| 150 | 136/179 | 148/179 | 129/179 | 158/179 |
| 650 | 134/179 | 152/179 | 130/179 | 158/179 |

All 18 counters in each sampled frame agree. Some guest frames are still
held or skipped, including occasional three-frame advances. The four
viewport runs include two different points in the relative GB/SNES phase.
All eight NTSC viewport, LCD lifecycle, attributes and border checks pass.
The PAL SGB1 Select-release scanout check has no differing pixels.

The timed GBB SGB2 trace over 120 nominal host fields, starting 60 fields
after the first ICD row request, contains 1,914 ICD row reads before the
change and 2,041 afterwards. None of the selected banks is marked incomplete
at either request boundary. The original trace uses 120 complete viewport
uploads in its corresponding window. The portable trace also uses paired
channels and half transfers, so individual channel counts alone cannot
establish display cadence. Use the independent pixel witness for that.

```sh
suite=build-sgb-portable/viewport-head-retry-v1
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  for settle in 150 650; do
    python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "$suite-$model-$settle" \
      --all-rows --settle-frames "$settle" --min-updates 140
  done
done
```

The NTSC manifest SHA-256 is
`bdbdee9cc9700a29c3b13fd6c5e2ee63013d1c7955aa3b2dc6cd8325eb698fb8`.

```sh
python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  build-sgb-portable/video-rate-guarded-v3 sgb2 build-sgb-portable/rate-sgb2 \
  --min-updates 64
python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  build-sgb-portable/all-rows-witness-v2 sgb2 build-sgb-portable/rate-all-rows-sgb2 \
  --all-rows --min-updates 64
python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  build-sgb-portable/viewport-ring-recovery-v1 sgb2 build-sgb-portable/rate-recovered-sgb2 \
  --all-rows --min-updates 70
python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  build-sgb-portable/viewport-pipeline-v10 sgb2 build-sgb-portable/rate-queued-sgb2 \
  --all-rows --min-updates 100
python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  build-sgb-portable/viewport-prearm-v3 sgb2 build-sgb-portable/rate-prearm-sgb2 \
  --all-rows --min-updates 128
```

## Direct palette and mask commands

The host polls `$6002` and consumes each 16-byte ICD2 latch with one read of
`$7000` followed by the remaining bytes in order. It validates the startup
header and then reads the packet count of ordinary commands from enhanced
cartridges. It consumes continuation packets of unsupported commands.

`PAL01`, `PAL23`, `PAL03` and `PAL12` update four resident palettes and their
shared color zero in SNES CGRAM during VBlank. The display-command fixture
observes palette 0 and shared color-zero changes. The attribute fixture assigns
and checks all four resident palettes.

`MASK_EN` supports all four modes. Freeze preserves the displayed picture
while the Game Boy keeps running. Black and color-zero fill use a solid
tilemap for the viewport. Cancel
resumes capture at a new frame boundary so the visible image cannot switch to
a half-written frame. [Palette commands](https://eldred.fr/pandocs/SGB_Command_Palettes.html)
and [system commands](https://eldred.fr/pandocs/SGB_Command_System.html) define the
packet formats.

An active cartridge mask holds the published game colors as well as the
displayed tiles or fill. Direct and stored palette requests continue to update
the selected colors. Cancel publishes the latest selection on the usual
VBlank path. The host keeps a 32-byte copy of the last published game colors
so a menu palette override can be released without exposing a pending game
palette. This is separate from changing tile palette assignments. An authored
`ATTR_DIV` control under `MASK_EN 1` changes the colors of the held tiles by
assigning them to another existing palette on both original programs.

Both locally supplied original programs were observed through bsnes with
`masked-palettes.gb`. The fixture sends a direct palette, transfers a bank and
selects a stored palette without canceling the mask. Every one of the 360 tile
centers retains the old freeze colors, black fill or old color-zero fill.
Each explicit cancel reveals the stored palette. Both corrected NTSC images
match all 18 reference checkpoints per board, including their initial images.
The preceding firmware fails the full-picture comparison when the first
direct palette is sent during freeze, on both boards in NTSC and PAL. The new
checker also restores a state with an unpublished direct palette, verifies its
held view and cancels the mask again.
All four board and region combinations pass the full-picture check and save
replay with all-open bsnes v115. At this checkpoint the replacement
let the user turn a preset on and off during freeze. The later
[active-mask investigation](#switching-between-active-masks)
tests the shortcut against both original programs.
The exact images also pass a bounded Kirby's Dream Land 2
startup and input smoke check with audible final samples on all profiles.
The focused palette build and suite-checker tests pass 14/14 and 13/13.
The suite now has 852 Libretro cases per region. Each cadence sample after
250 settling fields has 180 coherent images. Distinct presentations out of
179 intervals move from 146 and 152 to 141 and 148 in NTSC, and from 174
and 176 to 174 and 177 in PAL, in board order. The repeat/skip cadence
remains open.
The timed batch reported an SGB1 effect sweep timeout in each region.
Separate exact-image runs pass all 75 effect checks in each region. The
28 neighboring display checks also pass, covering the ordinary palette
and attribute transfers, direct commands, menu policy, still preview,
borders and LCD lifecycle on all four profiles. The focused SGB1 drawing
recovery check passes in both regions, recovering one of sixteen deferred
tiles after freeing one of the 208 occupied mixed-color characters. The
current regional qualification reports are under `qualify-388a26d4-ntsc/`
and `qualify-388a26d4-pal/` in `cooperative-promotion-v2/`.

```sh
probe=build-sgb-portable/cooperative-promotion-v2/mask-lcd-precedence
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$probe/corrected-ntsc" sgb1 "$probe/verified-mask" --masked-palettes
```

The authored cartridge SHA-256 is
`6527fc3d0a95a4e574908efac75b8995a9c44ba0b213551ceb0bca30344e1885`.
The suite manifest hashes are
`477a44fdf085ddf43e372e83956f8dd38d967c5aa87d45b0ae385e33d25f8345`
for NTSC and
`2e3dbd9fec3c69eede57735c5963e1ee4f39df8b91927069ac640afc38f02be0`
for PAL. The local `reference-v2-*`, `corrected-v2-*` and `check-before-*`
reports in the probe directory retain matched checkpoints and baseline
failures. They contain authored-cartridge measurements and file hashes.

Use the build and emulator commands above with a fresh build directory and add
`--commands` to each emulator checker. The checker sends the eight inputs in
order and compares the entire picture after each command and button release.
The colored checks allow up to 24 channel levels for display conversion.

| Button | Fixture operation | Observable result |
| --- | --- | --- |
| Right | `PAL01` | Yellow background and red, green and blue palette-0 shades |
| Left | `MASK_EN 1` | Picture stays frozen when the GB changes a tile |
| Up | `MASK_EN 2` | Only the 160×144 viewport is black |
| Down | `MASK_EN 3` | Color-zero fill |
| A | `MASK_EN 0` | Viewport returns and shows the tile changed during freeze |
| B | `PAL23` | Shared color zero changes to cyan |
| Select | `PAL03` | Palette-0 shades change and shared color zero becomes magenta |
| Start | `PAL12`, empty two-packet `ATTR_BLK`, then `PAL12` | A continuation starting with `MASK_EN 2` is consumed as data. The following palette command changes the backdrop to white and the viewport stays visible. |

### Switching between active masks

The same authored cartridge exposes four differences when switching from
one active mask to another. It starts with a yellow color zero and sends a
direct palette with cyan color zero while masked. These are viewport
observations from bsnes v115 with both locally supplied original programs.

| Transition after the palette request | Original programs and corrected images | Preceding portable images |
| --- | --- | --- |
| Freeze → black | Black | Black |
| Freeze → color zero | Cyan | Yellow |
| Black → freeze | Black | Held tiles |
| Black → color zero | Cyan | Yellow |
| Color zero → freeze | Yellow | Held tiles |
| Color zero → black | Black | Black |

Freeze now keeps the active presentation until a new fill or cancel.
Every color-zero command samples the selected game backdrop, including a
second color-zero command. A separate solid tile color holds that sample
while a menu palette is selected. Palette commands alone leave it intact.
Cancel publishes pending game colors through the existing palette path.
The corrected builds also match the observed repeated fill after a valid
stored-palette load. A separate original-program control found a
user-palette toggle difference during masking. The existing user-palette
controls in `35f29518` still accept the toggle. The reference reports
distinguish those cases from the matching game palette observations.

The unchanged `masked-palettes.gb` runs the full-picture regression on all
four board and region profiles. It covers the six transitions, repeated
color zero, a stored-color refill, the independent menu palette, reset
and save/load with a held fill. Both preceding NTSC images fail at
freeze → color zero. The updated images pass. The reference and original
failure reports are in `cooperative-promotion-v2/qualification-7954cdbf/`
under `build-sgb-portable/`. The exact-image runs are in the adjacent
`mask-switch-qualified/` directory.
The full suite has 864 Libretro cases per region. Its manifest hashes are
`beadb6e9b66268547643d305783af07abc5aa63a578b44280a04fa4a945a4cee`
for NTSC and
`695bd7ca5632ec1ecefbd7ce786e9d5dff3d50ee3ad23dfb406a3c84ed51cd4f`
for PAL.

After 250 settling fields, all 180 sampled frames have coherent pixels.
Complete updates over 179 intervals change from 141/148 to 140/153
in NTSC and from 174/177 to 177/176 in PAL, in board order. The native
SGB host, serial, SNES CPU and audio, and palette configuration selection
passes 6/6. The optional-palette and qualification-runner unit suites
pass 14/14 and 13/13.

```sh
root=build-sgb-portable/cooperative-promotion-v2/mask-switch-qualified
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
git archive 35f29518 scripts tests/fixtures/sgb/portable | tar -xf - -C "$scratch"
python3 -B "$scratch/scripts/check_sgb_portable_libretro.py" \
  /path/to/bsnes_libretro.so "$root/pal" sgb2 "$root/repro-mask-switch" --masked-palettes
```

#### Palette shortcut during an active mask

The original SGB1 and SGB2 ignore the gameplay X shortcut during all
three active masks. A preset selected before masking remains selected on
cancel. A preset request made during the mask leaves the active selection
in place on cancel. X toggles again after the viewport is live, including
switching back to the latest game colors. Both original programs agree on
46 checkpoints using the unchanged `masked-palettes.gb`. The `35f29518`
images match 32 checkpoints per board, and `1cb4648c` matches all 46.
The preset comparisons use each program's own preset colors.

The fix checks the active mask at the gameplay shortcut and preserves
the cartridge-facing entry points. The existing settings-panel behavior
and cartridge palette-priority commands still use their own paths.
All four profiles pass the full-image mask and restore regression.
Both NTSC controls fail on the preceding image at the first ignored
shortcut. The manifest hashes are
`5f39b6dfaf2a07f25038c5338247c86537365aa2f2980447098ce5b167c5bfda`
for NTSC and
`fbe91b850eb5c0f074abc363b4c2770eeca783e1200477bae02a6de6c880686e`
for PAL. All 427 input files per region match the preceding suite except
the two raw programs and their two matching combined images.

The exact images pass cold boot, input and viewport state replay in
Mesen 2.1.1 and ares v147 on both boards in NTSC and PAL using the open
IPL. Ares passes all eight button checks on each profile. Its first
NTSC SGB1 run completes every viewport check and needs process
termination during teardown. The same image and options pass with a
clean quit on retry. The full-pixel all-row witness reproduces the
preceding 180 counter values in all four profiles after 250 settling
fields. The cadence remains 140/153 in NTSC and 177/176 in PAL.

The four board and region profiles pass all 16 fresh-process MBC1
battery stages in all-open bsnes. Two bounded smoke runs on
caller-supplied cartridges also pass. Kirby's Dream Land 2 on
NTSC SGB1 and Tetris Attack on PAL SGB2 each show six distinct
viewport hashes and audible PCM in the last sampled interval.
The smoke reports store only hashes and scalar observations.

The SGB1 effect sweep passes all 75 observations per region with
the longer wall limit. The earlier regional qualification attempt
on `35f29518` reaches its 600-second limit during that sweep while
competing with other runs. Its logs are preserved separately.

Mesen's `--mask-replay` exercises the feature through the original
cartridge fixture on all four profiles with the open IPL. It saves
after a cyan fill has been frozen, then verifies the ignored X
shortcut, cancel, and resumed X shortcut. All eight captured
checkpoints pass per profile, with byte-identical pictures on the
three replayed checkpoints. The preceding NTSC SGB1 image fails the
two checks after cancel. The 15 qualification-runner unit tests pass.

A separate stock-bsnes comparison starts from a saved neutral state
for each button. The two original programs respond to L+R in live,
frozen, black and color-zero modes. The full picture changes in all
eight chord observations. Tile-center samples alone can miss the
change. The original programs ignore X under all three active masks.
The `mask-menu-full-reference-*.json` reports keep the input hashes and
picture comparisons.

Results and hashes are in `mask-toggle-qualified/` under
`build-sgb-portable/cooperative-promotion-v2/`. The independent
`mask-user-palette-reference-*.json` and earlier portable reports are
in the adjacent `mask-switch-qualified/` directory. The broad Libretro
qualification has a separate checkpoint under `qualify-1cb4648c/`.

```sh
root=build-sgb-portable/cooperative-promotion-v2/mask-toggle-qualified
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$root/final-pal" sgb2 "$root/repro-mask-shortcut" --masked-palettes
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  "$root/final-pal" sgb2 "$root/repro-mesen-mask-replay" --open-ipl --mask-replay
```

## Direct tile attributes

The host assembles up to seven ICD2 packets before applying a command.
`ATTR_BLK` assigns palettes to the interior, edge and exterior of rectangles.
`ATTR_LIN` assigns rows and columns in packet order. `ATTR_DIV` divides the
viewport along either axis with a separately colored dividing line.
`ATTR_CHR` walks the viewport in row or column order using packed two-bit
palette IDs. The decoder bounds coordinates and packet data reads.
[SGB attribute command formats](https://eldred.fr/pandocs/SGB_Command_Attribute.html)
describe these commands.

The host edits the palette bits of a WRAM tilemap and uploads it during a
dedicated VBlank. The map can be updated while the screen is masked and the
next visible image uses those attributes. Tile data uploads use their own
VBlanks. The separate black mask tilemap retains its palette selection.

Add `--attributes` to each emulator checker and choose a new output directory.
The eight-step fixture covers all four palettes, both split directions,
overlapping rows and columns, rectangle edges and interiors, a rectangle
record that spans packets, all 360 viewport tiles in six packets, vertical
traversal across a column boundary and truncated data. The checker compares
the whole SNES picture after each input.

#### Attribute dividers beyond the viewport

The supplied divider coordinate can lie beyond the last visible column
or row. Both local NTSC reference programs then use the above-or-left
palette for every visible tile. A divider on the final column or row
still applies the boundary palette to that edge. The replacement keeps
the packet's full coordinate and uses its bounded 20×18 comparison
to select the color on each tile.
[Pan Docs attribute commands](https://eldred.fr/pandocs/SGB_Command_Attribute.html).

The authored `attribute-divider.gb` tests coordinates 19, 20 and 255
for columns and 17, 18 and 255 for rows. It resets the tile attributes
before each split and uses distinct shading on the two sides and at the
boundary. Its SHA-256 is
`0b1bbbef2e7c2b1629e58df84516caf8bd7f49fa704873f88d5e5e8559ad0cae`.
Stock bsnes v115 with either local original agrees at all 360 tile
centers for each of the six splits. The preceding `83a9d2d2` programs
fail the first offscreen split on all four profiles. The new images
pass the whole display check after press, release and reset. The
ordinary attribute and clipped-rectangle controls also pass on both
boards and regions, for 12/12 focused checks in all-open bsnes.
Ares v147 additionally passes cold boot, all eight forwarded inputs,
viewport replay and clean quit with the open IPL on all four profiles.
Mesen 2.1.1 with the open IPL also passes viewport and timed DSP
replay on all four.

The exact regional suites and reports are under
`build-sgb-portable/cooperative-promotion-v2/attribute-divider-edge/`.
The manifest SHA-256 values are
`68a46f1a5cb421c30ddca5b93dc99bf2045a9dc607aaf072a46d9604d3d19153` and
`61fe7e23a1345a92c9498e75e452833d6dcd9831eef3989e4267a1f0c1b66aec`
for NTSC and PAL. The Libretro inventory now contains 840 cases per
region, including two new divider cases.

```sh
python3 -B scripts/build_sgb_portable.py "$suite" --region ntsc
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$suite" sgb2 \
  "$suite-attribute-divider" --attribute-divider
```

#### Attribute rectangles beyond the viewport

`ATTR_BLK` applies a rectangle to the tiles it intersects. If its right
or bottom edge lies beyond the viewport, the last visible column or
row can still be interior. A rectangle wholly outside the viewport
can apply its outside palette to all 360 tiles. The previous firmware
discarded these records before checking the individual cells.

The receiver now keeps the supplied bounds while walking the fixed
20×18 grid. This preserves the difference between an edge and an
interior clipped by the viewport. The receiver still rejects inverted
bounds. Inverted and degenerate rectangles are outside this change.

The `attribute-bounds.gb` fixture tests each clipped edge alone,
both edges together, an entirely outside rectangle and far
coordinates of 255. An in-range rectangle verifies that its right
edge still takes the edge palette. The checker verifies the full
display after each press and release and at reset. The fixture
has SHA-256
`a8d24d0d2bfbb54ae485dbe4cd3558c8a83e6f72800fe65e6e53af0a0cc1a055`.
Both local NTSC references in stock bsnes v115 agree at all 360 tile
centers in each of the seven stages. The reference's scanout differs
within tile rows, including before the first test rectangle. This
observation qualifies the tile palettes. The all-open checker compares
every pixel on the replacement.

The `96283f70` versions fail the first clipped rectangle in all
four board and region profiles. All four `1dcd39e0` profiles pass the
complete display sequence. The mixed sample, score and instrument
regression also passes on all four. Ares v147 passes cold boot, all
eight inputs and viewport save-state replay with the open IPL. Mesen
2.1.1 passes viewport and live effect replay with the open IPL across
the four profiles. The 180-field all-row bsnes cadence series match
`96283f70` exactly on both boards and regions. The reports, cartridge and exact
regional suites are in
`build-sgb-portable/cooperative-promotion-v2/attribute-rectangle-bounds/`.
The full-suite manifest SHA-256 values are
`01e3e03e0f7d16a1731d1b7235ec897b898a7c138054cb0251682af85be5ceca` and
`f07f24e8b2693df04fcace02ba1f74768e17c566fda214070ca1c654d28b7e36`,
in NTSC/PAL order.

```sh
python3 -B scripts/build_sgb_portable.py "$suite" --region ntsc
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-attribute-bounds" --attribute-bounds
```

An edge probe also checks end-of-screen traversal separately from ordinary
row or column wrapping. It modifies the authored attribute cartridge to
request four palette-1 cells from column 18, row 17 in row order, then four
from column 19, row 16 in column order. Each request changes the final two
cells along its path. The sampled cells at the top and left of the viewport
retain their previous colors. Both local original programs in stock bsnes
v115 and the two `4148df24` NTSC images in all-open bsnes agree at every
sampled position. This supports stopping at the end of the viewport.
The derived cartridge SHA-256 is
`15f9057e21abaa56de6fd6af50c509a75b57ca128818a87a42665c9a860714c6`.
The authored cartridge, the probe and its eight sampled RGB values per
checkpoint are under `cooperative-promotion-v2/attribute-screen-wrap/`.

## Cold-boot checkpoint qualification

| Emulator | SGB1 | SGB2 | GB boot source |
| --- | --- | --- | --- |
| ares `147+dfsg-3`, Ubuntu x86-64 | Cold boot, exact shade frame, 8/8 press and release | Cold boot, exact shade frame, 8/8 press and release | Supplied GBB trailer |
| Libretro bsnes `115`, Linux x86-64 | Cold boot, exact shade frame, 8/8 press and release, reset | Cold boot, exact shade frame, 8/8 press and release, reset | Core's embedded routine |

The same `.sfc` files were supplied to both emulators. The ares executable
SHA-256 was `1fa0db27109a1531de5d80f36132100be42745ccc78a0c2e9d496934ef438323`.
The bsnes shared object from the Libretro buildbot had SHA-256
`65ce563f6f16a6e72f0c6b8ddf58b7e0be1e65656a392b956f55aa8072bde345`.
With the SGB1 bootstrap substituted in the unchanged SGB2 program image, ares
showed the SGB1 marker and failed the expected SGB2 comparison at `(48,40)`.
bsnes still showed the SGB2 marker. This distinguishes supplied-bootstrap
execution from emulator-owned startup. Neither test requires original Nintendo
ROM files on disk. Neither exercises the external SPC700 IPL.

A second build reproduced all eight binary files byte for byte. All eight
selected existing GBB boot, IPL, prototype and transfer CTests passed. The
external checks and build tools remain opt-in for this milestone.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `7cba814edb3b3644afcdef262a86b47f8f739a576bd3472697404ad3100b099a` |
| `sgb2.sfc` | `82fa4907ddd0022c5f5761d9503623deed6b04397e5f5b60d7695526f5433a5a` |
| `viewport.gb` | `6308294368d7eebdd535a7a80a36563fec9874fb927e747cd321523663287597` |

## Display command qualification

The same ares and bsnes builds passed the unchanged viewport fixture and all
eight command steps against both SGB1 and SGB2 images. bsnes also reset the
command fixture to the initial grayscale picture. The cold-boot program fails
the new fixture at its first `PAL01` command and leaves the backdrop white.
The updated images and both fixtures rebuild byte for byte.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `c9b98dbcafbd798cea2acf6ce8b84dedea8f82f3f534731a920deda053efd649` |
| `sgb2.sfc` | `e9645b914d996d259943bfe11248f8b1964be5a99a1cee3efd00c525a0dfccde` |
| `display-commands.gb` | `ec10c1c3d74d8ee48c05dbb1a1ddb457f02e73a98b47f02ec8d689b0fb45c873` |

References describe the [ICD2 hardware interface](https://gbdev.gg8.se/wiki/articles/ICD2),
[SNES DMA](https://snes.nesdev.org/wiki/DMA_registers), and
[Libretro bsnes subsystem](https://docs.libretro.com/library/bsnes/#super-gameboy).
The external emulators run the firmware as black boxes. Their implementation
code is independent of the replacement sources.

## Tile attribute qualification

Both ares and Libretro bsnes passed the viewport, display-command and
attribute fixtures on both models. bsnes reset each fixture to its initial
grayscale picture. The previous display-command firmware fails the
vertical-split check in bsnes at pixel `(88,40)`. Two builds reproduced all
ten binaries byte for byte.
The boot images, IPL, viewport fixture and display-command fixture retained
their previous bytes. Six existing GBB boot, build and IPL CTests passed.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `2c771a6137340b68f11d750b6b88ba914246836cb6169a71087906f8263b062a` |
| `sgb2.sfc` | `0a7cfb04012c5edf4e2c01c5b1fe2a658aff59f8ec5060773f317420dc3ab94c` |
| `attribute-commands.gb` | `de0ee026db68827e0e85193a3b4d15b8e700d5683ef5c188cc7522ffb4482bff` |

## Stored palette transfers

`PAL_TRN` arms a 4 KiB read from the ICD2 display stream. The reader starts
at the next observed Game Boy row zero and reads the first 256 tiles in
order. It reads twelve complete tile rows and sixteen tiles of the thirteenth.
It writes to WRAM while preserving the visible SNES tile set. It can read with
the mask active and keeps an incomplete transfer unavailable to `PAL_SET`.
The replacement uses one complete set of rows. The timing of the original
firmware's [documented five-frame transfer window](https://eldred.fr/pandocs/SGB_VRAM_Transfer.html)
still needs independent qualification.

`PAL_SET` selects four of the 512 stored palettes by nine-bit index. The first
selected palette supplies the shared backdrop. Colors are published during
VBlank once the explicit mask is clear. Bit 6 can cancel the mask. Bit 7
requests a stored attribute file.
A reset invalidates the stored palettes, and `PAL_SET` before a completed
palette upload preserves the current colors. Its mask-cancel bit still
applies before the first upload. The preceding replacement returned
before processing that bit and could leave the viewport black.
See the [palette command formats](https://eldred.fr/pandocs/SGB_Command_Palettes.html).

Both opaque original programs respond to `PAL_SET` with bit 6 set
after a black mask and before any palette upload. Each resulting viewport
hash matches the same program's explicit `MASK_EN 0` control. The previous
portable programs retained their masked hash. The authored palette fixture
now checks a black viewport during the request interval and exact
restoration after `PAL_SET`, including after reset. It then runs the
existing stored-palette, mask and attribute checks. The local black-box
report is `sgb-absent-palette-mask-observation.json`. The expanded
`palette-transfer.gb` hashes to
`f9b841dd6d2fa76d3b83b779b74ce1b3723e7d4a46d714107cc9e35343ed2ad6`.
The full-suite NTSC and PAL manifests hash to
`d37f144db1826acd4cd93baa86420154f5edda9a596557411596eb234247b83a`
and `a73712347fdac0e624d8c4345e759bde5fd9c1fa6e3cd138362c452bd2c09bb3`.
Both preceding NTSC programs fail at the same unmask checkpoint with
this cartridge. The updated programs pass the complete palette-transfer
test on both boards in NTSC and PAL with all-open bsnes v115.
All 12 palette-transfer, attribute-file and direct-command checks pass
across the same four configurations.
The pinned NTSC shard 2/32 passes 17 of 17 cases from the new 524-case
inventory in `palette-unmask-v1-shard2/report.json`.

Add `--transfers` to each emulator checker and use a fresh output directory.
The eight-step fixture tests selection before the first transfer, a changed
Game Boy tile during a freeze, exact selection of indices 0, 40, 257 and 511,
reordering, mask cancellation, replacement of a bank under the black mask
and a transfer with the mask off. It varies palette entry zero across stored
palettes to distinguish which slot supplies the backdrop. Libretro also
checks that the uploaded palettes become unavailable after reset.

The previous firmware passed the first three steps and failed the first
`PAL_SET` after an upload in bsnes. The top-left backdrop pixel remained
white where the selected palette called for yellow. The new images passed
all 16 combinations of emulator, model and fixture. Two builds reproduced
all eleven binaries byte for byte. The previous fixtures, boot images and
IPL retained their prior hashes.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `9db9a6bc311ec8a31f152ba90d7edcdef14e217cd31db5deacfbc9b99a952242` |
| `sgb2.sfc` | `db07f51fcde817c08699463757469a8c9f5caa58bc4f6b6067aef865c5ea690c` |
| `palette-transfer.gb` | `171c5d05d7519132350bf828a094e84badf5dcd5f5f7edf551c5ba2f7e0f78d8` |

## Stored attribute files

`ATTR_TRN` uses the 4 KiB screen reader and has a separate WRAM destination.
Each of the 45 stored files occupies 90 bytes, with five packed bytes per
viewport row. The remaining 46 transfer bytes do not belong to any file.
Completing an upload leaves the visible tile attributes alone until the game
selects a stored file. Reset invalidates the store. [Attribute file formats](https://eldred.fr/pandocs/SGB_Command_Attribute.html#sgb-command-15--attr_trn).

`ATTR_SET` replaces the 360 tile palette assignments and can cancel the mask.
The low six bits select the file, with valid indices from 0 to 44. An
unavailable or out-of-range file leaves the tile attributes as they were.
`PAL_SET` can apply the same file along with the four selected palettes.
The host processes those changes together before publishing the palette and
tilemap in the next VBlank.

The attribute request also works when only the attribute bank has been
loaded. The host checks palette-bank availability before copying colors,
then processes both the attribute and mask flags. In the previous build,
the missing-palette branch jumped over the attribute flag and only
processed the mask.

The `attribute-only.gb` cartridge selects two distinct live palettes
with `PAL01`, uploads an attribute file that assigns palette one to
the whole viewport and sends `PAL_SET` with its apply flag. Its span
of live RGB555 colors comes from the explicit `PAL01` command.
The portable player preserves those colors until a palette bank is
available. Both original programs in stock bsnes apply an already
uploaded attribute file with the explicit `ATTR_SET` control.
Their following `PAL_SET` with no initialized palette bank also
changes the palette colors, with different final sampled colors by
board and cartridge sequence. That unsupported palette-bank input
does not establish a stable reference palette. The portable check
tests the attribute flag with defined live colors and keeps the
existing deterministic handling of unavailable palette data.
[PAL_SET flags and palette-bank prerequisites](https://eldred.fr/pandocs/SGB_Command_Palettes.html#sgb-command-0a--pal_set).

The full-viewport witness checks before the apply, after the apply,
after a separate `ATTR_SET` and after reset. Its cartridge SHA-256 is
`2e33f091cf26e6bd6e99af8291af634dca0379b666ccb4aac2b2549ddfa0e049`.
All four preceding images fail at the first viewport pixel after
`PAL_SET`. The updated images pass all four new checks and the eight
existing attribute-file and palette-transfer controls in all-open
bsnes. Mesen 2.1.1 restores the live-effect witness and reproduces all
15 timed DSP writes on each of the four profiles with the open IPL.
Ares v147 passes cold boot, eight button press and release pairs,
viewport replay and clean quit on each profile using its open IPL.
The extracted archives reproduce the attribute-only checks. All 180
bsnes scanout samples per profile have coherent rows, with 146/152
distinct NTSC updates and 174/176 distinct PAL updates after 250 fields.
GBB reproduces SGB2 serial transfers and mid-byte replay over viewport
DMA with both clock sources in both regions.
The native palette build and all four score-replacement regression
groups pass on the final source.
The original comparison and the before/after runs are in
`build-sgb-portable/cooperative-promotion-v2/pal-set-independent/`.
The full suite manifest SHA-256 values are
`d04e50c9a5baa4936e929bd4a156b57d18465bcf8e0b45c3c4ac5037e3014e21`
for NTSC and
`18c0b5f5e49d5dd9e28224dd98a0b7662da1dea86f87b3a84106c6e60480096c`
for PAL.

The expanded 822-case regional matrices are tracked in
`qualify-1b6a1270-ntsc/` and `qualify-1b6a1270-pal/`, alongside the
unchanged reports from prior builds.

```sh
suite=build-sgb-portable/cooperative-promotion-v2/pal-set-independent/suite-ntsc
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-attribute-only" --attribute-only
```

Add `--attribute-files` to each emulator checker and use a new output
directory. The fixture checks selection before upload, transfer under a freeze
without changing the visible tilemap, files 0 and 44, rejection of index 45
and an invalid packet count, mask cancellation, replacement under a black
mask, and preservation of the map when `PAL_SET` selects only palettes.
The bsnes checker also tries selecting a file after reset and before
re-uploading it.

The previous firmware failed at the first selection of file 44. Pixel
`(48,40)` stayed red where the stored file called for yellow on SGB1 in
bsnes. The updated images passed all 20 combinations of emulator, model and
fixture, and all eight selected GBB firmware tests passed. Two builds
reproduced all twelve binaries byte for byte. The previous fixtures, boot
images and IPL retained their prior hashes.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `736c3583867b85a1f69084f5d74de64f5a40a2a3515bcbe39254716a5e0e025c` |
| `sgb2.sfc` | `7476687fb37ae3d99002cf59962b23189c329b14a3ac71a361c11217730224ef` |
| `attribute-files.gb` | `c476a5ad23ac905c24ec8d3511f2c1a7e7d1c6cf980ae6acf683ff1bcc7d21f4` |

## Game-supplied borders

`CHR_TRN` supplies either half of the 256-tile, 4bpp border. `PCT_TRN`
supplies the map and three RGB555 palettes. Both use the shared screen reader.
Mode 1 puts the border on BG1 and the viewport on BG3. Border pixels with
color index zero expose the viewport or backdrop. Other border pixels can
cover the viewport, including while it is masked. [Border command formats](https://eldred.fr/pandocs/SGB_Command_Border.html).

The host retains the last complete transfer for each tile half and the map.
It uploads changed tiles into an inactive VRAM tile set over four VBlanks,
then publishes the map, palettes and tile base together. An uninitialized
half is transparent. Map-only changes use a single VBlank, and a pending
border update yields to an active screen capture. Cartridge BG1 starts
one scanline above the viewport. The system border and drawing layers keep
their screen alignment when switching back from the cartridge border.
Forced-blank timing remains outside this qualification.

The two `PCT_TRN` staging banks reserve 2,144 bytes each for the
published map and palettes. The row reader copies the final 224 useful
bytes of row six and follows the rest of the 4 KiB screen transaction
before publishing. Padding rows can advance the capture only through
the normal row-successor checks. This keeps incomplete uploads isolated
and leaves `$7E:D860–DFFF` and `$7E:E860–EFFF` available for firmware
state. [PCT_TRN field offsets](https://eldred.fr/pandocs/SGB_Command_Border.html#sgb-command-14--pct_trn).

The `border-map-storage-v2` build passes both boards' border replacement,
drawing WRAM, sound transfer, rapid sample bank and six-frame score
checks in bsnes v115. Its manifest SHA-256 is
`341c705a2617daec927365f009fd08cbeada796ff32fd2e8b89a1ed117132288`.

The NTSC `game-border-alignment-v1` build matches all 18,288 sampled
border pixels in each of two private SGB2 comparisons after Start and
again after advancing into gameplay. The samples span x=1–254 and
y=2–36 or y=185–221. The preceding build differed in 2,141 of those
pixels in Kirby's Dream Land 2 and 10,203 in Wario Land II. A one-line
shift made the earlier crops agree, isolating the vertical offset from
the cartridge's tile, map and palette data. The viewport is outside these
comparisons.

The unchanged `border-commands.gb` with the corrected scanline expectation
fails at the first published map on the preceding build. The new build
passes the full raster check on NTSC bsnes (both boards), PAL bsnes
(SGB2), and NTSC ares v147 (SGB2, including use of the boot trailer).
NTSC attraction and settings checks also pass on both boards. The NTSC
all-row witness gives 135/179 and 134/179 complete updates with no mixed
rows. The NTSC manifest SHA-256 is
`80295f3595f571a036f7e64abbe26247d7812b0de5edbbe9ed5e67b87c8bd88e`.

Add `--borders` to each emulator checker and use a new output directory.
The fixture exercises both tile halves, tile indices 127, 128 and 255,
three palettes, horizontal and vertical mirroring, foreground overlap,
transparency, all four viewport mask modes, and replacement of a displayed
border. Libretro also checks that reset returns to the plain viewport.

The previous firmware failed at the first map upload in bsnes, leaving
pixel `(0,0)` white where the fixture expects red. The updated images passed
all 24 combinations of emulator, model and fixture. Two builds reproduced
all thirteen binaries byte for byte. The previous fixtures, boot images and
IPL retained their prior hashes. All eight selected GBB firmware tests passed.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `c2fe73c75243cab5e37dd6f741cccbb4e60e31d38145ea0a07cfe38d7e560c76` |
| `sgb2.sfc` | `8454800bad28185f6e77baafec142ddc218d038918047bda0416b5e16340da8c` |
| `border-commands.gb` | `cbcd68d00bec20748a348ff4673a3ef916b6ba41f731b7460b627582db22cbab` |

## Multiplayer controller routing

`MLT_REQ` selects one, two or four players through ICD2 register `$6003`.
The original clock divider and run state are preserved. The SNES port 1 pad
is player 1. In two-player mode SNES port 2 can use a standard pad or the first
slot of a multitap. For four players, connect a multitap to SNES port 2 and
use its first three slots. The firmware reads the first two tap inputs from
the SNES autoread registers and clocks the third on the serial port.
Without a multitap, player positions 3 and 4 report released buttons.
[ICD2 controller registers](https://gbdev.gg8.se/wiki/articles/ICD2) ·
[SNES multitap protocol](https://wiki.superfamicom.org/controllers#multi-tap-mp5).

Build the suite with `python3 scripts/build_sgb_portable.py build-sgb-portable/multiplayer`.
Use the Libretro checker with `--multiplayer` and a fresh output directory.
The owned cartridge draws eight button markers and a JOYP ID marker for each
player. The checker exercises one, two and four-player modes with a direct
pad and with a multitap on port 2. It also checks simultaneous held buttons,
release, the unused controller request value, and reset.

The previous firmware failed at the two-player step because it did not
forward port 2. A 65C816 width conversion discovered during integration
also affected the controller translation table, so the viewport fixture
was rerun for both models in both emulators.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `9f58a4b43bb21bd51475d969e3b9a592c399f3db9dca19cb0ef4cb5816994177` |
| `sgb2.sfc` | `fb7f3fa68c234d423ab7ad1f4e769324cad4d56fb9b0438d9964f19c5979342a` |
| `multiplayer.gb` | `2298377b7d77e5f4da7ae222942f38616533c9dff1743f38df94ade4e45e9e62` |

### Original-program controller comparison

The reference runs use stock bsnes v115 with the two locally supplied
NTSC programs and their matching GB boot images. Both portable regions
run with the replacement boot images and IPL. The comparisons use the
same authored cartridge above.

The direct-pad and multitap sequences each request one, two and four
players, verify held and released buttons, return to one player and
reset. With no multitap, both original programs give the third and
fourth players JOYP IDs in four-player mode and report their buttons
released. With the tap connected, both route its second and third
slots to those players. The original programs also select four players
when the cartridge sends the reserved argument `2` from one-, two- or
four-player mode. `50586211` ignored the request, so the earlier
after-four test could pass without exercising the mode change. The
expanded sequence observes both new transitions and held buttons
in all four slots. The corrected handler normalizes `2` to `3` before
applying the controller mode, preserving the active divider. The
documented selectable modes are `0`, `1` and `3`.
[Pan Docs multiplayer command](https://gbdev.gg8.se/files/docs/mirrors/pandocs.html#sgbcommand11hmlt_req).

The observer checks the centers of the authored tiles and derives shade
indices from the fixture's four static color references. Both programs
can use their own palettes. The local reports keep only decoded JOYP
markers and input hashes. See
`build-sgb-portable/cooperative-promotion-v2/multiplayer-reference-v1/`.
Use an absent report path for each run. The PAL comparison verifies
input semantics against the original NTSC observations.
The preceding SGB1 fails the expanded test on the first new transition.
The corrected images match all 26 original-program observations and pass
all 26 full-picture checks on each board in each region. Only the two
programs and their matching combined images change in each 429-file
inventory. The entry opcodes at `$BBED`, `$C573`, `$C576` and
`$C58D` are unchanged. Manifest SHA-256 values are
`15ca09ec20593608dacead68aafff3c7305e05ddbfdcdfcc6e2ba6fb9e6753d6`
for NTSC and
`b747c39b18a1093e155c3f33c245e3e1f03e2b23771c5092ebb277e0f8b2fbf3`
for PAL. All 15 suite-runner unit tests pass.

```sh
suite=build-sgb-portable/cooperative-promotion-v2/multiplayer-reference-v1
python3 -B scripts/probe_sgb_multiplayer.py /path/to/stock/bsnes_libretro.so \
  "$suite/ntsc/multiplayer.gb" /path/to/local/sgb2.program.rom 2 original-sgb2.json \
  --boot /path/to/local/sgb2.boot.rom
python3 -B scripts/probe_sgb_multiplayer.py /path/to/open-ipl/bsnes_libretro.so \
  "$suite/pal/multiplayer.gb" "$suite/pal/sgb2.sfc" 2 portable-pal-sgb2.json
python3 -B -c 'import json, sys; a,b = (json.load(open(p))["checks"] for p in sys.argv[1:]); assert a == b and len(a) == 26' \
  original-sgb2.json portable-pal-sgb2.json
```

## Resident SPC700 sound

The portable ROM builds the same original SPC700 payload as the diagnostic
audio host. The 65C816 uploads it through the SNES APU ports and arms the
driver after it advertises readiness. The host can still release the Game
Boy and run the display if the IPL or resident driver fails to acknowledge.
Unrecognized effect and music codes leave the current sound and game running.

`SOUND` uses the project's original presets `01–05` on both effect
channels, retrigger `00`, stop `80`, pitch and volume controls, global mute
and fade, and two original resident scores. [SOUND packet format](https://eldred.fr/pandocs/SGB_Command_Sound.html) ·
[Resident driver and asset provenance](sgb-original-firmware.md#original-sound-instruments-and-controls).

Build the suite with `python3 scripts/build_sgb_portable.py build-sgb-portable/resident-audio`
and use the Libretro checker with `--audio`. The cartridge leaves the Game
Boy sound chip silent during the test and sends commands through JOYP. The
checker keeps PCM for each step and checks sustained playback, pitch change,
score playback, stop, decaying effect A, mute and unmute, and reset. The
bsnes run uses the core's IPL. The separately exported open IPL has its own
GBB contracts.

Both models passed the eleven PCM observations in bsnes at its reported
48 kHz output rate. The previous firmware failed at the first sustained
effect, with peak magnitude 1 against amplitude 1048 on the replacement.
Both models also passed the ares viewport and border checks.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `3f9192e1e87ec540a67e6139a046f620e4980675d859bcd08f06badda8aa435a` |
| `sgb2.sfc` | `48a893c6813d291d016674a3a7c20e7e163c3c084feb1f560d386973fdc40eba` |
| `audio-commands.gb` | `11e201a33895c0fd43d5919e78fa7c26016bf062a9e7676ab83498e0afb0fcf4` |

### Resident music selections

The portable driver accepts all fifteen resident SOUND music IDs
`01`–`0F` before a cartridge uploads a score. ID `00` keeps the
current score and `80` stops it. The two existing GBB motifs keep
their pitch and duration and remain writable at their established SPC
addresses for cartridge uploads. IDs `03`–`0F` use independently composed
eight-note phrases, with the same original BRR instrument. The
separate uploaded-score directory and driver keep their own selection
rules. The catalog provides the documented selection range and
playback controls. The replacement phrases have different melodies,
instrumentation and timing from the retail music.
[SGB BGM flags and resident playback](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=184).

On both NTSC boards in bsnes v115, the `--resident-music` witness
measures fifteen distinct two-note pitch pairs. It checks stop between
selections, keep, an invalid request during playback, mute, unmute,
repeat of ID `0F`, a concurrent B effect and quiet output after reset.
In the earlier image, ID `03` is silent after stopping ID `02`.
The resident catalog check also passes with the PAL SGB2 image. Both
NTSC images pass the existing effect, sound-transfer and score-patch
checks. In the first catalog build, the sound-transfer fixture could
no longer replace the first two motifs. Keeping the original table
addresses restores both the low- and high-pitch uploads from that
fixture. A bounded GBB run on both profiles receives all fifteen
selections through JOYP and observes the expected first pitch and KON
on DSP voice 4 for each one.

Two builds reproduce the `resident-catalog-v2` NTSC manifest SHA-256
`37a97ff9219ff9a18923ed2e102adb7f18436bd53de6aa054d1bb12756866ae2`.
The shared witness ROM SHA-256 is
`a0e1fd484dd111ba154b77bea309d7646fb5b4c2b89fdf1cafe7fd4f749a6f39`.

```sh
suite=build-sgb-portable/resident-catalog-v2
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-resident" --resident-music
done
```

## Full effect index range

The portable SPC driver accepts effect A codes `01–30` and effect B codes
`01–19`, with hexadecimal endpoints. The original waveform presets use
authored pitch offsets, gains and BRR samples. A decays and B sustains. Both
can play concurrently and support the documented stop and retrigger codes.
The closely related bounded GBB audio prototype retains its prior binary.
[SOUND command and effect indices](https://eldred.fr/pandocs/SGB_Command_Sound.html).

Run the Libretro checker with `--all-effects` and the `effects-fixture`
build. The GB fixture advances the requested index with each Right or Left
edge, from a fresh reset for each channel. The checker observes PCM for
all 73 individual effects, checks decay or sustain, exercises concurrent
playback and retrigger, and tests silence on stop and on two out-of-range
packets. Both models passed in bsnes 115, along with the prior audio and
sound-transfer witnesses. The GBB host with the open IPL delivered A30
and B19 together and produced 19,588 and 18,993 nonzero PCM samples for
SGB1 and SGB2 respectively. Use `--extended-effects` in the GBB checker
for that case. These checks establish command coverage. Waveform and voice-allocation
equivalence against every original effect remain unqualified.

The original-program trace can now follow the indexed direct-page subtraction
used by the effect sequencer. The GBB SPC700 contract fixes the `SBC A,dp+X`
indexing idle, page wrap and flags independently of firmware. With the new
opcode both original models complete the bounded effect scan. For channel
B, effects 01 and 19 use DSP voice 5, 02 uses voices 4/5, and 03 uses
voices 0/1/4/5 over its first pair of key-on writes. The initial full-register
trace filled its 32,768-event buffer during the A scan. Add
`--sound-keys-only` to an explicit sound event trace to retain nonzero DSP
KON/KOF writes and the first packet marker. This mode reports overflow as an
error. It leaves the existing register, port and envelope trace unchanged.
[SPC700 subtraction timing](https://snes.nesdev.org/wiki/SPC-700_instruction_set).

After a game uploads a native-format score, the portable driver uses the
observed A and B voice masks across the effect index range. It allocates
each effect separately, releases a group's previous voices on replacement
or stop, and leaves a score on a different voice running. The owned
`effects-allocation` case plays a score on voice 6, A19 on voice 7,
then B03 on voices 0/1/4/5. Both original programs allow all three score
key-ons. The previous portable images interrupt the score on voice 6.
The updated images match those voice allocations in GBB and produce
audible music and effects followed by a silent stop interval in bsnes.
The replacement uses authored waveforms and a combined group key-on.
The originals can stagger the voices in a group and change their
envelopes independently over time.

The startup driver also uses the observed voice groups, so cartridges
that only send `SOUND` get the same allocation. Both portable drivers
share the DSP register writer and voice masks. Retriggering a group
clears the key-off for its retained voices, while switching to a smaller
group releases the dropped voices. The resident mute/unmute and score
upload witnesses still use their original PCM assertions. The diagnostic
prototype continues to reproduce its existing image byte for byte.
GBB's key trace verifies all 146 effect/model combinations through the
resident path. Both audio and score-upload PCM checks pass in bsnes.

```sh
python3 scripts/check_sgb_portable_effect_voices.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/resident-effects-voice-release \
  build-sgb-portable/resident-effect-traces
```

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/effects-voice-final \
  build-sgb-portable/effects-voice-dsp --effect-allocation
```

## SPC700 screen transfers

`SOU_TRN` captures the display block into WRAM and checks the entire
size/destination list before asking the resident driver to return to IPL.
The loader supports multiple blocks, byte-token rollover and a final
zero-length entry. It arms its own driver after a host-managed start or
an ordinary upload that returns to the intact replacement driver. An
external program keeps the SPC ports even if its output matches the
replacement driver's mailbox signature. A later upload can proceed if
that program returns to IPL. [Sound transfer format](https://eldred.fr/pandocs/SGB_Command_Sound.html#sgb-command-09--sou_trn).

Use the `sound-transfers` build and pass `--sound-transfers` to the Libretro
checker. The fixture uploads a 257-byte block followed by resident score
data, rejects a list with an invalid entry, and uploads a second score split
across two blocks. The tests distinguish the scores by captured PCM,
verify the invalid list leaves the first upload intact, and exercise reset.

Both models passed the nine PCM observations in bsnes and the direct
attribute fixture in ares. On SGB1, the first and second uploaded scores
produced 253 and 1504 rising crossings in the selected half-second windows.
The invalid list retained the first score. The previous firmware produced
220 crossings after each attempted upload. Two builds reproduced all
sixteen binaries byte for byte.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `34b0b06b0604fa6e4248398bf1da1325950470fddb6dc99ef903484e122a44dc` |
| `sgb2.sfc` | `dcda6ddbae98434ca56a3b69bad6352b4ab9c79e5a379e7b89afcfd7a1012771` |
| `sound-transfers.gb` | `6c083403d45a9ed05381280ec77df24112b3b291f2105c0c66c0139b73462a0a` |

### Cartridge-owned SPC programs

The port-ownership witness uploads an authored executable at `$0400`.
It writes `A7` to port 2 followed by the replacement driver's readiness
values `C4`, `A5` and `5A`. An ordinary `SOUND` packet follows 20
guest frames after the transfer request. The earlier portable firmware
interpreted those values as its own driver's reply and wrote zero to all
four ports to arm it. In GBB and Mesen 2.1.1, the exact same cartridge
observes four unsolicited writes before the correction and zero after it
on SGB1 and SGB2 in NTSC and PAL. GBB checks that it delivered one
`SOUND` packet. Mesen marks the guest instruction immediately preceding
that packet and observes the ports for another ten fields.

The host uses the upload destination and the state of its own code to
decide whether it should arm the mailbox. The optional color-code
lookup lives after the fixed transfer entries, and the code panel
uses the third LoROM bank for its tilemap. This leaves the callable
addresses stable when all the optional palette data is enabled.
Upload blocks that intersect
the replacement's resident image invalidate its known contents, with an
exception for its writable sixteen-byte motif table. An intact resident
image can still restart at `$0200` or `$0400`. The latter also supports
the project's GBS score fixtures. The native-format score loader still
arms the player it installs itself. Arbitrary external executables use
the published upload and jump interface. Their private audio protocols
belong to the cartridge.

```sh
suite=build-sgb-portable/spc-port-ownership-v1/final/pal
python3 -B scripts/probe_sgb_apu_takeover.py build/gameboy_snes_65c816_apu_trace \
  "$suite" port-ownership-gbb.json --model sgb2 --port-ownership
LD_PRELOAD="$(c++ -print-file-name=libstdc++.so.6)" \
  python3 -B scripts/probe_sgb_apu_handoff_mesen.py /path/to/Mesen \
  "$suite" port-ownership-mesen.json --model sgb2 --case port-ownership --open-ipl --region pal
```

The witness hashes to
`c8f13f7d2fa6166e0a97ce300f9b087644158e75ed21c8fadc636ceaa8a4235f`.
Before/after reports are in `build-sgb-portable/spc-port-ownership-v1/`
under `gbb-exact/` and `mesen/`. The standalone CTest exercises the
ownership witness alongside the two callable sound entries. The
test demonstrates a property of the replacement's own mailbox rather
than establishing the original firmware's port protocol.

An authored Game Boy cartridge uploads an executable and a 257-byte
data block through `SOU_TRN`. The program publishes its start and end
markers and reads both ends of the block. It then returns to the IPL.
A second `SOU_TRN` changes the entry address and replaces the data with
different markers. The witness verifies the ordered SPC port writes,
including `AA BB` between the two runs. An `AA` echo during byte transfer
is distinct from the IPL signature. [SOU_TRN data and jump blocks](https://eldred.fr/pandocs/SGB_Command_Sound.html#sgb-command-09--sou_trn).

Both board programs pass with the exact tremolo-delay exports in GBB
and Mesen 2.1.1 in NTSC and PAL. Mesen also checks the open IPL's reset
instructions and the regional field clocks. Its port callback reports
the SNES clock at the synchronization point, so several ordered SPC
writes can have the same timestamp. GBB records SPC half clocks.
The generated cartridge SHA-256 is
`7c58922796ac82ef8913828e314202dd442fbbf1d387b720a392ef0e01ff15c9`.
The reports use only port observations and input hashes. The temporary
cartridge and raw traces are removed at exit.

In GBB's black-box runs with the two caller-owned originals, the
first list reaches the requested address ports, but neither program
publishes the authored start marker before the instruction limit.
Those reports are in `build-sgb-portable/spc-takeover-v1/original-diagnostic/`.
They leave the originals' handoff and timing for this fixture unverified.

An independent Mesen 2.1.1 run with its built-in IPL and all-zero host and
guest power-on RAM also observes no authored start marker on either
caller-owned original through 720 NTSC fields. Its reduced port reports and
input hashes are in `build-sgb-portable/spc-takeover-v1/original-mesen-runtime/`.
Both replacement boards complete the end-to-end witness with the open
IPL. The original measurements do not identify which part of the retail
transfer or handoff differs.

An SGB1 control probes three selected SPC addresses and the authored
marker. With the same cartridge and emulator IPL, the original executes
at `$0400` and later at the first data address `$0600` without producing
the marker. The replacement emits the marker at `$0400` and later enters
`$0500`. These address callbacks include execution outside the owned
program and cannot establish the exact retail upload handshake.
The controls and input hashes are under
`build-sgb-portable/spc-takeover-v1/retail-upload-tokens/`.

A read-only Mesen 2.1.1 probe compares selected SPC RAM bytes to the
authored bytes after each field. It stores only equality flags and
the two authored port markers. Both original programs receive the
first list's two data markers at `$0600` and `$0700`. Neither emits a
start marker by field 600. A separate cartridge loads only a small
program at `$2A00` and asks to enter there. Its first three instruction
bytes arrive on both originals, also without a marker. The replacement
executes both lists and emits the markers with the same Mesen IPL.
The probe uses zero-filled power-on RAM and the bootstrap belonging to
each program. These results separate delivery of the checked bytes from
execution, and leave the original handoff unresolved. The manual's
SOU_TRN preparation sequence uses the `$0900` hook workspace. The
authored test programs make their requests directly. [SOU_TRN preparation](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=179) ·
[Mesen memory observation API](https://github.com/SourMesen/Mesen2/blob/master/UI/Debugger/Documentation/LuaDocumentation.json).

| Witness | SHA-256 | Original SGB1 / SGB2 | Replacement SGB1 / SGB2 |
| --- | --- | --- | --- |
| Two uploads | `7c58922796ac82ef8913828e314202dd442fbbf1d387b720a392ef0e01ff15c9` | First block's checked bytes present by fields 467 / 387 | Both programs run by fields 98 / 100 |
| Single `$2A00` entry | `8274080050af0d5fc78aabefd08eb25def624f7d6ddeb3c6bed0a89cef42b8e5` | First instruction present by fields 466 / 387 | Program runs at fields 75 / 76 |

The initial records are in
`build-sgb-portable/sparse-catalog-v1/takeover-markers-*`. The checked-in
probe reproduces the same observations on both original programs and
the workspace-fix images. Its reports are in
`build-sgb-portable/sound-hook-extension-v1/handoff-*.json`.
The single-program witness uses `build_cartridge` from
`scripts/build_sgb_score_atomic_fixture.py` and `payload` from
`scripts/build_sgb_vendor_music_fixture.py`. It starts the payload at
`$2A00`, writes `A1` to SPC port 3 and loops on itself. The Game Boy
writes `57` to HRAM `$FF80` after 35 guest frames without issuing another
SOU_TRN. The probes check the two bytes of each data marker pair for
the two-upload cartridge and the first three instruction bytes at
`$2A00` for the one-program cartridge.

```sh
LD_PRELOAD="$(c++ -print-file-name=libstdc++.so.6)" \
  python3 -B scripts/probe_sgb_apu_handoff_mesen.py /path/to/Mesen \
  /path/to/local/reference-images sgb1-handoff.json --model sgb1 --case single --original
```

The phase observer separates the end of transport from the first executed
SPC instruction. In the original SGB2 direct case, the host requests entry
into `$2A00` and all five authored bytes reach SPC RAM via code running
outside the IPL window. Neither the built-in IPL's final jump nor the
authored entry executes after delivery, through field 600. With the
replacement and Mesen's built-in IPL, the final jump and the authored
entry both run in the field that delivered the bytes. A four-guest-frame
lead for the transfer screen still leaves the original without the
marker. These are read-only emulator observations. They leave the retail
RAM-side loader's entry conditions unresolved.
[Public IPL handoff protocol](https://www.sneslab.net/wiki/IPL_ROM).

```sh
suite=build-sgb-portable/tremolo-delay-sweep-v1/final/pal
python3 -B scripts/probe_sgb_apu_takeover.py build/gameboy_snes_65c816_apu_trace \
  "$suite" sgb2-takeover.json --model sgb2
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen "$suite" sgb2 \
  sgb2-takeover-mesen --apu-takeover --open-ipl
```

### Game-uploaded music

The portable programs now provide an initial native-format music path.
They recognize the supported score and asset ranges in a `SOU_TRN` list
ending at `$0400`. The loader tracks the exclusive score extent across a
later asset-only transfer and supplies validated extent metadata to an
independently authored SPC interpreter. The interpreter reads the original
cartridge's data over IPL, handles the supported single-channel phrase,
tempo, note and rest operations, and binds an admitted caller-uploaded BRR
source. It validates the complete selected score before playing it. The
ordinary resident score and executable-upload paths remain available.
[Supported score and asset subset](sgb-vendor-music.md).

#### Screen capture and playback order

`SOU_TRN` now reserves the command receiver from the moment screen capture
starts. A queued `SOUND` stays in the ICD until the capture completes and the
upload is processed. The existing SPC readiness handshake then dispatches
it in order. If the GB stops scanout, capture expires after eight host
VBlank entries and packet reception resumes. The incomplete screen is
discarded without starting an IPL transaction.

In the split-assets witness, bsnes v115 received both screen uploads.
SGB1 could dispatch playback in frame 74 while the second capture was ready
and waiting for the host to service it. The SPC restarted for the new
samples in frame 75, before the score reached its first key-on, and the
command was already consumed. The same cartridge was audible in the
preceding `341e88d` build and on SGB2 in the failing `b7af345` build. The
ordering fix leaves the original command and cartridge timing in place.

The timing change also exposed an out-of-range ICD row address. In the
attribute witness, a temporary build copied row bytes into the WRAM map
mirror at `$7E:1000` before an attribute packet arrived. The next valid
attribute command then published the damaged mirror to VRAM. All capture
paths now check the row bound before indexing either destination table.
The existing full-picture attribute and attribute-file witnesses cover
the symptom on both boards.

`upload-active` plays a score, uploads assets while music is active and
starts a second score. `upload-lcd-off` stops GB scanout before the transfer
can finish and requests an ordinary resident effect. The checker requires
post-bootstrap PCM and an eventual quiet tail in both cases.
bsnes v115 passes all six sound cases in NTSC and all six in PAL. Both
full-picture attribute checks pass on both NTSC boards. GBB's timed ICD
DMA and core APU run all six sound cases to the instruction bound with
post-command audio. In both stopped-LCD runs the original resident driver
remains armed, the score and asset extents are zero and the pending capture
has cleared. The NTSC build reproduces byte for byte with manifest
SHA-256 `978d795d53f47cb52f23133cebae1dd5972441aa89f646ea76a8c9a701348858`.

```sh
suite=build-sgb-portable/serialized-sound-v6
core=/path/to/bsnes_libretro.so
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  for case in split-assets upload-active upload-lcd-off; do
    python3 scripts/check_sgb_portable_libretro.py "$core" "$suite" \
      "$model" "$suite-$model-$case" --uploaded-music "$case"
  done
  for case in attributes attribute-files; do
    python3 scripts/check_sgb_portable_libretro.py "$core" "$suite" \
      "$model" "$suite-$model-$case" "--$case"
  done
done
```

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/vendor-audio-v3 sgb2 build-sgb-portable/native-music-bsnes \
  --uploaded-music split-assets
```

In bsnes v115 both board profiles played the authored score after separate
bank and asset transfers, stopped an active score on request, and kept a
late-invalid score silent after the GB boot chime. The prior resident sound
and multi-block `SOU_TRN` selections also passed on both models. The checker
preserves full PCM and reports the active sample window separately from the
boot chime. In GBB the native driver also played the authored dry fixture
and private Donkey Kong gameplay admitted both startup uploads, bound the
game's instrument 2, and recorded two song starts, two notes, one completion
and no rejections on either board profile. The trace used the existing
`tests/fixtures/sgb/titles/donkey-kong-gameplay.script` with a 44,500,000 host
instruction bound. The two positive song requests arrived at GB frames
2472 and 2521. The source ROM, traces and PCM are local private evidence.

The portable loader also accepts a cartridge-defined instrument at
`$4C30 + 6 × instrument` (0–63) bound to a separate directory slot at
`$4B00 + 4 × source` (2–31). An asset update supplies complete, distinct
descriptors and directory entries with contiguous BRR data starting at
`$3B00`. The SNES host sends the directory and instrument coverage masks
through IPL. The SPC validates every uploaded BRR chain and checks each
descriptor's tuning and directory reference before publishing readiness.
An unmatched source ID or looping pointer between BRR headers rejects
before key-on.

An authored score uses instrument 7 with sample source 4, envelope
`8F 6F 40`, and tuning `0600`. Both original programs produce pitches
1602, 1698 and 1800 on DSP voice 2. Both portable builds reproduce those
pitches and the exact source/envelope registers in GBB. The previous
portable firmware played neither valid case. Both malformed controls
remain silent, including after the startup chime in bsnes v115.
A two-voice witness also binds instrument 29 to source 14 with envelope
`8E AF 60` and tuning `0200`. It swaps the two instruments between the
voices after the first event. Both originals and both portable profiles
produce the same paired pitches, 1602/534, 566/1698 and 600/1800, with
the corresponding SRCN and envelope values. The previous single-binding
firmware stays quiet. GBB needed absolute `BIT` to validate the host's
catalog masks. Its instruction contract checks both accumulator widths,
all affected flags and the 32/40 master clocks spent on slow-ROM and WRAM
accesses. [W65C816 data sheet](https://mirrors.apple2.org.za/ftp.apple.asimov.net/documentation/programming/65816_gs/WDC%20W65C816S%20-%20July%202007.pdf#page=33).

Adjacent entries may share one upload block. The packed witness supplies
sources 4/5 in one eight-byte block and instruments 7/8 in one twelve-byte
block. Both original programs and the replacement deliver the same
pitch pairs and select the corresponding sources and envelopes.
Spans must cover whole records within the supplied table ranges.
Overlapping records are outside the recognized catalog format. The
prior loader stays quiet on the valid packed score. The GBB host CPU
also implements absolute `CPY` for the span iteration, with width, flags
and bus clocks tested independently.

The expanded witness starts with instrument 40 and source 17, then changes
to instrument 63 and source 31. Both original programs give pitches
`1602,1698,1800` and sample and envelope values `11 8F 6F 40`, followed by
`1F 8E AF 60` at each later onset. The expanded masks preserve each index
independently. The SPC keeps the high byte of the six-byte descriptor
offset, and the portable driver's own effects occupy separate DSP directory
slots 32–35. A second witness points the final sample's loop one byte past
its block header and checks that no part of the score plays.

The original programs also recognize uploads in the documented
sample-data area at `$4DB0–EEFF`. The preceding replacement recognized
only the lower test region and produced no key-ons for the same score
with sample data at `$4DB0` or `$EE00`. The portable loader now accepts a
contiguous span of up to `$2700` bytes in the documented region. It
relocates the span to `$6000–86FF`, above its live voice state and
below its earliest possible echo buffer. It retains the original
directory entries across restarts. The SPC checks each start address
against the original span and publishes the translated start and loop
only after validating every BRR block. The lower sample path still uses
the addresses supplied by the cartridge.
[SOU_TRN memory ranges](https://eldred.fr/pandocs/SGB_Command_Sound.html#sgb-command-09--sou_trn).

The two address witnesses split a two-block sample across separate
upload entries and loop on the second BRR header. Both original
programs and both portable builds key on voice 2 with pitches
1602/1698/1800 and SRCN 4 for each valid address. Moving the loop
one byte into a block produces no key-on on the replacement. All six
portable GBB checks and their six bsnes PCM checks pass. The previous
portable build passes only the two malformed controls. Noncontiguous
sample ranges and the documented 40.25 KiB total sample capacity
remain beyond the portable driver's accepted layout.
The sixteen older uploaded-instrument and malformed controls also pass
in GBB with the new descriptor and BRR validation.

```sh
suite=build-sgb-portable/uploaded-sample-relocation-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-sample-traces" --asset-relocation
for model in sgb1 sgb2; do
  for case in asset-relocated asset-relocated-upper asset-relocated-invalid; do
    python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "$suite-$model-$case" --uploaded-music "$case"
  done
done
```

The NTSC manifest SHA-256 is
`57a15a3ecc2ebb16d190ca8471001783941217667af2bbb03853cf316fd9af7b`.

The `upper-score-bank-v3` build accepts score data up to the documented
exclusive end of `$4B00`. The cartridge can extend an admitted prefix
by uploading the next chunk at its exact end. A new prefix at `$2B00`
replaces the old score. A lower legacy sample span must fit above the
admitted score, and the relocated sample path uses separate SPC RAM.
Event and read-count limits still bound traversal independently of the
address span.

The fixture uses three screen transfers to fill 8 KiB. Its first screen
contains the track pointer and its last contains the track, whose
terminator is at `$4AFF`. Both original programs and the replacement
produce three voice-2 notes. Their pitches are 1068/1132/1200 and
1068/1132/1199 respectively, using the existing resident pitch curves.
The older portable build stays silent. The malformed control omits the
final byte, so the replacement rejects the
score before its first key-on. GBB and bsnes test both cases on both
boards. GBB's timed host implements absolute `CPX` for the overlap
check. Its native and ASan/UBSan contracts cover both index widths,
flags and memory access time. All 16 legacy asset cases, six relocated
asset cases and eight polyphony cases pass with the upper score change.
[W65C816 bus timing](https://www.westerndesigncenter.com/wdc/documentation/w65c816s.pdf#page=36).

This witness spaces requests 30 guest frames apart. In the
earlier 12-frame trial, the first driver installation was still busy
when the second screen appeared. A captured later list targeted
`$4AF0` while the admitted prefix still ended at `$3AF8`.
[SGB score area and physical transfer size](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=151).

```sh
suite=build-sgb-portable/upper-score-bank-v3
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-score-range" --score-range
```

The NTSC manifest SHA-256 is
`0e017ea0427ca55019bfd0babe67825f7be7ac7edd55fa483d2015498442e850`.

#### Keeping screen capture active during the first SPC install

In `cooperative-spc-v2`, the first vendor score still uses IPL. Once the
captured bytes have been sent, the host uploads its own program and
extension in slices of up to eight acknowledged bytes. It polls the ICD
between slices. A second screen can fill the capture buffer during the
install. Its transfer waits for the driver handshake. A `SOUND` request
can also wait for that handshake. The ordinary executable path still
uses the original synchronous IPL transport. The host still has one
completed screen buffer. [SOU_TRN timing](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=151).

`score-rapid-bank` sends the same three blocks as `score-upper-bank`,
12 guest frames apart. The older upper-score programs stay silent in GBB
and bsnes even though the ICD delivers all three packets in GBB. The new
programs play the expected three notes. The malformed counterpart stays
silent in both emulators. GBB passes all eight score range cases, up from
six. The rapid cases use the exact earlier ROM bytes, with SHA-256
`de3e200675ee5262548d65558f99b78f91dab63a8fade2e574df8b02e4c40b59` and
`a490d52637257b0f65c9b9cc4f31c09781bd0fceee050f37644d9be796c6d4e8`,
respectively. The 16 asset and eight polyphony observations in GBB still
pass. Both boards also pass the ordinary upload, rejected list, second
upload and reset checks in bsnes v115.

```sh
suite=build-sgb-portable/cooperative-spc-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-score" --score-range
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-rapid-sgb2" --uploaded-music score-rapid-bank
```

The NTSC manifest SHA-256 is
`f384cb78b6d884deeb352262612116b72654d4a667ac26ff4f296103695e5791`.

`score-six-frame-bank` brings the gaps down to six completed guest frame
waits. The Game Boy restarts its LCD between transfer screens. On this
exact cartridge, traces of both original programs show voice 2 pitches
1068, 1132 and 1200. GBB's replacement trace shows 1068, 1132 and 1199 on
both models, the same curve as the slower witness. Both bsnes models also
play the six-frame cartridge and stay silent for its truncated control.
GBB passes 12/12 score-range assertions after adding the two fixtures.
This exercises the original first-install
case with one following list queued for upload. It leaves sustained
six-frame transfers of large sample banks and exact command-to-audio
latency open.

| File in `cooperative-spc-six-frame-v1` | SHA-256 |
| --- | --- |
| `manifest.json` | `ae2cdcbac49598e63857f7880e3131e32949e12bdb1d547fc8b17c99273ebb47` |
| `uploaded-music-score-six-frame-bank.gb` | `c7ebffed37da7d6373d06c830912aa8cc796946f5a490c5621c4c25a602cc319` |
| `uploaded-music-score-six-frame-bank-invalid.gb` | `e4ba3a9f280b1222ab3e03e065c0ad87e7cbbc8effe8191d81b5a11a37dfa79f` |

#### Splitting sample bytes and catalog across screens

The portable loader can stage a contiguous documented sample span across
multiple `SOU_TRN` lists. An upload with just sample bytes supplies no
playable catalog. A following sample-only list starting at the exact
exclusive end extends that span at the same relocated address. A later
directory/instrument list binds the staged bytes after the normal SPC BRR
validation. This early implementation discarded the old span on a new
score, a non-adjacent sample upload or an external driver. It held up to
`$2700` bytes in one contiguous span.

`asset-streamed` sends two sample lists and then the catalog, after an
initial score. The first BRR block straddles the two sample lists. The
loop points to the second block. The test compares three voice-2 notes,
SRCN 4 and envelope `8F/6F/40` against black-box observations from both
original programs. A displaced second chunk and a loop address one byte
past its header both reject before any key-on. At 6 or 12 frame waits in
earlier trials, the next display image could arrive while the host was
still sending a captured 4096-byte list to IPL. In GBB the final descriptor
then ended at `$81F8`, and RAM lacked the 14 bytes of the second chunk.
This separate throughput issue is reproducible with the authored six- and
twelve-frame cartridges under `streamed-assets-before` and
`streamed-assets-v2`. The committed fixture uses 30 frame waits to
isolate catalog staging from that transport issue.

The exact NTSC build advances GBB from 4/6 to 6/6 in the stream fixture.
All six bsnes v115 PCM checks pass, and the 16 legacy and six relocated
asset cases still pass in GBB. Its manifest SHA-256 is
`237d7349a98aaedbd44f4e92bf932d6620548b9a4a4531e8c1e629ccb722c41a`.

```sh
suite=build-sgb-portable/streamed-assets-v4
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --asset-stream
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-bsnes-sgb2" --uploaded-music asset-streamed
```

#### Letting the first data uploads share one IPL session

GBB's `--apu-upload-trace` adds early CPU and SPC port writes to the
bounded `--apu-bus-output` trace. With the rapid sample cartridge, the
first score was already in SPC RAM near SNES field 52. The host spent
the following 38 fields installing its own player. The next 4,088-byte
sample block then took about nine fields. The third `SOU_TRN` had stayed
queued through both operations. By the time the host armed capture, the
Game Boy was displaying the catalog rather than the continuation bytes.
A faster byte loop, a three-port receiver, and explicit ICD polling while
uploading shortened or moved part of this delay. All three still missed
the continuation screen in the retained trials.

The host now leaves IPL waiting at the block boundary after a qualified
first score or asset list. Further data lists use the next IPL token.
The host remembers the admitted extents without exposing them as a ready
player. The first valid `SOUND` requests the installation, whose original
sliced upload runs while the host continues polling the ICD. The queued
packet is delivered once the player advertises readiness. An ordinary
executable list still transfers through IPL and starts at its own entry.
After the player is installed, data updates use the existing return and
restart path.

`asset-stream-rapid` uses the original six-frame wait trial byte for byte.
The older firmware leaves the partial sample ending at `$81F8`. The revised
firmware admits the remainder through `$8205` and plays the expected three
notes and envelope. Both privately supplied original programs play these
same DSP notes with the same envelope on the exact owned cartridge. In the
new GBB SGB1 trace, the third packet reaches the host about 11 fields after
the second, down from about 39. The malformed BRR loop still rejects before
any note. The first `SOUND` can now wait for the full initial driver install
where an original program is already ready. Exact onset latency and
consecutive full-size sample lists remain separate test targets.

```sh
suite=build-sgb-portable/deferred-spc-install-v3
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-stream" --asset-stream
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-bsnes-rapid" --uploaded-music asset-stream-rapid
mkdir -p "$suite-upload-trace"
build/gameboy_snes_65c816_apu_trace "$suite/sgb1.program.rom" "$suite/spc700.rom" \
  --sync-gb-sgb1 "$suite/uploaded-music-asset-stream-rapid.gb" "$suite/sgb1.boot.rom" \
  --ppu-dma-timing --fractional-apu-sync --host-bus-timing --instruction-limit 2400000 \
  --apu-bus-output "$suite-upload-trace/audio.json" --apu-upload-trace --icd-packet-trace \
  --host-dma-schedule "$suite-upload-trace/dma.csv"
```

The trace command exits with the expected instruction bound. The manifest
SHA-256 for `deferred-spc-install-v3` is
`16fab15b87a8f644d1610dc31789a2808a77e4abc68c84c7184ae206ee17dc7f`.
An independent rebuild matches that manifest and its complete checksum
inventory. GBB passes 10 streamed-asset checks, up from eight on the
preceding program. The 12 score-range, 16 legacy asset and eight polyphony
checks pass. bsnes v115 passes the rapid sample, bad loop, active
replacement, stopped-LCD and ordinary upload/reset checks on both NTSC
boards. Both PAL boards play the rapid sample with manifest SHA-256
`d59d127b2e3b976d17a1409953b727b4b56d1b4ed71c3d0fe1e48d0d533d4ab7`.

#### Separate directory and instrument uploads before playback

Before the first valid `SOUND`, the host can collect the two catalog
tables in separate `SOU_TRN` lists. It keeps the slot masks already
loaded for the staged sample span. Once both kinds of records have arrived,
the normal SPC validation checks each referenced sample and instrument
before publishing the catalog. A single table stays unbound. The resident
instruments can still play a valid score in that case. A new sample span
or score discards the prior pending catalog. The later
[installed-player check](#split-catalog-uploads-after-playback) covers
each table order after playback has already started.

The directory-first and instrument-first cartridges upload one sample,
then the two tables through separate screens six guest frame waits apart.
Both privately supplied original programs play voice-2 pitches
1602/1698/1800 with SRCN 4 and envelope `8F/6F/40` for both orders. The
previous replacement stays silent. The new one reproduces the DSP events.
Two controls stop after one table and check that the replacement uses its
resident instrument. These controls describe the replacement's validation
policy. They supply no evidence about partially initialized retail catalogs.

```sh
suite=build-sgb-portable/split-catalog-v3
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --asset-stream
```

The NTSC manifest SHA-256 is
`e3ef0342720a8f47eb7adc5300b35ec72b14fce94b8d2bb3644531a7213cd9fb`.
GBB passes all 18 stream cases, plus 16 legacy and six previously relocated
asset cases on the same program images. bsnes plays both catalog orders
and the two resident controls on both boards. ares v147 passes the full
viewport and eight-button cold-boot checks on both images with
`--boot-timeout 60` on the loaded test host. The separately tested
`SGB2 uploaded-music-effects` case still fails the sustained-effect window.
It first fails at `72b932b`, while the exact same cartridge passes with
`b50a60f`. These results keep the narrower catalog fix qualified and the
effect timing discrepancy open at that checkpoint.

#### Split catalog uploads after playback

Three authored cartridges play one note through the installed score
driver, upload new BRR data, and then upload its directory and instrument
records. The control sends both records on one screen. The other cases
send them on separate screens in opposite orders. All three request a
second score from the same score bank. Both privately supplied original
programs in NTSC Mesen 2.1.1 observe pitch 1068 on the first request,
then pitches 1602, 1698 and 1800 on the second, with SRCN 4 and
ADSR/GAIN `8F/6F/40` for the uploaded notes.

On `b7fbd37`, both `SOUND` packets reach the host. The combined upload
plays all three requested notes, and each split upload plays only the
opening note. The host already has the sample extent and can merge the
catalog masks. It rejects the first partial table in
`require_prior_vendor_bank` because the driver has left the deferred
installation state. There is then no complete catalog at the second
play request.

The host now allows a partial table for the staged sample extent while
the player is installed. It keeps both masks and the relocated sample
records across the two uploads. The SPC still validates the complete
catalog before allowing a score to select its instruments. The four GBB
tests check both SOUND deliveries, the opening note, and the complete
pitch, source and envelope sequence of the second score. The Libretro
inventory checks that the second audible passage follows the first.
GBB improves from one of three cases to three of three on each board
in each region. The failed cases on the original replacement build
still play and report the first note, so the defect is in the update
path after that first successful play.
All-open bsnes also improves from 4/12 to 12/12 across the four
profiles. The corrected images pass all 12 Mesen cases. The first
PAL SGB2 Mesen attempt hit the host time limit after the three notes.
The reduced observation window retains both requests and all required
key-ons and completes in the rerun.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `active-catalog-combined` | `f2d46637996f42ab0799a3234d3f9a5edcbc991fb8ab49ecc63f266b55dd856c` |
| `active-catalog-directory-first` | `b94d6cd1c39cd68d9ce92dcebc8fa32c4f19ef8001e9f80ad7688b5b916c40b1` |
| `active-catalog-instrument-first` | `0e34b8ec742b652baadbe4cd84dc20196e8991164e334e052788f2a198410857` |

The reports and their exact image hashes are under
`build-sgb-portable/active-catalog-v1/`. [Updating selected slots of a
catalog already bound to samples](#updating-a-catalog-without-reloading-samples)
has separate fixtures.

```sh
suite=active-catalog-ntsc
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py "$suite" --region ntsc
python3 -B scripts/probe_sgb_asset_order.py "$suite" active-catalog-gbb.json \
  --trace "$trace" --model sgb1 --order active-catalog-combined \
  --order active-catalog-directory-first --order active-catalog-instrument-first --require-match
python3 -B scripts/probe_sgb_asset_order.py /path/to/local/reference-images active-catalog-original.json \
  --mesen /path/to/Mesen --model sgb1 --original --order active-catalog-directory-first --require-match
ctest --test-dir build -R '^gameboy_sgb_portable_active_catalog_' --output-on-failure
```

#### Updating a catalog without reloading samples

These cartridges upload one score and two distinct, looping BRR blocks
in a single transfer. They establish playback at pitch 1602 with
SRCN 4 and envelope `8F/6F/40`. Each then replaces one record without
uploading sample bytes again. The instrument case assigns SRCN 5 and
envelope `8E/AF/60` to instrument 7. The directory case moves both
pointers for SRCN 4 from `$7200` to `$7209`, leaving the instrument and
pitch intact.

Both original board programs in NTSC Mesen 2.1.1 select the new source
and envelope in the instrument case. In the directory case both
programs retain SRCN 4 on replay and contain the newly uploaded address
words in their catalog at `$4B10`. The open images use a relocated DSP
directory at `$0610`. The preceding `67ebbb2` images replay the stale
instrument and retain the relocated `$5DB0` pointers. The revised
loader uses the retained sample extent to qualify a table-only upload.
It merges the changed catalog slots with the existing masks and keeps
the sample relocation metadata. The SPC's existing instrument and BRR
pointer checks still apply before it can key on the next score.

The corrected trace replays with the newly assigned instrument or the
new `$5DB9` pointers. The PCM witness compares loud windows in the two
notes at the same pitch, using the energy of successive sample
differences divided by signal energy to distinguish the two authored
waveforms independent of their envelopes. A malformed control points
immediately past the loaded BRR data. The replacement accepts the
first play and rejects the second without publishing the invalid
pointer. This is a validation control for the open player.

All four board and region profiles pass the three GBB CTest cases
per profile. Against the older images the two positive cases still
play the first note and replay with the old waveform. On the exact
NTSC SGB1 archives, bsnes reports normalized difference energy near
0.020 for both notes with `67ebbb2` and near 0.020 then 0.105 with
`04c3893`. The malformed control produces only the first passage on
the new image.
Mesen passes both well-formed cases on all four profiles with the open
IPL. All four asset-order reruns pass. Ares v147 passes cold boot, all
eight inputs and viewport save-state replay on the four exact
`04c3893` images using its local open-IPL adapter.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `catalog-update-instrument` | `e31c46cc53ef9b9d11976d40b45e09c47119c701e03f706333c7054a36cd7e91` |
| `catalog-update-directory` | `a1c7f225b409609ca240e6e17f5d61da61d2ec6638e840a5d62ea0b5c0c3fbe4` |
| `catalog-update-directory-invalid` | `74572e53e5cb07868f80426b422bbfab86bf5e1cb0c2ad3743124e272f2ad905` |

The reports, firmware and emulator hashes are in
`build-sgb-portable/active-catalog-v1/bound-replacement-probe/`.
The original aggregate asset-order test exceeded its 900-second
limit under concurrent validation. Its completed traces are retained
in `aggregate-timeout-reports/`. The same assertions now run in four
independently bounded CTests, one for each board and region.

```sh
suite=build-sgb-portable/bound-catalog-ntsc
python3 -B scripts/build_sgb_portable.py "$suite" --region ntsc
python3 -B scripts/probe_sgb_asset_order.py "$suite" catalog-update-mesen.json \
  --mesen /path/to/Mesen --model sgb1 --order catalog-update-instrument \
  --order catalog-update-directory --require-match
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb1 catalog-update-bsnes --uploaded-music catalog-update-directory
ctest --test-dir build -R '^gameboy_sgb_portable_bound_catalog_' --output-on-failure
```

#### Updating bytes inside a loaded sample

Two authored cartridges establish a catalog and play a note from a
looping nine-byte BRR sample at `$7200`. One overwrites the full block
and the other starts at `$7201`, leaving the existing BRR header in
place. They do not resend either catalog table. Both original programs
in NTSC Mesen retain the catalog, read back `A35533CCFF11EE77AA` at
`$7200` and key on with the same instrument for both requests.

The `04c3893` loader treats the overwrite as the first upload of a new
sample set. A whole-block write lands at the expected relocated
address but loses the catalog. In the data-only case it places the
eight bytes at `$5DB0` instead of `$5DB1`, replacing the BRR header.
Both original replacement runs emit only the first requested key-on.
The trial preflights every block of a sample-only list against the saved
packed map when the catalog is bound. It reuses that map and catalog
when each interval fits inside one existing run. Other lists follow
the ordinary staging and overlap checks. Restart still checks the
BRR chain before playback.

GBB improves from 0/8 to 8/8 across both boards and regions, and the
open-IPL Mesen runs pass 8/8. Both engines retain the updated sample
at `$5DB0` and key on for the second request with either overwrite.
All-open bsnes confirms the changed waveform. A bounded Donkey Kong
v1.1 smoke check on the same images produces four distinct viewport
samples and audible output after the final input release on each
profile. All eight PCM tests pass in all-open bsnes, against 0/8 with
`04c3893`. The twelve GBB catalog and sample CTest groups pass.
Ares v147 passes cold boot, all eight controls and viewport
save-state replay across all four profiles with the open IPL.
The cartridge hashes are identical between the original and portable runs.
The reports are in
`build-sgb-portable/active-catalog-v1/bound-replacement-probe/`, with
the candidate comparisons in `resident-brr-trial/`.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `sample-update-complete` | `4ff1273d06d9b28e5b91f04d14cd3bd62b49ba716d8abfd9a711c6992e211429` |
| `sample-update-data-only` | `dd46a0b16eb762b72def6c8b0346920226c90355ecef25425a5e2205ddc191ea` |

```sh
suite=build-sgb-portable/bound-sample-ntsc
python3 -B scripts/build_sgb_portable.py "$suite" --region ntsc
python3 -B scripts/probe_sgb_asset_order.py "$suite" sample-update-mesen.json \
  --mesen /path/to/Mesen --model sgb1 --order sample-update-complete \
  --order sample-update-data-only --require-match
ctest --test-dir build -R '^gameboy_sgb_portable_bound_samples_' --output-on-failure
```

An NTSC SGB1 control requests a score with pitches 1602 and 1698 once.
The paired cartridge overwrites the eight sample data bytes during
the first note with no second SOUND request. Both the original and
`3a3fb21` accept the bytes and omit pitch 1698 after the upload. Both
play the second note in the control. This measured behavior matches
for one board and region. Other upload positions and SGB2 remain
outside that observation. The `active-sample-*` reports retain the
cartridge and program hashes, key-on fields and sample bytes.

#### Reusing uploaded samples in a replacement score

The public memory map assigns separate ranges to scores, catalog
records and documented sample storage. A well-framed screen that writes
only the score should leave the other ranges intact. On the authored
cartridge, a first screen supplies a looping BRR sample at `$7200` and
an instrument record for source 4. A later screen changes the third
note of the score to prove that playback uses the new score.
[Game Boy Programming Manual, APU RAM map](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=183).

Both original board programs retain source 4 in NTSC Mesen 2.1.1.
The portable loader at `4148df24` recognizes the new score but discards
the binding and falls back to source 0. None of the packed BRR bytes
needs to be rewritten. A separate cartridge replaces the score and
its instrument record together. The old loader rejects that screen
and replays the old pitches and envelope. The host now restores the
admitted sample extent, packed-region map and catalog masks before qualifying a new
score without sample blocks. Any provided catalog records still take
effect. The SPC validates the merged catalog again. The host can
reuse admitted data while the driver waits for its first play, or
while the ready replacement driver owns the APU. An external program
or an offline driver cannot provide that ownership.

The legacy sample witness uses `$3B00`, within the score partition.
A short replacement retains its sample. A second variant grows the
score across that address and verifies the new bytes are present.
The portable player then falls back to source 0. The original programs
issue source-4 key-ons to the overwritten address. In the first NTSC
observation SGB1 issued all three key-ons and SGB2 issued one.
Playback from that overwritten BRR source remains a known difference.

#### Patching a sample in a replacement score upload

Three authored SOU_TRN lists replace the score and patch the data bytes
of an admitted looping BRR sample at `$7201`. Two vary whether the
driver has played the first score. The third puts the sample write
before the score and also updates its instrument. In that case the
sample is the second packed run. Both original board programs preserve
the sample header at `$7200` and use the resulting source-4 sample.

The `1b6a1270` loader treats the eight-byte data patch as a new sample
bank. It stores those bytes in place of the old BRR header at `$5DB0`
and falls back to source 0. When the list also updates an instrument
without resending its directory, the old loader rejects the list and
plays the prior score with the prior waveform.

The host now checks each sample block against the saved ranges after
the score and metadata parser accepts the list. If all sample writes
fit, it keeps their packed offsets, retains the existing directory and
merges instrument updates. The SPC still validates the resulting
directory and BRR chain. A new range follows the normal asset upload
path. The checks cover already bound documented ranges and do not
change the legacy sample range inside the score partition.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `score-with-sample-patch` | `395a069638d1cc881f9af99ac9d774d8a246ddcc04e99503d34a14ceb6fd7a5d` |
| `score-with-live-sample-patch` | `49c43b21aa201a6c5aaf77b2475295e2d713138572fdebdeb31c92280593e9cf` |
| `score-with-patch-and-instrument` | `a6936f420d8bc5bb04033ccfc0b38240f698425768dcd8ed40d9ca5dbb2bade3` |

The checks cover the full nine-byte sample, source IDs, changed
pitches and the new `8E/AF/60` envelope when an instrument is supplied.
Both local NTSC references pass all three. GBB moves from 0/12 to 12/12
across the two boards and both regions. Mesen 2.1.1 with the open IPL
also passes 12/12. The reports preserve the hashes of the cartridges,
programs, boot images and tools. Twelve native CTest groups pass,
including the established separate catalog and sample updates. The
instrument-plus-patch case passes under ASan/UBSan on all four
profiles with leak detection disabled. All 13 runner unit tests pass.

The same program images in all-open bsnes reproduce the 180 complete
viewport samples per profile. Distinct updates are 146/152 in NTSC
and 174/176 in PAL after 250 settling fields, in SGB1/SGB2 order.
A bounded local Tetris Attack run presents five distinct viewport
samples per NTSC board and six per PAL board, with audible output
after input release. Ares v147 with the local open IPL passes cold
boot, all eight forwarded inputs and pixel-exact viewport replay
on all four profiles.

Reports are in
`build-sgb-portable/cooperative-promotion-v2/mixed-score-sample-patch/`.
The regional full-suite manifest SHA-256 values are
`6b8813178a1de9d383bb3a2123257d8d1bd1abe9eacf7213a9200745a894e6c7` and
`e519b55bde93e0f76699e5192e835e80470b4b5db7bae04f00eb2d0db7dbb6da`,
in NTSC/PAL order. The `1b6a1270` full matrix was superseded after
60 NTSC and 59 PAL passes of 822 cases per region, with no observed
failures in the retained runs. The current matrix uses independent,
resumable `qualify-1dcd39e0-ntsc/` and `qualify-1dcd39e0-pal/` runs,
with 824 cases per region. The superseded `96283f70` matrix retains
12 NTSC and 11 PAL passes. Its two SGB1 effect cases hit the
600-second host time limit while the matrix was competing with other
qualification jobs. The independent NTSC rerun verifies every
effect on that exact SGB1 image.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/probe_sgb_asset_order.py "$suite" sample-patch.json \
  --trace "$trace" --model sgb2 --order score-with-sample-patch \
  --order score-with-live-sample-patch --order score-with-patch-and-instrument --require-match
ctest --test-dir build -R '^gameboy_sgb_portable_(score_only|bound_samples|bound_catalog)_' \
  --output-on-failure
```

#### Adding a sample to a bound catalog

The authored cartridge first binds source 4 to a sample at `$7200`.
Its second transfer adds source 5 at `$6300` and replaces the score
with a passage using both sources. A second version requests the first
score before the update. A third also patches the data bytes of source 4
in the same transfer. Both NTSC reference programs use source IDs 4, 5
and 4 for the updated passage, at pitches 1602, 1698 and 3210.
[Game Boy Programming Manual, APU RAM map](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=183).

At `57166bf0` the replacement loader reuses the start of the packed
area for the new sample and drops the older instrument and directory
slots. The new source still plays, while the two older notes fall back
to source 0. The host now retains the existing regions of a ready or
deferred score with a bound packed catalog. It appends disjoint new
ranges and writes patches within old ranges at their existing offsets.
The host merges the catalog masks after preflight. The SPC validates the
resulting catalog again, and the host keeps the original RAM and region
limits. The portable overlap control rejects a block that starts inside
an older range and runs past its end. Both earlier playback and admitted
sample bytes survive that rejection.

An intermediate implementation clobbered the register holding the old
sample end during catalog-flag calculation. The near-capacity rejection
test observed an empty descriptor and source 0 despite intact BRR bytes.
With that register preserved, both cases in each of the four existing
rejected-preload CTests pass again. The failing and corrected evidence
remain in `regression.log`, `rejected-catalog-state.json` and
`rejected-preload-final.log`.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `sample-append-before-play` | `55c58fa29de8b4fc8a633665bfcc5fc81f518258e172a369c36aa69c42303732` |
| `sample-append-live` | `79e036119f2e857679d9ded72bf9b2f134762fc8a93bc1b1eedaacfee9a8bc4c` |
| `sample-append-and-patch` | `f4a3a9763bbb5c2e63d6c781b145cefc5e1728acaa6916b026590fb7bde513ba` |
| `sample-append-overlap-invalid` | `928871cd9a2b7fba211240f6fce270968671e64a3229d66c6ed4f8f5c70b10d5` |

The four new cartridges fail on each of the four preceding GBB profiles.
Both local reference boards pass the three well-formed cartridges. The
reports retain all nine bytes of the earlier and newly added BRR blocks
and the full observed note sequence for each request. The malformed
control is a portable rejection contract.

The final images pass 20/20 in GBB and Mesen 2.1.1 with the open IPL.
Each of the four profiles runs the four new cases plus the original
near-capacity rejected-catalog witness. All-open bsnes passes both
the add-and-patch and the partial-overlap replay cases on every
profile. The exact NTSC images pass all 50 streamed-asset checks.
The add-and-patch case also passes all four profiles under ASan/UBSan
with leak detection disabled. One shared-host attempt reached the
observation timeout. The same-input rerun completed.
Ares v147 with the open IPL passes cold boot, all eight
forwarded inputs, viewport replay and clean quit. GBB repeats the
SGB1 disconnected-link control and SGB2 save replay with either side
providing the clock. Its queued viewport DMA case passes in both
regions. Fresh-process MBC1 and MBC3 RTC checks in bsnes pass all
28 stages. A bounded Tetris Attack run in bsnes presents distinct game
frames and audible output through the final release on all four
profiles.

The full suites and reports are under
`build-sgb-portable/cooperative-promotion-v2/append-sample-catalog/`.
The final NTSC/PAL manifest SHA-256 values are
`652737df7888689cacccd00c5c8b85e6e32e11608aea4ad05585a5e3d7401c63` and
`07690e9bd05fe09b030e6f8ca18c3de46d34285da3b125a2a697c626352fd7d5`.
The expanded Libretro inventory has 838 cases per region.
The full all-open bsnes runs pass 838/838 in NTSC and 838/838 in PAL.
The exact-image reports are in `qualify-83a9d2d2-ntsc/` and
`qualify-83a9d2d2-pal/`. The superseded `d2ee743a` runs retain
109 NTSC passes and 95 PAL passes, with zero observed failures.

```sh
python3 -B scripts/probe_sgb_asset_order.py "$suite" append-sample.json \
  --trace "$trace" --model sgb2 --order sample-append-before-play \
  --order sample-append-live --order sample-append-and-patch \
  --order sample-append-overlap-invalid --order rejected-preload-catalog --require-match
ctest --test-dir build -R '^gameboy_sgb_portable_(appended_sample|rejected_preload)_' \
  --output-on-failure
```

#### BRR loop bits before the end block

The SNES DSP follows the loop pointer on a block with both END and LOOP
set. A block with LOOP set and END clear still advances to the next
nine-byte block. [SNESdev BRR format](https://snes.nesdev.org/wiki/BRR_samples).

The portable loader at `1dcd39e0` rejected a sample with LOOP set
on its first, nonterminal block. The cartridge's SOUND command
reached the host, but the SPC produced zero key-ons. Both local NTSC
reference programs play the same three source-4 key-ons for this BRR
as for the control with the first LOOP bit clear. The other sample
bytes and the loop pointer are identical between the two valid cases.

The portable validator now continues the bounded BRR walk whenever
END is clear. It still requires a complete terminal block within the
admitted span and checks that a looping end points to a visited block.
A truncated control omits the second block and remains silent.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `brr-end-loop` | `ef289c46d194242452d5db67857597af11bb15bd1b66ded100b7e34d08f750ca` |
| `brr-nonterminal-loop` | `39d80e1eb5d89cf4fcd4957eb6988167ffa011519320050fcf5af1d270f579c8` |
| `brr-nonterminal-loop-invalid` | `81c4c54a1ec4b02e4ab613b32a41b3d287c751b5c57f8e3edc07a5512061d667` |

The local reports and exact regional suites are in
`build-sgb-portable/cooperative-promotion-v2/brr-nonterminal-loop/`.
The full suite manifest SHA-256 values are
`d357dcc670cd4aee65b177276137c6a8f9c155cc24ea5d57963af80a13857c00` and
`8db1f001e5d90f3b77033c075aa458770613280391a4bdfbf7d72b639c4b38e9`,
in NTSC/PAL order. All four GBB BRR CTests pass. The three cases
improve from 8/12 to 12/12 across the four profiles. Mesen 2.1.1 with
the open IPL matches 12/12. Both valid cases have the same PCM peak
within each all-open bsnes profile, between 293 and 295. The
truncated control peaks at 1 after startup in all four. Absolute
onsets and PCM bytes vary with the two live capture schedules.
The 180-field all-row cadence samples reproduce the complete
`1dcd39e0` counter sequence on both boards and regions.
The same images pass ares v147 cold boot, all eight forwarded inputs
and viewport replay using the open IPL. GBB passes the SGB1 disconnect
and the SGB2 serial replay with either endpoint supplying the clock,
including the queued viewport DMA case in both regions.
The early LOOP case passes under ASan/UBSan on all four profiles
with leak detection disabled. All four rectangle and local
Tetris Attack smoke checks pass on the same images.

The matching Libretro matrix runs are
`qualify-d2ee743a-ntsc/` and `qualify-d2ee743a-pal/` beside the
reports. The superseded `1dcd39e0` runs retain 12 NTSC and 11 PAL
passes with zero observed failures. Both of their SGB1 effect sweeps
pass at one concurrent case per region.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/probe_sgb_asset_order.py "$suite" brr-loop.json \
  --trace "$trace" --model sgb2 --order brr-end-loop \
  --order brr-nonterminal-loop --order brr-nonterminal-loop-invalid --require-match
ctest --test-dir build -R '^gameboy_sgb_portable_brr_flags_' --output-on-failure
```

#### BRR loops in separate uploaded ranges

The DSP source directory stores two independent addresses. When the BRR
decoder reaches END with LOOP set, it resumes at the directory's loop
address. The authored cartridge uploads a silent intro at `$7200` and
an audible two-block loop at `$6300`. Both NTSC reference programs store
those two addresses and play notes at DSP pitch words 1602, 1698 and 3210
with source 4. [SNESdev BRR format](https://snes.nesdev.org/wiki/BRR_samples).

The portable loader at `d2ee743a` used the start range's relocation for
both addresses and required the loop pointer to appear in the initial
walk. It received SOUND but produced zero key-ons. The new loader
locates the independent loop range when the first walk ends with LOOP
set and has not visited the requested loop address. It translates that
range separately, validates its complete BRR chain and keeps the
relocated intro address. The DSP directory holds start `$5DC2` and loop
`$5DB0`. The two walks each stop at the end of their admitted range.
This milestone rejects pointers into a gap, truncated loops and
unvisited pointers into the initial packed range. The
[next milestone](#brr-loop-targets-within-an-uploaded-range) extends
the second walk to the initial range and retains both bounds checks.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `brr-split-loop` | `aa9e5185969d40149180924170a29fde17042c410f8c4258877994720fd21022` |
| `brr-split-loop-gap-invalid` | `520100d6193f4e26ea716d40b3d2515ad113b0767cad99329459871e413e7879` |
| `brr-split-loop-short-invalid` | `b90a13b5ca918f323c4bad73328610e6b52612c608a089ee144194b04f8e2973` |

Across both boards and regions, GBB changes from 8/12 to 12/12.
Mesen 2.1.1 with the open IPL also passes 12/12. Both verify the
relocated pointers, the uploaded BRR bytes and all three notes.
All-open bsnes passes 12/12, including post-startup silence in both
malformed controls and sustained output from the silent-intro case.
Ares v147 with the open IPL passes cold boot, all eight forwarded inputs,
viewport replay and clean quit on the four profiles.
All twelve native CTest groups pass, covering the earlier BRR flag cases,
the new split loops and the bound-catalog cases. The 180-field all-row
samples preserve every counter and viewport pixel on all four profiles.
The predecessor's distinct updates are 146/152 in NTSC and 174/176 in PAL
after 250 settling fields, in SGB1/SGB2 order. The new images repeat those
sequences.
The valid split loop and its truncated control also pass all eight
ASan/UBSan observations with leak detection disabled.

Reduced reports and exact images are under
`build-sgb-portable/cooperative-promotion-v2/brr-split-loop/`.
The full suite manifest SHA-256 values are
`41084795cdbcbcef4e8268a2c50bf0108d44b2b5be450e2c60ac6f81dbe3785a` and
`a30793bc315681adce45cfd1d0a17948161ad70307a217f8b69780bf9fa0af6e`
for NTSC and PAL. The standard Libretro matrix now includes the three
new cartridges on both boards, for 830 checks per region.

```sh
python3 -B scripts/probe_sgb_asset_order.py "$suite" split-loop.json \
  --trace "$trace" --model sgb2 --order brr-split-loop \
  --order brr-split-loop-gap-invalid --order brr-split-loop-short-invalid --require-match
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$suite" sgb2 \
  split-loop-bsnes --uploaded-music brr-split-loop
ctest --test-dir build -R '^gameboy_sgb_portable_(brr_flags|brr_split_loop|bound_catalog)_' \
  --output-on-failure
```

#### BRR loop targets within an uploaded range

The DSP can follow a directory loop address before or after a sample's
first decoded chain, including when both chains came from one upload.
The `7363a7b1` portable loader rejected such a target if the first
walk never visited it. The loader now locates the original loop pointer
and validates its full decode path within the admitted bytes. This
works inside one packed range, across two ranges and inside an unpacked
legacy span. The relocated start remains the same. A truncated alternate
chain still rejects before any note can play.
[SNESdev BRR format](https://snes.nesdev.org/wiki/BRR_samples).

Both privately supplied NTSC programs in Mesen 2.1.1 play the three
authored notes at pitches 1602, 1698 and 3210 with source 4 for each
well-formed cartridge. The observations include the exact directory
words and the authored BRR bytes. The one-shot tail uses an END without
the LOOP bit so the second walk can terminate without another jump.
The malformed-tail test is a portable bounds contract.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `brr-loop-forward` | `5270d2fbd253d58b6a28b1749edf1e96269103edec69a505d3e847c874e704e5` |
| `brr-loop-backward` | `c041b1e489cdd29138f489fa589554fd2f742e21d5fde1ddc980f89a03b5e364` |
| `brr-loop-tail-once` | `37e31869138723a6cb53121e412ff018faf5e0c480182f956cde573d0f826f40` |
| `brr-loop-tail-invalid` | `71bd6ee6931fed113ce858d2178a95f7dcbdb8e262ee283f6fa8b5d323177163` |
| `brr-loop-legacy-range` | `22036fdf22c28072ccb798167523ffc6edb3b6eae5277d062174ba2208a904b0` |

With the same cartridge hashes, the GBB observations improve from
4/20 to 20/20 across the four profiles. The four focused CTest groups
pass. GBB also passes all 12 earlier split-loop observations.
All-open bsnes passes 12/12 for
the forward loop, backward loop and silent truncated-tail control.
The Libretro inventory now contains 850 cases per region. The suites
and reduced observations are under
`build-sgb-portable/cooperative-promotion-v2/brr-same-range-target/`.
The NTSC and PAL full suite manifest hashes are
`1d5e9bdcbf7d009bdac65c3fbb0dba58aedbf7ca01a6641a2d56d7396170982c` and
`7a87f9ea062fb5a6cf8a6fadab72fb5ff7ec4bd6456837ed7660df2527be05f2`.

The first one-shot cartridge verifies the directory and three key-ons,
but its single BRR block ends during the DSP attack. The sustained-PCM
assertion in the full matrix therefore fails. The `c042eb13` witness
uses an independently authored sixteen-block tail. The terminal block
still clears LOOP. The checker requires exactly three separated bursts
of under 1,800 stereo frames with a silent end, so enabling LOOP or
omitting a note fails. The revised cartridge SHA-256 is
`1aa7c574c2d65fc024f08972929464db0a595c14b9547fd06831243e5086acb1`.
All four bsnes profiles pass. Both original NTSC images also produce all
three key-ons and the expected directory and sample bytes with the revised
cartridge in Mesen. The original failing reports and corrected burst
boundaries are in the same directory. The firmware binaries are byte-identical
across the two fixture revisions.

```sh
python3 -B scripts/probe_sgb_asset_order.py "$suite" alternate-loop.json \
  --trace "$trace" --model sgb2 --order brr-loop-forward --order brr-loop-backward \
  --order brr-loop-tail-once --order brr-loop-tail-invalid --order brr-loop-legacy-range --require-match
ctest --test-dir build -R '^gameboy_sgb_portable_brr_alternate_loop_' --output-on-failure
```

#### Score replacement qualification

The native contract checks the requested passages, pitches, source IDs
and all nine sample bytes. The instrument update also checks the
new envelope. It changes the three pitches from 1602/1698/3210 to
1068/1132/1200 and the envelope from `8F/6F/40` to `8E/AF/60` while
retaining source 4. Run the same authored cartridges on an independent core
with the open IPL or with caller-supplied reference images.

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `score-only-before-play` | `664969d2fede22f44d60e9a4c5777f42989131ae2934c7ba727e7fdb96e4e5d3` |
| `score-only-after-play` | `810b03176f970a871c827be0fc73b717dc290f92e90adb952ef8dc8abc9abf49` |
| `score-with-instrument` | `daa7dcb23769bba71baf11f89393246cb11ac7472777d9a25eb9bf3605991023` |
| `score-only-legacy` | `a5923fc8a0fc5dc0e1320fb4b76b6a99ddcd33647b930981e73dc3389be34b39` |
| `score-only-legacy-overlap` | `c88b76c32e966fe636a99bbf30ca957ccf10becbbedd9f1da72b06fa655e605c` |

The original program comparison and both portable test engines use the
same cartridge hashes. The four portable profiles match all 20 Mesen
checks with the open IPL. The GBB result goes from 4/20 to 20/20.
The four successes on the previous GBB build were the legacy overwrite controls.
All 12 selected native contracts, the optional palette build and
13 qualification-runner tests pass. The four instrument-update
cases pass under ASan/UBSan with leak detection disabled. Ares v147
with the open IPL passes cold boot,
all eight inputs and viewport save-state replay on the four profiles.
All-open bsnes reproduces the previous 180 coherent scanout samples
per profile, with 146/152 distinct NTSC and 174/176 distinct PAL updates
after 250 settling fields. The extracted archives reproduce the same
counter series. The SGB1 disconnect and both SGB2 clock-owner
replay cases pass in GBB across both regions, including the queued
viewport DMA. Four local Tetris Attack smoke checks show changing
viewports and audible output after the final input release. These
reports retain only hashes and scalar observations.

The resumable `qualify-980c004b-ntsc/` and `qualify-980c004b-pal/`
matrices stopped at 95 and 91 passes, respectively, out of 820 per
region, with zero observed failures. They preserve the result identity
for that commit and its exact checker.

Reports and before/after hashes are in
`build-sgb-portable/cooperative-promotion-v2/score-after-admitted-assets/`.
The full suite manifest SHA-256 values are
`6755f32c9970e088f2a57fa0d336339990be6d8c273ffcf9ba2f5ea4edc2cc76`
for NTSC and
`cec68850f91c98b0c916524f2393ac4acb671853cf8e68b86ce4462905ca105e`
for PAL.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_score_only_'
root=build-sgb-portable/cooperative-promotion-v2/score-after-admitted-assets
python3 -B scripts/probe_sgb_asset_order.py "$root/final-ntsc" "$root/repro.json" \
  --mesen /path/to/Mesen --model sgb1 --region ntsc --require-match \
  --order score-only-before-play --order score-only-after-play \
  --order score-with-instrument --order score-only-legacy --order score-only-legacy-overlap
```

### Pack disjoint sample uploads

The two original programs play an authored score with sample headers at
`$4DB0/$4DD0` or `$4DB0/$EE00`. The two regions contain nine bytes
each. The near and far versions both produce DSP pitches
1602/1698/1800, with source 4 for the first note and source 5 for the
last two. The prior replacement requires all uploaded bytes to lie in
one contiguous range and produces no key-ons.

The host now packs the supplied bytes in ascending address order,
leaving gaps out of SPC RAM. It records each original extent and its
translation. Adjacent blocks share one record, including the verified
continuation across screen uploads. A descriptor extension carries
the current records at `$5F90`. Before publishing a DSP directory
entry, the SPC finds the run containing the original sample start,
translates the address, and validates every nine-byte BRR block
against that run's exclusive end. The missing-sample witness points
at a gap. The overlap witness supplies the same byte twice. Both remain
silent in the replacement.

That build limits each transaction to sixteen ascending spans and
extends a staged upload only when the next list begins at the last
span's exclusive end. Its storage budget is `$2700` bytes.

GBB passes all 26 streamed asset checks, including the eight new sparse
cases, and all 16 older catalog and malformed cases. bsnes v115 passes
all eight new PCM checks across both boards. Two independent builds
produce the NTSC manifest SHA-256
`715be6738d0937f56a5fd6d2928cf8daefae37b988d10275d631cd7c6e2d85cb`.

```sh
suite=build-sgb-portable/sparse-sample-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --asset-stream
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-bsnes" --uploaded-music asset-stream-sparse-wide
```

| Cartridge | SHA-256 |
| --- | --- |
| `uploaded-music-asset-stream-sparse-close.gb` | `59e16e5e24e4fd2d1be6718edc12aa3585e755ea90ae9ce3f7c5460aa7336321` |
| `uploaded-music-asset-stream-sparse-wide.gb` | `b8284c59162cba30eb9cbf11747446bdd5189c9e14b312181c3b5600f85db73b` |

Both original board programs also play two sparse samples supplied in
reverse order. When the score, samples and catalog arrive on separate
screens, both originals play the two samples in either upload order.
The replacement now packs runs in arrival order and searches their
original address ranges independently. A later sample-only upload can
continue a still-staged sample set across a gap. Each new range is checked
against all admitted ranges before any bytes are sent to the SPC. The
cross-screen overlap control leaves the second sample unavailable and
the complete score stays silent. The storage and record budgets are
unchanged. A BRR sample still has to fit in one packed contiguous run.

#### Loading samples before the score

The loader had required an admitted score before accepting a
sample-only transfer. It also cleared the admitted sample extent when
the first score arrived. A cartridge can now stage documented sample
bytes and their directory and instrument records before the first
score. The host retains those validated extents when the score arrives
and still applies the existing asset invalidation rules on replacement
of an admitted score. At checkpoint `8257dff` an asset-only upload left
the SPC in IPL. The uploaded score could play once supplied, but a
`SOUND` request between those steps produced no resident music.

The witness uses the same authored BRR objects at `$7200` and
`$EE00`, the same two instruments and the same three pitches in each
order. It compares score first, sample first, combined assets first
and catalog first. A fifth case issues `SOUND` before the score arrives,
then asks again afterward. The observer retains DSP pitch, source
and envelope at the three voice-2 key-ons. The original-run observer
allows earlier boot sounds. GBB records delivered sound packets.
Mesen marks the guest instruction immediately preceding each packet.

With the same cartridges, both caller-owned original programs in
Mesen produce all three expected notes in each of the four upload
orders. The preceding `4299ab1` portable loader only plays the
score-first control. Its GBB traces deliver the score
request for the other three orders and show zero authored key-ons.
With the correction, the checked traces show pitches
`1602, 1698, 1800`, sources `4, 5, 5`, and ADSR bytes
`8F/6F, 8E/AF, 8E/AF`. The two-request control produces one
three-note score after the real score upload.

The four CTests matching `^gameboy_sgb_portable_asset_order_` rebuild both
regional image pairs, tests sample-before-score, and exercises the
two-request control on all four profiles. Those cases improve from
0/8 to 8/8 in GBB with identical input hashes and exactly three
key-ons per corrected trace. Reports retain the before/after executable
and cartridge hashes under
`build-sgb-portable/spc-asset-order-v1/verified/boundary/`.
GBB also passes all 20 full-order cases across the four profiles.
Those reports are alongside the boundary checks in `full-asset-cases/`.
Mesen with the open IPL passes both focused cases in all four profiles.
The reduced reports in `verified/mesen/` record the guest marker and
the SPC key-ons. The original programs' Mesen comparisons are in
`reference/`.
The new asset-order CTest passes alongside the legacy sound-hook,
port-ownership and combined palette contracts. The witness expects a
specific pitch, sample source and ADSR sequence. Full waveform
qualification and other commands before first score delivery are open.

The original two-request control also plays a resident note between
the requests. Mesen records pitch 1265 and source 56 at fields 499
and 418, in SGB1/SGB2 order. The three uploaded notes start at fields
568 and 492. The `8257dff` implementation preserved the uploaded notes
and left the interval before the score silent. Asset-only uploads now
restart the known resident entry when its code is intact. The packed
samples and catalog stay in SPC RAM. The next upload obtains the IPL
again before executing the normal transfer. The host can queue a
`SOUND` request during the bounded resident restart. It waits for a
valid score before attempting to install its native-format score player.
Large preloads can reach the SPC address used for the cached score
driver. After an overlapping upload, the host uses its normal
incremental IPL installer when a score becomes available.
The `cache-overlap` variant sends five additional sample screens to
exercise that boundary. On both boards in NTSC and PAL, loading through
the overwritten cache sends the SPC to address `$0106`. Invalidating
the cache restores the three uploaded notes, source values and ADSR
bytes in all four cases. The reports preserve the input hashes and
trace outcomes in `preload-cache/cache-overlap/` and
`preload-cache/pal-overlap/`.

The exact preload builds pass eight GBB sample-first and two-request
checks and four Mesen two-request checks using the open IPL. Each
two-request check requires both the resident key-on between requests and
the subsequent uploaded score. Their reports are in
`preload-cache/qualified/`. The regional firmware-only rebuilds match all
seven images. The three CTest contracts for asset order, sound hooks and
palette builds pass together.

```sh
suite=build-sgb-portable/spc-asset-order-v1/preload-cache/pal
python3 -B scripts/probe_sgb_asset_order.py "$suite" asset-order-gbb.json \
  --trace build/gameboy_snes_65c816_apu_trace --model sgb2 \
  --order sample-first --order early-sound --require-match --require-resident
python3 -B scripts/probe_sgb_asset_order.py "$suite" large-preload-gbb.json \
  --trace build/gameboy_snes_65c816_apu_trace --model sgb2 \
  --order cache-overlap --require-match
LD_PRELOAD="$(c++ -print-file-name=libstdc++.so.6)" \
  python3 -B scripts/probe_sgb_asset_order.py "$suite" asset-order-mesen.json \
  --mesen /path/to/Mesen --model sgb2 --region pal --order early-sound \
  --require-match --require-resident
ctest --test-dir build -R '^gameboy_sgb_portable_(asset_order|sound_hook|palette_contract)$' \
  --output-on-failure
```

| Cartridge | SHA-256 |
| --- | --- |
| `uploaded-music-asset-stream-sparse-reverse.gb` | `dd21f529571a5e1df0cd53b18330a078aa46598aab6c45d098ebf6a694ca10b6` |
| `uploaded-music-asset-stream-sparse-separate.gb` | `a04a62683e499aacda30c5cccfadf1fb060df942b887143c56926c33ed52f261` |
| `uploaded-music-asset-stream-sparse-separate-reverse.gb` | `bdeeb976697d126a675982cd89c7dfde59e65bf464a21c37d6e7cef7120addf4` |
| `uploaded-music-asset-stream-sparse-separate-overlap-invalid.gb` | `d2aaaa512115877c85f27f261d2d788ddaa5f64c288a0236205eaed6ba318228` |

The first three hashes match the probes used on both original programs.
The original and replacement traces all give DSP pitches 1602/1698/1800,
with SRCN 4 for the first note and SRCN 5 for the last two. The exact
NTSC `sample-order-v2` manifest SHA-256 is
`f368f0092a3ca437fc5d0b8a3964230947c8b07a8e8b2cd4aa24c79067d30d27`.
Two builds reproduce `SHA256SUMS`. GBB and bsnes v115 both pass the eight
new cases, including cross-screen overlap rejection on both boards.

```sh
suite=build-sgb-portable/sample-order-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --asset-stream
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-bsnes" --uploaded-music asset-stream-sparse-separate-reverse
```

#### Larger sample sets and echo space

The 11 KiB capacity witness splits sample data across three `SOU_TRN`
screens. Its second sample lies beyond the previous `$2700` allocation.
The old replacement plays no notes on either board. Both private original
programs play the three expected pitches in the ordinary and echo variants.
The six-frame variant also gives the three pitches with the original SGB2
program. GBB stops in an unsupported SPC opcode when tracing the original
SGB1 program on that rapid variant. bsnes independently reaches audible
output with the original program, and the GBB SGB1 trace alone cannot be
used to classify that original's note sequence.

The replacement can now allocate packed samples up to `$FEFF`, reserving
the top page. On each catalog install it computes the largest echo ring
that still fits above the allocated bytes. The SPC uses the same admitted
delay for `EDL` and `ESA` at initial setup and at later `F7` changes.
The 11 KiB fixture's requested delay 15 produces `EDL=14` and `ESA=$8F`
in the replacement and `15/$87` in the original programs. This is a
compatibility limit of the replacement's RAM layout. The three key-ons
and their sample IDs agree on both boards. The echo delay and PCM for
this case still differ. This milestone held sixteen runs and at most
`$9F00` sample bytes. The next milestone below expands that limit.

| Cartridge | SHA-256 |
| --- | --- |
| `uploaded-music-asset-stream-capacity.gb` | `50663ffa64dce3730d0d25a5be4083888f40a8917e4e4eef3e0fd2bbc1e2c1ff` |
| `uploaded-music-asset-stream-capacity-rapid.gb` | `8697f8744818055923ff5b73c9a8b2ab637600ba1a0f68c37e08d898ed01fe74` |
| `uploaded-music-asset-stream-capacity-echo.gb` | `7d6ad3a4034922ea85a01c399a6993b06ff2dc30faf364ca7ed40af6b18972c8` |

Both GBB profiles play all three in the bounded trace using the same
cartridge bytes, at pitches 1602/1698/1800 and SRCN 4/5/5. The existing
echo slide and shared echo contracts pass 6/6 and 10/10 on this player.
All six bsnes v115 PCM checks pass, including the silent tail after the
large echo case. The full GBB streamed-asset selection passes 40/40.
Two builds reproduce every checksum. The NTSC manifest
SHA-256 is `6a9494c42fbd7beaa84fc1ec80931399df21ef76abdf827e903398ebf2770a55`.

```sh
suite=build-sgb-portable/sample-capacity-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --asset-stream
```

GBB's SPC700 now executes `OR A,(X)`, `AND A,dp+X`, and `CLRV`. An
authored test verifies direct-page selection and wrap, N/Z and preserved
flags, the indexed idle, and the dummy successor reads.
[SPC700 instruction reference](https://wiki.superfamicom.org/spc700-reference).
With the original SGB1 program, the 9.75 KiB control reaches the
8,600,000-instruction bound with four `SOU_TRN` deliveries, one
`SOUND` delivery and 51,362 nonzero samples after that packet. The rapid
11 KiB case advances past the old `$0C2D/$06` stop, then stops at
`$0C1D/$17` in the same SNES instruction. The rapid-case divergence
in the bounded GBB host remains unresolved. GBB now executes that indexed
indirect OR and reaches `$0C21/$FF` (STOP) in the same SNES instruction,
with the same 742 nonzero post-SOUND samples before the stop. This
extends the trace without establishing why the original took that path.
The new opcode contract checks both address wraps and the read order.
All 1,000 SingleStepTests vectors put the indexing wait before the two
pointer reads for `$17`.
[SPC700 single-step reference vectors](https://github.com/SingleStepTests/ProcessorTests/blob/bb11756436da8fd16cce86aef63dc6725f48836f/spc700/v1/17.json).

The same six-frame cartridge now reaches the 8,600,000-instruction bound
with the original SGB1 program at the explicit 1,025,280 Hz comparison
clock. It delivers all four `SOU_TRN` packets and the `SOUND` packet.
The three KON writes select voice 2 and pitches 1602, 1698 and 1800.
The earlier run at 1,024,000 Hz remains recorded above. The oscillator
setting restores this witness in the bounded host. The bus event that
first diverges and the hardware's tolerance to clock variation remain open.

```sh
suite=build-sgb-portable/palette-lightness-v2
build/gameboy_snes_65c816_apu_trace /path/to/sgb1.program.rom /path/to/spc700.rom \
  --sync-gb-sgb1 "$suite/uploaded-music-asset-stream-capacity-rapid.gb" \
  /path/to/sgb.boot.rom --ppu-dma-timing --fractional-apu-sync \
  --host-bus-timing --apu-clock-hz 1025280 --instruction-limit 8600000 \
  --sound-event-trace-output /tmp/sgb1-rapid-clock.csv
```

The separate echo-boundary fixture reaches `ROL !abs` and `CBNE dp,rel`
in the private program. GBB now executes both with the observed
read/write and displacement order. The authored CPU contract covers the
rotate's single data read and fifth-clock write and both branch outcomes
without changing the processor flags.
[ROL vectors](https://github.com/SingleStepTests/ProcessorTests/blob/bb11756436da8fd16cce86aef63dc6725f48836f/spc700/v1/2c.json) ·
[CBNE vectors](https://github.com/SingleStepTests/ProcessorTests/blob/bb11756436da8fd16cce86aef63dc6725f48836f/spc700/v1/2e.json).

#### Full documented sample address band

The banked `uploaded-music-asset-stream-capacity-full.gb` fixture uploads
one score, 41,296 sample bytes in eleven screens, and the directory and
instrument entries. It fills the documented `$4DB0–EEFF` address band.
It places distinct looping BRR blocks at the endpoints. Its SHA-256 is
`5d94880dd162d7845b877b69de2068d44bf05f31b18df1162bfc1ecbe7047745`.
[Nintendo sample upload ranges](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=151).

The preceding firmware omitted the block beginning at `$DD68` after
hitting its capacity limit. The final block was still uploaded as a
separate run. Both pitches remained audible because that hole held
padding and both endpoint samples still arrived. The new contract
therefore checks the entire byte span, one uninterrupted admitted
region, and both DSP directory entries as well as the key-on pitches.

The voice envelope records now occupy `$5700–57FF`, the tremolo and
amplifier state and region table are in `$5C00–5CEF`, and the packed
range is `$5DB0–FEFF`. Both GBB profiles retain all 41,296 sample bytes
and resolve the two sample and loop addresses to `$5DB0/$FEF7`. The
exact same cartridge completes and falls silent in bsnes v115 on both
boards. Both private originals store the endpoint samples at their
original addresses and play the same pitches 1602/1698/1800 and sample
IDs 4/5/5 as the replacement. This full-span witness uses delay zero.
Larger allocations still leave less RAM for echo. The NTSC
`full-samples-v1` manifest SHA-256 is
`c061b5840fca48677642db2981cd6ac264792c10c700e8c17c03f24192ec3526`.
The 42 streamed-asset, 10 shared echo, six echo slide, six tremolo and
eight pitch-envelope checks pass in GBB. Twelve PCM checks covering
full and large uploads, sparse reverse order, echo, paired pitch envelopes
and paired tremolo pass in bsnes. A second build reproduces every hash.

```sh
suite=build-sgb-portable/full-samples-v1
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --asset-stream
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-full" --uploaded-music asset-stream-capacity-full
```

#### Thirty disjoint sample regions

Both privately supplied original programs play an authored score with
30 disjoint BRR blocks, one for each nonresident source slot. They
produce pitches 1602, 1698 and 1800 when the catalog and samples arrive
together, and when the two halves arrive in descending address order on
separate screens before the catalog. The preceding portable images
produce no key-ons in either case. Their validator rejects the
seventeenth disjoint region before sending any bytes for that transfer.

The host now keeps up to thirty six-byte translation records. The live
table stays in low WRAM. The saved table occupies `$7E:0D00–0DB3`, with
the native stack above `$0E00`. The SPC table occupies `$FF08–FFBB`,
above the highest echo write and below the `$FFC0` IPL window. The
packed sample budget and the source and instrument slot counts stay
the same. An eight-bit SPC index covers all six-byte records. The
existing overlap and BRR extent checks still apply. A looping sample
must fit in one admitted run. [SPC RAM and IPL memory map](https://snes.nesdev.org/wiki/S-SMP).

| Authored cartridge suffix | SHA-256 |
| --- | --- |
| `sparse-catalog` | `de2595d263f5235e14a52215050d872505e8ccb5f3e342e6df74aaf43af42ac0` |
| `sparse-staged-catalog` | `697aa92b56f10e8fb2417f43c8d8f6a86d385ceeb868d7cf44b17fe3f3022d9d` |
| `sparse-catalog-echo` | `e93688570d20259212ca6abac923965cb06d6effab678048feff770f89c339ca` |

The native witness checks all thirty extents, DSP directory entries
and BRR blocks as well as key-ons through the first and last sources.
The echo variant plays with `EDL=15` and `ESA=$87` in the original
programs and the replacement. The replacement leaves the entire table
and all sample bytes intact. All twelve combinations of
board, region and cartridge pass in GBB and produce audible PCM in
all-open bsnes v115. All four bsnes controls with the existing 11 KiB
echo fixture pass as well. Mesen 2.1.1 uses all three open images for
both boards and regions and reproduces all fifteen timed DSP writes
after restoring the live effect. Full upload and comparison reports are in
`build-sgb-portable/sparse-catalog-v1/`.

Each regional native streamed-asset selection passes 46 cases with the
same firmware images. Those runs use the manifests before adding the
echo cartridge, which was run separately on all four profiles. The
final suites change only that cartridge and the inventory files. Ten
native CPU, audio, link, firmware and boot contracts also pass, along
with the native two-program SPC takeover on all four profiles. The
180-field viewport sequences match the 24-tile milestone exactly at
the same 250-field settle point on all four profiles.

```sh
root=build-sgb-portable/sparse-catalog-v1
for region in ntsc pal; do
  python3 -B scripts/build_sgb_portable.py "$root/repro-$region" --region "$region"
  python3 -B scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
    "$root/repro-$region" "$root/repro-observed-$region" --asset-stream
done
```

### Prepare the uploaded-score player at boot

The host now loads its own score player into unused SPC RAM at `$A000`
while the Game Boy is held in reset. In the first implementation, a small
SPC routine at `$4F00` copied the player to its execution addresses after
the first recognized score list. The SNES host continued polling the ICD
while the SPC was busy. The current build starts that copy when the first
valid `SOUND` requests playback. That leaves earlier screen uploads free
to share an uninterrupted IPL session. The host then publishes the latest
asset descriptor and starts the player. Ordinary uploads can replace any
of these RAM areas, so they invalidate the cache and retain the IPL path.
[Rapid-upload investigation](#rapid-uploads-during-the-cache-promotion).

The resident effects and score driver keeps DSP echo writes disabled.
The portable score player's caller assets occupy `$2B00–4DB0` and
`$6000–86FF`, below the cache. By the time the score player can enable
echo and overwrite its cached copy, it has already been moved into
executable RAM. The build rejects overlap with the IPL or the player's
scratch area. In the GBB SGB2 trace the copy command runs at SNES master
clock 26,658,894 and IPL publishes `BB` at 30,659,548. The elapsed time
is approximately 200,745 SPC clocks or 11.2 NTSC fields. Preloading
the 11,680-byte image costs about 0.34 seconds of additional cold startup
in the bounded GBB host.

The unchanged `uploaded-music-effects.gb` now passes its sustained-effect
window in bsnes. GBB also measures the score alone, the overlapping B19
effect, B19 after the score stop, and silence after the effect stop on
both boards. The two score and asset regressions still pass 12/12 and
18/18 respectively. The late chime from the longer startup initially
made invalid-score tests report audio. The Libretro checker now boots a
control with the same cartridge header and an idle entry point. It
matches the startup PCM, retains both recordings, and keeps the original
thresholds for score output, effect duration, and final silence.

```sh
suite=build-sgb-portable/spc-boot-cache-v1
trace=build/gameboy_snes_65c816_apu_trace
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_gbb.py "$trace" "$suite" "$suite-gbb-effects" --uploaded-effects
python3 scripts/check_sgb_portable_duet.py "$trace" "$suite" "$suite-gbb-score" --score-range
python3 scripts/check_sgb_portable_duet.py "$trace" "$suite" "$suite-gbb-stream" --asset-stream
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-bsnes-effects" --uploaded-music effects
```

The NTSC manifest SHA-256 is
`bbbd12d655777b211f72b8e475442245aad40bbc81250a3dba2c8cbfb166f573`.
The PAL manifest SHA-256 is
`656437287b0f59aa2c170093606b6437af461e58aeb28c3b9a0e6065a5efb579`.
SGB2 also passes the effect check at 50 Hz in PAL bsnes. Both NTSC
images boot and pass the viewport and eight input checks in ares v147.
Exact retail cold-boot latency and behavior on physical hardware remain
unmeasured for this startup path.

The wider bsnes inventory also caught a rendering regression in SGB1's
port-2 menu check. Immediately after controller 2 resumes gameplay, eight
pixels on the first viewport scanline are white where the preceding image
and test oracle both show yellow. The unchanged multiplayer cartridge and
the other eight observations in that run agree. This exposed a display
timing problem under the new cold-start phase and is tracked separately
from the effect timing repair.

The bad line was already present in the ICD-to-WRAM stage. In the
Libretro captures immediately before publication, the tile at
`$7E:2070` begins with `00 00` and continues with seven correct
`FF 00` pairs. The next frame has those exact bytes in the inactive
VRAM tile set and shows the eight white pixels. The tilemap and CGRAM
values stayed the same across the failing frames.

The ICD can reclaim a completed bank between the pre-DMA status
check and the end of a read. The host now rechecks the bank after
the DMA and advances the capture only if the selected bank is still
outside the write head. A rejected row stays unpublished. The
same `--menu-port2` regression passes with the new check. The
all-row counters remain coherent, with 131/179 and 148/179 updates
on SGB1 and SGB2 after 150 settling frames, compared with 141/179
and 154/179 before the guard. SGB1 still misses the documented
140-update target with the guard. Earlier trials that skipped the
oldest bank altogether reduced throughput to 97/179 and 93/179.
[ICD2 bank ownership and timing](https://gbdev.gg8.se/wiki/articles/ICD2).

```sh
suite=build-sgb-portable/viewport-dma-recheck-v6
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb1 "$suite-sgb1-menu" --menu-port2
python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
  "$suite" sgb1 "$suite-sgb1-rate" --all-rows --min-updates 140
```

The NTSC manifest SHA-256 is
`da53a96f74a7b36032b34b850a91e8e3a574b95b869fc1c37791218573d0ca48`.

A later SPC build changed the phase at which the GB was released and
exposed a split-upload bug in the existing `--attribute-files` witness.
During `setup-freeze` on SGB1, the palette store and CGRAM selection were
correct. The displayed pixel at `(49,40)` was blue instead of red. The first
split DMA had left `frame_ready=2` and the full-image channels armed. On the
next field, the fast path bypassed the second-half dispatcher and used the
old DMA registers. The split path now disarms the full-image channels at
the point where it commits to the first half, including the late decision
after a full upload has already been prepared.

The `phrase-loop-split-fix-v1` manifest SHA-256 is
`21eec80acca354a61f9e7e130ecdc43d0dacf4aec96dc2444f0cc1c48db57caf`.
The unmodified cartridge passes `--attribute-files` after the fix on
both profiles. The separate `--transfers` and `--menu-port2` checks also
pass on both. The all-row witness observes 133/179 and 145/179 complete
updates. Every sampled frame has a coherent counter on all 18 rows.

After initial setup, the host now enables `MEMSEL` and runs its polling
code from the FastROM mirror at bank `$80`. ROM fetches take six master
clocks there. The data bank remains zero. Reset, vectors, and the low-bank
cartridge entry points keep their original addresses. A caller in bank zero
can still use either original near-entry stub. I/O addresses and the
eight-master-clock DMA byte slots remain the same.
[SNES CPU bus timing](https://wiki.superfamicom.org/timing).

| NTSC bsnes v115, all 18 rows | SGB1 updates / 179 | SGB2 updates / 179 |
| --- | ---: | ---: |
| Split-path fix, 150 settling frames | 133 | 145 |
| `viewport-fastrom-v1`, 150 settling frames | 143 | 151 |
| `viewport-fastrom-v1`, 650 settling frames | 136 | 157 |

Each group's 180 frames has consistent counters in all rows. SGB1 still
misses the 140-update requirement at the longer settling point. The
GBB DMA trace reaches its instruction bound in bank `$80` on both boards.
It records 2,179 and 2,406 ICD row requests with a complete selected bank
at every request. The score and asset checks still play the shared-repeat
and reverse-order upload witnesses on both profiles. The exact NTSC
manifest is `f214a57c6c1ab3f01f7713fc05cd3129f132d9ab9c3a4b3b45970d1bab51d04b`.
The PAL manifest is `58db9d4b067f8eff93e61126c647dd4fb997159dd7038f1978aff6dc017c1d6b`.
Two NTSC builds reproduce every checksum. Both regions pass the WRAM
takeover/return contracts in bsnes, and both NTSC boards pass the palette
upload and port-2 menu checks. PAL LCD lifecycle and mouse pass on both
boards. GBB reproduces all five cartridge WRAM markers and the uploaded
score overlap/stop observation on both boards.

The host now checks for an already prepared viewport at the start of
VBlank before running the normal audio and packet polling path. If an
ICD packet is waiting, firmware handles it first, so a ready image cannot
overtake a mask command or a new transfer. The ordinary display-layer
tests and conservative full-transfer cutoff still run. At 650 settling
frames the same all-row cartridge improves from 137 to 144 updates on
SGB1 and 154 to 155 on SGB2. At 150 settling frames it gives 143 and 157.
All four 180-frame windows are coherent across the 18 rows. They still
show repeats and two-frame advances. The originals' 179/178 counts
remain the comparison target.

The bounded GBB trace reaches 2,400,000 instructions on both boards.
It records 2,348 and 2,388 row DMA requests, all selecting a full ICD bank
at the request boundary. Two builds reproduce every checksum for
`viewport-earliest-v2`, whose NTSC manifest SHA-256 is
`eb26dd61a026259efd5940ae2bd8f88b79bc5ad402e878870a1d92390f2966ed`.
GBB paired-note, carried-note and terminal-note checks pass 6/6, 12/12
and 4/4. The PAL images pass LCD lifecycle, mouse and cartridge WRAM
on both boards. Their manifest SHA-256 is
`423e33ce7001e3666401ab5711082f50723cf0ecf22d89a6f647e35809a29d82`.

The full bsnes run later exposed an SGB1 regression on the same
six-frame score upload that had already passed. The first two captured
blocks still extended the score to `$4AF0`. After the second SPC upload,
the working build armed the third screen at host frame 102 and captured
its final 16 bytes at frame 103. The faster polling build had no third
capture and tried to start the incomplete score. A separate trial that
disabled the fast path only for a masked viewport still missed it.

The current host restores the regular packet/row polling order before
VBlank. The earlier guard that rejects DMA from a reclaimed ICD bank
and the bounded full-viewport DMA within VBlank remain in effect. The
identical six-frame cartridge plays on both boards again in bsnes;
the truncated upload remains a separate silent control. The time
spent forwarding a large captured block to IPL can still prevent
the host from polling ICD. A cooperative upload would need to keep
the source buffer and next screen capture separate. The observed
failure establishes a timing dependency on host polling, not a
hardware limit on the six-frame cartridge. The same NTSC images pass
the rapid score and rapid sample-bank controls on both boards. The
all-row witness gives 139/179 and 151/179 coherent updates at a
650-frame settle. The transfer fix takes precedence over the earlier
viewport cadence improvement. The
`viewport-transfer-safe-v1` manifest SHA-256 is
`d2e26654bfd0fbea49ef9d7c6cd76fe1382985d3d0c7752ca3d2ae8b09d6037f`.

A second early-poll trial guarded pending packet fragments and every
sound-capture, queued SOUND, promotion and driver-install state. bsnes
passed the valid and truncated six-frame score banks and the rapid
11 KiB sample bank on both profiles. At 650 settling frames, the all-row
witness measured 140/179 and 156/179 complete updates with the guard,
against 143/179 and 156/179 with the `mouse-palette-tools-v1` firmware.
All 18 rows agreed throughout all four captures. The extra polling
checks produced no throughput gain in this trial. The released source
keeps regular polling order. The trial binaries are in
`build-sgb-portable/viewport-audio-guard-trial`, manifest SHA-256
`741c4e9c366ef4ed06a89474814bf7a10594bd6b282fff6f6616174ef6263f08`.

```sh
suite=build-sgb-portable/viewport-transfer-safe-v1
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  for case in score-six-frame-bank score-six-frame-bank-invalid; do
    python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "$suite-$model-$case" --uploaded-music "$case"
  done
done
```

```sh
suite=build-sgb-portable/viewport-earliest-v2
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  for settle in 150 650; do
    python3 scripts/check_sgb_portable_video_rate.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "$suite-$model-$settle" --all-rows \
      --settle-frames "$settle" --min-updates 140
  done
done
```

GBB's bounded 65C816 now implements indexed absolute `BIT` and `ORA` to
trace the host mask updates. The CPU test checks the two accumulator widths
and bus clocks with and without a page crossing. A first version left
uncleared catalog bytes that GBB's zero-filled SNES WRAM concealed. bsnes
exposed the nonzero bytes before playback. Clearing the entire mask before
processing a list restores both the new and existing asset cases.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/native-asset-extended-v6 \
  build-sgb-portable/asset-regressions --asset-redirect
```

The portable loader accepts uploaded song IDs 1–15. The SPC reads the
selected directory word at `$2B00 + 2 × (ID − 1)` within the supplied
extent and validates the whole selected score before playing it. The
owned directory fixture requests 4, 8, 15 and 16, with a different note
for each entry. Both original programs keyed voice 2 for the first
three requests and stayed silent for 16. Single-request controls for
42 and 127 also stayed silent. Both portable profiles produce three
corresponding note onsets, while the previous firmware produces none.
bsnes v115 independently records three separate audible intervals for
each profile. This checks uploaded song selection. The
[resident music selections](#resident-music-selections) have their own
catalog and test.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-directory-suite \
  build-sgb-portable/directory-observations --directory
```

The native interpreter also handles the A and B effect fields on separate
DSP voices while the uploaded music plays. The portable builds share the
same authored preset data and BRR assets across the two driver paths.
`--uploaded-music effects` checks that an active effect remains audible after
a score-only stop and that the following effect stop brings the output back
to silence. bsnes and GBB passed this sequence on both profiles. In GBB, the
SGB1/SGB2 peaks were 454/452 with music alone, 1691/1695 with music and
effect, 1169/1177 with the effect alone after the score stop, and 1/1 after
the effect stopped. Multichannel phrase
scheduling, full song control, instrument coverage and soundtrack-wide
validation remain open.

The uploaded-score driver handles `SOUND` fade-out and fade-in on SPC
timer 2. A new request changes the target from the current level. The
separate score timer retains its phase. Dry master volume moves between
96 and zero in single steps. Signed echo returns follow the same envelope
as an authored mixing policy.

The owned fixture requests B19, waits for full volume, mutes, restores,
then stops. On both locally supplied retail programs, the trace records
96 down writes and 96 up writes on each master register. Most intervals
are about 12,288 SPC cycles, interspersed with intervals of about 10,240.
The mean is 11,900–11,922 cycles across boards and directions. The
replacement alternates waits of six and five timer pulses in a ratio of
5:1. It produces the same stereo level sequence at a mean of
11,942–11,944 cycles across both models.

`--uploaded-fade` verifies the two volume registers, adjacent intervals
and four PCM windows. Both portable profiles gave peaks 865, 0, 865, 0.
bsnes also verified the two audible regions and the final silent tail.
The original effect's sound and duration differ from the authored B19
effect. The trace establishes the master register envelope independently
of those PCM differences. The GBB reference run uses the retail program
as an opaque binary through its bus and IPL. The comparisons do not
establish physical per-step phase or echo response.
[SOUND mute semantics](https://eldred.fr/pandocs/SGB_Command_Sound.html).

```sh
python3 scripts/check_sgb_portable_gbb.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/vendor-duet-v6 \
  build-sgb-portable/gbb-uploaded-effects --uploaded-effects
python3 scripts/check_sgb_portable_gbb.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/vendor-fade-reference-curve \
  build-sgb-portable/gbb-uploaded-fade --uploaded-fade
```

For either original, use the same `uploaded-music-fade.gb`
(SHA-256 `6322ebfb2b9ebbad0ff92779fee7d2ce317ffdf0da17b979edec722b1eb6c6d5`).
Pass the locally supplied program, IPL and applicable board boot image to
the trace executable with `--sync-gb-sgb1` or `--sync-gb-sgb2`, plus
`--ppu-dma-timing --native-gb-input --fractional-apu-sync --host-bus-timing
--instruction-limit 11500000 --sound-event-trace-output /tmp/original-fade.csv`.
The master volume addresses are `0C` and `1C`. Bound each ramp between
successive SOUND packet timestamps from the same run.

The portable SPC parser follows finite `EF` calls and returns to the
stored continuation after the requested number of executions. Duration
and articulation stay live across repeats and return. The parser rejects
zero counts and uses the same bounded reads in validation and playback.
The three established one/two/three-repeat fixtures produced 4/6/8 key-ons
respectively on both GBB profiles, with the expected repeated notes and
distinct continuation. Intervals were 85,513–88,564 SPC cycles, inside
the original 84,000–92,000 cycle range. The authored fallback instrument
produced pitch 2136 for the continuation where the original instrument
produced 2140. The repeated notes used pitch 1068 and 1132 on both.
Both bsnes profiles also passed the full three-repeat PCM check using
`--uploaded-music calls`. [Original reference evidence](sgb-subroutine-fixtures.md).

A call made inside another call replaces the active return address and
repeat count for that voice. Both privately supplied originals play pitches
1068, 1132, 1200, 1132 and 1200 on the owned `call-replaces-return` fixture.
They play the opening note of the outer phrase once, repeat the inner phrase
twice, and finish without playing the outer caller's continuation. Their
inter-onset intervals are 86,089–88,446 SPC cycles. The fixture's SHA-256 is
`94dfa08bd3afc71e524b4ef7ff60ae1b7d1f4d7ca50afb91bfe6d6f1b3792c46`.

The previous portable images reject the fixture before key-on. The new
images produce the five observed pitches within one DSP pitch unit on
both profiles. The separate self-call has no finite return. The validation
budget rejects it before playing its first note. This case tests a safety
bound in the replacement and has no physical reference claim. Both profiles
pass the existing solo controls in GBB and the normal, replaced and
recursive call checks in all-open bsnes v115. The NTSC manifest SHA-256 is
`5eb8d685636e81421e1b8c49ae1cc6bf1fd0c342a6c211a632edd3f4eab68a81`.
The PAL archives play the same call on both boards in bsnes. The latest
NTSC archive's corresponding full suite passes all 16 cases of shard 2
of 32, with 502 cases in the full inventory. The three selected native
SPC700, IPL and 65C816 contracts also pass under ASan/UBSan with leak
detection disabled.

```sh
suite=build-sgb-portable/call-replaces-return-v1
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-dsp" --call-replacement
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-nested" --uploaded-music call-replaces-return
```

The bounded two-track path handles the original one-note-per-track,
first-ending-track witnesses on channels 2 and 3. It validates both
tracks before audio, prepares the two DSP voices and starts them with one
`KON=0C`. The two asymmetric fixtures advance at the short track's end,
independently of which track is shorter. The equal-duration control
advances later. GBB produced pitches 1068/1132 followed by 2136/2136,
where the original fallback comparison uses 2140 for the final pair.
GBB's interval is about 96,200 SPC cycles for either asymmetric case
and 184,300 for the control. This is roughly 8,000–9,000 cycles later
than the original reference. The trace shows most of the excess after the
first pattern's duration ends, while the serial parser prepares the next
two voice setups. The measurements describe the first implementation.
[Reference timing and fixture hashes](sgb-phrase-fixtures.md).

Either track can use a rest while still contributing to the first-ending
pattern duration. The same score skeleton starts with voices 2/3, voice 2,
voice 3, or no voice in the four fixtures. Both original board programs
produce the corresponding first `KON` mask of `0C`, `04`, `08`, or no
write, then start both voices in the second pattern. The preceding portable
driver rejected all three rest variants before any audio. With one silent
track the two original `KON` writes were 88,735 cycles apart on SGB1 and
88,271 on SGB2. The portable regression checks DSP writes, duration and
pitch on both models. It also checks audible continuation and quiet
completion using the external bsnes core.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/duet-rest-final \
  build-sgb-portable/duet-rest-observations
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/duet-rest-final sgb2 build-sgb-portable/duet-rest-bsnes \
  --uploaded-music duet-rest-0
```

The loader also preserves a `SOUND` packet that arrives while its own SPC
program is starting. Packet reception leaves the command intact until the
driver publishes readiness, then dispatches it in order. The handshake has an
eight-VBlank deadline. On timeout, command reception resumes and a
subsequent upload can recover audio. This bound applies to the host's own
vendor-format loader and does not claim ownership of arbitrary uploaded SPC code.

The existing [sparse-score reference fixtures](sgb-native-score-sparse.md)
provide solo streams for channels 2 and 3. Both retain their corresponding
physical DSP masks, note timings and three call repetitions. The fixture
also exercises early command delivery after a 2 KiB score upload. The preceding
build drops the first command before mailbox readiness. With deferred delivery
and channel-3 routing, the same command sequence produces eight correct
key-on masks on each board and channel. Relative note spacing stays within
the fixture's original 84,000–92,000 SPC cycle interval. Fallback pitches for
notes 26 and 36 are 1199/2136 in this driver and 1200/2140 in the reference.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/solo-ready-final \
  build-sgb-portable/solo-observations --solo
```

### Isolated playback on all eight DSP voices

The portable loader reads all eight voice pointers before choosing a
renderer. Any one populated slot can play through its corresponding DSP
voice. The shared-clock scheduler also handles any group of two to eight.
The eight authored single-track cartridges use the same three pitches
and change only the track position. For voices 0, 1 and 4–7, both original
programs gave the corresponding key-on mask on all three notes. Their
onset intervals were 84,569–84,608 and 88,050–88,057 SPC cycles. The
corresponding portable check uses the measured range and its existing
authored pitch fallback. All 16 portable DSP trace checks passed in GBB.
bsnes v115 independently verified all 12 new board/voice PCM runs.

The replacement gives an effect precedence on a shared DSP voice until
it stops or decays. It continues the score timeline while that voice is
occupied and avoids keying off the effect at score completion. This is
an interim ownership policy. In the two original SGB2 collision traces,
B19 occupies voice 5 and suppresses score onsets, while A19 uses voice 7
and allows music on voice 6 to continue. The portable uploaded-score
driver now also allocates A19 to voice 7, as verified above.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-eight-single-mix-margin \
  build-sgb-portable/eight-voice-observations --voices
```

### Multiple events on paired tracks

The shared-clock renderer now keeps one parser context, duration and
gate countdown for each DSP voice. A nonzero pattern pointer admits
the corresponding voice. A release only affects voices the score owns,
and voices occupied by effects keep advancing their score cursors.
At each score tick the driver collects simultaneous onsets into a single
DSP write. The first due terminator advances the pattern. The silent pass
checks the complete score, including clipped tails, before playback.

The authored polyphonic fixtures cover sparse pairs 0/7 and 1/5,
alternating even/odd groups in an eight-voice pattern, and a malformed
late event. GBB and both original programs give the same four masks
for every valid case. The eight-voice case writes `FF, 55, AA, FF`.
Between these writes the originals take 50,092–50,096, 25,720–26,794,
and 81,269–82,215 cycles. The portable timing bounds cover up to
92,000 cycles at the pattern transition. The authored fallback pitches
differ by up to eight DSP units in these fixtures.

The previous portable images pass only the malformed controls. Both new
profiles pass all eight DSP-trace cases in GBB and all eight PCM cases in
bsnes v115. The existing simultaneous, asynchronous, first-rest and
solo-tie regressions also pass in GBB.

Later additions brought the eight-voice pattern transition to 93,066 and
92,994 SPC cycles on SGB1 and SGB2, exceeding the existing 92,000-cycle
bound. The portable parser now decrements its 16-bit read budget with
`DECW` and advances its cursor with `INCW`. The same bounds and one
budget debit per byte apply. It still services the host mailbox before
each read. The transition takes 91,334 and 91,328 cycles with these changes.
Both original programs take 81,269–82,215 cycles in the same trace, so
the portable transition still has a measurable preparation cost.

The later effects and boundary work raised that transition to 93,699
and 93,697 SPC cycles on SGB1 and SGB2 in the same eight-voice test.
The portable parser now reads an entire little-endian table word after
checking both bytes and charging both against the read budget. It polls
the mailbox once per word. The concurrent renderer skips copying call
targets and return addresses when the repetition count is zero. The
DSP voice selection also uses each voice's aligned register base
directly. The track parser and timer still run with their existing
limits. The new transition takes 91,799 SPC cycles on both profiles
with the same masks and pitches, within the original 92,000-cycle
contract. The separately measured retail interval remains shorter.

The new `score-word-page` fixture puts a live voice pointer across
`$2BFF–$2C00`. It must play all three notes. Truncating the final
directory word by one byte must reject before any notes sound.

```sh
suite=build-sgb-portable/score-word-v14
python3 scripts/build_sgb_portable.py "$suite"
trace=build/gameboy_snes_65c816_apu_trace
for check in polyphony score-range tie vibrato inherit; do
  python3 scripts/check_sgb_portable_duet.py "$trace" "$suite" "$suite-$check" "--$check"
done
```

The NTSC manifest SHA-256 is
`52dbbed749c96adc055d440421d2e1e5b0ffe7f0dc92f6f76f43c9937c0a49ab`.
GBB passes all 16 score-range checks, all eight polyphony checks,
all eight vibrato checks, all six solo tie checks, and all four inheritance
checks. bsnes v115 passes eight independent cases across both models,
covering the valid and truncated page-crossing tables, eight-voice
playback and finite calls.

The `firmware-pattern-ntsc` and `firmware-pattern-pal` firmware-only
exports pass inventory validation. Their manifest SHA-256 values are
`89f29d0eccbf710b980ed64d686fa94033a7e6f867df41b77c877555b77ea376`
and `66ab1ae4a168dbc78c2e80746167d8cd5a97b93427e43aa753544ee4e1458550`.
All seven NTSC firmware files match the full test suite's bytes.

Uploaded instrument tuning also uses the SPC hardware multiplier for
four 8-bit partial products. It computes the existing unsigned
pitch × tuning / 1024 value, including truncation and 14-bit saturation.
The `asset-tuning` witness checks six tuning words for note 37, including
nonzero low bytes, the last input below saturation, and a product that
exceeds the DSP range. Both portable builds and the preceding
shift-and-add implementation produce pitches 2, 1523, 2553,
16383, 16383 and 16383. Independent bsnes v115 playback passes for both
boards on the tuning and eight-voice cartridges.
The same build passes 16 uploaded-instrument admission cases, 16 pitch
slide cases, four voice-inheritance cases and nine cases in bsnes
qualification shard 7/32.

GBB's bounded SPC700 gained `DECW` to execute the revised firmware.
Its instruction contract exercises direct-page wrap, low and high
writes on cycles four and six, borrow and the N/Z flags. Four selected
SPC, audio engine, DSP timeline and IPL contracts pass. The SPC and audio
engine contracts also pass ASan/UBSan with leak detection disabled.
[SPC700 bus cycle table](https://www.crazysmart.net.au/kindred/files/spc700_inst_op.pdf#page=2).

```sh
suite=build-sgb-portable/uploaded-pitch-product-v4
python3 scripts/build_sgb_portable.py "$suite"
for check in asset-tuning polyphony; do
  python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
    "$suite" "$suite-$check" "--$check"
done
```

The NTSC manifest SHA-256 is
`0c32709198b57d337341d65c9de4d04d5dd3ced0cbc35d1ffd62f57a3a1cd307`.

#### Preserve the low word of an uploaded tuning product

The original SGB1 and SGB2 programs write the low 16 bits of
`base_pitch × tuning / 1024` after truncating the fraction. They
both produce the following raw DSP register pairs on the existing
six-note `asset-tuning` cartridge. The DSP uses their low 14 bits
for sample playback. The preceding replacement saturated the result
as soon as it exceeded 14 bits.

| Tuning word | Original DSP register pair | Previous replacement | Corrected replacement |
| --- | ---: | ---: | ---: |
| `0001` | `0002` | `0002` | `0002` |
| `02B0` | `05F3` | `05F3` | `05F3` |
| `0481` | `09F9` | `09F9` | `09F9` |
| `1CE5` | `3FFF` | `3FFF` | `3FFF` |
| `1CE6` | `4001` | `3FFF` | `4001` |
| `FFFF` | `36FD` | `3FFF` | `36FD` |

The SPC700 multiplier now carries the third product byte through
both remaining right shifts. The existing note and pitch-slide paths
share this multiplication. The checker still compares every raw
register value and key-on. Its expectations for the two overflowing
products follow the observed behavior above. All four board and
region profiles pass on the same ROM. The two previous NTSC profiles
fail. The cartridge SHA-256 is
`78e72f9ecc528e6567e4cf60494df684159e71ac9e0ce2a07c42babbe5f1135a`.
All four cases also pass under ASan/UBSan with leak detection disabled
and in all-open bsnes PCM playback. The pitch slide, envelope, sample
relocation and polyphony checks pass in both regions.

Separate 72-note authored sweeps confirm the 3/2 tuning product on
both originals and both tested voices, including seven notes whose
raw result exceeds `3FFF`. The neutral tuning sweeps also expose
remaining discrepancies in the note-to-base-pitch conversion. For
example, both originals emit zero for the first note of this witness,
and `3F78` for its highest note. The preceding replacement emits
`010B` and `3F01`. The measurements establish the multiplication
and output width independently of that remaining pitch-scale gap.
See `tuning-original-*.json`, `pitch-wrap-negative-ntsc.log` and
`pitch-law-octaves-v1.json` in
`build-sgb-portable/pan-direction-v1/`.

The low-note control repeats the first note after a higher one,
selects it directly or by transposition, and repeats both versions
with an uploaded and a resident instrument. Both original programs
agree. Fine tuning `00`, `01` and `02` writes zero for that
note. Fine tuning `3F`, `80` and `FF` writes 268, 272 and
280. A zero entry in the portable semitone table would make the
interpolated low-note pitches incorrect. The raw DSP writes and
cartridge hashes are in `pitch-low-note-v1.json` and
`pitch-low-fine-tune-v1.json` in the same directory.

A subsequent exhaustive `F4` sweep covers all 256 fine-tune bytes
for note indices 0, 1, 12, 24, 36 and 60, with tuning words `0400`
and `0600`. Both originals agree on all 3,072 register observations
per board. Every `0600` output is exactly 3/2 of its matching
`0400` output, so the precision loss occurs before instrument
scaling. Index zero produces zero through `F4 25`, then increments
through 264, 268, 272, 276 and 280. Indices 12, 24 and 36 show
four-unit steps with the same fractional slope after accounting for
octave and starting phase. One unconstrained linear model still
misses five observations at index 60, including neutral tuning.
The report
`pitch-fraction-grid-v1.json` records each authored ROM hash and
every output, including the breakpoints the linear model misses.
The portable probe can run the same authored scores on either set
of images. Use `--original` for the caller's local reference images
and optionally select a subset with repeated `--note` arguments.

```sh
python3 -B scripts/probe_sgb_pitch_steps.py build/gameboy_snes_65c816_apu_trace \
  /path/to/local/reference-images pitch-steps-original-sgb2.json \
  --model sgb2 --original --note 0 --note 60
```

#### Correct the portable score's note scale and its fine-tuning bounds

The authored neutral sweeps give the same 72 pitches on both original
programs, on both score voices and with either the resident or uploaded
instrument. The replacement uses these measured base pitches in both
note and pitch-slide setup. Previously resident instruments used the
equal-temperament approximation and uploaded instruments applied a
separate measured correction to only part of the range. Fixed pitch
assertions now use the independent neutral observations. Their voice,
count, ordering and timing checks are retained.

The lowest in-range note writes zero through `F4 25`, 264 at
`F4 26`, then increments to 280. The new low-note calculation
reproduces all 256 outputs at each tuning word. The highest playable
note previously ignored fine tuning and wrote 16,129 throughout the
sweep. It now starts at 16,248 and continues to 17,212 at `F4 FF`,
four units above the observed 17,208 at neutral instrument tuning.
Transposing the authored top note up one semitone measures 17,216,
which provides the interpolation endpoint. The replacement continues
to bound transposition to its playable note range. A separate
original-program control transposed below note zero changes the
opening threshold from `26` to `35`; this behavior remains open.

The replacement rounds ordinary fine-tuned pitches to four raw DSP
units before applying the uploaded instrument multiplier. It uses
linear interpolation between observed semitone endpoints. Original
breakpoints inside those intervals still differ. The exact raw
neutral values and low-note output are required in the qualification
fixture. The other sampled notes have an eight-unit maximum error at
`0400` and twelve at `0600`. Total error bounds are also checked for
each note and tuning pair.

The same eight hashed authored cases pass on all four replacement
profiles, covering 8,192 raw DSP observations in total. The preceding
SGB1 NTSC image passes zero of the eight cases on the same ROMs. The
exact updated builds also pass all 40 native transposition and tuning
controls, 32 pitch slide and 16 envelope cases, 12 sample relocation
checks, four uploaded tuning-product checks and four all-open bsnes
PCM runs. Mesen 2.1.1 restores the running pan boundary and replays
all 25–29 timed writes on each profile. The GBB link and live-DMA
replays also pass. The fixture
is [the saved cross-board observation set](../tests/fixtures/sgb/portable/pitch-steps.json).
Four uploaded tuning-product cases pass under ASan/UBSan with leak
detection disabled. The longer sanitized sweeps exceeded their
420-second process limit when run concurrently with local qualification.
The native sweep also covers indices 12, 37, 59 and 60. Each of the
four profiles matches 3,328 of those 4,096 combined observations,
with a maximum error of twelve and a total absolute error of 3,880.
Raw sweep reports, including the transposed controls, are in
`build-sgb-portable/pan-direction-v1/`. The diagnostic firmware used
by GBB's older vendor-score experiments keeps its existing pitch
table and interpolation path.

```sh
python3 -B scripts/probe_sgb_pitch_steps.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-pal pitch-steps-pal-sgb2.json --model sgb2 --verify
python3 -B scripts/probe_sgb_pitch_steps.py build/gameboy_snes_65c816_apu_trace \
  /path/to/local/reference-images pitch-steps-upper-original-sgb2.json \
  --model sgb2 --original --note 71 --transpose 1
```

#### Derive the fixed-point pitch rule from authored notes

The following build replaces the per-note scale and the low-note
special case above with one fixed-point calculation. For a playable
semitone index `n` and unsigned fine-tune byte `f`, the interpolation
position is `256*n + f + offset`. Below note 19 the offset is
`2*(n-19)`. From 19 through 52 it is zero, and above 52 it is
`n-52`. A negative position produces zero. The player interpolates
between two anchors of a single octave, rounds down at the octave's
precision and then multiplies by the instrument tuning word.
Crossing into octave 6 retains the previous octave's precision before
doubling. Both note onset and pitch-slide destinations call this
routine. The comparator retains the observed 16-bit DSP writes.

The neutral predictions agree at all 72 notes. The original measurements
also agree on all 256 fine-tune bytes at two tuning words across the
40 sampled semitones on both supplied boards. The six held-out lower
notes (indices 2, 5, 8, 16, 19 and 21) match a further 3,072 raw
observations on the supplied SGB1 program. The complete playable
range also passes a direct SPC700 execution check against the
fixed-point model for all 18,432 semitone and fine-tune pairs.
The portable firmware's cold-start qualification now requires exact
agreement with all 8,192 saved-reference writes on both boards and
regions. The cartridge hashes and all saved expected values are the
same as in the earlier bounded comparison. Under the exact checker
the preceding NTSC SGB1 build passes two of eight cases. The new
builds also pass the 40 pitch controls, 32 slides, 16 envelopes and
four tuning-product contracts. The latter four pass with ASan and
UBSan, using leak detection disabled. All four bsnes PCM checks and
four Mesen 2.1.1 pan-boundary replays pass with the open IPL.
All 64 pattern-tail pan cases pass. Both SGB1 complete effect
sweeps also pass in bsnes, covering 75 checks in each region.
Earlier local sweep attempts exceeded the wall-clock limit while
several suites ran concurrently.

The separate transposition probes still measure behavior outside
the current playable bounds. In particular, the below-range control
opens at `F4 35` and the above-range control starts at 17,216.
Both supplied programs agree on the 185 observations from the
additional authored transposition sweep
(`pitch-transpose-range-original.json`). They continue through
transposed index 83 and emit zero at index 84. On index 83, a fine
tune of `FF` also emits zero. The same index -1 obtained from
three starting notes gives the same threshold.

The replacement now adds transposition in eight-bit note space,
applies the fractional adjustment using that full sum, and wraps
the interpolation index at 128 after the carry from the fine-tune
byte. Indices 84–127 then produce zero. For example, the last playable
note shifted up by one semitone starts at 17,216 and rises to 18,240
over the `F4` sweep. With a much larger offset, semitone 127 stays
silent until the fractional addition wraps into the playable range.
This keeps every anchor lookup within its octave.

On the identical 185-observation cartridge, the preceding NTSC
SGB1 image matches 31 values. The corrected image matches all 185
on each board and regional build. The cartridge SHA-256 is
`3a3d70d6005e8684d43882ec3a62eb2988e02b054f7bd5f3a39c3510910d3321`.
The original and replacement reports are under
`build-sgb-portable/pan-direction-v1/`. The saved exact pitch
fixture also retains the full 256-step sweeps across both adjacent
out-of-range notes, at two instrument tuning words.
The four profiles pass all 48 exact sweeps, including the original
in-range selection, plus 92 pitch-control, slide, envelope and
instrument tuning-product cases.

```sh
python3 -B scripts/probe_sgb_pitch_steps.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-pal range-pal-sgb2.json --model sgb2 --verify --range
python3 -B scripts/probe_sgb_pitch_steps.py build/gameboy_snes_65c816_apu_trace \
  /path/to/local/reference-images range-original-sgb2.json --model sgb2 --original --range
```

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/poly-eight-qualified \
  build-sgb-portable/poly-observations --polyphony
```

The SPC now validates both track streams through their terminators. Live
playback keeps separate cursors, timing, instrument, pan, volume and finite-call
state for voices 2 and 3. It parses each successor while the current note or
rest runs, then prepares and keys just the voices due at a score tick.
Simultaneous notes use one KON write. A track-local change leaves the other
voice's key-on and remaining duration alone. The shared clock retains its
fractional phase across events and pattern changes.

The prior build rejected the authored two-event tracks before producing audio.
The portable checker exercises three simultaneous key-ons, four alternating
key-on masks on the staggered variant, and a late malformed partner that
must reject before the valid first pattern can sound. These use the
same real upload path as the playable single-event fixtures. The 12/4/8/12
staggered sequence agrees with both original programs. GBB intervals are
45,983–46,050, 20,432, and 73,263–73,295 SPC cycles. The originals give
41,393–41,397, 20,477–20,947, and 68,113–68,574 respectively. The checker
uses explicit portable bounds for this milestone. Original-level timing and
PCM qualification remain open. [Original multi-event evidence](sgb-native-score-multi.md).

Uploaded scores support signed channel and global transposition (`EA` and
`E9`) and fractional per-channel tuning (`F4`). Track-local settings
travel with each parsed event. A global transposition read during
lookahead is applied in ascending voice order when that event is due.
The portable renderer bounds the final note index and interpolates its
authored pitch table for the fine adjustment. [N-SPC voice commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

Both original board programs produced the same pitch pairs. The
transpose witness starts at 1068/1068, applies independent +3/−2
semitones, then adds a global +5 before resetting the offsets in two
steps. The tuning witness holds 1100/1132 across two note onsets after
using `80` and `FF` fractional settings. Both portable profiles pass
all four state and pitch checks within five DSP pitch units of these
references. bsnes v115 independently plays both fixtures on both
profiles. Shared echo commands in concurrent tracks are still bounded by
the initial-setup rule below.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-pitch-qualified \
  build-sgb-portable/pitch-observations --pitch-controls
```

The portable score player accepts the two stereo phase bits in `E1` and
uses the original right-to-left pan index direction. Both retail programs
produce signed DSP gain pairs `(+7,+7)`, `(-7,+7)`, `(+7,-7)` and
`(-7,-7)` at center. The other test settings select the right endpoint,
the left endpoint and center again. Bit 5 leaves the center unchanged.
The portable player matches the routing and polarity with its authored
gain curve. The paired fixture selects the opposite phase on the second
voice and verifies that one track's panning does not overwrite the other.
GBB passes four register-trace cases after the prior images rejected them.
Both bsnes profiles play both cartridges. [N-SPC pan format](https://sneslab.net/wiki/N-SPC_Engine#Panning_(VCMD_$E1)).

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-pan-orientation-qualified \
  build-sgb-portable/pan-observations --pan-phase
```

Single-track scores apply pan fades (`E2`), song-volume fades (`E6`)
and voice-volume fades (`EE`) to the sounding DSP voice. The three
ramps retain independent targets and fractional remainders. Using one
duration step per two SPC timer pulses fits the measured cases, with
about 96,600 SPC cycles for the authored 24-unit ramps. Both original
programs reached their final observable gains at roughly 101,100 cycles
for panning, 86,800 for song volume and 90,800 for voice volume. A zero
pan duration leaves the previous pan in place. The ramps keep note
onsets independent of gain updates. The authored gain magnitudes and
intermediate ramp samples still differ. The exact solo ramp clock law
remains open. The later multitrack implementation uses the score clock.
[N-SPC mixer commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

In a score with multiple tracks, each voice can start its own `E2` pan
fade. The parser records the command for its next note, tie or rest.
The scheduler applies it only when that event becomes due, so prefetch
cannot change a sounding voice early. An immediate `E1` updates the
pan at its own event. The current pan survives subsequent events,
and voices occupied by a sound effect keep their effect gains.

The paired witness sends opposite 16- and 24-unit ramps on DSP voices
2 and 3. Both original programs key on masks `0C,04,08,0C`. Relative
to the first key-on, the original programs reach the opposite channels
at about 157,300 and 234,100 SPC cycles. The replacement reaches them
at about 154,000 and 223,700, with the same four note groups and no
early changes on either channel. The preceding firmware rejected this
score before playback. The relative direction and timing are checked
independently of the original volume curve and sample levels.
The first implementation added enough parser time to move the eight-voice
fixture's next-pattern interval beyond 92,000 SPC cycles. The sequencer now
uses short local branches and increments DSPADDR directly between adjacent
register writes. The interval returns to 91,733/91,679 cycles on SGB1/SGB2
under the existing assertion.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/paired-pan-qualified-v8 \
  build-sgb-portable/mix-slide-observations --mix-slides
```

In a single-track score, `E8` adjusts the tempo once per score tick
until the requested target is reached. The replacement uses a signed
8.8 step and sets the exact integer target on the final tick.
An `E7` can set the tempo while the fade continues. The tested zero-length
`E8` leaves the current tempo unchanged and stops the fade.

The owned fixture starts at tempo 96 and requests 192 over 32 ticks.
Both original program traces shorten four successive onset intervals
to 69,393–69,395, 49,132–51,645, 42,542–45,055 and 43,008–43,012 SPC
cycles. The portable profiles produce 71,076–71,143, 51,166–51,190,
42,969–43,012 and 45,015–45,058. Zero-duration and unchanged controls
retain the original longer intervals. All six controlled DSP cases pass
in GBB and both fade PCM cases pass in bsnes v115. GBB needed SPC700
`SBC A,dp` to complete the original fade capture. Its independent CPU
contract confirms selected-page reads, flags and three-clock execution.
[SPC700 subtraction](https://www.sneslab.net/wiki/SBC_%28SPC700%29).

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-tempo-fade-suite \
  build-sgb-portable/tempo-observations --tempo-fade
```

Concurrent scores also apply `E7` and `E8` to the shared clock. A lookahead
only records the target and duration. The scheduler applies pending controls
in voice order when those events come due, before the next timer pulse.
The paired witness places the change on voice 2 after its first note while
voice 3 plays the same durations. Both voices key on together six times.
On both original programs the opening interval is about 91,500 clocks.
The following interval is about 42,450 clocks for `E7 192`, 64,860 for a
24-tick `E8` to 192 and 85,600 in the steady control. The portable builds
produce about 44,590, 69,080 and 88,040 clocks, respectively. Their remaining
fast intervals are within the observed timing bounds. GBB improves from
2/6 to 6/6 while preserving the original 6/6 solo, 6/6 vibrato fade and
8/8 polyphony contracts. All six paired PCM checks pass in bsnes. This
witness qualifies one tempo change per due event and
the tested same-voice layout. The ordered-tempo witness below covers
multiple commands before one event.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/poly-tempo-v10 \
  build-sgb-portable/poly-tempo-observations --poly-tempo
```

The live-fade witness establishes an additional behavior for zero-duration
`E8`. Both original programs stop the countdown and preserve the tempo
reached when the command takes effect. In eight-note solo and paired
sequences the cancellation settles around 69,600 SPC clocks per note.
Without that command, intervals continue to shrink toward 43,000 clocks.
An explicit `E7` provides a separate control. It replaces the current tempo
but preserves the original fade's step, target and remaining ticks. The
standalone clock uses that step from the newly assigned tempo until the
deadline, when it snaps to the original target. The `E7` and `E8` changes
run on the due event in paired scores.

The owned eight-note witness starts a 64-tick fade from 96 to 192 and
assigns 128 sixteen ticks later. Both original programs shorten five note
intervals from about 60,000 to about 43,000 SPC clocks. The preceding
portable build held them at about 65,500 after the assignment. Separate
solo probes assigning 180 during the rising fade and 70 or 100 during a
downward fade to 40 overshoot the original target before returning to it
at the same deadline. A simple signed 8.8 accumulator with a separate
deadline predicts this direction change. Extreme assignments that can wrap
the tempo accumulator still need a separate bounded witness.
The portable builds narrow the five `E7` intervals from approximately
59,000 to 43,000 SPC clocks in all four solo and paired runs. Both signed
fade directions produce the same overshoot and return observed on the
originals in the additional probes. The register checks allow for the
remaining per-interval timing differences.
All 12 live-fade, six solo tempo and six paired tempo cases pass in GBB.
Both models pass the explicit-tempo solo and paired PCM checks and the
paired tremolo control in bsnes v115. The checked NTSC manifest SHA-256 is
`91e2d0ba77c8e1f4ba42c72a85c1a7e7ee38872984743eaac1409fe3cae56a55`.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/live-set-tempo-v1 \
  build-sgb-portable/live-set-tempo-v1-observations --live-tempo
```

#### Consecutive tempo commands

The portable sequencer preserves the order of `E7` and `E8` queued by
a single voice for one note, tie, rest or pattern terminator. The old
parser kept only the last command. A tempo assignment overwrote a newly
queued fade or its cancellation. Conversely, a fade overwrote the
assignment that should have supplied its starting tempo.

The firmware reduces each voice's pending commands to the last fade,
the last assignment before it and the last assignment after it. Earlier
fades are replaced before they advance the score clock. A zero-duration
fade cancels the existing ramp and leaves the current tempo in place.
The existing due-event and voice order determines when these changes
take effect. Both SPC upload block sizes are unchanged.

Six authored scores start a 64-tick fade on the second note and issue
the commands below immediately before the third. The same cartridge
bytes were used for both original program traces and both portable builds.
The table gives the interval from the third to the fourth key-on in SPC
cycles. Each range covers SGB1 and SGB2.

| Commands on the third note | Original programs | Previous portable | Corrected portable |
| --- | ---: | ---: | ---: |
| Set 128, fade to 192 | 56,981–56,984 | 63,049 | 56,898–56,985 |
| Fade to 192, set 128 | 54,935–54,938 | 61,042–61,106 | 54,678–54,827 |
| Set 128, fade to 192, set 144 | 51,131–51,174 | 54,957 | 50,687 |
| Cancel, set 128 | 65,180–65,182 | 61,042–61,106 | 65,080 |
| Set 128, cancel | 65,180–65,182 | 73,300–73,364 | 65,080–65,231 |
| Set 128 and fade on voice 2, set 144 on voice 3 | 51,131–51,174 | 50,687 | 50,623 |

Both original programs reach a steady interval of about 65,536 SPC
cycles after cancellation and about 43,000–45,000 cycles after a completed
fade. The focused contract checks every KON mask and pitch and the full
interval sequence. Timing and waveforms still differ within those bounds.
New tempo commands at a simultaneous pattern end need a dedicated
black-box witness. [N-SPC tempo commands](https://sneslab.net/wiki/N-SPC_Engine#Tempo_(VCMD_$E7)).

```sh
suite=build-sgb-portable/tempo-order-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --tempo-order
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-order" --uploaded-music tempo-order-fade-set
```

The local firmware archives in `tempo-order-v1-archives/` contain the
seven emulator images for each region. Two independent builds per
region matched the full-suite images and the extracted archives.

The preceding firmware passes 2 of the 12 new score traces in GBB.
The corrected firmware passes all 12 and all 104 neighboring checks for
live and fixed tempo, eight-voice playback, pattern ends, due controls
and asynchronous pairs. The open-boot bsnes build passes 18 focused
PCM checks per region, including all six new scores on both models.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `acb7cc1c4688a26ad8aa1e6020cde80d38a9c3ca95278f41da96ef6aba75a7c0` |
| `sgb-firmware-pal.tar.gz` | `4accaf2aa2a3594479a7ee843fd32fc3069d3f52741b577e329650eb14f84102` |

The six authored cartridges have identical bytes in the original and
replacement comparisons. The preceding build fails the four cancellation
scenarios and passes the eight controls. The corrected build passes all
twelve GBB DSP timing cases plus the original six solo and six paired tempo
checks. All twelve new PCM cases also play and complete in bsnes v115.
Both NTSC artifacts rebuild byte-for-byte, and both cold-boot and pass the
eight-button viewport witness in ares v147 with the open boot trailer.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/zero-live-tempo-v2
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/zero-live-tempo-v2 \
  build-sgb-portable/live-tempo-observations --live-tempo
```

Global transpose `E9` takes effect in voice order. Four authored scores
move the same `E9 +5` between voices 2 and 3, either at pattern entry or
after one note. Each voice plays four repetitions of the same pitch.
Both privately supplied original programs produce these key-on pitches
when the command starts on voice 3.

| Voice 3 command | First chord | Second chord | Third chord | Fourth chord |
| --- | --- | --- | --- | --- |
| Before its first note | 1068 / 1428 | 1428 / 1428 | 1428 / 1068 | 1068 / 1068 |
| Before its second note | 1068 / 1068 | 1068 / 1428 | 1428 / 1068 | 1068 / 1068 |

The third chord contains `E9 0` on voice 3. Moving both commands to voice 2
changes both pitches on the same chord. The previous firmware leaked the
last primed voice's transpose into the first chord. The renderer now
restores the incoming global value after priming every voice. Each due
voice publishes its pending change before its own note, leaving already
prepared notes alone. The replacement's pitch table gives 1426 in the
five-semitone cases.

Using byte-identical cartridges, the preceding implementation passes 10/12
pitch checks and both failures are the voice-3 startup case. The corrected
images pass 12/12 pitch checks, 8/8 polyphony checks and all 12 simultaneous
note/terminator checks in GBB. The NTSC test inventory hashes to
`abb66cce4d4c70c7f24b6ddfa7d73d28b074104b0820ee23ed1af51145f1a83e`.

```sh
suite=build-sgb-portable/transpose-voice-order-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace "$suite" "$suite-pitch" --pitch-controls
```

At a pattern boundary, both original programs carry a transpose command
from the track that reaches the first terminator. A competing track with
an earlier end can clip the command before it takes effect. Four owned
cartridges check the plain handoff, the clipped command, and a committed
command from either voice. All four start with key-on pitches `1068/1068`.
The two committed cases use `1428/1428` on both following notes on both
original boards. The control and clipped cases stay at `1068/1068`.
The preceding firmware ignores the two admitted commands, while the
updated player commits transpose only from the same terminating voice
that publishes the other controls. It renders the transposed successor
notes at `1426/1426` using its own pitch curve.

An `E5` in a concurrent score publishes the shared gain before the due
notes are sent to the DSP. Queued settings from a future event leave the
currently sounding note alone. The fixture lowers song volume from 160 to
48 on one track while both tracks play successive chords. Their opposite
pan positions remain independent. Both original programs produce gain
registers `(0,11,11,0)` at the first key-on and `(0,0,0,0)` at the latter
two. The authored portable gain curve gives `(0,38,38,0)` and
`(0,10,10,0)`. The preceding firmware rejects the changed-gain case and
passes the steady control. GBB improves from 2/4 to 4/4. Both profiles pass
the steady and changed-gain bsnes checks.

A concurrent `E6` queues a duration and target with the upcoming event.
The score clock interpolates the shared gain between its start and target.
Each step republishes the open gates' volume registers using their own
pan, voice volume and phase. A voice owned by an effect keeps its own
settings. In the 24-tick fixture both tracks
start their second note at the previous level, then increase attenuation
together on opposite sides. The previous firmware rejects the fade but
passes the other four cases. Both original programs reach zero at the
tested target of 48. The portable gain curve settles at 10 and takes
about 6,000 more SPC cycles in the paired fixture. Gain quantization and
the ordering of several shared changes before one due event were open
in this build. The [ordered song gain](#ordered-song-gain) witness below
qualifies the shared volume commands.
The unchanged GBB contracts pass 8/8 for polyphony, 6/6 each for solo
tempo, concurrent tempo and vibrato fade, and 10/10 for mixer slides.
The three gain cases pass on both board profiles in GBB and bsnes v115.
Two independent builds have identical SHA-256 inventories.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/poly-gain-fade-v5 \
  build-sgb-portable/poly-gain-observations --poly-gain
```

#### Ordered song gain

The multitrack player applies `E5` and `E6` in order when their voice's
event comes due. `E5` changes the current gain. A running fade retains
its slope and deadline, then reaches its original target. A zero-length
`E6` cancels the fade and holds the level reached at that point. With
multiple commands before one event, the last fade keeps the last gain
assignment before and after it. Commands on different voices continue
to apply in voice order.

Five authored scores start a shared fade before the second paired note.
The third note then either keeps it running or issues new commands.
The table gives each active stereo channel's DSP gain at the third and
fourth key-ons. Both original programs agree, as do the replacement
programs. Absolute gain values still reflect the portable mixer curve.

| Commands at the third note | Original programs | Previous portable | Corrected portable |
| --- | --- | --- | --- |
| Keep running | 13 → 3 | 43 → 22 | 43 → 22 |
| Set 144 | 8 → 3 | 34 → 34 | 34 → 22 |
| Cancel with zero duration | 14 → 14 | 43 → 22 | 43 → 43 |
| Set 144, fade to 224 | 9 → 22 | 43 → 54 | 34 → 54 |
| Fade to 224, set 144 | 9 → 22 | 34 → 34 | 34 → 54 |

During the last two cases the gain rises sooner when the assignment
comes first. This distinguishes their order even though their key-on
snapshots agree. The focused GBB check improves from 2/10 to 10/10
on identical cartridge bytes. The mixer keeps the previous interpolated
sample and applies its difference to the current gain. The deadline
publishes the fade target. Wide reassignment limits and precise DSP
quantization still need separate evidence.

The final NTSC firmware passes 154 focused GBB score checks, including
30 repeat/branch cases, 54 boundary-control cases, and the previous tempo,
voice fade, and eight-voice pattern contracts.
Across NTSC and PAL the open-boot bsnes build passes 32 focused
playback checks, including all five new scores on both models and the
combined voice fade, repeating phrase and full sample upload controls.
Mesen 2.1.1 also passes startup, full viewport, A input, release and
the replacement IPL execution proof on both NTSC images.

GBB's bounded host previously stopped on the newly used SPC700 `A5`
instruction. Commit `3030adc` implements `SBC A,!abs` with an absolute
operand read on the fourth clock. The direct instruction contract
reproduces the failure before the opcode implementation and passes
afterward in the native and ASan/UBSan builds, including leak detection.
[SPC700 subtraction timing](https://www.sneslab.net/wiki/SBC_%28SPC700%29).

The second SPC upload still fits below `$5900`. The two phrase-pointer
history bytes now use `$5B40+X` and `$5B80+X` respectively. The validated
phrase number is 1–64, so these slots and the original countdown slots
do not overlap.

```sh
suite=build-sgb-portable/song-gain-order-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --song-gain-order
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-gain" --uploaded-music song-fade-set
```

The two firmware-only builds for each region match byte for byte and
match the seven emulator images in their respective full suite. All
member checksums validate after extraction.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `d9220898991d3a0a98beb3c89916d08f6e810886e2f0864f034448dd08717c97` |
| `sgb-firmware-pal.tar.gz` | `bd5a12b6b4e982b1dacb3c1a10b43b933aa9bfcfd204a6bdb30ce95797d9b55d` |

#### Independent voice volume fades

The multitrack player accepts `EE` and advances each voice's volume ramp
on the shared score clock. A lookahead records the command for its due
event. A zero-duration `EE` holds the current level and stops that
voice's ramp. An `ED` sets the current level and leaves the running
ramp's slope, target and deadline in place. A simultaneous song fade
publishes the combined gains. Open gates use the current levels, and
effect-owned DSP voices are excluded from these writes.

The fixture starts two voices on opposite sides. Voice 2 fades down
while voice 3 fades up, and the next event arrives midway through the
fade. Both original board programs preserve the independent ramps.
An `ED` before the first `EE` changes the starting level. An `ED`
during the ramp changes the current level and the ramp still reaches
its original target. The zero-duration control holds only voice 2.
The entries below are the DSP volume registers for voice 2's active
side and voice 3's active side at their four shared key-ons.

| Case | Both original programs | Both portable programs |
| --- | --- | --- |
| Independent | 22/2, 21/2, 11/7, 0/22 | 54/18, 54/18, 40/30, 13/54 |
| With song fade | 22/2, 19/2, 5/3, 0/1 | 54/18, 54/18, 30/22, 3/14 |
| Set volume during fade | 22/2, 21/2, 9/7, 0/22 | 54/18, 54/18, 38/30, 13/54 |
| Zero duration during fade | 22/2, 21/2, 12/7, 12/22 | 54/18, 54/18, 40/30, 40/54 |
| Set volume before first fade | 22/2, 4/2, 3/7, 0/22 | 54/18, 27/18, 22/30, 13/54 |
| Steady control | 22/2 at all four | 54/18 at all four |

Both original and replacement traces use the same six cartridge hashes.
The preceding firmware passes only the two steady controls in GBB.
The new firmware passes all 12 and preserves the 92,000-cycle
eight-voice transition bound at 91,886 and 91,950 cycles. Exact gain
quantization, the order of multiple volume commands before one event
and combined trajectories with pan and tremolo still need distinct
witnesses. [N-SPC mixer commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

The driver extension ends below `$5880`. Pitch envelope records move
to `$4B90–4C0E`, between the uploaded sample directory and instrument
catalog. The low-byte phrase history moves to `$5B80–5BC0`, separate
from the loop bookkeeping at `$5BFE–5BFF`. The two IPL uploads still
preserve the caller's score, sample and catalog address ranges.

```sh
suite=build-sgb-portable/voice-fade-qualified-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --voice-fades
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-fade" --uploaded-music voice-fade-song-fade
```

The firmware-only archives in `voice-fade-qualified-archives/` contain
the qualified images and their manifests. Two builds per region agree
with each other and with the full-suite images. All seven image hashes
in each archive validate after extraction.

The open-boot bsnes build passes 28 focused PCM checks per region.
That selection includes all six new scores on both models and eight
neighboring tempo, gain, modulation, phrase and upload fixtures per
model. Six native GBB host, 65C816, SPC700, DSP and IPL contracts pass.
The final NTSC build passes 190 focused GBB score traces, including
30 repeat/branch cases and 42 streamed-asset cases.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `32fdad14209e9e767e5d2fcf17b00cf63a2b813363b8697c55c16aaf7508945c` |
| `sgb-firmware-pal.tar.gz` | `14c963b44fb98b003603b36926c727828682b7606d2a2c40699bf935b65f734a` |

To capture the reference for the combined fade, use a caller-supplied
program, matching Game Boy boot image and SPC IPL. Select KON DSP
writes to `$4C` with value `$0C` and take the latest writes to
`$21` and `$30` at each onset. The SGB1 capture uses
`--sync-gb-sgb1`, its own program and boot images, and
`--apu-clock-hz 1025280` for the established transport qualification.

```sh
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
printf 'GBB SGB input v1\n0 none\n' >"$scratch/input.script"
build/gameboy_snes_65c816_apu_trace /path/to/sgb2.program.rom /path/to/spc700.rom \
  --sync-gb-sgb2 "$suite/uploaded-music-voice-fade-song-fade.gb" /path/to/sgb2.boot.rom \
  --fractional-apu-sync --native-gb-input --input-script "$scratch/input.script" \
  --ppu-dma-timing --host-bus-timing --instruction-limit 8000000 \
  --sound-event-trace-output "$scratch/dsp.csv"
```

#### Ordered voice gain

The multitrack renderer keeps the last `EE` fade and the last `ED`
assignment on either side of it. The earlier assignment changes the
fade's starting level. The later assignment changes its live accumulator
and keeps its slope and deadline. The accumulator wraps when the live
level crosses the byte range. The last tick sets the original target.

Two authored scores move the same `ED 64` from before to after
`EE 24,32`. The channels start at opposite stereo endpoints and only
voice 2 receives the change. On both original programs the order changes
the affected DSP gain at the third key-on from 3 to 0. The order with
`ED` last then has a wraparound pulse up to 89 before the final
gain of 0. Voice 3 stays at 22. In the previous firmware both orders
produce the same intermediate gain of 22 and finish at 13. After the
change the `ED`-first case retains that trajectory, and the
`ED`-last case reads 13 at the third key-on, wraps to 108 during the
held note, and returns to 13. Voice 3 stays at 54. This qualifies the
ordering, wrap and return to the target at the observed clock rate.
The portable mixer still uses its own gain curve.

```sh
suite=build-sgb-portable/voice-gain-order-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --voice-gain-order
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-gain" --uploaded-music voice-fade-set
```

The GBB check improves from 2/4 to 4/4 using the same cartridge
bytes. The final firmware also passes all 60 related GBB cases for
voice fades, polyphony, song gain, tremolo, pattern ends and ties.
The open-boot bsnes build passes 10 focused checks per region,
including both new scores on each board. The firmware-only exports in
`voice-gain-order-v1-archives/`
rebuild byte for byte and match the full-suite images.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `9d00bb4384c9dfcf8007525613a464f51e0abd88813198b3d03da70b2275a452` |
| `sgb-firmware-pal.tar.gz` | `7cfb3cdd65fb54ecbc8e2b4d539f53fce85bc24b2fb37783ef1f7112a3924dcb` |

#### Solo song and voice gain

Single-track scores keep a running song-volume fade (`E6`) after a
song-volume assignment (`E5`). A voice-volume assignment (`ED`) also
keeps that voice's running `EE` fade. Each assignment replaces the current
level while the fade retains its step and deadline. Duration zero cancels
the corresponding volume fade and holds the level. The pan path is
unchanged in this checkpoint.

Six authored scores play four notes on voice 2. At the second note they
start the specified fade. The third note either leaves the fade running,
assigns a new level, or sends a zero-duration fade. These are the active
right-channel DSP volume values at the four key-ons. Both original board
programs agree on each sequence.

| Score | Original programs | Previous portable | Corrected portable |
| --- | --- | --- | --- |
| Song fade, running | 22, 21, 13, 3 | 54, 54, 41, 22 | 54, 54, 41, 22 |
| Song fade, assign level | 22, 21, 8, 3 | 54, 54, 34, 34 | 54, 54, 34, 22 |
| Song fade, cancel | 22, 21, 14, 14 | 54, 54, 41, 22 | 54, 54, 41, 41 |
| Voice fade, running | 22, 21, 11, 0 | 54, 54, 37, 13 | 54, 54, 37, 13 |
| Voice fade, assign level | 22, 21, 9, 0 | 54, 54, 38, 38 | 54, 54, 38, 13 |
| Voice fade, cancel | 22, 21, 12, 12 | 54, 54, 37, 13 | 54, 54, 37, 37 |

The GBB contract improves from 4/12 to 12/12 with the same six cartridges.
It checks all notes, their spacing and stereo routing, continued
gain updates after assignment, and the absence of gain changes after
cancellation. The portable DSP gain curve and solo ramp clock remain
approximate. The SPC assembler guards the boundary between the ramp
routine and its first mutable record at `$2620`.

```sh
suite=build-sgb-portable/solo-volume-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --solo-gain
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-gain" --uploaded-music solo-song-set
```

The firmware-only exports in `solo-volume-v1-archives/` reproduce all
seven images from the respective full suites. Two independent builds per
region produce identical exports, including after extraction.
All 18 focused audio checks per region pass in all-open bsnes v115.
That includes the solo cases, paired pan and volume controls, on both boards.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `2626bd057e5121683b838fc94bcfb6b3b390ab3ab1daa3a41767d53b1691a4d6` |
| `sgb-firmware-pal.tar.gz` | `2e6b89c00a492215c605e48f81965796dbc93803b84f845d402d0db2ce7ab8b9` |

#### Cancel a running pan fade

A zero-duration `E2` stops the affected voice's running pan and holds the
current balance. With concurrent tracks, the cancellation is queued for
the event that owns the command. The preceding image ignored zero duration
and let the pan continue to the old target. The duration-zero control with
no active slide still holds its initial position.

Four authored scores use the same pan slide followed by a timed note with
and without cancellation, with either one or two tracks. On both original
programs the uncancelled third and fourth notes use left/right gains of
`8/18` and `22/0`. The cancellation case uses `6/19` at both onsets. The
portable running control uses `21/32` and `54/0`. Its cancellation case
uses `21/32` at both onsets and leaves the peer unchanged. The GBB contract
improves from 4/8 to 8/8 on identical cartridge bytes. Exact pan position
and movement quantum at the boundary still differ.

Separate `E1` probes show that the original programs preserve a live pan
fade after a position assignment. A position assignment close to the
endpoint can also overshoot. The portable pan positions currently index
a bounded table. The overshoot and all orderings of a new positive-length
fade still need an independently qualified interpolation path.

```sh
suite=build-sgb-portable/pan-cancel-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pan-cancel
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-pan" --uploaded-music pan-cancel-paired-zero
```

The independently reproduced firmware-only archives are in
`pan-cancel-v1-archives/`. Two builds per region agree byte for byte and
match the seven emulator images in each full suite. All-open bsnes v115
passes 12 focused checks in each region, including all four new scores on
both boards and the existing zero-length and independent pan controls.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `1a719d2786c26d95661c6b9a7c30b42e1d11190a672539f9a015090d4da78896` |
| `sgb-firmware-pal.tar.gz` | `dd63a8aaa43582ab5c58b0e75c75306b89c38c92f36c1d7a4d2e46a3bfd85ba4` |

#### Assign pan while a fade is running

The original programs let a plain `E1` change the position without ending
the live fade. In the authored assignment-to-origin score, the third
note returns to the right channel and the fourth reaches the old left
endpoint. Previously the replacement stays on the right. A new ordered
`E1` then positive `E2` uses the assigned position as its start. With
zero-duration `E2`, either order applies `E1` and holds that balance.
These observations agree between both original boards in solo and paired
scores. The paired voice keeps its own gain.

| Third and fourth note control | Original left/right | Portable left/right |
| --- | --- | --- |
| Assign origin during live fade | `0/22`, `22/0` | `0/54`, `54/0` |
| Assign position then start a new fade | `3/20`, `22/0` | `10/43`, `54/0` |
| Assign position and cancel, either order | `2/21`, `2/21` | `10/43`, `10/43` |

Solo assignments now leave the existing fade state intact. The paired
parser preserves a pending cancellation when it receives a position
assignment. It commits both at the next event without muting or moving
the other voice. The intermediate change lost a cancellation followed
by `E1` in the same event. The paired control reproduces this as a wrong
fourth note gain of `54/0`. The observed beginning and end of the fade
are checked separately from exact mixer quantization. The original
observations and cartridge hashes are recorded in
`build-sgb-portable/pan-order-baseline.json` and
`build-sgb-portable/pan-assign-zero-reference.json`.

GBB passes all 16 assignment cases, up from 12 on the previous images.
It also passes the 30 existing pan cancellation, phase, mixer slide and
polyphony checks. The final images preserve the 92,000-clock cap for
the eight-voice transition. The ten carried-note tests remain passing.
All 32 all-open bsnes PCM runs pass the new cases across both models
and regions.

```sh
suite=build-sgb-portable/pan-assign-v2-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pan-assign
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-pan" --uploaded-music pan-assign-paired-zero-set
```

The `pan-assign-v2-archives/` firmware exports match independent rebuilds
and the full suites after extraction. The full-suite manifest SHA-256
values are `7c4b9192a73701f143605d18b24be9acd33f1724a974cd6a55bd5904216e225f`
(NTSC) and `65e29db3a38468e63976ff18f96bebec63431a1c6c3248a0d3d378bdad3945a0`
(PAL).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `10bd38512f2292f2ef7ab2944590c71d54024d1023b65e510bc424148f3caa2c` |
| `sgb-firmware-pal.tar.gz` | `b1a5181921d40b38e0146fbeef1c750cbd7a0fb50e360afc854a4970f65895f0` |

##### Start a positive fade before assigning pan

The original SGB1 and SGB2 traces distinguish `E1 04; E2 10 14` from
`E2 10 14; E1 04`. Both start the third note at 3/20 and end at 22/0,
but the first sequence reaches the endpoint sooner. The second keeps
the slope computed from the live pan before the assignment. The traces
also show `E2 10 14; E1 14` temporarily driving gain outside the normal
pan sweep before returning to the target. These are black-box DSP
observations from the exact authored cartridge images, recorded in
`build-sgb-portable/pan-order-baseline.json`.

The paired parser now retains the origin of the final `E2` separately
from the final position and applies the events when the note is due.
Both mixers limit the pan position to the defined 0–20 range at every
fade update. A fresh fade starts from the audible position. The earlier portable program
indexed outside the table and emitted incorrect gains in all four
endpoint-assignment controls. The replacement intentionally gives a
bounded stereo result for that sequence. Exact gain and timer
quantization still differ from the originals.

The first GBB run passes all 28 ordered-pan checks across both boards.
All-open bsnes passes 56 PCM checks across both boards and regions.
Mesen with the open IPL reproduces all 15 timed DSP writes after
restoring a live resident effect on each of the same four profiles.
The numerical register, sound replay, and PCM verification reports are
in `build-sgb-portable/pan-order-v2-*`.
The broader GBB run found a timing regression in that exact build.
The final eight-voice interval is 92,083 clocks on SGB1 and 92,083 on SGB2,
above the unchanged 92,000-clock cap. A trial shorter lookup reaches
92,035 clocks on SGB1 and remains above the cap. Applying the clamp
when the fade updates the held position keeps ordinary note rendering on
its original path. This build restores all eight voice-allocation
contracts, with final intervals of 91,923 and 91,987 clocks.
The `pan-order-v2` archives below reproduce the regression.

The revised `pan-order-fast-v2` run also passes all 28 ordered-pan cases
and replays the same 15 timed effect writes on all four Mesen profiles.
The exact NTSC images pass 94 other GBB checks, covering pan cancellation,
stereo phase, mixer fades, polyphony, carried notes and boundary controls.
The exact regional binaries pass all 92 targeted all-open bsnes runs.
These cover the ordered scores, six-frame valid and truncated uploads,
rapid score and sample transfers, cartridge WRAM, mouse, display
commands, borders and replay. The full inventories have a wider scope.
An earlier full NTSC run of `opening-tie-v2` was interrupted after 466
passing cases, and its PAL run did not start. The partial logs are kept
separately from complete qualification reports.
The first four qualification shards on `pan-order-fast-v2` pass all
168 selected cases in NTSC and all 168 in PAL. Each region has 662
cases in its full inventory. The reports are
`build-sgb-portable/pan-order-fast-v2-qualification-{ntsc,pal}-{1,2,3,4}/report.json`.
Two independent regional exports match their full suites and the
extracted archive contents.

| Revised archive | SHA-256 |
| --- | --- |
| `pan-order-fast-v2-archives/sgb-firmware-ntsc.tar.gz` | `49dfad784960936c2b8b3461c7f33a36454099d813cb9cc4fe2a0ffe886c83c2` |
| `pan-order-fast-v2-archives/sgb-firmware-pal.tar.gz` | `3251d1032f4e1c846c7752f3d3968a5b79ad369351c1b4353bed95a0c74ba0ca` |

```sh
suite=build-sgb-portable/pan-order-v2-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pan-assign
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-pan-edge" --uploaded-music pan-assign-paired-reverse-edge
```

The `pan-order-v2-archives/` exports match two independent builds per
region. All seven emulator images match the full suites and the
checksums also pass after extraction. Full-suite manifests hash to
`27f9c24329ccc8afaadb52005fe0b2d6b3dbe25db964a5cd0bb6b11445f4f6b0`
for NTSC and
`44d6e215d4fdb174e2cdeda62bb1587dd7aa69bb5e105597f9d8c7c3ac1e065a`
for PAL.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `28785b9e45a0fd79a7a58697a0d2b1da1f814e14a42e29bf4efd548d61d42a17` |
| `sgb-firmware-pal.tar.gz` | `1de1ffa347ef2020cf1701253e058b5e098417218c6d8990266d1bc09956ccf9` |

##### Pan commands at the end of a pattern

Eight authored two-track scores put an `E1` assignment, positive
`E2`, zero-duration `E2` or no change before either the first
terminator or a later peer's terminator. Both privately supplied
original programs apply the first terminator's `E1` and discard the
later `E1`. A positive `E2` at either terminator leaves the
next three key-ons at their old stereo position. The zero-duration
command holds a live fade at the same intermediate balance on all
three returning notes, in both voice orders. The observations and
eight cartridge hashes are in
`build-sgb-portable/terminator-pan-baseline.json`.

The previous replacement retains a positive `E2` in the pending
voice record and can start it in the next pattern. It also loses a
zero-duration cancellation on the voice that owns the first
terminator. The correction discards new fades at a terminator,
preserves the pending cancellation and commits the first voice's
held balance. Live pan records and queued events have separate
storage.

The GBB register checks improve from 10/16 to 16/16 on identical
cartridges. In the zero-duration witnesses the revised mixer holds
`46/8` (left/right) on all three returning notes, while both original
programs hold `19/6`. New positive fades at a terminator keep the
returning notes at `0/54` in the replacement and `0/22` in the
originals. The contracts verify ordering and stereo trajectories.
Exact gain and clock quantization remain separate work.

```sh
suite=build-sgb-portable/tail-pan-v9-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pattern-tail-pan
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-audio" --uploaded-music tail-pan-ends-first-cancel
```

The eight-voice transition originally exceeded the existing 92,000-clock
limit in the first implementations of this change. The final implementation
retains the voice slot already selected by tremolo, reuses the register mask
when keying voices and omits the departing parser reload. The phrase
dispatcher loads its cursor from `$22:$23`. All eight polyphony
contracts pass, with 91,924 clocks for the final full transition on both
boards. The earlier implementation's 16 new pan checks passed while its
polyphony checks failed. The evidence is kept separately from the verified
firmware.

All 32 all-open bsnes PCM checks pass on the exact export, covering
each score on both boards in NTSC and PAL. The four one-pixel drawing
checks also pass, including erase and save-state replay. The 36 reports
record the core, program and authored cartridge hashes in
`build-sgb-portable/tail-pan-v9-bsnes/`. GBB also passes all 54
adjacent pattern-boundary controls on the same NTSC programs.

Mesen 2.1.1 boots the exact `tail-pan-v9` images with the open IPL in
both regions and models. All four replay the same 15 timed DSP writes
for a live effect across save and restore. The full regional manifests
hash to `65c428c3a6d3918f5b099540260ed971a6c93cc79e2e4423fc5372a6a427685b`
and `cf6b1721810508265148b18ba2936bc93f3f58258423e95cc126354d3d7b9c1e`
for NTSC and PAL respectively.
ares v147 verifies cold boot, all eight button press and release pairs,
and viewport pixels for both exact NTSC images. Both runs time out
during Xvfb teardown after completing the checks. The reports are
`build-sgb-portable/tail-pan-v9-ares-{sgb1,sgb2}.json`.

The compound follow-up pairs an `E1` assignment with positive or
zero-duration `E2` in both orders. Both original boards use the
assignment when its voice terminates first. On the later peer,
both clip a new fade and hold the current balance when a live fade
is cancelled. Both boards produce a constant `2/21` on all three
returning notes after a first terminator assigns position 4.
The portable mix at that position is `10/43`.

The earlier implementation kept the first terminator's cancellation
but lost the bit that distinguishes a cancellation with an
assignment. It held the old `46/8` ramp position. Retaining both
bits while clipping positive fades gives 32/32 GBB cases, up from
28/32 on the same ROMs. The eight new scores also pass PCM
qualification on all four all-open bsnes profiles. The private
reference observations, GBB before/after runs and bsnes reports are
`terminator-pan-compound-before.json`,
`compound-tail-pan-v1-gbb-before.json`,
`compound-tail-pan-v1-pattern-tail-pan.json` and
`compound-tail-pan-v1-bsnes/` under `build-sgb-portable/`.

##### Voice-volume commands at the end of a pattern

The original SGB1 and SGB2 programs discard a new per-voice `EE` fade
at the first terminator of a paired pattern. They retain a direct
`ED` assignment on either side of the discarded fade. A zero-duration
`EE` stops a running fade and holds the intermediate gain. The shared
`E6` command can start a song fade at the same boundary.

The replacement used the ordinary timed-event routine at that
terminator and started a new voice fade. The corrected handler commits
the direct assignment or retains the live voice level when a positive
fade has no owning event. It still uses the cancellation path for zero
duration. The original software and replacement run identical test
cartridges. These are DSP register observations, with the constant peer
gain checked separately from the affected voice.

| First voice's tail commands | Original SGB1/SGB2 gain on four returning notes | Previous portable | Corrected portable |
| --- | --- | --- | --- |
| `EE 12,64` | 70, 70, 70, 70 | 61, 14, 5, 5 | 70, 70, 70, 70 |
| `ED 128` then `EE 12,64` | 22, 22, 22, 22 | 20, 8, 5, 5 | 23, 23, 23, 23 |
| `EE 12,64` then `ED 128` | 22, 22, 22, 22 | 17, 0, 5, 5 | 23, 23, 23, 23 |
| `EE 0,64` during a live fade | 19, 19, 19, 19 | 16, 16, 16, 16 | 16, 16, 16, 16 |
| `E6 12,64` | 62, 14, 5, 5 | 61, 14, 5, 5 | 61, 14, 5, 5 |

GBB improves from 6/12 to 12/12 in each region on identical cartridges.
All twelve
all-open bsnes runs for the new fade and assignment cases have audible
playback and a quiet tail on both boards and regions. The original
program observations and portable comparisons are in
`build-sgb-portable/score-tail-fades-v1/`. The assertions distinguish
stable assignments, cancellation and continued fades with a small
allowance for gain quantization.

```sh
suite=build-sgb-portable/tail-gain-check
python3 -B scripts/build_sgb_portable.py "$suite"
python3 -B scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" tail-gain-dsp --pattern-tail-gain
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 tail-gain-pcm --uploaded-music tail-gain-voice-first-fade-set
```

##### Solo voice volume across patterns

The original programs also hold the final voice volume when a solo
track ends during a running fade. If the track requests a new positive
`EE` just before the end, the next pattern still starts at the held
level. A shared `E6` continues changing song volume. The voice gain
at the next note can become a new ramp origin if that note has its
own timed `EE` command.

The solo renderer now queues `EE` until a timed event owns it. It keeps
the gain at the command separately from the live gain at the owning
event, so an `ED` between the two changes the level without changing
the fade slope. A pattern end drops the queued command, stops the
live voice ramp and retains the current gain. The five 80-entry
phrase histories move to `$5A70–$5BFF` to fit the new code. The
driver's pattern and event limits retain their existing bounds.

The authored solo comparison measures the same seven control sequences
on both boards. The initial steady level is 70. After a new fade without
a timed event, both original programs keep 70. After a direct assignment
and a discarded fade, they keep 22. When the departing pattern ends
during an existing fade, they hold 19 even if a new fade was queued.
The portable mixer holds 70, 23 and 17 respectively. With an actual
note after the command, the new firmware retains the preceding
portable onset gains of 20 for assignment before fade and 18 for
assignment after fade on the authored SGB2 passage. The original
SGB2 measurements are 20 and 17.

The exact final NTSC and PAL images pass all 14 solo DSP checks each.
All four bsnes profiles play the active-fade replacement witness and
return to silence. The preceding NTSC firmware passes four of fourteen
checks with the same cartridges. Ares v147 executes the cartridge-owned
SPC upload and shows its completion screen on the final images.
The original-program comparisons and exact-image reports are in
`build-sgb-portable/score-tail-fades-v1/solo/`.

```sh
suite=build-sgb-portable/solo-tail-gain-check
python3 -B scripts/build_sgb_portable.py "$suite"
python3 -B scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" solo-tail-gain-dsp --solo-tail-gain
```

##### Running voice fades across paired patterns

The original SGB programs hold a running per-voice fade when a paired
pattern changes. For the staggered control, SGB2 also holds the fade on
the longer voice when its peer ends the pattern. At paired-pattern
initialization, the replacement now clears the active voice-fade mask
alongside the queued gain controls. It keeps the committed voice gains.
Timed events in the new pattern can still start a new ramp, and the
shared song fade retains its separate state.

The original programs held gain 19 on four returning notes in the
measured passages. The preceding replacement dropped from 16 to 5 as
the old ramp continued. The corrected mixer holds 16. The authored
checks cover either owner, a new fade at the terminator, and a longer
second voice clipped by its peer's end. They check the peer's constant
gain, stereo routing and note order as well as the held gain.
The exact NTSC and PAL images each pass all 20 paired gain checks in GBB.
The NTSC control at `fb4c8d1` passes 12 of 20 on the same cartridges.
The 10 carried-note, 12 pattern-boundary and 12 voice-fade checks
also pass on the corrected NTSC images. Mesen 2.1.1 with the open
IPL passes startup, viewport, input press and release for both
images in both regions.

The reduced original and portable DSP traces are in
`build-sgb-portable/score-tail-fades-v1/`. Rebuild both regions for
`--pattern-tail-gain` using the command above for paired scores.

#### Vibrato

Uploaded scores accept vibrato on (`E3`) and off (`E4`). Delay
counts score ticks. The phase advances on SPC timer pulses at a rate
derived from the score tempo, then a triangle wave adjusts the programmed
pitch without retriggering the DSP voice. The pitch calculation uses a
linear approximation to a semitone. [N-SPC voice commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

The authored witness plays a 48-tick note with a four-tick delay and a
short second note after `E4`. Both original board programs started at
pitch 1068, began updating it after about 20,900 SPC cycles and traversed
1056–1084 before the next note. Both portable images began updating after
about 23,900 cycles and traversed 1056–1080. The portable and original
intervals between key-ons were about 263,100 and 260,300 SPC cycles
respectively. The second note uses pitch 1132 on both. The measured
envelope and note order agree within the checker bounds. Per-pulse phase
and quantization differ.

Each concurrent voice now carries its own settings, countdown and phase
for the active note. An upcoming `E4` stays in the prefetched event until
that event is due. Both original programs update voices 2/3 after
approximately 24,800/46,000 clocks in the paired fixture. GBB sees about
23,000/46,000 clocks, with pitch ranges 1056–1080 and 1111–1153 against
1056–1084 and 1112–1156 on the originals. The steady control produces no
pitch changes between key-ons. Both voices stop modulating on the second
note. The two single-track witnesses also pass. The independent eight-voice
contract retains its unchanged onset bounds, including the next-pattern
interval. Exact modulation phase and timing during heavily loaded patterns
remain open.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/poly-vibrato-clock3 \
  build-sgb-portable/poly-vibrato-observations --vibrato
```

Single-track scores also accept `F0` with a vibrato fade duration in score
ticks. Each new pitched note resets the rise in depth. The fade begins
after the `E3` delay while the pitch phase continues across each timer pulse.
Duration zero uses full depth immediately after the delay. `E4` makes the
next note steady.

The two `vibrato-fade` witnesses each play two 56-tick notes with the same
pitch under `E3` and `F0`, followed by a steady note after `E4`. With a
24-tick fade, the maximum excursions of the first note in the early, middle
and late observation windows were 12, 28 and 44 pitch units on SGB1 and 12,
28 and 40 on SGB2. Both portable images produced 9, 27 and 41. On the second
note the depth reset again. The zero-duration controls reached full depth
in the early window on all four images. This uses owned music banks and
black-box observations from both original programs. The exact pulse phase
and pitch quantization still differ. [N-SPC voice commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

The preceding firmware rejected all four new cases. GBB passes all four
using the bundled IPL and both authored boot overlays, plus all eight
previous vibrato cases, eight polyphony cases and four pitch-envelope cases.
bsnes plays all four new cases and completes the score.

A paired witness uses `F0 24` on voice 2 and `F0 00` on voice 3. Each voice
keeps its own programmed fade during lookahead. When a note begins it
latches the duration and countdown for the sounding voice. An upcoming
`E4` cannot cancel the current note's fade. Both original programs and the
portable images restart the rise on the second note and stop modulation
after the third key-on. For the first portable note the early, middle and
late maxima on voice 2 are 9, 27 and 41 pitch units. The original programs
produce 12, 24 and 40. Voice 3 reaches 41–48 units through all three windows.
The before/after GBB result is 4/6 to 6/6 across the solo and paired cases.
The unchanged eight-voice timing and existing vibrato checks pass 8/8 each.
Both bsnes profiles play the paired score through completion.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/poly-fade-v2 \
  build-sgb-portable/vibrato-fade-observations --vibrato-fade
```

Single-track `EB` and `EC` turn tremolo on and off. The effect changes both
channel levels while a note sounds. A per-note delay is counted on the
score clock. Timer pulses then advance a triangle, whose depth attenuates
the existing channel gain and retains pan and polarity. A new pitched note
restarts the delay. Ties keep the current phase.

Both private original programs attenuate each centered side from 7 to 0,
with a period near 29,000 SPC clocks. Their first updates occur at
14,448–17,008 clocks relative to the two key-ons. The portable builds vary
from 19 to 1 with a 29,123–29,124-clock period and first updates at
21,220–24,244. The gain magnitude and start timing therefore remain
approximate. The measured note pitches and key count agree. `EC` leaves the
third note steady. The preceding images reject both test cases, and bsnes
plays both through to completion on the current firmware. The eight-voice
onset bounds were retained after moving the common `E0`–`E3` parser branch
ahead of the added `EC` check.
[N-SPC voice commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/tremolo-v5 \
  build-sgb-portable/tremolo-observations --tremolo
```

The paired tremolo cartridge sends distinct `EB` delays, rates and depths
on two voices with opposite pan positions. Both originals begin each
voice independently, vary just its audible side and leave the third
note stable after `EC`. The portable renderer latches each voice's
parameters from the parser at key-on and keeps the delay and phase with
that voice. It skips gated or effect-owned voices and follows the current
track pan. The paired and steady cartridges are byte-identical across
the original and replacement runs.

The original first-note volume writes begin near 18,500 and 41,900 SPC
clocks. The portable builds begin near 24,600 and 47,600. The normalized
attenuation and delay ordering agree, with different absolute gain and
modulation resolution. The choice of panning, clean restart and off
transition are checked in both GBB profiles. The tremolo suite goes
from 4/6 to 6/6 in GBB. Its selected mix-slide, vibrato and pitch-slide
controls also pass 34/34. Both bsnes profiles play and complete the
solo, paired, steady and pan-slide checks.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/paired-tremolo-v2 \
  build-sgb-portable/paired-tremolo-observations --tremolo
```

#### Tremolo delay on note onset

The authored eight-note sweep varies only the delay for its first
five notes. It then varies rate and depth independently of the delay
and sends `EC` before the last pitched note. The paired variant adds
an independently held and unmodulated voice. The observer distinguishes
the first DSP volume write from the first value that differs from the
key-on gain. The pinned references contain DSP observations and hashes
from caller-owned SGB1 and SGB2 ROMs. The checker rebuilds each test
cartridge and verifies the hash before using the matching reference.
No original ROM is needed to run it. [N-SPC tremolo parameters](https://sneslab.net/wiki/N-SPC_Engine#Tremolo_On_(VCMD_$EB)).

The previous solo and paired players wait until the entire delay has
counted down after key-on. The new firmware counts note onset as the
first delay step, so zero and one both permit the first modulator
update after key-on. Rate and depth still control the existing
oscillator. Ties continue the phase and the `EC` test stays steady.
Across three NTSC traces, all 18 nonzero-delay first writes land
within a timer pulse of the reference. The largest error falls from
6,347 to 1,630 SPC clocks. The zero-delay first note still reflects
startup preparation and timer phase. Its paired offset is about
2,307 clocks in the tempo-96 trace. Exact wave shape is still open.
The three matching PAL traces also pass, with a largest nonzero-delay
offset of 1,630 clocks. The existing six-case centered, opposite-pan
and steady DSP check passes on the byte-identical NTSC trial.
Two additional tempo-77 passages switch which board plays solo and
which plays paired. Both pass the same onset bound. All eight selected
bsnes tremolo and paired-tremolo checks pass across both regions and
boards. Mesen 2.1.1 uses the open IPL and passes the four viewport,
input and live-effect replay profiles. Each replay repeats 15 timed
DSP writes. The exact reports are in `final/native`, `final/bsnes` and
`final/mesen` beside the archive checksums.
Ares v147 passes cold boot, all eight forwarded inputs, pixel-exact
viewport replay and clean quit on the four profiles in `final/ares`.
Stock bsnes v115 passes startup, all eight press/release pairs and reset
on the four profiles in `final/stock-bsnes`, using its embedded boot
images. The same regional program exports pass eight bounded commercial
smoke runs in all-open bsnes with caller-owned Game Boy Camera and
Pokémon Pinball cartridges. The reports in `final/commercial` verify
viewport progression and audio.
An alternate trial moved the decrement to note setup and exceeded the
available code gap. The shipped check fits the existing segment layout.
The failed build, baseline, trial and final traces are in
`build-sgb-portable/tremolo-delay-sweep-v1/`.

```sh
root=build-sgb-portable/tremolo-delay-sweep-v1
trace=build/gameboy_snes_65c816_apu_trace
ref=tests/fixtures/sgb/portable/tremolo-delay.json
python3 -B scripts/probe_sgb_tremolo.py "$trace" "$ref" "$root/final/ntsc" \
  tremolo-sgb1.json --model sgb1 --tempo 96 --verify
python3 -B scripts/probe_sgb_tremolo.py "$trace" "$ref" "$root/final/pal" \
  tremolo-sgb2-pal.json --model sgb2 --tempo 96 --paired --verify
```

An `F9` directly after a single-track pitched note starts a slide after its
specified delay. The two counts use the score clock. The voice keeps playing
while each tick moves its pitch toward the destination, which uses the same
instrument tuning as a normal note. Invalid destination bytes reject the
score before any key-on. A subsequent pitched note or rest ends the slide.
[N-SPC pitch slide command](https://sneslab.net/wiki/N-SPC_Engine#Pitch_Slide_To_Note_(VCMD_$F9)).

Owned upward and downward fixtures delay six ticks, slide for sixteen ticks,
then play a second note. A third fixture uploads an instrument with a 1.5×
pitch multiplier. Both private board references reached pitches 2140, 1068
and 3210 respectively. They began changing pitch about 31,600 SPC clocks
after key-on and reached the target by 118,004 clocks. The portable programs
reached 2136, 1068 and 3210, with first changes at 34,563–37,493 and final
changes at 116,491–119,389 SPC clocks. They make 16 integer steps per slide.
The original traces show 41–43 distinct steps between ticks. Concurrent
track slides and exact pitch trajectories remain open.

The previous build passed only the two malformed controls. Both updated
board profiles pass all eight GBB trace cases and all eight bsnes PCM cases.
The existing 8-voice, vibrato and uploaded-asset selections pass 8/8, 8/8
and 16/16 respectively on the same portable binaries.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/native-pitch-slide-verified
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/native-pitch-slide-verified \
  build-sgb-portable/verified-pitch-pitch-slide --pitch-slide
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/native-pitch-slide-verified sgb2 build-sgb-portable/pitch-asset-bsnes \
  --uploaded-music pitch-slide-asset
```

Single-track scores also accept persistent pitch envelopes `F1` and `F2`
and clear them with `F3`. Each subsequent note restarts the delay and slide.
The `F1` fixture slides up an octave from each note's ordinary pitch.
Both original board programs interpret the `F2` fixture's negative
12-semitone operand as a starting pitch one octave above the note, then
slide down to it. The portable driver follows that measured direction.
A third note after `F3` holds steady in both fixtures.
[N-SPC pitch envelopes](https://sneslab.net/wiki/N-SPC_Engine#Note_Pitch_Envelope_To_(VCMD_$F1)).

The original traces show 32 distinct writes per envelope. Their first
changes occur at 14,616–17,655 SPC clocks relative to each key-on, with
final values at 78,519–80,632. The portable traces step 12 times,
starting at 20,838–21,474 and ending at 80,191–80,814. Pitches agree
within six DSP units. Exact interpolation remains open.
GBB improves from 0/4 to 4/4 trace cases, and bsnes
passes all four PCM checks. The eight-voice and in-note slide
regressions both pass 8/8 on the same binaries.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/native-pitch-envelope-v3
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/native-pitch-envelope-v3 \
  build-sgb-portable/envelope-v3-pitch-envelope --pitch-envelope
```

The paired envelope witness puts a delayed upward `F1` on voice 2 and a
later downward `F2` on voice 3. Both original programs reach pitches near
2,140 on their first long note, then start a shorter note which clips the
downward envelope. `F3` leaves the third note steady. The portable
renderer retains a separate live trajectory for each voice and preserves
parser settings for the next event. It applies the step on the shared
score clock before vibrato publishes that voice's pitch. The SPC extension
and live state occupy disjoint areas above the uploaded sample catalog.

On the owned witness both original programs agree on the key-on pitches,
directions and endpoint behavior. The portable first-note steps begin at
about 28,600 and 49,500 SPC clocks, versus 24,500 and 45,700 in the
originals. The portable pitch curve is coarser. The unchanged unmodulated
control keeps both voices steady, and the previous replacement rejects
the two valid modulated cases. The GBB host needed SPC700 `AND A,!abs`
for the active envelope mask. Its independent CPU contract verifies
16-bit addressing, four cycles and the affected flags.
GBB passes all eight envelope cases, up from six. All 28 related DSP
checks for pitch slides, vibrato, vibrato fades and paired tempo also
pass. Both bsnes profiles play and complete all six selected envelope
and vibrato fixtures. The SPC700 contract passes in the regular build
and under ASan/UBSan with leak detection disabled.
[SPC700 instruction reference](https://snes.nesdev.org/wiki/SPC-700_instruction_set).

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/paired-envelope-v3 \
  build-sgb-portable/paired-envelope-observations --pitch-envelope
```

The same polyphonic pitch scheduler handles `F9` next to a pitched event.
The parser consumes and validates the slide operands with that event.
Each sounding voice keeps its own position, countdown and endpoint even
if another voice continues without a slide. A later note starts from
its own pitch. Malformed destinations in a later track fail silent
validation before the first key-on.

The owned two-slide cartridge starts from roughly 1,068 and 2,140 DSP
pitch units and moves each voice toward the other's pitch. On the
originals the first updates are around 24,700 and 45,900 SPC clocks.
The replacement begins near 28,600 and 49,500 and reaches within four
pitch units of both observed targets. The one-slide and steady controls
retain the untouched voices' original pitch. The step resolution and
exact timing still differ from the originals.
GBB's pitch-slide suite passes 16/16, up from 12/16. The envelope
selection remains 8/8. All eight new playback and rejection cases pass
in bsnes, and the first two standalone qualification shards pass 36/36.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/paired-pitch-slide-v2 \
  build-sgb-portable/paired-slide-observations --pitch-slide
```

Uploaded scores accept the stereo echo-return fade `F8`. A duration of zero
leaves the return levels alone. The driver advances both return bytes with
independent fixed-point steps on the score clock and uses the existing
master-volume envelope for the signed DSP output. It preserves the
unsigned byte interpolation observed on both original programs across
the signed DSP boundary. An `F6` clears the return levels and inhibits
echo writes. An in-progress fade can continue changing the return levels
with echo writes disabled. `F5` re-enables the writes.
[N-SPC echo commands](https://sneslab.net/wiki/N-SPC_Engine#Echo_Volume_Fade_(VCMD_$F8)).

In the authored fixture, both original programs fade `20/E8` to `E0/30`.
Each takes 24 ticks and reaches the target about 209,400 SPC clocks after
the first key-on. The portable programs take approximately 218,600 clocks.
The zero-duration fixture retains `20/E8`. In the echo-off fixture, both
originals disable writes about 128,340 clocks after the first key-on, then
continue the fade from zero and reach the original target. The portable
programs disable writes about 130,900 clocks after key-on and follow the
same sequence. The exact timing and per-tick rounding differ.

The same six fixtures fail on the preceding build and pass on both GBB
profiles with the updated firmware. Both bsnes profiles also play all six
fixture comparisons, plus the existing master fade and eight-voice controls.
The GBB eight-voice, pitch-slide and mix-slide checks pass 8/8, 8/8 and 10/10.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/native-echo-slide-verified
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/native-echo-slide-verified \
  build-sgb-portable/echo-verified-echo-slide --echo-slide
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/native-echo-slide-verified sgb2 build-sgb-portable/echo-off-bsnes \
  --uploaded-music echo-slide-off
```

Concurrent tracks queue `F8` and `F6` until the corresponding note or
rest comes due. Echo changes apply after the scheduler issues the due
key-on, matching the ordering observed for `F6` on both retail programs.
The three witnesses use two voices, a 24-tick fade, a zero-duration
control, and an echo-off during the fade. Both retail profiles begin the
fade just after the second key-on and reach `E0/30` about 213,300 SPC
clocks after the first key-on. The portable profiles reach the same
endpoint around 219,000 clocks. In the echo-off case the portable
profiles clear both returns immediately, while the first observed
retail update after disabling writes is already one step into the
continued fade. The earlier portable build rejects all six concurrent
cases. Both GBB and bsnes v115 pass all six updated cases. The later
paired routing and buffer-change witnesses cover `F5` and `F7`.
Several commands before one event and exact DSP tick timing remain open.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/echo-paired-v3 \
  build-sgb-portable/echo-paired-observations --poly-echo
```

Percussion events `CA–DF` select the catalog entry at the song's percussion
base plus the event's offset from `CA`. `FA` changes the base. Both original
programs play the selected instrument at note `A4`, and the instrument
remains selected for later pitched notes on that track. The portable
driver validates the selected entry during the silent pass, then uses
the regular voice setup and gate scheduler. It accepts a base change
within a solo track and during concurrent track setup.
[N-SPC percussion format](https://sneslab.net/wiki/N-SPC_Engine#Percussion_(VCMD_$CA-$DF)).

In the solo witness, both original programs and the replacement play
DSP pitches 2140, 3210, 1602, 2140 and 1132 with sample sources
`4,5,5,4,4`. The two-voice witness switches the two sources independently
and keeps them on the following pitched notes. Both models reproduce all
authored envelope bytes. The paired replacement reaches its second
key-on after about 94,000 SPC clocks. The original programs take about
91,000. The malformed late percussion event rejects the entire score.
GBB improves from 2/6 to 6/6 trace cases. Both bsnes profiles pass the
six PCM checks. The eight-voice and voice-inheritance selections remain
8/8 and 4/4 respectively.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/native-percussion-v1
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/native-percussion-v1 \
  build-sgb-portable/percussion-v1-percussion --percussion
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/native-percussion-v1 sgb2 build-sgb-portable/percussion-bsnes \
  --uploaded-music percussion-paired
```

Finite uploaded scores may now list up to 64 patterns within the unchanged
2,048-byte-read and 128-event traversal budgets. The previous eight-pattern
limit rejected complete longer scores before their first note. Both original
programs played all twelve patterns in the authored `long-form` witness.
GBB now plays the same twelve pitches within five DSP pitch units, with
43,000–50,200 cycles between the notes. The originals take 43,000–44,650
cycles. The longer first portable transition still has the previously
observed preparation delay. The malformed twelfth-pattern control never
produces a key-on. GBB and bsnes pass both checks on both board profiles.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-long-form-qualified \
  build-sgb-portable/long-form-observations --long-form
```

The later long-score probe exposed a conflict between that 64-pattern
limit and the 2,048-byte traversal budget. Both original programs play an
authored sequence of 64 pattern entries sharing one single-note
channel table. The preceding replacement rejects it silently after
63 events with zero reads left. Its 65-pattern control stops at the
same place. An isolated read-budget change makes all 64 entries play but
still rejects the longer list at entry 65, with 6,140 reads left.

The portable player now reserves history for 80 patterns and allows
8,192 checked byte reads per traversal. A validated timed loop renews the
same budget. Uploaded addresses are still checked against the admitted
score span. The seven history arrays occupy `$5A40–5BCF`,
`$5CA0–5CEF` and `$4F00–4F4F`, outside the uploaded score and sample
regions. The distinct 128-event limit remains in place. The originals
also play the 129- and 255-note single-pattern probes, so those longer
event histories remain a separate compatibility gap.

The native GBB check observes all 64, 65 and 80 key-ons, in pitch order,
on both boards and regions. All twelve independent all-open bsnes
checks produce audible playback with the same cartridges and images.
The before/after inputs, reduced DSP traces
and score counters are in `build-sgb-portable/score-limits-v1/`. The
80-pattern cartridge hash is
`1e848630f82a37aa044f4c679cfe47c5af6969a53c7851ecb262e34d786530ba`.
The NTSC and PAL full suite manifest hashes are
`902dc3b1c1c40e38f81579d05ce9232079dd9ba9c1991481244915b48754ac89`
and `d2a0a90e6ce58c34e209d5c4de97f1701af955b75ab85584d0bf0fab6cb247eb`.
The original extended-history build stored the target and channel
table addresses in the wrong histories, leaving 20 failures in the
30-case NTSC branch sweep. The corrected build records the channel
table from the decoded word and the incoming phrase position from
the cursor after subtracting two. The initial result is retained in
`repeat-ntsc.log`. Both corrected region builds pass all 30 branch
and repetition checks, including silence for invalid targets.
The original-program measurements use the caller's local images.
[Published phrase format](https://sneslab.net/wiki/N-SPC_Engine#Phrase_Format).

```sh
root=build-sgb-portable/score-limits-v1
trace=./build/gameboy_snes_65c816_apu_trace
checker=/path/to/gbb-at-0a794fb
for region in ntsc pal; do
  suite="$root/corrected-$region"
  python3 -B scripts/build_sgb_portable.py "$suite" --region "$region"
  for model in sgb1 sgb2; do
    for case in patterns-64 patterns-65 patterns-80; do
      python3 -B scripts/probe_sgb_score_limits.py "$trace" "$suite" \
        "$root/gbb-$region-$model-$case.json" --model "$model" --case "$case" --verify
      python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
        "$suite" "$model" "$root/bsnes-$region-$model-$case" --uploaded-music "$case"
    done
  done
done
python3 -B scripts/probe_sgb_score_limits.py "$trace" /path/to/reference-images \
  "$root/original-sgb2-patterns-80.json" --model sgb2 --case patterns-80 --original --verify
```

#### Long event sequences and ties

The original SGB1 and SGB2 programs play all 129 and 255 notes in the
single-pattern controls. The 128-note control establishes that the
previous replacement's rejection starts at event 129. Its validator
still had 1,887 reads available, separately identifying the event limit.
That player supported up to 255 timed events per traversal and rejected
the 256th event before playback. Both original board programs play that
same 256-event cartridge.

The first 128 solo events keep the existing gate flags. The upper 127
use 16 packed bytes at `$5D90–5D9F`, above the pending mixer and loop
state and below sample storage. The existing 41,296-byte sample span
and 30-region catalog checks pass on both boards and regions, including
the case that also uses the maximum echo delay. The change retains the
current upload and echo layout.

All four GBB profiles play the 128-, 129- and 255-note controls and
reject the 256-event control before a key-on. A 147-event passage
includes four ties at the start and across the first two packed bytes.
Both original board programs and all four replacement profiles give
143 key-ons in the expected pitch order. The two tied intervals range
from 49,147 to 49,155 SPC clocks on the originals, and from 49,162 to
49,229 on the replacement. All sixteen all-open bsnes checks pass
the audible controls and silent rejection. The solo tie suite and
mixer slide suite pass 6/6 and 10/10 per region. The twelve-pattern
checks pass 4/4 per region, including the malformed last pattern.
Mesen 2.1.1 with the
open IPL repeats its 15 timed DSP writes after save/load in all four
profiles. The four coherent scanout samples still give 143/151 NTSC
and 158/159 PAL updates over 179 intervals.
All four bsnes profiles pass four fresh-process battery stages, and
the GBB custom-SPC replacement probe still runs both uploaded programs
in all four profiles.
Ares v147 passes cold boot, all eight forwarded inputs and viewport
replay in each profile. The four Kirby's Dream Land 2 smoke runs
reach changing game pictures and audible output with a local cartridge.
The exact archived images pass 30/30 branch and repeat cases per region.

The packed build's NTSC and PAL full suite manifest hashes are
`b6d52168b6956ead799df9b46c3756b1e21154b037fceff3794a5ca6604651c8`
and `f24b59d214afdaca481a700c35e27cff78697a487219c6de133608bd277a60d2`.
Reports and logs are under `build-sgb-portable/score-limits-v1/`.

```sh
root=build-sgb-portable/score-limits-v1
trace=./build/gameboy_snes_65c816_apu_trace
for region in ntsc pal; do
  for model in sgb1 sgb2; do
    for case in notes-128 notes-129 notes-255 notes-256-invalid notes-upper-tie; do
      python3 -B "$checker/scripts/probe_sgb_score_limits.py" "$trace" "$root/packed-$region" \
        "$root/gbb-$region-$model-$case.json" --model "$model" --case "$case" --verify
    done
  done
done
```

Use the scripts from `0a794fb` for the historical command above. The
current probe calls the identical 256-note ROM `notes-256`.

#### Wide event counts and loop replay

The first wide-counter build tracks up to 1,024 timed events in one validated
traversal. The solo player's packed gate history occupies `$5D00–5D7F`.
A separate cursor tracks solo notes across polyphonic passages. The
phrase history stores the high bits of both counters in `$4F90–4FDF`
so branches can distinguish a full-page traversal from an empty loop.
On playback a proven loop restores the full solo cursor. The sample,
catalog and echo allocation boundaries are unchanged.

The 256-note cartridge has SHA-256
`803cb6095633bb120a952c39ccdb48d8e8791dc6f594d6ebeea5052199295c8c`.
It produced zero key-ons on the 255-event build and now produces 256 in
pitch order on both boards and regions. The page-crossing tie cartridge
produces 265 key-ons from 270 events on both original board programs and
the four portable profiles. All four profiles also play 1,024 notes in
pitch order. The 1,025-event control reaches the event bound with more
than 7,000 checked reads left and rejects before key-on.
This is a portable player limit. The hardware format may allow longer
scores.

The loop starts after a 256-note introduction. Its first note spans a
tie on every repeat. An intermediate build replayed the same pitches but
issued an early key-off about 51,000 SPC clocks after the note started.
The corrected loop skips that early release. Across the four profiles
the first key-off is 116,448–116,984 clocks after key-on. The original
programs give 117,815–117,943 clocks in the bounded loop observation.

GBB passes all twenty score and loop checks on the final images. Mesen
2.1.1 with the open IPL reproduces the viewport and all fifteen timed
DSP writes after restore in all four profiles. All-open bsnes passes
forty targeted tests across the four profiles, including the 41,296-byte
sample block and the 30-region catalog at maximum echo delay. Ares v147
passes cold boot, all eight forwarded inputs, viewport replay and quit
in each profile. The 180-field all-row cadence samples show 145 and 148
updates in NTSC and 164 and 161 in PAL. The prior build showed 143 and 151
in NTSC and 158 and 159 in PAL. These samples verify coherent output and
give a bounded cadence comparison. The NTSC and PAL full
test suite manifests hash to
`3709f0b49a76a64d9a620e4afd60b8fde3a2c8d91014524218aabb1732ac6798`
and `7a12630e0e6fb890787352ea35b11e8ff1a00ccdc4c5f1744b583c015185cec4`.
Reports are in `build-sgb-portable/score-width-v1/`.

```sh
root=build-sgb-portable/score-width-v1
region=pal
model=sgb2
# Use the source and fixture names from the original wide-counter milestone.
python3 -B scripts/build_sgb_portable.py "$root/repro-$region" --region "$region"
for case in notes-256 notes-page-tie notes-page-loop notes-1024 notes-1025-invalid; do
  python3 -B scripts/probe_sgb_score_limits.py ./build/gameboy_snes_65c816_apu_trace \
    "$root/repro-$region" "$root/repro-$region-$model-$case.json" \
    --model "$model" --case "$case" --verify
done
```

#### Extended timed-event history

Both locally supplied original programs play an authored sequence of
1,280 timed events with six ties in Mesen 2.1.1. Each produces all 1,274
expected voice-2 key-ons in pitch order. The SGB1 observation runs from
field 504 to 708 and SGB2 from 424 to 628. The observer sees ordered DSP
writes and field positions. Subfield timing is measured separately in
GBB. The preceding replacement rejects the same input before its first
note, with 7,135 checked score reads remaining and its event counter at
1,024. The first longer native reference attempts reached their trace or
wall-clock limits. Their partial output is retained separately.

The player now uses `$5D00–5D9F` for packed solo ties and allows 1,280
timed events per traversal. Pending mixer and loop values move to
`$4FE0–4FF4`, immediately after the phrase histories. The score span,
8,192 checked-read limit, 80-entry phrase history, sample capacity and
echo layout stay in place. The authored 1,281-event control reaches the
portable bound and stays silent. The behavior of that longer score on
the original programs was unverified at this milestone. See the later
[1,281-event comparison](#full-use-of-the-packed-tie-table).

The four board and region profiles play all 1,274 key-ons in order in
GBB. Each two-tie interval spans 8,154–8,221 SPC clocks across the four
profiles, including the first tie after event 1,024. All-open bsnes
plays about 163,840 stereo frames of the authored passage and confirms
silence for the over-budget control. The corpus contains the same
1,025-event cartridge under `notes-1025`, now treated as playable.
All four profiles pass the page-crossing loop check, including the
absence of a premature key-off after each loop restart. The two selected
Mesen runs, NTSC SGB2 and PAL SGB1, still replay the same fifteen timed
resident DSP writes after restore.
The 10 mixer-slide cases, 12 solo-gain cases, palette build contract,
sound-hook and upload-order contracts, GBB host contract and 65C816 trace
contract also pass. Four selected native ASan/UBSan audio contracts pass with
leak detection disabled. That sanitizer selection covers the host code.
The uploaded SPC sequence is exercised by the firmware and external-core
checks above.
The first combined CTest reached its 900-second wall limit under concurrent
qualification. Each board and region now has its own test. All four pass
in 226 seconds wall time with four workers, exercising two witnesses per
profile. The PAL sample-stream selection passes 48/48, including the
maximum sample span and echo coexistence cases.
The long tied cartridge SHA-256 is
`dc3d17ff85575aed960a2927e897da5d98f83ecc939fdbb0abc1e12b3766f188`.
The full suite manifests hash to
`2fe0d5f6286d88fa1eff703becb1d733204c4dee943d680fe32163a0d158b66d`
for NTSC and `8ec933e2c8826f9ce589c808d55c8dfdedc1c32c8b03d2f6f50f54dea8cbcbd2`
for PAL. Before/after traces and reports are under
`build-sgb-portable/score-extension-v1/`.

```sh
root=build-sgb-portable/score-extension-v1
trace=build/gameboy_snes_65c816_apu_trace
for region in ntsc pal; do
  suite="$root/repro-$region"
  python3 -B scripts/build_sgb_portable.py "$suite" --region "$region"
  for board in sgb1 sgb2; do
    for case in notes-1280-tie notes-1281-limit; do
      python3 -B scripts/probe_sgb_score_limits.py "$trace" "$suite" \
        "$root/repro-$region-$board-$case.json" --model "$board" --case "$case" --verify
    done
  done
done
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen \
  /path/to/local/reference-images "$root/repro-reference" --long-score
ctest --test-dir build -R '^gameboy_sgb_portable_score_limits_' --output-on-failure
```

##### Full use of the packed tie table

Both original board programs play all 1,281 notes in pitch order from
the authored cartridge that reached the earlier cap. Mesen 2.1.1
observes the first and last key-ons at fields 504 and 709 on SGB1 and
424 and 628 on SGB2. The cartridge SHA-256 is
`847b271a4c12bab3056ea2298b26d0023c5b673deadb6ba00858d3ccd0da29e0`.
The comparisons use local caller-provided programs. The report retains
DSP key-ons and hashes for the authored input in
`build-sgb-portable/cooperative-promotion-v2/editor-lock-v1/score-1281-reference/report.json`.

The program now uses the remainder of the packed tie table, through
`$5DAF`. The bound of 1,408 events follows from 176 bytes at eight
events per byte. Packed samples still start at `$5DB0`. The old
counter rejects after 1,280 events despite having room for 128 more.
In GBB, all four preceding board and region profiles reach that
counter with 6,879 checked reads left and produce zero key-ons.
The checked-read budget and phrase limit still bound validation.
The 1,408-event witness exercises ties in the added space, including
the last two events. The 1,409-event witness exercises the first
count beyond the packed table. This is a replacement storage limit.

All four corrected profiles play 1,281 key-ons in pitch order and
play the 1,408-event witness with its six ties as 1,402 key-ons.
The 1,409-event witness rejects before playback at count 1,408
with 6,751 checked reads remaining. The GB bootstrap, IPL and
callable addresses are unchanged. The only modified files in each
existing firmware inventory are its two SNES programs and their two
boot-appended images. The two new test cartridges add the exact
boundary and one-event-over cases. The full regional inventories
hash to `fe5ce9fc17958145c159fe60b78dc4f3dd355a8c6c7d6026f4fb8ac6953468b5`
and `ee8918f718da536cf19a2dd99d9865c80fbf4565baec5661d23dab293c07fbd4`
in NTSC and PAL order. Before and after reports are under
`build-sgb-portable/cooperative-promotion-v2/score-limit-1408/`.
All-open bsnes also passes the three new playback and rejection
checks per profile. Its four 180-field cadence samples produce the
same counters and coherent rows as the editor-lock milestone, and
the 47-step menu checks pass again. Mesen 2.1.1 observes the full
1,402-key-on sequence in pitch order on both original programs.
The first original SGB2 trial ends with exit 255 under concurrent
load. The isolated retry with the same cartridge and a 720-second
wall bound passes. Its result is in `original-1408-sgb2-retry/report.json`.
With the replacement and open IPL, Mesen restores the same viewport
and replays all 15 timed DSP writes from the live effect in all four
profiles. RetroArch 1.22.2 boots the extracted archives directly and
through its SGB subsystem. All eight runs pass the full-picture and
region checks and exit at field 260. GBB reproduces both received
bytes and the final machine states for both clock owners when
restoring an SGB2 link across viewport DMA. All four link replays
pass ASan and UBSan with `halt_on_error=1` and leak detection disabled.
The same sanitizer setup also passes the five native serial, host,
SPC700 CPU, host sound and IPL contracts.

```sh
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen \
  /path/to/local/reference-images score-1281-reference --score-case notes-1281-limit
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen \
  /path/to/local/reference-images score-1408-sgb2 --score-case notes-1408-tie --model 2 --timeout 720
ctest --test-dir build -R '^gameboy_sgb_portable_score_limits_' --output-on-failure
```

##### Extending the table up to the phrase-history boundary

Mesen 2.1.1 with the two caller-supplied original programs plays the
unchanged 1,409-event case in order. The new 1,536-event witness plays
1,530 key-ons and six continuations on each original program, from
fields 504–749 on SGB1 and 424–669 on SGB2. Its SHA-256 is
`8eebbea59122091d540da33c4bf1b782ca3308586b0a32d2dc481c892742941c`.
The original-program runs use isolated settings with zero-initialized RAM.
An initial Mesen launch on this host aborts before the guest starts.
Use the system `libstdc++.so.6` and an isolated bundle directory
as in the [Mesen reproduction](#installing-the-score-extension-at-boot).

The preceding SGB1 reaches 1,408 events and rejects both larger
cartridges before its first key-on. The replacement extends the packed
table down to `$5CF0`, immediately after the high-byte phrase history
ending at `$5CEF`. The table ends at `$5DAF` and covers 192 bytes,
or 1,536 events. Packed samples still begin at `$5DB0`.
The count, read budget and phrase history continue to bound the silent
validation pass. The 1,537-event control rejects before playback with
6,623 reads remaining. Both original programs play all 1,537 key-ons
in order. The remaining limit is therefore observable on this authored
input. Its SHA-256 is
`9a3e1de92fe840bd3fac8e49cbfd9321dc6ed991add24e91cfe57ff9734c3d6c`.
This bound follows the replacement's storage layout.

The 24 native observations pass across the four profiles, including
the 1,409-event case, the 1,536-event tie timing, the 1,537-event
rejection and the page-crossing loop. All six selected native contracts
and 15 suite-runner unit tests pass as well.
The host, serial, SPC700, IPL and host sound contracts pass ASan and
UBSan with `halt_on_error=1` and leak detection disabled.
All four profiles pass the complete 41,296-byte sample-span check in
GBB, including both endpoint loop addresses. All-open bsnes measures
the full 1,409- and 1,536-event PCM spans, keeps the rejected control
silent, and passes the full sample-span cartridge on all four profiles.
The four 180-field all-row cadence samples reproduce the prior counters
and coherent pictures. Mesen 2.1.1 with the open IPL replays all 15
timed DSP writes on each of the four profiles after restore. The two
new fixtures extend the full regional inventories to 431 files.
The previous inputs are byte-identical except for the two board
programs and their matching combined images. The regional manifest
SHA-256 values are
`8c2f04e0bbdd15be58fdb74bba8d55d420f34e014e55c7292c4fd1c7a470b124`
and `d09421db0581e604d3b1c682dd2ed55599ef9807f275fc0aef0ded6cd403cae1`
in NTSC and PAL order. Results are in
`build-sgb-portable/cooperative-promotion-v2/score-limit-1536/`.

An isolated NTSC SGB1 trial reuses the multitrack lookahead for nonempty
solo patterns and removes the event-table limit. It plays all 1,537
key-ons, but changes the timing of the existing 1,280-event witness.
Two ties after key-on 1,029 span 7,287 SPC clocks in the trial, below
the 7,350-clock lower bound. The page-crossing loop still emits 289 key-ons
in the observation window and cuts a tie short. The firmware retains
the qualified solo path. The exact trial patches and reports are in
`trial-shared-score-loop/` beside the score results.

```sh
root=build-sgb-portable/cooperative-promotion-v2/score-limit-1536
python3 -B scripts/probe_sgb_score_limits.py /path/to/gameboy_snes_65c816_apu_trace \
  "$root/pal" score-1536-sgb2.json --model sgb2 --case notes-1536-tie --verify
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen \
  /path/to/local/reference-images score-1536-reference --score-case notes-1536-tie --timeout 720
```

#### Reusing the finished IPL copier for 1,920 events

The score player now stores its first 192 tie-mask bytes at
`$5CF0–$5DAF` and the remaining 48 at `$4F50–$4F7F`. The latter
span holds the startup promotion and cleanup routines during IPL
handoff. The score starts after those routines finish. A later
handoff stops the player before uploading either routine again.
The installed phrase history, packed sample area and existing solo
playback path retain their allocations.

The original SGB1 and SGB2 both play 1,914 note starts and six tied
events in order on the authored 1,920-event input. The older portable
images reach their validation limit at 1,536. The updated images play
all 1,914 key-ons on both boards in NTSC and PAL. The test checks ties
on both sides of the spill area and at the final byte. The regression
trace filters to voice parameters and key-on/off writes before recording
so unrelated DSP writes cannot fill its bounded event buffer.

At this checkpoint, both original programs play all 1,921 notes in NTSC
Mesen 2.1.1 and all four replacement profiles reject the input before
the first note. Both fixtures are independently authored. Their SHA-256
values are
`8f9a7f071c8b458a162390473c06c9973943d593e098528efa54f3b2b4155c38`
and `a55fed9a2b3665bb144cebb76169ddb5804b22d907f4418ccbe5e2165c053642`.

All four six-case score contracts pass. The native first-play and
bound-sample checks pass, and the 41,296-byte authored sample-span
check still verifies both loop endpoints on all four profiles.
Six native host and CPU/APU contracts and 15 suite-runner unit tests
pass. Five host, IPL, SPC700, sound and serial contracts also pass with
ASan and UBSan, `halt_on_error=1` and leak detection disabled.
The all-open bsnes PCM checks cover the 1,920 score, 1,921 rejection
and maximum sample-span cases on all four profiles. Mesen 2.1.1 with
the open IPL replays all 15 timed DSP writes on each profile. The
retained-cache replay also reproduces the promotion status and DSP
writes on SGB2 in both regions. All four 180-field cadence samples
reproduce the previous full-pixel sequence after 250 settling fields.

The two new fixtures bring each regional inventory to 433 files.
The previous inputs are byte-identical except for the two program
images and their combined images. The regional manifest SHA-256 values are
`9e4ce1a9050ec47f87555164cbbbd52159ab9c5a3a5eaa548fc8ce0bd1348321`
and `a3bef2f0e2c214a1dc0dd5e7a3e7d81c4eed1e49a3442b4cfbe62aa8e313046a`
for NTSC and PAL. The exact reports are in
`build-sgb-portable/cooperative-promotion-v2/score-limit-1920/`.
The original 1,920-event reference reports and the isolated shared-loop
trial remain beside the preceding milestone's evidence.
The bsnes reports-only run on the `92141f32` manifest completed shards
1, 2 and 7 of the eight-shard regional selection. Each region passed
329 checks. A partial fourth shard recorded 44 more NTSC and 23 more
PAL passes before the run stopped for the voice-record corrections.
These are historical results for that exact build.

```sh
root=build-sgb-portable/cooperative-promotion-v2/score-limit-1920
python3 -B scripts/probe_sgb_score_limits.py /path/to/gameboy_snes_65c816_apu_trace \
  "$root/pal" score-1920-sgb2.json --model sgb2 --case notes-1920-tie --verify
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen \
  /path/to/local/reference-images score-1921-reference --score-case notes-1921-limit --timeout 720
```

##### Separating the tie writer from voice state

In `92141f32`, the tie writer began at SPC RAM `$04C0`, the first byte
of voice 4's pan record. Voice initialization clears that byte, and a
queued pan slide can update several of the following bytes. `38d7c718`
moves the writer to `$052A–$0535`, following the IPL descriptor and
retired-cache bounds. The build rejects executable bytes in the pan and
modulation record ranges. A regression checks both ranges in the assembled
payload and fails at `$0480–$04FF` on the preceding code.

A cartridge with a two-voice pan ramp, an uploaded looping sample and a
1,664-event solo tail produced the same 1,662 DSP key-ons in order before
and after the relocation on all four profiles. The sample and directory
entry also matched. DSP timestamps varied. This confirms compatibility
for the combined workload. The assembled payload and live voice reset
establish the overlap directly.

All nine native score, bound-sample and first-play contracts passed.
All 16 suite unit tests passed. All-open bsnes reproduced the four
prior 180-field cadence counts of 140, 153, 177 and 176 in NTSC SGB1,
NTSC SGB2, PAL SGB1 and PAL SGB2 order. The viewport remained coherent
at every sampled pixel. Mesen 2.1.1 with the open IPL reproduced all 15
timed DSP writes after restore on each profile. The regional manifest
SHA-256 values are
`ff7106d18af31dea02dde5656bf98ea41770aa12d6b0693e6040b847554ea979`
and `181ea06e9f87400096477298ad691018d2be7824387cf0180e10fdf4c7dc81df`.
Evidence is in `build-sgb-portable/cooperative-promotion-v2/tie-pan-isolation-v1/`.

```sh
python3 -B tests/sgb_portable_suite_tests.py VendorPlayerMemoryTests
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_(score_limits_(ntsc|pal)_sgb[12]|bound_samples_(ntsc|pal)_sgb[12]|first_play_ntsc_sgb1)$'
```

##### Independent modulation on all DSP voices

The SPC player indexed the pitch-envelope, vibrato-fade and queued mixer
settings at `$0580` with the same 16-byte voice stride used by the live
vibrato records at `$0540`. As a result, settings for voices 0–3 shared
addresses with vibrato records for voices 4–7. The envelope reset also
clears selected bytes between `$05C0` and `$05F4` in the old layout.

Pitch-envelope and vibrato-fade settings now occupy offsets 9–15 of the
pan records at `$0480–$04FF`. The queued tempo and song-gain parameters
use offsets 8–15 of the tremolo records at `$5C10–$5C8F`. The pitch
modulation records and the existing pan and tremolo fields retain their
addresses. The destination records remain outside the uploaded score,
catalog, echo and sample data.

The authored regression moves a peer track from DSP voice 1 to voice 4
while keeping the two tracks and score timing fixed. `38d7c718` played
only one of two note pairs with the envelope active on voice 0 and the
peer on voice 4. In the vibrato-fade case its first low-voice note reached
pitch 1094 instead of the isolated control's 1085. In the queued mixer
case it reduced the high peer's second vibrato excursion to 16 pitch
units instead of 30. The repaired player reproduces the control's note
sequence and pitch ranges with either peer assignment. On each
caller-owned original program, Mesen records both note pairs in all six
passages with the same pitches after moving the peer. The GBB regression
uses the authored cartridges and the replacement images alone. All-open
bsnes also plays the existing paired vibrato-fade cartridge on both
boards in NTSC and PAL. The four native modulation contracts and the
four echo filter contracts pass. The latter retain their prior
register-order checks. Both regional manifests contain the same 433
files as before. Only the two program images and their two matching
combined images change. The manifest SHA-256 values are
`1b931816211302bf4521a0cc387ec6f4a1770bf92299083d320d9753c44a2a03`
and `f2f600b6b28cab27a95e4241fab9f6ec143a6a271883647001f9dd14d1f1b00a`
in NTSC and PAL order.

Each extracted archive passes the ares v147 cold viewport, eight-button
input, save-state replay and clean quit checks with the open IPL. Mesen
2.1.1 with the open IPL replays all 15 timed DSP writes on each profile.
All four 180-field all-row bsnes cadence samples reproduce the preceding
counts and coherent images. The native audio tests use the same seven
image files per region. The complete matrix must be rerun for each
firmware manifest. Selected runs here qualify the changes directly.
GBB also passes the SGB1 disconnect control and SGB2 link replay in
both regions, with either console driving the clock and a viewport DMA
in progress in the overlap witness.
The longer, six-cartridge sanitizer run timed out during its fifth case.
It produced no sanitizer report before that timeout. A bounded rerun of
the previously failing voice-4 envelope confirmed both paired key-ons
under ASan and UBSan with `halt_on_error=1` and leak detection disabled.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_modulation_voices_(ntsc|pal)_sgb[12]$'
```

Observed key-ons, pitch ranges, cartridge hashes and comparison logs are
under `build-sgb-portable/cooperative-promotion-v2/vendor-modulation-isolation-v1/`.

##### Independent limits for notes and tie history

The earlier timed-event check rejected any score after 1,920 events,
matching the size of the solo tie mask. The bounded phrase history can
represent 4,095 events, and ordinary notes need no stored mask beyond
index `$077F`. The expanded player retains both existing mask spans and
the 8 KiB traversal bound. An ordinary event outside the mask span plays
with its normal gate. A tie can continue the last represented event.
A tie requiring a marker outside the mask still fails during the silent
validation pass. The concurrent scheduler continues to use its own
lookahead for ties.

The new SPC routines use `$05C0–$05F7`, below the solo modulation data.
That area became available after the preceding voice-state correction.
Earlier isolated trials placed code in active pan or modulation records
and failed after those records were initialized. Those trials were
discarded. A later trial packed the authored echo coefficient table to
make room and passed the score boundaries. The selected layout leaves
the echo table and its reads alone.

The before/after runs use identical authored cartridges. The preceding
build stops the 1,921-note control, final-mask tie case and 4,095-note
control at 1,920 during silent validation. They are part of the 437-file
regional suites, which contain four new fixtures. The last note of the
final-mask case releases 5,092 SPC clocks after key-on on the updated
NTSC SGB1 profile. Its observed period covers the next score event and
distinguishes a held gate from a lost key-on alone.

| Authored score | Required portable result |
| --- | --- |
| `notes-1920-tie` | 1,914 note starts and six timed ties |
| `notes-1921-limit` | 1,921 note starts in order, using the original control cartridge |
| `notes-1921-edge-tie` | 1,920 note starts with the final event continuing the last represented gate |
| `notes-1922-late-tie` | Zero note starts and parser status `E2` |
| `notes-4095` | All 4,095 note starts in order, across two contiguous uploads |
| `notes-4096-limit` | Zero note starts and parser status `E2` |

Those two limits followed that build's storage layout. A song with a late
solo tie could reach a limit even if the total event count fit. The controls
and exact before/after evidence are under
`build-sgb-portable/cooperative-promotion-v2/score-mask-overflow-v1/`.
In both caller-owned original programs, the authored final-mask score
plays all 1,920 expected pitches in Mesen. The portable contract checks
the same cartridge in each model and region. Both originals also play
the later tie control with 1,921 note starts. This difference remains
visible in the test results. The 4,095-note two-upload score plays all
4,095 notes in the expected pitch order on both original programs.
GBB reproduces the SGB2 link save and restore during viewport DMA with
either clock owner on these wider-score images in both regions.
All four native score-capacity contracts and all 20 bsnes checks for the
five added or changed boundary cases pass. Audible cases sustain the
expected duration, and the two rejected controls stay silent after the
boot sound. The four earlier score-limit contracts pass in a serial rerun
after three wall-clock timeouts during the concurrent qualification.
Mesen also replays all 15 timed DSP writes on each new profile, and the
four all-row bsnes cadence counts match the preceding images. The wider
regional manifest SHA-256 values are
`6883b03e5ffe77cab22f6c90ef7b7a787ac968e8e66457c740b81f7f6c2ad89c`
and `688431e6521aab7d9c4c0dbd450bdeb03d0f653ace7ba7e97792edd1a74aaf5c`
in NTSC and PAL order.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_score_(capacity|limits)_(ntsc|pal)_sgb[12]$'
```

##### Solo ties across the full event range

The solo player now keeps a 512-byte gate mask for its complete 12-bit
cursor. A shared SPC700 routine resolves the byte and bit for both reads
and writes. The two existing spans at `$5CF0–$5DAF` and `$4F50–$4F7F`
remain in use. The five added spans are `$5C90–$5C9F`,
`$0100–$017F`, `$4DB0–$4DFF`, `$4B80–$4B8F` and
`$4C10–$4C2F`. They avoid the live voice records, phrase history and
sample directory and descriptors. The portable loader remaps documented
sample data to `$5DB0` and above, and the stock stack setup starts at
`$01EF`. The lowest stack write in the four Mesen long-score captures is
`$01E4`. Score bytecode calls use bounded data records. The resolver
leaves the concurrent scheduler and the echo coefficient tables intact.

On the preceding build, both the 1,922-event late-tie score and the
4,095-event dense tie score reject at event 1,922 with status `E2`,
before key-on. On the new build the 1,922-event case plays 1,921
ordered notes and holds the last gate through its successor. The dense
fixture plays 4,036 notes and 59 ties. The native contract checks the
complete pitch sequence, each tie interval, the final key-off and the
exact populated bits across all seven RAM spans. It also checks
ordinary 4,095-event playback and that 4,096 events still reject before
audible playback. Both caller-owned original programs play all 4,036
expected pitches through Mesen in NTSC. These are black-box note
observations from the exact authored cartridge, SHA-256
`6059543c76f8fa62f4c1aac95a0f045d7c3e04b789ed59234839b9e9ce11e807`.

The four board/region profiles pass 16 selected GBB contracts for score
capacity, earlier limits, modulation isolation and echo filter order.
The targeted NTSC SGB1 late-tie trace also passes ASan and UBSan with
`halt_on_error=1` and leak detection disabled. All eight bsnes PCM checks
for the two newly accepted scores pass. Mesen 2.1.1 with the open IPL
plays the dense passage in both regions on both boards and replays the
separate DSP save-state witness on each profile. The exact archives pass
ares v147 cold boot, eight buttons, framebuffer replay and clean quit.
All 180 samples in each of the four all-row bsnes cadence runs match the
preceding counter sequences. Commercial playback timing and the 4,095
event, 80-pattern and 8 KiB traversal bounds remain as documented.

The 438-file full-suite manifest SHA-256 values are
`593f9e71d8ad76fa41582248a37e4eff5d8017fbffbb41e45921a18e83911037`
and `b064e3ff7b4a562623e8d557bc877a0e4c12242e83fc591c77fa7347114a0297`
in NTSC and PAL order. Before/after traces, test logs and the scratch
packed and sparse comparison manifests are in
`build-sgb-portable/cooperative-promotion-v2/late-tie-ram-map-v1/`.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_(score_(capacity|limits)_(ntsc|pal)_sgb[12]|modulation_voices_(ntsc|pal)_sgb[12]|echo_order_(ntsc|pal)_sgb[12]_filter)$'
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  /path/to/portable-suite sgb2 /path/to/new-report --uploaded-music notes-4095-tie
```

##### Longer phrase lists and late loop targets

The preceding firmware ends silent validation when it reaches phrase
81. Both original programs, run separately in NTSC in Mesen 2.1.1,
play all 81, 112, 128 and 129 authored notes from the corresponding
one-note patterns. The original programs also play all 4,096 notes
of the existing two-upload control. These observations measure DSP
key-on count and pitch order from independently authored scores.

The new portable validator records the address, repeat countdown and
two-byte solo gate cursor for each of 128 visited phrases. The source
score remains intact during validation, so the recorded phrase supplies
its channel-table pointer when a counted branch needs the overlap
check. The index of the last phrase with a timed event establishes loop
progress. A loop targeting a later untimed phrase still rejects.
The gate table remains 512 bytes. The first phrase-capacity layout
overlapped the eighth voice's gain record at `$4F00–$4F09`.
The corrected table starts its first span at `$4F10` and uses another
sixteen bytes below the stack. The stack starts at `$01EF`, with
80 bytes reserved through `$01A0`. The updated dense tie fixture checks
both sides of the moved spans. A memory-map contract checks all eight
gain records and the echo, phase, sample and stack ranges.

| Authored score | Previous GBB count | New GBB count on all four profiles | Mesen with either original program |
| --- | ---: | ---: | ---: |
| `patterns-81` | 0 | 81 | 81 |
| `patterns-112` | 0 | 112 | 112 |
| `patterns-128` | 0 by the phrase guard | 128 | 128 |
| `patterns-129-limit` | 0 by the phrase guard | 0, status `E2` at phrase 129 | 129 |
| `notes-4096-limit` | 0 | 0, status `E2` after 4,095 timed events | 4,096 |

The two matched before/after phrase cartridges have SHA-256 values
`1f4f6189f4e0edc34e4a6583bbb96e89afd7b875470b23ff58f66c727536dc55`
and `a2af229a921b64ffafc075169cd3f1c4e6de2a2be6bcfca08b2adf432a0d635a`
for 81 and 112 patterns. The 4,096-note control is
`81991de8bf564dbf3c5f754228dc961aa5b5ea04988f1ec63f910141bd5387f4`.
A separate loop fixture plays 111 opening notes and then repeats the
112th phrase. The GBB traces verify the pitch order and held gate on
every observed loop for each board and region. bsnes verifies the PCM
duration of the three newly accepted lists and silence on the rejected
129-phrase case across all four profiles. The 128-phrase and
4,095-event limits therefore remain compatibility gaps.

GBB's first counted-repeat run stopped at the newly used SPC700
`SBC A,[dp]+Y` instruction. Commit `03a583c2` adds it to the independent
emulator core and tests subtraction with borrow, pointer wrapping in
direct page one, target address wrapping and the idle before the final
data read. The fixture fails on the previous GBB core and passes on the
updated core. [SPC700 instruction and bus timing](https://www.crazysmart.net.au/kindred/files/spc700_inst_op.pdf#page=3).

The corrected 443-file full-suite manifest SHA-256 values are
`036c40be303d11c152b857cb0dc8a45fa248a374a9907095515999f297cd88a3`
and `f3e845c020de3b2073f11f26a58a2c2407573fcdd4168a2e2defdc6f3e7d601c`
in NTSC and PAL order. The traces and original-program reports are
under `cooperative-promotion-v2/phrase-capacity-v1/`,
`cooperative-promotion-v2/phrase-gain-isolation-v1/` and
`cooperative-promotion-v2/score-limit-reference-v2/`.
The pinned `a97a9620` build passes all 896 cases in each region across
eight shards using the all-open bsnes core with SHA-256
`6e86b4720be03777b1959ebdc88a32742a82eefd56063f9e80e7995712d5d483`.
All seven tested emulator images match the corresponding archive in
each region. The tested full-suite manifests hash to
`60f16648281baccdbc119547f4d0bc75e86475f530c622d8e900935b2aadc84a`
and `4baf18a7b9148d704958d3817a7487ea9f1a53c796ea1821efb746212c13ec2b`
in NTSC and PAL order. The verified combined reports are in
`phrase-gain-isolation-v1/qualification/{ntsc,pal}-merged.json`.
Its predecessor retains completed cases and
the reason the mixed-inventory run was stopped in
`late-tie-ram-map-v1/qualification/superseded.json`.

The later terminal-loop and 8,200-note aggregate CTest run exceeded
its wall-clock limits while other emulator qualification was active.
The incomplete run and 52 completed individual observations are in
`phrase-long-terminal-loop-v3/ctest-duration.log` and
`phrase-long-terminal-loop-v3/ctest-timeout-observations/`.
Three profiles completed the subsequent separated wide-branch group.
PAL SGB2 reached its last case before timing out. Its seven completed
observations and run log are in `phrase-long-counted-v2/`.
These aggregate runs span more than one development image.
Use the per-image manifests and independent observations for exact
milestone results.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py ./phrase-check --region ntsc
python3 -B scripts/probe_sgb_score_limits.py "$trace" ./phrase-check phrase-loop.json \
  --model sgb2 --case patterns-late-loop --verify
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/reference-images \
  ./original-129 --score-case patterns-129-limit
```

##### Long linear scores and the read budget

Commit `8ebdb3da` removes the independent 4,095-event limit. The
16-bit event counter advances on each timed event, and the 8,192 checked
reads bound parsing in both passes. The cartridge upload and 128-phrase
limits still apply. The 512-byte solo gate map still covers 4,096 event
positions. A later event can play without a mask entry, and the first tie
after the map can hold the preceding mapped event. A tie that needs a
flag beyond the map rejects during silent validation.

| Authored fixture | GBB on each board and region | Mesen with either original program, NTSC |
| --- | --- | --- |
| `notes-4096-limit` | 4,096 ordered key-ons | 4,096 ordered key-ons |
| `notes-7800` | 7,800 ordered key-ons | 7,800 ordered key-ons |
| `notes-4097-edge-tie` | 4,096 ordered key-ons and a held final gate | 4,096 ordered key-ons |
| `notes-4098-late-tie` | Status `E2` at event 4,098 before key-on | 4,097 ordered key-ons |
| `notes-8200-read-limit` | Status `E2` at 8,153 timed events, zero reads left, no key-on | Both boards play all 8,200 key-ons in order |

The older program rejects the identical 4,096- and 7,800-note
cartridges at event 4,095. The 7,800-note cartridge SHA-256 is
`f245ebe2ea4561125ee3cb7d7105595fa2b375df22899a774e5d45f34f0bfdbd`.
The rejection witness repeats a 2,050-note body four times. Its selection,
phrase, eight channel pointers, setup, call and first three returns
consume the 39 reads outside the counted notes. Both original programs
also play the separately authored 4,800- and 6,200-note passages.

All four native wide-score contracts pass, and the all-open bsnes
checks confirm the complete PCM duration or rejection on all 20 test
runs. The counted-repeat checks on the preceding phrase-capacity build
pass 30/30 in each region with the SPC700 indirect SBC implementation.
The SPC700 contract also passes ASan and UBSan with `halt_on_error=1`
and leak detection disabled.

The 447-file suite manifests have SHA-256 values
`1eceed5c99d3ddc358378710688242430ce591fed9ccbbe1f6e6d4e1a30fe739`
and `3ddc56bd8efa200b19095c615db298c4c9c67130ce9e1499e9420174180e3513`
in NTSC and PAL order. Results and previous failures are in
`build-sgb-portable/cooperative-promotion-v2/wide-linear-score-v1/`
and `score-limit-reference-v3/` beside it.

At a 650-field settle, the exact `8ebdb3da` images produced 148 and
156 distinct updates in NTSC and 177 on each board in PAL, over 179
sample intervals. The all-open bsnes checker verified every pixel in
all 180 sampled frames per profile. Reports are in `wide-linear-score-v1/cadence/`.

An isolated NTSC SGB1 experiment looked ahead from solo events beyond
the retained map. The original 4,098-event cartridge that rejects on
`8ebdb3da` reaches status `00` with 4,097 correctly ordered key-ons in
two layouts. In both, the final key-off followed the last key-on by
2,926 SPC clocks. That result falls outside the 4,900–5,800-clock
window for the different 4,097-event fixture, whose note starts at a
different tempo accumulator phase. The original-program note observer
records SNES fields and gives no independent sub-field release bound
for this late tie.

The first layout uses live sample-directory space. The second keeps
the directory intact and uses room taken from the phrase histories.
It therefore cannot preserve the 128-phrase contract. Neither layout
entered production. The latter patch, manifests and raw observations
are in `full-late-ties-trial/`. A production implementation needs
disjoint storage and validation of its simulated command, call and
return paths. An alternative is to retain a rolling gate map and rebuild
its next segment from a saved parser cursor without running live score
controls early.

A follow-up uses an authored finite call beyond the map, including a tie
on entry, a repeat, and two ties across the return. The fixture also puts
slide and modulation commands between timed events. Its SHA-256 is
`224b7bdaae2f515caffb38f3d18e8f0ab5908616b9777aa5b5081dd84a324b5d`.
The directory-preserving NTSC SGB1 experiment produces all 4,101 ordered
key-ons, and Mesen runs with each original program produce the same count
and pitch order. The patch and trace are in
`late-tie-loop-lookahead-v2/` beside the previous experiment. The trial
still borrows space from the phrase histories.

A separate table-free trial removes the saved solo cursor per phrase.
It scans the already-validated successor stream from the current cursor
without publishing controls or consuming the live read budget. Its three
128-byte phrase histories occupy `$5B20–$5C9F`, and eight sixteen-byte
modulation records occupy `$5CA0–$5D1F`. The uploaded sample directory
and packed samples retain their existing ranges. The executable extension
ends before `$5B20`. The trial retains exactly these allocations in NTSC
and PAL.

GBB's NTSC SGB1 and PAL SGB2 traces verify all 4,101 call-fixture key-ons,
all 128 notes in the phrase-capacity fixture, continued playback with a
held gate in the late phrase loop, and all pitches and gate intervals in
the dense 4,095-event score. Both profiles pass the native paired
modulation checks. The all-open bsnes runs cover both regions and boards
across six checks for ties, phrase capacity, paired tremolo, the finite
call and rejection at the read limit. Further startup, dense-score and
cross-emulator timing checks remain necessary before using this design
for the standard archives. The patch and results are in
`streamed-solo-gates-v1/` beside the earlier trials.

##### Streamed solo gates

The replacement validates the complete score before starting playback.
During solo playback it uses a private copy of the input cursor, remaining
read budget and active call to find the next timed event. The lookahead
skips already validated controls and follows finite calls and returns.
Only the live parser applies those controls. A note or tie holds its gate
when another tie follows in the same track. A rest or the end of the
phrase ends that hold. The lookahead cannot spend the live budget or
follow an unchecked pointer outside the score.

The extension in `3a8d9bae` occupies `$5000–$5AF0`. The three phrase histories begin
at `$5B20` and are followed by the eight independent voice records.
The build checks both the extension boundary and the resident sample
directory. The previous map's 512 scattered bytes are available for
other score state.

Both NTSC boards reproduce 4,101 ordered key-ons in the finite-call
witness. Both also play the 4,098-event late-tie score, which the prior
firmware rejected silently. On that input the last note stays keyed for
3,025 SPC clocks on both boards. The 4,097-event control retains its
separate final gate of 4,985 clocks. The native checker checks successive
pitch, interval and early key-off behavior. The 30-case NTSC branch and
repeat trial passed before integration. The independent all-open bsnes
check measures the complete audible span and silence at the read limit.
All 24 native observations and 20 all-open bsnes checks pass across
the two boards and two regions.
The exact manifests, reports and reproduction logs are under
`cooperative-promotion-v2/streamed-solo-gates-qualified/`.

After 650 settling fields, all 180 sampled frames have 18 coherent
rows on each profile. NTSC distinct updates change from 148/156 to
147/157 and PAL changes from 177/177 to 176/176, in board order.
The three one-update losses are retained in the comparison reports.
The four boot and restore reports identify the exact matching images.

##### 255 phrase entries

Both privately supplied original programs play all 255 entries in the
authored extended list. The streamed-gate checkpoint rejects the same
cartridge at entry 129 with 4,092 reads remaining. A separate 256-entry
control also plays all 256 entries on both original boards in Mesen.
The longer table supports 255 entries in the replacement and rejects
the 256th before playing a note. The validation counter stays one-based
and explicitly rejects overflow. The next limit is observable and
distinct from exhaustion of the read budget.

The phrase-address planes occupy `$5B20–$5D1D`. Three smaller spans
hold the shared repeat countdown without touching live score, directory,
samples or voice state. One span reuses a helper that finishes before
the player starts. The eight voice records now start at `$5D20`, below
sample storage at `$5DB0`. The earlier 129-entry fixture keeps the same
cartridge bytes and now plays to completion.

The authored late loop starts after 254 ordinary phrases. The witness
checks the pitches and that the loop holds through a tie without an
extra key-on. The 255-entry and 256-entry cartridges have SHA-256 values
`722b131aeac3a8970a4ffdd4806e7c9167eab190136be6a145a83641139e6837`
and `40103c41b7ade6c408e8718aab663e196542178a980b9d08fc5e25363a3403e6`.
The loop cartridge is
`d233c78ece0f91e10857eaaddf00ab85dc2617488dd1fa1723a7394176bf9e34`.
The exact pre-change report, isolated trial and independent original
observations are in `cooperative-promotion-v2/phrase-255-witness-v1/`.
The integrated builds and observations are in `phrase-255-qualified/`.
All 12 native cases pass across the two boards and two regions.
The four ares profiles reproduce the viewport after restore and pass
all eight input checks. The four Mesen profiles restore the viewport
and reproduce the timed DSP writes. The exact images also pass the
GBB SGB2 cable exchange and mid-byte replay with either clock owner in
both regions. Mesen and ares use the open IPL in these observations.
All eight GBB modulation and bound-sample contracts pass across the
four profiles. The 451-file manifest hashes are
`0d46c7bd2d99163efff73d128197cdbe3342a17a1fd92d35fcaa939f3beb7ed2`
and `841b641ef7c049869705ed6d2f2a21a8f845accac57c24d1141c04d342937ae3`
for NTSC and PAL respectively.
The initial 430-field bsnes capture ended too close to the last note
to verify the existing 12,000-stereo-frame quiet tail. At 600 fields it
passes the same quiet-tail and full-duration checks.

##### Read-budget reference

Mesen 2.1.1 observes all 8,200 ordered key-ons on both privately
supplied original programs for `notes-8200-read-limit`. This is the
same authored cartridge the replacement rejects with no key-on when
it reaches the checked-read limit. Its SHA-256 is
`35422b0151bdc681cbb8aecc82c8dcfbfa49f75652fe37aa3eefa89160f9a7c9`.
The field-level observer runs to field 2,200 with up to 8,300 key-ons.
Its temporary launch uses zero-filled power-on RAM. The exact observer
patch, private program hashes and measured event lists are under
`cooperative-promotion-v2/score-reading-reference-v1/`.

The subsequent player permits 16,384 checked reads per traversal.
It uses the same bound on entry and after a validated loop. The score
RAM extent and pointer checks are unchanged. GBB's NTSC SGB1 trace
on the original 8,200-note witness has all 8,200 voice-2 key-ons in
order. The largest pitch difference is five DSP units against either
local original program. The former 8,192-read build rejects it at
event 8,153 before any key-on.

The new rejection witness takes eight passes through the same note body
and has SHA-256
`6187ebeab39f7d15ea45dec8c9be6b427a0789556d0c66d29bfdbe86023aa885`.
The 16,384-read build reaches status `E2` with 16,341 timed events
and no key-ons. The other 43 reads come from selection, the phrase
pointer, the channel table, setup, the call and seven returns. The first
trial stopped its observer while validation still had 2,639 reads left.
The longer observation reaches the original rejection assertion. The
first accepted-score checker also expected a continuous pitch sequence
across the call boundary. Its corrected expectation restarts the pitch
sequence each time, as the cartridge and both original traces show.
All eight GBB observations and eight all-open bsnes PCM checks pass
across both models and regions. The 452-file NTSC and PAL full suite
manifest hashes are
`a277a6bb3a44a0d37c6d9735509f6a87a0a23a991d4a4c21776822f2e49f995e`
and `5b1a37dd7929654e79e7fd7649b555bee6e67bfd521c30f4ca480c781ef2d371`.
Reports are in `cooperative-promotion-v2/read-budget-16k-qualified/`.

The next phrase witness contains 384 ordinary entries. Both local
original programs play all 384 pitches in order in Mesen. The authored
cartridge hash is
`226fea39d795a267505df71438a562fc8926598a7c08a6f59a6fbb3a69fdd5df`.
Both originals also play all 512 notes in a second authored cartridge
with SHA-256
`d181a5693276121bc47dc1e4ff70f10e08ced998750c654a0d35042c00c6d186`.
These observations establish a larger target than the replacement's
one-byte history index. The observer and its reports are under
`cooperative-promotion-v2/phrase-long-reference-v1/`.

##### Longer linear phrase lists

The portable player now counts phrase entries in 16 bits. Once the
count exceeds 255, it leaves the compact branch history untouched.
Long linear lists and timed root loops can continue until they reach
the read bound. The first 16-bit build still required a complete history
for counted branches and non-root loop targets beyond 255 visited entries.
Both paths keep their existing rule for a leading tie after the first
phrase, including when the low byte of the count wraps to zero.

The first wider-counter trial played all 384 notes on NTSC SGB1 and
SGB2. The 512-phrase case reached phrase 512 with 511 timed events
and no reads left. Both originals play that complete list. The accepted
512-entry score consumes 16,388 checked reads, including its initial
and terminal words. The revised 16,640-read bound is the next page
boundary above that workload. It leaves 252 reads at completion.
All four board and region traces contain all 512 key-ons with exactly
the same pitches as the two black-box references. The earlier
observations and rejected assembly layouts remain under
`cooperative-promotion-v2/phrase-long-linear-trial/`. The revised builds
and traces are under `phrase-long-linear-v2/`.
The new eight-pass rejection cartridge reaches `E2` with 16,597 timed
events and zero reads left, before any key-on. Its SHA-256 is
`17230b713976aed4fdce54c98180b92e8af17fa534f251414878edf56a245b2a`.
All 12 native cases pass, covering the 512-phrase list, the existing
255th-phrase loop and the new read-bound rejection on each profile.
All eight all-open bsnes PCM checks pass for the 512-phrase and
read-bound cases, including the complete audio span or silence after
the startup chime as appropriate.

The preceding `c1bdd7ec` images also pass 12 bounded commercial
startup and input checks in all-open bsnes. Donkey Kong rev. 1.1,
Mario's Picross and Kirby's Dream Land 2 each show changing pixels
and audible playback on both boards and in both regions. These runs
observe gameplay progress and final audio energy. The reports retain
input sequences, viewport hashes and audio peaks under
`cooperative-promotion-v2/phrase-255-qualified/commercial-*.json`.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_wide_score_(ntsc|pal)_sgb[12]$'
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_phrase_capacity_(ntsc|pal)_sgb[12]$'
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  /path/to/portable-suite sgb1 /path/to/new-report --uploaded-music notes-7800
```

##### Terminal loops after a long linear prefix

When validation reaches a terminal branch after more than 255 phrase
entries, it can establish a non-root target without storing every phrase
address. If the traversal took no counted branch, every aligned word
from the phrase root up to the terminal command has already been checked
as a pattern pointer. The player remembers the end address of the last
pattern with a timed event. It accepts a target between the root and
that address, on the same word alignment as the root. This permits
silent patterns after the last timed pattern and still rejects a loop
containing only that silent tail. Counted paths retain the existing
255-entry history requirement. Both paths renew the playback budget
only after validation accepts the loop.

With `f4c6ef91`, both 384-entry loop cartridges reach parser status `E2`
without a key-on. The malformed controls point mid-word or at two
patterns with no channel pointers. The replacement rejects both at
phrase 384 before key-on, with a nonzero read budget. Its valid fixtures
check each pitch and more than one traversal, including the gate held
across the tie. The first long-loop trial stopped in the middle of the
second NTSC traversal. Adding two guest-field wait segments to the test
cartridge allows both iterations to be observed before its stop request.
The original shorter input and its reference report are preserved under
`cooperative-promotion-v2/phrase-long-branch-reference-v1/`.

The two original programs play 433 and 436 ordered key-ons for the
late-loop cartridge and 426 and 428 for the rest-only suffix cartridge
in Mesen 2.1.1. An earlier experimental suffix used zero channel
pointers in both trailing patterns. Both references stop after the
first traversal of that form, with 383 key-ons. The replacement
continues that loop. The exact input hash and both observations remain
in `phrase-long-terminal-loop-v3/`. The qualified suffix uses explicit
rests and keeps the original tie-length and hold checks. Handling of
empty channel tables was isolated in the shorter cartridges below.

The 459-file full NTSC and PAL suite manifests hash to
`42f414c180b4c311300f00bd4f6600a8f54f492b3d8caf7743f1221102f99594`
and `1840cdba92c15613c011f896d9125b30a215c3bcc49b0eeabf6f3394d3447859`.
Only the suffix fixture differs between this suite and the trial with
empty channel tables. All 24 selected native cases pass, covering the
four new fixtures, the 255th-phrase loop and the 512-phrase linear
control on each board and region. All 16 all-open bsnes runs for the
four new fixtures pass. The positive cases sustain playback through
the loop and both rejection cases stay silent after the startup sound.
After 650 settling fields, the full-pixel all-row
bsnes checks each show 180 coherent images. Distinct updates are
146/156 in NTSC and 175/173 in PAL, in board order. Raw observations
are under `cooperative-promotion-v2/phrase-long-terminal-loop-v3/`
and `phrase-long-terminal-loop-v4/`.

| Authored cartridge | SHA-256 |
| --- | --- |
| `patterns-384-late-loop` | `8d3af491a3fa5b4081276c13e80ee9d2b2402978701c63e305e873f30a623f25` |
| `patterns-384-suffix-loop` | `478c37957723498179c34dcefd850ba6b4716fd212496b6e10f220877311bcc1` |
| `patterns-384-odd-loop` | `71d5397a79e550469852c75e38c726279e961b1902c52872c849deac3505b5ba` |
| `patterns-384-empty-loop` | `a1763693bdf68d1159308af82faefb7fc47eddb543ad88599b611cf959b9d71f` |

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_wide_phrase_branches_(ntsc|pal)_sgb[12]$'
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  late-loop-reference --score-case patterns-384-late-loop
```

##### A counted repeat late in a linear phrase list

Both locally supplied original programs play an authored finite repeat
with the first counted command after phrase 320. They produce 325
key-ons, ending with pitches `1348,1800` three times followed by `1908`.
The preceding firmware reaches phrase 320 and status `E2` with 6,394
reads remaining and no key-ons. The original observation and failing
portable trace use cartridge SHA-256
`9bb52284feb440295435850dd51d21876ad7a70b42650b8c9833bb490803d0d0`.
The reports are in `cooperative-promotion-v2/phrase-long-counted-reference-v1/`.

At the first counted command beyond the retained history, validation
can admit a backward target in a linear prefix using the same address,
alignment and timed-event bounds as the wide terminal branch. The
player retains the current repeat command address. Subsequent taken
jumps through that command keep the existing countdown and traversal
budget. The compact history continues to cover short forward jumps,
overlap checks and shared countdown cycles. A different late counted
command still needs wider history. The odd-address control moves the
same target by one byte and must remain silent with `E2` and a nonzero
read budget. Its cartridge SHA-256 is
`8cb7ba5380fdc4c19b517b2de4e4ab41af2eb6dffe0c2103fe2f2a6ea0b3f897`.

All eight native note-order and rejection checks pass. The positive
case finishes after all 325 key-ons with 6,224 reads left. Both authored
cartridges also pass the eight all-open bsnes sound checks. The exact
NTSC and PAL full suite manifest hashes are
`5af5cdf52597dd6d3aba6441ee88492357f34455129da4bfed6e4951a23746e6`
and `15b7b9495b834bcb4fbcaafc52d8153b02ac01e2d9672f1c94513d5e03569004`.
Results are in `cooperative-promotion-v2/phrase-long-counted-v2/`.
The first of eight broader all-open bsnes shards completes with 117
passes in NTSC and 116 passes in PAL. The PAL SGB1 effect sweep hits its
600-second case limit and passes on a separate rerun with the same core
and images. The original shard report and rerun remain separate.
CTest runs the late branches separately from the original phrase
capacity cases. Both groups retain their pitch, gate and rejection
checks. The aggregate wide-score run on the preceding terminal-loop
images hit the wall-clock bound under concurrent qualification. The
individual phrase and audio reports distinguish completed observations
from timeouts.

```sh
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  late-counted-reference --score-case patterns-320-counted
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite late-counted.json --model sgb1 --case patterns-320-counted --verify
```

##### A pattern with no active channels

Both locally supplied original programs treat a table of eight zero
channel pointers as the end of the current song in the authored
reproduction. This differs from a populated pattern that contains an
explicit rest. The previous replacement stepped over the empty table
and continued the following patterns. A second SOUND request still
works on both original boards, which distinguishes this behavior from
a stopped SPC processor or failed score transport.

| Empty table location | Key-ons from the first request | Key-ons from the second request |
| --- | ---: | ---: |
| None | 3 | 1 |
| First pattern | 0 | 1 |
| After the first pattern | 1 | 1 |
| After all three patterns | 3 | 1 |

The first portable fix ended the current song at this table during
playback. Its silent pass still checked later words, including their
termination and read bounds. The old empty-loop control guarded the
resulting distinction between validation and playback.
The trial that placed the relocated solo loader inside the live mix
records was rejected after the emulator executed a changed operand.
The final loader uses a gap below the solo modulation records. The
builder now also checks that the live mix slide records contain no code.

Both original boards produce all four sequences in the table. The
patched player matches all 16 native note traces across both boards
and regions. On that build, the four empty-loop controls still report
`E2` before issuing any key-on. Eight all-open bsnes PCM checks
independently verify one audible passage with an empty first pattern
and two with an empty middle pattern.
The same program images pass open-IPL startup, input and save replay
in ares v147 and Mesen 2.1.1 on all four profiles.

The original and previous replacement reports are under
`cooperative-promotion-v2/empty-channel-table-reference-v1/`. The regional
manifests and reports are under `empty-channel-table-v3/`. Manifest
SHA-256 values are
`3e8699de455930e130ed819f239c81e1fceb245753890b87d232e1671b5cd6b7`
for NTSC and
`e955f431120fda2b04ad178b1a822eae0e48609b20bd1cc82e93294e4daf0237`
for PAL.

```sh
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  empty-table-reference --score-case empty-channels-middle
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure -j2 \
  -R '^gameboy_sgb_portable_empty_channels_(ntsc|pal)_sgb[12]$'
```

##### End validation at the empty channel table

The second witness leaves an unsupported instrument assignment in a
track after the empty table. Both local originals ignore it and still
honor the second SOUND request. With the table at the start, there is
one key-on from the second request. With the table after the first
pattern, the two distinct notes come from the first and second requests
respectively. The preceding portable SGB1 trace omits the first note of
the second case and records parser status `E2`. The updated driver
returns from both passes at the empty table. The other song and reachable
events still run through silent validation.

The previous `patterns-384-empty-loop` cartridge is unchanged. Its
branch falls after an empty table and is unreachable. The reachable
zero-time-loop guard now uses a populated table with a setup-only
track, so the player reaches the branch and still detects a loop
with no timed event. The historical odd-target cartridge has the same
empty tables, so its branch is unreachable too. The new odd-target
control keeps that pointer misalignment and uses the populated,
setup-only suffix to make the branch reachable. The old cartridges
and their rejection evidence stay intact. The four-profile before and
after comparisons use identical bytes for each historical fixture.
Both original programs and all four updated native profiles play the
same 383-note sequence before the empty table. The new reachable
zero-time loop still returns `E2` at phrase 384 without a key-on
on all four profiles. The 12 short native witnesses agree with the
reference on unreachable assignments. The reachable bad assignment
still rejects its song before any notes and leaves the independent
second song available.
All 16 all-open bsnes sound checks also pass, covering the short
continuation and reachable-error cases and both long controls in both
regions. Ares v147 and Mesen 2.1.1 pass cold boot, input and save replay
with the open IPL on both boards and in both regions.

| Authored cartridge | SHA-256 |
| --- | --- |
| Empty head, unreachable assignment | `67a2405574d814a355b7c0d25176b4c68f1e7610ab98232cde0dae7c0105380a` |
| Empty middle, unreachable assignment | `391316ad32b7b59969d249d16577f0cd6c768d514fc5d129a459eb7a41d8c777` |
| No empty table, reachable assignment | `6b2b66f8597d2ee147f2ec10a7c9933c1c62aad85196a2e3bd96364e181129bc` |
| Reachable zero-time loop | `6d8d51eae176643472649b85481a16dd42e2d98ede88a7b30db5b105a2b360bb` |
| Reachable odd target | `7ffddf8a42fa7dd91f93fd8708b5e9b2621b001e0ae39f0d40c87ba28108d454` |

Reference and previous-build reports are in
`cooperative-promotion-v2/empty-channel-unreachable-tail-v1/`.
Updated suite manifests and results are in
`cooperative-promotion-v2/empty-channel-unreachable-final-v1/`.
The manifest hashes are
`9ded8117926a05c5552348b6a54178af23338d123305874b8d17e5d92e580bf1`
for NTSC and
`747632c3fd14f7a98abccb76b66970eb86bce8ec82e4d2f4e8c6f75c60ba6d69`
for PAL.
The `empty-channel-unreachable-final-v2/` suite adds the reachable
odd-target fixture while keeping all seven emulator images byte-identical.
Its NTSC and PAL full suite manifest hashes are
`1dfc1f2cb2191dc9266013068e4c109256ab66752afb2b1221b65443df169d69`
and `ac65202641c54586a2f80caf90bbf05550d341f8816ef45ccdb7cbfa4dff2dc2`.
All eight native rechecks pass. The four original odd-loop cartridge
runs play 383 notes in order, within five pitch units of both original
programs. The four reachable odd-target controls report `E2` at
phrase 384 before any key-on.

```sh
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  empty-tail-reference --score-case empty-channels-middle-unreachable
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite empty-tail.json --model sgb1 --case empty-channels-middle-unreachable --verify
```

##### Sequential counted repeats after a long prefix

The authored `patterns-322-counted-twice` cartridge plays 318
opening notes, two separately counted two-pattern repeats, then a
final note. Both locally supplied original programs play all 329
notes in order with the identical cartridge bytes. The earlier portable
program rejects the second branch at pattern 326 during its silent
pass. Its output contains no key-ons.

The current player distinguishes entering a new repeat from taking
another pass on an active repeat. A new late branch can target the
linear suffix after the previous branch's operands. The silent pass
checks the target alignment and bounds. An active branch must return
through its recorded command site. The same saved site now marks the
lower bound for the next new repeat. The checked read limit is
unchanged. A late branch that crosses into a previously repeated
segment is still rejected.

The positive cartridge hashes to
`7aa85efe2f6c6d0b84cfac31297e9b5bce5f8084b842dcceaaea6002e6a285a7`.
The cross-segment control hashes to
`b67015ba9e331caf70c44973e68ab4f14b5fdf8e341dc45536ee6d71392e2717`.
The matched original and failing native reports are in
`cooperative-promotion-v2/phrase-multiple-counted-witness-v1/`.
Updated native and independent results use
`cooperative-promotion-v2/phrase-multiple-counted-final-v1/`.
The full suite manifest hashes are
`defd4068d1db505d53460ee3ee25400cc420a36c875e1be422f154b826f551c5`
for NTSC and
`2db49eb0fad28551744075cea5f17e4a6de9059f8b0bcf62fe4b6e9ebd36b9f6`
for PAL.
All four exact-image native traces play the full 329-note sequence
within five DSP pitch units of their reference. The cross-segment
control reaches `E2` at pattern 326 with no key-ons on every
profile. All-open bsnes also passes the eight corresponding playback
and silence checks. Open-IPL ares v147 and Mesen 2.1.1 pass boot,
input and replay for both boards in both regions.

The four complete 180-field all-row samples from these images are
pixel coherent in all-open bsnes. At a 650-field settle they show
149 and 160 complete NTSC updates and 175 and 175 PAL updates,
in SGB1 and SGB2 order. The per-field counter series are in
`phrase-multiple-counted-final-v1/cadence-*/report.json`.

```sh
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  sequential-counted-reference --score-case patterns-322-counted-twice
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite sequential-counted.json --model sgb1 --case patterns-322-counted-twice --verify
```

##### Terminal loops after a counted repeat

The authored `patterns-322-counted-then-loop` cartridge replaces the
second counted repeat with a terminal loop over two distinct pitches.
A later SOUND request stops the score. Both original programs play
the opening 318 notes, the six notes of the first counted group and
the repeated pair. The fixed cartridge input gives 781 key-ons in
Mesen on SGB1 and 802 on SGB2 through the end of the observation.
The previous portable validator reports `E2` at pattern 326 with
no key-ons on the identical SGB1 witness.

The terminal target now uses the same lower bound as the next finite
repeat. It must start in the linear suffix after the previous branch's
operands and reach a timed event before returning to the terminal
branch. A terminal branch starting inside a previously repeated
segment is rejected in those images. The existing loop budget renewal applies
only after validation succeeds.

Across NTSC SGB1, NTSC SGB2, PAL SGB1 and PAL SGB2 the native
observation contains 685, 704, 692 and 704 correctly ordered key-ons,
respectively. The available original key-ons match that prefix within
five DSP pitch units. The observation bounds and stop phase differ
between the two emulators. All four negative controls reject at
pattern 326. All-open bsnes also observes sustained playback followed
by silence after the explicit stop on all four profiles, with no
score output on the four rejection controls.
Both boards in both regions also pass boot, input and save replay
with the open IPL in ares v147 and Mesen 2.1.1.
The separate Mesen counted-loop replay requests a save when the live
SPC repeat counter is set to two. The actual snapshot occurs at the
next SNES instruction boundary. Depending on the profile, that can
fall just after the first key-on of the repeat. The verifier checks the
remaining repeat notes and at least two terminal pairs, then compares
every DSP register write and timestamp against the restored execution.
All four profiles pass. NTSC SGB1 and SGB2 each reproduce 312 writes.
PAL SGB1 and SGB2 reproduce 377 and 366 writes, respectively.
Results are in `phrase-counted-then-terminal-final-v1/mesen-counted-v4-*/`.
CTest runs the terminal-only and counted-branch contracts separately
after the combined PAL SGB2 contract reached its wall-clock bound.
Both groups retain all earlier cases, including the rejection checks.

The reference and prior reports are in
`cooperative-promotion-v2/phrase-counted-then-terminal-witness-v1/`.
Updated results are in `phrase-counted-then-terminal-final-v1/`.
The full suite manifest hashes are
`2f2cb57751fd804b0e9c6011b446fe4c0adbe801898273178ebd9596f9110cc0`
for NTSC and
`e768773263a715f704249f2487825ce980184b1540bf36776fa795e4173acf51`
for PAL.
The positive cartridge hashes to
`93a420e41eb04c53f38c0c6ca17dc3a95828d5a8eb4da9c928325c7625178c8f`.
The cross-segment control hashes to
`04b72622c082696551d883983d466d94ab5f273b0916ac7330b2b10a5505cf52`.

```sh
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  counted-terminal-reference --score-case patterns-322-counted-then-loop
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite counted-terminal.json --model sgb1 --case patterns-322-counted-then-loop --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb1 counted-terminal-replay --open-ipl --counted-loop-replay
```

##### Terminal loops that include a counted repeat

The `patterns-322-counted-then-cross-loop` witness returns to the
entry of the preceding counted repeat. Both caller-owned programs
play 318 opening notes, then repeat the eight-note sequence
`1348 1800 1348 1800 1348 1800 1908 2020` until the authored stop.
The original-board Mesen runs record 781 and 802 key-ons at their
observation bounds. The cartridge SHA-256 is
`04b72622c082696551d883983d466d94ab5f273b0916ac7330b2b10a5505cf52`.
The original reports are in `cross-segment-repeat-reference-v1/`
under `build-sgb-portable/cooperative-promotion-v2/`.

The silent pass now retains the counted command's target as well as
its return cursor. A terminal branch can target that verified entry
or the following linear suffix. Alignment and timed-progress checks
apply in both cases. Each live traversal that returns to the repeat
initializes its countdown again. A new odd terminal target ends
validation at phrase 326 with status `E2` and no key-ons.
Its cartridge SHA-256 is
`29347444b93271b6391d03e1571a584c53ea1c0b28658bc074b7c6d5c54f3756`.

In NTSC SGB1, NTSC SGB2, PAL SGB1 and PAL SGB2 order, the native
observations have 685, 704, 692 and 704 key-ons. Each observed pitch
is within five DSP pitch units of the corresponding original-board
event. The four Mesen 2.1.1 open-IPL save-state captures restore and
replay 312, 312, 377 and 366 timed DSP writes exactly. The replay
witness requires the saved finite tail and at least one full new
counted group before the next terminal pair. All 24 focused native
checks pass. Open-IPL bsnes v115 passes four sustained playback
checks and four odd-target silence checks. Open-IPL ares v147 passes
boot, all eight Game Boy buttons and viewport save replay on all four
profiles. The full suite manifest
hashes are `1741fa0438f0ea3712fc0a1aa9bea743c8345e68c77d58e61e6a15a074e33a3e`
for NTSC and `ffc53d31fb31980a78cd347598e9aac5ad1d54c9f580bc5b4bb76631559e44f2`
for PAL. Results are in
`cooperative-promotion-v2/cross-terminal-repeat-v1/`.

A second *counted* branch targeting the preceding repeat follows a
different sequence. Both original boards play the authored
`patterns-322-counted-cross-segment` cartridge with a repeating
four-note sequence after the initial finite repeat. With one count
left at the second command, the trip back reaches the first command
with that same count. The first command consumes it and falls
through. Both reference runs confirm the predicted pitches for the
entire observation, 1,454 and 1,537 key-ons respectively. The prior
portable validator returned `E2` at phrase 326. The original observation
and the retained before-and-after traces use the same cartridge SHA-256,
`b67015ba9e331caf70c44973e68ab4f14b5fdf8e341dc45536ee6d71392e2717`.

The wide validator admits this crossing when the second command loads
one and the target equals the verified entry of the preceding repeat.
The existing target-alignment and timed-progress bounds still apply.
The first repeat consumes the remaining count and falls through.
The next visit to the second command begins with an inactive countdown,
so reaching that same immutable command closes the cycle. The live
player renews the read and event budgets there and retains the wide
phrase count. Larger crossing counts can take the earlier jump with a
live countdown and remain outside this qualification.

The four native observations contain 1,432, 1,454, 1,452 and 1,453
key-ons, in NTSC SGB1, NTSC SGB2, PAL SGB1 and PAL SGB2 order. The
corresponding original-program events agree in order within five DSP
pitch units. Each trace remains in the wide path at its observation
bound. The Mesen open-IPL checkpoints replay 312, 311, 377 and 366
timed DSP writes exactly. The count-two guard returns `E2` at
phrase 326 with no key-ons in all four profiles. Its cartridge hashes
to `20ca442beb32327dea88b383cd148ae183e5eb06eb8b8a794af40f7cf43f6d76`.
Both original board programs play that same cartridge. They repeat
`1348 1800 1348 1800 1908 2020` after the initial finite repeat,
for 1,454 and 1,537 observed key-ons. The original reports are in
`cross-counted-repeat-v3/count-two-original/`. This established the
gap in the first shared-countdown build.
All-open bsnes v115 keeps the count-one score audible through the
900-field observation and reproduces the count-two rejection's silence
on all four profiles. The 36 native cases cover the positive repeat
and terminal paths, sequential and ordinary counted repeats, and the
odd, untimed and larger-crossing guards. Open-IPL ares v147 passes
boot, all eight Game Boy buttons and viewport replay on the four
final profiles. The existing GBB local
original-firmware vendor timing contract also passes after building
its timeline probe.
The native and Mesen reports are in `cross-counted-repeat-v2/`
under `build-sgb-portable/cooperative-promotion-v2/`. The suite
with the additional count-two fixture is in `cross-counted-repeat-v3/`.
The seven emulator images per region match between the directories.
The final suite manifest hashes are
`9e1dc5df9e70c4ab94c057e4ddd7cbe85627690d58c7a7a9eca33635e2345ada`
for NTSC and `0034554584487bd551c2b734bf66919d4cdb7ac215e63a0c5c20660b8eaff955`
for PAL.

##### Counted crossings that take the earlier jump

The next build admits the count-two case from above. The active
command keeps its cursor and target while the earlier command uses
the same countdown. An earlier taken jump may reuse the verified
target. The validator rejects a different target and requires the
crossed command to precede the current owner. On return to the
original command with the countdown exhausted, reloading the same
immutable command closes the cycle. The wide budget renews at that
boundary in live playback.

The native observations contain 1,429, 1,455, 1,451 and 1,454
key-ons, in NTSC SGB1, NTSC SGB2, PAL SGB1 and PAL SGB2 order. On
the identical count-two cartridge those are matching prefixes of
the two original-board observations within five DSP pitch units.
Mesen's open-IPL snapshots replay 312, 311, 376 and 376 timed DSP
writes exactly on the same profiles. The offset control changes the
second target to the next phrase inside the earlier repeat. The
validator reports `E2` at phrase 326 on all four profiles.
Open-IPL bsnes v115 observes count-two playback through the end
of the 900-field test and silence on the offset control on every
profile. All 24 focused native cases pass. Open-IPL ares v147
passes boot, controller input and viewport replay on all four
profiles. The 180-field bsnes viewport checks decode all 18 rows
coherently in every sample. They see 149 and 160 distinct updates in
NTSC and 175 on both PAL profiles after 650 settling fields.
The offset cartridge SHA-256 is
`0934f0c5a05351adb645ff7b9f10a61754d5372e0c7be58510f12ebdec9fb055`.
Both original board programs play that exact cartridge. The
five-note cycle starts with the offset note `1800`, then follows the
earlier branch to `1348 1800` and falls through to `1908 2020`.
The original observations contain 1,454 and 1,537 key-ons through
their respective bounds. See `offset-original/report.json` in the
directory below.
Reports and full inventories are in
`build-sgb-portable/cooperative-promotion-v2/cross-counted-repeat-expanded-v1/`.
The manifest hashes are
`858fdbed74cfde23fbba68d4811ec00f688295642ccd45b5bea7ec3549c39c91`
for NTSC and `02356ecb1ec31fac19a56b27bd4a5ab04b7fa951c65b37a730e2317cec5f1093`
for PAL.

##### Counted crossings with an interior target

The offset score now plays on both boards in NTSC and PAL. A late
counted command may target an aligned phrase within the validated
interval of the immediately preceding repeat. The validator retains
the predecessor's command address. If that command later takes a
jump with the shared countdown active, it uses its own immutable
target without replacing the new owner. The prior command word and
its operand are outside the admitted interval. Terminal branches
keep their existing entry rules.

| Profile | Previous key-ons | Updated key-ons | Original board key-ons |
| --- | ---: | ---: | ---: |
| NTSC SGB1 | 0 | 1,430 | 1,454 |
| NTSC SGB2 | 0 | 1,452 | 1,537 |
| PAL SGB1 | 0 | 1,453 | 1,454 |
| PAL SGB2 | 0 | 1,453 | 1,537 |

These are bounded observations of the same authored cartridge, SHA-256
`0934f0c5a05351adb645ff7b9f10a61754d5372e0c7be58510f12ebdec9fb055`.
Each updated sequence matches the corresponding original prefix within
five DSP pitch units. The original columns refer to the two measured
original boards. They do not measure a native PAL original. The three
new controls jump to the predecessor's command, its operand, or just
before its recorded interval. All reject with status `E2` at phrase 326
before playback. The all-open bsnes PCM checks observe playback through
the 900-field bound on all four profiles and silence after the startup
chime on all 12 new controls. The 23 focused CTest contracts and 19
portable-suite unit tests pass. Open-IPL Mesen replays 312, 312, 376 and
376 timed DSP writes, respectively. All four ares profiles boot, forward
all eight controls and replay the viewport with the open IPL.
The full-pixel bsnes check verifies all 180 sampled frames per profile.
It observes 146 and 159 distinct updates in NTSC and 176 and 178 in PAL
after 650 settling fields. NTSC throughput remains below the original
programs' matched observations.

Exact images and case reports are in
`build-sgb-portable/cooperative-promotion-v2/cross-counted-repeat-offset-v1/`.
The regional full-suite manifest hashes are
`ce36ffc0875ce672c3871d12acb4b204a20518c8b9fc535f09b31cfe6c9779d4`
and `0fd739ec75932a1424ecff1b3a55fcfd9526335a8b6decb04898355570b4dc7f`
in NTSC/PAL order. The direct original comparison is in
`offset-original-comparison.json`. The two original observations are
retained at the previously documented path.

```sh
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite offset-repeat.json --model sgb1 --case patterns-322-counted-cross-offset --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb1 offset-repeat-replay --open-ipl --counted-loop-replay shared-countdown-offset
```

##### Terminal loops with an interior target

The terminal variant also works from an aligned interior phrase of
the preceding counted repeat. On every return it plays the offset
note, runs the earlier repeat twice more, and plays the two-note
suffix. The terminal branch starts with an inactive countdown.
The branch uses the same range and timed-progress checks as the
other late branches.

The exact cartridge SHA-256 is
`a911a9b7cd0efd88e734f47444c301df79c202331cd9ccbaa63000f20ba32fcc`.
The previous validator rejects it at phrase 326 with `E2` and no
key-ons. The two original boards play 781 and 802 key-ons in Mesen.
The updated native runs play prefixes of 685, 704, 692 and 704 in
NTSC SGB1, NTSC SGB2, PAL SGB1 and PAL SGB2 order. The pitches match
within five DSP units. The two original reference runs use NTSC.
All eight bsnes PCM checks pass, covering the explicit stop for this
score and silence after the chime for the odd-target control. Open-IPL
Mesen replays 312, 312, 377 and 366 timed DSP writes. All four ares
profiles boot with the open IPL, route input and replay the viewport.
The focused CPU, audio and IPL CTest selection passes 21/21, and the
portable-suite unit tests pass 19/19.

Reference, baseline and updated observations are in
`build-sgb-portable/cooperative-promotion-v2/cross-terminal-offset-v1/`.
See `terminal-offset-comparison.json` for the cross-check with the
originals. The regional manifest SHA-256 values are
`6cbc9b5fab938d2fd47f0bd9d1dcc622f2eb1b6df20004f05dbd3b5436959372`
for NTSC and `d26f2dd2da9fa2df8f8f58e388c0779586ff6ccc47ad9e645863a79bbfcbc971`
for PAL.

```sh
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite terminal-offset.json --model sgb2 --case patterns-322-counted-then-offset-loop --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb2 terminal-offset-replay --open-ipl --counted-loop-replay cross-segment-offset
```

##### Repeat history between score selections

One authored upload contains two selectable scores. The first finishes a
329-note passage with two finite repeats. The second selects a different
phrase root and targets a position before its first admitted repeat. In
`e071d5a9` all four profiles retain the first score's predecessor cursor
`$2DA4` and older interval `$2D9C–$2DA0` while validating the second
score. Both implementations play the first passage and reject the second
before it can key on. This witness demonstrates stale validator state.

The `6d80f8f3` portable player seeds both predecessor cursors and the bounds of
the empty older interval with the current phrase root on entry to each
pass. A command end lies strictly after that root. An interval whose
start and end are both the root admits no targets. The two-pass player
therefore begins validation and playback with the same empty history.

`patterns-326-counted-history-reset` has SHA-256
`3e826a2d7b9cd45cad47129a6a3e0e827d1144acdf89c6e1f4d12eee440f523f`.
Across both boards and regions the native probe observes all 329 key-ons
in order, a clean history rooted at `$2E84`, and status `E2` at phrase
330 of the second selection. The prior images fail the history check in
all four profiles. The three-command positive case still matches its
previous note order on each profile. The complete cartridge hashes match
between the older and newer suites except for the addition of this new
witness.

All four bsnes PCM checks hear the first selection and observe silence
through the second. The three-command score continues through its bounded
PCM capture, and Mesen with the open IPL replays 311, 312, 367 and 377
timed DSP writes from an active repeat. bsnes and ares v147 boot the
replacement and forward all eight controls on each profile. Ares also
reproduces the saved viewport and input sequence. The complete 180-field
scanout checks have coherent rows on all four profiles. They show 144 and
159 distinct NTSC updates and 176 and 177 PAL updates out of 179 intervals
after 650 settling fields, in SGB1/SGB2 order. NTSC throughput remains
below the separately measured original 179/178 updates. Mesen with the
open IPL gives 126 and 132 complete NTSC updates in the same 180-field
window length after its 650-field settle, also with every row coherent.
The cadence comparison keeps the two emulator timelines separate.

Twelve local commercial smoke runs cover Donkey Kong rev. 1.1,
Kirby's Dream Land 2 and Mole Mania with the same cartridge hashes
and input schedule as the terminal-repeat checkpoint. Every run shows
gameplay progression, four to seven distinct viewports and audible
output in the final interval. Five individual picture checkpoints differ
from that older build, so this is a functionality check with timed inputs.
Only hashes and scalar results are retained under `commercial-smoke/`.

The two completed earlier `2645ad80` matrices each pass 948/948 in the
all-open Libretro core with SHA-256
`65ce563f6f16a6e72f0c6b8ddf58b7e0be1e65656a392b956f55aa8072bde345`.
Those merged results qualify their own NTSC and PAL inputs. They are
under `cooperative-promotion-v2/phrase-counted-then-terminal-final-v1/qualification/`.
The new manifests hash to
`2aa6545464d71b36a2462f4a8eaa5890c65cde3165e9f7af20dc1b39446adacf`
and `886e2e350ab58e06a7ce1e34c1ab989db2fe0733d1edc8a7a22c8f441daf6e2c`.
Inputs and reports are under `cooperative-promotion-v2/repeat-history-v1/`,
including `before-v4-*` and `after-v4-*` with the exact native comparison.
The focused CPU, SPC700, IPL and score-decoder selection passes 20/20.
The portable suite's Python tests pass 19/19. The counted-branch CTest
selection passes 16/16 after splitting finite, crossing, terminal and
selection scenarios into separately scheduled tests with the existing
per-test wall limit. See `ctest-wide-counted.log` for the individual times.

```sh
python3 -B scripts/build_sgb_portable.py /path/to/portable-suite --region pal
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite repeat-history.json --model sgb2 --case patterns-326-counted-history-reset --verify
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  /path/to/portable-suite repeat-history-pcm --uploaded-music patterns-326-counted-history-reset
ctest --test-dir build --output-on-failure -R '^gameboy_sgb_portable_wide_counted_branches_'
```

##### Four-command counted-repeat witness

The authored witness has three disjoint finite repeats followed by a
fourth counted command that targets the second note of the first repeat.
All four commands use the same countdown. The test cartridge SHA-256 is
`57995713668491d8c8d139f6ce4bce6a3713dd28ba3592e3010c452b302db032`.
The original SGB1 and SGB2 programs in NTSC Mesen 2.1.1 produce
1,454 and 1,537 matching key-ons respectively. The comparison checks
voice, pitch order, and at least two passes through the 15-event cycle.
The host plays only the authored score.

The standard `c815ab1c` NTSC firmware produces zero key-ons on both
boards in the GBB trace. Its silent validation pass ends with status
`E2` after 334 patterns. The fourth command ends at `$2DBC` and
reloads the count to three with target `$2D9E`. That target is valid
for the earliest repeat, whose cursor is outside the two-predecessor
history. The saved table experiment exceeded the `$5B20` executable
boundary by 146 bytes. A separate NTSC trial relocated the validation
planes and voice records to run the same implementation. GBB initially
stopped at `$5B66` on SPC700 opcode `3E`. Commit `793f0f54` implements
that direct-page X comparison and verifies both pages, flags, and its
three-cycle duration. [SPC700 instruction reference](https://snes.nesdev.org/wiki/SPC-700_instruction_set).
The rebuilt SPC700 contract and the targeted ASan/UBSan run pass.
The sanitizer run instruments the SPC700 CPU and test sources with
leak detection enabled.

With that opcode implemented, the trial plays 763 and 774 voice-2
key-ons in the expected order and reports no parse error. The two
highest pitches differ by six and eight DSP units from the reference,
outside the witness's five-unit pitch window. The relocation also reduces
available sample space from `$A150` to `$A0B0`, losing 160 bytes from a
previously qualified upload. The trial stays outside the distributed
firmware. A production fix needs a smaller traversal or a checked
allocation that preserves the existing phrase, voice, echo and sample
limits.

The authored cartridge, input hashes, bounded original observations,
GBB rejection reports, both experimental patches and trial images are in
`build-sgb-portable/cooperative-promotion-v2/cross-four-predecessor-v1/`.
The probe generates the identical cartridge and checks either the Mesen
DSP callback CSV or a native JSON result.

The standard build now retains three predecessors. Each six-byte record
holds the end of the command, the target, and the start of the command.
Wide validation reuses the first 18 bytes of the narrow countdown plane
at `$4F10`. Once validation switches to wide pointers, that plane is
available for the rest of the pass. The record count resets for each
new validation or playback pass. Validation walks the intervals from
newest to oldest and requires each interval to end before the next
begins. A target must be an aligned phrase word within an admitted
interval and strictly before its command. Predecessors share the active
command's countdown, and recurrence of the current wide command
renews the traversal budget. The executable reuses the diagnostic
volume routine's address range, which the portable mixer had already
stopped calling. The executable ends at `$5B0A` within the existing
`$5B20` boundary. The echo, phrase and voice storage addresses and the
`$A150`-byte packed sample capacity are preserved. Both diagnostic
audio payload variants reproduce byte for byte.

The two high pitches also diverged with an authored linear score,
independently of the repeat. Its SHA-256 is
`6454051748e00b65b27630f8ddec0e873dd1f78c0661d3ba671caec999aab544`.
The two notes select the built-in instrument scale. The standard
portable scale now uses the two observed pitches at indices 38 and 39.

| Linear score runs | Voice 2 DSP pitches |
| --- | --- |
| Original SGB1 and SGB2 in NTSC Mesen 2.1.1 | 2404, 2548 |
| Previous GBB replacement, NTSC SGB1 and SGB2 | 2398, 2540 |
| Current GBB replacement, NTSC and PAL, SGB1 and SGB2 | 2404, 2548 |

| Exact regional build | Matching voice-2 key-ons in GBB | Identical timed DSP writes after Mesen save/load |
| --- | ---: | ---: |
| NTSC SGB1 | 1424 | 847 |
| NTSC SGB2 | 1447 | 857 |
| PAL SGB1 | 1446 | 1026 |
| PAL SGB2 | 1447 | 1027 |

The GBB runs use a 20-million-instruction bound. The Mesen runs save
with the fourth command's countdown at three and compare every timed
DSP write over 64 fields after restoring the state, including two
complete note cycles. An aligned target into the oldest repeat's
operand is rejected at pattern 334 with status `E2`, a remaining read
budget and zero key-ons. The previous three-command and score-selection
history witnesses also pass across all four profiles. The native
full-capacity echo test checks all `$A150` sample bytes and the expected
six notes on every profile. All four bsnes full-capacity PCM checks
pass. Both the positive and malformed cartridges also pass their bsnes
PCM checks across all four profiles. The malformed cartridge SHA-256 is
`a32daa977bbb6205d51761c7a4873434302dc8ceaa4f5932453a4eb44a8a11d5`.
Both cartridges are in the standard 980-case qualification inventory
for each region. The portable suite's Python tests pass 23/23.

The exact suites and reports are under
`build-sgb-portable/cooperative-promotion-v2/cross-four-fit-v1/`.
The NTSC and PAL full-suite manifests hash to
`ea7dc6418805d8f59da44eb37a61e9ccea1d01a3ed7141ab431d95179eb9d10c`
and `44ccafc381667b1a08ee6622e1f71d77344f7ec42318a5892cf5d1401eb563bb`.

All 16 additional native rejection runs pass across the four profiles,
covering earlier command words, operands, targets before the admitted
interval and odd terminal targets. The GBB host reproduces both SGB2
serial clock directions after restore, including during live viewport
DMA, and checks the disconnected SGB1 line in both regions.
The same bsnes core preserves the default border and all 18 coherent
viewport rows at every sample. After 650 settling fields it shows
147/161 distinct NTSC updates and 176/174 PAL updates out of 179
intervals in SGB1/SGB2 order. The earlier viewport-patch archives give
146/163 and 176/177 in the corresponding samples. These runs leave
sustained NTSC viewport delivery open.

The original Mesen 2.1.1 samples with the open IPL and zero RAM
allowed the test runner to skip rendering. Those samples reported
89–90 updates and cannot establish firmware throughput. With rendered
frame skipping disabled, the same counted-repeat builds give 146/154
distinct updates after 250 settling fields and 144/156 after 650,
with all 18 rows and the default border coherent. The all-row checker
now sets `--snes.disableFrameSkipping=true` and records that setting
in its report. See `ntsc-viewport-v1/no-skip-*/report.json` under
`build-sgb-portable/cooperative-promotion-v2/`.

The 13 selected native CPU, DSP, APU and IPL contracts and all 16
native counted-branch CTests pass. Twelve
commercial functionality runs use the same local Donkey Kong rev. 1.1,
Kirby's Dream Land 2 and Mole Mania cartridge hashes and input steps as
the terminal-repeat checkpoint. Every run shows four to seven distinct
viewports and audible output in the final interval. Seventy-four of
84 individual picture checkpoints have the same hashes as that earlier
build. These are bounded gameplay and audio observations with timed
inputs. Only hashes and scalar results remain in `commercial-smoke/`.

```sh
python3 -B scripts/probe_sgb_four_counted_repeats.py --build four-repeat.gb
python3 -B scripts/probe_sgb_four_counted_repeats.py --verify reference-sgb1.csv
python3 -B scripts/probe_sgb_four_counted_repeats.py --build pitch-control.gb --pitch-control
python3 -B scripts/probe_sgb_four_counted_repeats.py --verify pitch-control.csv --pitch-control
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite four-repeat.json --model sgb1 --case patterns-326-counted-cross-four --verify
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite four-operand.json --model sgb1 --case patterns-326-counted-cross-four-operand --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb1 four-repeat-replay --open-ipl --zero-ram --counted-loop-replay shared-countdown-four
```

##### Crossing the full counted-repeat history

An extension of the authored repeat test crosses four prior intervals.
The preceding firmware ends its silent validation pass after 339
patterns with status `E2`. It has evicted the oldest interval. The
same cartridge plays in both caller-owned original programs in
NTSC Mesen 2.1.1. A second authored cartridge crosses all 18 prior
intervals that fit in the reserved SPC RAM span at `$4F10–$4F7F`.
It also plays in the two originals. Both cartridges use the same
independently authored notes and instrument settings as the
four-command witness.

The portable player now uses the full space for 18 six-byte records.
The backwards copy's largest index remains below `$80`. A new record
evicts the oldest one only when the history is full. A target must
still be an aligned phrase word within an admitted interval and before
its command. This change uses the same executable size, SPC RAM layout
and `$A150` sample capacity. It retains the reset between score passes.

| Authored cartridge | SHA-256 |
| --- | --- |
| Five counted commands | `d3e8d05b65aa33a55910d72c84c797e98c7d1546f5c6e125663f27c858fbb215` |
| Full-history crossing | `c0275b9d5c03de6e8b76de236894d75b9c314972a2fff7f3c206008e056227af` |
| Full-history target in a command operand | `a51c9d9b0939b477eeb6a24137f3079052c496d4848887a7aaa7734133e08db2` |

| Full-history crossing | NTSC SGB1 | NTSC SGB2 | PAL SGB1 | PAL SGB2 |
| --- | ---: | ---: | ---: | ---: |
| `20e7b453` key-ons | 0 | 0 | 0 | 0 |
| Updated key-ons with verified pitch order | 1,471 | 1,464 | 1,412 | 1,412 |
| Identical timed DSP writes after Mesen restore | 2,261 | 2,251 | 2,717 | 2,717 |

The original NTSC runs verify 1,454 and 1,537 key-ons in board order.
Mesen's replay saves on the last note before the branch with all 18
records populated and the previous countdown exhausted. A counter-write
observer missed that boundary in two profiles. The final observer uses
the measured note and current parser state, then compares every timed
DSP write across two complete repeat cycles. The malformed operand
target remains silent with status `E2` after pattern 394 on all profiles.
All eight Libretro cases pass, as do the twelve native finite-repeat,
selection and full sample capacity contracts. The eight cadence series
match the solo-startup milestone. The full regional inventories include
both new cartridges and contain 984 Libretro cases each.

```sh
root=build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1
trace=build/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py "$root/repro-pal" --region pal
for case in patterns-356-counted-cross-full patterns-356-counted-cross-full-operand; do
  python3 -B scripts/probe_sgb_score_limits.py "$trace" "$root/repro-pal" \
    "$root/$case.json" --model sgb2 --case "$case" --verify
done
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen "$root/repro-pal" \
  sgb2 "$root/repro-replay" --open-ipl --zero-ram --counted-loop-replay full-history
```

The original, before/after, negative-control and replay reports are in
`full-reference/` and `full-results/` under the same root. Targets
beyond the retained history or outside the validated interval ordering
remain outside this qualification.

The 22 pinned solo timing checks still pass on the same images. GBB
repeats serial save replay with either clock owner, idle SGB1 and the
live viewport DMA checkpoint on both regions. The 12 local commercial
smoke runs for Kirby's Dream Land 2, Mole Mania and Mario's Picross
show four to seven different viewports and an audible last interval.
Their PCM peaks range from 9,146 to 19,055. The `title-smoke/` reports
retain only the hashes and scalar results of those short sequences.
The four full-history GBB runs pass on a fresh GCC 15.2.0 build with
ASan and UBSan, `halt_on_error=1` and leak detection disabled. The
initial sanitizer binary predated SPC700 opcode `$3E` support. Its
early termination is retained separately from the fresh runs.

For the original-program observation, use the same caller-owned firmware
setup and `check_sgb_late_voice_mesen.lua` callback as the long score
comparison, with `GBB_SGB_MAX_KEYONS=2048` and
`GBB_SGB_LAST_FIELD=1900`. Use NTSC and request zero-filled SNES and Game
Boy RAM. The CSV captures only voice and pitch writes from this fixture.
The original rejected and relocated replacement runs used `gameboy_snes_65c816_apu_trace` with
`--sync-gb-sgb1` or `--sync-gb-sgb2`, the matching replacement bootstrap
and IPL, the ordinary native input, DMA and clock flags from
`probe_sgb_score_limits.py` and a 12-million-instruction bound.

##### Retaining 28 counted intervals

The next authored cartridge reaches back across 28 preceding counted
intervals. Both locally supplied original programs play it in pitch
order in NTSC Mesen 2.1.1, with 1,454 and 1,537 key-ons in their
bounded runs. The 18-record firmware stops with status `E2` at
pattern 372 and 4,502 checked reads left. Its saved predecessor
records no longer include the target interval.

The portable player now retains 28 four-byte records in the same
112 bytes of SPC RAM. Each history record keeps the target and the
address immediately following the command. The command always
contains two words, so the lookup derives its start by subtracting
four. A branch into the command's operand remains invalid. The
live repeat cursor, checked-read bound, sample allocation and
score selection reset use the existing behavior.

| Authored cartridge | SHA-256 |
| --- | --- |
| Crossing all 28 intervals | `df4f37a31052a718029651a38b178b7cfb2f9bde2be168e8e4639ad87826e42d` |
| Target inside the oldest command | `441caf8fcfcd92ca71bc0d9aa99ec37c80fc9eca826d41b62ed0c5854048cd94` |

| GBB result | NTSC SGB1 | NTSC SGB2 | PAL SGB1 | PAL SGB2 |
| --- | ---: | ---: | ---: | ---: |
| Prior firmware key-ons | 0 | 0 | 0 | 0 |
| Compact history, verified pitch order | 1,463 | 1,456 | 1,405 | 1,403 |
| Operand control key-ons | 0 | 0 | 0 | 0 |

The earlier 18-interval witness and two-selection reset pass on
all four profiles. Eight independent bsnes runs verify sustained
sound in the new valid case and silence in the malformed control.
Mesen replays 3,096 and 3,095 timed DSP writes in NTSC and 3,730
on each PAL board. The one-shot SNES save callback is armed from the
SNES frame event after the SPC note marker. It exercises the retained
history before or immediately after the crossing and verifies two
more complete cycles. The earlier SPC-only callback could miss the
save boundary on NTSC SGB1 even though the score was playing.

All eight bsnes viewport runs retain the same full-pixel counters
and border checks as the velocity milestone. Four ASan/UBSan score
runs reproduce the native DSP events and parser status exactly.
The two sanitized live-DMA link checks also pass with either clock
owner. Both sanitizers used `halt_on_error=1` with leak detection disabled.
The 22 pinned solo timing checks remain green.

The longer 27-predecessor exploratory cartridge reached the
independent 16,640-read bound after compact history admitted the
branch. The originals play that case. See the [bounded read renewal](#read-renewal-for-a-crossed-counted-repeat).

```sh
trace=build/gameboy_snes_65c816_apu_trace
for region in ntsc pal; do
  python3 -B scripts/build_sgb_portable.py "suite-$region" --region "$region"
  for model in sgb1 sgb2; do
    for case in patterns-314-counted-cross-compact patterns-314-counted-cross-compact-operand; do
      python3 -B scripts/probe_sgb_score_limits.py "$trace" "suite-$region" \
        "$region-$model-$case.json" --model "$model" --case "$case" --verify
    done
  done
done
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen suite-pal \
  sgb2 compact-replay --open-ipl --zero-ram --counted-loop-replay compact-history
```

The reports, complete build manifests and earlier negative trials are
under `build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/compact-history-v1/`.

##### Read renewal for a crossed counted repeat

The longer cartridge with 27 predecessor intervals uses a 318-note
introduction. In `0d06e637` it reaches the backward branch and then
exhausts the 16,640-read budget at pattern 509, before the next
encounter with the outer counted command. The new
`patterns-374-counted-cross-budget` fixture is byte-identical to that
exploratory cartridge. It hashes to
`1a17ce2ba9daee2b69da7b6acf5696e823d860322aea195285e6165a8b421452`.
Both original NTSC programs produce the expected sequence on the
same authored cartridge. The reduced comparisons keep only pitch,
voice, timing and input hashes.

The player can renew the checked-read allowance once per score pass
when the shared countdown takes a branch at a retained predecessor
command. The existing target and cursor checks apply before that
renewal. The additional read allowance leaves timed events, the active
command, the predecessor history and the finite countdown intact.
The normal per-cycle renewal still requires the existing loop boundary.
Linear scores and ordinary finite repeats keep their original bound.

| Result | NTSC SGB1 | NTSC SGB2 | PAL SGB1 | PAL SGB2 |
| --- | ---: | ---: | ---: | ---: |
| `0d06e637` key-ons | 0 | 0 | 0 | 0 |
| Renewed traversal, verified key-ons | 1,446 | 1,438 | 1,386 | 1,386 |
| Identical timed DSP writes after restore | 3,106 | 3,103 | 3,729 | 3,729 |

The 16,656-event linear control still ends in `E2` at 16,597
timed events and exactly zero checked reads left. Both the compact
history control and its malformed operand case retain their assertions.
All eight related bsnes cases pass. The native tests and two new
hosted checks keep the valid traversal and over-limit control adjacent.
The eight GCC 15.2 ASan/UBSan runs reproduce the unsanitized DSP
events and final parser state exactly, using `halt_on_error=1` and
leak detection disabled. The initial four-way run hit the wall-clock
limit. The completed rerun used two trace workers and kept every
emulated instruction bound and assertion. All 16 hosted native
repeat observations also match the local results exactly.

```sh
trace=build/gameboy_snes_65c816_apu_trace
for case in patterns-374-counted-cross-budget notes-16656-read-limit; do
  python3 -B scripts/probe_sgb_score_limits.py "$trace" suite-pal \
    "$case.json" --model sgb2 --case "$case" --verify
done
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen suite-pal \
  budget-replay --open-ipl --zero-ram --counted-loop-replay cross-read-budget
```

The before/after, legacy rejection and replay observations are under
`compact-history-v1/` and its `cross-read-budget-v1/` subdirectory.
Unobserved longer traversals and additional branch orderings remain
outside this result.

##### Reusing the wide phrase address plane

The authored `patterns-322-counted-cross-extended` score returns to
the second note of the oldest of 32 preceding counted intervals.
Both caller-owned NTSC programs complete the expected pitch sequence
in Mesen 2.1.1. They record 1,454 and 1,537 key-ons over the fixed
observation window. The preceding replacement rejects at pattern 388
with 3,958 reads left and emits no score notes. The target's interval
has fallen out of its 28-entry history. The valid cartridge's SHA-256
is `2dbcc620cfd04af223bca3bc0a06abe19d80b2575f9e8c66399def57db4536e9`.
The companion points at the older command's operand and hashes to
`193553f0e95388b447e4eb026b1f0b291892db02cd681474420717e5b4aa50a7`.

After the 256th pattern, the wide validator no longer reads its
narrow phrase address plane. Commit `c2d8a039` keeps up to 63 repeat
records in that plane at `$5B20–$5C1B`. Its backward copy uses an
unsigned byte count so index 128 copies correctly. The live pass
starts with an empty history and uses the same storage. A narrow
live loop can reset the wide pattern count after validation. The
live loop uses its validated cursor and countdown at that point.
The sample-capacity witness still fills the entire 41,296-byte area.

| Result | NTSC SGB1 | NTSC SGB2 | PAL SGB1 | PAL SGB2 |
| --- | ---: | ---: | ---: | ---: |
| 32 intervals, verified key-ons | 1,451 | 1,444 | 1,391 | 1,391 |
| 63 intervals, verified key-ons | 1,414 | 1,408 | 1,356 | 1,356 |
| Aligned operand, verified rejection status | `E2` | `E2` | `E2` | `E2` |
| Identical timed DSP writes after restore | 3,509 | 3,510 | 4,096 | 4,096 |

The `patterns-384-counted-cross-full-plane` fixture hashes to
`80622b50bc3d18affe00c809bc46166c0c78077bc1b22ae6033f77c2b3af5dff`.
After the introduction it reuses tempo and instrument settings so
the admitted reads can reach the oldest of all 63 entries. Both original
programs play the full cycle, at 1,454 and 1,537 key-ons respectively.
The preceding SGB2 NTSC firmware emits zero notes and rejects at pattern
512 with 2,302 reads left. A separate
63-interval experiment re-emits every control and reaches the read
limit at pattern 505. The original boundary and linear read-limit
checks remain in place.

All 36 targeted native cases pass, including the previous wide loops,
budget bounds and the selection-reset control. All 16 bsnes
playback, operand-rejection and sample-capacity controls pass, and
the 22 pinned solo timing checks remain green.

```sh
trace=build/gameboy_snes_65c816_apu_trace
for case in patterns-322-counted-cross-extended patterns-322-counted-cross-extended-operand \
  patterns-384-counted-cross-full-plane; do
  python3 -B scripts/probe_sgb_score_limits.py "$trace" suite-pal \
    "$case.json" --model sgb2 --case "$case" --verify
done
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen suite-pal \
  extended-replay --open-ipl --zero-ram --counted-loop-replay extended-history
```

The local comparative reports are under `extended-history-v1/` in
the preceding read-renewal directory. The firmware and authored
fixtures rebuild with cc65 2.19 and RGBDS 1.0.1.

##### Read allowance at the first admitted wide repeat

`patterns-384-counted-cross-verbose` uses the full set of 63 earlier
intervals and restates the instrument, pan, gain and tempo for every
pattern. Its SHA-256 is
`803601f446a3ec47bf013e9e7901cfd3e9269766226b7a427baad7a2eac014a0`.
Both privately supplied original NTSC programs play the correct pitch
sequence, with 1,454 and 1,537 key-ons over the fixed observation.
The `c2d8a039` replacement exhausts its read counter before reaching
the last command, after 505 patterns. Extra renewals at the later
backward branch therefore have no effect on this score.

The first admitted wide repeat now adds one 16,640-read allowance to
the current pass. A taken branch to a validated predecessor can still
add one more allowance during the same pass. Both additions retain the
reads already left. The history flag prevents repeated admission from
granting additional early allowances. The separate established loop
boundary renews the budget as before. Linear input still has only the
initial 16,640 reads. All admitted addresses and the predecessor
operand exclusions remain checked.

```sh
trace=build/gameboy_snes_65c816_apu_trace
for case in patterns-384-counted-cross-verbose patterns-384-counted-cross-full-plane \
  patterns-322-counted-cross-extended-operand notes-16656-read-limit; do
  python3 -B scripts/probe_sgb_score_limits.py "$trace" suite-pal \
    "$case.json" --model sgb2 --case "$case" --verify
done
```

The reference and rejected traces are in `extended-history-v1/`.
Successful reproductions and packaged images are in its
`first-wide-read-v1/` subdirectory.

| Verbose score | NTSC SGB1 | NTSC SGB2 | PAL SGB1 | PAL SGB2 |
| --- | ---: | ---: | ---: | ---: |
| Verified key-ons | 1,359 | 1,352 | 1,302 | 1,300 |
| Final parser status | `00` | `00` | `00` | `00` |

All four bsnes PCM runs remain audible through the final checkpoint.
Mesen's extended-history save and restore reproduces 3,509, 3,510,
4,096 and 4,096 timed DSP writes respectively. Both GBB serial clocks
continue to complete inside the queued viewport DMA on each regional
build.
All 32 targeted native cases and 22 pinned solo timing checks pass.
The malformed operand remains silent and fails at pattern 388 on all
four profiles. The 16,656-event linear control still exhausts its
allowance and fails at event 16,597. Separate RGB555 code, detailed
drawing and multiplayer checks also pass in bsnes on all four profiles.
The hosted audio job passes all 32 repeat controls, 22 solo timing
checks and 12 gain controls. All 20 repeat traces with local counterparts
match DSP events and final parser state exactly, and both solo reports
match in full. [Hosted firmware qualification](https://github.com/DanielSeim/go-bigger-boy/actions/runs/52359147342).

GCC 15.2 ASan and UBSan produce identical DSP events and final parser
state in all eight full-length runs for the verbose score and malformed
operand control. The GBB trace uses `halt_on_error=1` with leak
detection disabled. The initial verbose runs exceed their 420-second
wall-clock limit under concurrent load. The completed reruns retain the
20-million-instruction bound and use a 1,200-second host timeout. Both
serial clock owners also pass the live-DMA sanitizer replay in both
regions.

##### Counted loops across three commands

The authored `patterns-324-counted-cross-three` score has two
independent finite repeats and an outer counted command. Its backward
jump begins at the second note of the earlier repeat. On each pass the
shared countdown reaches zero before the middle command, which reloads
it for its own finite repeat. The original boards play 1,454 and 1,537
key-ons through the bounded Mesen observations. The repeated notes are
`1800, 1348, 1800, 1348, 1800, 1908, 2020, 1908, 2020, 2140, 2268`.

The previous validator rejects before playback at phrase 330. An
initial wider-history trial reaches phrase 341 before rejecting the
middle command's reload. The qualified implementation retains two
predecessor cursors. The older target must lie in an admitted interval
before its command word. The intervals must be in linear order. When
a predecessor reloads the shared countdown, it takes its verified jump
without displacing the current outer command. Only recurrence of the
outer command with its countdown reloaded renews the wide read budget.

All comparisons use the same authored cartridge with SHA-256
`de7f6a2a4b538019de70b7b5b26aadc58c1452846ac11c4fe40878606977050e`.
The 16 targeted GBB runs pass, including the previous offset repeats
and the out-of-range guard. The new positive observations are 1,430,
1,450, 1,447 and 1,449 matching-prefix key-ons across NTSC SGB1,
NTSC SGB2, PAL SGB1 and PAL SGB2. The maximum pitch difference is
five DSP units. Both original observations use NTSC.
Eight all-open bsnes PCM checks pass, and open-IPL Mesen replays
311, 312, 367 and 377 timed DSP writes. Four open-IPL ares runs
verify boot, all eight forwarded inputs and viewport replay.
The portable-suite unit tests pass 19/19.

Reports are in
`build-sgb-portable/cooperative-promotion-v2/cross-three-v1/`.
See `three-command-comparison.json` for the before/after comparison
and `trial3/` for the exact qualified suites. The manifest hashes are
`ffdfb88ce0243e1b92a7b7ef5a3d1e52c21c4aa8f64e44f2a66266d2eb613008`
for NTSC and `8ab382c08ec3b5c65eee7c31d7e1b3a7b286f999e854e7e66386484690a1f7a4`
for PAL. The preceding full native counted-branch aggregate passed
both NTSC profiles on `afe94df1`. Its two PAL profiles reached the
960-second CTest wall-clock limit during the terminal-offset case.
The individual PAL terminal-offset checks on that checkpoint and the
exact-image checks above ran to their observation bounds.

```sh
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite three-command.json --model sgb2 --case patterns-324-counted-cross-three --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb2 three-command-replay --open-ipl --counted-loop-replay shared-countdown-three
```

```sh
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite cross-two.json --model sgb1 --case patterns-322-counted-cross-two --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb1 cross-two-replay --open-ipl --counted-loop-replay shared-countdown-two
```

```sh
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  cross-loop-reference --score-case patterns-322-counted-then-cross-loop
python3 -B scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  cross-counted-reference --score-case patterns-322-counted-cross-segment
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite cross-loop.json --model sgb1 --case patterns-322-counted-then-cross-loop --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb1 cross-loop-replay --open-ipl --counted-loop-replay cross-segment
python3 -B scripts/probe_sgb_score_limits.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-suite cross-counted.json --model sgb1 --case patterns-322-counted-cross-segment --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-suite sgb1 cross-counted-replay --open-ipl --counted-loop-replay shared-countdown
```

Uploaded songs can branch back to their own phrase list. A counted branch
plays the opening pattern twice more when its count is two, then continues
to the next pattern. A terminal unconditional branch repeats until the
cartridge stops or replaces the song. The silent pass traverses the complete
loop before playback starts. Runtime renews the read and event budgets only
after a loop containing timed events. [N-SPC phrase format](https://sneslab.net/wiki/N-SPC_Engine#Phrase_Format).

Both original board programs played twelve notes in the counted-repeat
witness. With the identical cartridge bytes, GBB plays the same order within
six DSP pitch units. The loop cartridge sends a score-only stop and the
originals and GBB play 45 key-ons on SGB1 and 46 on SGB2. The invalid target
produces no key-ons. bsnes v115 independently plays the valid scores and the
explicitly stopped loop has a silent tail on both profiles.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-phrase-repeat-qualified \
  build-sgb-portable/repeat-observations --repeat
```

The counted branch can also return to a later word in the phrase list or
skip forward to another pattern. On both original boards, the authored
backward case plays DSP pitches 1068, 1348, 1348, 1348 and 1700. The
forward case plays 1068 and 1700, skipping the intervening 1348. The
previous replacement rejects both before key-on. The new parser accepts
word-aligned targets and checks every taken pattern and track read within
the supplied score. The read, event and pattern limits still bound the
silent pass. Odd, invalid-track and command-cycle targets remain
rejected before playback. The original SGB1 program plays a prefix
before failing on the invalid-track probe. The replacement explicitly
validates its whole path before playback.

```sh
suite=build-sgb-portable/phrase-branch-v3
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --repeat
```

The exact NTSC suite manifest SHA-256 is
`4a8e054033fbc9d21a85e8a5c5ed7b1a3169c49368b3e340062afbb31ff01e9b`.
Two builds produce identical `SHA256SUMS`. GBB passes the ten new branch
checks, as does bsnes v115. The two valid
cartridges also match the original programs' pitch sequence within five
DSP units. The ares cold viewport and eight press/release captures
completed, but ares did not exit within the harness timeout, so that run
has no passing report.

That build failed the two older `repeat-invalid` checks. The branch target
was `$2B22`, a zero channel pointer inside the already traversed eight-voice
table at `$2B20`. The broader branch parser read the zero as the end of the
song and played the three-note prefix. Both original programs also play
that prefix with the identical malformed cartridge. The replacement keeps
its established full-path rejection contract and checks each newly taken
branch against the channel tables already validated.

A terminal branch can now return to a later pattern in the same list. The
silent pass records each visited pattern's address and event cursor. A live
loop reuses the gate masks of the target and its successors. A loop with
timed events only in the introduction is rejected. The previously validated
root loop still accepts a root that starts with a branch command. The new
fixtures use these exact hashes.

| Cartridge | SHA-256 | Original program SGB1 and SGB2 evidence |
| --- | --- | --- |
| `uploaded-music-loop-offset.gb` | `54bf277229b4e33fe292033d7e472ecd07ee7b679d11abf7a2f9102f575e66f8` | One 1068 introduction note, then 1348 until the stop. 36 and 38 total key-ons. |
| `uploaded-music-loop-offset-tie.gb` | `0b6f3465d8481cf54b16346540a9b2a9cd9f3e17edebc7b7ed21897de73e8d0a` | Same pitches, with a tie in the repeated pattern. 19 and 20 key-ons, recurring every 86,400–88,100 SPC clocks. |
| `uploaded-music-loop-offset-empty-invalid.gb` | `4d84c2aaf99c478907e4dbd0027df6441fd079797b959526acd3de5e442ecb23` | Independently authored malformed control. The replacement requires a timed event within the loop. |

The reproducible `phrase-loop-offset-v3` manifest SHA-256 is
`bfb28f73ba6bebff9d833557d19d0d68f30590f9a5543fa5c6d60a1035af7fb1`.
GBB passes all 22 repeat checks on this manifest. The ordinary later-entry
loop plays 38 and 39 notes in GBB. Its tied form plays 20 on each board.
bsnes v115 passes six new PCM checks and both older malformed controls.
The wider bsnes run also exposed the separate SGB1 split-upload failure
described in the viewport timing notes.

The originals also share a countdown across nested counted branches. With
inner and outer counts 1/1, each plays 1068, 1348, 1348, 1700 once and then
repeats 1068, 1348, 1700. With 1/2, each repeats the four-note sequence.
With 2/1, each initially plays three 1348 notes between 1068 and 1700,
then repeats the three-note sequence. Both originals play sequential,
non-overlapping repeat sections to completion. The replacement now uses one
countdown across the commands and follows each command's own target while
the countdown is nonzero. Its silent pass accepts a cycle only when it
revisits a pattern address with the same countdown after at least one
timed event. The live player renews its budget at that repeated state.
The command-only loop still fails before any note sounds.

| Cartridge | SHA-256 |
| --- | --- |
| `uploaded-music-repeat-shared-11.gb` | `7c340ff605a9a2bd3142cbea4694ab81bb3700d660d535ba024c250fa263f13a` |
| `uploaded-music-repeat-shared-12.gb` | `1336f9b8d6869cc4564e3483eb2d24513999094504e62e6fecf1b612dda4787e` |
| `uploaded-music-repeat-shared-21.gb` | `715580aeebf3e6b8aa77517b7fb98ac273880b333d112e67918dd4f7683284e1` |
| `uploaded-music-repeat-disjoint.gb` | `4befaaa3f5c1f0dbd0e283e110069b75384c61b74f48bdb572e16ee25068effd` |

All four hashes match the probes used on the private original programs.
The three loops play 37 notes on GBB SGB1 and 38 on GBB SGB2, with the
measured pitch order within five DSP units. Both disjoint-repeat runs
end after six notes. bsnes v115 independently checks audibility and
the stopped tail for the same eight cases. Both command-loop controls
stay silent in GBB and bsnes. The `phrase-loop-shared-v2` NTSC manifest
SHA-256 is `fc353c1fb8e0d035011a141e23da79d291190621d4cf4422174f2952f7db3538`.
Independent builds produce identical `SHA256SUMS`.
ares v147 passes the SGB1 cold viewport and all eight press/release
pairs with the open boot trailer. The SGB2 capture sequence also reached
the last release, but the emulator process timed out during teardown.
The focused native bundle passes 9/9 boot, host CPU, audio bus and IPL
contracts. The same saved build environment passes 4/4 selected contracts
under ASan/UBSan with leak detection disabled.

```sh
suite=build-sgb-portable/phrase-loop-shared-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --repeat
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-bsnes" --uploaded-music repeat-shared-21
```

Single-track scores can now use `C8` to extend the sounding note without
starting it again. The silent pass marks every event followed by a tie,
including ties reached through finite calls, so playback can suppress the
preceding gate before it expires. The final tie has its own duration and
gate. A first-pattern tie or a tie after a rest in the same pattern fails
validation. Later pattern entries follow the behavior described below.
[N-SPC tie and rest format](https://sneslab.net/wiki/N-SPC_Engine#Tie_(VCMD_$C8)).

Against both original programs, the owned note/rest control released the
short first gate at 35,028–35,071 SPC cycles. Changing only the rest opcode
to a tie delayed the first release to 123,089–123,139 cycles, with two
KON writes separated by 173,872–173,918 cycles. The portable profiles
release at 44,525–44,533 and 130,478–130,486 cycles for the two cases.
Both preserve two onsets and reject a first-event tie before audio.
The portable timing still uses its approximate articulation curve.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-tie-suite \
  build-sgb-portable/score-tie-observations --tie
```

In GBB all six checks pass. Both previous profiles reject the valid tie,
while the rest and invalid controls pass on both revisions. bsnes v115
independently passes all six PCM checks, including sustained output
where the rest control is quiet. For a retail trace, use the same local
program/boot/IPL inputs and timed options as the fade comparison.
`uploaded-music-tie.gb` and `uploaded-music-tie-rest.gb` have SHA-256
`0a95f808b4efc77f4b109116816a9f144625b030c034df91eb82434a53f3a76a` and
`4c002c5f05009f937e8e42a589bb089287b2e14fdd4646bfbc8a8ccd3984c1dd`.

The paired renderer accepts tempo and song volume changes when their events
come due. Echo routing, return levels, fades, write inhibition, buffer
changes and the shared percussion base also support due events.
The portable sequencer now processes ready voices in numerical order
through the first ready terminator. It commits the ending voice's saved
settings and any preceding ready note or rest. When the following
pattern begins with another note on the same voice, that note replaces the
prepared pitch before KON. Events after the terminator remain clipped.
The separate [native scheduler research](sgb-native-score-order.md)
describes the timing and envelope observations behind this behavior.

The six owned `pattern-*` cartridges exercise either ending voice, a
same-tick note or rest, and explicit or inherited duration for the next
note. Both original programs write pitches 1700 then 1200 before one
KON when voice 2's ready note precedes the end. The corresponding
portable pitches are 1695 and 1199. The rest case and the case where
voice 2 itself ends have only the new pitch write. Controls on the
ending voice carry to later patterns. Controls on a ready peer whose
number follows the ending voice stay clipped. Inherited duration gives
an approximately half-length continuation interval.
The portable programs pass 12 cases in the GBB register trace and 12
PCM cases in bsnes v115. The prior GBB traces fail all 12 on inherited
controls or the absent pitch write. Both private originals were measured
on the same six cartridge hashes. Two builds reproduce the
`poly-boundary-v6` manifest SHA-256
`925cc102ce28d772ef89b7a148616c5b1f70df0585d1b178cc2ef9b39934b8de`.
The handler uses space before the pitch helpers, keeping the IPL upload
size unchanged. The paired score still passes five of six timing checks.
Its SGB2 first onset interval is 48,040 SPC cycles, the same as the prior
images and 40 cycles above the existing bound.

The portable sequencer carries pending key-ons across a pattern change.
If the next pattern does not use a carried voice, its gate remains frozen.
A returning note retriggers that voice without an intervening KOF. An
immediate or later rest rearms the gate using the rest's own timing.
The departing event's gain stays in the parser state until a returning
note publishes it. The two measured rest controls add no pending KON.
Exact mix trajectories still need qualification.
[Inactive-pattern measurements](sgb-native-score-pending.md) and
[following-rest measurements](sgb-native-score-follow-rest.md).

```sh
suite=build-sgb-portable/poly-boundary-v6
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pattern-boundary
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-pattern" --uploaded-music pattern-end-3-note
```

The `pattern-handoff-v5` suite includes six of the previously measured
cartridges. The older portable build drops each of the four pending notes
on both boards. The new build preserves the notes and the prior DSP gain
of 19/19, and applies 9/9 at the returning note. Both original programs
preserve the same gain transition at their own 7/7 and 1/1 levels.
The 8- and 16-tick returning rests release the carried note during their
own gates. The timed loop starts at the first occupied slot and skips
the empty prefix, reducing renderer overhead without changing SPC timer
prescaling or score durations. The paired interval is 47,976 SPC cycles
on both boards, within the existing bounds.
GBB passes all 12 handoff checks and 12 earlier pattern-boundary checks.
bsnes v115 produces audible score PCM on all 12 handoff runs.
The two builds produce identical `SHA256SUMS`, with SHA-256
`92b29b1ac49e4581c4fa648735ea6a778c46986bb594929d344cd5548aefa0e5`.

```sh
suite=build-sgb-portable/pattern-handoff-v5
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pattern-handoff
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-handoff" --uploaded-music pending-follow-note
```

At a completed score, the portable player now releases the departing mix,
clears the key-off latch and keys any note that was prepared before the
last track ended. A pending rest leaves the voice silent. The clock stops
processing score gates after completion, so the final note retains its DSP
envelope until the instrument decays or a later command takes over.
This matches the measured note-versus-rest distinction in
[the original completion traces](sgb-native-score-final.md). The portable
player releases score voices and preserves independent effects. The
originals' full-mask key-off write in the isolated fixture is not the
portable player's contract when effects can also own voices.

On both GBB profiles, the final-note cartridge now produces KON `04`
after clearing KOF. Voice 2 remains at ENVX 84 in the samples taken more
than 150,000 SPC cycles after its final KON. The final-rest control stays
at ENVX zero. The earlier portable images pass the rest controls and
drop both terminal notes. In bsnes v115 the new notes extend the audible
score span from 8,192 stereo frames to 65,536–66,560. Both then decay to
silence. Two `pattern-final-v2` builds reproduce the
manifest SHA-256
`6ccc3270311b115e7c364cd989a02edaf76a6e958f8e621066b2f3ab177eb5e1`.

```sh
suite=build-sgb-portable/pattern-final-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb-final" --pattern-final
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-final" --uploaded-music final-note
```

The paired `F5` witness changes the send mask from `0C` to `08` and
the stereo returns from `10/18` to `18/E0` on the second note. Both
originals write the new mask 92 SPC cycles after the second key-on.
The portable programs now make the same change 279 cycles after the
key-on and play all three chords. The preceding implementation rejected
the score before the first note. bsnes v115 produced audible PCM on both
boards. The owned cartridge hash is
`13c0b7d8fd89813857eb82257019df566e9f157b321d3edc0f17c266d97c1617`.
Same-event echo send and disable at a pattern end are covered below.

A separate boundary matrix inserts `E7`, `E5` or `F5` on a ready track
before the first end, on the ending track, or on a higher-numbered
clipped track. Both original boards carry the first two positions into
the following pattern. The new portable path applies the same controls
before clearing the departing pattern's queues. Its first steady
continuation interval with tempo 48 is about 165,100 SPC cycles, while
the private originals take 170,582–170,631. In both portable profiles the
ending gain command reduces the next voices from 19/19 to 9/9. The
echo cases publish send mask `04` and matching return-level intent.
The originals publish the mask 92 clocks after KON. The portable
boundary currently publishes it about 6,600 clocks before KON.
The explicit control and clipped cases do not apply the command.

```sh
suite=build-sgb-portable/boundary-controls-v3
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --boundary-controls
```

Against the same 12 cartridge hashes on both boards, the new images pass
24/24 GBB checks, up from 14/24. Eight representative playable cases also
pass bsnes v115 PCM checks. GBB's prior paired timing, pattern-end,
terminal note, echo, gain and tempo contracts all pass. The manifest
SHA-256 is `f30456687c33a58b29957a5ecf7348eda96bd209680dca0cb5a4c3627fdefe6d`.
The F7 and F6 boundary variants remain exploratory.

In `boundary-echo-v3`, the portable player keeps the pending F5 send
through the next track-table entry and publishes it after the first KON.
It also flushes the send when a score completes without another pattern.
The order check now rejects a send published before KON. GBB observes
the new mask 162 SPC cycles after KON in the four applicable cases.
Both originals publish it at +92. The four echo controls also pass the
bsnes v115 PCM tests. The IPL upload length is unchanged. The two builds
reproduce the manifest SHA-256
`63994dff7ec9a715c3ce41a5fa031b5083a42265f0fb7b938e8b1d5e7850451e`.

The original SGB2 traces also show a boundary F6 inhibit at +42 SPC
cycles and cleared returns at +192/+242 for the executed cases. The
SGB1 F6 cartridges, including the control, produce only one late KON
in the bounded GBB run. The F7-only variants on both boards have no
EDL update without a prior echo-enable command. Those are separate
observations, and neither isolated variant qualifies echo buffer changes
on a playing, enabled ring.

The enabled-ring variants add `F7 01` and an initial echo send, then
exercise an F6 disable or an F7 resize on either side of the first end.
The original SGB2 traces confirm inhibition and return-level clearing after
KON for the disable. For the resize, inhibition precedes EDL 2, which
precedes KON by 3,056–3,861 SPC cycles. The engine now keeps that event
order. In the portable traces the disable inhibits at +142 SPC clocks
and zeros both returns by +237. The resize sets EDL 2 at −7,665 or −7,602
SPC clocks, then adopts the new buffer with the existing write-inhibit
guard. Controls and clipped voices leave the active ring unchanged.
Exact intervals and the original SGB1's enabled-ring startup divergence
remain open at the nominal GBB oscillator. A bounded SPC RAM comparison
confirms all 2,048 authored score bytes arrived on both originals. At
the nominal 1,024,000-Hz setting, the SGB1 disable-before case produces
one late onset. At the existing explicit 1,025,280-Hz comparison
setting, the same SGB1 cartridge produces all eight onsets and the
other enabled-ring cases complete. Its disable sets inhibit at +42
cycles and clears the returns at +192/+242. Its resize writes EDL 2
at −3,861 or −3,056, as on SGB2. The clipped and control cases retain
the enabled ring. The oscillator choice changes phase from startup.
This identifies a sensitive comparison condition, and the exact first
internal divergence at nominal clock is still unknown.

An independent bsnes v115 PCM capture with the local original programs
compares the whole first 650 host frames. The SGB1 chime and final intro
sound end in the same five-frame blocks as an idle cartridge. The
owned score adds a later region within frames 485–529 sampled in
five-frame blocks, while SGB2 adds a region within 405–449. The original PCM confirms
the extra playback on both boards. The DSP write order comes from the
GBB traces. This uses the
[explicit reference oscillator already used for title comparisons](sgb-validation.md#sgb1-host-completion-and-independent-audio-check).

```sh
suite=build-sgb-portable/boundary-echo-ring-v1
trace=build/gameboy_snes_65c816_apu_trace
for clock in 1024000 1025280; do
  "$trace" /path/to/sgb1.program.rom /path/to/spc700.rom \
    --sync-gb-sgb1 "$suite/uploaded-music-boundary-echo-disable-before.gb" \
    /path/to/sgb.boot.rom --ppu-dma-timing --fractional-apu-sync \
    --host-bus-timing --apu-clock-hz "$clock" --instruction-limit 8600000 \
    --sound-event-trace-output "/tmp/sgb1-echo-$clock.csv"
done
```

All 16 enabled-ring register checks pass across the portable profiles,
up from eight. Six targeted bsnes v115 PCM checks pass. The fixture
bytes are shared between the independent comparisons and the portable
tests. Two `boundary-echo-ring-v1` builds reproduce the manifest SHA-256
`2d5512ce2363edc258a4f0083e58147a75dbfa5128d6d84981f0772a32a83b55`.

Four additional scores queue `F5 04 20 30` and `F6` on the same
departing voice or on consecutive voices in either order. The same
cartridges run unchanged on both original programs using GBB with the
documented 1,025,280 Hz comparison clock. Each starts with an active
delay-one ring, send mask `0C` and returns `20/E8`. At the first
returning key-on, both original programs publish send mask `04` at
+92 SPC cycles. With `F6` last, they inhibit writes at +42 and clear
both returns by +242. With `F5` last, writes remain enabled and
the returns change to `20/30`. In the `F6`-last SGB2 trace the
returns reappear at +1,454 and +1,504 with writes still inhibited.
The split-voice case at the nominal 1,024,000 Hz also restores them,
at +9,422 and +9,472.
The short-wait SGB1 trace still ramps master gain from `2A` at that
key-on and holds the returns at zero during the same interval. With
the score data held constant and the wait before SOUND increased from
16 to 96 GB frames, both boards restore returns while keeping writes
inhibited. A disable-only control with the same wait restores the prior
levels `20/E8`, whereas the send-then-disable case restores the new
levels `20/30`. These measurements distinguish the temporary DSP
zero from the saved mixer levels and rule out a board-only difference.
The exact startup-state transition still requires an independent trace.

The previous replacement published the send last in all four cases.
The portable player now determines the last pending send or disable in
voice order, using each voice's command order when it has both. It
commits the final state after key-on while preserving the newest send
mask. Delayed ring reconfiguration still inhibits writes until the old
ring has drained. The `boundary-echo-order-v2` build qualified the
initial writes and held the returns at zero for `F6`-last. Its successor
keeps the desired return levels and briefly clears only the DSP outputs.
The existing mixer timer restores the levels at the next refresh without
releasing write inhibit. Startup-fade behavior and the ordering of
simultaneous resize and interpolation commands remain open.

The `boundary-echo-order-v2` builds reproduce the manifest SHA-256
`50adeb598ebc86a2f0d0d74c29ce079bfe37958850164b28b94bc1ed27e0d12d`.
All 48 GBB boundary-control traces pass, including the eight new echo
order checks. The previous replacement disagreed in both disable-last
cases on the SGB1 control build.
bsnes v115 also plays a representative score of each order on both
boards and completes the six-frame upload, streamed samples and
extended sample catalog witnesses on both.

The settled controls retain the eight notes, the write-inhibit edge,
the applicable send mask, the zero-return pulse and the later refresh
before the next note. The observed refresh timing varies with the
original's service phase.

| Settled control | Original SGB1 return writes after KON | Original SGB2 return writes after KON |
| --- | ---: | ---: |
| Disable only | +2,269 / +2,319 SPC cycles | +5,657 / +5,707 SPC cycles |
| Send then disable | +1,454 / +1,504 SPC cycles | +5,282 / +5,332 SPC cycles |

Both replacement profiles inhibit writes at +129, zero the returns at
+162/+172 and restore them at +870/+910 in the settled witnesses. The
previous binaries keep both returns zero. The same four settled tests
play to completion in bsnes v115, as do the six-frame score and rapid
11 KiB sample controls on both boards. GBB passes all 52 boundary cases,
10 shared echo controls and six solo echo-slide controls. The previous
firmware fails all four settled checks with the same cartridges and
observation bound. Two `echo-return-refresh-v1`
builds reproduce manifest SHA-256
`32dc5bfffb3ea917467756fb63b75b0c8dcb49cc9b8022a75da5add360e46c58`.

```sh
suite=build-sgb-portable/boundary-echo-order-v2
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --boundary-controls
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-echo" --uploaded-music boundary-echo-send-disable-split
```

The echo-routing code loads through the IPL as a separate block at
`$5000`. This keeps it clear of the active directory at `$0600`,
which a cartridge can populate with sources 2–31. Replacing uploaded
assets retains the resident code and refreshes the caller's directory.
The first fixture used only resident instruments, so it could not catch
an overlap with uploaded directory entries. The extended, packed and
split-asset uploads also pass in bsnes on both boards after relocation.

The boundary-return follow-up had placed three routines at `$0610`.
Catalog validation writes slot 4 there and slot 7 at `$061C`, even when
all notes use resident instruments. The new
`uploaded-music-boundary-echo-disable-before-catalog.gb` supplies both
slots alongside the settled F6 witness. With the preceding ROM, both
GBB profiles leave the echo routine and reach an unsupported instruction
at `$0681` after the catalog has replaced its code. The replacement puts
the mute routine at `$0450–047F` and the two small helpers in the
existing extension below `$5700`. The builder reserves the entire
caller-owned directory at `$0608–067F`.

The same fixture completes all eight key-ons in GBB on both profiles.
Write inhibit, zero returns and stereo refresh occur at the same
relative cycles as the earlier settled control with no uploaded catalog.
In bsnes v115, both boards play the new witness, the settled combined
send and disable witness, the rapid sample bank and the extended catalog.
The cartridge SHA-256 is
`c7b1b2f0054817a06af92d0f1c3c6ff4d62d72bacd5768a1ab21adc59ac4f917`.
The `echo-directory-fixed` manifest SHA-256 is
`9e65c5e498a347064ecc6e4a09b1cd3273aefd6ffd92beaabe5fb4c5b464ddd4`.

#### Echo send while a return fade is pending or active

An authored two-voice score queues F5 and F8 for the same note in each
order. A third variant starts the fade one note earlier. The local
SGB1 and SGB2 programs publish send mask `04` after the due key-on,
retain their write-enabled ring, and reach returns `48/90` in all three
variants. With F5 first, the first changed right return is `2C`, rising
from the assigned `28`. With F8 first or already active, the first
changed value is `24` because the slope was calculated from the
previous `E8`. The old portable player cancels the fade after assigning
`30/28` in all three cases. Its individual F5 and F8 controls pass.

The portable player now preserves an existing return fade when the send
replaces the levels. Within a due voice, it starts a fade that followed
its send only after applying that send. One byte in the existing
per-voice echo record retains the relative order. The new routines fit
inside checked program sections. The directory, phrase histories,
1,280-event gate history, sample and echo allocations keep their bounds.

All four portable profiles reproduce both same-note fade trajectories,
their endpoints and the earlier active-fade control. Each passes the
three named cases in the new CTest, with a combined wall time of 275
seconds on four workers. In the retained GBB traces the return finishes at
about +128,300 SPC clocks. The original programs finish around
+122,500. The originals publish the first interpolated right return at
+192. The portable builds first publish the assignment and start the
interpolation about 3,600 clocks after the due note. This qualifies the
command ordering and endpoints while leaving sub-tick timing open.
The six solo echo, ten paired echo, eight pitch-envelope, sixteen
pitch-slide and six vibrato-fade controls pass against the same program
bytes. Mesen also reproduces the viewport and fifteen timed DSP writes
after restore on NTSC SGB1 and PAL SGB2 with the open IPL.
All 54 NTSC boundary-control cases pass on the same program bytes.
Both orders of the authored passage are audible on all four profiles in
all-open bsnes after subtraction of the idle startup audio.

The [combined send, inhibit and fade witnesses](#echo-write-inhibit-and-return-fades)
extend this check to F6. The F7/F5 measurements remain separate. Both
orders of F7/F5 reach the same original endpoint, with distinct times for
releasing write inhibit and restoring the mixer. The replacement restores
audio earlier.

```sh
root=build-sgb-portable/echo-compound-v1
trace=build/gameboy_snes_65c816_apu_trace
for region in ntsc pal; do
  suite="$root/repro-$region"
  python3 -B scripts/build_sgb_portable.py "$suite" --firmware-only --region "$region"
  for board in sgb1 sgb2; do
    for case in send-fade fade-send active-fade-send; do
      python3 -B scripts/probe_sgb_echo_order.py "$trace" "$suite" \
        "$root/repro-$region-$board-$case.json" --model "$board" --case "$case" --verify
    done
  done
done
python3 -B scripts/probe_sgb_echo_order.py "$trace" /path/to/local/reference-images \
  "$root/repro-original-fade-send.json" --model sgb2 --case fade-send --original --verify
ctest --test-dir build -R '^gameboy_sgb_portable_echo_order_' --output-on-failure
```

#### Echo write inhibit and return fades

The original SGB1 and SGB2 programs keep the write inhibit and the return
fade when F6 and F8 share one due note. With the echo ring already active,
both inhibit writes 42 SPC clocks after the second key-on. The first
right return is `06` when F6 precedes F8 and `FC` in the reverse order.
The same cartridge input reaches `48/90` after roughly 122,000 clocks
in both orders. The replacement at `520293a` drops the inhibit in the
first order and drops the fade in the second.

All six orders of F5, F6 and F8 on the same voice also produce three
shared key-ons on both original programs. The final assignment sets
the send mask and the levels from which the interpolation will step.
The preceding assignment at the point where F8 occurs sets the slope.
The newest F5 or F6 determines whether writes are inhibited. Observed
register values are hexadecimal.

| Commands | Write inhibit after key-on | First interpolated right return | Final left/right |
| --- | --- | --- | --- |
| Send, fade, inhibit | Set | `04` | `48/90` |
| Send, inhibit, fade | Set | `06` | `48/90` |
| Fade, send, inhibit | Set | `FC` | `48/90` |
| Fade, inhibit, send | Clear | `24` | `48/90` |
| Inhibit, send, fade | Clear | `2C` | `48/90` |
| Inhibit, fade, send | Clear | `2E` | `48/90` |

The earlier two-command fix still disagreed on all six compound orders
on the NTSC SGB2 control. It could also leave a pending disable through
the due note when the send path took ownership of the fade. The revised
renderer stores separate pending masks and the origin of the fade at
prefetch. The due voice derives a slope from either the previous
levels, the earlier send levels or zero. A second F5 can change the
assignment before the note without replacing the fade origin.
It commits the mixer action after KON
and clears that voice's records as it consumes them. At a track-table
boundary it resolves the departing voices in order and defers the
visible assignment until the next KON. Without a running fade, a send
followed by F6 can briefly zero the DSP returns while retaining the
send levels for the next refresh. The checked IPL allocations keep the
caller-owned directory, score and sample regions separate from the
player below the phrase histories at `$5A70`.

The tests distinguish the final level from the first interpolation
step and require the send mask, write inhibit and note onsets as
applicable. The replacement can publish the assigned levels before the
first interpolation. The original measurements keep an earlier
sub-tick DSP update and reach the endpoint sooner. The two-command
cartridge hashes are
`d11d0ecd3ab4ccf71222b8111fb040fc177d218806dc5aa7b177cc2bb4b811cc`
for `off-fade` and
`f540bc1bd07748ef0a61a9ebc2c8e72c01ffc94c1509e0a69c22961927c660a5`
for `fade-off`. Local JSON reports record each cartridge's hash and
the timed DSP observations under `build-sgb-portable/echo-compound-v1/`.
The original programs and bootstrap images are caller supplied.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py echo-build --firmware-only --region ntsc
python3 -B scripts/probe_sgb_echo_order.py "$trace" echo-build echo-portable.json \
  --model sgb2 --case off-fade-send --verify
python3 -B scripts/probe_sgb_echo_order.py "$trace" /path/to/local/reference-images echo-original.json \
  --model sgb2 --case off-fade-send --original --verify
ctest --test-dir build -R '^gameboy_sgb_portable_echo_order_' --output-on-failure
```

In the repeated-send witness, the first right step is `29` when the
fade takes its slope from the earlier `68` level and starts stepping
from the final `28` assignment. It is `6C` in the reverse assignment
order. Both originals reproduced these steps. The first implementation
of the three-command correction used the final assignment in both
calculations and produced `2C` and `69`. Storing the earlier return
bytes fixes both cases. The owned cartridge SHA-256 values are
`18658c749932cda30c62dc7282e54b1a08bb2b2a265223fe8f028cf325c1741c`
and `d0653e646d7b02b82a6e73e2a5c081063af24344790764ca1491b6a75758a885`.
The 16 targeted all-open bsnes PCM checks pass and the four Mesen
sound replay checks reproduce the viewport and 15 timed DSP writes.
All 180 sampled fields remain coherent in each bsnes run. Distinct
updates over 179 intervals are 148 and 155 in NTSC and 176 and 176 in
PAL, in SGB1 and SGB2 order. The preceding `520293a` comparison was
149 and 157 in NTSC and 175 and 176 in PAL.

On the paired `F7` buffer-change witness, both originals cleared the
send and return registers and set the DSP write-inhibit bit before changing
the delay from 1 to 2. They set the echo base page to `EF`. The inhibit
write preceded the second key-on by 3,353 SPC cycles. The originals
released it 21,455 cycles after that key-on and restored the send and
returns later, now with feedback `40`. The replacement changes the
buffer before the second key-on and keeps the writes inhibited for
at least the old ring's duration. In GBB it sets write inhibit 713 SPC
cycles before that key-on and restores writes 17,752 and 18,264 cycles
after it. The difference from the original release times remains
observable. Timer 2 bounds the old length in 2,048-clock ticks. The
count includes the phase of a partially elapsed tick, a count the
service loop already read, and a DSP sample before the new base
becomes live. The DSP can retain its previous length until the write
offset wraps. [S-DSP echo registers](https://snes.nesdev.org/wiki/S-DSP_registers).

Both original and replacement traces pass the owned witness. A first
replacement trial produced three audible chords but released write
inhibit in under 2,200 SPC cycles. The register check rejects that
trial. The witness SHA-256 is
`1c2bafc8f0d87f3fcc98061680b9af2feb544ca3c436e9d7972c199c5dc1caa0`.
The original filter bank, precise mute and return timing, and combinations
of multiple pending buffer commands remain open.

The separate delay sweep changes the old and new EDL while preserving
the due chord and its send. With a change from delay 3 to 1 or 4,
the original SGB1 re-enables writes at roughly +41,900 SPC clocks and
the original SGB2 at +46,139. The send and feedback return about
10,300–12,300 clocks after the write enable at new delay 1 and
46,500–47,800 clocks later at new delay 4. With old delay 0 and
new delay 3, the write-enable edge occurs at +7,654/+8,685 on SGB1/SGB2.
This distinguishes the old-buffer guard from suppression of the mixer
while the replacement buffer fills.

#### Feedback changes on a live echo buffer

When a due F7 leaves EDL at 3 and changes feedback from `20` to `40`,
both originals keep writes enabled in both F5/F7 orders. They publish
the send at +92 and feedback at +142 relative to KON. The preceding
portable path inhibits writes at −716 and holds feedback and sends
until roughly +50,600. An isolated trial removed the interruption but
still wrote feedback at −652 before KON.

The corrected path compares the requested delay with the current DSP
value. An unchanged delay queues the mixer parameters for publication
after KON. With a send on the same note, both portable boards in both
regions publish the send at +421, feedback at +460 and the left and
right return levels at +894 and +934. Both command orders pass on the
four profiles. A real delay change still protects the previous buffer.
The early trial and resize controls have separate reports in
`build-sgb-portable/echo-compound-v1/captured-origin-traces/`.
The resize path below handles the separate post-inhibit mixer delay.
Filter updates have their own timing, described below. The portable
coefficients remain independently authored.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py echo-feedback --firmware-only --region ntsc
python3 -B scripts/probe_sgb_echo_order.py "$trace" echo-feedback feedback-order.json \
  --model sgb2 --group feedback --verify
ctest --test-dir build -R '^gameboy_sgb_portable_echo_order_.*_feedback$' --output-on-failure
```

#### Restoring the mixer after a buffer resize

Both original boards restore the mixer in the order send, feedback, and
returns. They keep all four registers muted after clearing write inhibit.
In the paired notes, the write-enable-to-send intervals depend on the new
delay even when the previous delay is held constant. The same cartridge
with the preceding portable driver changes feedback and send within
71 SPC clocks of write enable, with feedback first.

| Delay change | Original write-enable to send, SPC clocks | Portable write-enable to send, SPC clocks across NTSC and PAL |
| --- | ---: | ---: |
| 3 → 0 | 50 | 50 |
| 1 → 2 | 24,026–25,226 | 24,610 |
| 0 → 3 | 34,264–37,510 | 36,122–36,250 |
| 3 → 4 | 46,556–47,756 | 49,122–49,186 |

The driver leaves the old-buffer guard in place and counts six Timer 2
ticks per unit of the new delay after that guard. The two counters are
separate so a due send can enable writes without unmuting the mixer early.
The timer service publishes the current send, feedback and returns once.
This is a bounded approximation of the observed mixer delay. For example,
the 0 → 3 guard is 2,657 clocks in the replacement and 11,494–12,525 in the
original traces. The old-guard phase and exact delay timing remain open.

A separate delay sweep finds the guard gap changes direction as the old
delay grows. On the 1 → 0 witness, the original guards for 21,729 and
24,807 SPC clocks in board order. The preceding portable SGB1 guards
for 18,387. On 8 → 1, the originals guard for 105,104 and 109,374
clocks and portable SGB1 for 133,057. The 1 → 8 mixer delay after write
enable is 95,708 and 94,862 clocks on the originals, and 98,296 on
portable SGB1. This sweep separates the old-ring guard discrepancy
from the later unmute. The instantaneous ring cursor and phase still
need evidence before reducing the safety guard. The trace reports
record the counter cartridge and firmware hashes in
`due-filter/echo-range-qualification/`.

The later ring trace samples the renderer before each changed
FLG, ESA or EDL write. In the 4 → 2 SGB1 original-program run,
the write-enable edge still has the old 8,192-byte length and
offset 8,168. This is only six sample advances from wrap.
The SGB2 original has already latched 4,096 bytes at its edge.
In the 8 → 1 run both original programs have latched 2,048
bytes by write enable. A shorter guard copied from one timing
window would depend on the ring phase. The trace measures GBB
renderer latches, so it does not establish a physical writeback
address. The eight black-box reports are in
`due-filter/echo-ring-latches/reference-*.json`.

A short third note tests a second command during the wait. In both
original programs, a send changes the mask and levels eventually
restored, and a feedback change with the same delay keeps the existing
deadline. A second resize changes the deadline and retains protection
for the old buffer. A write inhibit during either part of the wait
keeps writes inhibited when the mixer returns. The first portable trial
cleared the queued stereo returns on that inhibit, leaving them at zero.
The final path inhibits writes while preserving the pending levels.
The follow-up cartridges and observations are reproducible through the
`resize-follow` and `resize-inhibit` groups. Two onset offsets exercise
a second resize during the old guard. The original SGB2 release clocks
are about +105,534 and +105,543 relative to the first resize's chord.
The replacement uses the later of the outstanding guard and the new
protection interval. Its exact timing still differs from the original.


##### Restarting a score while its previous echo ring is still latched

The authored restart cartridge plays a three-chord score that changes
the delay from 1 to 8. It requests the same score again 64 Game Boy
fields later without another upload. Starting the second score used to
clear the old guard and write EDL zero. The startup F7 then calculated
the guard from zero while the DSP still held the earlier 16 KiB length.
On the preceding NTSC SGB2 image, the trace finds writeback enabled with
length 16,384, base page `$F7`, and offset 9,020. The resulting address
wraps into low audio RAM. GBB stops after the fourth chord when the SPC
fetches `$54` from `$1B74`, where the assembled program has `$3F`.
EDL takes effect on ring wrap and ESA can change sooner.
[S-DSP echo registers](https://snes.nesdev.org/wiki/S-DSP_registers).

Before resetting EDL, the driver now protects the previously programmed
length and retains any longer guard from an unfinished resize. The
guard byte is initialized by the driver image and survives a restart
of the same driver. Mixer requests still reset with the score. The
timed echo probe verifies that the old ring really is latched during
restart and checks that every subsequent write-enable edge uses the
requested length and base. The firmware still uses its existing
Timer 2 safety interval.

All four GBB profiles produce six correct chord key-ons with a
consistent echo ring at write enable. A separate Mesen 2.1.1 observation
with the open IPL records six paired key-ons on the updated images.
Its preceding SGB2 images produce four in both regions. Its preceding
SGB1 images already reach six at their different DSP phase. The GBB
latches are emulator internals and the Mesen observation counts DSP
commands. In all-open bsnes v115, the restarted score reaches a
peak of 236–258 per profile in the updated playback run. The older
images show much larger restart transients. Those PCM results do
not establish correct restart loudness or timbre. The 18 selected
GBB CTests pass, covering the restart, feedback, resize delays,
resize fades, the DSP renderer and configured palettes. All eight
bsnes paired echo setup and inhibit witnesses pass on the same images.
Mesen also restores the guard or mixer checkpoint and replays the
same DSP writes on each of the four profiles. These reports are in
`score-restart-v2/independent/`.

Reproduction and scalar reports are under
`build-sgb-portable/echo-compound-v1/score-restart-v2/`.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py echo-restart --firmware-only --region ntsc
python3 -B scripts/probe_sgb_echo_order.py "$trace" echo-restart echo-restart.json \
  --model sgb2 --case resize-send --old-delay 1 --new-delay 8 \
  --ring-state --replay-after 64 --verify
ctest --test-dir build -R '^gameboy_sgb_portable_echo_restart_' --output-on-failure
```

##### Retired driver cache in echo RAM

The large first-play peaks in the restart witness came from the
retired SPC driver cache. On NTSC SGB2 the 16 KiB echo ring starts
at `$BF00`. Before the resize, a bsnes save-state inspection found
5,231 bytes there matching the boot-time copy of the player through
the end of the cache, including 4,771 nonzero bytes. The cached
bytes remained available to the DSP after the copy reached its
executable destination. The DSP can read and mix ring contents
while writeback is inhibited. [S-DSP echo registers](https://snes.nesdev.org/wiki/S-DSP_registers).

Restoring field 171 with the cache intact reproduces peaks of 14,193
and 7,095. Restoring the same state with only the retired range
cleared leaves a maximum of 252. The ordinary uninterrupted run
reaches 14,085. A control that clears the full echo range from
the same state also reaches 252. The report retains diagnostics and
hashes, with no save-state data. It is at
`score-restart-v2/bsnes-ntsc-sgb2-echo-cache-replay.json`.

Each byte of the boot-time copy is now zeroed immediately after
it reaches its installed address. Both the full-page loop and the
partial final page perform the clear. The source was already marked
unavailable before promotion. Its copy range is disjoint from the
destination and from any sample data permitted on this path. The
ordinary IPL installation still handles uploads that overlap the
cache. The promotion and source clear finish within the existing
24-field deadline on both video regions.

The all-open bsnes restart regression checks for two sustained audible
passages with comparable levels and a quiet tail. The score starts at
delay 1, resizes to 8, and plays again 64 Game Boy fields after the
first request. The insertion leaves all existing checks in the uploaded
score runner active. Both plays stay audible on the corrected images.

| Profile | Previous first / replay peak | Corrected first / replay peak |
| --- | ---: | ---: |
| NTSC SGB1 | 12,952 / 247 | 259 / 235 |
| NTSC SGB2 | 14,085 / 258 | 259 / 236 |
| PAL SGB1 | 14,199 / 252 | 259 / 235 |
| PAL SGB2 | 14,134 / 236 | 257 / 236 |

All four previous images fail the same PCM check. The four corrected
images pass it and reproduce six paired chord key-ons with safe echo
latches in GBB. Mesen 2.1.1 reproduces the timed save-state replay of a
guard or mixer checkpoint on each board and region. The reports are under
`build-sgb-portable/echo-compound-v1/cleared-cache-v1/`. The PCM check
establishes consistent levels for this witness. Original-board waveform
and loudness remain open. All 14 selected GBB CTests pass, including the
large preload fallback, sound upload hooks, echo resize and restart.
Eight Mesen asset-order cases also pass, including the early resident
note before the cartridge uploads its score. ares v147 with the open
IPL passes cold boot, all eight input press and release pairs,
pixel-exact viewport replay and clean quit on the four profiles.
The initial ares run could not connect to Xvfb from the workspace
sandbox. The independent replay reports come from the rerun with
an isolated local Xvfb display outside that sandbox.

The all-row bsnes witness records 149 and 159 distinct updates in NTSC
and 178 and 174 in PAL after 650 settling fields, in SGB1 and SGB2 order.
All 180 samples per profile contain coherent frames. A control added
20 unused bytes to the old promotion program so its initial IPL upload
had the same length as the new one. The control produces the identical
180-field sequence on each profile. The observed bsnes cadence changes
between the unpadded and new images therefore follow startup phase.
Mesen shows variation across repeated cold launches of the same image
even with zero-filled RAM requested. A single Mesen capture is
insufficient to qualify small throughput changes.

```sh
python3 -B scripts/build_sgb_portable.py echo-cache-suite --region ntsc
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  echo-cache-suite sgb2 echo-cache-playback --uploaded-music echo-restart
```

##### Sample uploads into the previous echo ring

An authored cartridge plays a score with a 30 KiB echo ring starting at
`$8700`. It replaces the score and sends three sample chunks covering
packed RAM through `$89AF`. The new instrument points to nine BRR bytes
at `$88A0`, inside the previous ring. The cartridge SHA-256 is
`3e8e1ef85769bd87c96dd772b351416745a55fe8ad86820ed52e746f588e09f9`.

The upload path inhibits DSP echo writes when it enters the IPL. The
previous effect initialization cleared that inhibit at every return to
the descriptor mailbox, while the DSP could still be using the old
ring. DSP register traces identify that write before the next score's
ring setup. All four GBB profiles and all four Mesen 2.1.1 profiles
read nine zero bytes at the sample address with the previous firmware.
The players still issue the requested key-ons with the damaged data,
so counting notes alone misses this defect.

Effect initialization now unmutes the DSP with echo writeback inhibited.
The existing score configuration and ring guard control when writeback
resumes. All eight corrected runs retain `A3445566778899AABB`. Mesen
also observes the opening note and all three notes that use the new
sample on both boards in both regions. The initial GBB NTSC SGB1
report missed the replacement key-ons because its general-purpose trace
filled with host upload events before the second play. The audio RAM
still held the intended score and directory, and the SPC reported all
four notes. The key-only trace recovered the three missing key-ons.
The probe now uses a bounded note trace that retains voice pitch,
sample, envelope and key writes throughout the upload. The GBB and Mesen
contracts both check the four notes and the nine audio RAM bytes.

The focused GBB sound hooks, upload ordering, echo resize and restart
selection passes all 14 cases. All-open bsnes also passes the two-play
PCM witness on each profile. Mesen reproduces the timed DSP writes after
restoring a guard or mixer checkpoint on all four profiles. ares v147
with the open IPL cold boots and passes all eight inputs, pixel-exact
viewport replay and clean shutdown on both boards and regions.

The before/after reports are in
`build-sgb-portable/echo-compound-v1/descriptor-echo-inhibit-v1/`.
Run the probe with each region's images and model. The same commands
with the previous images produce a failing report.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py echo-upload-ntsc --firmware-only --region ntsc
python3 -B scripts/probe_sgb_asset_order.py echo-upload-ntsc echo-upload-gbb.json \
  --trace "$trace" --model sgb1 --order echo-overlap --require-match
python3 -B scripts/probe_sgb_asset_order.py echo-upload-ntsc echo-upload-mesen.json \
  --mesen /path/to/Mesen --model sgb1 --region ntsc --order echo-overlap --require-match
```

##### Rapid uploads during the cache promotion

The all-open bsnes qualification of `cd79f7a` finds two silent NTSC
SGB1 cases, `asset-stream-rapid` and `asset-stream-capacity-rapid`.
They pass at `2c2b6c9` and `d759486` on the same core and cartridges,
and still fail at `0d3ce15`.

| Cartridge | SHA-256 |
| --- | --- |
| `uploaded-music-asset-stream-rapid.gb` | `b6c840627658dfd45c021bf6939c3945e7a91f9e75f77b054c259bc0fe40e7b2` |
| `uploaded-music-asset-stream-capacity-rapid.gb` | `8697f8744818055923ff5b73c9a8b2ab637600ba1a0f68c37e08d898ed01fe74` |

On the short stream, GBB records the same first two screen commands
before and after the cache clear change. The old build consumes the
third at master clock 34,841,090, while the newer one consumes it at
37,407,830. The saved sample extent stops at `$81F8` instead of `$8206`.
The driver rejects the missing sample continuation with status `E2`
and publishes no key-ons. The capacity witness also loses sample
data and reports `E2`.

A control keeps the shorter copy routine and pads it to the same boot
upload length as the clearing routine. Both rapid cases still play.
Removing the clear also brings back the loud echo transient. The
failure follows the longer promotion while the cartridge sends data.
The host now starts promotion when the first valid queued SOUND needs
the score driver. Earlier data screens share an uninterrupted IPL
session, and the queued SOUND waits for the IPL return and descriptor
handshake. The cache is still cleared during promotion. If uploaded
sample data has already reached the cache, the existing incremental
installer supplies the driver instead. The same test records DSP
pitch, source and envelope, and checks delivery of all four screens.
It fails with `0d3ce15` on NTSC SGB1 because it observes zero notes.
The patch and before/after reports are under
`descriptor-echo-inhibit-v1/rapid-bsnes/` and
`descriptor-echo-inhibit-v1/rapid-gbb/`.

All 20 targeted bsnes checks pass with `b7fbd37`, covering the two
rapid streams, the six-field score bank, echo restart and simultaneous
effects on each profile. Mesen retains the uploaded BRR marker and
plays all four expected notes in the echo-overlap test on each profile.
It also plays all three expected pitches and uses the expected sample
sources in all eight rapid-stream runs. The large allocation fallback,
staged sparse catalog and malformed six-field score checks pass in
all 12 additional bsnes runs.
ares v147 passes cold boot, eight inputs, pixel-exact viewport replay
and clean shutdown on both boards in both regions. All six focused GBB
CTest contracts pass, including the expanded asset-order test. Six
unchanged GBB CPU, DSP and SGB host contracts also pass in the ASan/UBSan
build with leak detection disabled. All-open bsnes produces 180 coherent
viewport samples per profile. Its distinct updates remain at 149/159
in NTSC and 178/174 in PAL, in board order. The four fresh-process battery
stages pass on each profile. The exported GBB cable witness passes the
disconnected SGB1 control and both SGB2 clock directions, including
mid-byte replay, in both regions. The full exact-image suite has a
separate checkpoint under `deferred-promotion-trial/qualification-b7fbd37/`.

The wider qualification exposes a first-play latency regression in
`b7fbd37`. On NTSC SGB1, the cleared-cache `cd79f7a` archive passes
the existing `repeat-shared-11`, `repeat-shared-21` and `stop` PCM
checks on all-open bsnes. The first `b7fbd37` NTSC shard fails those
same checks. The `3a3fb21` archive independently fails all three
shared-repeat checks in the focused comparison against
`phrase-loop-shared-v2`. In repeat 1/1, the elapsed audible window
falls from 75,776 to 60,416 stereo frames at 48 kHz. The GBB traces
consume the play and stop packets at the same guest frames, 59 and
159. First key-on moves from 1,842 to 12,019 PCM frames after the play
packet at the GBB diagnostic sample rate, and the score produces 30
key-ons instead of 37. The requested stop still occurs at the
expected frame. These observations locate the gap in first-play
installation latency and separate it from repeat interpretation.

The failing qualification output and the paired reports in
`resident-brr-trial/shared-repeat-checkpoint/` retain the original
threshold and the unchanged cartridge hashes. The latency fix needs
to preserve capture of the rapid upload screens and keep retired
cache data out of active echo. The local `3a3fb21` archives are
available for playback and focused qualification. They still have
an open first-play compatibility regression.

The shorter `stop` cartridge also reproduces on `3a3fb21`. In GBB
`cd79f7a` consumes the play command at guest frame 40, keys on at
PCM frame 51,362, and consumes stop at guest frame 52. The deferred
build consumes play at guest frame 40 and stop at frame 60 while
producing zero score key-ons. The two traces retain the same
cartridge hash `5cc4d1c1abd671dc71981077f89a82991a18d248f980eee0539b49fdd48e66d2`.
Both original board programs in NTSC Mesen produce the two requested
pitches 1068 and 1132 on that cartridge. A local control removes the
retired-cache clear from promotion. It restores the repeat 1/1 PCM span and keeps the rapid
stream audible, but `stop` still fails and the echo restart peaks
diverge to 13,986 and 485. The control demonstrates that shortening
the copy alone does not repair all first-play cases. Its patch and
reports are under `resident-brr-trial/promotion-budget/`.

An idle-promotion trial starts the copy after the existing
eight-field screen-capture budget has elapsed with no transfer in
progress. It restores the repeat 1/1 check but leaves the short stop
case silent and loses the short rapid sample stream. A fixed quiet
period therefore does not reliably separate a completed upload
sequence from one with more data coming. The isolated patch and
results are under `promotion-budget/idle-window/`.

Preloading the extension at its executable address during cold boot
removes that block from the first-play copy. This separate trial
still fails the NTSC SGB1 short stop and repeat 1/1 checks while
retaining the short rapid stream. Its patch and reports are under
`promotion-budget/preload-extension/`. The remaining copy of the
main player still occupies the SPC during the initial request.

#### Cooperative score-driver promotion

`1a0c3cf` starts the copy once a validated upload supplies a score.
The host can still capture another screen while the SPC is copying.
When a sound screen is ready, the host requests a yield through port
0. The SPC finishes its current 256-byte page, reports a yield on
port 2, and returns to the IPL. The cursor stays in the copier's RAM
because IPL clears its direct-page scratch. The host can then upload
the screen and resume the copy. A complete copy reports a different
status before the IPL advertises `AA/BB`. The copier clears each source
byte as it moves it, which keeps the retired code out of the first
large echo ring. The existing installer handles uploads that occupy
the cache range.

The native short-score test requires the first voice 2 note to key on
between delivery of the play and stop commands. The same test fails
against `3a3fb21` on NTSC SGB1 and passes on all four `1a0c3cf` profiles.
In the recorded NTSC SGB1 control, play arrives at PCM sample 47,370,
the 1068 pitch keys on at 51,432, and stop arrives at 53,615. The
capacity witness publishes three yield statuses and one completion
before it plays pitches 1602, 1698, and 1800 from sources 4, 5, and 5.
The traces use independently authored cartridges. The earlier
prototype reports and the production archive qualification are in
`build-sgb-portable/cooperative-promotion-v2/`.

Mesen 2.1.1 restores a save taken after the first yield status, before
the SNES starts the waiting screen upload. In NTSC the saved page
cursors are 22 and 25, and in PAL they are 22 and 24, in board order.
All four replays reproduce 101 timed writes, including the two remaining
yields, the completion status, and the three expected pitch and source
pairs. The replay is limited to 96 fields on either side of the restore.
The checker verifies execution from the open IPL's reset vector and
the selected region's timing. Reports are in `exact-platform/`.

The exact archive images pass 40 focused all-open bsnes sound checks.
Each profile runs the short stop, the three shared-repeat schedules,
both rapid streams, both six-frame score banks, and the two echo cases.
Stock bsnes in NTSC also passes the short stop and rapid capacity cases
on both boards. The 24 native GBB contracts pass, as does the separate
cartridge-owned audio handoff test. The shared-memory serial witness
passes for both regions. ares v147 cold boots, accepts all eight inputs,
replays the viewport, and quits on all four profiles with the open IPL.
Mesen also replays the separate live-effect witness on all four profiles.
The first PAL SGB1 live-effect attempt reaches the runner's time limit.
An identical witness with a longer wall-clock limit passes.

Each all-row bsnes cadence sample contains 180 coherent images. After
650 settling fields, the counts of distinct updates out of 179 are
142/154 in NTSC and 176/177 in PAL, in board order. The four fresh-process
battery stages pass on every profile. These observations leave the full
804-case-per-region run, native hardware, and exact title timing and
mixing as separate qualification work.

Twelve additional bsnes checks pass for the full documented sample
range, malformed rapid samples and staged sparse catalog across the
four profiles. The six ASan/UBSan contracts cover the native SGB host,
sound mixer, audio host and replacement IPL. Leak detection was
disabled. The palette and qualification-runner unit tests pass 14/14 and
13/13. The full inventory timed out on the first SGB1 effect sweep in
each region under concurrent load. The isolated rerun keeps the same
firmware and assertions and passes all 75 observations on each of the
four profiles. The original timeout logs and successful reruns remain
available. Configured builds also pass the authored decimal palette
alias and override checks on both boards in both regions. The replay,
palette, effect and battery reports are under `exact-platform/`.

Four caller-owned cartridges also pass the bounded startup, input,
viewport-change and audible-output smoke sequence on the exact images
in both regions and on both boards. The 16 reports cover Kirby's Dream
Land 2, Donkey Kong v1.1, Street Fighter II, and Harvest Moon GB. They
record cartridge hashes and output measurements in
`exact-platform/cartridges/`.

##### Retiring the cache after a large sample preload

The cache starts at `$A000`. A preload of `$4400` packed bytes reaches
`$A1B0`, so the host must install the score driver from the SNES ROM.
That path previously left the cache bytes above the occupied sample
range in audio RAM. The first large echo can read the remaining bytes.
The authored regression keeps a nonzero BRR marker just below `$A1B0`
and requests the same three-note score twice. The fixture checks both
note sequences, the maximum PCM level, and the complete packed sample
range including the marker. It spaces the two requests 96 GB fields
apart to allow the incremental installer to finish the first score.
The authored cartridge SHA-256 is
`a261e0451b42eb8cf75be8ac5ad30dc0aac7ac16109384edec6d0f8f09a1cb3a`.

The fallback uploads a short SPC routine to the copier's former RAM
area. It clears the unused cache range before entering the score driver.
The bounds come from the current packed sample end and the length of
the boot cache. The routine preserves an unaligned sample end, stops
before the first byte beyond the cache, and handles an empty range.
The normal relocated-driver path still clears each source byte during
promotion. The fallback's readiness budget covers the extra cleanup
time and the normal driver handshake.

The four preceding profiles reach peaks of 10,696–10,889 in the
native replay. With cleanup, all four keep the full note sequence and
packed RAM marker, and stay below the regression's peak bound of 512.
The matched GBB results are under `fallback-echo-complete.log` in the
cooperative promotion checkpoint. The same build passes 16 separate
all-open bsnes checks for short playback, rapid sample uploads, the full
sample address range and echo restart. The 64-field exploratory version of
the preload probe provides separate bsnes before and after PCM peak
measurements, with peaks falling from 12,043–13,495 to 246–247 across
the four profiles. This shorter version does not assert completion of
each passage. See `cache-fallback-build6/bsnes-echo-preload.log`.

With the same 96-field fixture used by the native regression, bsnes
observes both audible passages on each exact archive image. This table
shows peak sample magnitude after the startup cue.

| Profile | First passage, before → after | Second passage, before → after |
| --- | ---: | ---: |
| NTSC SGB1 | 13,193 → 279 | 210 → 210 |
| NTSC SGB2 | 13,501 → 278 | 212 → 212 |
| PAL SGB1 | 12,338 → 287 | 211 → 211 |
| PAL SGB2 | 13,480 → 288 | 212 → 212 |

The first passage begins about 5,120–6,144 frames later at the core's
48 kHz sample rate because of the one-time cleanup. The second passage
keeps its original first audible block on every profile. These are
1,024-frame PCM analysis blocks. They do not measure key-on timing.
See `cache-fallback-build6/bsnes-echo-complete.log` for the measurements.

The exact `3185950` packages also pass startup, input and viewport state
replay in ares v147 and the page-copy yield replay in Mesen 2.1.1 on both
boards and in both regions. Both engines use the open IPL. The new
first-play and fallback echo CTest selection passes 8/8. The broad bsnes
checkpoint remains bound to the exact regional manifest, with reports
under `qualify-3185950-ntsc/` and `qualify-3185950-pal/`.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_(fallback_echo|first_play)_'
```

##### Keeping the score cache above sample preloads

The 64-field replay of the `$4400`-byte preload exposes a first-play delay
in `3185950`. The first request plays two of its three notes and the
replay interrupts it. The second request plays all three. This occurs on
both boards in NTSC and PAL. The host has to install the score driver
from ROM because the preload has overwritten the start of the boot cache.

The builder now fits the cache's page-aligned start as high as possible
below `$FF00`. It supplies the same page number to the SNES loader and
the SPC copier and checks that the cache fits above the installed player.
The current image occupies `$CB00–$FE6E`, up from `$A000–$D36E`.
Packed samples grow up from `$5DB0`. The cache survives up to `$6D50`
packed bytes, up from `$4250`. Promotion still clears the copied bytes
before it arms echo, and the sample allocator keeps its existing bounds.

The 64-field cartridge `uploaded-music-echo-preload-replay.gb` has SHA-256
`324ef464eb1a8a36d8d7d38e469bf4662731b9ff64f242871e9eb48e88e6da02`.
The expanded fallback control `uploaded-music-echo-preload-fallback.gb`
preloads `$6E00` bytes through `$CBAF` and requests a replay after 96 fields.
Its SHA-256 is
`6d2f40450336c9db8fdfddcc3e20da1ebdbbc01f977f0dc4815d6de76100f60c`.
The 64-field fixture improves from five to six key-ons in GBB on each
profile. All-open bsnes changes from one contiguous audible interval to
two sustained passages with peaks of 278–288 and 212–213. Both revisions
pass the 96-field control in bsnes and GBB. The GBB regression checks
each request's three key-ons, PCM magnitude and every packed byte. The
larger preload still exercises incremental installation.
That path still has a first-play cost. This change keeps more uploads
below its threshold and leaves short-cadence behavior above it open.

The full native first-play and preload selection passes 12/12. The
expanded cache-overlap sample and instrument test passes on all four
profiles. The 14 palette build checks and 13 qualification-runner
checks pass. ares v147 completes cold boot, all eight inputs,
pixel-exact viewport replay and quit with the open IPL on all four.
Mesen 2.1.1 reproduces the same 101 timed writes and the final two yields
on all four. This host's ordinary Mesen launch aborts with `std::bad_cast`
before executing the guest on both the old and new builds. Preloading
the system `libstdc++.so.6` and using a fresh .NET bundle directory
allows all four replays. The emulator process logs retain both results.

```sh
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
LD_PRELOAD=/lib/x86_64-linux-gnu/libstdc++.so.6 \
DOTNET_BUNDLE_EXTRACT_BASE_DIR="$scratch/bundle" SDL_VIDEODRIVER=dummy \
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  "$root/suite-ntsc" sgb1 "$scratch/replay" --open-ipl --promotion-replay --timeout 200
```

GBB reproduces the linked transfer and mid-byte replay for both clock
owners in NTSC and PAL. The all-open bsnes checker samples 180 coherent
fields per profile. Its complete counter sequences match the preceding
archives, with 142/154 distinct updates in NTSC and 176/177 in PAL.
The 808-case per-region matrix for the initial `1d695ee` witness inventory
has separate checkpoints at `qualify-1d695ee-ntsc/` and
`qualify-1d695ee-pal/`. Neither physical SGB hardware nor every emulator
configuration has been qualified.

##### Six-field transfers across the full sample bank

The `asset-stream-capacity-full-rapid` witness keeps the existing
16-field control and reduces each inter-upload wait in a separate
cartridge to six Game Boy fields. It still performs the scheduled LCD
restart and two-field settle per screen. Its SHA-256 is
`eada813710baefffe87d624aa37cb475b025482ea5fd73de640379b810f41688`.
GBB verifies the relocated 41,296-byte band byte for byte, the sample
directory addresses, the three pitches 1602/1698/1800 and their source
and envelope settings. Both controls pass on each board and in both
regions using the `1d695ee` firmware. All-open bsnes also observes
audible playback and a silent tail on all four six-field runs.
This covers the full documented
sample address range in the authored sequence. It leaves faster game
schedules and the latency of subsequent playback above the cache
boundary open. Results and generated suites are in `full-bank-cadence/`
beside the archives. The expanded inventory has 810 cases per region and
uses the same seven firmware images. Suite manifest SHA-256 values are
`b0332fd4d56962e1e455035e89e3e40e4ecdc717a2bbec9c8ab26d48b6e8b3ed`
for NTSC and
`cf8bf250a33add0d5277c7fdc85f7a5d1de7b506a701bff7c282b045c142c2a8`
for PAL.

##### Installing the score extension at boot

With a `$7900`-byte sample preload and 64-field replay, `1d695ee`
plays only two notes before the second request on both boards in both
regions. The first play requires an incremental transfer of both driver
blocks. The boot installer can load the extension at `$5000`, where
the resident driver and admitted data do not write. The remaining
boot cache is the `$2900`-byte main player at `$D600–$FEFF`.
It tolerates up to `$7850` packed bytes. A `$7900` preload still
crosses the cache start and forces incremental main-player upload.
The host skips the already installed extension only while its ownership
flag is valid. An external program or failure clears the flag and leaves
the complete reinstall path available. The smaller cache also leaves a
shorter potentially dirty echo range after use.

The fallback fixture SHA-256 is
`e6695c5ab02dfa9083ca83d66ba2b856cbe2d227349ed314fb76ef357becb385`.
The four GBB profiles now key on three notes after each play, retain
all `$7900` packed bytes and produce PCM peaks of 266–270. All 13
selected native echo, first-play and sound-hook contracts pass. Mesen
restores all 101 timed writes for the independent mid-promotion replay
on both boards and in both regions. A separate Mesen trace for the
`$7900` preload improves from one to four passing profiles. The old PAL
SGB2 schedule already produces all six notes in Mesen. The short-stop,
shared-repeat, rapid-capacity, full rapid-capacity and smaller-preload
replay witnesses pass in bsnes, for 20 runs total. The short restart gap makes the two
fallback passages contiguous under bsnes's generic 8,192-sample grouping
rule. All four bsnes fallback runs pass the explicit peak, total audible
span and quiet-tail checks. The fallback's key-on and sample preservation
checks use GBB and Mesen, which can resolve individual notes.
The bsnes 180-field all-row sample stays pixel-coherent on all four
profiles, with 141/156 distinct updates in NTSC and 176/178 in PAL.
All four ares v147 runs with the open IPL complete startup, eight
button checks, state replay and clean quit. The reports are in
`boot-extension-trial/`. Its full suite manifest hashes are
`f194adcbe94086f32f5744ec055959576e938132f0593a10b7b15c7538a3c7b8`
for NTSC and
`11c8cf8f2703081805d186146cbe4ad5251dbb61b8df46f274e80aefff699074`
for PAL. The 812-case regional matrix has separate resumable
checkpoints at `qualify-bd7dbe7-ntsc/` and `qualify-bd7dbe7-pal/`.

```sh
checkpoint=build-sgb-portable/cooperative-promotion-v2
root="$checkpoint/boot-extension-trial"
core=build-sgb-portable/open-ipl-reset-vector-bsnes/bsnes_libretro.so
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$root/final-ntsc" sgb1 \
  rapid-fallback --uploaded-music echo-preload-fallback-rapid
python3 -B scripts/probe_sgb_asset_order.py "$root/final-ntsc" fallback-gbb.json \
  --trace build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace \
  --model sgb1 --order echo-preload-fallback-rapid --require-match
python3 -B scripts/probe_sgb_asset_order.py "$root/final-ntsc" fallback-mesen.json \
  --mesen /path/to/Mesen --model sgb1 --region ntsc \
  --order echo-preload-fallback-rapid --require-match
python3 -B scripts/check_sgb_portable_suite.py "$core" "$root/final-ntsc" \
  "$checkpoint/qualify-bd7dbe7-ntsc" --jobs 2 --resume
```

Run the probe with each board and regional image. All eight GBB and Mesen
reports record pitches 1068, 1132 and 1199 twice and verify all packed
sample bytes. These reports retain image hashes and DSP observations.
The local Linux Mesen 2.1.1 package required the system `libstdc++.so.6`
in `LD_PRELOAD` and a fresh `DOTNET_BUNDLE_EXTRACT_BASE_DIR` for these runs.
Both `$C573` and `$C576` also execute the authored SPC takeover program in
ares v147 on all four profiles. The 16 fresh-process bsnes battery stages,
six stock bsnes NTSC audio checks and 16 sampled local-cartridge startup,
input, viewport and audibility runs pass on the same images.

##### Shorter replay after the fall back to IPL

The 56-field witness changes only the wait between the two play requests
of the `$7900` preload control. Its SHA-256 is
`b771e94eac9b2428b4b151780ab067b00e1a776b740e4b49dbfd23e0abb16cc9`.
With the earlier eight-byte poll slices the second request arrives
before the first passage's third note. GBB and Mesen observe five key-ons
on both boards in both regions. A twelve-byte trial is sufficient in PAL
in GBB and still misses the note on both NTSC boards. Sixteen-byte slices
let the first passage complete on all four profiles in GBB and Mesen.
Each slice still returns to the host poll and acknowledges each IPL byte.
The addressing and handoff protocol stay the same.

An independent GBB sweep with `$9FB0` packed bytes also completes both
passages on all four profiles. That sweep uses a one-unit echo delay
to fit above the occupied sample band. The old firmware passes its
64-field control and the sixteen-byte trial passes at 56 fields. Both
runs compare every packed byte. The existing six-field stream at the
full `$A150` capacity remains a separate transfer test. The regression
suite keeps the 64-field control and adds the shorter case for each
board. Each bsnes PCM check retains the original peak and quiet-tail
bounds. The 56-field case accounts for the shorter span between play
requests. The observed audible spans are 34,816–36,864 output samples,
and the peaks are 273–275 across the four profiles. DSP-level key-on and
sample data checks use GBB and Mesen.
Reports are under `fallback-slice-trial/` beside `boot-extension-trial/`.
The 180-field all-row cadence samples reproduce every counter from the
preceding build in bsnes, with 141/156 distinct updates in NTSC and
176/178 in PAL. ares v147 passes startup, all eight buttons and
viewport replay on all four profiles with the open IPL. Mesen also
reproduces all 101 timed writes after restoring the page copier on all
four profiles. All-open bsnes passes split assets, rapid score banks,
the six-field capacity stream and both fallback replays on each profile.
The new suite expands the matrix to 814 cases per region.
Its resumable runs are `qualify-62ba9e2-ntsc/` and `qualify-62ba9e2-pal/`.
Suite manifest SHA-256 values are
`30f4feac3cae29dc6e926ad3d8f355e8b25b2ba6c68f4585003611ee90f10a83`
for NTSC and
`b57449a89a5c52f1e472d2f90afd825fe283c4b21db7bcc6af5a9d6b8ec5308b`
for PAL. The preceding 812-case checkpoints were stopped when the
firmware changed, after 64 NTSC and 31 PAL passes with zero failures.

```sh
checkpoint=build-sgb-portable/cooperative-promotion-v2
suite="$checkpoint/fallback-slice-trial/qualified-16-ntsc"
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_fallback_echo_56_'
python3 -B scripts/probe_sgb_asset_order.py "$suite" fallback-56.json \
  --mesen /path/to/Mesen --model sgb1 --region ntsc \
  --order echo-preload-fallback-56 --require-match
python3 -B scripts/check_sgb_portable_suite.py /path/to/bsnes_libretro.so "$suite" \
  "$checkpoint/qualify-62ba9e2-ntsc" --jobs 2 --resume
```

##### Acknowledging main-player bytes inside the slice

At 48 guest fields between play requests, all four `62ba9e2` profiles
play five of six authored notes in GBB. The `$7900` packed sample band
has already overwritten the boot cache. The main player's upload loop
now waits for the IPL byte acknowledgment in place. It keeps its
16-byte slice, timeout and failure path. The rest of the installer still
uses the common byte helper.

The 48-field cartridge SHA-256 is
`5615f27d251e69ee636cb2938c7b7e2198b8b9cf9c647b7ad29c6ffbbc43ee8e`.
GBB's NTSC SGB1 trace sees the same play requests at PCM sample indices
179,417 and 204,528. The first and last byte of the `$2900`-byte main
player's transfer move from 179,429–195,829 to 179,429–191,398.
The first note moves from 200,187 to 195,665. The third note now starts
at 203,934, before the second request. All four profiles in GBB and Mesen
play six notes and retain every packed sample byte. The bus trace retains the
handshake interval, cartridge and program hashes, and authored key-ons
in `fallback-transfer-loop-trial/timing-ntsc-sgb1.json`.
All-open bsnes passes the rapid score bank, six-field full sample bank
and 48-field replay on each profile. The 48-field case has audible spans
of 35,840–36,864 output samples and peaks of 273–276. Its silent tail
also passes. The four ares v147 runs with the open IPL boot, replay every
controller button and restore the viewport with clean quit. The four
Mesen runs each reproduce all 101 timed writes after restoring the page
copier. The bsnes all-row witness repeats the preceding 180 counters
exactly in each profile. The four fresh-process battery stages pass on
each profile in all-open bsnes.
Stock bsnes also passes all 12 smoke checks. On both NTSC boards the
checks cover early stop, the 48-field replay and the six-field full sample
bank. On both PAL boards they cover the viewport, all eight buttons,
early stop and the 48-field replay. Stock bsnes uses its built-in boot
resources in these runs. The 21 focused GBB contracts pass, as do the
14 palette build checks and 13 qualification-runner checks. Both
regional GBB builds also pass all ten pinned paired-startup timing cases
with the existing two-pulse bound. The five ASan/UBSan core contracts
for SGB host, serial, the IPL, the APU engine and DSP timing pass with
`halt_on_error=1` and leak detection disabled.
The 48-field GBB sweep with `$9FB0` packed bytes completes both passages
and preserves every packed byte on all four profiles. Three earlier
profiles played five notes. PAL SGB2 produced its third note 11 PCM
samples after the second request, which missed the timing assertion.
This sweep uses the one-unit echo delay of the larger 56-field control.

A 40-field exploratory replay keeps the same `$7900` samples and
changes only the interval between play requests from the 48-field
fixture. It has SHA-256
`44fb0f200f91d1697dd7386e19bbd743b60b233223328112804482cb3ee1804a`.
All four `4fc0875` controls produce two notes followed by three
notes after reselect. Using 32 bytes per polling slice moves the
first note earlier by 1,988–2,370 output sample frames in GBB.
Both passes through the fixture still yield five key-ons and leave
every packed byte intact. The longer slice therefore stays outside
the production path. The matched reports and patch are in
`cooperative-promotion-v2/fallback-poll-slice-32-trial/`.
A 64-byte trial fits the third note in both SGB2 profiles, narrowly
ahead of reselect. Both SGB1 profiles still omit it. All four retain
the packed sample bytes. The exact results in
`cooperative-promotion-v2/fallback-poll-slice-64-trial/` show why a
larger slice alone is insufficient for this witness.

A 128-byte trial produces six key-ons in GBB on every profile. On
NTSC and PAL SGB1, the first passage's third note still arrives 39
and 19 output samples after the second request. Unrolling the
retired-cache clear from eight to sixteen bytes saves 51–57 output
samples. With both changes, the third note leads the request by
16, 387, 37 and 280 samples, in NTSC SGB1, NTSC SGB2, PAL SGB1
and PAL SGB2 order. The packed sample bytes remain intact.

Mesen 2.1.1 still produces five key-ons on NTSC SGB1 with the same
firmware and same 40-field cartridge. The other three Mesen profiles
play all six notes and retain their sample data. The candidate also
passes sixteen all-open bsnes controls covering early stop, the
48-field replay, and six-field score and full-capacity sample uploads.
The longer slice and cache-clear change remain experimental because
the independent NTSC SGB1 check still fails. The patches, firmware
inventories and reports are under `fallback-poll-slice-128-trial/`,
`fallback-echo-clear-16-trial/` and `fallback-poll-slice-128-clear16-trial/`
in the cooperative promotion checkpoint.

A separate installer trial transfers two bytes per handshake by using
APU ports 1 and 2 as data and port 0 as the commit token. The SPC
acknowledges after both stores, and the host returns to the ordinary
IPL before publishing the score descriptor. It uses separate 8-bit
port writes. [SNES APU port protocol and write restrictions](https://snes.nesdev.org/wiki/S-SMP#Registers).
With a 64-byte polling slice, first key-on moves earlier by 2,732–3,283
GBB output samples compared with this transport's 16-byte slice.
All eight GBB and Mesen 64-byte runs still omit one note, and the
packed sample bytes remain intact. The pairing protocol stays outside
production. Both patches, their hashes and the exact 40-field runs
are under `cooperative-promotion-v2/fallback-port-pair-trial/`.

##### Reusing the untouched part of the driver cache

Packed samples grow toward the cached program. The firmware now tracks
the highest affected cache page, rounding up any partial page. The
latest sample extent alone is insufficient because a later shorter
upload does not restore overwritten bytes. At first play, the IPL
restores that prefix directly to the program's executable address.
The existing page copier starts at the next page, moves the rest of
the program and clears the retired bytes. It never copies or clears
the page containing the end of the sample data. The ordinary full IPL
upload and exact-range cleanup still handle a wholly overwritten or
previously used cache, including after a cartridge-owned executable.

The 40-field cartridge crosses the cache by `$B0` bytes. The repair
sends one 256-byte page through the IPL and reuses the remaining forty
pages. On NTSC SGB1, the original trace produces two notes before the
second request at sample 194,365. The new trace produces the third note
at 191,154, 3,211 samples before that request. GBB observes three notes
per request on all four profiles and preserves every packed sample byte.
Mesen also observes all six pitches and packed bytes on all four profiles.
Its note timestamps use SNES fields rather than GBB's output sample clock.

The first local trial demonstrated why completing the copy is insufficient
by itself. It reached cursor `$29`, then left the queued SOUND unserviced.
The finished implementation retains the deferred launch until the copier
publishes completion and the host sends the descriptor. The GBB regression
checks both play requests, all six notes in their corresponding intervals,
the PCM peak and every packed byte. The Mesen replay takes a save after
the first retained page has completed and compares port and DSP writes
through the rest of the copy and both passages.

```sh
checkpoint=build-sgb-portable/cooperative-promotion-v2/fallback-retained-cache-trial
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_fallback_echo_40_'
for region in ntsc pal; do
  for model in sgb1 sgb2; do
    python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
      "$checkpoint/suite-$region" "$model" "$checkpoint/replay-$region-$model" \
      --open-ipl --cache-suffix-replay --timeout 360
  done
done
```

Mesen replays 236–241 timed writes across the partial cache copy on all
four profiles. The separate full-copy witness also passes on both
boards in both regions, including its two remaining yields after restore.
The exact ares v147 images use the open IPL and pass the cold viewport,
eight button press and release pairs, save-state replay and clean quit
on all four profiles. The same firmware keeps all
180 viewport samples pixel coherent per profile in all-open bsnes.
After 250 settling fields, complete updates number 146/152 in NTSC
and 175/176 in PAL, in board order. GBB repeats the byte-exact link
replay with either SGB2 clock owner in both regions. SGB1 reads the
disconnected line in both cases.

All 24 focused all-open bsnes runs pass. Each profile checks startup,
short stop, the 48-field replay, full-capacity rapid uploads, ordinary
SOU_TRN execution, and the same 40-field cartridge used by GBB and Mesen.
The 40-field PCM peak remains 269–274 across the four runs. Its bsnes
reports use the existing replay checker with the shorter cartridge in
the 48-field fixture slot. The report's cartridge hash identifies the
40-field input. The GBB and Mesen checks independently verify note order.

Stock bsnes also passes all 16 fresh-process MBC1 battery stages and
all 12 timer-only MBC3 stages on these exact firmware images. The
five ASan/UBSan core checks pass with `halt_on_error=1` and leak detection
disabled. They cover SGB host, serial, the replacement IPL, the APU
engine and DSP timing. All 45 focused native contracts pass, including
the four board/region instances of the 40-field replay. The native run
is recorded in `fallback-retained-cache-trial/native.log`.

The exact full-suite manifests hash to
`1b048cc9b88c221a2b1a97a71a359589e13941330d13f7df72e9e5439097dc62`
in NTSC and `c0829ff1283390df3fb64c52e046cc5209899158515ebf60c21f8bf1b2d14a20`
in PAL. Their 816-case-per-region runs use `qualify-62a4775-ntsc/`
and `qualify-62a4775-pal/` in the same checkpoint.

The matched traces, trial patches and exact suite manifests remain under
`fallback-retained-cache-trial/`. The timing experiment uses only
independently authored sample and score data.

A separate GBB sweep checks a preload ending at the cache start,
one byte into it, one full page in, one byte into the second page,
and the last two sizes of the documented sample band. The preload
sizes are `$7850`, `$7851`, `$7950`, `$7951`, `$A14F` and `$A150`.
All 24 cases play three expected notes per request at a 96-guest-field
interval and preserve every packed byte on both boards and regions.
With one echo unit, the observed PCM peaks are 325 for the four page
cases and 318 for both capacity cases. The last sample chunk shares
its screen with the score in the two capacity cases to fit the
fixture's twelve-command limit. An earlier separate-screen generator
attempt reached that limit before running the emulator. The scripts
and exact cartridge/program hashes are under `fallback-retained-cache-trial/`
in `cache-page-boundary-contract.*` and `cache-full-boundary-*`.

##### Preparing the score driver before the first play

The authored near-capacity and full-capacity witnesses send 40,880
and 41,296 sample bytes, a score, and two play requests separated by
40 guest fields. The earlier portable firmware waits for the first
play to restore the missing SPC program. Both NTSC boards miss the
third note before replay with each preload. The NTSC SGB2 near-capacity
case does play its third note, 106 PCM frames after the replay request.
Both PAL boards complete both passages.

The local original programs take until SNES fields 690–761 to reach
the first request with these cartridges in Mesen 2.1.1. The initial
650-field comparison therefore ended too early. Both originals play
all six notes on the full-capacity cartridge. SGB1 also plays all six
near capacity. The original SGB2 produces only the first of the six
authored notes on that cartridge. This is a separate reference
observation. It does not define the portable player's expected
output. Only the authored cartridge's requests and voice 2 notes
are recorded.

The portable host begins replacing the overwritten main-player bytes
as soon as a complete score and samples have been admitted and the
boot-installed driver extension is available. The SPC stays in IPL
until playback is requested. An accepted SOU_TRN list can take over
at the next IPL block header, and the same check serves the callable
sound hook. A partial cached suffix still uses the existing SPC
copier. Restoring those bytes early reduces the first-note delay
without changing the score clock or the IPL handshake. Moving the
same ROM reads to the FastROM mirror alone did not resolve the NTSC
failures.

GBB verifies the exact three pitches before and after each request
and compares every packed byte. All eight board, region and preload
combinations pass. Their PCM peak is 318. Mesen runs marked versions
of the same cartridges with the open IPL and independently checks
the six key-ons and packed bytes. The two NTSC SGB1 first notes move
from field 392 to fields 369 and 370. The two SGB2 first notes move
from 400 and 401 to 377 and 378, respectively. All eight cases pass
in Mesen. Both GBB images also execute a changed score received
six or twelve guest fields after the first score, across both boards
and regions. The replacement score's first pitch distinguishes it
from the abandoned score.

After saving within the retained-suffix copy, Mesen restores all 241
timed writes and the same six notes on each board and in each region.
The checkpoint now occurs during the lead-in to the first play. The
192-field observation window includes both passages, where the old
96-field window ended after one to three notes. The clock comparison
and six-note assertion are the same.

Ares v147 passes cold boot, all eight forwarded inputs, palette
change and viewport replay on all four profiles with these images.
The checker launches a temporary copy of the exact program so
ares's save slot goes to scratch space. A slot in the NTSC suite
was detected by the strict inventory check. After moving the
test to a scratch copy, the suite inventory verifies again.
All 16 fresh-process MBC1 save stages pass. The first PAL SGB1 run
lost its X11 connection. The retry on a fresh display passes all
four stages. The authored effects also pass mute, unmute, stop and
audible save-state restoration on the exact new images.
GBB also passes the disconnect control, both SGB2 clock directions
and byte-exact replay across a queued viewport DMA for both regions.
The all-open bsnes witness checks 180 complete 18-row pictures per
profile. The number of distinct updates after 250 settling fields
is 146/152 for NTSC and 174/176 for PAL, in board order. The exact
regional suite manifest hashes are
`9dff6b3686278214d86629f689f272ed1c4b17dc7c79d0d1d4fbb8010e898041`
and `469b8fa6c96dcbbf3d41a9339dbd03a1f012be77cd47503771784d7a61cb25bf`.
All 28 targeted bsnes checks pass, covering the viewport, startup,
drawing, ordinary sound transfers, both new replays and the six-field
full-capacity upload. The generated broad inventory contains 820
cases per region. Its resumable runs are
`cooperative-promotion-v2/qualify-f8f2d14-ntsc/` and
`qualify-f8f2d14-pal/`. The superseded `d25c088` qualification
stopped at 105 of 816 in NTSC and 98 of 816 in PAL with no failures.
The five ASan/UBSan core contracts also pass, covering the host,
link, IPL, APU engine and DSP timing with halt on error enabled
and leak detection disabled.
The 55-test native selection passes, including all eight capacity
replay contracts and the existing first-play, resident and cartridge
upload, cache fallback, asset-order and catalog controls.

The two unmarked cartridges hash to
`94b19bf5560d129d13e50ebb9e5f5306d4d7e3180f6420ee8a8fea8eeac1ce21`
and `bb21fe399f73a48c2aecd5ca8da576b6a81da1fdca44c3543e8e74a07dc06165`.
The 41,296-byte cartridge places the final sample chunk and score
in one screen to fit the fixture's twelve-command limit. Exact
inputs, bounded traces and rejected variants are recorded under
`cooperative-promotion-v2/full-cache-replay-delay/` and
`cooperative-promotion-v2/full-cache-prefetch-trial/` in
`build-sgb-portable/`.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_fallback_echo_.*capacity-40_'
core=build-sgb-portable/open-ipl-reset-vector-bsnes/bsnes_libretro.so
suite=build-sgb-portable/cooperative-promotion-v2/full-cache-prefetch-trial/final-ntsc
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$suite" sgb1 \
  full-capacity-replay --uploaded-music echo-preload-full-capacity-40
python3 -B scripts/check_sgb_portable_suite.py "$core" "$suite" \
  build-sgb-portable/cooperative-promotion-v2/qualify-f8f2d14-ntsc --resume --jobs 1
```

##### Preserving a waiting score after a rejected transfer

A well-framed SOU_TRN list can fail the host's score or asset bounds
check before any SPC port writes. The preflight uses the same descriptor
and region table that the waiting score will need for its first play.
The old path returns with that scratch state partly cleared or replaced.
With a 40,880-byte sample preload and a one-byte score replacement, the
previous score still produces three notes. The damaged descriptor allows
echo writes into its retained sample range. An armed catalog exposes a
second symptom. A source from the rejected list replaces the already
admitted source mask and leaves the score silent.

The host now rebuilds the waiting descriptor from the previously
admitted score and sample extents, packed region records and catalog
masks when semantic preflight rejects a list. It clears the provisional
masks before restoring the admitted slots. The rejection does not send
another IPL header or cancel the driver preparation. Structural failures
return before touching these records. Accepted lists still take the
ordinary handoff route.

| Authored preload without a catalog | GBB differing sample bytes before | Mesen 2.1.1 differing sample bytes before | Both after |
| --- | ---: | ---: | ---: |
| NTSC SGB1 | 798 | 825 | 0 |
| NTSC SGB2 | 799 | 819 | 0 |
| PAL SGB1 | 807 | 835 | 0 |
| PAL SGB2 | 807 | 822 | 0 |

The catalog variant lets the rejected screen name an extra source
before the truncated score. The restored score uses source 4 for all
three notes with pitches 1602, 1698 and 1800. The native contract also
checks the relocated source address in the DSP directory, the untouched
slot 5 and every packed byte. Mesen verifies the same three pitches and
source IDs on both boards in both regions with the open IPL. The
no-catalog test retains the three resident-instrument pitches and the
PCM peak check. The new native contract fails on all four preceding
images. The first attempted fix kept the packed sample data but passed
the sample start in place of the score end, leaving the score silent.
Both key-ons and packed bytes are necessary to catch that failure.
Removing only the mask clear leaves the no-catalog witness passing on
NTSC SGB1 and makes its catalog variant silent. This isolates the need
to clear provisional slots, independently of restoring the packed range.

| Authored cartridge | SHA-256 |
| --- | --- |
| Rejected score | `653361be02ff7d7a449068dc2b2c50b391a42cddb3fefca1a85b701d4433f70c` |
| Rejected score with an extra catalog slot | `f6d6389e9907edd07821d9259831717051f08ac3936d5e52771601c31a545e04` |

The exact regional images, before and after reports, and bounded traces
are under `build-sgb-portable/cooperative-promotion-v2/score-prefetch-rejected-list/`.
The reports use authored sound data and keep scalar observations and
input hashes. The native and Mesen probes remove their temporary
cartridges, traces and RAM captures.

All 24 focused native contracts pass, including the eight rejected-list
cases grouped by model and region, the large-preload replay controls and
the catalog and sample replacement controls. The optional palette build
and 13 suite-runner tests pass. Mesen also reproduces 241–246 timed writes
across the score-driver suffix copy and both passages on each of the
four profiles. All 28 focused all-open bsnes runs pass across the four
profiles, including cold boot, input, start-up checkpoints, one-pixel
drawing, ordinary sound transfers and rapid large-sample playback.

The ares v147 trials use exact program and bootstrap images with both the
stock and open IPLs. Both IPL configurations pass the cold viewport,
eight button press and release pairs, save-state replay, clean quit and
all 16 battery stages. Two open-IPL NTSC SGB2 launches reached the
default cold-picture timeout. Fresh-display retries with a 60-second
boot window passed the same checks. The reports preserve both attempts.
GBB also passes the SGB1 disconnect control and SGB2 link replay, including
overlapping viewport DMA with either clock owner in both regions.
All 180 bsnes viewport samples per profile have coherent rows. The
distinct update counts after 250 settling fields remain 146/152 in NTSC
and 174/176 in PAL. The 820-case regional runs stopped after 64 NTSC
passes and 61 PAL passes, with zero recorded failures. Their resumable
reports are in `qualify-4148df24-ntsc/` and `qualify-4148df24-pal/`.
The preceding `f8f2d14` runs stopped at 64 passes per region with zero
recorded failures.

All four Mesen 2.1.1 viewport, input and save/load checks also pass with
SNES work RAM initialized to all ones. The archive extractions reproduce
the four all-row bsnes counter sequences. The five ASan/UBSan core
contracts pass with leak detection disabled. The original sanitizer
playback contract exceeded its per-capture timeout under concurrent
load. A separate bounded run captures the three notes and every packed
sample byte on each board and region without the PCM peak check.

The full suite manifest hashes are
`f2300d0e20454a0f4ab8b2ad63855b2f8a75b86fcba67dee0fc09c22e389469a`
for NTSC and
`5dfc90bf73eb76c402cadb9bfc5189744dafaa5b7ded0e86693b77f481f22999`
for PAL.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_rejected_preload_'
root=build-sgb-portable/cooperative-promotion-v2/score-prefetch-rejected-list
for region in ntsc pal; do
  for model in sgb1 sgb2; do
    python3 -B scripts/probe_sgb_asset_order.py "$root/qualified-$region" \
      "$root/repro-$region-$model.json" --mesen /path/to/Mesen \
      --region "$region" --model "$model" --require-match \
      --order rejected-preload --order rejected-preload-catalog
  done
done
```

The latest `655a940` full suite has 816 cases per region. Its manifest
SHA-256 is `743d8c17ca093da30338b32c1cf032cfabfb8770a348a2bdf4544219089ded0f`
for NTSC and `4dea950216197951db3c9471a00c6861e0c0e8d95418daf025dc787a6a26d27e`
for PAL. Start or resume the corresponding `qualify-655a940-*` directory
with the exact suite and core. The 814-case predecessor stopped when the
firmware changed, after 49 NTSC and 46 PAL passes with zero failures.

```sh
checkpoint=build-sgb-portable/cooperative-promotion-v2
suite="$checkpoint/fallback-transfer-loop-trial/qualified-ntsc"
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_fallback_echo_48_'
python3 -B scripts/probe_sgb_asset_order.py "$suite" fallback-48.json \
  --mesen /path/to/Mesen --model sgb1 --region ntsc \
  --order echo-preload-fallback-48 --require-match
python3 -B scripts/check_sgb_portable_suite.py /path/to/bsnes_libretro.so "$suite" \
  "$checkpoint/qualify-655a940-ntsc" --jobs 2 --resume
```

The GBB serial probe used to start the exchange on the same button press
that disabled the Game Boy LCD. The PAL SGB2 trial completed all eight
bits inside a host step before the mid-byte checkpoint, even though
both handlers received the right byte. The fixture now acknowledges the
LCD disable, gives the last staged viewport time to transfer and waits
for button release to arm serial. Both firmwares still complete the
disconnected control and reproduce the byte-exact three-bit snapshot
replay with each clock owner in both regions. These are fixture changes.

```sh
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_(cached_echo|fallback_echo|first_play)_'
root=build-sgb-portable/cooperative-promotion-v2/high-cache-trial
core=build-sgb-portable/open-ipl-reset-vector-bsnes/bsnes_libretro.so
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$root/suite-ntsc" sgb1 \
  preload-replay --uploaded-music echo-preload-replay
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$root/suite-ntsc" sgb1 \
  preload-fallback --uploaded-music echo-preload-fallback
checkpoint=build-sgb-portable/cooperative-promotion-v2
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$checkpoint/full-bank-cadence/ntsc" sgb1 \
  full-bank-replay --uploaded-music asset-stream-capacity-full-rapid
python3 -B scripts/check_sgb_portable_suite.py "$core" "$checkpoint/full-bank-cadence/ntsc" \
  "$checkpoint/qualify-full-bank-ntsc" --jobs 2
```

```sh
checkpoint=build-sgb-portable/cooperative-promotion-v2
core=build-sgb-portable/open-ipl-reset-vector-bsnes/bsnes_libretro.so
ctest --test-dir build-sgb-portable/gbb-current-native --output-on-failure \
  -R '^gameboy_sgb_portable_(first_play|asset_order|echo_restart)_'
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  "$checkpoint/exact-1a0c3cf/ntsc" sgb1 promotion-replay \
  --open-ipl --promotion-replay --timeout 200
python3 -B scripts/check_sgb_portable_suite.py "$core" \
  "$checkpoint/exact-3185950/ntsc" "$checkpoint/qualify-3185950-ntsc" --jobs 2 --resume
```

```sh
core=build-sgb-portable/open-ipl-reset-vector-bsnes/bsnes_libretro.so
suite=rapid-upload-firmware-ntsc
python3 -B scripts/build_sgb_portable.py "$suite" --region ntsc
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$suite" sgb1 \
  rapid-upload-check --uploaded-music asset-stream-rapid
ctest --test-dir build -R '^gameboy_sgb_portable_asset_order_' --output-on-failure
```

The DSP checks cover both same-note F5/F7 orders at 1 → 2 and a delay sweep
including zero on either side of the change. All sixteen original-board
traces pass the same ordering and timing envelope. The preceding portable
driver fails both 1 → 2 controls. All twenty cases pass on the new builds,
five on each of SGB1 and SGB2 in NTSC and PAL. Observations from both boards
and the exact-image portable reports are in `assigned-traces/` and
`post-enable-mixer/` under `build-sgb-portable/echo-compound-v1/`.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py echo-resize --firmware-only --region ntsc
python3 -B scripts/probe_sgb_echo_order.py "$trace" echo-resize resize-delays.json \
  --model sgb2 --group resize-delays --verify
ctest --test-dir build -R '^gameboy_sgb_portable_echo_order_.*_resize(-delays)?$' --output-on-failure
```

#### Filter changes precede the due note

Both original boards write the FIR taps before the second key-on when a
live F7 changes the filter. They do this with a new delay and with no
delay change. In the authored witnesses the changed tap writes span
−3,673 to −3,379 SPC clocks relative to the second KON. In the unchanged
delay case, the send still follows KON and feedback follows the send.
The preceding portable driver already changes the filter before KON
on a resize. With an unchanged delay it changes the filter after KON,
after updating send and feedback. Its filter-1 witness first changes a
tap at +545 clocks.

The portable player now writes the selected filter before KON and queues
only feedback for the mixer update. The filter-1 witness writes two
changed taps at −596 and −551 with an unchanged delay, and at −597 and
−552 during a resize. The regression checks where the changed taps land
and verifies that the new ring address precedes them on resize. It also
checks the prior write-enable, send, feedback, and return ordering. The
number and values of changed taps depend on the filter's authored
coefficients. The timing check uses independently written music scores
and does not require the original programs. Reference reports record
register observations and their input hashes separately under
`filter-observations/` and `guarded-inhibit/due-filter/` in the resize
evidence directory. Only the replacement presets are built into the ROM.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py echo-filter --firmware-only --region ntsc
python3 -B scripts/probe_sgb_echo_order.py "$trace" echo-filter filter-order.json \
  --model sgb2 --group filter --verify
ctest --test-dir build -R '^gameboy_sgb_portable_echo_order_.*_filter$' --output-on-failure
```

#### Save and restore during an echo resize

The Mesen checker can save after the changed EDL is written or after the
first tick of the separate mixer wait. The authored 3 → 4 cartridge
drives both checkpoints. Save and restore replay the send, feedback and
both stereo returns in the same order and at the same recorded times.
The guard checkpoint also replays the first mixer tick. Mesen can group
several SPC accesses at one SNES timestamp, so equal timestamps retain
the callback order. The test uses the firmware's mixer counter to select
the checkpoint and compares the subsequent DSP mixer writes. The GBB
DSP timing witness separately checks the write-inhibit bit and its timing.
Both checkpoints pass on SGB1 and SGB2 in NTSC and PAL using the
`2c2b6c9` images. The eight reports are under `due-filter/echo-replay-staged-*`
in the resize evidence directory and include the firmware and script hashes.

```sh
suite=build-sgb-portable/echo-compound-v1/post-enable-mixer/guarded-inhibit/due-filter/full-ntsc
for phase in guard mixer; do
  LD_PRELOAD="$(c++ -print-file-name=libstdc++.so.6)" \
    python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
    "$suite" sgb2 "echo-replay-$phase" --open-ipl --echo-replay "$phase"
done
```

#### Stereo return order during a resize

The original SGB1 and SGB2 traces restore send (`$4D`), feedback
(`$0D`), right return (`$3C`), then left return (`$2C`). The
preceding portable driver writes the left return before the right.
The portable mixer now publishes the right return first and uses
the same stereo ordering when muting the old ring. Delay counters,
filter coefficients and return values follow their existing rules.

An F8 during the 3 → 4 resize checks that the return ramp advances
with its writes suppressed. Both original boards resume at right/left
`57/3B` when the fade begins in the old-buffer guard and `3D/35`
when it begins in the new-buffer mixer wait. The authored witness
requires those first values, right before left, then advancing levels.
The earlier portable images produce those values in reverse register
order. Exact fade timestamps and analog playback remain outside the
claim.

The four original board observations pass the new resize-fade check.
The four matching baseline observations fail on register order,
and all eight updated cases pass across NTSC and PAL. Mesen 2.1.1
replays the timed writes across both resize checkpoints on both boards
and regions. All-open bsnes v115 passes eight paired PCM checks with
echo enabled and with the follow-up inhibit. Reports are in
`due-filter/right-return-first/` and the private black-box hashes and
scalar observations are in `due-filter/echo-range-qualification/`.
The four registered resize-fade CTests and the configured palette
build contract also pass. The exact archive images pass 32 DSP cases
covering both unchanged-delay orders, both resize orders, inhibit
and fade during the resize waits. All four 180-field all-row cadence
sequences match the preceding images. The input and report hashes
are indexed in `right-return-first/qualification-evidence.json`.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py echo-return-order --firmware-only --region ntsc
python3 -B scripts/probe_sgb_echo_order.py "$trace" echo-return-order +  resize-fade.json --model sgb2 --group resize-fade --verify
ctest --test-dir build -R '^gameboy_sgb_portable_echo_order_.*_resize-fade$' --output-on-failure
```

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/echo-ring-v4 \
  build-sgb-portable/echo-ring-dsp --poly-echo
```

In two paired `FA` witnesses, each voice can change the shared percussion
base after playback starts. The earlier portable renderer rejected both
scores. When voice 2 owns the change, voice 3 still uses source 4 for
its intervening note. When voice 3 owns it, that note uses source 5.
Both voices use source 5 at their next shared note in both cases.
The portable renderer keeps the percussion token until the event is due
and retains the selected patch for subsequent pitched notes.
Both original profiles and the replacement agree on the key-on masks,
source IDs, envelopes and pitches. The ten-case GBB regression and the
ten matching bsnes PCM cases passed.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/percussion-due-v2 \
  build-sgb-portable/percussion-due-dsp --percussion
```

Concurrent tracks use their existing one-event lookahead to keep a tied
voice sounding even when another voice advances. A tie updates one voice's
duration and gate while preserving its pitch, sample and envelope. Both
original boards produce key-on masks `0C,08,0C` in the paired tie and rest
witnesses. The originals first release the tied voice at 164,034–164,080
SPC cycles and the rest control at 76,428–76,429. The portable boards use
170,404–170,415 and 82,354–82,365 cycles respectively. The other voice
continues to change notes in both cases. Both GBB profiles and both bsnes
profiles pass the two scores and reject a third score that begins with a
tie. The preceding portable images rejected both valid tie cases.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-poly-tie-dev \
  build-sgb-portable/poly-tie-observations --poly-tie
```

Pattern changes can inherit each voice's duration, articulation, pan,
polarity, level, instrument, transposition and fine tune. A fresh song
initializes all eight records. During playback the scheduler saves the
voice settings when the event becomes due, so a peer's prefetched
event cannot apply those settings merely because the pattern ended.

A later pattern can begin with `C8` even when its preceding voice gate has
already closed. Two authored control pairs differ only in the first event
of the second pattern, a rest (`C9`) or a tie (`C8`). Both original
programs retain a silent opening slot in either case. Voice 2 releases
around 62,000 SPC clocks after the first onset in the solo score and
around 60,100 in the paired score. In the paired case the peer keeps its
ordinary note at the pattern boundary. The following joint onset occurs
around 173,400 clocks after the first. Neither original restarts voice 2
at the boundary or holds the previous note until the following key-on.

The preceding portable build rejects both tie variants during silent
validation, before the first note. The revised parser treats a leading
tie in a later pattern as a timed rest, using per-track event position.
The focused GBB checks verify the same cartridges as the black-box
runs, preserve both onset sequences and check that voice 2 releases
before the boundary. On the final build the corrected release occurs at
71,182–71,682 SPC clocks, and the next complete onset at 176,633–179,171.
Exact gate and transition timing remain approximate.

```sh
suite=build-sgb-portable/opening-tie-v2-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pattern-leading
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-tie" --uploaded-music pattern-leading-paired-tie
```

The loop witnesses branch back to the second pattern and send a score-only
stop. Both original boards play the same notes for the tie and rest forms.
They match onset timestamps exactly for the solo pairs and within six SPC
clocks for the paired witnesses. The initial repair stopped the tied loops
after one visit. Resetting the traversal budget had made the target look like
the first pattern in a new score. The loop flag now distinguishes those
cases, including after a counted loop renews its budget. The immutable
cartridge hashes and scalar onset observations are in
`build-sgb-portable/cross-pattern-tie-loop-reference.json`.

GBB passes 16/16 finite and loop witnesses. The intermediate repair
passes 12/16 on the same ROMs. The final firmware also passes 52
neighboring DSP checks for solo and paired ties, polyphony, pattern
handoff, solo volume and pan cancellation. All 16 loop PCM runs pass
in all-open bsnes v115 with both boards in NTSC and PAL. The prior build
also passes 36 regional controls for the finite forms, invalid ties and
pattern handoff. The final Libretro runs keep their reports under
`build-sgb-portable/opening-tie-v2-bsnes/`.

#### Carry sounding voices across pattern changes

A short track can end the pattern while a peer note is still sounding.
Both original board programs retain the open voice at that boundary.
A rest or tie on the returning voice rearms its gate without a key-on.
A new note retriggers it without an intervening key-off. If that voice
is absent from the following pattern, it remains held until score
completion in this witness. A voice whose gate already closed still
releases at its original time.

| Next pattern's use of voice 2 | Original first key-off | GBB before | GBB after |
| --- | ---: | ---: | ---: |
| Rest, tie or note | 158,423–158,480 | 89,500–89,564 | 169,763–169,937 |
| Absent | 257,324–257,326 | 89,458–89,522 | 263,832–263,896 |
| Previously closed gate | 60,104–60,157 | 71,618–71,682 | 71,467–71,618 |

These are SPC clocks from the first key-on on each board. The early
GBB write came from pattern teardown, which released every active voice
except those prepared at the boundary. Teardown now preserves both the
pending onsets and the active voices that have no latched key-off. It
reuses the existing held-voice path for the next event and the existing
score-completion or stop path for final release. The first implementation
added per-voice clearing work and exceeded the existing 92,000-clock
eight-voice transition limit. The final implementation clears the carried
mask once per committed key-on group. The resulting intervals are 91,899
and 91,835 clocks. The before/after reports
retain the same five cartridge hashes and record all three note groups.
The focused checks improve from 2/10 to 10/10. All 90 adjacent
pattern-order, handoff, final-gate, polyphony and boundary-control
checks also pass.
All 32 all-open bsnes PCM checks pass across SGB1 and SGB2 in NTSC and
PAL, including the five new cartridges and three boundary controls.
Exact gate timing and
gain still differ. The measurements are from emulator DSP traces on
owned fixtures, including caller-supplied original programs. See the
local files `cross-pattern-tie-live-gate-reference.json`,
`pattern-carry-controls-before.json` and `pattern-carry-v2-pattern-carry.json`
in `build-sgb-portable/`.

```sh
suite=build-sgb-portable/pattern-carry-v2-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_duet.py build/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb" --pattern-carry
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-carry" --uploaded-music pattern-carry-absent
```

Two independent firmware-only builds per region reproduce all seven
images and match the archives after extraction. The full-suite manifests
hash to `fe312839c5db60884589437d0cc85de398ca11c90a9e21fd1261693d16bae5a9`
for NTSC and `fb2ec8dc20713b83908dd19e03e5aa2832c85a33243fa48146efc3bd67c17a22`
for PAL. The archives in `pattern-carry-v2-archives/` have these hashes.

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `067c83eab501a6f69bd8c7a2860a6f472cd3e9491c150b79fcf86ccc2f6bacf2` |
| `sgb-firmware-pal.tar.gz` | `69f50c2f0e0744799c3d741ab26b50b972d771c38758670bef8266137388e6c8` |

The exports in `opening-tie-v2-archives/` reproduce all seven emulator images
from both full suites. The two regional exports were independently built
twice and compared after extraction. The full-suite manifests hash to
`6df0e187c8dd148c97829f175f659a9d817bd7ea5553654f3c4a7db855075e4e` (NTSC)
and `a66933150b6062b1e595e31ba3162b98a5f95525cc9a3920492983aad74e4b40` (PAL).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `0e5f8efbc043da1485d9a6f8bd2559a4fd97fb276e7df02b12dac1d730ac4b34` |
| `sgb-firmware-pal.tar.gz` | `f5a44e5cf9fa6730e1837decf65dd44512dfa94a1fa70d294896ed2df953b698` |

The owned solo and paired witnesses begin their second pattern with
bare notes. Both original boards keep the opposing pan positions and
independent durations. The paired key-on masks are `0C,0C,04,08`. GBB
reproduces those masks and the inherited per-voice levels, with the
paired voice-only onsets separated by about 43,000 SPC cycles instead
of the original's 45,500. Both prior images rejected the solo and paired
scores before the first note. GBB and bsnes pass both new witnesses on
both revisions. Trailing shared controls and state introduced only in
a clipped track's silent validation still have separate coverage needs.

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/score-inherit-qualified \
  build-sgb-portable/inheritance-observations --inherit
```

```sh
python3 scripts/check_sgb_portable_duet.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/multi-track-suite \
  build-sgb-portable/multi-observations --multi
```

Voice opcode `FB` is a no-op with two operands in a documented generic
N-SPC profile. Both retail SGB boards showed a different result with the
same independently written cartridge. Solo and paired controls key on
three times. Inserting `FB` after the first timed note leaves just the first
key-on on each board. Varying the number of zero bytes after `FB` on SGB1
also leaves one key-on. A separate bsnes v115 PCM capture showed that
playback fails to continue as in the controls. The data establish a
compatibility difference for these inputs and leave the underlying stop
mechanism unresolved. The portable parser continues to reject this
unqualified command during its bounded validation pass.
[Generic N-SPC voice commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

```sh
python3 scripts/check_sgb_voice_opcode_reference.py \
  build/gameboy_snes_65c816_apu_trace /path/to/private/firmware \
  build-sgb-portable/voice-opcode-reference
```

The eight reference runs retain DSP events and input hashes. GBB needed
`CMPW`, `TCALL`, indexed `OR` and indirect `ADC`/`SBC` along the
reference paths. The original boot images, program ROMs and dumps stay
in the caller's local environment.

## Settings panel

Press L and R together on either SNES controller to open the original settings
panel. Use Up and Down to move the cursor and A to change a setting. B or
L+R closes the panel. The panel cycles through 32 authored presets,
the custom palette and game colors. It toggles the transferred border and switches between
SNES A/B and B/Y for Game Boy A/B. X outside the panel switches between
game colors and the most recently selected built-in palette. The controller
that opens the panel owns it until it closes. The other player can keep
playing. The Game Boy and the SNES APU continue running.
[Super Game Boy user guide, page 5](https://world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

The firmware uses a separate SNES tile layer and authored glyphs. It
samples controller edges after the automatic SNES latch and updates the
menu cursor during VBlank. Palette commands retain the game's color data
while the user palette is active. `PAL_PRI` allows the next game palette
change to restore game colors. `ICON_EN` can disable palette selection,
button settings or subsequent packet dispatch. [Palette priority](https://eldred.fr/pandocs/SGB_Command_Palettes.html#sgb-command-19--pal_pri) ·
[Icon controls](https://eldred.fr/pandocs/SGB_Command_System.html#sgb-command-0e--icon_en).

The `--menu-commands` witness checks all three disable bits through the
cartridge and SNES controller interfaces. It selects a user palette, sends
game palette changes with priority off and on, disables and restores user
palette selection, and tries to remap the SNES buttons with setup disabled.
The game's B action distinguishes the two mappings. The packet-lock check
attempts both a palette change and an unlock after the lock takes effect.
A cold reset then restores packet handling. The owned cartridge SHA-256
is `58f48982f9662001193f1b6a9e53c68ebcc219538094143dcee02281338ec8ef`.
The first version of the check passed 29 checkpoints on both boards
in bsnes v115. The updated check includes 37 checkpoints per profile
with the same cartridge.

A separate NTSC black-box comparison sends the packet lock on both
original boards and both `50586211` profiles. Both originals and the
replacement suppress subsequent palette packets and the attempted
packet unlock, while the X shortcut still toggles between user and
game colors. A console reset restores delivery. The original and
replacement use different user colors, so the observer compares the
palette transitions within each run. Input hashes, the owned cartridge
input sequence and reduced observations are in
`build-sgb-portable/cooperative-promotion-v2/score-limit-1408/packet-lock-*.json`
and `check-packet-lock-reference.py` in the same directory.

### Palette ownership through the icon lock

Both privately supplied original board programs keep the active user
palette when the cartridge sets `ICON_EN` bit 0. X is ignored while the
bit is set. When `PAL_PRI` is clear, subsequent game palette commands
update the game colors behind the active user selection. Clearing the
icon bit preserves that selection until X reveals the queued colors. When
`PAL_PRI` is set, the next game palette command takes ownership even
while X is disabled. A game palette already on screen before the icon
command can still receive new colors immediately.

The paired observations use the same `menu-commands.gb` input. Each starts
from an idle snapshot, selects a game palette and uses X to select a user
palette before sending the icon command. Controls swap the two game
palettes and test with priority both clear and set. The `1cb4648c` images
fail the enhanced full-picture check at `disable-colors` because they
clear `menu_palette` on receipt. The updated command changes only the
icon bits. The existing game palette handler continues to resolve priority.
The original-system panel observations use hashes of the complete picture.
A separate check takes the same menu route to the decimal editor with
palette controls enabled, palette controls disabled, and only button
mapping disabled. On both boards the route opens the editable password
when palette controls are enabled, including the mapping-disabled control.
With palette controls disabled the password is unavailable on that route.
The portable panel continues to gate its editor and palette actions.
The observations are in `icon-editor-reference-*.json`.

The `icon-active-reference-*.json`, `icon-policy-*` controls, and logs
from the failure are in `mask-toggle-qualified/` under
`build-sgb-portable/cooperative-promotion-v2/`. The matching runs of the
updated images are in the adjacent `icon-retention-v1/` directory.
All 37 checkpoints pass on each board and region in all-open bsnes
v115. The three matched retail observation sequences also give the same
palette-ownership decisions on each replacement profile. The fixture,
GB bootstraps and SPC700 IPL match the preceding build. The four callable
addresses `$BBED`, `$C573`, `$C576` and `$C58D` retain their entry bytes
on all four profiles. The native sound-hook contract exercises both
addresses and the cartridge's SPC port ownership in both regions.

Ares v147 with the open IPL verifies all eight button presses and
releases, viewport state replay and clean quit on each profile. The
all-open bsnes cadence check reproduces the previous 180-counter series
on each profile, with 140 and 153 distinct NTSC updates and 177 and 176
PAL updates. The extracted archives also boot directly and through
the subsystem in RetroArch 1.22.2 using the same open core. All eight
runs match the preceding picture at field 260 and exit cleanly.
All 16 fresh-process MBC1 battery stages pass in all-open bsnes.
RetroArch direct loading also passes all 16 battery stages from the
extracted archives. Its first PAL SGB1 attempt verifies the final empty
picture and times out on the quit hotkey. Both PAL profiles subsequently
complete using a 260-field frontend exit for the final read-only launch.
The four profiles also pass the stock bsnes viewport, eight buttons and
reset, along with the open core's settings, cartridge-mask and palette
still-preview checks. The two repeated commercial smoke runs reproduce
the previous picture counts and final PCM peaks.
Mesen 2.1.1 with the open IPL passes the eight frozen-fill and palette
checks per profile, including deterministic replay after the saved cyan
fill. MesenCE 2.2.1 repeats all 32 checkpoints and matches the region
clock measurements for each profile. This uses the official Linux x64
package and the same open IPL procedure. The `*-mesence-221.json` reports
include executable and firmware hashes.
[MesenCE 2.2.1 release](https://github.com/nesdev-org/MesenCE/releases/tag/2.2.1).

The native source, boot, CPU, SPC700, IPL, host, serial,
palette and sound-hook contracts pass. The 15 suite unit tests and
14 palette-build unit tests also pass. GBB checks four Commander speed
and four amplifier cases per region using measured boot and SOUND
events. Its serial witness completes the disconnected SGB1 control
and both SGB2 clock directions in both regions. All four live-DMA
snapshots replay through a viewport transfer with both serial results
and final states intact.

On the same images, ares v147 executes the authored Game Boy
cartridge's SPC payload through each of the two entry points, `$C573`
and `$C576`. All eight runs with the open IPL show the full green
completion backdrop and quit through the emulator hotkey. Two PAL
profiles initially time out in the parallel Xvfb run. The three
remaining checks pass in separate serial displays using the same inputs.
All 12 fresh-process timer-only MBC3 stages also pass in all-open
bsnes. Reports are `ares-takeover-*.json` and `rtc-*.json` under
`icon-retention-v1/`.

The full-suite manifests hash to
`108cdea6fea846fd2c347774269f1bcefac55147aed839b496854421b2c76cba`
for NTSC and
`343056060f1f51d5a3916dc9ac5fe3a4ecddf8ac3250854e000429273a68af4e`
for PAL.

```sh
root=build-sgb-portable/cooperative-promotion-v2/icon-retention-v1
python3 -B scripts/build_sgb_portable.py "$root/pal" --region pal
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$root/pal" sgb2 "$root/repro-icon-lock" --menu-commands
```

Shards 1, 2, 3 and 7 of the Libretro matrix pass 108/108 checks each in
each region using both boards and source extracted from the pinned
archive. The reports are in `qualification-{01,02,03,07}-{ntsc,pal}/`.
They record the regional manifests above and bsnes core SHA-256
`6e86b4720be03777b1959ebdc88a32742a82eefd56063f9e80e7995712d5d483`.
Use `--resume` with the same output, inputs and shard after interruption.
Shard 4 was stopped when the multiplayer milestone superseded these
images. Its logs retain 8 NTSC and 13 PAL passes and zero recorded
failures.
The interrupted
`1cb4648c` run separately retains 106 NTSC and 104 PAL passes with zero
recorded failures. Those reports qualify their own earlier inputs.

```sh
root=build-sgb-portable/cooperative-promotion-v2/icon-retention-v1
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
tar -xf "$root/../archives-80c9685b/sgb-firmware-source-80c9685b.tar.gz" \
  --strip-components=1 -C "$scratch"
python3 -B "$scratch/scripts/check_sgb_portable_suite.py" \
  /path/to/open/bsnes_libretro.so "$root/pal" "$root/qualification-07-pal" \
  --jobs 1 --shard 7/8 --case-timeout 1800 --resume
```

### Locking an editor already in use

The second SNES pad can edit the palette while the first pad keeps
playing. An authored cartridge uses the first pad's A button to send
`ICON_EN` bit 0 while the second pad is editing. Both local original
programs preserve the currently displayed colors and stop the editor
from accepting changes. The same edit changes the palette in the
no-command control and with only the button-mapping bit set. Clearing
the lock does not resume editing through the old input route.

The replacement now returns the active editor to settings when the
color-lock bit arrives. It keeps the selected custom colors and the
panel's controller owner. After unlock, explicitly opening the editor
enables edits again. The same cleanup closes the RGB, chart and code
views. The original observation checks the edit and unlock behavior.
The replacement checks its own settings layout.

The added Libretro checkpoints exercise opening with port 2, editing
through the mapping lock, dismissal, attempted re-entry, unlock and
explicit re-entry. All four `80c9685b` profiles fail at dismissal.
The corrected profiles pass all ten new steps. The cartridge hash
is unchanged, as are the GB bootstraps, IPL, and callable entry bytes
at `$BBED`, `$C573`, `$C576` and `$C58D`. The two reference runs,
their mapping-lock controls and the local probe are in
`icon-retention-v1/icon-running-editor-unlock-*.json` and
`icon-retention-v1/observe-icon-editor-unlock.py`. The before/after
logs are under `editor-lock-v1/`. Both directories are under
`build-sgb-portable/cooperative-promotion-v2/`.

The NTSC and PAL full suite manifest hashes are
`8bffd248b1821af01a275b07d4c1baa420ceb0fbf28c0517ea073bda9342f677`
and `bd0347e288e691ceb6fe5d3648a92b5cd93eec52f6eb205662966e7adf5968e4`.
All four bsnes cadence runs reproduce the complete `80c9685b`
180-field sequences, with all 18 rows coherent. Distinct updates
are 140/153 in NTSC and 177/176 in PAL, in board order.
The full menu command check passes all 47 steps on each profile.
The same profiles also pass bsnes boot, eight buttons and reset.
Mesen 2.1.1 with the open IPL replays all eight frozen-fill and
palette checkpoints per profile. RetroArch 1.22.2 boots the extracted
archives both directly and through the SGB subsystem. All eight runs
verify the full 256×224 picture at field 260, the selected region,
and clean exit. The extracted images also pass ares v147 viewport,
all eight button press and release pairs, save-state replay and
clean quit with the open IPL in all four profiles. GBB verifies eight
cartridge WRAM markers per profile. Its stock 60-second observer timed
out under concurrent load. A serial retry with a 240-second wall bound
kept the 3,800,000-instruction bound and all assertions and passed each
profile. Reports are in `editor-lock-v1/`.

```sh
suite=build-sgb-portable/cooperative-promotion-v2/editor-lock-v1/pal
python3 -B scripts/build_sgb_portable.py "$suite" --region pal
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-menu-check" --menu-commands
```

### Settings controls and input

Use the `settings-final` build and pass `--menu` to the Libretro checker. It
checks the displayed cursor, color changes, gameplay input suppression,
alternate controls, game color restoration and reset. The later chapters
cover the custom color editor, passwords, user borders, drawing tools,
mouse controls and attraction mode.

Both models passed all fourteen menu steps in bsnes and the viewport and
border regressions in ares. The pre-menu firmware failed when the panel
should open. The implementation uses the SNES VBlank and controller status
to avoid reading the preceding frame's pad sample at the VBlank edge.
The stored-attribute fixture now waits for the restored gameplay image to
reach the SNES display before asking for a freeze. Its packet and pixel
expectations stayed the same.

The `--menu-port2` witness opens settings from the second controller during
an active two-player game. It checks continued player-one input, suppressed
player-two gameplay input, palette and cursor controls, exclusive panel
control, both controllers after closing, and reset. The preceding build
fails at the open chord. Both board profiles complete all ten observations
with port-2 settings support in bsnes v115.

Both privately supplied original programs produce the following Game Boy
inputs on the owned `viewport.gb` fixture. The comparison opened the
Button Setting window in bsnes v115, selected Type B, closed the window
and checked the same input markers again.

| SNES button | Type A | Type B |
| --- | --- | --- |
| A | Game Boy A | Game Boy A |
| B | Game Boy B | Game Boy A |
| Y | Game Boy B | Game Boy B |

The portable translator now handles the same three buttons in both
layouts. The preceding images fail the Type A Y check on both boards.
The menu witness checks the translated input, release and reset alongside
the existing hotkeys and controller routing. [Button Setting Window](https://www.world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

The menu, menu commands, second-controller menu and multiplayer witnesses
pass with both boards in NTSC and PAL using the all-open bsnes v115 core.
The NTSC and PAL suite manifests are respectively
`4f1a06e1a9963048cbaa53923ad983e03451e81d9fb8d5d3184749b1c671b001`
and `2de91241c0172bfffe26490968ffb1e89dbac0d02fa446e53f370d8c1c623ae3`.

The original SGB1 and SGB2 programs play a short cue when the settings
overlay opens and closes. On the silent `viewport.gb` witness in bsnes
v115, the original programs reach peaks between 12,297 and 12,782 during
the two transitions. Idle, navigation and ordinary gameplay input remain
at peak 1. The preceding replacement measures peak 1 during both
transitions. The portable program now uses two independently authored
pitches through its existing brief resident cue. Pad 1, pad 2 and mouse
entry and drawing or settings exit use the same path. The cue uses an
available resident effect voice and leaves installed cartridge audio
drivers in control. The menu witness checks audible opening and closing
and quiet gameplay input alongside its full-picture assertions.

The `settings-cue-v1` NTSC and PAL full suite manifest hashes are
`1e5fe4a72c6128c721e9f2f8616dd6237e1e751158b53f3646560f38b80dbe9d` and
`559ce190860f95a1f320abb49eab5d1cbf198a8db8d5804be79f0cf9d041283d`.
All 24 focused settings, input, audio, drawing, and replay checks pass
in all-open bsnes. The two previous NTSC images fail the opening cue
assertion with peak 1.
The 18-row video witness retains 140 and 148 updates out of 179 after
150 settling fields and 144 and 148 after 650 in all-open bsnes.

The following checksums refer to the earlier second-controller menu build.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `10ed50213b7bed9f443dbfc3811d796f92d58665bc0b8bb30aecc50aeb503053` |
| `sgb2.sfc` | `760367b7c079275f504b0563d78cb49d258be36b0fb8fce47e04fc352b6df161` |

## Running the portable program in GBB

The bounded GBB host can boot the exact portable program with the open
SPC700 IPL and its Game Boy boot image. It executes 65C816 code and checks
the SPC handoff, ICD2 packets and digital audio. SNES graphics remain
covered by ares, bsnes and Mesen.

The desktop loader and `gameboy_snes_65c816_apu_trace` both select the
PAL profile from LoROM region `02`. The bounded PAL host uses a
21,281,370 Hz master clock, 312 non-interlaced scanlines per field, and
the PAL bit in `STAT78`. It retains the SGB1 host clock divider and
SGB2's independent oscillator. SPC rendezvous and mixed PCM use the
regional master timeline without changing the configured SPC oscillator.
[SNES field timing](https://snes.nesdev.org/wiki/Timing) ·
[LoROM region field](https://snes.nesdev.org/wiki/ROM_header#%24FFD9).

The host contracts cover the PAL field boundary, `STAT78`, a VTIME IRQ
on line 311, audio sample accounting, and exact snapshot replay across
the field wrap. A snapshot from one region is rejected by a host using
the other region even when both were configured with identical ROM
bytes. The PAL desktop adapter also restores its ready-frame cursor
and unread audio on both board profiles.
The serial, firmware core, host, and 65C816 trace contracts all pass
ASan and UBSan with leak detection disabled. The run log is
`build-sgb-portable/pal-host-v1/sanitizer.log`.

The exact drawing-slot reuse builds pass the native WRAM cartridge
witness in all four profiles. It observes 232/226 guest frames in
NTSC and 233/228 in PAL, in board order. Each run starts the resident
SPC program, reaches its instruction bound, and verifies all six
WRAM markers. The two PAL runs reach 9,664,549 and 9,621,722 SPC
half-clocks respectively, exactly the targets computed from the
PAL master oscillator. The logs and reports are in
`build-sgb-portable/pal-host-v1/`.
The separate PAL SOUND witness delivers one request per board and
produces 24,824 and 24,182 nonzero PCM samples in board order.

```sh
python3 scripts/check_sgb_portable_gbb.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/settings-final \
  build-sgb-portable/settings-gbb
```

For the PAL cartridge-code check, pass the PAL suite directory with
`--wram` and use a new report directory.

The test holds a button on Game Boy LCD frames 30 through 57. It verifies
the resident driver starts at `$0200`, one SOUND packet reaches the host,
and stereo PCM is written. Both executions reach the normal instruction
bound with no unresolved ICD access. This path required GBB to implement
`TCD`, `PHK`, direct-page index stores, and indexed direct-page byte loads
and stores in its bounded host.

A desktop smoke check of `pocket-borders-v2` uses a Release SDL build from
current source and runs 240 frames per board with SDL dummy audio and video.
It loads the raw program and returns normally on both boards. The loaded
test environment gives 12.0 and 9.9 fps with 236 and 237 empty audio queues.
This verifies startup and execution. Real-time playback and the firmware's
SNES-rendered menus need a different qualification path. Older desktop
binaries stopped on the opening `TCD` at `$800D`.

```sh
suite=build-sgb-portable/pocket-borders-v2
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
for model in sgb sgb2; do
  GBB_FRONTEND_TEST_DIRECTORY="$scratch/$model" SDL_AUDIODRIVER=dummy \
    SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software \
    ./build/gbb "$suite/viewport.gb" --sgb-firmware "$suite" \
    --sgb-model "$model" --frontend-smoke-frames 240
done
```

The boot-time SPC cache increased the number of host steps before the
cartridge starts. On `mirrored-brush-final` the old GBB audio check
reaches just 33 guest frames and sees the SOUND packet before its
release window. With a 1,700,000-step bound, both original 58-frame input
and output requirements hold. Both profiles deliver one SOUND packet
and reach at least 77 guest frames. The GBB WRAM and concurrent
uploaded-score/effect checks also pass on both profiles.

Run the same script with `--wram` and the `wram-markers` build to exercise
cartridge code without a SNES picture. The authored GB witness writes a
different marker from each of three uploaded programs. The GBB host
checks those markers along with the final bytes of both 4 KiB transfers.
All five bytes matched on both SGB models. This required implementing
`PHD` in the GBB host. The fixture still passes the independent bsnes
picture checks.

For work that needs the SNES firmware's controller interface, supply
`--snes-pad-script` to the bounded host in place of a GB input script.
Start the file with `GBB SNES pad v1` and give each change as a decimal
SNES frame number followed by the four-digit hexadecimal port-1
controller word. Frame zero identifies the first SNES field. A word stays
held until the next event. For example, `0030` presses both shoulders and
`0400` presses Down. The automatic controller read publishes the word
at the host's VBlank latch boundary and keeps it visible until the next
read completes. The firmware receives the inputs through `$4218–4219`.
This mode supports a standard port-1 pad.

```sh
suite=build-sgb-portable/native-percussion-v1
printf 'GBB SNES pad v1\n0 0000\n80 0030\n84 0000\n90 0400\n94 0000\n' > /tmp/sgb-snes-pad.txt
build/gameboy_snes_65c816_apu_trace "$suite/sgb1.program.rom" "$suite/spc700.rom" \
  --sync-gb-sgb1 "$suite/viewport.gb" "$suite/sgb1.boot.rom" \
  --snes-pad-script /tmp/sgb-snes-pad.txt --instruction-limit 2200000 \
  --ppu-dma-timing --host-bus-timing --icd-control-trace --host-wram-output /tmp/sgb-snes-menu.wram
```

In both board profiles this script opens settings and selects the Border
row. The final WRAM bytes at `$00:00E2` and `$00:00E4` are both `01`.
The 65C816 contract checks the first published word, both register bytes,
port selection and retention before the next poll. The bounded
`ICD_CONTROL` trace records the corresponding `$6003` writes along
with SNES master and Game Boy cycle counts. These observations can
distinguish a firmware clock change from slow presentation.

The reported slowdown sequence L, R, R, L, L, R did not produce a live
divider write on either original program in the bounded GBB host. The
owned viewport fixture was already running when the sequence started.
Each press and release was scripted at increments from one to twelve
SNES frames. In both runs the only four control writes belonged to the
boot sequence and used divider select `01`. This leaves the shortcut
and its controller sampling conditions unverified. An external
controller or physical trace can provide a separate observation. A
follow-up tested direct manual polling with shoulder pulse widths from
768 to 180,000 SNES master clocks. It likewise saw only boot control
writes. Independent bsnes runs on the originals retained normal play
when fed frame-based input. These runs do not establish the Hori
controller's actual pulse pattern.
[Reported slowdown shortcut](https://gbasp.ru/sgbsecrets-en.html#slowing-down-the-game).

The portable programs accept the sequence through an ordinary SNES
gamepad during play. Each next shoulder press can arrive within eleven
SNES pad samples of the previous press. This is the replacement's input
window. The documented mode cycle is normal, super slow, slow, then
normal, using ICD dividers 5, 9 and 7. Holding Up at startup also admits
the divide-by-4 fast mode after slow. Controller count uses separate
bits and does not change the selected divider. Cold reset returns to
normal speed. During a shoulder sequence the display uses the shorter
DMA path to preserve input sampling. Without that guard, one SGB2 bsnes
build missed a shoulder edge in the unchanged credits fixture.
[Hori Commander and SGB timing notes](https://dforce3000.de/pub/d4s_super_gameboy_notes.pdf#page=5).

```sh
python3 scripts/check_sgb_portable_speed.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/commander-speed-v3 \
  build-sgb-portable/commander-speed-observations
```

GBB's bounded host can exercise live `$6003` writes with sound active.
An owned host program changes dividers repeatedly without resetting
the Game Boy. Both oscillator profiles preserve the elapsed clock
phase, sample boundaries and save-state continuation.
[GBB clock and snapshot model](sgb-host.md#experimental-combined-audio).

For a program that polls a pad manually, `--snes-timed-pad-script`
uses the `GBB SNES timed pad v1` header and decimal SNES master-clock
timestamps. A change stays live until the next event. A manual strobe
captures both pad words. Bits shift out most significant first, and
standard pads return ones after bit 16. This opt-in path and the
frame-based automatic latch can use separate scripts in the same trace.
The host test covers bus-order and bit reconstruction on both ports.
[SNES manual controller polling](https://snes.nesdev.org/wiki/Controller_reading).

```text
GBB SNES timed pad v1
0 0000
202000000 0020
202003072 0000
```

### Commander audio mute

Press R, L, L, R, R, L during play to toggle the shared audio amplifier.
Both portable board programs recognize the shortcut through ordinary SNES
pad edges using the same deadline as the speed sequence. The SNES program
sends the state to the active portable SPC driver. Resident effects and
uploaded scores preserve the other S-DSP FLG bits and allow new SOUND
requests while the amplifier is muted. The active score keeps running.
Physical Commander pulse timing and the original firmware's score
continuation after unmute still need independent confirmation.
[Hori Commander button sequence](https://dforce3000.de/pub/d4s_super_gameboy_notes.pdf#page=5)
[SNES APU and cartridge audio circuit](https://snes.nesdev.org/wiki/S-SMP).

```sh
python3 scripts/check_sgb_portable_mute.py \
  build/gameboy_snes_65c816_apu_trace build-sgb-portable/commander-amp-v3 \
  build-sgb-portable/commander-amp-observations
```

The four board/driver runs observe the mute and unmute edges, preserve
the ICD divider writes, and confirm a DSP key-on from a second SOUND
packet between the edges. The timed-out shoulder prefix makes no
amplifier transition. In the uploaded-score runs, DSP reinitialization
for that second packet retains the mute bit.

The old fixed-field Commander scripts fail on newer firmware with a
longer SPC startup. NTSC SGB1 releases the Game Boy at 12,877,394
master clocks in `1cb4648c` (field 36) and 6,939,690 in
`commander-amp-v3` (field 19).
The fixed script releases Up at field 30, before the current firmware
can latch it. In a separate sweep an Up hold through field 36 still
misses the fast setting, and a hold through the first active poll
covers it. The original mute script likewise delivers the first
complete sequence too early. Both failures reproduce on the image
before the masked palette shortcut change.

The speed checker now observes the actual ICD release before sending
the held Up control and four speed sequences. It uses the regional
master clock for the divider test and still verifies every transition
within the original 24-cycle tolerance. The mute checker observes
the two unmodified cartridge SOUND requests on a cold reference run
of each image. It then places the shoulder sequences relative to
those requests and checks the second observed request and a DSP
key-on inside the mute window. The unchanged historical image and
the current builds pass the anchored witnesses. This qualification
does not identify the physical Commander's shoulder-pulse timings.
The speed, mute, and prior failure reports are under
`build-sgb-portable/cooperative-promotion-v2/mask-toggle-qualified/`.
The same images pass both GBB serial-link clock-owner cases and
byte-exact mid-transfer replay across viewport DMA in both regions.
The native WRAM witness observes all eight cartridge markers per
board and region.

The checker also generates `amplifier.gb`. Its independent SPC upload
alternates FLG between `$20` and `$60` while the GB generates a steady
pulse. bsnes v115 still emitted the pulse while its SPC program was
holding `$60` on both profiles. With
[`--combined --console-amplifier-mute`](sgb-host.md#experimental-combined-audio),
GBB produced seven consecutive silent 125 ms windows in each of two
mute intervals per profile, followed by audible PCM. The same run in
GBB's digital mix retained the pulse. This isolates the console audio
path from Commander input and firmware dispatch. The replacement needs
a host that implements the shared amplifier for external GB audio to mute.

The tested NTSC manifest is
`a1b475ad813b0004e7949fdb15843f6d46d3ec333efe74793ff62a84957ea3de`.
A second build reproduced the complete package byte for byte. ares v147
booted both exact images from their embedded GB bootstrap and passed the
pixel-exact viewport and eight button press/release checks.
Six bsnes controls passed across both boards for split assets, echo
disable on paired voices and SOUND issued during a transfer.

## RAM transfers and cartridge code

`DATA_SND` writes 1–11 bytes to cartridge work RAM. `DATA_TRN` receives
a complete 4 KiB block using the display reader before writing the
requested work RAM range. Both commands check the full destination span.
The low-bank mirror at `$1800–$1FFF`, bank `$7E:B000–BFFF` and
bank `$7F` are available to the cartridge. [RAM command formats](https://eldred.fr/pandocs/SGB_Command_System.html#sgb-command-0f--data_snd).

The lower WRAM windows also accept their bus mirrors in `$00–3F` and
`$80–BF`. The previous bank mask rejected mirrors such as `$3F`,
`$80` and `$BF` while admitting the non-WRAM bank `$40`. The updated
fixture sends the hook body through `$80:0A00`, its tail through
`$BF:0860`, and the boundary marker through `$3F:08FF`. It also tries
a write through `$40:08FF`. The hook executes and checks the boundary
through bank zero. The same fixture leaves both earlier programs white
at the near-jump checkpoint and reaches the red result with the fix.
[SNES bus mirrors](https://snes.nesdev.org/wiki/Memory_map).

```sh
suite=build-sgb-portable/wram-mirrors-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-wram" --wram
python3 scripts/check_sgb_portable_gbb.py /path/to/gameboy_snes_65c816_apu_trace \
  "$suite" "$suite-gbb-wram" --wram
```

The GBB check extracts six marker bytes from a temporary WRAM dump.
It preserves the marker report and trace logs and removes the full
dump when the check finishes.

The WRAM and drawing-isolation witnesses pass on both NTSC and both
PAL boards in all-open bsnes v115. The bounded GBB host retains all six
markers on both boards after 232 and 230 guest frames, respectively.
The authored cartridge hashes to
`36042a345e7656132617dda6f7d6c801cbd500bb03bd6bacd04799f62feb4ab2`.
The full-suite NTSC and PAL manifests hash to
`0863c3c971ad8479e6d8d4a44accc217322b388c1c5f9787ce8336556dd4ad95`
and `8dbe63d51ab216b9b9bcb09fdb95aaa4105c19b4a48a6784e2cb3120c25f30bc`.
All 17 cases in NTSC shard 2/32 pass. Mesen 2.1.1 passes the startup,
viewport and input checks with all three open images for both boards.
ares v147 completes the eight WRAM operations on both boards with the
open boot trailer. Both ares runs then time out during Xvfb teardown.

`JUMP` runs code in the cartridge work RAM ranges, with an NMI vector
at `$00:00BB`. Bank-zero code can return with RTS. Code in another
bank can return with RTL or jump to an RTS in bank zero.
The firmware restores its status and data/direct
page registers on return. Cartridge code owns the SNES while running and
must preserve its return frame if it intends to exit back to the host.
[JUMP packet and NMI behavior](https://eldred.fr/pandocs/SGB_Command_System.html#sgb-command-12--jump).

#### Far JUMP through a bank-zero return trampoline

The previous wrapper used a single JSL for a target outside bank zero.
The cartridge's bank-zero RTS popped the two return-address bytes and
left the saved program bank on top of the stack. The host then pulled
that byte as part of the saved direct page and returned through a
corrupted stack frame. The new wrapper makes the inner call from the
`$80` mirror. It can detect whether the return resumes there via RTL
or in bank zero via RTS, discard the extra byte in the RTS case and
return to the original caller's bank. The outer return frame is local
to the active call, including calls entered through the bank-zero poll.

The authored cartridge uploads an RTS at `$00:1840`, a target at
`$7F:2000`, and a command hook that suppresses PAL01 until the target
stores its marker. It sends a green palette first, then starts the
target, which deliberately leaves the accumulator in 16-bit mode.
After the call, a separate PAL01 changes the viewport from green to
red. The no-jump control must stay green.

With all-open bsnes v115, the previous `a175ec4e` programs fail the RTS
case on all four board/region profiles. The updated programs pass all
12 checks including the RTL and no-jump controls. All four existing
WRAM and reset checks pass. The native GBB trace reaches its instruction
bound with the uploaded marker and the later PAL01 packet present on
all four profiles. The 180-field all-row cadence samples remain coherent.
NTSC gives 179/178 updates at both 250 and 650 settling fields. The
four PAL counter sequences match the previous firmware exactly.

The authored hook and the palette assertion are replacement-firmware
tests. A trial against the original programs did not reach the same
green control state. The original's return convention is documented by
public interface observations. Physical hardware and callers that
inspect bytes beyond the return address remain unverified.
[Independent SGB interface observations](https://github.com/nitro2k01/sgb-dumper).

```sh
result=build-sgb-portable/cartridge-return
mkdir -p "$result"
for region in ntsc pal; do
  python3 -B scripts/build_sgb_portable.py "$result/$region" --region "$region"
  for model in sgb1 sgb2; do
    for mode in rts rtl null-nmi control; do
      python3 -B scripts/check_sgb_cartridge_abi.py "$result/$region" "$model" \
        "$result/$region-$model-$mode.json" \
        --libretro /path/to/all-open/bsnes_libretro.so --jump-return "$mode"
    done
  done
done
```

The local reports and exact suite manifests are in
`build-sgb-portable/cartridge-return-v1/`. All-open ares v147 also
passes cold boot, all eight forwarded inputs, viewport replay and
shutdown on these four profiles. The ares checks use the ordinary
viewport cartridge.

#### Zero NMI pointer

A JUMP packet with a zero NMI address now leaves `$00:00BB–00BD`
zero. The firmware checks the pointer when NMI occurs and returns
from the interrupt if it is zero. It reads through the full WRAM
address so that the cartridge can set its own data bank and direct
page. A nonzero address continues to dispatch to cartridge code.
[JUMP NMI pointer semantics](https://eldred.fr/pandocs/SGB_Command_System.html#sgb-command-12--jump).

The `--jump-return null-nmi` case enables VBlank NMI from the uploaded
target, changes the data bank to `$7F`, and waits for VBlank with a
16-bit accumulator. Before it sets the marker it checks that execution
resumes with the accumulator intact and all three pointer bytes zero.
The independent palette command tests that the host still handles
packets after the cartridge returns. The four baseline runs on
`9974efe7` stay green after the final command because the pointer
contains the address of the firmware's fallback handler. The existing
`--wram` case still checks delivery to an uploaded nonzero handler.

All 16 JUMP checks and all four WRAM and reset checks pass in all-open
bsnes v115. All-open ares v147 passes cold boot, eight forwarded buttons,
viewport save-state replay and hotkey shutdown on each profile with
these exact programs. It also passes all eight steps of the WRAM
cartridge on each profile and both SPC transfer entry points on all
four profiles. The reports and checksummed NTSC/PAL exports
are in `build-sgb-portable/cartridge-null-nmi-v1/`. The regional exports
contain both boards' program and boot images, the combined images and
the open IPL. All seven files in each archive match the qualified suite.

The regional qualification workflow runs the four JUMP cases on
each profile before uploading its inputs for the sharded tests.

#### GBB reference tracing for far JUMP returns

When the locally supplied original programs receive the far JUMP
without the replacement command hook, the bounded GBB trace previously
stopped at `$00:BBE1` on opcode `F6` on both boards. The operation is
`INC dp,X`. GBB now supports bank-zero addressing, page wrap in
emulation mode on an aligned direct page and the extra indexing and
unaligned-page cycles. The 16-bit operation writes the high byte
before the low byte. The CPU contract exercises emulation mode wrap
and 16-bit write order through the APU ports. The same test fails with
the preceding CPU. [W65C816S data sheet, direct indexed read-modify-write](https://www.westerndesigncenter.com/wdc/documentation/w65c816s.pdf#page=40).

Both original program traces advance past `F6` with the same authored
cartridge. The trace with a deliberately widened accumulator stops
later at a read of write-only ICD register `$6003`. An isolated
open-bus trial then reaches an unexpected opcode in the original's
WRAM. This leaves that wider-return contract unverified on the
originals. The replacement explicitly restores the saved width.

A second authored cartridge keeps the incoming accumulator width.
With that cartridge both original programs reach the 15.5 million
instruction bound in the ordinary GBB trace. Each target stores
`A7` at `$7F:2040` and the final NMI pointer reads `00 00 00`.
This supplies direct emulator reference evidence for the two
cartridge-visible behaviors. The original programs' viewport after
the return and physical cartridge behavior remain open.
The before/after logs, authored cartridge and input script are under
`build-sgb-portable/cartridge-null-nmi-v1/`. The widened cartridge SHA-256 is
`74812e78c98549333ab8fb34f072a0464726531d81663c68552cbc5df57ecf73`.
The preserved-width cartridge SHA-256 is
`5562d0833c395cd587df63b81251d4f48267039510830b4188db7f6531cbc824`.
The nine selected native contracts pass. ASan and UBSan pass for the
CPU implementation and focused test, with leak detection disabled
after LeakSanitizer reported that it could not run under ptrace.

```sh
result=build-sgb-portable/cartridge-null-nmi-v1
trace=build/gameboy_snes_65c816_apu_trace
"$trace" /path/to/sgb2.program.rom /path/to/spc700.rom --sync-gb-sgb2 \
  "$result/reference-jump-preserved-width.gb" /path/to/sgb2.boot.rom \
  --native-gb-input --input-script "$result/reference-jump-input.txt" \
  --ppu-dma-timing --host-bus-timing --fractional-apu-sync \
  --icd-packet-trace --instruction-limit 15500000 \
  --host-wram-output "$result/reference-jump.wram"
```

Use the `wram-final` build and pass `--wram` to an external checker. The
fixture uploads its own 65C816 programs, checks near and far returns,
checks the final byte of a transfer, and verifies that a wrapping write
leaves the existing transfer intact. Each test program changes the
display color to report execution. A following game palette command
confirms regular packet handling resumes.

All eight steps passed on both models in bsnes 115 and ares v147
(`ares-no-simd`). bsnes also passed reset and the border, multiplayer and
settings witnesses for both models. The preceding firmware failed at the
first jump. Two fresh builds produced the same artifacts. The GBB host
startup and audio witness still passes with these binaries.

| File | SHA-256 |
| --- | --- |
| `sgb1.sfc` | `5b0ea7c1df19f64107edb48146805214824822afe1f864fdd9160b59bf2e1e72` |
| `sgb2.sfc` | `07a85a766e77c6f0fd5cdfb4640ee403bc8a3f698bd7d53838552c5f2ce79a6c` |
| `wram-commands.gb` | `57f612f877780134bf3accf93cc0d27f58790b89f8f56bf8bcb4c5ba33bdc6d2` |

### Screen transfer frame and packet order

The authored `transfer_window.asm` fixture writes the visible guest-frame
number into one bitplane of every tile after sending `DATA_TRN`. The
checker reads each of the 13 transferred tile rows from cartridge-owned
SNES work RAM and timestamps packet reads and destination writes.
Guest frame one is the first visible frame following the first stamp.
An independent control keeps the transfer screen at color zero and sends
`DATA_SND` across the end of the destination range. The last byte inside
the range and the first byte outside it distinguish whether the direct
write survived the screen transfer. [Screen-transfer preparation and timing](https://eldred.fr/pandocs/SGB_VRAM_Transfer.html) ·
[DATA_SND and DATA_TRN formats](https://eldred.fr/pandocs/SGB_Command_System.html#sgb-command-0f--data_snd).

| Mesen 2.1.1 mode | SGB1 original / open captured guest frame | SGB2 original / open captured guest frame |
| --- | ---: | ---: |
| NTSC | 2 / 2 | 2 / 2 |
| PAL | 4 / 2 | 4 / 2 |

PAL uses the corresponding open images and forces PAL timing on both
caller-owned original programs. That comparison does not establish a
native PAL retail schedule. The first difference is the original host's
read of the ICD packet latch. From the guest marker immediately before
transmission, the original latch read occurs after 356,322–363,828 master
clocks in NTSC and 961,400–971,814 in forced PAL. The open program reads
after 106,268–108,784 clocks in those trials. The destination writes
begin near the end of the selected guest frame and finish after it.
The frame numbers in the table come from the transferred bytes.

On NTSC SGB1, sending the overlapping `DATA_SND` immediately after
`DATA_TRN` leaves `A6 3C` at the two checked addresses on the original
and `00 3C` on the open program. The original trace observes the later
packet and its direct write. It sees neither the earlier packet read
nor a full destination copy. The initial byte at `$7F:2000` also
retains its seed. The open trace observes both packet reads, the direct
write, then the completed screen copy. This difference is consistent
with a newer packet replacing the unread ICD latch during the original's
longer polling interval. The trace gives no reason to reverse two
accepted commands. Sending the direct write four guest fields later
allows the screen transfer and preserves `A6 3C` on both programs.

The probe makes no firmware timing changes. A phase sweep shifts the
request within the guest frame by 1, 800 and 1,650 iterations of a 28-clock
loop, then writes the first stamp at the following Game Boy VBlank. Both
program sets copy stamp 1 across all 13 rows in NTSC for each phase. On
each original board, the delay from request marker to `$7000` read falls
by more than 230,000 SNES master clocks from the first to last phase. The
replacement still reads the latch between 106,248 and 108,802 clocks
after the marker. It receives the packet before the first stamp, while the
original NTSC SGB1 reads it just after that stamp. The capture result alone
cannot distinguish these two polling schedules.

In forced PAL, the locally supplied NTSC programs read the packet during
stamp 2 and copy stamp 3. Both PAL replacement builds copy stamp 1 at each
phase. All 24 reads across boards, regions and firmware sets return complete
rows from one stamped frame. The forced-PAL measurements characterize this
emulator configuration. Native retail PAL timing remains unverified.
The exact reports and input hashes are in
`build-sgb-portable/cooperative-promotion-v2/transfer-request-phase/`.

The exact `80c9685b` programs repeat the comparison at delays of 1, 64
and 176 iterations. All 13 row histograms match the original on both
NTSC profiles and all three cartridges. The original SGB1 reads the
packet 12,380–12,648 master clocks after the first stamp, and original
SGB2 reads it 3,326–3,416 clocks before that stamp. The two replacement
programs read it 220,024–250,666 clocks before the stamp. In forced PAL
the two original programs still copy stamp 3 and the replacement
programs copy stamp 1. Each 4 KiB copy contains just one stamp plus the
unchanged zero bitplane. The comparison uses the same cartridge ROM
hash in each pair. The reports are in `icon-retention-v1/transfer-reference/`
under `build-sgb-portable/cooperative-promotion-v2/`.

The `1db40fb0` images repeat the delay-1 and delay-176 measurements
in Mesen with the open IPL. In all eight board, region and cartridge
combinations, the captured data includes all 13 rows from the same
stamp 1. This preserves the earlier replacement behavior. The forced
PAL reference difference remains open. Latest reports are under
`cooperative-promotion-v2/late-tie-ram-map-v1/window-2026-12-27/`.

| Cartridge | SHA-256 |
| --- | --- |
| Seven-frame stamp | `39901e0298a4e88015f3264620182113a87be982f60617ee1506db087d2784bf` |
| Immediate direct write | `4e353a5b5ee011f7390386a4a559fe03e99f0b8a3b764621ac19a446ec7d17aa` |
| Direct write after four fields | `15b8ff4359ba830ba3bd3efd1e2af885dba40ec9426e07ef134983154753692b` |
| Request phase 1 | `ca1e787506c5e8edf9068514bcc6ed9f027d4d9e5a9dcd2e9d5e8836ce979b04` |
| Request phase 800 | `3c7193e22d75738d11021a83ef8f39a1abe55071f820bf518947b14db84bb8ac` |
| Request phase 1650 | `efbb23508c06335373327c807b28d73fa526c33e66e0c58c6407d89bf29b7707` |

Reports and the earlier single-frame pulse controls are under
`build-sgb-portable/cooperative-promotion-v2/screen-transfer-window/`.

```sh
root=build-sgb-portable/cooperative-promotion-v2
python3 -B scripts/probe_sgb_transfer_window.py /path/to/Mesen \
  "$root/score-after-admitted-assets/final-pal" sgb2 pal "$root/data-trn-pal.json"
python3 -B scripts/probe_sgb_transfer_window.py /path/to/Mesen \
  /path/to/local/reference-images sgb1 ntsc "$root/data-trn-order-reference.json" \
  --original --follow-up 0 --follow-up 4
python3 -B scripts/probe_sgb_transfer_window.py /path/to/Mesen \
  "$root/mask-lcd-precedence/corrected-pal" sgb2 pal "$root/data-trn-phase-pal.json" \
  --delay 1 --delay 800 --delay 1650 --timeout 180
```

#### Stable DATA_TRN across request phases

The extended Mesen 2.1.1 probe timestamps the final JOYP release of
the initial `DATA_TRN` packet. It also offers a cartridge variant that
draws a distinct 4 KiB test pattern before the request and leaves it
unchanged. At the fifth Game Boy VBlank entry after transmission, the
probe compares all 4,096 destination bytes against the authored pattern.
This checkpoint can occur before five complete Game Boy frame periods
have elapsed. The cartridge prepares the transfer using the documented
requirement to hold its video payload stable.
[SGB screen transfers](https://eldred.fr/pandocs/SGB_VRAM_Transfer.html).

| Mesen mode | Firmware | SGB1 complete at checkpoint | SGB2 complete at checkpoint |
| --- | --- | ---: | ---: |
| NTSC | Replacement `9a360b63` | 5/5 | 5/5 |
| PAL | Replacement `9a360b63` | 5/5 | 5/5 |
| NTSC | Caller-owned originals | 5/5 | 5/5 |
| Forced PAL | Same caller-owned NTSC originals | 2/5 | 2/5 |

Across the ten stable PAL runs, the replacement reads `$7000` 6–9,136
SNES master clocks after the final JOYP release and finishes the
destination write 620,902–921,106 clocks after release. The forced-PAL
originals read the packet after 441,492–780,494 clocks. At the first
three phases the copy finishes 70,308–75,498 clocks after the checkpoint
and the snapshot differs in 833 bytes on SGB1 and 775 bytes on SGB2.
This identifies late polling and destination writes in the forced-PAL
setup. Timing on an original PAL system remains unverified.

The changing-payload cartridge separately confirms a frame-selection
difference. At delay 1,850 the packet crosses into Game Boy VBlank.
The replacement captures the initial zero frame before the cartridge's
first stamp, on both boards and regions. With the other four delays
it copies stamp 1. The NTSC originals copy stamp 1 in all five cases.
The forced-PAL originals copy stamps 3, 3, 3, 2 and 2. Each capture
contains a single complete stamp. Both cartridge variants reproduce
their observations with the extra JOYP callback installed.
The stable-payload result supports keeping the existing replacement
transfer schedule.

The exact reports contain program, bootstrap, IPL (when injected),
cartridge and observer hashes. They are in
`build-sgb-portable/pal-transfer-followup-v1/complete-request/`.
On Linux hosts where Mesen 2.1.1 throws `std::bad_cast` on startup,
the runs use .NET's invariant globalization mode. With RGBDS 1.0.1
and an X11 session, reproduce a profile with:

```sh
export DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1
python3 -B scripts/probe_sgb_transfer_window.py /path/to/Mesen \
  /path/to/checked-pal sgb2 pal stable-pal-sgb2.json \
  --stable --delay 1 --delay 640 --delay 1280 --delay 1850 --delay 2270
```

Use the corresponding model and region to reproduce the other reports.
Omit `--stable` to reproduce the stamp sweep. For forced-PAL reference
runs use the local original program and bootstrap directory and pass
`--original`. The stable checker returns a failure status and saves
the report when bytes differ at the checkpoint.

The final PAL viewport images from `6fcb3f0f` also pass all five
stable-payload phases on each board. The exact-input rerun is in
`build-sgb-portable/pal-viewport-followup-v1/final-stable/`.

## Cartridge-callable SNES routines

The cartridge can install the command hook at `$00:0800` and place its
routine anywhere in `$00:0800–0AFF`. The hook receives the command ID at `$02C2`
and the first packet at `$0600`. It can return normally or discard
its return address to suppress dispatch. Original software also calls
the packet poll entry points at `$BBED/$BBF0` and the synchronous screen
capture entry points at `$C58D/$C590`. The replacement supplies those
entry points through its own packet and scanout routines. Their outputs
use a staging buffer in bank `$7E`; the caller reads the pointer at
`$0284`. [Public compatibility interface observations](https://github.com/nitro2k01/sgb-dumper).

The authored `--wram` case now installs a hook, observes the command ID
and verifies cartridge execution, near and far returns, and transfer
markers on both boards in bsnes and GBB. Its previous version did not
exercise the hook.

A separate cartridge now calls each poll/capture pair from code it uploads
with `DATA_SND`. It verifies every little-endian word in the 4 KiB image
through the returned `$0284` pointer and checks that `$7F:0000` is untouched.
It then polls for a packet sent by the Game Boy after `JUMP` and checks the
mirrored command ID, first byte and last byte. The LCD-off control fills
the staging image with a nonzero value before the call and requires the
call to return with all 4 KiB cleared. The test records the final WRAM
marker in GBB and uses four green screen corners as its result in bsnes.

```sh
root=build-sgb-portable/cartridge-abi-v1
python3 -B scripts/check_sgb_cartridge_abi.py /path/to/portable-pal sgb2 \
  "$root/capture-poll.json" --libretro /path/to/all-open/bsnes_libretro.so
python3 -B scripts/check_sgb_cartridge_abi.py /path/to/portable-pal sgb2 \
  "$root/capture-timeout.json" --gbb build/gameboy_snes_65c816_apu_trace \
  --alias --lcd-off
```

The 16 cases per engine cover both entry-point pairs, both boards, both
regions and both LCD states. They use the SGB program images from `0a794fb`.
The LCD-off result documents the replacement's timeout contract. Original
firmware timing, overlapping calls and caller register preservation beyond
what the current witness uses still need separate qualification.

Cartridge code can also call the sound-transfer entries at
`$C573/$C576`. Both replacement entry points use the bounded scanout
reader and the normal SOU_TRN list validator and uploader. If scanout
stops, the incomplete list is discarded. If a previous score driver is
still becoming ready, the completed capture waits for its usual upload
slot. Direct SOU_TRN commands still work without a cartridge hook.
[Sound hook entry addresses](https://forums.nesdev.org/viewtopic.php?p=207114) ·
[SOU_TRN block format](https://eldred.fr/pandocs/SGB_Command_Sound.html#sgb-command-09--sou_trn).

An independently authored Game Boy cartridge installs a short routine
at `$0900` and redirects the command hook at `$0800`. It marks entry,
calls a selected address, marks return, and suppresses a duplicate
dispatch. The uploaded SPC program at `$2A00` writes `A1` to port 3.
Both markers are required. Before the new entry points, the same
cartridge stops the native trace at `$80:C573` on opcode `00`, before
the transfer. The Mesen probe observes the cartridge's writes and the
SPC handoff without changing execution. Its optional open IPL mode
installs the replacement IPL at reset and verifies execution of its
reset vector.

```sh
root=build-sgb-portable/spc-handoff-phases-v1
python3 -B scripts/probe_sgb_apu_takeover.py \
  build/gameboy_snes_65c816_apu_trace "$root/checked-pal" \
  "$root/hook-native.json" --model sgb2 --hook c573
LD_PRELOAD="$(c++ -print-file-name=libstdc++.so.6)" \
  python3 -B scripts/probe_sgb_apu_handoff_mesen.py /path/to/Mesen \
  "$root/checked-pal" "$root/hook-mesen.json" --model sgb2 --case single \
  --lead-frames 4 --hook c576 --phases --open-ipl --region pal
```

With cc65 and RGBDS available during CMake configuration,
`ctest --test-dir build -R '^gameboy_sgb_portable_sound_hook$'`
builds the two regional image sets, exercises all eight board, region
and address combinations, and checks cartridge port ownership in all
four profiles.

In the private black-box controls, both original programs return through
`$C573` and deliver all five authored SPC bytes. Neither emits the
port marker with entry `$2A00` or `$0400`. Calling `$C576` directly
on these two original images reaches the hook but does not return by
field 600. The replacement accepts either address. These runs
qualify the cartridge-facing addresses and the replacement's transfer
behavior. The original revision that selects `$C576` and the retail
RAM-side loader handoff remain unverified.
Only bounded markers, phase timestamps and input hashes are retained.

| Caller address | Authored cartridge SHA-256 |
| --- | --- |
| `$C573` | `e3b00282237e00285f9bf2b577a67733b5693f8966ada28de0c8d65bc5ee7e11` |
| `$C576` | `b4e175f9d7ebbc82ca8e31445ca62f05a98141a1851d1d8c7ac9e754a8e8091d` |

Mesen 2.1.1 with the open IPL verifies both aliases on both boards in
NTSC and PAL. It sees host transfer start, complete delivery, the
host's execution request and the first authored SPC instruction in
order. The loop writes exactly one marker in each run. These qualification
reports are in `build-sgb-portable/spc-handoff-phases-v1/mesen-final/`.
GBB's native host passes the same eight alias calls and all four direct
two-upload controls. All-open bsnes also passes cold boot, all eight
button and release checks, reset, and the nine SOU_TRN PCM observations
on each profile. The exact full-suite manifests hash to
`c12996fd91bc009f53709388c64210b3df851b3afd5a5d74f4d3b8aa9b679d7d`
for NTSC and
`6a6913183c80830c9ce6be5aa95d6218e42c4154e59dff91b2b82fc81de5c8e4`
for PAL. All authored cartridge, GB bootstrap and IPL checksums match the
preceding suite.
The same binaries pass 16 earlier packet-poll and capture cases each
in GBB and all-open bsnes, including the LCD-off timeout and stale-data
checks. The 16 additional bsnes checks cover cartridge WRAM, exactly
1,024 elapsed score events, loop state across an event page, and whole
console replay. Mesen also reproduces 15 timed DSP writes after restore
on all four profiles.
The continuous all-row bsnes witness keeps all 18 rows coherent through
180 samples per profile. Its 179 adjacent intervals contain 145 and
148 distinct updates in NTSC and 164 and 161 in PAL, in board order.
The same counts are observed on the previous images after the same
250-field settle.

The optional GBB test with a caller-owned original SGB2 program and
Donkey Kong exercises a stock mute packet and a separately substituted
audible packet. The old synthetic assertion expected an unsupported
instruction to stop the trace. The current trace completes at its
instruction bound and reports 88,880 nonzero PCM samples after the
substituted packet. The test now requires the bounded completion and
retains all packet and PCM checks. It passes in
`functional/local-original-handoff-corrected.log`. The separate
original-firmware title playback diagnostics hit their 180-second
wall-clock limits under shared load, including an isolated-job retry
of the basic title PCM case. Those timeouts leave their results open.

The `$0900–09FF` page now belongs to the cartridge hook window. This
admits the executable workspace used by the documented SOU_TRN
preparation sequence. The replacement's own sound-transfer handler
continues to accept direct requests. The one-pixel Undo plane formerly
in that page moves to `$7E:0C00–0CFF`, below the saved audio regions
and native stack. The write guard rejects a range that crosses `$0B00`
and checks the WRAM mirror bank before accepting any bytes.
[SOU_TRN initialization workspace](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=179).

In the updated `--wram` witness, independently authored hook code jumps
through `$0900`, stores `39` at `$1821` and preserves the command ID.
It also verifies that a two-byte transfer at `$0AFF` leaves the existing
boundary byte intact. Both preceding images stop at `$80:0900`. Both
updated models reach all seven native WRAM markers in NTSC and PAL.
The graphics check uses the red backdrop from the hook, followed by
palette and cartridge upload controls. Reports are in
`build-sgb-portable/sound-hook-extension-v1/`.

```sh
root=build-sgb-portable/sound-hook-extension-v1
trace=build/gameboy_snes_65c816_apu_trace
python3 -B scripts/build_sgb_portable.py "$root/repro-pal" --region pal
python3 -B scripts/check_sgb_portable_gbb.py "$trace" "$root/repro-pal" \
  "$root/repro-wram-pal" --wram
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$root/repro-pal" sgb2 "$root/repro-bsnes-wram-pal" --wram
```

The Game Boy test cartridge hashes to
`10defcc889db82adc46e8deb5dccf86a4180b7fd939629fcc62b11c65986309e`.
GBB and Mesen 2.1.1 still execute both cartridge-owned SPC programs
and observe the intervening IPL on all four profiles. The fresh-process
bsnes battery check passes all sixteen stages.
Ares v147 completes the eight WRAM operations and shuts down with the
quit hotkey in each profile.
All twelve all-open bsnes checks pass across the four profiles for
cartridge WRAM execution, its isolation from drawing, and one-pixel
Clear and Undo across the full character pool.
The 180-field all-row cadence samples match the 30-region milestone
at the same settle point. The GBB SGB2 cable reproduces its exchanged
bytes after restoring mid-byte in both directions and regions. The
SGB1 controls still see the disconnected serial line.
All four bsnes save-state runs reproduce their five framebuffer
checkpoints and the expected audible effect. PCM differs after restore
in these bsnes runs. Mesen's separate timed DSP replay checks remain the
evidence for exact DSP register timing on qualified images.

The subsequent `jump-nmi-v1` cartridge also supplies an NMI vector with
`JUMP`. After waking from the bounded marker wait, it disables NMI and
returns to the firmware. The cartridge handler writes `C7` to `$1822`,
its foreground code preserves the red backdrop check, and the remaining
steps repeat near and far transfers and jumps. Both boards and regions
reach all eight WRAM markers with the exact workspace-fix program and
bootstrap images. The fixture has SHA-256
`f4f693556f774cbb8f343d5c27e541600b6d3e3088466863a1b109dedf16d9e3`.
The controller schedule makes room for three extra upload packets
before it attempts the near jump.
All eight WRAM and drawing isolation runs pass in all-open bsnes.
Zeroing only the test cartridge's NMI vector field gives the default
firmware interrupt handler. Both GBB control runs then retain the
other hook markers while `$1822` stays zero. The emulator binaries
in the existing archives are byte-identical to these images. The
updated test suites have manifest SHA-256 values
`0b0a486e670b38df48782537a7fd183c932f4cdc979cb086d232e252e1d601d3`
and `9f3592676a30b5a847c5704237ca6c199c61106cace0ee70624e649a6e21cb01`
in NTSC/PAL order.

The `wai-cartridge-v1` witness replaces its marker polling with the
65C816 `WAI` instruction. It changes the palette to red only after the
cartridge-supplied NMI writes `C7` to `$1822` and returns. This makes the
visible result depend on interrupt delivery. Before GBB's bounded host
implemented `WAI`, the trace stopped at `$00:185F` on opcode `CB`.
The portable SNES program images are the same as the workspace-fix
exports. The new fixture has SHA-256
`b22182bcbd460bb601921b3668a9e5ce9b8d562184c5ab10014d69bac0daf667`.
All four GBB profiles reach the eight WRAM markers. All four all-open
bsnes v115 runs pass the eight picture checkpoints, including the
NMI-dependent palette and the following cartridge commands. Reduced
reports are in `build-sgb-portable/wai-cartridge-v1/`. The full suite
manifest hashes are
`ce806275ea57c11f4a5bbfcb1650db586d73939c6b577657aeb60140098cb5f0`
and `6e7d2a8111d7eab45a391152ae04c7aa8c378dde26efddd3f80eaed972b5a738`
for NTSC and PAL.
The four native host and CPU contracts pass. The three ASan/UBSan
contracts also pass with leak detection disabled. Their logs are
`native-final-ctest.log` and `sanitizer.log` in the same directory.

GBB advances the SNES clock, Game Boy and APU during `WAI`.
VBlank NMI and timer IRQ release the wait. With IRQ masked, execution
continues after `WAI` without stacking an interrupt. With IRQ unmasked,
the handler stacks the successor address and `RTI` returns to it.
The host retains that wait across save/load in [GBBSHOST v7](sgb-host.md#whole-host-snapshots).
The CPU instruction and wake path follow the published documentation
within the timing granularity of GBB's bounded host.
[WDC data sheet, §7.13](https://www.westerndesigncenter.com/wdc/documentation/w65c816s.pdf#page=52)
and [SNES wake timing notes](https://wiki.superfamicom.org/timing#instructions).

```sh
for region in ntsc pal; do
  suite="build-sgb-portable/wai-cartridge-v1/final-$region"
  python3 scripts/build_sgb_portable.py "$suite" --region "$region"
  (cd "$suite" && sha256sum -c SHA256SUMS)
  python3 scripts/check_sgb_portable_gbb.py \
    ./build/gameboy_snes_65c816_apu_trace "$suite" "wram-gbb-$region" --wram
  for model in sgb1 sgb2; do
    python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "wram-bsnes-$region-$model" --wram
  done
done
ctest --test-dir build --output-on-failure -R '^gameboy_(sgb_host|snes_audio_host)_contract$'
```

The privately supplied North American Battle Arena Toshinden sends eight
`DATA_SND` packets for an extended code upload in the low hook page. In
Mesen 2.1.1 the original SGB2 program stores the cartridge's bytes there.
The preceding portable build accepts only `$0800–0802` and discards these
packets. No firmware or cartridge code was taken from the trace. Widening
the first cartridge window to a page uses previously unallocated firmware
WRAM and retains the complete-span check at its upper edge. The authored
WRAM test uploads independent code at `$0860`, checks a byte at `$08FF`,
tries a two-byte store across `$0900`, and jumps through the command hook.
The prior build leaves the backdrop white instead of red at the near jump.

This change resolves the rejected writes. Toshinden still shows a held
picture and silence over the sampled post-Start interval on both boards
in bsnes v115. The opaque SGB2 reference reaches a different display
and nonzero PCM under the same input sequence. The trace also shows
`$0C4F` changing with the original program, followed later by
changes in `$00C9–00CB`. These are observations. Their interfaces and
the cause of the remaining gameplay difference still need qualification.
Do not treat the hook-page check as a gameplay compatibility result.

The upgraded `wram-commands.gb` hashes to
`973ab1895a79a72407098900a3676223f85dead73e9123a0da23b1b3b9734bbf`.
GBB's bounded host recovers all five WRAM markers on both boards after
231 and 230 guest frames. The extended packet sequence uses the
3.8-million-instruction bound and keeps the original marker assertions.
Both Mesen NTSC startup and input witnesses pass with the open IPL. The
all-row bsnes sample retains 143 and 150 coherent updates out of 179.
The `low-wram-hook-v2` NTSC and PAL full suite manifest hashes are
`9c265d1cbcd77699734301c3b5f96bb2815c7db28186d71d64762fdeab6d0c85` and
`81241525bc3bf1182524c3282114e8c4a05aa9f1a9f6618e24b5f15c5122c888`.
All eight WRAM and drawing-isolation checks pass across the four board
and region combinations. The updated cartridge fails at the near jump
with both preceding NTSC firmware images. All 17 tests in shard 2 of
the 32-shard NTSC bsnes selection pass on this build. The shard covers
startup, drawing, menu commands and uploaded music.

A bounded Mesen comparison reads the hook page after each field. With
the replacement, the eight game writes first change the page over SNES
fields 207–236. The old replacement page stays constant during those
fields. The reference's page already contains different code at field
160 and remains constant during that interval. The observations do not
identify who initialized it. A follow-up starts both emulations with
zero-filled RAM and observes the reference executing `$00:0808`,
`$0810` and `$0860` from field 385 and writing to `$7E:C001` at field
419. The stack records the return word `$BAA6` at entry to `$0808`.
The return word `$BAB8` at entry to `$0810` remains through `$0860`.
The replacement invokes its ordinary hook at `$80:0800` and
does not enter those additional addresses in the sampled window. Its
packet trace still shows the subsequent palette and attribute commands.
This narrows the next comparison to the caller of `$0808` and the
contract for the side effects during that service. The address and final
state differences alone do not identify a safe implementation. The local
reports are `toshinden-first-control-divergence.csv`,
`toshinden-low-wram-call-observation.csv`, `toshinden-wram-page-packets.csv`,
`toshinden-wram-packet-metadata.log` and `low-wram-hook-v1-title-check.json`.
The protocol observations do not require preserving executable ROM or
WRAM contents from the original.

A control run of the authored `viewport.gb` with the original SGB2
program reaches those same three addresses from field 385 and makes the
same `$7E:C001` writes starting at field 419. The viewport fixture has
no RAM upload commands. The calls are part of the original program's
ordinary display service. Their appearance in the first title trace
cannot identify a Toshinden-specific dependency. The control recorded
read and execution metadata in `low-wram-caller-observations.csv`.

The previous post-Start sample also depended on when the input reached
the Game Boy. In Mesen 2.1.1, both programs share the same open SGB2
bootstrap, start with zero-filled RAM and deliver Start and A through
the Game Boy's JOYP register. The original holds the Game Boy in
bootstrap code past field 320. The replacement reaches the cartridge's
initialization at field 120 and produces fourteen new
audio-register writes before field 420. The original produces those
fourteen writes during fields 681–716. Later Start and A edges reach the
replacement and it issues hundreds of new audio writes at fields
1001–1200. The sample log is `toshinden-guest-io-observation.csv`.

An input comparison anchored to the guest's first LCDC write of `93`
reaches that event at fields 869 and 800 on the original boards and at
479 and 489 on the replacement boards, respectively. All four runs
observe between 48 and 54 JOYP reads with Start pressed after the
scripted eight-field press. Each returns to the same repeated guest
polling range, with no new audio-register writes in the anchored input
window. The trace is `toshinden-guest-phase-observation.csv`. The chosen
LCDC event is a reproducible alignment point for this cartridge.

In stock bsnes v115, the same cartridge and portable SGB2 image also
produce changing viewport pixels and nonzero PCM at additional input
offsets. An initial 320-field settle gives a subsequent peak of 4,251.
A 620-field settle gives a later peak of 6,973. With a 420-field settle
and sixteen repetitions of Start, release, A, release, each lasting
fourteen fields, the replacement shows nineteen distinct viewport
hashes and reaches a peak of 8,120 after the initial settle. The
original also changes the viewport and emits nonzero PCM in the pulse
sequence. These tests establish that the earlier held-image interval
does not persist across inputs. They leave the title's visual, gameplay
and waveform agreement unquantified. Only viewport hashes, color counts
and PCM peaks are retained in `toshinden-viewport-input-offsets.json`.

In PAL, a fixed title smoke sequence still ends with two quiet stages on
both `d759486` and `b7fbd37`. Earlier stages in those runs have audible
output. Repeating the sixteen Start and A pulses with the `b7fbd37`
archives gives 17 and 18 distinct post-settle pictures and PCM peaks of
8,607 and 8,757 on SGB1 and SGB2 in all-open bsnes. The ROM and emulator
hashes are retained in `deferred-promotion-trial/toshinden-*.json`.
The strict final-interval result remains recorded. The pulse check
establishes activity after input and leaves longer gameplay unqualified.

The standard `62a4775` images also boot local copies of Donkey Kong
Land 2, Killer Instinct, Mole Mania, Pokémon Gold and Pokémon Yellow
in all-open bsnes v115 on both boards in both regions. The latter two
boot through the monochrome Game Boy path. All twenty runs produce
distinct viewport pictures and some audible output. Eighteen pass the
strict seven-stage check, which also requires sound in the last interval.
The two NTSC Killer Instinct runs reach four distinct pictures and early
PCM peaks of 6,535 and 6,460, then finish the original A and Right
sequence with quiet intervals. The PAL runs reach final peaks of 9,547
and 9,217 at the same host-field counts.

A fresh NTSC run of each board reproduces all seven original
measurements, including the quiet tail. Append Start, A, B and
A+Right presses of four fields each, with neutral intervals of 60,
60, 56 and 56 fields respectively. The viewport continues changing
and the final PCM peaks reach 11,405 and 10,920. This confirms
the quiet tail can end after input. The original strict results and
the separate extended runs remain in `cartridge-startup-extended/`
under `cooperative-promotion-v2/fallback-retained-cache-trial/`.
Reports contain hashes, input intervals and audio peaks. These runs
cover startup and limited input sequences.

```sh
python3 -B scripts/check_sgb_portable_title_smoke.py /path/to/bsnes_libretro.so \
  build-sgb-portable/cooperative-promotion-v2/fallback-retained-cache-trial/suite-ntsc \
  sgb2 /path/to/your/cartridge.gb title-smoke.json
```

The North American Space Invaders cartridge with SHA-256
`1d272eb5ea816c24a6dc8a6c09e3068f1948a636bd9a7e4b7f9cb23aab609d79`
exercised the extra entry points. The previous firmware reached an absent
routine at `$00:BBF0`. With the entry points present, the GBB diagnostic
host observed the cartridge consume the hook, transfer 15 blocks to
bank `$7F` and jump to `$7F:0103`. To replay, hold Right on GB frames
360–374 and Start on 400–424. Run the synchronized trace with
`--native-gb-input --host-serial-after-frame 426 --icd-packet-trace`; the
last option emits at most 512 packet records. The input switch lets
cartridge-owned controller writes reach the GB after scripted menu input.

The first compatibility build remained on a black viewport after Arcade
selection in bsnes and ares. With the direct page and data bank fix
below, bsnes reached the same native Arcade screens on both models.
The initial Arcade copyright, Taito logo, title transition and final
title each matched all 57,344 pixels against the private original at the
same scripted capture point. The GBB host can observe the upload and
handoff and has no standalone SNES renderer. Commercial captures and
packet dumps remain local.

Both bsnes board profiles also reached live gameplay via the Arcade mode
and screen-type menus. The observed progression includes the one-player
prompt, the opening player animation and a board with invaders, shields
and the player ship. These are local captures of the caller-owned game.

The later drawing slot reuse binaries run the same 22 input and wait
steps on both boards in NTSC and PAL. All four reach the native
full-screen Arcade sequence and continue changing pictures. The NTSC
Start step reaches PCM peaks 17,348 and 17,443 by board. PAL reaches
17,286 and 17,475 at the earlier Start step in that region's sequence.
The preceding builds' exact picture hashes do not reproduce on this
input schedule. The color counts and audio peaks corroborate progress
through the takeover. A phase-aligned picture comparison is still open.
The reports identify the core, firmware, cartridge and input schedule
in `pixel-pair-packing-v1/checked/arcade/`.

The workspace-fix images repeat the same regional input schedules in
all-open bsnes. The viewport samples change on both boards in both
regions. The observed PCM peaks at Arcade entry or its Start step are
17,724 and 17,306 in NTSC and 17,768 and 17,750 in PAL. These captures
cover takeover and the sampled input sequence. Later play and the
quiet tail still need verification against a phase-aligned reference.
Only image hashes, input steps and PCM measurements are retained in
`build-sgb-portable/sound-hook-extension-v1/arcade-*.json`.

The `4fc0875` archives repeat the same 22 steps and cartridge hash on
both boards in each region. Each matches 20 viewport hashes from its
earlier replacement run. The two changed checkpoints depend on the
profile. The NTSC Arcade Start step reaches peaks of 17,662 and 17,206.
The earlier PAL Start step reaches 17,303 and 17,364, followed by
peaks of 1,966 and 1,921 in the next observation. Each profile still
shows two distinct viewport hashes across the last four samples. The
reports are `arcade-*.json` in
`cooperative-promotion-v2/boot-ipl-byte-loop-trial/`. These bounded
observations leave phase-aligned gameplay and the quiet tail open.

The `80c9685b` images repeat the same authored input plan. In order
SGB1 NTSC, SGB2 NTSC, SGB1 PAL and SGB2 PAL, the Arcade Start stages
peak at 17,504, 17,496, 17,423 and 17,090. Each run has two distinct
viewport hashes across its final four samples. Both SGB2 profiles
match all 22 earlier viewport hashes. Both SGB1 profiles match 20
of 22. The generic Start/A/Right smoke check reaches changing pictures
but its final audio window stays quiet, and it does not exercise the
Arcade entry plan. The exact plan, input hashes, measurements and
local replay script are in `icon-retention-v1/arcade-replay/` under
`cooperative-promotion-v2/`. The suite retains only scalar results.

The `9a360b63` archives repeat the same 22-step Arcade input plan with
the same cartridge and bsnes core hashes. Both boards and regions
reach changing native Arcade pictures. Each run has two distinct
viewport hashes in the final four samples. The Arcade Start peaks
are 17,682/17,530 in NTSC and 17,384/17,090 in PAL, in board order.
The four runs match 21/22, 22/22, 20/22 and 20/22 earlier viewport
hashes respectively. The playback observations are in
`build-sgb-portable/cartridge-null-nmi-v1/arcade-replay/`.

The resident driver now interprets `$FE` on SPC input port 0 as a return
to IPL. The firmware's ordinary mailbox skips that token. An independently
authored JUMP program requests the IPL, waits for `AA BB`, and changes the
display color and WRAM marker only after the handshake. Both models passed
this case in bsnes and GBB using the `arcade-ipl-final` build.
[APU boot request used by cartridge programs](https://eldred.fr/pandocs/SGB_Command_System.html#sgb-command-12--jump).

In the private bsnes run, all fifteen 4 KiB regions at `$7F:0100–F0FF`
matched the corresponding regions in a state made with the original
firmware at host frame 1450. The black viewport persisted with IPL re-entry
support, so the picture failure occurs after delivery of the bulk program.
In GBB, the same IPL change let the cartridge leave the initial audio wait
and exposed the SPC700 `EI` opcode in its newly loaded program. GBB now
supports `EI` and `DI` with three-cycle flag tests.
[SPC700 instruction reference](https://snes.nesdev.org/wiki/SPC-700_instruction_set).

The cartridge then switched direct page to `$1000` and requested another
set of transfers. The compatibility entry points now establish their own
direct page, bank and register widths before polling packets or capturing
the screen and restore the caller's context on return. The GBB trace
advanced from a zero opcode at `$7F:2000` to executed code at
`$7F:224A`. Supporting the cartridge's SPC startup also required
`DEC A`, `CMP A,!abs` and `MOV dp,dp` in GBB.

The bounded GBB host can now deliver a VBlank NMI to cartridge code. The
test checks the vector with IRQs masked and restores a pending interrupt
into a separate host instance. The internal `GBBSHOST` snapshot format
is version 6 and retains the live divider phase and the optional console
amplifier state. Version 3 restores the
current NMI input level and clears the pending edge, which was absent
from that format.
[SNES NMITIMEN and RDNMI behavior](https://snes.nesdev.org/wiki/MMIO_registers#NMITIMEN).

## Cartridge start-up checks

The portable ROM displays an independently drawn **GO BIGGER BOY** /
**READING GAME** card while uploading the resident SPC code and
receiving the Game Boy header packets. It restores the gameplay layers
as soon as the header is accepted. A rejected header takes the existing
error path. Startup continues polling controllers and permits the
Commander power-on option. The card adds no wait to cartridge startup.
During VBlank a small progress strip advances as the host receives each
checksummed header chunk. It uses the replacement font and palette. The
retail program runs a longer animated presentation.

With the authored `viewport.gb` in bsnes v115, the `--startup`
witness verifies the text during setup, followed by the entire
viewport and a worked A input, at cold boot and after reset. Both
profiles pass in NTSC and PAL. The previous firmware fails at the
first text checkpoint. In ares v147 both boards also boot through to
the game and pass all eight press and release checks using their own
Game Boy bootstrap. Both Xvfb runs require forced shutdown.
The `startup-splash-v1` full-suite manifest
SHA-256 is
`6d4546ade371c93c3d537da8306699e7385ee6a974170af59c675735e25269b1`
for NTSC and
`37bab0eddefdf9b6991fb73120f92a14855ecb9c52e792617a6364ff2c8b3cdb`
for PAL. All seven files in each `standalone-startup-v1` region folder
are byte-identical to their full-suite equivalents.

With `startup-progress-v2`, bsnes v115 observes zero segments at host
frame 25 and two at frame 50 for both NTSC boards. PAL advances from zero
to four in the same interval. Cold and reset produce the same counts, and
the following complete viewport and A-button checkpoints pass in all four
runs. The preceding image leaves the strip empty. The card leaves the
screen after header validation. The final header packet and display handoff
occur together.
The progress byte has its own WRAM address beyond the border animation
state. The attraction and border-bank checks pass on both NTSC boards.

Moving the score extension into the cold-boot upload added startup time.
In all-open bsnes the two NTSC images built before that change show the
first filled segment at fields 47 and 48 and reach the verified viewport
at field 75. `bd7dbe7`, `62ba9e2` and `655a940` reach the first filled
segment at field 53 and the viewport at field 80. The `655a940` SGB1
matrix reports `[0, 0]` at fields 25 and 50 and fails the unchanged
startup check. The same field scan identifies the delay on SGB2.

The boot upload now waits for each IPL echo inside its byte loop. Both
programs keep the same resident, extension, cache and copier destinations,
timeout and handoff. The NTSC progress strips now read `[0, 3]` and the
PAL strips `[0, 5]` at the two original checkpoints. Each pair repeats
after reset. The same witness checks the complete viewport and a forwarded
A press after each boot. The matched cold field scan is in
`cooperative-promotion-v2/fallback-transfer-loop-trial/startup-field-scan.json`.
The new four reports are under `cooperative-promotion-v2/boot-ipl-byte-loop-trial/`.
All four exact-image ares runs also pass cold boot, eight-button input
and viewport replay. The Mesen open-IPL replay reproduces all 101 timed
SPC writes on each board and in each region. After 650 settling fields,
all 180 all-row bsnes samples remain pixel-coherent on each profile.
The changed boot phase yields 143/154 NTSC and 172/176 PAL complete
updates out of 179, in board order.
The exact images also pass 21 native audio and firmware contracts,
12 all-open bsnes audio checks and all 16 bsnes battery stages. The
audio checks cover short score stop, 48-field replay after a large
sample preload and the rapid full-size sample bank. Stock bsnes
passes cold boot, eight-button input and reset on all four profiles.
Its eight additional short-stop and 48-field replay runs pass. Mesen
with the open IPL passes the cold and reset viewport checkpoints on all
four profiles. GBB passes all ten pinned paired-score startup timing
cases on each regional export.
In ares v147 with the open IPL, both cartridge-callable sound upload
addresses complete the standalone SPC takeover on all four profiles.
Each run presents the full green completion screen and quits through
the emulator hotkey. All 16 ares battery stages pass after a PAL SGB2
retry. Its first run verified the restored picture and timed out
closing that launch. Both reports are retained.
The GBB link witness passes the disconnected SGB1
control and replays the exchange from a three-bit snapshot with either
SGB2 clock owner in both regions.
The GBB SDL adapter reaches its 240-frame bound with audio initialized
in all four configurations. On the shared test host it measured
7.26–8.86 fps and 237–238 empty audio submissions per run. These dummy
driver checks establish startup and progression. The SNES cores above
provide the rendered viewport, and GBB real-time playback remains open.

The latest full matrix remains 816 cases per region. Its manifest hashes
are `db1c318cfd47397e7ed12d6d079fe9236c8843195e4a998637f2b2ed4f66e0b8`
for NTSC and `034a207061bef72b9bc6a8b3de2100bec804d4b83210a8abdc5e7a8f578fde88`
for PAL. The superseded `655a940` matrix stopped at 111 passes and the
startup failure in NTSC, with 109 passes and zero failures in PAL.
Both checkpoints retain their results and input identities.

```sh
checkpoint=build-sgb-portable/cooperative-promotion-v2
suite="$checkpoint/boot-ipl-byte-loop-trial/qualified-ntsc"
core=/path/to/all-open/bsnes_libretro.so
python3 -B scripts/check_sgb_portable_libretro.py "$core" "$suite" sgb1 \
  startup-ntsc-sgb1 --startup
python3 -B scripts/check_sgb_portable_suite.py "$core" "$suite" \
  "$checkpoint/qualify-4fc0875-ntsc" --jobs 2 --resume
```

```sh
suite=build-sgb-portable/startup-splash-v1
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-startup" --startup
```

The SNES program assembles the six boot packets in order and checks each
payload sum, all 48 cartridge logo bytes, and the cartridge header checksum.
An ordinary monochrome game boots into the first built-in frame and
receives normal controls. SGB commands are enabled when both the SGB flag
is `$03` and the old licensee field is `$33`.
A malformed header holds the Game Boy in reset and displays a red screen.
The replacement displays **CARTRIDGE ERROR** and **RELOAD GAME** using
its own font. The logo bytes
come from the builder's existing cartridge-header utility.
[Power-up checks](https://eldred.fr/pandocs/Power_Up_Sequence.html)
[SGB capability flags](https://eldred.fr/pandocs/SGB_Unlocking.html).

Use the `header-check` suite and the checker option `--header` with
`dmg`, `old-license`, `invalid-logo` or `invalid-checksum`. The two valid
controls must show the game viewport and ignore a call to change its colors.
The two corrupt controls must hold the error message. All four variants share
the same cartridge program. The checks are independent of the global ROM
checksum.

All four cases passed on both models in bsnes 115 and ares v147. bsnes
also passed the reset checks for the four headers and the full enhanced
display-command witness. GBB exposed a missing `ADC abs,Y` in its
bounded 65C816 host, which now has a native instruction test. With that
instruction present, its enhanced boot and PCM witness passed on both
models with the open IPL.

A separate header-only probe varies byte `$0143` between `00`, `80` and
`C0` on the same monochrome cartridge program, with and without the
SGB flag. Both original and both replacement programs display the
fixture and forward the A-button input in every variant in bsnes v115.
This tests header admission using code that runs on a monochrome Game
Boy. Actual CGB software still requires the hardware features it uses.
A later sample includes the `FF` flag and additional licensee values.
All seven combinations produce the same viewport hash within each
firmware and board profile. The cartridge hashes are recorded in
`sgb-color-header-opaque-observations.json`. The portable programs
retain the same header policy.
[Cartridge header flags](https://github.com/gbdev/pandocs/blob/master/src/The_Cartridge_Header.md#0143--cgb-flag).

The `cartridge-error-screen-v1` witness checks every glyph against the
expected text on the red screen. The previous firmware draws just the
backdrop. Both new images pass the two rejected and two valid header
checks in bsnes v115, including reset. The manifest SHA-256 is
`32d62a9b66fcc91d0e95770738f9cf889ea6c1c842615da631a32075d86bbdaa`.
With the included bootstrap, ares v147 verifies the checksum-error
image on both boards, including after a controller press and release.
The Xvfb harness needed forced termination after both checks.

The `monochrome-default-v2` NTSC images restore a built-in frame for the
ordinary cartridge path, using independent artwork. The unchanged
valid header fixtures still check the entire 160×144 grayscale viewport,
including the input marker, and now also check the border pattern. The
previous SGB2 image leaves the outer area blank. Both updated profiles
pass the monochrome viewport and press/release checks through their open
boot trailers in ares v147. The bsnes runs verify cold and reset for SGB1's
plain header and SGB2's old-license header. The NTSC manifest SHA-256 is
`3c8187611602a11c5112a53fd1dfc55957917ae866996d6e7b47f9e1d13e2d2b`.

Enhanced cartridges also start with a built-in frame. In bsnes v115, both
privately supplied original programs keep the same framing around the owned
`viewport.gb`, `display-commands.gb` and `border-commands.gb` at fields
200, 400 and 650. `PAL01` changes the viewport colors and keeps the frame.
`CHR_TRN` alone keeps the frame too. The first `PCT_TRN` switches to the
cartridge's border. The same cartridge binaries in the preceding portable
build show a flat backdrop until the first map transfer.

The portable program uses its own neutral geometric frame before the
first cartridge border arrives. The game-border choice returns to the
built-in frame when there is no cartridge map. Publishing a complete map
changes the PPU tile base and map together. User frames, the plain border
and the hide control remain selectable. The built-in frame uses separate
colors from the viewport, so a palette command changes the game image and
leaves the frame in place.

Both older images fail the updated viewport check on the first frame pixel.
Both new images pass bsnes cold boot, all eight press/release pairs and
reset in NTSC and PAL. ares v147 completes the same cold and input
measurements on both boards, with forced termination at teardown. All 18
viewport rows agree in every frame of the cadence witness.

| Emulator | Previous SGB1 / SGB2 | Updated SGB1 / SGB2 |
| --- | ---: | ---: |
| bsnes v115 | 143 / 151 | 139 / 154 |
| Mesen 2.1.1 | 101 / 103 | 99 / 105 |

Counts are complete updates in 179 intervals at the 250-field settle point.
These differences include the changed phase of startup and do not establish
a cadence improvement. Manifest SHA-256 values are
`28d5a383c27a8548032c0ddd3e42867f411156ded1c19227a0f6b258df389880` (NTSC)
and `d2f4b4088ab0cf89e3cd23454839e06db64f55bdefad89ff6390d5b788307040` (PAL).
The firmware-only archives reproduce the programs, bootstraps and IPL
from these suites. The NTSC archive SHA-256 is
`92aea0a7f55c02856de259c55f505b9f84bbb55c05911cc1e2d2066b9e969372`.
The PAL archive SHA-256 is
`598872dfb81fd68e87c435a6f3798b574827b1ad79e212135ba9371bd30c4f8a`.

```sh
suite=build-sgb-portable/enhanced-default-border-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-commands" --commands
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-borders" --borders
done
```

For Super Mario Land and Super Mario Land 2, the host selects authored
presets from the corresponding palette slots `1F` and `3D`. It uses the
full 16-byte title on the ordinary cartridge path and stores the colors
as the game's default, so the X toggle returns to them. Both locally
supplied original programs still recognize the tested exact titles when
the licensee fields change. A longer title with the same prefix and a
variant whose final title byte is the CGB compatibility flag retain the
standard palette. The older replacement required old licensee `01` for
these titles. The initial correction changed just the two Mario Land
entries. The full-table follow-up below tests the same policy for all
26 recognized titles.
[Documented palette selections](https://gbasp.ru/sgb-gb-en.html#well-known-game-boy-cartridges-that-sgb-can-recognize).

Each of the three alternate-license cartridges failed the full-picture
palette check on both preceding NTSC programs. All 24 checks across
both boards and both regions now pass, including the old normal-license
case, the longer title and the CGB header. The controls retain the
monochrome border and the ordinary path's packet filtering. The
observations and exact baseline, corrected and reference reports are under
`cooperative-promotion-v2/startup-title-header-policy/` in
`build-sgb-portable/`.

| Fixture | SHA-256 |
| --- | --- |
| `header-same-title.gb` | `3d2fde32cf3f8f51c4288c13079b2c0b563b8476af4fce4892ade3a0ff780632` |
| `header-marioland-new-license.gb` | `2944b47a7bd8a84eb8fc8a03ea1fa5d85327a0ad362e15c3e063660d73c4779a` |
| `header-marioland2-alternate.gb` | `7b3a1b74886eeacdcce07a69fafce1ccda1b0b01a1ed9022fae14b8517cbd77e` |
| `header-marioland-dual.gb` | `825e6d1d9c725e93cc86b7d82ceee61c6fa5711f90b6d8faa2723c1aefe0fe59` |

```sh
root=build-sgb-portable/cooperative-promotion-v2/startup-title-header-policy
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$root/corrected-pal" sgb2 "$root/repro-new-license" --header marioland-new-license
```

#### License-independent lookup for the known title table

Both locally supplied original programs select a nondefault palette for
all 26 exact titles in the current table even with old licensee `A4` and
new licensee bytes `ZZ`. Both use the standard palette for the unknown
title in the same authored cartridge. The matched NTSC observations are
in `all-licenses-reference-sgb1.json` and `all-licenses-reference-sgb2.json`.
The two `all-licenses-corrected-*.json` reports use the same 27 cartridge
hashes on each board. All 54 selection decisions agree with the
corresponding originals. The reports compare whether the viewport
selects a nondefault palette. Each program uses its own palette colors.
The host now stores a preset after each 16-byte title and drops the
licensee test from this lookup. The full title comparison, cartridge
header validation and SGB-enhancement detection retain their own rules.
The checks cover the table beginning and end, a longer Tetris title,
and the dual-mode header control. Tetris and Alley Way now select their
presets with the tested alternate licenses. Both preceding NTSC images
fail those two exact cartridges. All 40 focused checks pass across SGB1,
SGB2, NTSC and PAL. The suite contains 864 Libretro cases per region and
the manifest hashes are
`ae3614ecacca77cc61d43db7984720eff07368bfd02a3f48e0ebbfc086bf90bf`
for NTSC and
`9b6d99e6bc40d97c0e28f0303c221e017a3b2916dfaf6fdc5fb9b8c0ade8ab5d`
for PAL. The preset colors are the existing authored colors. Other boot
ROM revisions or additional title entries remain unverified.

An eight-header follow-up tested the published Balloon Kid spelling lead
with authored cartridges. Both locally supplied original programs and
both `1db40fb0` programs select the default palette for the retail ASCII
title, the two `F4` bytes in place of its two O characters, a single
replacement byte, the UTF-8 spelling, an extra suffix byte and a
lowercase spelling. The unknown title has the same default palette,
and Tetris selects a title palette in all four runs. The measured
variants give no basis for adding a title match. Header bytes, fixture
hashes and palette classifications are in
`build-sgb-portable/cooperative-promotion-v2/header-byte-title-v1/`.
[Reported Balloon Kid spelling](https://tcrf.tiago.zip/wiki/Super_Game_Boy).

A later NTSC control changes the SGB header flag and licensee on the
same authored cartridge. Both original boards and both `80c9685b`
programs use the known title palette for `TETRIS`, `KIRBY DREAM LAND`
and `MARIOLAND2` on the ordinary path. With an enhanced header, each
starts on the standard palette and accepts the subsequent `PAL01`
request. The unknown title starts on the standard palette on either
path. It accepts the packet only with the enhanced header. All 16
paired observations match by title selection and packet acceptance.
The probe and reports are `observe-enhanced-title.py` and
`enhanced-title-*.json` in `cooperative-promotion-v2/icon-retention-v1/`
under `build-sgb-portable/`.

| Fixture | SHA-256 |
| --- | --- |
| `header-alleyway-unlicensed.gb` | `14014129f00bbb26e219e6845bbc5815bc357962aa0b1e56701429d33bcb95a8` |
| `header-tetris-unrelated.gb` | `235723961558ac06c95d27e18940d23ea806fe7d0aa0f331c6b64f38ca4c9ce0` |
| `header-tetris-prefix.gb` | `6753e5cd7e21aa7dfc1df9f3b10ce5ff7943a4d9e5903081b162b2e229ef485a` |

```sh
root=build-sgb-portable/cooperative-promotion-v2/startup-title-header-policy
python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$root/title-only-pal" sgb2 "$root/repro-title-only" --header tetris-unrelated
```

```sh
suite=build-sgb-portable/automatic-palette-v3
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  for case in marioland marioland2 same-prefix same-title invalid-checksum; do
    python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "$suite-$model-header-$case" --header "$case"
  done
done
```

The NTSC suite manifest SHA-256 is
`d4c8e75cfbdb263b40bf7bac8754f46e747c944b30be01d3ad39bf558388c9f6`.

The original SGB1 and SGB2 programs also choose distinct startup palettes
for nine more title fields. The comparison used the same independently
authored cartridge code throughout, changing only the header metadata.
All nine checked headers have old licensee `01`. The replacement assigns
the existing authored presets below and retains full-title matching. The
presets are independent of the original RGB555 values.

| Title field | Replacement preset |
| --- | ---: |
| `ALLEY WAY` | 7 |
| `BASEBALL` | 9 |
| `DR.MARIO` | 13 |
| `GOLF` | 16 |
| `KID ICARUS` | 24 |
| `KIRBY DREAM LAND` | 10 |
| `METROID2` | 26 |
| `TENNIS` | 15 |
| `TETRIS` | 29 |

The preceding firmware displays its grayscale palette on the exact new
Tetris fixture. The checker verifies the complete colored viewport at
cold boot and reset and tries a forbidden palette command on each pass.

```sh
suite=build-sgb-portable/monochrome-title-palette-final
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-tetris" --header tetris
```

The NTSC and PAL full-suite manifests hash to
`28d7b9f0355c31de5f5864d8120779b4545fdd759862cdfcf4e83789fb702260`
and `3b9ffd8a5c512c66176b0caed2aa094c8f9f8f876cd2190e2365bcbcb5d181f1`.
All 32 NTSC and six selected PAL header checks pass in all-open bsnes
v115. Mesen 2.1.1 passes both startup and input witnesses and shows
105 and 101 out of 179 complete updates with every row coherent.
The same bsnes cadence test remains at 140 and 148 updates after 150
settling fields and 144 and 148 after 650. ares v147 completes the
cold and eight-button press/release checks on both boards, with the
documented Xvfb teardown timeout in both runs.

#### Additional automatic startup palettes

Both privately supplied original programs select a distinct palette for
each of the ten title fields below on an authored monochrome cartridge
with old licensee `01`. The same cartridge with an unknown title
provides the default control. A second test uses old licensee `02` for
`QIX` and `ZELDA`. Both originals still choose their respective title
palettes. These title matches now use the full 16-byte field in the
portable programs. That milestone let `QIX` and `ZELDA` accept either
tested licensee and required `01` for the other new entries. The later
[full-table qualification](#license-independent-lookup-for-the-known-title-table)
removes the licensee requirement for all entries.

| Title field | Authored preset |
| --- | ---: |
| `F1RACE` | 20 |
| `GBWARS` | 28 |
| `HOSHINOKA-BI` | 10 |
| `MARIO & YOSHI` | 27 |
| `QIX` | 25 |
| `SOLARSTRIKER` | 31 |
| `X` | 30 |
| `YAKUMAN` | 23 |
| `YOSHI'S COOKIE` | 5 |
| `ZELDA` | 12 |

The 21-title match table now lives in LoROM bank `$02`, with explicit long reads.
The longer table exposed a stale high byte in the accumulator after the
title offset crossed `$0100`. With a 16-bit index register, transferring
the palette offset from the 8-bit accumulator also copied that high byte.
The initial build read colors beyond the preset table and displayed a
black viewport for `X`, `YAKUMAN`, `YOSHI'S COOKIE` and `ZELDA`. The SNES
WRAM trace confirmed the headers and all-zero loaded colors. The matcher
now zero-extends the palette offset before indexing the presets.
Image sizes and the cartridge-facing addresses stay the same. The `XENON`
control exposes accidental prefix matching of `X`. The checks use owned
cartridge code with independently authored title fixtures, and compare
all viewport pixels at startup, after a forbidden palette command and
again after reset. The original profiles were sampled after 650 fields in
stock bsnes v115. Only cartridge hashes and match observations are retained
in `build-sgb-portable/monochrome-title-expansion-reference.json`.

```sh
suite=build-sgb-portable/title-policy-v4-ntsc
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  for case in zelda zelda-other-license qix-other-license x x-prefix; do
    python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
      "$suite" "$model" "$suite-$model-$case" --header "$case"
  done
done
```

The firmware-only archives in `title-policy-v4-archives/` reproduce all
seven images. Both independent builds per region match the full suites and
the extracted archives. The full-suite manifest SHA-256 values are
`8d847c204588b15f3c5686024fad46daa273d224d7f9d8f96cbc24f3e5727ec6` (NTSC)
and `ca8c9c92a785b1e8c308a25bf1f9d2069cc7eb4575d463b6b0cd006db353a233` (PAL).

| Archive | SHA-256 |
| --- | --- |
| `sgb-firmware-ntsc.tar.gz` | `98d40c859b70a06fabce0b9ecbcb6072827679b5af17902c502bf0d4c03c2960` |
| `sgb-firmware-pal.tar.gz` | `2917969492e33d30fbb5a35cb0340eb13689bc2c8f746d8ea34004429dc3c8f9` |

Mesen 2.1.1 passes cold startup, the viewport, input and open IPL
execution on these exact images in both regions. The in-memory state
replay reproduces both input pictures on all four combinations.
ares v147 passes the NTSC viewport and all eight press/release pairs
on both boards with their open boot trailers. Both ares checks then
report the separate Xvfb teardown timeout.

All 24 new title and alternate-license cases pass on the final NTSC and
PAL builds. The preceding NTSC build fails all 24 on the same cartridges
with the default viewport colors. With the unchanged and negative header
controls, the final builds pass 36/36 checks in each region.

On the next build, both privately supplied original programs select
another four title palettes. The portable matcher uses independently
authored presets. The default controls `WORLD CUP` and `TETRIS2`
remain on the ordinary monochrome palette in both references.

| Title field | Tested old licensee | Authored preset |
| --- | --- | ---: |
| `KIRBY'S PINBALL` | `01`, `02` | 10 |
| `SUPERMARIOLAND3` | `01` | 19 |
| `YOSSY NO COOKIE` | `01` | 5 |
| `YOSSY NO TAMAGO` | `01` | 27 |

The original-program observations use stock bsnes v115 at field 650.
The comparator records match decisions and owned cartridge hashes in
`build-sgb-portable/extended-automatic-palette-baseline.json`.
All ten newly positive NTSC checks fail on the preceding portable
programs with the same cartridges and pass after updating the matcher.
There are 16 passing cases per board and region in all-open bsnes,
including the positive and default controls. The NTSC and PAL full-suite
manifest hashes are `e04008e4fe74f171a3becbe874fa943d91e48cb4ad3e8ed7d0e26bbfac070065`
and `7ffba0d0e3ee30ada95560ba60a6a4d6a1686264ddc973ae7b02119faeac570d`.

```sh
suite=build-sgb-portable/title-policy-v5-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-pinball" --header kirby-pinball-other-license
```

The current matcher also recognizes `KAERUNOTAMENI`, recorded in the
cartridge metadata for The Frog For Whom the Bell Tolls. The privately
supplied original programs both select a nondefault palette with old
licensee `01` or `02`. Extending the title by one character restores the
default palette. The `BALLOON KID` control also keeps the default. The
portable program uses its own preset 22. Its tests compare every viewport
pixel through startup, a cartridge palette request and console reset.
[Game Boy cartridge header metadata](https://github.com/iimarckus/gameboy-headers/blob/master/gameboy-headers.json).

The four positive NTSC cases fail on the preceding programs with the
same owned cartridge bytes. The new firmware passes both licensee cases
on all four model and region combinations, along with the negative
controls and neighboring title checks, for 36/36 all-open bsnes runs.
The same binaries preserve coherence across 180 all-row frames per
profile. Distinct updates are 142/153 in NTSC and 161/164 in PAL after
a 250-field settle, in board order. The original observations record only selection decisions and
owned cartridge hashes in `build-sgb-portable/startup-palette-leads-v1.json`.
The portable reports are in `build-sgb-portable/startup-kaeru-v1/checks/`.

```sh
suite=build-sgb-portable/kaeru-ntsc-reproduction
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-kaeru" --header kaeru-other-license
```

## Custom palette editing

The settings panel includes the game palette, 32 independently authored
presets and one editable palette. From the palette row, A or Right goes forward, Left goes
back, and Y opens the editor. Start advances to the next group of eight,
preserving the selection's position within the group. The first press
from the game or custom palette selects the first preset.
In the editor, Left and Right select one of four Game Boy
shades. Up and Down select its red, green or blue component. A increases the
component and X decreases it, within the RGB555 range. Select the Tone
row to lighten or darken all three components by one step, with each
component clamped independently. Undo restores the previous shade in
a single action. Swatches and the viewport preview the edits. B returns
to settings. Outside the menu, X
toggles the last chosen user palette. Hard reset restores the default colors.

Press Y in the editor to clear all four custom colors to the current
game palette. Select recovers the complete previous custom palette
once, including several shades changed through the code panel. This
implements the manual's Clear and Recover actions in the replacement
layout. When a game uses multiple SGB palettes, Clear copies palette
zero into the four custom swatches.
[Super Game Boy user guide, pages 10–11](https://www.world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

The bsnes `--palette-editor` witness checks captured pixels on both SGB
models while editing, restoring the game palette, restoring the edited
palette and resetting. The prior menu and RAM command witnesses still pass.
Use `editor-first` as the build directory for this milestone.

The `--palette-presets` witness checks all 32 distinct presets, the two
separate game and custom selections, and cycling through the four groups.
Both boards pass in bsnes v115.
The preceding firmware lacked the 32nd preset and the group shortcut.
The `palette-preset-groups-v1` manifest SHA-256 is
`aaa6b54988b545678ef70691c997ed6e70eeb1c3516ec082efa9549e37eaa568`.

The `palette-lightness-v2` extension tests a mixed RGB shade, saturation
at white, darkening and Undo on both boards in bsnes v115. The earlier
palette wraps to red where the
Tone row should be. The new image uses independently authored RGB555
steps for the lightening and darkening actions described in the manual.
Its manifest SHA-256 is
`26f8e434cba0e29376735216fe5b31cd15b3a1e12248ba7333a7273a55d3765d`.
Both ares v147 profiles also boot these images with the open boot trailer
and complete all 17 viewport and button checks, followed by the same
Xvfb teardown timeout documented above.

Press R in the RGB editor for a chart of 52 original color swatches.
Left and Right select a column. Up and Down move through four rows,
shown two at a time. A applies the swatch to the selected shade and
returns to the RGB editor, where Select can undo the selection.
B leaves the chart without applying a color. The chart uses spare
CGRAM entries so the guest viewport, black mask and border keep their
colors.

The bsnes v115 witness checks all 52 distinct swatches, RGB primaries and
secondaries, wrapped navigation, application to one shade, Undo, Cancel
and cold and reset frames on SGB1 and SGB2. The preceding firmware fails
the swatch check. The NTSC `palette-chart-v7` manifest SHA-256 is
`3537243437f0f683e959139cc610bc4d3a8f59c622809f7e745025f848fcde8b`.
Two builds reproduce all file hashes. The editor, still preview,
palette code, transfer, border, mouse, menu and drawing WRAM checks
also pass on both boards.

```sh
suite=build-sgb-portable/palette-chart-v7
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-chart" --palette-chart
```

Press L from the RGB editor to record or enter a portable palette code.
The panel displays four RGB555 words in shade order, for example
`7FFF-56B5-294A-0842`. Left and Right select one of sixteen digits.
Up and Down change its value. A applies all four colors and returns
to the editor. B discards pending edits. The first digit of each word
ranges from 0 to 7, so the complete 15-bit color range round-trips.
After applying a code, Select restores the previous four-color palette
as one edit, and reopening the code panel shows the restored code.
The portable ROM uses this hexadecimal format. To migrate a retail
twelve-digit decimal password, run the local converter with your original
program image and the authored viewport cartridge. Enter the returned
code in the portable editor.

```sh
python3 scripts/migrate_sgb_palette_password.py /path/to/bsnes_libretro.so \
  /path/to/your/sgb1.program.rom build-sgb-portable/drawing-visibility-v1/viewport.gb \
  7047-0470-4704
# 67BF-265B-10B5-2866
```

The converter drives the original password editor with standard pad
input, verifies the complete displayed digits after each change and
reads the four color words from CGRAM. It ships without a retail font,
palette table or firmware blob. It currently recognizes the tested
bsnes v115 binary with SHA-256
`65ce563f6f16a6e72f0c6b8ddf58b7e0be1e65656a392b956f55aa8072bde345`.
Unrecognized layouts and unverified input sequences fail rather than
printing a guessed code. The resulting replacement image itself works
with its independent palettes and requires no original firmware.
Both original board programs convert `0500-5005-0050` to four
`7FFF` words. Both probes also convert `2012-0120-1201`
to four `7C00` words and the default four-color password to the
values above.
An independent mixed-field input, `1234-5678-9012`, gives
`67BF-7FE0-0255-777F` on both boards.
[Published retail password format](https://gamefaqs.gamespot.com/snes/588731-super-game-boy/faqs/58647).

Use `--custom-palette` to put an authored or converted RGB555 code in
the Custom slot of both board images. Open Settings and press Y on the
Palette row to use it. Game palettes and startup selection behave as
usual. Edits remain in memory until reset. Reset restores the supplied
code, and Y inside the editor still copies the game's current colors.

```sh
python3 scripts/build_sgb_portable.py build-sgb-portable/my-custom-palette \
  --firmware-only --custom-palette 67BF-265B-10B5-2866
```

The manifest records the requested four words. The builder validates
the full RGB555 range, and the standalone images require only the
eight supplied color bytes. The local converter still needs the
caller's original program to convert a legacy decimal password.

All four bsnes profiles verify the code `001F-03E0-7C00-7FFF`, its
displayed swatches, edit and Undo, copying game colors and restoring
the seeded values on reset. An unseeded image deliberately tested
against that manifest fails the swatch check. Unseeded rebuilds
reproduce the seven `tail-pan-v9` firmware images in both regions.
Two seeded firmware-only builds per region also match byte for byte.
The profile reports are in `build-sgb-portable/custom-palette-seed-v1/`.

The checker verifies every code glyph and cursor cell, wraps the high
digit, cancels an edit, applies changes to the first and fourth colors,
and reads the new code back from the panel. It resets the firmware and
verifies the default code again. It runs on both boards in bsnes.
The `palette-clear-v1` build passes the editor, code and still-preview
witnesses on both boards. The previous firmware fails at the first
Clear press. The code check also clears and recovers two changed shades
in a single action. The all-row viewport checks retain 132 and 133
complete display updates per 179 intervals.

The `palette-code-undo-v1` witness applies a second code, restores
the previous color and verifies its hexadecimal digits. Both boards
pass in bsnes v115. The earlier SGB2 image keeps the applied color
after Undo. The new manifest SHA-256 is
`b9173aa1b5e072f5d829667dd9469f8c378b84adfbb2e36f60eeae51742e9bee`.

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/palette-code-qualified sgb2 build-sgb-portable/palette-code-test \
  --palette-code
```

### Local decimal palette passwords

The optional decimal panel accepts codes from a mapping file supplied
when building the program. Each line contains a twelve-digit password
in three groups of four and its four RGB555 words. Blank lines and
`#` comments are allowed. The builder checks for duplicate passwords
and caps the table at 256 entries. The table is sorted before assembly
so file order does not change the builds. The manifest records the
canonical table hash and the entry count.

```sh
python3 scripts/migrate_sgb_palette_password.py /path/to/bsnes_libretro.so \
  /path/to/your/sgb1.program.rom /path/to/viewport.gb \
  7047-0470-4704 --mapping-line > my-palettes.txt

python3 scripts/build_sgb_portable.py build-sgb-portable/my-palettes \
  --firmware-only --palette-passwords my-palettes.txt
```

For several passwords, write one per line in `requested-palettes.txt`.
Batch mode accepts grouped or ungrouped digits, blank lines and `#`
comments. It starts the original program once and restores the verified
editor state before each entry. It rejects duplicate or malformed
passwords and writes the mapping only after every entry is verified.

```sh
python3 -B scripts/migrate_sgb_palette_password.py /path/to/bsnes_libretro.so \
  /path/to/your/sgb1.program.rom /path/to/viewport.gb \
  --password-file requested-palettes.txt > my-palettes.txt
```

The three individual conversions for the default, mixed and blue
passwords above agree byte for byte with the batch output on both
original programs. The resulting three-row table builds successfully
and all seven file checksums verify. Six automated palette checks cover
the input parsers and the full 256-row optional build on both regions.

In the RGB editor, press L to open the code panel and R to switch to
decimal entry. Left and Right select one of twelve digits, and Up and
Down cycle through 0–9. A looks up the current code. An unknown code
displays **CODE NOT SET** and preserves the palette. B discards pending
edits. Select in the RGB editor restores the complete previous palette
after a successful import. For a PAL export, add `--region pal`.

The installed images can look up those passwords without the original
firmware or a separate table file. The ordinary firmware export uses
the four-word RGB555 panel. The firmware ships with no retail color table.
Press X in the decimal panel to export the current custom palette.
When several exact password mappings describe the same palette, the
panel uses the first in digit order. It otherwise searches the local
shade tables for the lowest combination of matching indices that
survives the override lookup. When no code can restore all four colors,
the panel displays **CODE NOT SET** and preserves the previous digits,
cursor and palette. Use the RGB555 panel to export any custom color
exactly.
With a port-2 mouse, right-click while moving down in the RGB editor
to open the code panel. Repeat the gesture in the panel to switch
formats. Horizontal motion selects the digit, vertical motion changes
it, and a left click applies the code. A stationary right click cancels.

Both boards in NTSC and PAL pass the 98-step all-open bsnes witness
with two authored mappings. It checks an unknown password and cancel,
digit and cursor wrap, save and replay during entry, all preview colors,
both imports, Undo, switching back to RGB555 and reset. The default
seven firmware images remain byte-identical to the drawing slot reuse
exports. The parser tests check canonical serialization, malformed and
duplicate entries, and the 256-row bound. A full table and a build
combining decimal mappings with a preloaded palette both assemble.

```sh
printf '%s\n' '0000-0000-0001 001F-03E0-7C00-7FFF' \
  '9999-9999-9999 7C00-001F-03E0-0000' > authored-mappings.txt
python3 tests/sgb_portable_palette_tests.py
suite=build-sgb-portable/decimal-palette-check-pal
python3 scripts/build_sgb_portable.py "$suite" --region pal \
  --palette-passwords authored-mappings.txt
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-decimal" --palette-code-decimal
```

The optional full-suite manifest SHA-256 values are
`4d82383688cae5d1768ac89cd54f3e4c6b5c0b91f9275966122a689ffd32badc`
for NTSC and `6ecd385df8519388fb83653d4e7a86c7e899dd529cc8b686824165f06912cfaf`
for PAL at the controller-only milestone. The mouse follow-up uses
`5aedc42ac7cc409a5967c704da9db59c02bc38ca6f1a21c3c78880e0fe80b9fd`
and `90aaeb2b8ba5b141b9b1ac70ef8d182c51928426064c2ab2c1e996234c4324f6`
in the same order. The `--mouse-decimal` witness opens the editor with
the mouse alone, switches formats, wraps to the last digit, imports
the authored mapping and checks the full game picture after closing.
It passes on both boards in NTSC and PAL. The controller-only image
fails at the format switch. Both firmware-only rebuilds reproduce all
seven final image hashes with the mapping file in reverse order.
Reports are in `build-sgb-portable/local-decimal-palette-v1/mouse/checks/`.

#### Decimal shade tables

The builder also accepts `--palette-indices`. A line contains one index
from `000` through `999` and four RGB555 words in shade order. The editor
divides the entered code into four groups of three digits. For each group
it uses the corresponding shade column from the supplied table. This
lets the same measured index be reused in many passwords. A full table
covers every twelve-digit input. A partial table rejects a code if any
index is missing, preserves the entered digits and leaves the palette
intact. Whole-password mappings can be supplied alongside the index table
and take precedence. [Published password structure](https://gamefaqs.gamespot.com/snes/588731-super-game-boy/faqs/58647).

```sh
python3 -B scripts/migrate_sgb_palette_password.py /path/to/bsnes_libretro.so \
  /path/to/your/sgb1.program.rom /path/to/viewport.gb \
  --indices 1,256,704,999 > my-indices.txt
python3 -B scripts/build_sgb_portable.py build-sgb-portable/my-indices \
  --firmware-only --palette-indices my-indices.txt
```

The migration tool enters each requested index in all four positions of
the original palette editor and reads the resulting colors. It accepts
comma-separated indices and inclusive ranges such as `0-999`. A full
sweep through the original UI takes substantially longer than a short
selection. Original program images and the measured table remain local.
After building, ordinary emulator use needs only the new images.

The optional `--grouped-indices` route reuses an in-memory editor
state for indices with a common prefix. It visits each shade on its
own, verifies all twelve rendered digits after each edit, and checks
that the other three palette words remain stable. The ordinary
`--indices` route remains available as an independent control.
The grouped route gives the same four rows as the ordinary route on
both caller-owned original programs for `001,256,704,999`. No original
palette measurements are stored in the repository.

To supply the 32 standard menu presets from your own observations,
build with `--palette-presets`. This option accepts rows 704–735 of
the same local table format. Those indices represent the four groups
of eight presets at their default intensity. The firmware uses the
installed colors for manual selection and for titles it maps to a
specific preset on startup. It keeps the independent default palette
for unmatched titles. The manifest records a hash of the installed
256-byte table. [Published preset index numbering](https://gamefaqs.gamespot.com/snes/588731-super-game-boy/faqs/58647).

```sh
python3 -B scripts/migrate_sgb_palette_password.py /path/to/bsnes_libretro.so \
  /path/to/your/sgb1.program.rom /path/to/viewport.gb \
  --indices 704-735 --grouped-indices > my-presets.txt
python3 -B scripts/build_sgb_portable.py build-sgb-portable/my-presets \
  --firmware-only --palette-presets my-presets.txt
```

With an authored table of 32 distinct presets, all-open bsnes selects
all four colors of each menu preset and applies preset 6 to the full
Super Mario Land header witness viewport. Both checks pass on SGB1 and
SGB2 in NTSC and PAL. The standard seven images in each region remain
byte-identical to the exports without this option. The checker uses a
full suite built with the same option and records only hashes and
checkpoint counts.

The two caller-owned original programs also produced identical
32-row tables through their public editors. The normalized text SHA-256
is `497e27f9ec776ee68340f34f2868d7f19753839d828b04a3b7678c2d03984877`.
All four configured builds of `3688f80` pass the manual and automatic
checks with that local table. The reports are in
`build-sgb-portable/spc-port-ownership-v1/local-preset-check/`.
The measured colors and configured binaries stay local.

```sh
python3 -B scripts/check_sgb_portable_local_presets.py /path/to/bsnes_libretro.so \
  /path/to/configured/full-suite sgb2 my-presets.txt preset-check.json
```

The authored test exercises a mixed code spanning indices `001`, `256`,
`704` and `999`, rejection after three valid lookups, Undo, and exact
password precedence. All-open bsnes passes 206 screen checkpoints on each
board and region. Both board and region builds accept a synthetic
1,000-row table, 256 exact overrides and a preloaded custom palette in
the same build. All fourteen standard firmware images across both regions
rebuild byte for byte with the options omitted. The migration tool gives
identical output from both original programs for these four indices.
Entering `0012-5670-4999` directly on each original also produces the
four shade values obtained by composing the separate index observations.
Both caller-owned original programs completed the full UI sweep from
index 000 through 999. They agree on all 4,000 independently observed
shade words. The normalized text SHA-256 for each board is
`2d4bfad39fec9f7e389bbd7f8e85a82e9e21dfa2e25e10269c9b1a8a476e1b7f`.
The 8,000-byte table compiled by the builder hashes to
`085012157b4ac56eb8397e640ac980227b499254b3daf4b199c407c01b9e0e0d`.
Both configured `7369e9b` regional builds compile that table and its
32 presets. The measured values and configured images stay local.
The SHA-256 of each 100-row SGB2 checkpoint and the byte-for-byte
comparison are recorded in `full-password-local/cross-board-comparison.json`.
These observations cover the two supplied programs. Other revisions
and decimal mixed-password behavior outside the exercised samples remain
unverified.

The local password checker uses the installed table hash and verifies
the exact RGB555 export digits after each import. It exercises index
zero, index 999 and a mixed password, and verifies Undo. All four
board and region runs with the SGB1 table pass 175 checkpoints each
in all-open bsnes. The checker retains hashes and checkpoint counts.
With `--check-export`, the checker also generates a decimal code from
a known palette, verifies every displayed digit, applies the generated
code and verifies the four resulting RGB555 words. That run passes
257 checkpoints per board and region with the locally measured SGB1
table. The control image stops at the generated-code check. All fourteen
standard firmware files rebuild byte for byte with the options omitted.
An authored table with unique index/color pairs verifies that generated
passwords preserve all three digits in each shade and reimport the exact
RGB555 words. A sparse authored table verifies that a palette with no
match leaves the entered digits and all four colors intact.

```sh
python3 -B scripts/build_sgb_portable.py build-sgb-portable/my-full-index-suite \
  --palette-indices my-decimal-index-table.txt --palette-presets my-decimal-index-table.txt
python3 -B scripts/check_sgb_portable_local_passwords.py /path/to/bsnes_libretro.so \
  build-sgb-portable/my-full-index-suite sgb1 my-decimal-index-table.txt index-check.json \
  --check-export
```

The local 1,000-index reports are under
`build-sgb-portable/spc-port-ownership-v1/full-password-local/`.
The locally configured `80c9685b` builds repeat all 257 checkpoints per
profile, including reimport of the generated password. Each also
selects all 32 installed presets and uses the expected preset for the
authored Mario Land header. Only report hashes and counts were
retained for these configured builds. The `local-passwords-*.json`
and `local-presets-*.json` reports are under
`build-sgb-portable/cooperative-promotion-v2/icon-retention-v1/`.
The earlier authored tests and reports are in
`build-sgb-portable/decimal-index-v1/`.
The generated-code reports, authored controls and build checks are in
`build-sgb-portable/decimal-export-v1/`.

The override-aware export searches the sorted exact mappings first.
If none describes the current palette, each retry advances to the
next decimal combination and consumes one distinct overriding code.
The installed table limit bounds the search to 256 rejected combinations.
The builder links repeated shade values in the optional ROM data so
retries never need to rescan a shade for its next alias.
An override-only build can export explicit mappings using the same X
shortcut. The firmware needs no access to the original program or mapping
file at runtime.

All-open bsnes v115 verifies the combined tables on both boards in NTSC
and PAL. The witness checks exact aliases, candidates blocked by overrides,
carry into an earlier shade, and preservation of the entered code after a
failed search. It reapplies each generated code and checks all four RGB555
words. The `0900d0c` control fails at the first export. All 14 parser and
build contracts pass, including the 1,000-row shade table, 256 overrides,
32 presets and a custom palette in one build. The reports are under
`build-sgb-portable/decimal-export-v1/override-aware-verified/`.
The hash index in that directory covers 48 screen-level scenarios across
12 builds, including index-only and override-only configurations.

```sh
fixture=tests/fixtures/sgb/portable
suite=build-sgb-portable/decimal-export-v1/override-aware-pal
python3 -B scripts/build_sgb_portable.py "$suite" --region pal \
  --palette-indices "$fixture/palette-export-indices.txt" \
  --palette-passwords "$fixture/palette-export-overrides.txt"
python3 -B scripts/check_sgb_portable_palette_export.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2.json"
```

For long measurements, `--index-checkpoint` saves batches of up to 100
observations and resumes only with the same requested indices and
input, core and measurement-script hashes. Within a three-digit
prefix, the grouped route walks the last digit in both directions
from the initial position. It checks each requested result with the
same full display and other-shade checks. Restarting a measurement
with unchanged arguments reuses its complete batches.

Each directory is intended for one measurement. It contains the measured
colors and should be kept with local user data.

```sh
python3 -B scripts/migrate_sgb_palette_password.py /path/to/bsnes_libretro.so \
  /path/to/your/sgb1.program.rom /path/to/viewport.gb \
  --indices 0-999 --grouped-indices --index-checkpoint ./sgb1-local-sweep \
  > my-decimal-index-table.txt
```

The source archive in `build-sgb-portable/decimal-index-v1/archives/`
includes the index-table support from `4f48447`. Its SHA-256 is
`9f50ad2beb957ef9164ab6a90d35e29997950939f4bed2e50faa2c4b15f36ec5`.
Building from the extracted archive with no options reproduces the
standard NTSC and PAL binary archives listed above. The archive excludes
local measured data and configured images.

## User borders and attraction mode

The Border settings row keeps A as the visible/hidden toggle. Right and
Left cycle through the game border, eight independently authored color
themes, and a plain black border. The themes use a geometric 4bpp frame
with eight tile patterns and a separate map. Changing the theme preserves
the game's uploaded border. A hard reset selects the game border again.

The selected theme animates after about seven minutes of inactivity or the
shoulder sequence L, L, L, L, R. The next controller input dismisses it.
`ATRC_EN` can disable and subsequently re-enable animation. Two independently
drawn diamonds travel in opposite directions above and below the game while
the frame cycles through its colors. A move updates only the old and new
cells in the user border map. It leaves the game border, viewport and art
canvas intact. [Attraction command](https://eldred.fr/pandocs/SGB_Command_System.html#sgb-command-0c--atrc_en).

On SGB2, choose the plain black border and enter the same sequence with
settings closed to switch between two sets of eight themes. SGB1 keeps
its regular set. The plain border remains black until another border is
selected. A reset on SGB2 restores its own set. Each set has eight
independently authored palettes and eight tile patterns.
[Original border set shortcut](https://gbasp.ru/sgbsecrets-en.html#the-sgb-1-border-set).

The built-in SGB2 frame also responds to L, L, L, L, R. The original
program in stock bsnes v115 steps through six additional color choices
and then returns to the cold frame. The color survives another button
press and at least 400 neutral fields. The original SGB1 program shows
the same frame and stays quiet. Both the enhanced viewport cartridge
and its monochrome header control give the same SGB2 color sequence.
The local reports retain border and viewport hashes and audio peaks.
[Default border shortcut](https://gbasp.ru/sgbsecrets-en.html#default-border-color).

The replacement cycles six independently authored frame palettes and
the original replacement default. It leaves the game palette, custom
drawing, uploaded border and saved user themes available. The gate
respects `ATRC_EN`. A console reset restores the default choice. The
`--default-border` test checks the full viewport shades, an incomplete
shortcut, all seven choices, the return to the cold color, reset,
suppression through the cartridge command and the chime.
The previous SGB2 image fails at the first palette change.
All four board and region combinations pass in all-open bsnes v115.
The SGB2 cue peaks span 864–869 across NTSC and PAL.
The SGB1 and suppressed SGB2 witnesses stay at peak 1.
All 28 focused checks pass across the four board and region combinations.
They include attraction, alternate border sets, uploaded borders,
the detailed drawing brush, menu commands and cartridge WRAM.

```sh
suite=build-sgb-portable/default-frame-colors-v1-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-default-border" --default-border
```

The larger code moves the callable RAM handlers into unused ROM after
the poll entry points. The callable addresses at `$BBED/$BBF0` and
`$C58D/$C590` stay fixed. The NTSC and PAL full-suite manifests hash to
`510ff2226e167c3e5e06f5267f592abf6075845278b05c4cc3377418b8cc8763`
and `5ec8f6e1a793705d5d8bbfebfde97200d38d0d0b176106361edc1db5b8fc8f07`.
Mesen 2.1.1 passes startup, viewport, input and release on these two
NTSC programs with the open GB bootstrap and SPC700 IPL.
The locally supplied Space Invaders cartridge reaches the native SNES
menu with the moved handlers. All 22 picture hashes per board agree
with the preceding WRAM-mirror build in all-open bsnes, through
arcade selection and the later input samples. One SGB1 PCM peak changes
from 3,394 to 3,558. The aggregate comparison and exact input sequence
are recorded in `default-frame-colors-v1-results/arcade.json`.

The Japanese/North American Tetris DX cartridge with SHA-256
`d349dc93423c6abcd775d3b6a8797df715a44a42ec837afb21bf17ae43b40a9e`
uses a different uploaded border on each model. In stock bsnes v115,
the top and bottom border crops agree with the corresponding original
program after the title sequence and throughout the sampled inputs.
Both portable runs show changing Game Boy pictures and audible PCM.
The early original and replacement fields begin at different game
phases. `default-frame-colors-v1-results/tetris-dx.json` records the nine
samples per combination without retaining commercial screenshots.

The `--border-banks` checker verifies the plain border, the visible theme
before and after the shortcut, and reset on both models. It samples the
tile shape independently of RGB values. The previous firmware changes
only the colors. Both `pocket-borders-v2` NTSC profiles pass in bsnes v115.
The SGB1 control keeps its palette and tile pattern. The SGB2 attraction
witness also passes for all eight patterns in its regular theme set.
The NTSC manifest SHA-256 is
`0c48357be7bc79fbd576b313ae96bf0410a0a725d3cc61bb24d7fdaa603e5be8`.

Use the `attraction-verified` build and pass `--attraction` to the bsnes
checker. Both models passed eight distinct theme checks, wraparound,
manual animation, dismissal, suppression, re-enable and reset. The
automated run uses the shoulder sequence to trigger the animation.
With `attraction-marks-v2`, the same test also locates the two diamonds at
distinct positions on consecutive captures and verifies that dismissal,
`ATRC_EN` and reset remove them. Both NTSC profiles pass in bsnes v115.
The preceding firmware cycles the palette but produces neither diamond.
The new manifest SHA-256 is
`8ba4a11c5d561ffd84711672a499e9acedfdf19ddefb321fcf5c03c17886fe0b`.
Its PAL counterpart also passes the motion and recovery witnesses on both
boards. ares v147 passes cold boot and the eight input press/release checks
on both NTSC images. The ares test runner had to terminate the GUI.

The resident audio driver plays a short original chime when attraction
starts or the SGB2 theme set changes. It leaves the cartridge's remembered
effects and score settings alone. The driver skips the cue if an active game
effect owns that voice or the cartridge has installed its own score player.
The bsnes NTSC attraction check measures peak PCM 867 and 869 on the two
triggers and 1 while `ATRC_EN` blocks the trigger, on both boards. The
previous animated image stays at 1 on all three triggers. The
`attraction-chime-v1` NTSC manifest SHA-256 is
`b823ed1116d6490c6275b4ddd28fa15bc5b8bcd70d1613d49e309709d53896a2`.
The `patterned-borders-v1` check distinguishes each full tile by its
pixel pattern independently of palette RGB values. The previous firmware
uses the same pattern for all eight choices. Both NTSC boards pass in
bsnes v115, including the moving accents and chime. The manifest SHA-256
is `988547cd38279153511e29ac6f2c68f335bde6e80db7af6e27012304490c5a3b`.

The seven firmware-only images are in `firmware-patterned-borders-ntsc`
and `firmware-patterned-borders-pal` under `build-sgb-portable/`.
Their manifest SHA-256 values are
`8602de14d71ad03848c02e1da7414edfe8ac97fada821948a0cb2f1e153c19ac`
and `fb0b993691e19efd0db10f8f3ccc2713114460d5ba560607aaab42ca76106a98`.
Every exported image matches its full suite. The PAL suite manifest is
`73de6dfea0aa1d1d4fe228640dba547f1d3cce83d9e09a5339208abcfa1d0351`.
Both PAL boards pass the patterned-border, chime and drawing-recovery
witnesses in bsnes. Both NTSC boards pass startup, viewport, input and
release in Mesen. The GBB timed host starts the resident driver and
delivers the authored SOUND packet with audible PCM on both boards.

The idle threshold is 25,200 controller samples for NTSC and 21,000 for
PAL. The controller poll reads all nine bits of the SNES vertical counter
so the post-latch interval remains recognizable beyond line 255. Long
host-frame counts can still include occasional missed controller samples.
[SNES vertical counter and status registers](https://snes.nesdev.org/wiki/PPU_registers).

On both board profiles a bounded bsnes v115 state probe crossed the PAL
threshold from 20,998 to 21,000 and the NTSC threshold from 25,198 to 25,200.
The border stayed static before the threshold and changed afterward. The
probe changed only the firmware's idle count in a saved state. An earlier
PAL image with the NTSC count stayed static through count 21,014. Both
profiles also passed the manual attraction and WRAM cartridge witnesses in
bsnes, and the cartridge WRAM witness in GBB.

An unmodified NTSC SGB1 counter also passed the complete long
`--attraction-idle` run. A separate PAL SGB1 run sampled the untouched
firmware state every 1,000 frontend frames. It reached 21,000 and entered
attraction mode without a synthetic starting count. The short state
probe on that build showed the first border color update on the frame
after the threshold.

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/attraction-pal-idle-qualified sgb2 \
  build-sgb-portable/attraction-pal-idle-observation --attraction-idle
```

## Credits

With settings closed, press L three times, R three times, L three times,
then R seven times, releasing between presses. Both original board programs
start a scrolling credits roll at the end of this sequence in bsnes v115.
The observation used the owned `viewport.gb` cartridge with 650 SNES frames
for startup, followed by four frames per press and release. A subsequent
500-frame capture shows the heading on a black screen. The text is still
scrolling after 2,200 frames. The original timing and presentation differ
by board. [Documented credits sequence](https://gbasp.ru/sgbsecrets-en.html#credits).

The replacement uses the same trigger for its own credits. The scroll
advances one pixel every four VBlanks. The program returns to the cartridge
automatically once its four lines have scrolled offscreen. The credits use
a separate BG2 map. Normal cartridge transfers and the original frame and
palette data survive the roll.

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/credits-qualified sgb2 build-sgb-portable/credits-bsnes --credits
```

The test observes the black background and text position, checks that the
same scroll frame returns after save/load, and compares the full gameplay
picture before and after the roll. It also checks a resumed button press
and cold reset. The preceding program stays on the gameplay picture.

Both privately supplied original programs play music while the hidden credits
scroll. Ten one-second windows after the shortcut had audible PCM in bsnes.
The preceding portable credits remain silent in the same interval. The
replacement now plays its own short repeating motif through the resident
SPC driver. It borrows an unused effect voice and leaves a cartridge-uploaded
driver in control when one is present. The existing credits test also checks
audible PCM before and after a state restore and silence after the game
returns. The preceding NTSC SGB1 build failed this check with PCM peaks of 1.

Both boards pass with the `credits-motif-v1` NTSC and PAL images using the
all-open bsnes v115 build. Credits peaks are 869–879 in NTSC and 868–876
in PAL. All four runs return to peak 1 during gameplay. The separate
resident music, effects and attraction checks pass on both NTSC profiles.
The NTSC all-row viewport witness reports 143/179 and 151/179 complete
updates on SGB1 and SGB2. The firmware-only exports build reproducibly.

| Export | SHA-256 of firmware archive |
| --- | --- |
| NTSC | `aa70a7ae2c87c171666eb465d8aeea9c86f0b63494c61799abf9c5ca424c9b57` |
| PAL | `e1ea953863445b26cf0899e4510e68cca7a74835a6d3302c0ca9f81996517b7a` |

## LCD lifecycle and save-state recovery

The custom palette editor also supports Select to recover the last RGB edit and
Start to toggle a still preview. The Game Boy can continue advancing while the
preview holds the displayed tile set. Palette changes still affect that set,
and pending screen transfers retain their normal capture path. The checker
uses an authored Game Boy update queued before the editor opens. Both bsnes
profiles retained the old tile through the still interval and displayed the
new tile on resume. The palette editor checker also checks a repeated Select
after recovering the edit. [Super Game Boy user guide, pages 11–12](https://world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

`lcd-lifecycle.gb` disables the Game Boy LCD during VBlank on Right, changes
two tiles in VRAM, then waits for Left using JOYP while the LCD remains off.
The host retains the complete old image throughout that interval. Both markers,
including one on the bottom row, appear after the LCD restarts. bsnes v115
and ares v147 passed full-picture checks on both board profiles. bsnes also
passed cold reset after this sequence.

The palette-mask investigation repeats this control with both local original
programs in bsnes. The two markers appear in the first sampled picture after
the Left press and remain visible at every checkpoint through 200 fields on
both originals and both replacement builds. A separate cartridge initially
showed a black viewport after restart on the originals. Holding B to restart
also let the ordinary input handler send an all-zero packet on that cartridge.
Suppressing B in the command handler removes the blackout while preserving the
LCD and tile edits. The restart evidence supports the existing recovery path.
Reports are under `cooperative-promotion-v2/mask-lcd-precedence/` in
`build-sgb-portable/`.

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/lcd-lifecycle sgb2 build-sgb-portable/lcd-bsnes --lcd-lifecycle
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/lcd-lifecycle sgb2 build-sgb-portable/replay-bsnes --replay
```

The replay test saves the whole Libretro subsystem while effect B is sustaining.
On both models bsnes restored the active tone, responded to the pitch update
and stop, and produced five byte-identical framebuffer checkpoints and
99,840 stereo frames per execution. PCM differed from the first sample.
A private control with the original program in the same core likewise
continued playing with a different phase and, in one run, a different
sample count. The check reports both PCM lengths, active peaks and the first
differing sample. It establishes recovery of active sound and picture, with
sample-exact Libretro replay still unverified.

GBB's bounded whole-host runner restored the same portable audio fixture
five times per model and reproduced byte-identical WAV and the final GB state
hash. The 1,150,000-instruction runs produced 48,517 stereo frames on SGB1 and
48,737 on SGB2, including 19,566 and 19,355 nonzero frames respectively. This
runner exercises the real firmware and ICD transport. It has no SNES video
renderer.

The ares `--replay` witness saves after verifying all eight buttons.
It switches to a distinctly colored user palette, loads the state, and
checks the neutral picture and a fresh A press and release. The earlier
check pressed keyboard F, bound to Game Boy B in the test. It consequently
missed the A marker at viewport pixel `(32,8)`. The checker now uses the
same button-to-key mapping during normal input and replay.

Both boards in both region configurations restore the complete neutral
picture and reproduce the pre-save A and release pictures in ares v147
and v148. These launches use the exact `border-theme-word-v1` images, their
256-byte boot trailers and matching region preferences. A parallel v147
PAL SGB1 process exited before cold boot. The isolated retry passes. All
eight qualified runs exit through the mapped Quit hotkey. These results
cover viewport and controller replay.
[ares hotkey settings](https://raw.githubusercontent.com/ares-emulator/ares/v147/desktop-ui/settings/settings.cpp).

The `d25c088` images also pass ares v147 audible save and restore
on all four profiles. The authored `audio-commands.gb` cartridge
switches between effects near 1 kHz and 3 kHz, mutes, unmutes,
stops, then returns to the saved 3 kHz effect. The isolated ALSA
output uses 48 kHz stereo. The checker waits for each fade to
settle, subtracts the constant DC level and checks the resulting
signal and pitch. The mute and stop windows have zero variation
across at least 12,000 samples each. Unmute starts the pitch-zero
effect as specified by the fixture's SOUND packet. Only bounded
statistics and image hashes are retained. The check establishes
audible replay and does not measure continuous timing or PCM
identity in ares. Reports and the probe are under
`build-sgb-portable/cooperative-promotion-v2/ares-audio/`.
[ALSA PCM file plugin](https://alsa-project.org/alsa-doc/alsa-lib/pcm_plugins.html).

Use `--ares-version 148` for its window and integer scaling settings.
The held palette toggle establishes the visible state change before
loading even when the emulator runs below real time. The reports are in
`build-sgb-portable/ares-v147-replay-mapped-input/` and
`build-sgb-portable/ares-v148-qualification/replay-mapped-*/`.
[ares v148 desktop video settings](https://github.com/ares-emulator/ares/blob/v148/desktop-ui/settings/settings.cpp).

On the 32-tile drawing images, an ares v147 SGB2 NTSC run captures all
eight buttons but reports a missing save slot when loading. A fresh run
of the same binary saves and restores the slot. The checker now holds
F5 and F8 through the emulator's keyboard polling. All four profiles
restore the exact idle and A-button pictures and quit through the hotkey.
The first PAL SGB2 process exited before boot. An isolated retry passes.
Both original failure logs and the passing `ares-held-*` reports are
under `build-sgb-portable/pixel-pool-32-v1/`.

```sh
xvfb-run -a python3 scripts/check_sgb_portable_ares.py /path/to/ares \
  /path/to/Database build-sgb-portable/border-theme-word-v1/ntsc \
  sgb2 build-sgb-portable/ares-sgb2-replay --replay --boot-timeout 35
```

### Cartridge battery saves

`battery.gb` tests an authored 8 KiB MBC1 save across four separate
emulator processes. The initial viewport shows an empty marker.
Start writes two correlated bytes in the guest RAM. The next launch
displays the saved marker without input. A third launch sees the same
data and erases it with Select, and a fourth launch sees the marker
cleared. Every stage verifies the viewport and Game Boy input as
applicable. The same save path stays mounted throughout the test.

All four board and region profiles pass every stage in all-open
bsnes v115 with the open boot images. They also pass in ares v147
with its matching region preferences and the open Game Boy boot
trailer. The core writes an 8,192-byte save in both test setups.
The ares whole-machine save-state issue is independent of this
cartridge-battery result. The ROM SHA-256 is
`3231a6dc86fd92afd608bfa1742f34098352b12579317f7f173d1378e16b5430`.
Reports in `build-sgb-portable/portable-battery-v1/` retain image
hashes and the four observations. The suite adds this cartridge
without changing the seven firmware images.
[Libretro bsnes save files](https://github.com/libretro/docs/blob/master/docs/library/bsnes.md).

```sh
suite=build-sgb-portable/with-battery-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_battery.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-battery.json"
xvfb-run -a python3 scripts/check_sgb_portable_ares.py /path/to/ares \
  /path/to/Database "$suite" sgb2 "$suite-sgb2-battery-ares" --battery --boot-timeout 35
```

#### Timer-only MBC3 cartridges

The separate RTC checker assembles an authored MBC3 cartridge with a
battery, a clock and no SRAM. Start writes and halts a known timestamp.
The next process sees the same frozen timestamp. A resumes the clock,
and the checker waits for the seconds to advance before Select clears
the marker. The third process confirms that the saved marker is gone.
Each observation checks all viewport pixels, including the board
marker. The original held-A trial continually rewrote the day-high
register and failed to observe an advancing second. The fixture now
writes one resume edge.

The `4fc0875` builds pass all three stages on both boards in each
region in all-open and stock bsnes v115. Both cores leave a 48-byte
save for the timer-only cartridge. The guest fixture SHA-256 is
`83b87e09988e79af2048a3ce0492c4aa42f1d546efa893b484aef31e6e856994`.
The RTC test leaves the firmware and existing cartridge suite bytes
unchanged. Its reports are under
`cooperative-promotion-v2/boot-ipl-byte-loop-trial/`, including the
earlier held-input result. Physical clock behavior and longer periods
with power off remain unverified.

All 12 RTC stages pass again with the `9a360b63` regional images and
the same cartridge in all-open bsnes. The four reports are
`rtc-{ntsc,pal}-{sgb1,sgb2}.json` under
`build-sgb-portable/cartridge-null-nmi-v1/`.

```sh
python3 -B scripts/check_sgb_portable_rtc.py /path/to/bsnes_libretro.so \
  build-sgb-portable/cooperative-promotion-v2/boot-ipl-byte-loop-trial/qualified-pal \
  sgb2 pal-sgb2-rtc.json
```

## Mouse in the settings panel

The firmware detects a SNES Mouse on port 2 from the automatic controller
word and reads its signed Y and X movement from the remaining serial bits.
Click both buttons to open or close settings. Motion moves the selected row
or shade, left click selects or increases a value, and right click selects the
previous choice or decreases an RGB value. Port 1 remains the game controller.
On the Border row, a right click opens the drawing surface. Left click
draws, right click erases, and the two-button chord closes the drawing.
On the Palette row, right click opens the RGB editor. Move horizontally
to select the shade and vertically to select the component. Left and right
click increase and decrease that component. Move up on the same report
as a right click to open the color chart, or move down with a right click
to open the palette code. Inside either panel, left click applies the
selection and right click cancels. Use the two-button chord to return
to gameplay.
The host leaves the second Game Boy pad released when a mouse is connected.
This replacement panel uses row and field selection. The original interface
uses a free-moving pointer. [SNES Mouse serial format](https://snes.nesdev.org/wiki/Mouse).
[Super Game Boy user guide, page 16](https://world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/mouse-v2 sgb2 build-sgb-portable/mouse-bsnes --mouse
```

In bsnes v115 both board profiles opened the panel using the mouse chord,
moved down and back up, applied a palette by clicking, closed the panel and
matched the full expected game image. A separate input comparison with
privately supplied original programs showed the Game Boy's port-1 Down
marker while the mouse panel was still displayed on both boards. The previous
portable firmware assigned the mouse panel to port 1, swallowing the same
input. The mouse now owns its panel independently. The witness checks that
port-1 direction and action presses reach the game while leaving the mouse
cursor and palette unchanged. It passes in NTSC on both boards and PAL on
SGB2. The port-2 joypad and drawing checks also pass on both NTSC boards.
The extended mouse witness opens the drawing surface, paints a mark and
returns to gameplay using only port 2. The previous firmware leaves
the canvas blank. The same witness passes on both `mouse-drawing-entry-v1`
NTSC images. Their manifest SHA-256 is
`c5476ad7ff92a18648ab413c1d1d85f2ea24a6507bc0422e5b983e96503afab8`.
The NTSC `mouse-menu-ownership-v1` manifest SHA-256 is
`741166b697c37f816e4768a0b79c598ab6f9ee65bb98e18cfab09150dc2ef459`.

The extended mouse witness also opens the RGB editor, selects the second
shade, increments and decrements red, then closes the editor. It checks all
four swatches and the full gameplay picture on return. Both `mouse-rgb-entry-v1`
images pass in bsnes v115. The earlier SGB2 image remains in the settings
panel at the editor entry checkpoint. The manifest SHA-256 is
`34308cf0fe16c9a626daf35fecc5de8993214caef357dd5e3941373ba5c604c9`.

The `mouse-palette-tools-v1` witness checks the chart and code entry
gestures against their rendered swatch and digit, then cancels both
and checks all four RGB swatches. Both boards pass in bsnes v115.
Without the gestures, the earlier SGB2 firmware edits the shade.
The new manifest SHA-256 is
`956694524b7e36be2b68fbbce3872e0210d192dde9f251ec5b83400581a532b8`.

The settings cursor retains signed motion left over after consuming an
eight-pixel step. In settings, one report moves at most one step per axis,
and the retained remainder is below one step. A quiet report therefore
leaves the cursor where it was. In the bsnes settings witness, movements of
11 then 5 pixels move down two rows, and −11 then −5 return to the start.
The previous build stopped after the first row in the positive direction.
The new motion checks pass in NTSC on both boards and PAL on SGB2. The
SGB2 drawing, brush and eraser checks also pass in NTSC bsnes v115.
The NTSC `mouse-remainder-v1` build has manifest SHA-256
`4b13c0226d44e35357a54d075418d1818ed7eeacb299086fecfb6c747700355a`.
Those exact images cold boot with their own GB bootstrap trailer in ares
v147 and pass full viewport and all eight button checks on both boards.
Libretro shards 2 and 7 out of 32 pass 20 of the 314 cases in that build's
inventory.

## Drawing overlay

Open Settings, select the Border row, and press Y. The game continues beneath
an original 32×28 tile drawing surface. D-pad or mouse motion moves the cursor.
A or left click paints. Hold A while moving with the D-pad or hold the
left mouse button while moving to draw through successive cells. Y cycles
through twelve colors, X undoes the last
draw or erase stroke, Select clears the drawing, and Start permits drawing over the
game viewport. The right mouse button erases as it moves. B or the settings
chord returns to gameplay with the drawing visible. Selecting a game or system
border hides the drawing. Press X on the Border row to hide or restore
the current drawing without opening its editor. Reset clears the drawing.
The `paint-border-select-v1` witness checks that choosing a theme hides
the saved drawing, selecting the drawing recovers both marks, and choosing
the game border returns to the original picture. The earlier SGB2 image
leaves the drawing visible on border selection. The new SGB1 and SGB2
images pass in bsnes v115. Their manifest SHA-256 is
`664b2221cef803ea94d52faf4176cea77fc6dcdee43c3086575f457717928d5a`.
R switches between 8×8- and 4×4-pixel brushes. D-pad and mouse motion
follow the current brush size. Each 4×4 quadrant retains its own color.
The larger brush fills all four quadrants, and the eraser can remove
one quadrant without changing its neighbors. Press R and Y together to
toggle the 2×2 detail brush, or R alone to return to the larger brushes.
Press R and X together to toggle the one-pixel pen. With the mouse as
the settings owner, select Border, then move up while pressing the
right button to open the one-pixel pen. Left clicks draw and right
clicks erase one pixel in that mode.

The one-pixel pen stores sixteen 8×8 tiles, in addition to the existing
two-pixel and larger-brush capacity. A stroke can continue editing
already allocated tiles when the pool is full, and new tiles at the limit
leave earlier art intact. Erasing a tile entirely releases its slot.
Clear and Undo retain the full color planes. The rainbow eraser still marks
whole tiles or quadrants. Its preview leaves transparent pixels visible
through to the underlying picture.

The expanded pool uses the private tail of the main viewport staging
area for the upper color planes. Its two Undo buffers sit in private
WRAM gaps below the host stack. Assembly guards separate these buffers
from the viewport, drawing cells and both cartridge code apertures.
The low eight and high eight slots share a sixteen-bit allocation
mask. Clear and Undo restore the full pool, including the high slots.
The eight-slot image fails at pixel `(93,28)` in the same witness.
All four `paint-sixteen-v1` profiles pass the expanded witness in
all-open bsnes, including the full-pool clear and recovery. Their
regional manifests hash to
`17f74428c07c435701b6646a63075d61f85f84d694cba4eb3a30f9ea91795c17`
and `20891f455494a2b6e775ea89655854de23186c0dbd987c95e3fdc275bd5492f9`
in NTSC/PAL order. Exact reports are in
`build-sgb-portable/paint-sixteen-v1-bsnes/`.

#### Drawing slot reuse

When an edit leaves every aligned 2×2 square in a tile uniform, the
one-pixel pen can store the same colors in the detail pool. Uniform
4×4 quadrants fit in the ordinary canvas word. Undo records the original
tile before releasing its slot. If a detailed tile has no room in the
detail pool, the edit can remain in its one-pixel slot. The pool still
holds sixteen tiles that need arbitrary one-pixel detail.

The extended `--paint-pixel` witness fills all sixteen slots, completes
an aligned square, and checks Undo and save-state replay across the
conversion. It then draws a new one-pixel mark and checks the earlier
art. Both previous NTSC images lose the new mark at `(164,29)`. Both
boards pass in NTSC and PAL using all-open bsnes. The same candidate
images pass Mesen viewport, input and live DSP replay in all four
profiles. Ares v147 passes all eight inputs and pixel-exact restore in
each profile. The GBB WRAM witness passes on both boards. The all-open
bsnes scanout witness observes 180 coherent fields per profile and
141/150 NTSC and 157/162 PAL distinct updates over 179 intervals,
in board order.

The full-suite manifest SHA-256 values are
`46a6e83561eabdd4734b8b386cf520ff622fe4b388a5d2d4deab175c9e34e220`
for NTSC and
`e03dd1202371aaa6a803738cc015aa914d82d6f600596df1a39a589f76f243bc`
for PAL. Before and after reports are in
`build-sgb-portable/pixel-pair-packing-v1/checks/`. The regional
Mesen and scanout reports are under `checked/` in the same directory.

The `--paint-pixel` witness checks individual pixels, a mouse diagonal,
single-pixel right-click erasure, clear and undo, rainbow quadrant
erasure, mouse-only entry, the full pool and reuse of a freed slot.
It also replays Undo from a save state and checks the cold and reset
viewport. The preceding image fails the first one-pixel measurement.
The `paint-pixel-v4` images pass on SGB1 and SGB2 in NTSC and PAL using
all-open bsnes v115. The test operates on the same `viewport.gb` in
all four runs. Its SHA-256 is
`6308294368d7eebdd535a7a80a36563fec9874fb927e747cd321523663287597`.

#### Larger one-pixel character pool

The pool holds 24 tiles with arbitrary one-pixel detail. Eight new live
slots fit in existing private WRAM, and the corresponding Undo planes
fit between each border-transfer buffer and the next drawing structure.
Each border transfer still collects only its defined map and colors.
Assembly guards keep both tails outside the cartridge and other drawing
memory. The allocator keeps the previous canvas slots reserved during a
stroke so a newly freed slot cannot overwrite that stroke's Undo data.
The detail packing path still recovers slots when all pixels in every
aligned 2×2 square agree.

The extended witness fills the pool with isolated marks, leaves the
next cell unchanged, clears and restores all 24, erases and reuses a
high slot, and folds a 2×2 mark to free room for another. It replays
Undo across that conversion. The extra slots use yellow ink so the
upper tile planes contain data. The previous firmware loses the mark
at `(157,28)`, where it reaches its 16-tile limit.
The same cartridge passes every checkpoint in all four all-open
bsnes profiles. The before/after runs are in `pixel-pool-24-v1/colored/`.
Two bsnes drawing and cartridge-memory isolation controls also pass,
on NTSC SGB1 and PAL SGB2.

The regional GBB WRAM witnesses retain all six cartridge markers on
both boards. All six SGB1 and SGB2 cable cases pass, including the
SGB1 disconnected cases and SGB2 replay after three shifted bits.
Both regions also pass the measured solo and paired tremolo timing
controls. Mesen 2.1.1 passes viewport, input and live-effect replay on
all four profiles using the open IPL. Ares v147 passes all eight
press/release pairs and pixel-exact restore on all four, including a
fresh NTSC SGB2 run after one load left the changed palette visible.
The failed and successful reports are retained.
All 180 samples per profile have coherent viewport rows after settling.
There are 143 and 151 distinct updates over 179 intervals in all-open
bsnes NTSC, and 158 and 159 in PAL, in board order. The region, field
rate and full counters are in `pixel-pool-24-v1/cadence/`.
Fresh-process write, read, erase and final empty-state checks also
pass in all four bsnes profiles. The battery reports are in the
`battery/` directory and record the exact program and test ROM hashes.
The native boot, firmware, timer fixture, link and SNES execution
selection passes all ten CTest entries. The firmware-core contract,
including the adapter's RTC, rumble and camera fixtures, separately passes
ASan and UBSan with leak detection disabled. SDL dummy camera launches
using a caller-owned Game Boy Camera cartridge reach 240 frames in all
four profiles. These launches exercise the fallback image and audio
initialization at below real time. An attached webcam remains untested.
The reports are in `build-sgb-portable/firmware-camera-v1/`.

The first 24-tile build's expanded Undo routine passed the standard
suite but overflowed the fixed `$C58D` entry point by 50 bytes when
built with decimal palette mappings. The follow-up copies each
16-byte plane group with an existing 65C816 block-move instruction,
preserving the data-bank register. Both the standard and optional
builds fit the same cartridge entry points. The `pixel-pool-24-v2`
standard images pass the extended drawing witness in all four bsnes
profiles. Those exact images pass all eight button press and release
checks and save replay in ares v147. Mesen 2.1.1 uses the open IPL and
replays the same viewport and 15 timed DSP writes on each profile.
Both regions also build with a 256-entry decimal mapping table and
a custom palette selected at reset. The build contract fails on the
preceding commit for both regions and passes with this change.
The controller and mouse decimal entry witnesses pass on the
optional images in both regions, alongside the standard drawing
witness. Compare `pixel-pool-24-v2/checks/` and `option-capacity/`.
The exact regional images also pass the native GBB cartridge-owned
SPC upload, measured tremolo timing and cartridge WRAM checks on
both model profiles. Reports are in `pixel-pool-24-v2/native/`.
The 180-field all-row cadence sequence is identical to v1 in each
profile. The four fresh-process battery stages again pass on both
boards and regions. Their exact-image reports are in `cadence/` and
`battery/` under the v2 build.
Stock bsnes passes boot, all eight forwarded inputs and reset on all
four v2 profiles using its embedded boot images. These reports are in
`stock/`.

The next layout stores 32 one-pixel tiles. The host mirrors only the
18 viewport rows of the normal tilemap in WRAM. Reset still initializes the
entire VRAM tilemap, and the attribute commands upload only the rows they
can change. That frees 896 bytes below cartridge WRAM. The lower pixel
planes use 512 of these bytes and the two Undo tails use another 256.
Moving the two-pixel tiles to the old lower pixel-plane area lets the
upper pixel planes extend to 512 bytes as well. Assembly checks keep
the allocation outside the cartridge hook and work RAM apertures.

The expanded `--paint-pixel` witness checks all 32 live tiles across two
screen rows, leaves the 33rd mark untouched, and checks clear, full
recovery, end-slot reuse and Undo after folding back to a two-pixel tile.
The preceding images fail the same witness at `(157,20)` in both regions.
Both boards pass all 17 drawing checkpoints, plus cold boot and reset,
in NTSC and PAL using all-open bsnes v115. The failing pixel captures
and before/after reports are in `build-sgb-portable/pixel-pool-32-v1/`.
The same four profiles pass direct attributes, stored attribute files,
palette transfers and game borders. GBB verifies eight cartridge WRAM
markers per profile, including the end of the hook and both ends of a
bank-`$7F` transfer. Mesen 2.1.1 passes startup, input and open IPL
execution on all four. Exact-image bsnes runs also pass all eight raw
cartridge ABI checks for capture, packet polling and the LCD-off alias.
The detail brush, mixed-tile recovery and drawing/WRAM isolation
checks pass on all four profiles. Cartridge battery write, read,
erase and final empty-state checks pass across separate bsnes
processes. Ares v147 with the open IPL restores the exact viewport
and replays input on each profile.

| Engine | NTSC SGB1/SGB2 updates | PAL SGB1/SGB2 updates |
| --- | ---: | ---: |
| All-open bsnes v115, settle 250 | 142/155 | 174/177 |
| Mesen 2.1.1 with the open IPL, settle 279 | 126/134 | 177/173 |

Each run compares all 180 coherent samples over 179 intervals.
The drawing changes shorten initialization, so the counts include
a different guest-to-host phase at startup. The hashes of the test
reports and the reproducible archives are in
`build-sgb-portable/pixel-pool-32-v1/milestone-0d8929e-validation.json`.
The portable palette, sound-hook and staged-asset tests and the five
selected native core contracts pass. The full-suite manifest SHA-256
values are `e666d2578492a405010d4928a218c5113a91a30f11229bc5773dc2f1a4ff1c52`
for NTSC and `346696aefc733cb6d72f07deb9a997092086163f9328086e928eabc68afe3e77`
for PAL.

The standard binaries also pass eight bounded title runs in all-open
bsnes with caller-supplied Street Fighter II and Harvest Moon GB. On both
boards and in both regions, the input sequence produces changing
viewports and the final PCM interval is audible. Final peaks range
from 6,618 to 15,814. The reports in `local-title-check/` contain hashes,
input checkpoints and PCM peaks. They establish startup and basic play
for those samples. Full playthroughs and synchronized video and audio
comparisons remain open.

The exact NTSC and PAL programs also complete GBB's 240-frame SDL smoke
check on both boards with the authored viewport cartridge. The dummy
driver initializes audio and each process exits normally. Throughput on
this shared host is 6.2–7.8 frames per second with 234–238 empty queue
events and zero latency resets. This checks integration and teardown.
Realtime playback in the GBB frontend remains unverified for these
images. The five native serial, SGB host, SPC700, IPL and 65C816
contracts also pass under ASan/UBSan with leak detection disabled.
The [desktop smoke procedure](sgb-host.md#experimental-desktop-playback)
describes the frontend options. The four logs are in
`build-sgb-portable/pixel-pool-32-v1/frontend-*.log`. The sanitizer log
is in `build-sgb-portable/decimal-export-v1/native-sanitizers.log`.

#### Forty one-pixel characters

The `d25c088` images keep up to 40 visible tiles with independent
one-pixel marks. The live planes fit beneath the cartridge work RAM
window and just before the relocated canvas words. The four Undo
sections per plane fit below the stack, after the two border palettes,
under the tilemap mirror and below the writable cartridge hook. The
assembler checks each boundary.

The previous 32-slot image misses the expanded drawing at (93,20).
An isolated 40-slot trial keeps all the marks through Clear, Undo and
slot reuse, then changes a neighboring tile when a yellow 2×2 square
is completed. At the fold, the canvas word changes from `F127` to
`F027`. Detail has only 32 slots, so writing detail slot 39 overwrites
the early part of the one-pixel Undo buffer. The firmware now obtains
a free detail slot when changing a tile's representation. If the
detail pool is full, the existing fallback keeps it in the pixel pool.
Selecting the two-pixel cursor over a one-pixel tile also uses its
original planes, so the preview avoids reading an unrelated detail slot.

The updated `--paint-pixel` check verifies the 41st mark is ignored
while the pool is full. It then verifies Clear, all 40 restored marks,
erasure, slot reuse, the fold, Undo replay and reuse in a previously
empty tile. All 17 pixel checkpoints, cold boot and reset pass on
SGB1 and SGB2 in NTSC and PAL using all-open bsnes v115.
Reports, the 40-slot trial patch and the failing state trace are in
`build-sgb-portable/cooperative-promotion-v2/paint-pixel-40/`.
The firmware layout changed, so the replay evidence applies to
states saved with the same firmware image.

The exact images also pass ares v147 cold boot, all eight forwarded
buttons and viewport replay on all four profiles with the open IPL.
All 32 all-open bsnes runs pass across the four profiles. They cover
pixel and detail drawing, drawing RAM, startup, borders, attribute
files, viewport and sound transfers.
Mesen 2.1.1 restores the score-cache copier and reproduces all 245/236
timed writes in NTSC and 236/241 in PAL, in board order. GBB passes
all nine selected native contracts, including the four 40-field
large-sample replay cases, plus the disconnected and connected
cable checks in both regions. All 180 full-pixel cadence samples are
coherent per profile. After 250 settling fields, complete updates
are 145/153 in NTSC and 177/177 in PAL. The preceding image measured
146/152 and 175/176 at the same settle.
Stock bsnes passes all 16 fresh-process MBC1 battery stages and all
12 timer-only MBC3 stages. The 14 optional palette tests and the
13 qualification-runner tests pass. The full-suite manifests hash to
`0cf672518abed63ad5f6e0e20b7fcd32c0516b745284241f4fc69ff726a7f280`
for NTSC and
`f40d48cc0ed7b2eb299a5dc5706c9c519639d72bb0a5bf8f666457a8209b3b06`
for PAL.

```sh
suite=build-sgb-portable/cooperative-promotion-v2/paint-pixel-40
for region in ntsc pal; do
  for model in sgb1 sgb2; do
    python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
      "$suite/fixed-$region" "$model" "$suite/repro-$region-$model" --paint-pixel
  done
done
```

#### Earlier drawing checks

```sh
suite=build-sgb-portable/pixel-pool-32-v1
python3 -B scripts/build_sgb_portable.py "$suite/ntsc"
python3 -B scripts/build_sgb_portable.py "$suite/pal" --region pal
for region in ntsc pal; do
  for model in sgb1 sgb2; do
    python3 -B scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
      "$suite/$region" "$model" "$suite/check-$region-$model" --paint-pixel
  done
done
```

```sh
suite=build-sgb-portable/paint-pixel-v4-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-one-pixel" --paint-pixel
```

Independent Mesen 2.1.1 runs on the same four images pass cold boot
and live-effect replay with the open IPL. All 15 timed DSP writes
agree after save/load. Those runs cover gameplay, input and sound.
The drawing assertions use bsnes.
The exact regional images pass 44 targeted all-open bsnes runs. On each
profile those cover the pixel pen, detail pen, coarse and quadrant brushes,
96 mixed drawing tiles, rainbow eraser, mouse input and strokes, cartridge
WRAM, borders, a rapid uploaded score and framebuffer replay.
The reports are in `build-sgb-portable/paint-pixel-v4-bsnes/`.
The separate SGB1 NTSC recovery witness also passes on
`pan-order-fast-v2` and `paint-pixel-v4` using the same core and
cartridge. It fills 208 mixed-color slots with 224 distinct patterns,
releases one slot and recovers the deferred tile at `(64,24)`. The
batch run on the earlier image timed out at its 600-second case limit.
The direct check completed with the same input binaries. The separate
reports are `build-sgb-portable/*-ntsc-sgb1-paint-recovery.json`.

The renderer shares static characters among single-color tiles and
generates a 4bpp character for each mixed tile. The first implementation
had 76 dynamic slots in SNES VRAM. A tile beyond that capacity retains its color
data in WRAM and displays a single-color footprint. When a slot
becomes free the renderer scans to recover deferred colors, with
bounded work each VBlank. Startup and credits share one tilemap
because the credits cannot open during cartridge validation.

The preceding firmware loses all 16 red pixels when
the adjacent quadrant is painted green. The extended control
checks the exact pixels of both colors, verifies Undo, overwrites
the cell with the coarse brush, erases one quadrant and resets.
Both NTSC profiles pass in bsnes v115, including the independent
mouse diagonal and save-state replay of a canvas recovery.
The `independent-brush-final` NTSC firmware manifest SHA-256 is
`14e26dd334c82bb14f29f118b95d9d2100b3a267fa49aa3ddb26779799bf8097`.
The matching PAL build's manifest SHA-256 is
`6295c73ee383e2157039d6e8027e3cf9e2852b7b1d64fbaae874b5109c96e07f`.
The firmware-only exports in `firmware-brush-final-ntsc` and
`firmware-brush-final-pal` match all seven images in their respective
full suites. Their manifest SHA-256 values are
`9d2e34eda5ccbb331fd8f20786a601a2f3c1d3c2e4c200aadd5b0145c6d2d58a`
and `1d9b6a85bc4ebd656bdf5e7440b554c3833891ac8ccf51335f1933c13f169003`.

The renderer now represents the partial single-color shapes using five
characters per color and the SNES horizontal and vertical flip bits.
This increases the dynamic allocation to 208 characters. A free list
gives allocation and release constant cost. Entries remain in WRAM after
the allocation fills. An undrawn or erased cell can release its tile for
a deferred update.

The dense drawing check also exposed missing tilemap writes with the
original per-VBlank limit. The earlier capture had `1122` in all 96
canvas cells, but several map entries still referenced the preceding
single-color shape. Its first failing pixel was `(56,28)`, white where
the witness expected green. Mixed-color tiles now consume more of the
VBlank update allowance because they write 32 character bytes as well as a
map entry. Dirty updates, Undo and eraser finalization leave pending work
queued when there is too little blank time. The unchanged user-input
sequence checks all 6,144 pixels in a 96-character red-and-green canvas.

```sh
suite=build-sgb-portable/mirrored-brush-final
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-paint-capacity" --paint-capacity
done
```

The NTSC manifest SHA-256 is
`86834d46bd6f35fe78ad043ec2adfb2dcdaf2ab37a90851d7564e224bd8c04c7`.
The PAL manifest SHA-256 is
`58ffb343d5603ee3312e9b13f63b33572f4e82adad1732eb7dcdcddf45fc4f71`.

When a drawing fills the private character pool, the recovery scan now
skips cells already represented by a shared character. It examines up to
16 candidates per field, including pending eraser marks, and checks the
remaining blanking interval before publishing a recovered mixed character.
The original `--paint-recovery` witness put 96 uniform cells ahead of 224 mixed
cells, filled the 208 slots, then erased both green quadrants of an earlier
cell. The old SGB2 firmware still presents the deferred cell as red after
64 fields of recovery. The corrected NTSC suite restores both lower green
quadrants on SGB1 and SGB2 in bsnes v115.

The newer [drawing recovery witness](#shared-drawing-characters) uses
distinct patterns to consume the same number of slots.

The NTSC manifest SHA-256 is
`b1e0cb4ab0b323fe3ee0236be0db538cfae48021c1eefb87fa00ae9753f29288`.

In the drawing panel, each mouse report consumes its full signed movement
and retains the fraction below one brush step. With a button held, the brush
draws or erases each intervening cell along the same path in either direction.
A WRAM bitmap tracks changed tiles, including multiple quadrants in one
tile. Each VBlank the renderer publishes up to eight uniform tiles or
two mixed tiles, with a shared allowance for a combination of the two.
Undo saves each tile's original value on its first edit during a press.
One X press restores the whole stroke, even after closing and reopening
the canvas. Repeated visits to a tile retain its value from before the
stroke. Restoration publishes at most eight tiles per VBlank and needs
no reserved cartridge work RAM. The journal lives in the gap between
the alternate viewport stage and the cartridge range at `$7E:B000`.

The extended `--paint` witness checks that Undo removes all four tiles
of a controller stroke, then that it restores an earlier green tile
after a mouse stroke crosses and revisits it. The prior build erases
only the final controller tile. The new witness passes on both NTSC
boards in bsnes v115. Two builds of `paint-undo-v2` reproduce the
manifest SHA-256
`1729cc244289e1e63a4549c74d3fb05f3d82ff22c1e699a5b027408b0de9f468`.

```sh
suite=build-sgb-portable/paint-undo-v2
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-paint" --paint
done
```

On both NTSC boards in bsnes v115, `--mouse-stroke` draws a five-cell
diagonal from a single 16-by-8 pixel report, retraces it with the eraser,
and leaves zero painted cells. The previous firmware paints only the
origin and its first neighbor. The test also draws all 33 cells after
a 127-pixel report followed by a one-pixel report, checks the blank
canvas and guest image after reset, and compares the entire cold viewport.
The existing settings mouse, drawing, both brush sizes, eraser preview and
cartridge WRAM checks also pass on both boards. Two builds have the same
complete checksum inventory.
The NTSC `mouse-stroke-v5` manifest SHA-256 is
`ca54490d7c0fb4b20005a52a10b7d82168b19055b025c2c1eab6362e6569a6f1`.

```sh
suite=build-sgb-portable/mouse-stroke-v5
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-sgb2-stroke" --mouse-stroke
```

Press L in the drawing panel for the eraser preview. A or a held left mouse
button marks painted areas under the current brush. Marked areas cycle
through colors while the original art stays in the drawing buffer. Select
erases the marks. L, X or closing the panel discards the preview. Outside
preview mode, Select clears the canvas and the right mouse button erases as
before. The preview and confirmation reproduce the documented drawing-tool
behavior using the replacement panel's controls.
[Super Game Boy user guide, pages 13–14](https://world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/paint-v1 sgb2 build-sgb-portable/paint-bsnes --paint
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/fine-brush-qualified sgb2 build-sgb-portable/brush-bsnes --paint-brush
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/rainbow-v4 sgb2 build-sgb-portable/eraser-bsnes --paint-eraser
```

In bsnes both profiles passed two color choices, undo, border-only clipping,
drawing over the game, hiding and recovering the cursor, clearing and reset.
The continuous-stroke checks draw the same four cells with two input devices,
close the drawing overlay, and confirm the colors remain visible. The previous
firmware exits with only the first cell of the held controller stroke painted.
The palette editor, normal mouse settings navigation and cartridge border
transfer checks also passed on both profiles.
The drawing buffer uses `$7E:3800–3BFF` so clearing it preserves cartridge
code in `$00:1800–1FFF`. The `--paint-wram` witness executes the same
cartridge-uploaded program before and after the drawing clear. It fails on
the previous layout and passes on both board profiles with private drawing
storage.

With `drawing-visibility-v1`, the paint witness hides a drawing
covering both the border and viewport from the Border row. It checks
the underlying game picture, selects the drawing again and checks
that the same marks return. The previous image leaves the drawing
visible at the hide checkpoint. Both SGB profiles pass the updated
drawing witness and the brush, eraser, WRAM and menu controls in bsnes.
The same drawing check passes on both PAL builds. Their manifest hash is
`aeca2566f7ac0c48da8aa494a9457d24d83f200e984ffa96f05b7481b49d3b23`.
[Selecting the saved drawing, Super Game Boy user guide, pages 8 and 14](https://www.world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

The original fine-brush implementation used one byte per tile for a
shared color and quadrant mask. The current drawing buffer uses two
bytes per tile in the same private area. The preview uses a packed
mask at `$7E:AE00–AFBF`. Cancel and confirm
process a bounded range of cells during VBlank. The eraser fixture marks
one quadrant, samples two different preview colors, cancels and verifies
the original paint, then confirms and checks the neighboring art. It restores
a bsnes save state taken with marks pending, verifies the same confirmed
result and checks that reset clears the drawing. The preceding image has
no preview in the same fixture.

Confirming the rainbow eraser now records one Undo action for the marked
region. The same journal saves the original tile values as each marked
tile is removed. In the extended `--paint-eraser` witness, Undo
restores an erased red quadrant and leaves the independent green tile
intact, including after replaying the eraser confirmation from a
save state. The preceding image removes the green tile and leaves the
red quadrant empty. The `eraser-recover-v1` builds pass on both NTSC
boards in bsnes v115. The manifest SHA-256 is
`d5067ac81757207daf3b114ad07eb3881c7bee2152bcfc572c476c41bd26f7a9`.

Select on the drawing canvas now saves the whole visible drawing before
clearing it. Repeating Clear before a new edit preserves the saved
canvas. Undo restores up to eight changed tiles and scans at most one
row per VBlank. The same private journal stores the pre-clear canvas.
The prior build clears both marked tiles and cannot recover either of
them. The new eraser witness recovers both, and the large mouse-stroke
witness recovers all 33 brush positions after a clear. It restores a
save state taken during Undo and checks the same completed output.
Both witnesses pass on both NTSC boards in bsnes v115. The
`paint-clear-recover-v1` manifest SHA-256 is
`27a248cd4edca6c632df4fecd5292fdbe1b06ffde39284f0daa480e8dd2e7f7d`.

## Unused retail command slots

The retail SGB1 and SGB2 programs leave the picture unchanged when the
cartridge sends `TEST_EN` or `OBJ_TRN`. The prototype meanings of these
slots are outside the retail replacement. The portable dispatcher already
ignores these command IDs.

The `retail-commands.gb` witness begins with a yellow `PAL01` control,
sends enable and disable packets for both reserved slots, then sends a
cyan `PAL01` to prove that subsequent commands still run. With bsnes v115,
both original programs retained byte-identical complete pictures through
the four reserved commands and changed the palette on the final control.
Those comparisons allowed 650 host frames for the original startup
animation. Both replacement images passed the checker at cold boot and
reset, including all six button press and release pairs.
[Prototype command history](https://eldred.fr/pandocs/SGB_Command_Prototype.html).

```sh
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  build-sgb-portable/retail-qualified sgb2 build-sgb-portable/retail-sgb2 --retail-commands
```

## Shared drawing characters

Mixed-color drawing cells can share a SNES character when their four
quadrant colors match. The firmware checks one cached character per lookup.
A miss can allocate another slot, and only the last reference releases
the old character. An edit that breaks a match changes just the selected
cell. Save states keep the drawing, its character references and Undo data.
The 208-character limit still applies to distinct patterns, and the brush
still operates in four-pixel steps.

```sh
suite=build-sgb-portable/paint-sharing-v1
python3 scripts/build_sgb_portable.py "$suite"
for model in sgb1 sgb2; do
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-sharing" --paint-sharing
  python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
    "$suite" "$model" "$suite-$model-capacity" --paint-recovery
done
```

The first witness draws 224 mixed-color cells. The earlier image loses the
green quadrant after the character pool fills. Both boards retain
the two colors and check isolation, Undo and state restore in NTSC and PAL
bsnes v115. The GBB host also recovers all five cartridge WRAM markers with
both updated NTSC images. The capacity witness draws 224 distinct patterns
and verifies 208 complete tiles before recovering one deferred cell on both
NTSC profiles. The other visible cells retain their colors. The established
brush, capacity, eraser and mouse-stroke checks also pass on both profiles.
The NTSC full-suite manifest SHA-256 is
`a8ce1e0acfdd600ab95ff23fd3b2161da7104290c78f4e6c5930a9dc76a4df22`.
The firmware-only manifests hash to
`9bd1c19bb9b4e60c0e749a2c1a943d76d8265adafeb586a91b64f0d4a2e5073d` (NTSC)
and `4f6e93c6bf80a73a58a96bde7884b3eee6811b907121c42f4bdb325c406e47ea` (PAL).

Both privately supplied original board programs move the drawing cursor by
two pixels on an isolated Right press in bsnes v115. Near the right edge,
the default pen leaves a 2×2 red mark after the cursor moves away. The
comparison restores the same drawing state and repeats the movements without
pressing A to remove cursor pixels from the measurement.
[Drawing controls](https://www.world-of-nintendo.com/manuals/super_nes/super_game_boy.shtml).

The replacement detail brush stores sixteen independent colors per tile.
It can keep 32 detailed tiles in addition to the existing drawing pools.
When a tile returns to four uniform quadrants, it releases its detail slot.
An edit that needs a new slot when all slots are occupied leaves that tile
as it was. The mouse can erase a single detailed mark. Preview erasure
still marks a whole character or quadrant and can be undone. The press
journal and Clear recovery retain the detailed marks, including across an
emulator save and restore of the whole machine.

The `--paint-detail` witness compares neighboring marks within one
quadrant, a stroke crossing a character boundary, erasure and recovery.
It also restores a state with two colors and repeats Undo. The preceding
firmware fails the first neighboring-mark assertion on both boards.
Both NTSC and both PAL profiles pass in all-open bsnes v115. The NTSC
and PAL full-suite manifests hash to
`93dae66e337fda732b84ef95583de77bd3ad704fc523850085591edc6426e453` and
`88d6fb8e226841c5f4b4694593465e866ad9c8e445b9bbd0af8244b431a63a64`.
The live viewport witness displays 143 and 150 complete NTSC updates
out of 179. All eighteen rows agree in every observation.
Mesen 2.1.1 also passes startup, cold viewport, button and release
checkpoints for both NTSC images.

GBB's bounded 65C816 host initially stopped at `$39` while testing the
drawing journal, then `$3D` when reserving detailed character slots.
It now executes `AND abs,Y` and `AND abs,X`, including the extra cycle
before the operand read for 16-bit indices or a page crossing. The
indexed address carries across the data-bank boundary. The native
contract covers both index and accumulator widths, preserved carry,
and the 16-bit read straddling a bank boundary. The same firmware and
pad script now reach the 2.4-million-instruction bound on both boards
and leave the expected `21` byte for adjacent green and red marks.
The focused native opcode contract passes with ASan and UBSan, with
leak detection disabled.
[W65C816 instruction and bus timing](https://downloads.reactivemicro.com/Apple%20II%20Items/Hardware/65816_16bit_Card_for_IIe/65816%2016bit%20Card%20-%20Software%20Developer%27s%20Guide.pdf#page=22) ·
[Absolute indexed bank crossing](https://apprize.best/programming/65816/20.html).

```sh
suite=build-sgb-portable/paint-detail-v3-ntsc
python3 scripts/build_sgb_portable.py "$suite"
python3 scripts/check_sgb_portable_libretro.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 "$suite-detail-check" --paint-detail
```

## Remaining work

| Area | Remaining work |
| --- | --- |
| Game audio | Broader uploaded instrument and cartridge coverage, gain quantization and next-pattern timing. Long scores support sequential late repeats and a counted loop across 63 preceding repeat intervals in linear order. Terminal loops can return within a validated repeat interval or the following suffix. Longer and differently ordered histories and the independent traversal-read limit remain open. Dense and late solo ties use the same validated lookahead. The resident music slots use replacement compositions. |
| Menu | Both measured original programs agree on the complete password-index table, including their 32 default presets. The local build options install those values. Other program revisions, more distinct drawing cells and the full range of original redraw and input behavior remain open. |
| Cartridge video | Frame throughput during viewport DMA and broader cartridge takeover testing. |
| Platform | Qualify SGB2 serial-link use and boot and save-state behavior across more emulators and native hardware. |

### Uploaded-note articulation

The eight articulation levels were measured by playing authored eight-note
passages through both caller-owned original programs. Each note has a
distinct pitch. The observer retains only its voice 2 DSP key-on and
first key-off timestamps and the image hashes. A following rest separates
the last release from score completion. The
[public N-SPC format](https://sneslab.net/wiki/N-SPC#Note_Duration_(VCMD_$01-$7F))
describes the gate selector and its fractional units.

The later [varied-duration tests](#articulation-across-varied-durations)
update the gate fractions and reproduce the latest remaining release
differences with the current score clock.

The portable gate uses the high byte of duration times an
independently fitted articulation fraction. It clamps the result to at
least one score tick and leaves two ticks for release for durations of
three ticks or more. Both schedulers use the same calculation at note
setup, and ties keep their existing continuation behavior. This removes
the standalone player's two calibrated tempo, duration and articulation
tuples. The diagnostic music image retains them for its older experiments.

Both programs pass the eight solo sweeps at tempo 96 with 8-, 17- and
64-tick durations and at tempo 45 with a 40-tick duration. The preceding
programs fail all eight. Each sweep checks every note and the onset
intervals with a two-pulse window. A pulse is 2,048 SPC clocks, and the
key-off window includes one additional 32-clock DSP sample. The largest
gate error across the eight sweeps falls from 37,354 to 4,106 SPC clocks.
At duration 8 and the shortest articulation, the original boards release
after about 1.33 pulses. The preceding firmware takes about 5.55 and the
new firmware takes about 2.6.

The paired eight-tick traces still show a first-to-second onset difference
of about 5,440 SPC clocks. Later onset intervals in those passages fit the
two-pulse window. The paired 64-tick trial misses one release bound by
115–123 SPC clocks on the two boards. A held-peer passage with varied
durations at tempo 77 misses two release bounds on each board, by
about 1,900 and 3,500–3,900 clocks. The traces leave fine-grained paired startup and
gate scheduling open. Baseline, trial and final reports are in
`build-sgb-portable/score-gate-v1/`.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/score-gate-v1/refitted/ntsc
python3 scripts/probe_sgb_score_gates.py "$trace" /path/to/local/reference-images \
  "$suite" gates-long.json --model sgb2 --case long --verify
```

#### Articulation across varied durations

The latest paired eight-tick comparison passes the onset and release
windows on both boards after the catalog clock change. A separate
paired passage uses note lengths 27, 38, 19, 51, 24, 37, 29 and 46
while the peer holds a longer note. The observed onsets fit the
window, but articulation 0 releases too early and articulations 1
and 6 too late. For example, at tempo 77 SGB1's second release is
46.08 timer pulses after key-on on the original and 49.02 on the
preceding portable player. The note durations and their onset order
agree. A fast solo passage exposes a separate early release for
articulation 2.

The correction updates the independently fitted fractions in the
shared gate calculation. The countdown, shortest gate and final
two-tick release allowance are unchanged. The pinned evidence
covers paired passages at tempos 66, 77 and 137 and the fast solo
passage at 192 on both boards. The fixture retains the inputs,
program and boot hashes and DSP observations of authored notes.
The preceding firmware passes 0 of 8. The corrected firmware
passes 8 of 8 in each region. The maximum release error across
the eight cases falls from 8,041 to 2,649 SPC clocks in NTSC.
The checks run from the pinned observations without the original
binaries.

```sh
trace=build/gameboy_snes_65c816_apu_trace
for region in ntsc pal; do
  python3 -B scripts/check_sgb_portable_catalog_clock.py "$trace" \
    "suite-$region" "score-gate-$region.json" \
    --reference tests/fixtures/sgb/portable/score-gate-quantization.json
done
```

The reference control keeps the existing two-pulse tolerance,
including the additional 32 SPC clocks for a release. The first
trial repaired the varied-duration passage but failed the existing
64-tick solo check. A second trial repaired the long notes and
still keyed off articulation 2 too early in the fast solo case.
The final fractions pass the original eight solo sweeps, the
larger paired and two-tick controls, and the 20 NTSC and 14 PAL
bsnes playback controls. The measurements establish the checked
articulation behavior with a bounded timing error. Exact DSP phase
and a wider range of durations remain open. In a separate SGB2
solo witness at tempo 63 with 64-tick notes, the first onset
interval still differs by 4,995 SPC clocks versus 4,954 before the
fraction change. All its releases fit the window after the change,
and the paired version passes both windows. This leaves an
independent solo startup timing difference. Input hashes,
before/after results and the rejected trials are under
`build-sgb-portable/pal-viewport-followup-v1/audio-remaining/`.

#### Solo score startup

In the slow SGB2 witness, the original's first nonzero Timer 0 read
follows the key-on by 279 SPC clocks. The replacement's first read
with a nonzero count follows it by 969. The original also polls the
timer during setup. These are bus and DSP observations from a
caller-owned reference running the authored score. They leave the
original's internal sequencer phase unknown.

The portable solo player now credits two timer pulses to the
fractional score clock at its first timer arm. It skips that credit
when it would consume a complete score tick. The later events keep
their continuous phase. Polyphonic startup uses its existing scheduler.
A fixed phase credit shortens slow passages too much, and the trial
without the whole-tick guard exceeds the release window at tempo 192.

| SGB2 solo, tempo 63 and 64-tick notes | Original | `3254359b` | With startup credit |
| --- | ---: | ---: | ---: |
| First onset interval, SPC clocks | 530,685 | 535,680 | 531,522 |
| First note gate, SPC clocks | 96,928 | 99,538 | 95,423 |

The 11 pinned solo comparisons pass in both regions across both boards,
up from 10/11 with `3254359b`. They cover tempos 45, 62–64, 96 and 192
and include an eight-tick leading rest. The same candidate passes four
separate holdout scores, 32 bsnes playback controls, all eight regional
bsnes cadence runs and four Mesen cadence runs. The checker uses the
existing two-pulse windows on relative timing, including the 32-clock
DSP sample margin on releases. Exact key-on phase remains unverified.

```sh
cmake -S . -B build-score-clock -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DGAMEBOY_BUILD_TESTS=ON -DGAMEBOY_BUILD_SDL=OFF
cmake --build build-score-clock --target gameboy_snes_65c816_apu_trace
for region in ntsc pal; do
  suite="build-sgb-portable/solo-clock-$region"
  python3 -B scripts/build_sgb_portable.py "$suite" --region "$region"
  python3 -B scripts/check_sgb_portable_catalog_clock.py \
    build-score-clock/gameboy_snes_65c816_apu_trace "$suite" "solo-score-$region.json" \
    --reference tests/fixtures/sgb/portable/solo-start-phase.json
done
```

The qualification workflow runs the pinned witness against both full
regional suites. The local before/after results, timer observations
and trial patches are in `audio-remaining/` under
`build-sgb-portable/pal-viewport-followup-v1/`.

#### Paired score startup

The shorter paired witness can prepend an eight-tick rest using
`--leading-rest 8` and vary the shared clock using `--tempo`.
The resting track still sets its tempo before its first timed event.
At tempos 48, 77 and 96 the stock portable image adds about 2.5–2.7
timer pulses to the first-to-second audible interval on both boards
when the first event is a note. With a leading rest, the same
interval is within 472 SPC clocks of the original in all six runs.

An SGB1 trace at tempo 96 records the first key-on just 545 SPC clocks
after the portable driver enables Timer 0. Its first nonzero Timer 0
read follows the key-on by 2,154 clocks. The original trace reads two
pending counts 279 clocks after the first key-on. These register
observations establish a different clock phase at playback entry.
They do not expose the original score driver's internal state.

The `arm-before-dsp` experiment moves timer enable before preparation
of the initial set of DSP voices. The later notes in the tempo-96
short witness retain the same steady intervals within
one timer pulse. The initial interval at tempo 96 changes from
about 22.89 to 21.01–21.04 pulses, compared with 20.23–20.24 in
the originals. The same change improves the short first interval
at tempos 48 and 77. It also brings shorter initial intervals to
other scores. On the existing 16-tick paired tempo controls, three
of six cases move below the 88,000-clock lower bound. On the ordered
voice-gain controls, both SGB2 cases move below their initial
88,000-clock bound. The original programs measure 91,354 clocks for
steady tempo and 91,479 for the assignment control. SGB2 measures
92,024 for the first interval of the voice set-then-fade control.
Those are separate authored cartridges with different preparation
paths. The experiment remains separate from the firmware while
these differences are open.

The patch and exact trial images are in
`build-sgb-portable/paired-clock-entry-v1/arm-before-dsp/`.
The parent directory retains the matched original and current
observations, plus a bounded extract of timer polls and DSP key-ons.
Trial failures are retained under `qualified/native/`.

A follow-up varies the placement of the sample transfer and the
peer's note boundaries. All intervals below are first-to-second key-ons
in 2,048-clock pulses. The same cartridge is used in each pair.

| Board and authored score | Original | Portable |
| --- | ---: | ---: |
| SGB1, 8 ticks, uploaded separately, held peer | 20.23 | 22.89 |
| SGB1, 8 ticks, uploaded separately, aligned peer | 20.71 | 23.65 |
| SGB2, 8 ticks, uploaded separately, aligned peer | 20.71 | 23.62 |
| SGB1, 8 ticks, uploaded with score, aligned peer | 20.94 | 23.62 |
| SGB1, 17 ticks, uploaded separately, aligned peer | 44.72 | 47.63 |
| SGB2, 17 ticks, uploaded separately, aligned peer | 44.71 | 47.63 |
| SGB1, 8 ticks, resident instrument, held peer | 22.01 | 22.63 |
| SGB2, 8 ticks, resident instrument, held peer | 22.03 | 22.66 |
| SGB2, 8 ticks, resident instrument, aligned peer | 22.51 | 23.17 |
| SGB1, 17 ticks, resident instrument, held peer | 46.01 | 46.62 |
| SGB2, 17 ticks, resident instrument, held peer | 46.03 | 46.65 |

Aligning both voices and combining the score and sample transfer each
leave an initial delay in the uploaded-instrument cases. The held resident
cases and the sampled eight-tick aligned resident case are within 0.7 pulses.
The resident source numbers differ
because the portable driver uses its own samples. These timing results
do not establish the waveform or the original driver's setup sequence.
The reports identify both firmware sets and the exact authored cartridge.
They are under `paired-clock-entry-v1/discriminators/`.
The combined SGB1 control reproduces the original's first Timer 0
read of two counts at +279 SPC clocks after KON. The portable
driver reads one at +2,521. This trace also retains the timer
enable/target writes and key-on landmarks. It omits reads and writes
to the programs' working memory.

Adding an unused uploaded instrument while leaving both voices on
resident instrument 2 changes this result. The original reports
20.71 pulses between the first two key-ons and the portable build
reports 23.33. Both drivers select the same sample numbers as in
their resident-only controls. This separates asset-catalog presence
from selecting an uploaded instrument.

The portable player now arms Timer 0 before preparing the first
paired event when a validated catalog is present. Scores without
a catalog keep the established ordering. Later events keep using the
running timer. The change leaves the tempo and timer period intact.
It changes the spare-asset interval to 21.80 pulses and the combined
upload interval from 23.62 to 21.79, compared with 20.94 in the
original. The first nonzero Timer 0 read in the combined case
increases from one count to three at the same +2,521 SPC clocks,
compared with two at +279 in the original. The early timing is still
approximate. The unrestricted early-arm experiment above remains
outside the firmware because it regresses catalog-free scores.

The ten [pinned score observations](../tests/fixtures/sgb/portable/paired-catalog-clock.json)
hold the original key-on and key-off times relative to the first
key-on, and the original program, bootstrap, IPL and owned witness
hashes. The new build passes all ten with the existing two-pulse
tolerance. The preceding image passes three. For these ten cases,
the largest initial onset error falls from 6,017 to 2,232 SPC clocks.
The resident-only control keeps its initial interval of 47,524
SPC clocks. The two leading-rest controls change by 32 clocks.
The checker regenerates and verifies each witness cartridge and
requires no original binaries to repeat the verification.
The exact `80c9685b` regional programs also pass all ten pinned cases
in NTSC and all ten in PAL. The reports are `catalog-clock-ntsc.json`
and `catalog-clock-pal.json` in `cooperative-promotion-v2/icon-retention-v1/`
under `build-sgb-portable/`.

```sh
trace=build/gameboy_snes_65c816_apu_trace
root=build-sgb-portable/paired-catalog-clock-v1
for region in ntsc pal; do
  python3 scripts/check_sgb_portable_catalog_clock.py "$trace" \
    "$root/$region" "$root/gates-$region.json"
done
```

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/pixel-pair-packing-v1/checked/ntsc
python3 scripts/probe_sgb_score_gates.py "$trace" /path/to/local/reference-images \
  "$suite" gates-paired.json --model sgb1 --case short --tracks paired --tempo 96
python3 scripts/probe_sgb_score_gates.py "$trace" /path/to/local/reference-images \
  "$suite" gates-paired-rest.json --model sgb1 --case short --tracks paired \
  --tempo 96 --leading-rest 8
python3 scripts/probe_sgb_score_gates.py "$trace" /path/to/local/reference-images \
  "$suite" gates-combined.json --model sgb1 --case short --tracks paired \
  --combined --aligned --timers
python3 scripts/probe_sgb_score_gates.py "$trace" /path/to/local/reference-images \
  "$suite" gates-spare.json --model sgb1 --case short --tracks paired \
  --spare-asset --aligned --timers
```

### Uploaded-score gain and pan

Eight authored score sweeps run the same cartridges with both original
programs, the current portable player and a trial mixer. The original boards
agree on 114 steady key-on pairs each. Sweeps vary song volume, voice volume,
velocity and pan separately. Additional notes vary all four together.
The [public format description](https://sneslab.net/wiki/N-SPC_Engine#Song_Volume_.28VCMD_.24E5.29)
describes the squared voice level. The trial uses an independently calculated
fixed-point square, interpolated velocity control points and a bounded pan
curve. It uses no original program data.

| Steady DSP comparison per board | Current absolute error sum | Trial absolute error sum |
| --- | ---: | ---: |
| Song volume | 190 | 0 |
| Voice volume | 202 | 0 |
| Velocity | 216 | 8 |
| Pan | 388 | 4 |
| Joint song and voice volume | 124 | 2 |
| Full-volume pan | 448 | 68 |
| Full-volume velocity | 108 | 14 |
| Combined holdout | 284 | 9 |

Error is the sum of absolute DSP register differences across the two
channels and all notes in a sweep. The largest trial error is four DSP
units at high-volume pan. The trial passes all eight polyphony cases,
including the unchanged 92,000-clock bound, and the six shared gain and
four signed pan cases. All twelve paired voice-fade cases pass.

The trial also fails six of ten mixer-slide cases, four of twelve solo
gain cases and two of 28 pan-assignment cases. The tests remain enabled
with their existing assertions. The solo voice-fade ramp shows a real
remaining timing difference. Both original boards' last change to
zero occurs about 90,850 SPC clocks after the second key-on. The trial
reaches the same zero at 72,171 clocks. Measuring to the final write
instead gives about 124,000 clocks on the originals, because they
continue writing zero through the scheduled end. A linear amplitude
assertion alone cannot establish when the score's ramp ends.

Feeding the trial's solo mixer from the score clock makes the same
SGB1 voice fade first reach zero at 96,823 clocks. The unmodified
original reaches zero at 90,856 clocks. The same trial global fade
reaches zero at 96,823 clocks against 86,777 on the original. These
isolated traces show why switching the clock alone is insufficient.
The portable pan also repaints only when the integer position changes.
The original emits more intermediate gain updates. The reports in
`build-sgb-portable/score-gain-square-clock-v2/` retain this clock trial.

The first mixer trial stayed outside the firmware. The probe sources,
bounded DSP reports, candidate patch and manifests are in
`build-sgb-portable/score-gain-square-v1/`.

The later `score-gain-square-v3` trial reruns the same 114 notes with the
updated score clocks. Both boards reproduce the 1,960 to 105 error
reduction and four-unit maximum trial error. The original software
also confirms that a low, nonzero logical gain can quantize to zero.
For example, the running solo voice fade produces key-on gains
`22, 21, 11, 0` on SGB1. The preceding linear player produces
`54, 53, 39, 13`, and the square trial produces `23, 21, 11, 0`.
The original ED reassignment lowers the third value from 11 to 9.
The trial produces 11 for both at that key-on, so those notes still
need separate timing and gain measurements.

In the staggered paired pan fixture, the original second voice first
reaches its endpoint about 100,245 clocks after key-on. The trial
reaches it at 101,865, and the preceding portable mixer reaches it at
118,244. The original keeps writing the endpoint through about 123,700
clocks. The trial ends its writes at about 118,250. The distinction
between a gain becoming audible and the logical ramp ending matters
for an assertion about the clock. The waveform and intermediate
changes still differ. The measurements are in `steady/`,
`solo-blackbox/`, `ramps-current/` and `ramps-trial/` in the trial
directory.

The revised mixer multiplies tremolo attenuation into voice gain
before squaring the combined gain. The first square trial also
squared the attenuation separately and passed only two of six
tremolo checks. With one square, all six pass. Solo modulation
covers DSP gain 0–7, and the first paired note covers 0–11 and
3–11 on its two active sides. Both original board programs show
the same ranges. The samples within each oscillation still differ.
For example, the first solo gain write in the original SGB1 trace
lands 14,448 SPC clocks after KON, while the revised replacement
writes at 24,153. The next steps in modulation timing can use the
unchanged solo and paired witness cartridges.

The gain and pan checks now account for the original's quantization
at low gain. A nonzero logical endpoint can produce a zero DSP
value. The stereo, pitch, slope, endpoint and command-order checks
continue to run. The pan test times the first quantized endpoint
and records the last register write separately.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/tempo-square-tremolo-v1/ntsc
python3 scripts/probe_sgb_score_gain_curve.py "$trace" /path/to/local/reference-images \
  "$suite" gain-holdout.json --model sgb2 --case gain-holdout
python3 scripts/check_sgb_portable_duet.py "$trace" "$suite" \
  tremolo-observations --tremolo
```

#### High-gain stereo panning

The portable pan curve now attenuates the louder side gradually above
the center gain and caps the endpoint. The mixer uses the same squared
voice gain, center gain and sign handling. The adjustment uses one
generated curve for both sides, with the opposite side mirrored.

The 21-position full-gain sweep reduces the sum of the stereo DSP
register errors from 68 to 32 on each original model. The largest
individual error falls from four units to three. A separate 12-note
passage changes pan, song gain, track gain and velocity together. Its
total error falls from 22 to 15 on each board. The prior 14-note combined
holdout improves from nine to six. These comparisons observe the two
channels at key-on. Sub-tick gain writes and PCM equivalence are open.

The checked-in observation file records the cartridge and reference
image hashes and the authored note measurements. The verifier
rejects all four baseline board and score combinations before the
change. The NTSC and PAL runs use the same test cartridge bytes and
the two NTSC original observations. The saved report carries the
register measurements needed to rerun the comparison without the
original program images.

Unchanged GBB contracts check shared gain (6/6), signed stereo phase
(4/4), live mixer slides (10/10), pan assignment order (28/28), pan
cancellation (8/8), and one- and two-voice tremolo (6/6). Reduced
reports, the curve trial and input inventories are in
`build-sgb-portable/pan-soft-knee-v1/`.

Both observation bounds pass on all four board and region profiles.
The exact images also pass all twelve all-open bsnes sound witnesses
for paired pan slides, signed phase and tremolo. All four Mesen 2.1.1
profiles replay the same fifteen DSP writes at their saved timestamps
with the open IPL. All four ares v147 profiles restore the viewport
and button input and exit with the quit hotkey. Files under `final/`
pin the firmware, cartridge and emulator versions used for these checks.

```sh
root=build-sgb-portable/pan-soft-knee-v1
trace=build/gameboy_snes_65c816_apu_trace
reference=tests/fixtures/sgb/portable/pan-gain.json
python3 -B scripts/probe_sgb_score_gain_curve.py "$trace" "$reference" \
  "$root/final/ntsc" pan-sgb1.json --model sgb1 --case edge-pan --verify
python3 -B scripts/probe_sgb_score_gain_curve.py "$trace" "$reference" \
  "$root/final/pal" pan-sgb2.json --model sgb2 --case pan-holdout --verify
```

#### Uploaded note velocity interpolation

Both locally supplied original programs agree on the DSP gains of a
16-note velocity sweep. The portable player's middle velocity control
points put several full-gain notes one DSP unit below the reference
on both sides. The interpolation now uses 142, 178 and 218 at those
control points. Zero and full velocity, pan and score timing use the
same paths. The two measured mixed-control passages check the same
curve at other song and voice gains, pan positions and velocities.

| Authored score | Prior total stereo gain error | Updated error |
| --- | ---: | ---: |
| Full-gain velocity sweep | 14 | 8 |
| Mixed gain holdout | 6 | 5 |
| Mixed pan holdout | 15 | 12 |
| Full-gain pan sweep at maximum velocity | 32 | 32 |

The totals are sums of absolute DSP register differences across the
two channels and all note onsets. All 12 pinned comparisons pass
across SGB1 and SGB2 in NTSC and PAL. The 84 native mixer checks cover
slides, pan phases, shared gain, solo gain, tremolo and voice gain
ordering. Residual steady gain errors and interpolation between DSP
writes remain measurable. The reports are in `steady-gain-followup/`
under `build-sgb-portable/pal-viewport-followup-v1/repeat-five-v1/`.

```sh
python3 -B scripts/probe_sgb_score_gain_curve.py build/gameboy_snes_65c816_apu_trace \
  tests/fixtures/sgb/portable/velocity-gain.json /path/to/portable-pal \
  velocity-pal-sgb2.json --model sgb2 --case edge-velocity --verify
```

#### Stereo gain across pan positions and levels

The steady-note sweeps use all 21 pan positions at five fixed
combinations of song gain, voice gain and velocity. Each sweep sets pan
before every new note on voice 2. Both locally supplied originals give
the same stereo DSP gains for all five sweeps. The fixture records
their observations and hashes for the authored cartridges and the
observed images.

The portable player now derives a monotonic curve from seven gain and
slope anchors. The two stereo channels use the same curve in opposite
directions. The third velocity control point moves from 105 to 104.
The table still occupies 21 bytes and the velocity table 16 bytes.
These changes affect the gains, with the same score and fade scheduling.

| Authored sweep | Song / voice / velocity | Previous total error | Updated total error |
| --- | --- | ---: | ---: |
| Full | 255 / 255 / 15 | 32 | 12 |
| Balanced | 255 / 192 / 15 | 28 | 10 |
| Mid | 224 / 187 / 13 | 20 | 12 |
| Soft | 176 / 165 / 11 | 8 | 6 |
| Upper | 255 / 242 / 14 | 48 | 18 |
| Mixed pan holdout | Varies | 12 | 7 |
| Mixed gain holdout | Varies | 5 | 3 |
| Full velocity sweep | Velocity varies | 8 | 8 |

Total error sums the absolute difference at each measured onset across
both DSP channels. The largest error in the five full pan sweeps is
one DSP gain unit per channel. The mixed pan holdout still reaches two.
All 32 comparisons meet their bounds across SGB1 and SGB2 in NTSC and
PAL. The older portable build fails four of the five new sweep bounds.
On the earlier independent low-gain pan sweep the total error falls
from four to zero on both boards. Song and voice sweeps remain exact.
The joint gain and ordinary velocity sweeps retain error sums of two
and eight, with at most one unit per channel.
The current images also pass 156 native mixer, fade and pan cases
across both regions, 12 bsnes mixer scenarios and four Mesen
open-IPL sound and timed replay checks.
This covers steady notes. The time and gain trajectory of a pan ramp
are measured separately below.

Five native score checks still expected pitches 2398 and 2540. That
predates the independent linear-score result in both original boards
and portable pitch correction from `9584e6aa`. With their original
assertions the preceding firmware also passes only 4/8 polyphony and
0/32 end-of-pattern pan checks. Requiring the observed values of 2404
and 2548 restores these checks. All 168 native polyphony, pattern-tail
pan, pattern-tail gain, live tempo, and tempo ordering cases pass
across both regions. Voice, pitch, gain and timing assertions retain
their existing precision.

```sh
python3 -B scripts/probe_sgb_score_gain_curve.py build/gameboy_snes_65c816_apu_trace \
  tests/fixtures/sgb/portable/pan-gain-shape.json /path/to/portable-pal \
  pan-balanced-pal-sgb2.json --model sgb2 --case pan-balanced --verify
```

#### Pan duration at three tempos

The authored pan-clock probe uses a 24-tick fade between the two stereo
endpoints on voice 2. A steady voice 3 distinguishes a single score track
from the multitrack scheduler. The same six cartridges run on both
privately supplied boards and both portable programs. It records only
DSP writes and the hashes of the images and cartridge.

| Model and track mode | Last DSP pan write at tempos 48 / 96 / 192, original | Last write, portable |
| --- | --- | --- |
| SGB1 solo | 248,553 / 124,085 / 61,713 | 96,729 / 96,761 / 96,715 |
| SGB1 paired | 247,478 / 122,082 / 60,897 | 95,224 / 95,214 / 95,210 |
| SGB2 solo | 250,598 / 124,032 / 61,766 | 96,729 / 96,761 / 96,715 |
| SGB2 paired | 249,522 / 122,132 / 60,942 | 95,224 / 95,150 / 95,274 |

Times are SPC700 clocks relative to the second key-on. The original
24-tick fade yields 31–123 DSP writes depending on tempo, and reaches
the audible endpoint before its final write. The portable fade yields
20 writes in all twelve cases. Doubling the tempo approximately halves
the original schedule while the portable schedule stays almost fixed.
The portable pan also has fewer gain steps at the same tempo.

The isolated `pan-score-clock-v1` trial advances paired pan on the
existing score clock. It moves the three SGB1 paired last writes to
259,104 / 127,944 / 62,504 clocks and still writes 20 gains per case.
This confirms duration and interpolation need separate treatment.
The clock-only trial fails both existing paired mixer timing cases.
Those cases use the previous 4,096-clock estimate, and the trial
still lacks the original gain trajectory. The firmware and the
existing assertions remain in place. Reports and trial patch are in
`build-sgb-portable/pan-clock-v1/` and `build-sgb-portable/pan-score-clock-v1/`.

The isolated fractional trial integrates the signed pan position on
every raw pulse and interpolates between adjacent gains. At tempos
48, 96 and 192 it makes 128, 64 and 32 writes in the paired SGB1 probe.
The same original program makes 122, 60 and 31. The trial's final
writes are at 259,084, 127,988 and 62,484 clocks, roughly 2.6–4.9%
later than the corresponding original. It still uses the portable
linear gain curve. Both boards pass the eight-voice and pan-cancel
checks. The paired E1/E2 assignment ordering fails the test that
requires the two complete mid-ramp ranges to be disjoint.
In the original programs those ranges also overlap. At equal
elapsed time the E1-first fade still has higher left gain in both
originals and in the trial. A comparison at matched clock offsets
can protect that ordering without using the earlier mixer curve
as the reference for how quickly each gain changes.
The trial and reports are in `build-sgb-portable/pan-fraction-clock-v3/`.
The original opaque E1/E2 reports retain the exact cartridge hashes
in `build-sgb-portable/pan-order-baseline.json`.

The order checker now compares the held stereo gains at 40,000, 43,008,
45,056, 47,104, 49,152 and 50,999 SPC clocks after the third key-on.
Both original board programs show higher left gain when E1 precedes E2
at all six offsets, in solo and paired playback. At 45,056 clocks the
paired left gains are 19 and 18 on SGB1 and 20 and 18 on SGB2. The read
at each offset uses the most recent preceding DSP write. The original
window observations remain in the report, along with checks for the
other voice, assignments, cancellation and completion.

The duration sweep also finds that the fade can advance ahead of its
note's key-on. At tempo 96, both original programs produce these gains
at the second key-on with the same authored scores. Last writes below
are for SGB1 in SPC clocks relative to that key-on. The original one-tick
case completes by the key-on and has no subsequent pan writes.

| Duration | Original gain at key-on, both track modes | Original last write, solo / paired | Portable last write, solo / paired |
| ---: | --- | --- | --- |
| 1 | 70 / 0 | -390 / -819 | 2,529 / 2,964 |
| 2 | 44 / 44 | 5,301 / 1,361 | 6,631 / 5,104 |
| 3 | 20 / 61 | 8,935 / 7,394 | 10,733 / 9,187 |
| 8 | 2 / 68 | 37,605 / 34,483 | 31,230 / 29,630 |
| 16 | 0 / 69 | 80,613 / 79,079 | 63,998 / 62,402 |
| 32 | 0 / 69 | 168,679 / 165,557 | 129,516 / 127,930 |

The portable gain at all twelve second key-ons remains `0 / 96`.
The original two-tick fade has reached the center by that point, and
the original 32-tick fade continues about 38,000 clocks longer than
the portable one. The score pulse, the first update at note setup and
the gain curve therefore require separate observations.
The early and later DSP writes and exact cartridge hashes are recorded
in `build-sgb-portable/pan-clock-duration-v{2,3}/` and
`build-sgb-portable/pan-clock-duration-portable-v1/`.

The original one-tick endpoint at the second key-on repeats at tempos
48, 96 and 192. It also survives an E1 assignment to the center between
the fade command and the note. With a two-tick fade followed by the same
assignment, the original again starts the note at the far endpoint.
This additional control distinguishes start-of-note progression from
setting the position when the fade command is parsed. The original
observations are in `pan-clock-duration-one-tempo-v1/` and
`pan-clock-short-assignment-v1/` under `build-sgb-portable/`.

A solo-only trial that applies a one-tick target immediately during
parsing reaches the correct stereo side on the simple score. Adding
E1 after E2 leaves that trial at its center gain `48 / 48`. Both
original boards reach the endpoint `70 / 0` on that score. A separate
note-setup trial queues the one-tick fade through the later E1 and
reaches `96 / 0` on both simple and compound scores. The magnitude
still differs and the two-tick fade still starts at the wrong gain.
These limited trials isolate the command ordering and remain outside
the portable player. Their patch and measurements are in
`pan-fade-unity-v3/` and `pan-unity-note-v1/`.

The portable player now commits a one-tick E2 at its owning timed
event in both schedulers. A following E1 in the same event cannot
delay completion. A tie or rest publishes the new stereo registers
at that event even though it does not key on a new note. A resident
effect retains its DSP voice ownership. The change leaves the duration
and arithmetic of longer ramps in place. Two 64-entry phrase histories
move to the free halves of SPC page `$5A` to fit the additional code.
The retained loop cursor is still at `$59FF`, before those histories.

The authored test checks the far endpoint at the second note and, on
ties and rests, an earlier DSP write at the continuation boundary.
Both original board programs satisfy it. The previous firmware passes
4 of 16 cases, all ties. The new firmware passes all 16 cases on
identical cartridges and 8 additional assignment checks at tempos 48
and 192. The portable full-volume endpoint remains `96 / 0` where the
originals produce `70 / 0` in these scores. The correction qualifies
when the endpoint takes effect. Exact gain and two-tick fade interpolation
remain open. Results are in `pan-unity-qualified-v2/gate/` and
`pan-unity-qualified-original-v1/` under `build-sgb-portable/`.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/pan-unity-qualified-v2/ntsc
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-one-tick-rest.json --model sgb2 --tracks paired --event rest \
  --tempo 96 --duration 1 --verify-one-tick
```

#### The first step of a longer pan fade

Both original board programs write equal left and right gain at a new
two-tick fade between the stereo endpoints. The write lands before key-on
for a note and at the continuation boundary for a tie or rest. They then
reach the far endpoint within that same event. Reversing the direction or
using an inset pair of positions symmetric about the center gives the same
initial balance. With an E1 assignment after E2, the original uses the
slope from before the assignment and advances from the new position. For
example, a two-tick fade from 0 to 20 followed by E1 at 5 begins at
`66 / 11` on SGB1 instead of the unassigned `44 / 44`. The two channels
can continue changing while the voice is keyed off during a rest.

The solo player consumes a pending pan command at its next timed event
and reuses the same step routine used by the running fade. The paired
player uses the retained E2 slope for the first step, then stores the
position for subsequent pulses. Both paths preserve the resident
effect's ownership of the voice. Positive fades consume one duration
unit at the event and keep their current clock and gain arithmetic for
the remaining units. Gain updates now reach the DSP during rests for
pan movement. The check for a cancelled solo fade still requires the
same gain at each note.

The two-tick checker covers note, tie and rest starts in solo and paired
playback on each board. All 12 cartridges have identical SHA-256 values
across the original, previous and current runs. The originals pass all
12, the one-tick build passes 4 and the current build passes all 12.
The eight previous failures comprise four note onsets still at `0 / 96`
and four rests missing the center write. The new center gain is
`48 / 48`. The original gain is `44 / 44`. Eight more matched-cartridge
note comparisons at tempos 48 and 192 also pass on both implementations.
The portable player takes about 2,200–3,200 SPC clocks after key-on to
reach the far endpoint in those tests. The original measurements span
1,231–8,553 clocks depending on board, tempo and track mode. Ramp timing
after the first update, fractional stereo gain and some compound
sequences remain open.

The old reverse-edge check required the fourth note to retain the third
note's gain. Both originals begin the reversal before the fourth key-on
and produce `21 / 0` at that key-on in this low-volume witness. The new
check follows the trajectory from that note, verifies the two channels
move in opposite directions and verifies the endpoint. The staggered
two-voice check now takes the initial gains from the first key-on and
retains the independent timing and overlap checks for both fades.
The earlier trial results and comparison gains are in
`build-sgb-portable/pan-onset-first-step-v1/`. The regional builds,
checks and before reports are in `pan-onset-first-step-v2/`, with
the directional and original continuation probes in `pan-onset-direction-v1/`.
The exact NTSC builds also pass all 110 native GBB checks for mixer
slides, pan assignment and cancellation, pattern-tail pan, polyphony,
solo gain and paired voice fades.
The original programs also pass the revised native staggered check on
both boards. The reverse-edge evidence uses the measured pan registers.
The full portable checker expects the independently authored pitch values,
which differ by a few units from the originals in those fixtures.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/pan-onset-first-step-v2/ntsc
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-two-tick-rest.json --model sgb2 --tracks paired --event rest \
  --tempo 96 --duration 2 --verify-two-tick-center
```

The `pan-fraction-clock-v7` experiment shares the note clock's phase,
resets the fraction on assignment and saturates both parts of the fixed
point position at the stereo endpoints. The exact build passes 28 pan
assignment checks with the matched-clock assertion, 8 pan-cancel
checks, 8 polyphony checks, 12 voice-fade checks and 32 pattern-tail
checks. Both overlapping-pan tests still fail. The trial's SGB1 paired
last writes at tempos 48/96/192 are 259,032/127,936/62,432 clocks
after key-on, against 247,478/122,082/60,897 on the original. For the
separate staggered overlap score, the original voices first reach
their audible endpoints in about 66,000 and 100,000 clocks. The
trial retains the linear pan curve and arrives later. It does not ship
in the firmware. The matched report and candidate source patch are in
`build-sgb-portable/pan-fraction-clock-v7/`. The retail staggered
DSP observations are in `build-sgb-portable/pan-overlap-retail-v1/`.

A short-score follow-up after the steady gain update samples each
paired pan ramp at every raw timer pulse and linearly interpolates
between adjacent gain coefficients. The stored position still advances
at whole score ticks. The authored matrix uses 24-tick full and inset
fades, both directions, on each board. Five cartridges per board match
their corresponding original-run hashes. Comparing held gains at
512-SPC-clock intervals, the trial lowers mean per-channel error in
eight of ten cases. At tempo 96, the forward cases improve from 4.07
to 1.05 and from 4.29 to 1.20 on SGB1 and SGB2. At tempo 192 the
errors increase from 1.88 to 2.32 and from 1.84 to 2.40. The trial
produces 28–89 distinct gain changes over these passages, compared
with 10–18 in the current portable player and 27–86 in the original
observations. Its final writes remain close to the current player's.
The fast cases need separate clock-phase evidence. The trial uses part
of the wide validator's scratch space, so it remains a short-score
experiment outside the shipped firmware. The isolated patch, image
manifest and matched timing reports are in
`build-sgb-portable/pan-gain-shape-v1/`.

The subsequent clock witness records nonzero timer 0 counter reads
and DSP writes against the second note's key-on using the same paired
cartridges at tempos 48, 96 and 192. The median intervals between the
reads are 2,046–2,047 SPC clocks on the originals and 2,033–2,038 on
the replacement. Both originals first read a nonzero counter at
+279 clocks after key-on on all six runs. The portable player's first
nonzero read is at +2,509 or +2,533. Its tempo-192 case returns two
counts on that read. The original cases already service separate reads
at +279 and +1,638. This establishes a post-key-on service phase
difference, including a batched read on the faster case. It does
not identify the exact interpolator or justify changing the timer
period. Whole-tick gain changes still miss intermediate positions.
The bounded `*-matched-clock-*.json` reports preserve the selected
counter reads, relative clocks, gains and cartridge hashes under
`build-sgb-portable/pan-direction-v1/`.

The probe's `--timers` option records each selected read as its
offset in SPC half clocks from key-on, hardware register, counter and
DSP phase. The gain timestamps remain in whole SPC clocks. Run the
same command against the portable suite and your local original images.
Add `--original` when using the local originals.

```sh
python3 -B scripts/probe_sgb_pan_clock.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-ntsc paired-pan-timer-sgb2.json --model sgb2 --tracks paired --timers
```

The same investigation runs an equal-origin and target control. The
originals continue writing their steady `44 / 44` gain through the
requested fade duration. Their 31–123 writes and final timestamps
match the moving-fade case at each tempo. The replacement holds
`45 / 45` without repeating the writes. With an E1 assignment to
position 5 after a 24-tick E2 from 0 to 20, both originals start at
`15 / 63` and produce out-of-range pan gains near the ramp's end.
For example, at tempo 192 SGB1 writes raw gain bytes `115 / 88`
at +52,541 SPC clocks and `0 / 137` at +56,405. DSP gains are
signed, so byte 137 represents -119. The replacement bounds the
intermediate position and stays within the normal gain range. These
are observations of the supplied programs in emulation. The
overrun's hardware behavior and cause remain unverified. The
forward, reverse, inset and same-position reports retain the exact
cartridge hashes. Future clock comparisons should use bounded
trajectories and keep this compound assignment separate.

#### A pan fade with zero slope keeps its deadline

The authored score starts at the center, requests a positive E2 fade
to the center, assigns pan position 4 with E1 and starts its next note.
Both original board programs hold the reassigned gain until the E2
deadline and return to the center. The previous portable schedulers
discarded the fade when its starting position equalled its target.
Its balance stayed at position 4.

The solo scheduler now keeps an ordinary zero-distance pan record.
The multitrack scheduler retains a zero-valued signed step for any
duration greater than one. The existing one-tick path still applies
its target at the owning event. Both schedulers use the same stored
target and countdown at completion. The driver and extension sizes,
phrase history ranges and sample allocation limits stay the same.

| E2 duration and scheduler | Original return, SPC clocks after key-on | Portable return, NTSC and PAL |
| --- | ---: | ---: |
| 2 ticks, solo | 5,118–5,157 | 3,852–3,919 |
| 2 ticks, paired | 1,361 | 3,203 |
| 8 ticks, solo | 37,464–37,469 | 36,643 |
| 8 ticks, paired | 34,342–34,347 | 35,947–36,011 |

Both original programs pass the deadline check in all eight
board, duration and track combinations. The preceding firmware fails
all eight on the identical cartridges. The new firmware passes all
16 across NTSC and PAL. The check requires the assignment at key-on,
one audible transition back to center, and the deadline window for
the requested duration. The originals still issue additional
unchanged writes before that transition in some cases. Exact write
cadence and the moving fade's fractional trajectory remain open.
Reports with cartridge and firmware hashes are in
`build-sgb-portable/pan-direction-v1/`.

The eight-tick tie and rest controls find a second mismatch in the
solo scheduler. With no integer movement at the timed event, it
sets no gain update marker. A tie or rest also has no new note
setup, so the E1 assignment remains inaudible until the next DSP
update. The scheduler now requests a gain write at those boundaries
when it consumes the queued E2. The resident effect ownership guard
still applies. The shared multitrack implementation already publishes
the assignment. Both originals place the solo transition 85,229–85,276
SPC clocks after the first key-on and return at 123,720–123,762.
The updated firmware publishes it at 85,367–85,477 and returns at
122,692–122,799. All 32 note, tie and rest cases pass across the four
firmware profiles. The eight solo continuation cases fail on the
build containing only the deadline fix.

With the same continuation and a target one position above the
original pan, the current firmware publishes the reassignment and
reaches the new target. Both originals show five additional distinct
gains between those events. This isolates fractional movement below
one whole pan position without changing the existing deadline check.
With duration zero, both originals and the replacement keep the new
balance for the next note. Those cancellation controls leave the
audible level of the tie or rest in place until the next note.

The 24-tick version holds the new balance until 121,975 SPC clocks
after key-on in both paired NTSC traces. Both originals return at
121,946–121,988. Mesen 2.1.1 with the open IPL saves after the second
key-on and verifies the center transition before the third. Restoring
replays all nine timed voice writes per NTSC profile and all twelve per
PAL profile. The preceding SGB2 NTSC image reproduces the writes on
restore and fails the required center transition.

```sh
python3 -B scripts/probe_sgb_pan_clock.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-pal stationary-pal-sgb2.json --model sgb2 --tracks paired \
  --tempo 96 --duration 2 --duration 8 --origin 10 --target 10 --assign-after 4 \
  --verify-stationary-assignment
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-pal sgb2 stationary-replay-pal-sgb2 --open-ipl --zero-ram --pan-replay
```

#### End a running pan fade at a pattern boundary

A 24-tick pan fade begins on the second eight-tick note. Its pattern
ends before the fade reaches the far side. The next pattern plays two
more notes on that voice, with or without a companion track in either
pattern. Both original board programs keep the balance reached at the
boundary, `20 / 61`, through both returning notes. A new E2 on the
terminator is discarded. An E1 after it still applies, giving
`11 / 66`. The no-fade control returns at `0 / 70`.

The previous solo player leaves its countdown and pending pan command
active across the boundary. The multitrack player leaves its active
mask set and can overwrite the terminating voice's live position with
the pan captured during lookahead. The correction ends the active
ramps and preserves each reached balance. The first ready terminator
retains E1 on either side of E2. The voice and sample storage layout
stays the same.

| Track count before and after the boundary | Previous portable live fade | Updated portable |
| --- | --- | --- |
| Solo to solo | Starts at `22 / 61`, continues to `71 / 0` | `22 / 61` held |
| Solo to paired | `22 / 61` held | `22 / 61` held |
| Paired to solo | Reverts to `0 / 71` | `22 / 61` held |
| Paired to paired | Starts at `0 / 71`, continues to `71 / 0` | `22 / 61` held |

Both original board programs pass all 40 cases. The preceding NTSC
build passes 30 of those 40 on the same ROMs. The corrected build
passes all 80 across SGB1 and SGB2 in NTSC and PAL. The test checks
pitch order, stereo position, both returning gains and every gain
change between them. The 212 adjacent native cases cover pan
assignment and cancellation, pattern-tail pan and voice gain,
carried notes and the eight-voice transition bound. The exact
binaries also pass eight all-open bsnes PCM checks, four Mesen
open-IPL pan replays and four ares v147 boot, input and restore runs.
All 16 live-fade cases pass under ASan and UBSan with leak detection
disabled.

The Mesen boundary replay saves on the second note while its pan is
still moving. Both returning notes use `22 / 61` on all four
replacement profiles, and restoring reproduces all 25–29 timed
writes. The preceding NTSC images replay deterministically and
return at `0 / 71` and `71 / 0` on their two notes. The original
stationary-pan replay still passes on all four profiles.
The GBB link witnesses also pass with these exact images. All
twelve bsnes commercial smoke checks reproduce every viewport hash
from the previous images and retain audible final intervals. Six
checks produce different PCM peaks.

Reports with cartridge and firmware hashes are under
`build-sgb-portable/pan-direction-v1/`. The standalone observer
starts each run with the same authored score and sample.

```sh
python3 -B scripts/probe_sgb_pan_boundary.py build/gameboy_snes_65c816_apu_trace \
  /path/to/portable-pal pattern-pan-pal-sgb2.json --model sgb2 --verify
python3 -B scripts/probe_sgb_pan_boundary.py build/gameboy_snes_65c816_apu_trace \
  /path/to/local/reference-images pattern-pan-original-sgb2.json --model sgb2 --original --verify
python3 -B scripts/check_sgb_portable_mesen.py /path/to/Mesen \
  /path/to/portable-pal sgb2 pattern-replay-pal-sgb2 \
  --open-ipl --zero-ram --pan-boundary-replay
```

#### Pan completion follows score tempo

The portable pan ramps now advance when the same fractional score
accumulator crosses a whole tick as note durations. New fades still
consume their first step at the owning event. Song-volume and voice-volume
ramps keep their previous clocks. No DSP gain curve or note clock changed.

The matched 24-tick witness has the same cartridge hash per tempo and
track mode across all implementations. Both originals and the new
firmware pass all twelve checks of the last pan write. The preceding
portable build fails all twelve because the duration stays around
91,000–93,000 clocks at every tempo. The first write reaching the
audible endpoint can precede the last write on the original. The
portable player still produces fewer distinct intermediate gains and
usually reaches its first audible endpoint at its last step.

| Model and track mode | Last DSP pan write at tempos 48 / 96 / 192, original | Last write, portable |
| --- | --- | --- |
| SGB1 solo | 248,553 / 124,085 / 61,713 | 248,028 / 123,169 / 59,670 |
| SGB1 paired | 247,478 / 122,082 / 60,897 | 246,667 / 121,679 / 58,203 |
| SGB2 solo | 250,598 / 124,032 / 61,766 | 248,095 / 123,169 / 59,670 |
| SGB2 paired | 249,522 / 122,132 / 60,942 | 246,603 / 121,679 / 58,267 |

The prior ramp duration checks used the earlier clock. In the solo
low-volume pan fixture the original first reaches the far endpoint at
roughly 99,000 clocks and still writes it around 124,000. The staggered
paired fixture's original last writes occur about 81,000 and 124,000
clocks after each voice's key-on. The revised checks use the measured
completion intervals, and continue to require independent onset times,
monotonic gain changes, correct endpoints and genuine overlap. The
older failures and original-program reference observations are retained
in `build-sgb-portable/pan-score-clock-v2/`. Baseline hashes and
traces of the preceding player are in `pan-score-clock-v1/`.
All 98 native GBB mixer-slide, assignment, cancellation, pattern-tail
pan, polyphony and solo gain checks pass on the exact NTSC images.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/pan-score-clock-v2/ntsc
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-pan-score-clock.json --model sgb2 --tracks paired --verify-score-clock
```

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
python3 scripts/probe_sgb_pan_clock.py "$trace" /path/to/local/reference-images \
  sgb1-paired-original.json --model sgb1 --tracks paired --original
python3 scripts/probe_sgb_pan_clock.py "$trace" build-sgb-portable/border-theme-word-v1/ntsc \
  sgb1-paired-portable.json --model sgb1 --tracks paired
python3 scripts/probe_sgb_pan_clock.py "$trace" /path/to/local/reference-images \
  sgb1-short-fades-original.json --model sgb1 --tracks paired --original \
  --tempo 96 --duration 1 --duration 2 --duration 3
python3 scripts/probe_sgb_pan_clock.py "$trace" /path/to/local/reference-images \
  sgb1-short-fade-assignment.json --model sgb1 --tracks solo --original \
  --tempo 96 --duration 1 --duration 2 --assign-after 10
```

#### Solo song and voice fades on the score clock

The same authored tempo probe can substitute `E6` for song volume or
`EE` for voice volume. The original traces show the first gain step
at note setup. For an SGB1 solo song fade from 224 to 16, the original
prefix is `0 / 70` and the 24-tick fade begins at `0 / 64`. A one-tick
fade begins at `0 / 0` and has no later gain write. With two ticks
the original begins at `0 / 19` and reaches `0 / 0` during the note.
The tested voice-volume fades yield the same onset ordering.

The solo mixer now consumes one pending step for each of pan, song
volume and voice volume at their owning event. It then steps all three
records on the note clock carry. Each record retains its own countdown,
direction and fractional remainder. A zero-duration command still
stops its fade without advancing a step. The song and voice writes on
sounding notes use the same DSP ownership check as pan.

The 24-tick replica of the SGB1 solo song fade now ends at
247,918 / 122,967 / 59,519 SPC clocks after key-on at tempos
48 / 96 / 192. The originals end at 248,572 / 124,101 / 61,735 on
SGB1 and 250,616 / 124,056 / 61,788 on SGB2. The preceding
portable player finishes around 96,000 clocks at all three tempos.
The portable one-tick fade now reaches its endpoint before key-on.
Its endpoint is `0 / 6`. The two-tick portable onset is `0 / 51`.
The original's different gain law remains visible even when the
scheduler follows the same event ordering.

Both original board programs continue DSP writes for the lower-volume
24-tick native fixture until about 124,000 clocks after key-on.
Their first zero gains occur at about 86,800 clocks for song volume
and 90,850 for voice volume. The revised duration check retains the
minimum step count, monotonicity and endpoint range while taking those
observations into account. Original and preceding portable traces are
in `build-sgb-portable/mixer-gain-clock-v1/`. The regional builds and
checks are in `build-sgb-portable/solo-mixer-score-clock-v1/`.
The exact NTSC images pass 10 mixer-slide, 12 solo-gain, 28 pan
assignment and 8 polyphony checks in GBB.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/solo-mixer-score-clock-v1/ntsc
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-solo-song-clock.json --model sgb2 --tracks solo --fade song --verify-score-clock
```

#### Shared song gain and independent voice gain at paired note onset

The matched two-track witnesses also show the first step of `E6` and
`EE` before the shared key-on. For the one-tick fade the original
publishes the final gain before key-on and has no subsequent level
change. With two ticks it publishes an intermediate gain before
key-on and reaches the target on a later score pulse. The preceding
portable player begins both variants with the prefix gain and applies
its first step after key-on.

The paired song fade consumes its first step after interpreting the
owning event's assignments. The voice fade uses its pending command to
consume just that voice's first step. Both reuse their normal ramp
step routines. The song mixer preserves the computed slope when
an assignment follows the fade command. The score driver retains
the current zero-length cancellation and peer voice ordering.
Six phrase histories now occupy consecutive 64-byte ranges at
`$5A40–$5BFF`. The two loop-address bytes and loop event cursor move
after the solo mixer flags in page `$5D`.

All twelve matched 24-tick fade comparisons pass across both boards,
both fade kinds and tempos 48, 96 and 192. For the SGB1 paired
song fade, the previous player's last writes occur at
259,016 / 127,856 / 62,384 clocks after key-on. The new player
finishes at 246,555 / 121,568 / 58,167, against
247,493 / 122,103 / 61,043 on the original. All eight short-fade
cases pass the onset check on both originals and the new player.
The preceding player fails all eight. At key-on the portable curve
produces `0 / 6` for one tick and `0 / 51` for two ticks. The
originals produce `0 / 0` and `0 / 19` respectively. This amplitude
gap and sub-tick update timing still need separate qualification.

The earlier voice-coupling check allowed 2,000 clocks of setup before
the shared key-on. The two voices' DSP writes in the revised player
are about 2,067 and 429 clocks ahead of that key-on. The updated
2,500-clock window keeps the guard against early lookahead writes.
The original guard failures are retained alongside the verified runs
in `build-sgb-portable/paired-gain-onset-v2/`. Reference observations
with ROM hashes are in `build-sgb-portable/mixer-gain-clock-v1/`.

The two original programs distinguish a running fade from a new ED
assignment by `11 / 7` versus `9 / 7` at the third key-on in the
assignment witness. Both portable variants produce `38 / 31` at
that onset. The later portable gains at 12,000, 18,000, 24,000 and
30,000 clocks are 35/33/31/28 without the assignment and 34/33/31/27
with it. At those same relative clocks the original ramps also retain
the assignment's attenuation. The check compares both key-ons and
these held levels, preserving the same gain on the peer voice and
the same final pair. Original and portable observations are in the
paired build's report directories.
All 40 focused shared-gain, command-order, independent voice-fade
and polyphony checks pass. All 54 pattern-boundary and 30 phrase
repeat and branch checks pass on the same images.

The paired tie probe shows a separate gap after this note milestone.
Original SGB1 writes the first song-gain step at the tie boundary.
The portable one-tick case keeps the held DSP gain until the next
key-on, and the two-tick case publishes only the second step. The
live gain and DSP register need to be synchronized at the continuation.
The reproducible traces are in
`build-sgb-portable/paired-gain-continuation-v1/`.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/paired-gain-onset-v2/ntsc
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-paired-voice-clock.json --model sgb2 --tracks paired --fade voice --verify-score-clock
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-paired-voice-onset.json --model sgb2 --tracks paired --fade voice \
  --tempo 96 --duration 1 --duration 2 --verify-short-gain-onset
```

#### Paired gain at ties and rests

The same one- and two-tick fade witnesses now cover ties and rests while
the other track either starts a new note or holds its current note.
The portable player writes the first gain at the controlling event and
continues a longer ramp on the note clock even after key-off. The song
fade updates held peer voices. The voice fade writes only to the channel
that owns it. Effect-owned DSP channels remain protected, and neither
continuation path produces an extra key-on.

The original SGB1 writes the first gain about 90,400 SPC clocks after the
first key-on at tempo 96. A second gain write follows about 3,100 clocks
later for the two-tick case. The preceding portable build skipped the
first write and omitted the second at a rest. An intermediate build
restored writes on the controlling track but still missed the first
write on a held peer. Both originals confirm that the peer receives this
write for the song fade and receives none for the voice fade.

Relative times and DSP register pairs are in
`build-sgb-portable/paired-gain-continuation-v{1,2,3,4,5}/`.
The authored cases check ordering, channel isolation, exact key-on masks
and coarse fade duration. Gain magnitudes and sub-tick ramp writes still
differ.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/paired-gain-continuation-v5/ntsc
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-tie-song-held-peer.json --model sgb2 --tracks paired --event tie \
  --fade song --held-peer --tempo 96 --duration 1 --duration 2 --verify-short-gain-onset
```

#### Solo gain while the gate is closed

The solo mixer already publishes the first gain at a rest boundary.
Its live path previously suppressed later DSP writes from song and
voice gain ramps until the next note. A two-tick fade to gain 16 therefore
left the first step `0 / 51` in the DSP throughout the rest.
The one-tick control already published `0 / 6`. The current mixer
publishes the later step on the note clock while the gate stays
closed and keeps the existing protection for effect-owned channels.

All sixteen one- and two-tick tie and rest cases pass on the
`solo-gain-continuation-v2` NTSC images. The preceding build fails
the four two-tick rest cases. The traces and original comparisons
are in `build-sgb-portable/solo-gain-continuation-v{1,2}/`.
These checks qualify when the gain is written. They still show
differences in the gain curve.

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/solo-gain-continuation-v2/ntsc
python3 scripts/probe_sgb_pan_clock.py "$trace" "$suite" \
  sgb2-solo-voice-rest.json --model sgb2 --tracks solo --event rest \
  --fade voice --tempo 96 --duration 1 --duration 2 --verify-short-gain-onset
```

### Startup and unclassified score commands

#### Tempo zero and host commands

An authored score plays a prefix note, sets tempo with `E7 00` or
starts a four-tick `E8` fade to zero, then starts the owning note.
Both operations suppress the third note in all eight freeze runs
across the original SGB1 and SGB2 programs and both track layouts.
`E7 00` followed immediately by `E7 60` plays all three
notes. The previous portable player rejected the whole score at
validation because it treated zero as invalid.

The replacement treats zero as a valid tempo and keeps assignment
presence separate from its value in the multitrack queue. Neither
original program produces a new key-on after the Game Boy sends STOP
and selects the same frozen score. The replacement continues servicing
audio commands while the note clock is stopped and plays the first
two notes again after selection. A bounded SGB1 APU-port trace
shows the steady control writing `01, 80, 01` to `$2140` after
the three guest packets. The frozen control writes `01, 80, 80`.
The guest's restart request arrives at the SNES, but the second
`01` is absent from the observed APU writes. The frozen case also
lacks the APU port-zero response seen during the steady control
between STOP and restart. These results leave the cause of the
stalled original exchange open. The replacement provides recovery
from the frozen score, which remains a compatibility difference.

The GBB SPC700 observer needed the six-clock direct-page `AND`
instruction to run the multitrack cases. Its CPU regression exercises
page selection, write timing and flags. [SPC700 bus timing, table 7a](https://www.crazysmart.net.au/kindred/files/spc700_inst_op.pdf#page=2).

```sh
trace=build-sgb-portable/gbb-current-native/gameboy_snes_65c816_apu_trace
suite=build-sgb-portable/tempo-freeze-v2/ntsc
python3 scripts/probe_sgb_tempo_freeze.py "$trace" "$suite" \
  sgb2-tempo-freeze.json --model sgb2 --tracks paired --case set-zero
python3 scripts/probe_sgb_tempo_freeze.py "$trace" /path/to/local/reference-images \
  original-sgb2-tempo-freeze.json --model sgb2 --tracks paired --case set-zero --original
python3 scripts/check_sgb_portable_tempo_freeze.py /path/to/bsnes_libretro.so \
  "$suite" sgb2 tempo-freeze-pcm.json --tracks paired --case set-zero
```

The Libretro checker measures sustained audio, the silent interval after
STOP and the new interval after reselect. The GBB DSP trace distinguishes
the affected pitches and simultaneous key-on masks, which the PCM
durations alone cannot identify. Reports are in `tempo-freeze-v2/`,
including `original-port-check/` and the authored cartridge hashes.

The latest SGB2 startup change initializes the full word read for the
default border theme index at `$7E:05FE`. The loader already masked off
the upper byte before indexing, so the previous uninitialized read at
`$7E:05FF` did not select the wrong colors. Mesen 2.1.1 reports the read
on the preceding build and no longer reports it on the new build.
Both same-input SGB2 profiles pass reset and live-effect replay. The
PAL replay takes longer than the default 120-second runner limit under
concurrent load, so its successful rerun uses `--timeout 240`. The
final witness fields and assertions are identical.

An authored score inserts the late N-SPC commands `FB 00 FF`, `FC`, or
`FD` followed by a note and `FE` between two test notes. The control
plays three expected pitches in both original board traces. Each modified
score reaches the same instruction bound after only the first key-on.
These observations do not distinguish a local mute, a track exit or another
effect on subsequent notes. The portable parser retains its existing
bounds. Generic N-SPC command definitions alone do not establish which
late commands the SGB driver accepts. [N-SPC voice commands](https://sneslab.net/wiki/N-SPC_Engine#Voice_Command_Format).

A paired follow-up inserts each sequence on voice 2 and leaves voice 3
running an ordinary track. The control plays both tracks, a subsequent
pattern, and a second separately requested score. The original SGB1
program produces only the initial paired key-on in all three modified
cases through the 11.5-million-instruction bound. GBB previously stopped
this probe at the missing `ROR dp+X` opcode. Its five-clock implementation
now wraps the index within the selected direct page, idles between
operand fetch and data read, and writes the result in cycle five. The
half-clock contract checks each bus access. The first GBB follow-up on
the original SGB2 program stopped at the unsupported `EOR A,!abs+Y`
instruction. This instruction now uses the 16-bit indexed address and
reads the operand in cycle five. Its contract checks a page crossing and
the preserved carry. The SGB2 `FC` probe then reaches the instruction
bound and reports the initial paired key-on only, agreeing with Mesen.
[SPC700 instruction set](https://snes.nesdev.org/wiki/SPC-700_instruction_set) ·
[Indexed ROR bus test corpus](https://github.com/SingleStepTests/spc700/blob/main/v1/7b.json) ·
[Indexed EOR bus test corpus](https://github.com/SingleStepTests/spc700/blob/main/v1/56.json).

Mesen 2.1.1 runs the same four cartridges through field 840 with both
privately supplied original programs. After their startup notes, both
controls produce eight key-ons including the second requested score.
Each of the six modified runs in the first sample produces only the initial
paired key-on. A later cold launch of the SGB1 `FC` fixture under Mesen's
default random power-on RAM produced six key-ons, including two notes
from the later score request. The late-command outcome therefore varies
across cold launches in that configuration. With the SNES and Game Boy
power-on RAM set to all zeroes, both controls play eight key-ons and
all six modified cases again play the initial pair only. These probes
leave undefined late commands outside the portable score parser.
[Mesen 2.1.1 RAM initialization setting](https://github.com/SourMesen/Mesen2/blob/2.1.1/UI/Config/SnesConfig.cs).

| Owned test cartridge | SHA-256 |
| --- | --- |
| Control | `6366613bd3e5f53dd52a996e5e08bcf3915b33782a0878daedf345b7dc00ae3e` |
| `FB 00 FF` | `880fb7bb1bf4fd985fd542512cb9f27e45a905e26ca4f6f83546b49ee1486343` |
| `FC` | `cbbd46ddd367f88c152a2ce4a16ef0cee53f24b01f8ad7ea9d9ad253b44d7a50` |
| `FD 9C FE` | `d5694ba4469330f6c3edf05f03af7bf772b86a6f4105595fcd0a197dbcd1308b` |

The checker builds these cartridges, runs both board profiles with
caller-supplied program and boot images, and removes its isolated emulator
directory afterward. The output report retains the sound observations.

```sh
python3 scripts/check_sgb_late_voice_mesen.py /path/to/Mesen /path/to/local/firmware \
  build-sgb-portable/late-voice-mesen-reproduction
```

Four native contracts pass for the SGB host, SPC700, APU scheduler and
replacement IPL. The SPC700 and APU scheduler contracts also pass in
the ASan/UBSan build with leak detection disabled. The original traces
are summarized in `build-sgb-portable/late-score-opcodes-peer-observation.jsonl`
and `late-score-opcodes-peer-after-ror.jsonl`.

The viewport can omit Game Boy frames between presentation updates while it
finishes a complete transfer and reacquires row zero. The bounded GBB host can
exercise CPU, audio, ICD and DMA behavior independently of external SNES cores.
Its visual adapter uses the GBB scene and has no SNES video renderer.
[Legacy command behavior](https://eldred.fr/pandocs/SGB_Command_Prototype.html).

An active-display recovery trial retried a viewport row when the write head
changed during DMA setup. The original `attraction-chime-v1` images show
142/179 and 154/179 coherent updates respectively in bsnes v115 at a
250-frame settle and 107/179 and 118/179 in Mesen. The trial shows
139/179 and 153/179 in bsnes and 127/179 and 124/179 in Mesen. All counters
are coherent. The firmware retains the existing recovery path. The sampled
trial does not establish a timing change that benefits both cores.

A bounded Mesen trace of `enhanced-default-border-v1` shows that, after a
full viewport DMA, the write head can advance when recovery is setting up
its oldest retained row. On SGB1 in sampled field 249, row 6 was still
wanted when `$6000` advanced from `4B` to `50` during setup. The capture
then waited for the next frame. The trace shows firmware-observed register
values and does not establish the write head's physical phase within a row.
A separate build allowed a row only when the current write bank differed
from the wanted bank, with the existing check after DMA. With the same
all-row witness it gave 142/154 complete updates in bsnes and 101/101 in
Mesen, versus 139/154 and 99/105 for the unmodified images. The experiment
is retained as a trace and manifest only. The firmware keeps the existing
guards pending a change that improves throughput across both emulators.
[ICD2 status and readout](https://gbdev.gg8.se/wiki/articles/ICD2#Registers).

A separate channel-5 trial preconfigured the ICD DMA transfer mode and
WRAM port at reset. Each transfer still set its source, length and
destination. In bsnes v115, the six all-row samples below each contain
180 coherent frames. The source change is retained as a patch under
`build-sgb-portable/row-dedicated-channel-trial/`. The firmware keeps the
shared channel because the effect varies with phase.

| Settle fields | SGB1 shared / dedicated | SGB2 shared / dedicated |
| ---: | ---: | ---: |
| 150 | 140 / 147 | 148 / 152 |
| 250 | 139 / 137 | 156 / 154 |
| 650 | 144 / 146 | 148 / 152 |

Mesen 2.1.1 boots the unmodified controller-mapping images and passes the
startup, viewport, A-button and release checkpoints on both models. It
presents 97 complete updates out of 179 on each with all 18 rows agreeing.

In the exact NTSC `drawing-visibility-v1` images, ares v147 passes
cold boot, full viewport pixels and all eight button press/release
checks on both boards. Libretro shard 2/32 passes 9 of 9 selected
checks. The attempted unsharded run was interrupted before producing
a complete result.

Private bsnes smoke tests with the `sample-order-v2` images cover
Kirby's Dream Land 2, Wario Land II and Donkey Kong v1.1 on both boards.
The controlled sequence settles for 850 frames, presses Start for
four frames, releases for 80, presses A for four and advances 130.
Every final sample has audible PCM and the top and bottom border rows
match the original program in all 18,288 compared pixels. The viewport
differs with animation phase. Donkey Kong reaches file select on the
replacement while the original is still at its title screen after the
same time-based input. These runs establish basic operation and border
agreement. Waveform and frame-timing comparisons require checkpoints
aligned to each title's events.

A smoke sample with the `solo-gain-qualified` development images and
stock bsnes v115 covers Kirby's Dream Land 2, Donkey Kong v1.1,
Street Fighter II and Harvest Moon GB on both boards. The input sequence
settles for 850 fields, holds Start for four, releases for 80, holds A for
four, advances 130, holds Right for 20 and releases for 45. All eight
replacement runs present a changing viewport and audible output after
the final release. Final PCM peaks range from 8,287 to 16,531. The report
also records runs with the original programs. These field-based samples
capture different animation phases, and only one of the 56 corresponding
border-region hashes agrees. They establish startup and audibility for
those cartridges. Border, input-event and waveform equivalence need
separate checkpoints. The report retains hashes and scalar observations
in `build-sgb-portable/solo-gain-qualified-title-smoke.json`.

The exact `paint-sixteen-v1` images repeat the same input sequence on
these four cartridges. Both boards pass with the all-open bsnes core
in NTSC and PAL and with stock bsnes in NTSC. Each of the 24 runs has
at least two distinct sampled viewport images and audible PCM after
the final release. Final peaks range from 6,285 to 17,915. The bounded
smoke records hashes, sample counts and peaks in
`build-sgb-portable/paint-sixteen-v1-commercial-smoke.json`.
The later `pan-score-clock-v2` builds pass the same 24 runs with
isolated cartridge copies. Each test presents a changing viewport
and audible PCM after the final release. Peak magnitudes range from
6,634 to 17,936. Reports with the cartridge, firmware and core hashes
are in `build-sgb-portable/pan-score-clock-v2/commercial/`.
These runs establish startup and audibility for the sampled titles
and operating modes. Full playthroughs and synchronized video and
waveform comparisons remain open.

The `2c2b6c9` archives pass the same smoke sequence with four more
caller-owned cartridges on both boards in NTSC and PAL. The sample
covers Bomberman GB, Kirby's Block Ball, Donkey Kong Land III (revision
1.1) and Pokémon Red. All 16 runs present changing viewport pixels
and audible PCM through the final release. The reports retain only the
cartridge, program and core hashes, field counts and audio peaks under
`due-filter/commercial/` beside the archive evidence.

The bounded smoke check can be repeated with a locally supplied cartridge.
It verifies the firmware hash from the suite, runs from a temporary
cartridge copy, and records the input sequence, viewport hashes and PCM
peaks. The report identifies the cartridge by hash and stores no ROM,
save, screenshot or PCM data.

The `f8f2d14` exports also pass that startup and input sequence on
both boards and in both regions with caller-owned Tetris Attack
(US revision 1.0) and Mario's Picross (US/Europe). All eight runs
record four to six distinct viewports and audible output through
the final release. The cartridge SHA-256 values are
`b8765e752153310f835e10d6ceaee80b0e0913cdadf832b9516af8bf974e9666`
and `0d479d68a4ac800ab9fde8b3db016af718c13a979163b3eb34b00af96550cd3e`,
respectively. The scalar reports are in
`cooperative-promotion-v2/full-cache-prefetch-trial/cartridge-smoke/`.

A Wario Land II NTSC/PAL smoke check on the 30-region images reports
several changing viewport hashes and audible output through the 130-field
interval after A. Its final two intervals are quiet on all four profiles.
The immediately preceding images produce the same seven viewport hashes,
PCM frame counts and peaks on each profile. The strict final-interval
check still reports a failure. The comparison establishes that this
sequence's quiet tail precedes the sample catalog change. A phase-aligned
playthrough is still needed to classify the silence. The reports are in
`build-sgb-portable/sparse-catalog-v1/commercial/wario-*.json`.

On `655a940`, the same initial input sequence still ends with two quiet
windows on both boards in both regions. A longer run retains the initial
sequence and appends A for four fields, 90 idle fields, Start for four,
90 idle, A for four, Right for 180, and 90 idle. Every profile presents
new viewport hashes and audible output again, with later peak magnitudes
from 6,592 to 8,202. NTSC SGB1 becomes quiet again at the final idle
checkpoint. This establishes that gameplay and audio can continue from
the previously quiet interval. Gameplay phase and exact mix still need
independent comparison. The scalar reports are in
`cooperative-promotion-v2/fallback-transfer-loop-trial/wario-*.json`.

The `1db40fb0` archives pass the bounded smoke sequence in all-open
bsnes v115 with caller-owned Donkey Kong v1.1, Kirby's Dream Land 2
and Mario's Picross. All 12 runs cover both boards and regions and
observe four to seven distinct viewports and audible output through
the final release. Final PCM peaks range from 9,330 to 18,960. The
reports contain only input hashes and measured scalars and are under
`cooperative-promotion-v2/late-tie-ram-map-v1/commercial-smoke/`.
These runs establish startup, progression and audible output for the
sampled sequences. Event-aligned comparisons and full playthroughs
remain open.

On `9a360b63`, the same three cartridges pass all 12 smoke runs
across both boards and regions. Each run produces four to seven
distinct viewports and ends with a PCM peak between 9,146 and 19,055.
The scalar observations are under
`build-sgb-portable/cartridge-null-nmi-v1/title-smoke/`.

```sh
python3 scripts/check_sgb_portable_title_smoke.py /path/to/bsnes_libretro.so \
  build-sgb-portable/paired-gain-continuation-v5/ntsc sgb2 \
  /path/to/owned/cartridge.gb title-smoke.json
```

A local smoke sample used `patterned-borders-v1` with Street Fighter II,
Harvest Moon GB, Game & Watch Gallery, Pokémon Blue and Super Mario Land on
both boards. The first four titles show changing multicolor game pictures
and audible PCM through the Start and A sequence. The fixed host-frame
checkpoints do not establish pixel or waveform agreement with the originals.
In Super Mario Land the replacement is still in the title-screen demo when
the first Start is pressed. It returns to the title screen and stays quiet.
A second Start after the demo reaches the title screen starts gameplay and
the music returns. On SGB1 the recovered gameplay window has PCM peak 17,711.
This cartridge has no SGB enhancement header. The original applies its own
built-in frame and palette while that replacement build opens with its
grayscale viewport. The later monochrome frame change uses original artwork.
Retail automatic palette matching remains open.

### SGB2 link connector

The link connector is attached to the Game Boy CPU on SGB2. The SNES
firmware does not relay its serial bytes. GBB's bounded ICD source can
connect the existing local serial cable to an SGB2 and a peer. SGB1 has
no connector, and its internal-clock transfers still read a disconnected
line. [Nintendo board diagram](https://files.nekoblog.org/uploads/pdf/39999184-GameBoy-Programming-Manual.pdf#page=125).

The authored cartridge in `gameboy_sgb_host_contract` sends `A6` after
the ICD releases reset, receives `39` from the external-clock peer on SGB2
and raises the Game Boy serial interrupt. SGB1 receives `FF` and leaves the
peer idle. The contract repeats after an ICD reset. This qualifies the
local cable through the GBB ICD source.

A second witness links two executing Game Boy cartridges. Each enters
HALT and waits for its own serial interrupt. The first checkpoint finds
both transfers still active and advancing the same number of bits.
Neither handler has run. The second checkpoint finds both cartridge
handlers completed and each peer's received byte stored in WRAM.
The witness gives the clock to each console in turn and repeats both
directions after resetting both endpoints.

A separate GBB contract restores two connected Game Boy guests after
three serial edges and 127 CPU clocks into the next bit. Either guest
can supply the clock. In both directions the replay completes the same
bytes and requests both serial interrupts on the eighth edge. It then
restores a byte with one endpoint armed and tests a competing clock
request from the other endpoint. Previously the local cable kept its
clock owner outside the guest states and granted the second request
after a restore to a fresh pair. It now determines ownership from the
peer's live serial registers. No save-state format change was needed.

The bounded `SgbHost` also accepts a local cable peer on SGB2. Whole-host
restore moves the cable endpoint to the restored guest. A cold reset
aborts a partial byte and keeps the cable attached. The test restores
matching snapshots of the SNES host and its Game Boy peer mid-byte
with each board supplying the clock in turn, then compares both final
states including the guest interrupt results and unread SNES audio.
These checks use the GBB core API. The desktop firmware adapter has
no link controls. MesenCE 2.2.1 exposes local link for standalone GB/GBC
and excludes the SNES-hosted Game Boy from that path. The link port
needs support in the host emulator. An external SGB2 link session and
a physical SGB2 cable test remain unverified.
[MesenCE 2.2.1 Game Boy link setup](https://github.com/nesdev-org/MesenCE/blob/2.2.1/Core/Gameboy/Gameboy.cpp#L496).

The exact NTSC and PAL exports also run this exchange in GBB.
Both programs consume the six real bootstrap header packets before
an A press starts the guest cartridge's exchange. SGB1's serial IRQ
handler reads `FF` and the unconnected peer stays waiting. SGB2's
handler reads `39`, the peer's handler reads `A6`, and both complete
once with either side supplying the clock. All four SGB2 runs save
both systems after three bits, then restore and reproduce both final
snapshots byte for byte. The DMG peer runs its input and peripherals
with its audio presentation disabled. The test samples the real
program and boot exports but uses a synthetic cartridge and GBB's
local cable. The logs are in `build-sgb-portable/portable-link-v1/`.

The newer PAL witness initially missed its mid-byte checkpoint on both
`b946fb8` and `af81753`. By the next SNES instruction boundary, both
ports had shifted all eight bits and both IRQ handlers had stored the
completion byte. A complete SNES viewport DMA can cover more time
than an entire serial byte. The export witness now disables the guest LCD
during guest VBlank before arming the exchange. This keeps the original
three-bit replay check independent of an overlapping SNES viewport DMA.
The host test still requires both transferred bytes, both interrupts and
byte-exact replay of both snapshots. It passes for SGB1 and both SGB2 clock
directions in each region on `af81753`. Results are in
`build-sgb-portable/spc-handoff-phases-v1/functional/serial/`.

A separate `--portable-link-live-dma` case keeps the LCD on and arms
the exchange shortly before SNES VBlank. It snapshots both machines
after the viewport's `MDMAEN` write, with one bit shifted when SGB2
owns the clock or two when the DMG owns it. The next host step services
the queued transfer and completes the byte on both ports. On exact
`62a4775` images the step takes 47,522 master clocks in NTSC and 23,778
in PAL. Both IRQ handlers receive `39` and `A6`, respectively. Restoring
the paired snapshot reproduces both final states byte for byte in all
four clock-owner and region combinations. The same observations pass
with ASan and UBSan using `halt_on_error=1` and leak detection disabled.
The logs are in `cooperative-promotion-v2/fallback-retained-cache-trial/`
under `build-sgb-portable/`, in `link-cmake-portable-link-live-dma-*.log`
and `link-live-dma-sanitized-*.log`.

Both serial clock owners also pass the live-DMA replay in both regions
on `80c9685b` with the same ASan and UBSan settings. The results are in
`cooperative-promotion-v2/icon-retention-v1/native-link-live-dma-sanitized-*.log`.

The exact `6d80f8f3` images repeat both GBB link witnesses. SGB1 reads
`FF` from its disconnected line in both regions. SGB2 reads `39`, and
the peer reads `A6`, with either clock owner. Restoring after three
bits and restoring a live viewport DMA checkpoint each reproduce the
completed exchange. The new native results are in
`cooperative-promotion-v2/repeat-history-v1/link-{ntsc,pal}.log`.

The `9a360b63` images pass both link witnesses on both regions with
the current native host. SGB2 reproduces the same completion bytes and
byte-exact paired restore with each clock owner. The live DMA takes
47,522 master clocks in NTSC and 23,818 in PAL. The four reports are
`native-portable-link*.log` under
`build-sgb-portable/cartridge-null-nmi-v1/`.

With `06f340ae` and `c2d8a039`, the old live-DMA witness queues the
47,482-clock NTSC transfer before the first serial edge. PAL already
reaches a partial byte. Arming the authored cartridge one scanline
earlier restores the intended overlap in both regions. The test keeps
the same partial-byte, DMA completion, IRQ and exact replay assertions.
NTSC saves after one and two edges with the guest and peer supplying the
clock respectively. PAL saves after two and three edges and completes
in a 23,778-clock DMA step. The two firmware versions produce the same
observations with the revised witness. This change only affects the
test input schedule. Reports are in `extended-history-v1/`.

```sh
ctest --test-dir build --output-on-failure -R '^gameboy_(sgb_host|serial_link)_contract$'
cmake --build build --target gameboy_sgb_host_tests
for region in ntsc pal; do
  suite="build-sgb-portable/pixel-pair-packing-v1/checked/$region"
  (cd "$suite" && sha256sum -c SHA256SUMS)
  build/gameboy_sgb_host_tests --portable-link "$suite"
done
# Use the exact retained-cache images for the DMA overlap witness.
for region in ntsc pal; do
  suite="build-sgb-portable/cooperative-promotion-v2/fallback-retained-cache-trial/suite-$region"
  build/gameboy_sgb_host_tests --portable-link-live-dma "$suite"
done
```
