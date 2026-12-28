<p align="center">
  <img src="go_bigger_boy_logo.png" alt="Go Bigger Boy (GBB)" width="720">
</p>

<p align="center">
  <a href="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/desktop-builds.yml"><img src="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/desktop-builds.yml/badge.svg" alt="Desktop builds"></a>
  <a href="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/hardware-model-matrix.yml"><img src="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/hardware-model-matrix.yml/badge.svg" alt="Hardware model matrix"></a>
  <a href="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/android-build.yml"><img src="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/android-build.yml/badge.svg" alt="Android build"></a>
  <a href="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/web-pages.yml"><img src="https://github.com/DanielSeim/go-bigger-boy/actions/workflows/web-pages.yml/badge.svg" alt="Web build and Pages"></a>
</p>

<p align="center">
  <a href="https://danielseim.github.io/go-bigger-boy/"><strong>Try the latest web build on GitHub Pages</strong></a>
</p>

<p align="center">
  <img src="docs/images/gbb-android-sgb.jpg" alt="Go Bigger Boy on Android showing a homebrew game with a Super Game Boy border and touch controls" width="950">
</p>

A portable C++17 Game Boy and Game Boy Color emulator core with desktop,
Android, and Web frontends. The core is shared across those frontends.

## Current status

Go Bigger Boy is usable for development, testing, and many real Game Boy and
Game Boy Color sessions, but it is not yet a claim of complete commercial-game
compatibility. The pinned release conformance baseline contains **168 cases**
covering CPU/timer/mapper/audio ROMs and framebuffer comparisons; separate
core, frontend and tooling contracts run alongside it. Test totals and skips
depend on build options, available references, devices and network access, so
they are not a permanent pass count. Use the linked CI runs for current
results and the [accuracy report](docs/accuracy.md) for coverage and limits.

