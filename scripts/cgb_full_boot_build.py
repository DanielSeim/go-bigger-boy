#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an isolated observer with the missing 0200..08FF CGB boot mapping.

Only project-owned source is transformed. No firmware is embedded or supplied
at build time. The production core, public API and save format are unchanged.
Requires a native, non-sanitized CMake core build and a C++17 compiler.
"""
import argparse
from pathlib import Path
import subprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core-build', type=Path, required=True)
    p.add_argument('--output-dir', type=Path, required=True)
    p.add_argument('--io-stack', action='store_true', help='fourteen-byte IO-stack observer protocol')
    a = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    library = a.core_build.resolve() / 'libgameboy_core.a'
    if not library.is_file():
        p.error('build gameboy_core first')
    source = (root / 'src/memory_bus.cpp').read_text()
    anchor = 'std::uint8_t MemoryBus::read8(const std::uint16_t address) const noexcept {'
    if source.count(anchor) != 1:
        p.error('memory bus mapping changed; review overlay before rebuilding')
    source = ('#include <cstdint>\nextern std::uint8_t gbb_hardware_boot_overlay(std::uint16_t) noexcept;\n' +
              source.replace(anchor, anchor + '\n    if (boot_rom_enabled_ && address >= 0x200 && address < 0x900)\n        return ::gbb_hardware_boot_overlay(address);'))
    a.output_dir.mkdir(parents=True, exist_ok=True)
    overlay = a.output_dir / 'memory_bus_full_boot.cpp'
    overlay.write_text(source)
    subprocess.run(['c++', '-std=c++17', '-O2', '-DGBB_FULL_BOOT_OVERLAY',
                    *(['-DGBB_IO_STACK_OBSERVER'] if a.io_stack else []),
                    '-I' + str(root / 'include'), '-I' + str(root / 'src'),
                    str(root / 'scripts/gbb_cgb_hardware_boot.cpp'), str(overlay),
                    str(library), '-o', str(a.output_dir / ('gbb_cgb_io_stack_boot' if a.io_stack else 'gbb_cgb_full_boot'))], check=True)


if __name__ == '__main__':
    main()
