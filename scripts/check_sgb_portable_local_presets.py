#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify caller-supplied user presets and one automatic title palette."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from build_sgb_portable import read_palette_presets
from check_sgb_portable_libretro import Harness, LEFT, TOP, WIDTH, expected_frame, verify_rgb
from check_sgb_portable_suite import verify_inventory


def colors(table, index):
    return tuple(bytes(round(((word >> shift) & 31) * 255 / 31) for shift in (0, 5, 10))
                 for word in struct.unpack_from('<4H', table, 8 * index))


def check(args, table, work):
    harness = Harness(args.core.resolve(), work)
    firmware = (args.suite / f'{args.model}.sfc').resolve()
    model = int(args.model[-1])
    game = (args.suite / 'viewport.gb').resolve()
    title = (args.suite / 'header-marioland.gb').resolve()
    shades = expected_frame(model)
    offsets = [shades.index(shade, TOP * WIDTH + LEFT) * 3 for shade in range(4)]
    harness.core.retro_init()
    try:
        harness.load(firmware, game)
        try:
            harness.exercise(work, model, 'cold', 150, capture=False)
            harness.exercise(work, model, 'menu', 12, pads=(('l', 'r'),),
                             verifier=lambda _: None, capture=False)
            harness.exercise(work, model, 'release', 12, verifier=lambda _: None, capture=False)
            for index in range(32):
                def verify(screen):
                    observed = b''.join(screen[offset:offset + 3] for offset in offsets)
                    verify_rgb(observed, b''.join(colors(table, index)), f'preset {index + 1}')

                harness.exercise(work, model, 'advance', 12, pads=(('right',),),
                                 verifier=lambda _: None, capture=False)
                harness.exercise(work, model, 'release', 12, verifier=verify, capture=False)
        finally:
            harness.core.retro_unload_game()
        harness.load(firmware, title)
        try:
            predicted = expected_frame(model, command_fixture=True)
            shades = colors(table, 5)       # Super Mario Land uses preset 6.

            def verify_title(screen):
                for y in range(TOP, TOP + 144):
                    offset = y * WIDTH + LEFT
                    expected = b''.join(shades[shade] for shade in predicted[offset:offset + 160])
                    verify_rgb(screen[offset * 3:(offset + 160) * 3], expected, f'title row {y - TOP}')

            harness.exercise(work, model, 'automatic', 150, verifier=verify_title, capture=False)
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()
    return {'model': args.model, 'menu_presets': 32, 'automatic_startup_preset': 6,
            'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in (args.core, firmware, game, title)}}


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
        table = read_palette_presets(args.table)
        digest = hashlib.sha256(table).hexdigest()
        manifest = json.loads((args.suite / 'manifest.json').read_text())
        if manifest.get('palette_presets') != {'entries': 32, 'sha256': digest}:
            raise ValueError('local preset table differs from the firmware manifest')
        with TemporaryDirectory(prefix='gbb-sgb-local-presets-') as name:
            report = check(args, table, Path(name))
        report.update(region=manifest['region'], local_preset_sha256=digest)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f'SGB local preset check failed: {error}\n')


if __name__ == '__main__':
    main()
