#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify decimal export with independently authored aliases and overrides."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from build_sgb_portable import ROOT, read_palette_indices, read_palette_passwords
from check_sgb_portable_libretro import Harness, WIDTH, verify_picture
from check_sgb_portable_suite import verify_inventory


FIXTURES = ROOT / 'tests/fixtures/sgb/portable'
PREVIOUS = '0000-0000-0009'
DEFAULT = '7FFF-56B5-294A-0842'

# Seven visible rows of the hexadecimal font, including the decimal subset.
GLYPHS = {
    '0': (56, 68, 76, 84, 100, 68, 56), '1': (16, 48, 16, 16, 16, 16, 56),
    '2': (56, 68, 4, 8, 16, 32, 124), '3': (120, 4, 4, 56, 4, 4, 120),
    '4': (8, 24, 40, 72, 124, 8, 8), '5': (124, 64, 64, 120, 4, 4, 120),
    '6': (56, 64, 64, 120, 68, 68, 56), '7': (124, 4, 8, 16, 32, 32, 32),
    '8': (56, 68, 68, 56, 68, 68, 56), '9': (56, 68, 68, 60, 4, 4, 56),
    'A': (56, 68, 68, 124, 68, 68, 68), 'B': (120, 68, 68, 120, 68, 68, 120),
    'C': (56, 68, 64, 64, 64, 68, 56), 'D': (120, 68, 68, 68, 68, 68, 120),
    'E': (124, 64, 64, 120, 64, 64, 124), 'F': (124, 64, 64, 120, 64, 64, 64),
    '-': (0, 0, 0, 124, 0, 0, 0),
}


def monochrome_glyph(rgb, x, y):
    def white(dx, dy):
        offset = ((y + dy) * WIDTH + x + dx) * 3
        return rgb[offset:offset + 3] == b'\xff\xff\xff'

    return tuple(sum(1 << (7 - dx) for dx in range(8) if white(dx, dy))
                 for dy in range(7))


def verify_panel(rgb, code, rejected, cursor):
    for column, digit in enumerate(code):
        actual = monochrome_glyph(rgb, 56 + 8 * column, 97)
        if actual != GLYPHS[digit]:
            raise ValueError(f'wrong {code} at column {column}: {actual}')
    if rejected is not None and monochrome_glyph(rgb, 80, 81) != GLYPHS['C' if rejected else 'D']:
        raise ValueError('wrong decimal status label')
    if cursor is not None:
        for digit in range(12):
            x = 56 + 8 * (digit + digit // 4)
            offset = (108 * WIDTH + x + 2) * 3
            if (rgb[offset:offset + 3] == b'\xff\xff\xff') != (digit == cursor):
                raise ValueError(f'wrong cursor at digit {digit}')


def exercise(harness, work, model, mode):
    reports = {}

    def action(name, *buttons, code=None, rejected=None, cursor=None):
        def verify(screen):
            if code is not None:
                verify_panel(screen, code, rejected, cursor)
        try:
            harness.exercise(work, model, name, 12, pads=(buttons,), verifier=verify, capture=False)
            harness.exercise(work, model, f'{name}-released', 12, verifier=verify, capture=False)
        except ValueError as error:
            raise ValueError(f'{name}: {error}') from error

    def roundtrip(name, palette, password):
        action(f'{name}-rgb', 'l', code=palette)
        action(f'{name}-decimal', 'r', code='0000-0000-0000', rejected=False)
        action(f'{name}-export', 'x', code=password, rejected=False, cursor=0)
        action(f'{name}-import', 'a')
        action(f'{name}-roundtrip', 'l', code=palette)
        action(f'{name}-close', 'b')
        reports[name] = password

    def unavailable(name, palette):
        action(f'{name}-rgb', 'l', code=palette)
        action(f'{name}-decimal', 'r')
        action(f'{name}-last-digit', 'left')
        action(f'{name}-edit', 'down', code=PREVIOUS)
        action(f'{name}-reject', 'x', code=PREVIOUS, rejected=True, cursor=11)
        action(f'{name}-toggle-rgb', 'r', code=palette)
        action(f'{name}-close', 'b')
        reports[name] = 'entered digits and palette preserved'

    harness.exercise(work, model, 'cold', 150, capture=False,
                     verifier=lambda rgb: verify_picture(rgb, model))
    action('settings', 'l', 'r')
    action('editor', 'y')
    roundtrip('default', DEFAULT, '1234-5678-9012' if mode != 'indices' else '0010-0200-2002')
    action('decrease-red', 'x')
    reduced = '7FFE-56B5-294A-0842'
    if mode == 'overrides':
        unavailable('no-explicit-mapping', reduced)
        return reports
    roundtrip('first-index' if mode == 'indices' else 'shadowed-index',
              reduced, '0020-0200-2002' if mode == 'indices' else '0020-0200-2004')
    # Move the dark shade to 0843, where two more codes wrap into a
    # different first-shade index after the lowest code is shadowed.
    action('last-shade', 'left')
    action('increase-dark-red', 'a')
    roundtrip('first-dark-index' if mode == 'indices' else 'carry-between-shades',
              '7FFE-56B5-294A-0843', '0020-0200-2005' if mode == 'indices' else '0030-0200-2005')
    action('restore-dark-red', 'x')
    action('first-shade', 'right')
    action('decrease-to-shadowed', 'x')
    if mode == 'indices':
        roundtrip('single-index', '7FFD-56B5-294A-0842', '0060-0200-2002')
    else:
        unavailable('all-index-combinations-shadowed', '7FFD-56B5-294A-0842')
    action('decrease-again', 'x')
    unavailable('missing-index', '7FFC-56B5-294A-0842')
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--mode', choices=('combined', 'indices', 'overrides'), default='combined')
    args = parser.parse_args()
    try:
        verify_inventory(args.suite)
        manifest_path = args.suite / 'manifest.json'
        manifest = json.loads(manifest_path.read_text())
        indices, count = read_palette_indices(FIXTURES / 'palette-export-indices.txt')
        overrides = read_palette_passwords(FIXTURES / 'palette-export-overrides.txt')
        expected = {
            'palette_indices': None if args.mode == 'overrides' else
                {'entries': count, 'sha256': hashlib.sha256(indices).hexdigest()},
            'palette_passwords': None if args.mode == 'indices' else
                {'entries': len(overrides) // 14, 'sha256': hashlib.sha256(overrides).hexdigest()},
        }
        if any(manifest.get(key) != value for key, value in expected.items()) or 'custom_palette' in manifest:
            raise ValueError('suite must use the authored fixture tables and the default palette')
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        firmware = (args.suite / f'{args.model}.sfc').resolve()
        cartridge = (args.suite / 'viewport.gb').resolve()
        with TemporaryDirectory(prefix='gbb-sgb-palette-export-') as name:
            work = Path(name)
            harness = Harness(args.core.resolve(), work)
            harness.core.retro_init()
            try:
                harness.load(firmware, cartridge)
                try:
                    cases = exercise(harness, work, int(args.model[-1]), args.mode)
                finally:
                    harness.core.retro_unload_game()
            finally:
                harness.core.retro_deinit()
        report = {'region': manifest['region'], 'model': args.model, 'mode': args.mode, 'cases': cases,
                  'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in (args.core, manifest_path, firmware, cartridge)}}
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f'SGB palette export check failed: {error}\n')


if __name__ == '__main__':
    main()
