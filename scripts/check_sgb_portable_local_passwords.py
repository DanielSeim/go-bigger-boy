#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify exact RGB555 exports from a complete decimal password table."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from build_sgb_portable import read_palette_indices, standard_palette_indices
from check_sgb_portable_libretro import DECIMAL_TEST_PASSWORDS, Harness, verify_passwords
from check_sgb_portable_suite import verify_inventory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('table', type=Path, help='local index table, or "-" for the standalone authored grid')
    parser.add_argument('output', type=Path)
    parser.add_argument('--check-export', action='store_true',
                        help='also round-trip the generated decimal password')
    args = parser.parse_args()
    try:
        verify_inventory(args.suite)
        manifest = json.loads((args.suite / 'manifest.json').read_text())
        if any(key in manifest for key in ('custom_palette', 'palette_passwords')):
            raise ValueError('use a build without custom colors or whole-password overrides')
        if args.table == Path('-'):
            table, count = standard_palette_indices(), 1000
            source = {'source': 'authored-rgb-grid'}
        else:
            table, count = read_palette_indices(args.table)
            source = {}
        digest = hashlib.sha256(table).hexdigest()
        metadata = {'entries': count, 'sha256': digest, **source}
        if count != 1000 or manifest.get('palette_indices') != metadata:
            raise ValueError('complete decimal index table differs from the firmware manifest')
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        firmware = (args.suite / f'{args.model}.sfc').resolve()
        cartridge = (args.suite / 'viewport.gb').resolve()
        with TemporaryDirectory(prefix='gbb-sgb-local-passwords-') as name:
            work = Path(name)
            harness = Harness(args.core.resolve(), work)
            harness.core.retro_init()
            try:
                harness.load(firmware, cartridge)
                try:
                    steps = verify_passwords(harness, work, int(args.model[-1]), table,
                                             check_export=args.check_export)
                finally:
                    harness.core.retro_unload_game()
            finally:
                harness.core.retro_deinit()
        report = {'region': manifest['region'], 'model': args.model, 'local_index_sha256': digest,
                  'passwords_verified': DECIMAL_TEST_PASSWORDS, 'checkpoints': len(steps),
                  'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in (args.core, firmware, cartridge)}}
        if args.check_export:
            report['generated_password_reimports_exact_colors'] = True
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    except (OSError, RuntimeError, ValueError) as error:
        # Show the failing stage without disclosing caller-supplied colors.
        parser.exit(1, f'SGB local password check failed: {str(error).split(": wrong ", 1)[0]}\n')


if __name__ == '__main__':
    main()