The [version file](VERSION) records the checked-in version. The
[Unreleased changelog](CHANGELOG.md#unreleased)
describes subsequent main-branch changes; they are not automatically available
in the latest tagged downloads.

What works well:

- Cartridge loading and basic header parsing
- Initial DMG memory map, including work RAM echo behavior
- Complete legal CPU opcode set, including all 256 CB-prefixed operations
- Interrupt dispatch, EI delay, HALT/STOP states, HALT bug, and machine-cycle bus timing
- Cycle-driven DIV/TIMA/TMA/TAC timer with overflow interrupts and write-edge behavior
- DMG PPU modes, LCD/STAT interrupts, VRAM/OAM arbitration, and RGBA framebuffer
- Background, window, and 8×8/8×16 sprite scanline rendering, including the
  window's internal line counter and variable Mode 3 fetch timing
- Game Boy Color mode with banked VRAM/WRAM, RGB555 palettes, tile attributes,
  CGB sprite priority, VRAM DMA, fast serial, and double-speed CPU switching
- Super Game Boy software detection with a clean-room SGB adapter, bit-level
  JOYP command framing, color palettes, tile attribute mapping, screen-data
  CHR_TRN/PCT_TRN/PAL_TRN/ATTR_TRN transfer latches, a
  deterministic 256×224 SNES border framebuffer, and MASK_EN viewport masking
  (HLE is the default; [experimental desktop firmware playback](docs/sgb-host.md#experimental-desktop-playback)
  adds opt-in combined audio using user-owned images)
- Active-low joypad matrix with keyboard/gamepad input and interrupts
- Cycle-timed OAM DMA with source-bus conflicts and an optional SDL3 desktop frontend
- Four-channel DMG/CGB audio with a cycle-integrated high-pass mixer and 48 kHz
  stereo SDL3 playback
- Optional bundled, original replacement boot firmware for DMG0, DMG, Pocket,
  CGB/CGB0, AGB/AGB0 startup-compatibility profiles, SGB and SGB2; instant
  post-boot startup remains the default. Animated modes use GBB lettering and
  a synthesized chime on monochrome/color models; SGB uses its header bootstrap
  without that intro ([firmware guide](firmware/README.md)).
- ROM-only, MBC1/MBC1M, MBC2, MBC3 (including RTC), and MBC5 banking
- MMM01, MBC7, TAMA5, HuC3 and HuC1 controller interfaces; see
  [tested features and peripheral limitations](docs/cartridge-controllers.md)
- Persistent battery-backed `.sav` memory and MBC3/HuC3/TAMA5 `.rtc` clock state
- Table-driven CPU tests for opcode matrices, timing, flags, PC, stack, and memory effects
- Headless command-line runner
- Headless Mooneye/serial conformance test runner
- SDL desktop local link sessions with two synchronized emulator cores; local
  and TCP link paths are covered by automated protocol and fault tests, and
  manual two-instance Pokémon trades and battles have completed successfully
- Emscripten/WebAssembly browser frontend with IndexedDB cartridge saves
- Android native library/settings dashboard with SDL3 gameplay and multitouch controls
- Shared desktop/Android ROM catalog with fingerprint-deduplicated history and metadata
- Shareable desktop `settings.ini` with palette, keyboard, and gamepad mappings
- Game Boy Printer serial protocol with automatic desktop image export
- Game Boy Camera cartridge support with live SDL3 webcam input on desktop
- MBC5 rumble output through compatible SDL3 gamepads on desktop
- Versioned, ROM-validated save states with configurable save/load, fast-forward,
  and rewind controls
- Desktop error logs, optional link traces, CPU/PPU/APU traces, model-matrix diagnostics,
  and deterministic SGB trace capture/replay ([details](docs/sgb-traces.md))
- Contract and conformance tests that run without proprietary ROMs in the repository

Known limitations:

- Compatibility is still incomplete, especially for untested commercial games
  and revision-specific hardware edge cases.
- The default Super Game Boy implementation is a deterministic clean-room
  HLE adapter, not a full SNES emulator. Bundled replacement SGB/SGB2 boots
  replace the Game Boy-side bootstrap. An original SPC IPL is also bundled
  for firmware playback; the SNES program ROM remains caller-owned.
  The opt-in desktop firmware host adds experimental SNES audio, but full SNES graphics/menu
  rendering and unresolved boot/fade/handshake accuracy remain limitations.
  The separately built [portable SGB1 and SGB2 program images](docs/sgb-portable-firmware.md)
  run in compatible SNES emulators and have their own compatibility coverage.
- Firmware playback and voxel performance are not universal 60 FPS guarantees.
  The latest clocked-ICD host benchmark failed the existing headroom gate;
  historical device results do not qualify that newer path. See the
  [current SGB measurement](docs/sgb-boot-validation.md#playback-baseline-evidence).
- Web link sessions are not exposed yet. Desktop local/TCP link sessions work,
  but Pokémon can spend a long time in some trade or battle transition states;
  improving that wait-state/audio behavior is still planned.
- The optional hardware-model matrix and AGE/SameSuite research suites expose
  additional reviewed or exploratory results outside the release gate. One
  GBMicrotest DMG case remains a documented upstream expectation mismatch.
- ROMs are not bundled. Only use cartridge dumps and save data you are legally
  entitled to use.

DMG games can use the automatic Game Boy Color compatibility palettes selected
from their cartridge headers.

## Frontends

The shared core runs in the SDL3 desktop frontend, a browser frontend, and a
native Android app with multitouch controls. The portrait view below shows the
Android gameplay layout.

<p align="center">
  <img src="docs/images/gbb-android-portrait.jpg" alt="Go Bigger Boy Android gameplay with portrait touch controls" width="360">
</p>

## Hardware and peripherals

Beyond standard cartridges, GBB supports Game Boy Camera and Printer devices,
rumble, local and TCP link sessions, and a clean-room Super Game Boy adapter.
Platform-specific support and limitations are described above and in the
[platform guide](docs/platforms.md).

The independent [SGB1 and SGB2 firmware](docs/sgb-portable-firmware.md#build-and-load)
builds as standalone NTSC and PAL images for compatible SNES emulators.
Each regional archive includes the SNES programs, Game Boy boot images
and SPC700 IPL. The guide links to the builds and explains how to load
them in bsnes, Mesen and ares.

## Experimental presentation

Voxel diorama is an optional scene-based rendering mode alongside the regular
2D presentation. The desktop capture below shows it running a hardware test
ROM with the FPS overlay enabled; the counter is a single capture, not a
performance guarantee across devices or games.

<p align="center">
  <img src="docs/images/gbb-voxel-renderer.png" alt="Go Bigger Boy desktop voxel diorama rendering a hardware test ROM with an FPS overlay" width="720">
</p>

## Nintendo and third-party intellectual property

Go Bigger Boy is an independent, non-Nintendo project. It is not affiliated
with, endorsed by, sponsored by, or licensed by Nintendo. Nintendo, Game Boy,
Game Boy Color, Super Game Boy, Pokémon, and related names, logos, systems,
games, characters, and other content are trademarks and/or copyrighted works
of Nintendo or their respective owners. See [Nintendo's trademark
information](https://www.nintendo.com/en-gb/Legal-information/Nintendo-s-Intellectual-Property-Enforcement-Program/IP-Enforcement-and-Legal-Frequently-Asked-Questions/What-are-Trademarks-/What-are-Trademarks-732161.html).

The emulator is developed as an independent clean-room implementation. No
Nintendo source code, proprietary SDK code, proprietary boot ROM, game ROM,
artwork, audio, font, or other Nintendo-owned asset was copied into or
distributed with this repository. Emulator behavior is implemented from
publicly available technical research, independent testing, and independently
written code and tests. The repository's diagnostic and replacement boot
firmware is original project code and is not Nintendo boot firmware.

Users supply their own legally obtained cartridge ROMs and save data.
Experimental desktop SGB firmware playback accepts the project's portable
SNES program images or user-provided firmware. GBB bundles its own SPC IPL
and both SGB bootstraps and accepts external overrides. No Nintendo software
or game content is bundled, downloaded, or distributed by this
project. This notice describes the project's provenance and is not a guarantee
of legal status in every jurisdiction; users are responsible for complying
with applicable law.

## License

Unless otherwise noted, Go Bigger Boy source code is licensed under the GNU
General Public License, version 3 or later (`GPL-3.0-or-later`); see
[LICENSE](LICENSE) for the complete terms.

ROMs, save files, and other user-provided game data are not covered by this
project license. Third-party libraries, tools, artwork, and metadata retain
their own licenses; the relevant notices and upstream projects are linked
where they are used.

## Build and development

See [CONTRIBUTING.md](CONTRIBUTING.md) for bug reports, pull requests,
validation expectations, and our use of AI-assisted development tools.

A basic native build and test run is:

```sh
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
```

The detailed [build and testing guide](docs/build-and-testing.md) covers
fuzzing, sanitizers, conformance ROMs, hardware-model matrices, SGB traces,
frontend smoke tests, and diagnostic workflows.

See the [desktop frontend guide](docs/desktop.md) for debugger, movie/TAS,
sprite-editing, and GameShark documentation. The [platform guide](docs/platforms.md)
covers Linux, Android, and Web builds.

## Documentation

- [Documentation index: current guides, validation evidence, and research](docs/README.md)
- [Accuracy and compatibility report](docs/accuracy.md)
- [Build and testing](docs/build-and-testing.md)
- [Original replacement boot firmware and startup options](firmware/README.md)
- [Desktop frontend and tools](docs/desktop.md)
- [Platform guides](docs/platforms.md)
- [Link cable diagnostics](docs/link-cable.md)
- [Link compatibility matrix](docs/link_compatibility.md)
- [SGB traces and replay](docs/sgb-traces.md)
- [SGB audio engine and component states](docs/sgb-audio-engine.md)
- [Bounded SGB firmware host and coordinated states](docs/sgb-host.md)
- [Architecture](docs/architecture.md)
- [Cloud-save synchronization contract](docs/cloud-save-sync.md)
- [Plug-in ABI, manifests, and security](docs/plugin-abi.md)
- [Voxel rendering research](docs/voxel-rendering-research.md)
- [Release checklist](docs/release-checklist.md)

## Automated desktop builds

The `Desktop builds` GitHub Actions workflow builds and tests downloadable
Release artifacts for:

- Windows x64
- Linux x64
- macOS Apple Silicon
- macOS Intel

Open a workflow run's **Artifacts** section to download the archive for your
platform. The Windows and macOS archives include the SDL3 runtime. The Linux
artifact is a self-contained AppImage with SDL3, the desktop launcher, and the
icon. ROM files are never included in CI artifacts.

Pushing a version tag such as `vX.Y.Z` starts platform builds. The release
workflow waits for matching Desktop, Android and Web/Pages runs to succeed,
checks their packaged assets, then creates a GitHub Release with desktop,
Android and web artifacts and the matching `CHANGELOG.md` entry as the release
description. Missing, empty or duplicate entries stop publication. Tagged builds
derive their displayed version from the tag so the startup update comparison
remains accurate. A failed platform build prevents the release.

The [release checklist](docs/release-checklist.md) covers the manual link
session smoke test and platform packaging checks to repeat before publishing.

Windows version-tag builds sign and timestamp both `gbb.exe` and
`gbb-updater.exe` with Certum SimplySign before packaging. Signing uses the
`CERTUM_USERNAME`, `CERTUM_OTP_URI` and `CERTUM_KEY_ID` GitHub Actions secrets;
`CERTUM_KEY_ID` is the certificate's SHA-1 thumbprint. The build verifies both
signatures, the expected signer and their timestamps, and fails if signing or
verification fails. Branch and pull-request builds remain unsigned.

## Layout

The project provides a system-neutral core registry so future systems such as
Game Boy Advance can be added as separate cores. The browser, CLI and SDL
single-player path already consume this boundary; optional GB-specific tools
and linked paths retain explicit adapter access. See the
[multi-core architecture](docs/architecture.md) for the boundary and extension
steps.

The [cloud-save synchronization contract](docs/cloud-save-sync.md) describes
the provider-neutral manifest and conflict policy planned for optional
cross-device saves.

```text
include/gbb/      System-neutral frontend/core, scene, and registry APIs
include/gameboy/  GB/GBC core API
src/              Core implementations and adapters
apps/cli/         Headless development frontend
apps/test_runner/ Conformance ROM runner
apps/web/         Emscripten browser frontend
web/              Browser page shell
tests/            Core unit tests
```
