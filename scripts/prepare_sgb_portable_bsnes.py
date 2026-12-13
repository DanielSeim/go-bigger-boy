#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install the three portable boot images in a disposable Libretro bsnes checkout."""

import argparse
import hashlib
from pathlib import Path
import re

from check_sgb_portable_suite import verify_inventory


def replace_image(source, symbol, image):
    initializer = rf'(\b{re.escape(symbol)}\[{len(image)}\]\s*=\s*)\{{[^}}]*\}}(?=\s*;)'
    rows = (image[start:start + 16] for start in range(0, len(image), 16))
    contents = '\n'.join('    ' + ', '.join(f'0x{byte:02x}' for byte in row) + ','
                         for row in rows)
    patched, count = re.subn(initializer, lambda match: match[1] + '{\n' + contents + '\n}',
                            source)
    if count != 1:
        raise ValueError(f'expected one {symbol}[{len(image)}] initializer, found {count}')
    return patched


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='disposable Libretro bsnes source tree')
    parser.add_argument('suite', type=Path, help='portable firmware export or full fixture suite')
    args = parser.parse_args()
    verify_inventory(args.suite)
    ipl_path = args.source / 'bsnes/target-libretro/resources.hpp'
    gb_path = args.source / 'bsnes/sfc/coprocessor/icd/boot-roms.cpp'
    ipl_source = ipl_path.read_text()
    gb_source = gb_path.read_text()
    images = {name: (args.suite / name).read_bytes() for name in (
        'spc700.rom', 'sgb1.boot.rom', 'sgb2.boot.rom')}
    if len(images['spc700.rom']) != 64 or images['spc700.rom'][-2:] != b'\xc0\xff':
        raise ValueError('expected a 64-byte SPC700 IPL with reset vector $FFC0')
    ipl_source = replace_image(ipl_source, 'iplrom', images['spc700.rom'])
    gb_source = replace_image(gb_source, 'SGB1BootROM', images['sgb1.boot.rom'])
    gb_source = replace_image(gb_source, 'SGB2BootROM', images['sgb2.boot.rom'])
    ipl_path.write_text(ipl_source)
    gb_path.write_text(gb_source)
    for name, image in images.items():
        print(f'{hashlib.sha256(image).hexdigest()}  {name}')


if __name__ == '__main__':
    main()
