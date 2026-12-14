#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the caller-supplied decimal palette mapping format."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_sgb_portable import read_palette_passwords


class PalettePasswordTests(unittest.TestCase):
    def parse(self, contents):
        with TemporaryDirectory() as name:
            path = Path(name) / 'palettes.txt'
            path.write_text(contents, encoding='utf-8')
            return read_palette_passwords(path)

    def test_orders_bcd_keys_and_preserves_rgb555_values(self):
        red = '0000-0000-0001 001f-03e0-7c00-7fff'
        blue = '9999-9999-9999 7c00-001f-03e0-0000'
        converted = self.parse(f'{blue}\n# comment\n{red} # comment\n')
        self.assertEqual(converted, self.parse(f'{red}\n{blue}\n'))
        self.assertEqual(converted.hex(), '0000000001001f00e003007cff7f999999999999007c1f00e0030000')

    def test_rejects_malformed_and_duplicate_mappings(self):
        code = '0000-0000-0000'
        rgb = '0000-0000-0000-0000'
        for contents in ('', f'{code} {rgb}\n{code} {rgb}', f'000000000000 {rgb}',
                         f'000A-0000-0000 {rgb}', f'{code} 8000-0000-0000-0000',
                         f'{code} {rgb} extra'):
            with self.subTest(contents=contents), self.assertRaises(ValueError):
                self.parse(contents)

    def test_caps_the_table(self):
        lines = [f'{n:04}-0000-0000 0000-0000-0000-0000\n' for n in range(257)]
        self.assertEqual(len(self.parse(''.join(lines[:-1]))), 256 * 14)
        with self.assertRaisesRegex(ValueError, '1–256'):
            self.parse(''.join(lines))


if __name__ == '__main__':
    unittest.main()
