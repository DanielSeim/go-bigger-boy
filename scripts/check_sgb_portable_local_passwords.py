#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify exact RGB555 exports from a complete, caller-supplied password table."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from build_sgb_portable import read_palette_indices
from check_sgb_portable_libretro import Harness, exercise_palette_code
from check_sgb_portable_suite import verify_inventory


PASSWORDS = ('0000-0000-0000', '0012-5670-4999', '9999-9999-9999')


def expected_export(table, password):
    digits = password.replace('-', '')
    indices = [int(digits[start:start + 3]) for start in range(0, 12, 3)]
    words = [struct.unpack_from('<H', table, 2 * (shade * 1000 + index))[0]
             for shade, index in enumerate(indices)]
    return '-'.join(f'{word:04X}' for word in words)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('table', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        verify_inventory(args.suite)
        manifest = json.loads((args.suite / 'manifest.json').read_text())
        if any(key in manifest for key in ('custom_palette', 'palette_passwords')):
            raise ValueError('use a build without custom colors or whole-password overrides')
        table, count = read_palette_indices(args.table)
        digest = hashlib.sha256(table).hexdigest()
        if count != 1000 or manifest.get('palette_indices') != {'entries': count, 'sha256': digest}:
            raise ValueError('complete local index table differs from the firmware manifest')
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        codes = tuple((password, expected_export(table, password)) for password in PASSWORDS)
        firmware = (args.suite / f'{args.model}.sfc').resolve()
        cartridge = (args.suite / 'viewport.gb').resolve()
        with TemporaryDirectory(prefix='gbb-sgb-local-passwords-') as name:
            work = Path(name)
            harness = Harness(args.core.resolve(), work)
            harness.core.retro_init()
            try:
                harness.load(firmware, cartridge)
                try:
                    steps = exercise_palette_code(harness, work, int(args.model[-1]), local_codes=codes)
                finally:
                    harness.core.retro_unload_game()
            finally:
                harness.core.retro_deinit()
        report = {'region': manifest['region'], 'model': args.model, 'local_index_sha256': digest,
                  'passwords_verified': PASSWORDS, 'checkpoints': len(steps),
                  'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in (args.core, firmware, cartridge)}}
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    except (OSError, RuntimeError, ValueError) as error:
        # Show the failing stage without disclosing caller-supplied colors.
        parser.exit(1, f'SGB local password check failed: {str(error).split(": wrong ", 1)[0]}\n')


if __name__ == '__main__':
    main()
