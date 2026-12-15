#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify caller-supplied decimal palette mapping and shade tables."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_sgb_portable import read_palette_indices, read_palette_passwords, read_palette_presets
import migrate_sgb_palette_password as migration
from migrate_sgb_palette_password import index_selection, read_passwords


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

    def test_reads_migration_requests_in_order(self):
        with TemporaryDirectory() as name:
            path = Path(name) / 'requested.txt'
            path.write_text('# palettes\n9999-9999-9999 # first\n\n000000000001\n', encoding='utf-8')
            self.assertEqual(read_passwords(path), ['999999999999', '000000000001'])

    def test_index_table_stores_each_shade_separately_and_preserves_undefined_entries(self):
        rows = ['999 7FFF-0000-03E0-7C00', '001 001F-03E0-7C00-7FFF']
        with TemporaryDirectory() as name:
            path = Path(name) / 'indices.txt'
            path.write_text('\n'.join(rows))
            table, count = read_palette_indices(path)
            path.write_text('\n'.join(reversed(rows)))
            self.assertEqual((table, count), read_palette_indices(path))
            self.assertEqual((count, len(table)), (2, 8000))
            self.assertEqual(table[:4], bytes.fromhex('ffff1f00'))
            self.assertEqual(table[2000:2004], bytes.fromhex('ffffe003'))
            self.assertEqual(table[-2:], bytes.fromhex('007c'))

    def test_index_table_and_migration_reject_malformed_or_duplicate_entries(self):
        row = '000 0000-0000-0000-0000'
        with TemporaryDirectory() as name:
            path = Path(name) / 'indices.txt'
            for contents in ('', f'{row}\n{row}', '1000 0000-0000-0000-0000',
                             '000 8000-0000-0000-0000', '000 0000-0000-0000'):
                path.write_text(contents)
                with self.subTest(contents=contents), self.assertRaises(ValueError):
                    read_palette_indices(path)
        self.assertEqual(index_selection('6,990-992,100'), [6, 100, 990, 991, 992])
        self.assertEqual(index_selection('0-999'), list(range(1000)))
        for value in ('1000', '4-3', '1,0-4', '005,5', '12,', ''):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                index_selection(value)

    def test_preset_bank_requires_every_row_and_orders_each_shade(self):
        rows = [f'{704 + index:03} {index:04X}-23A0-7C00-001F' for index in range(32)]
        with TemporaryDirectory() as name:
            path = Path(name) / 'presets.txt'
            path.write_text('\n'.join(reversed(rows)))
            presets = read_palette_presets(path)
            self.assertEqual(len(presets), 256)
            self.assertEqual(presets[:8], bytes.fromhex('0000a023007c1f00'))
            self.assertEqual(presets[-8:], bytes.fromhex('1f00a023007c1f00'))
            path.write_text('\n'.join(rows[1:]))
            with self.assertRaisesRegex(ValueError, 'missing preset index 704'):
                read_palette_presets(path)

    def test_rejects_bad_migration_requests_before_launch(self):
        with TemporaryDirectory() as name:
            path = Path(name) / 'requested.txt'
            cases = [('# empty\n', '1–256'), ('0000-0000-0001\n000000000001\n', 'duplicate'),
                     ('0000-0000-000G\n', 'twelve digits'),
                     (''.join(f'{index:012}\n' for index in range(257)), '1–256')]
            for contents, error in cases:
                with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                    path.write_text(contents, encoding='utf-8')
                    read_passwords(path)

    def test_grouped_index_sweep_shares_prefixes_without_changing_other_shades(self):
        baseline = (0, 0, 0, 0)
        digits = migration.INITIAL

        def display(shown, shade):
            colors = list(baseline)
            colors[shade] = int(shown[3 * shade:3 * shade + 3])
            return colors

        def edit(harness, focus, shown, index, digit, glyphs, *, save_position):
            self.assertEqual(focus, (shown, index))
            updated = shown[:index] + digit + shown[index + 1:]
            return display(updated, index // 3), updated if save_position else None

        def locate(harness, position, shown, index, glyphs, button, travel_times):
            self.assertEqual(position, shown)
            return shown, index

        with patch.object(migration, 'enter_digit', side_effect=edit) as entries:
            with patch.object(migration, 'locate_digit', side_effect=locate):
                result = migration.convert_indices(None, (digits, baseline, {}), [101, 102, 110, 999])
        self.assertEqual(result, ['101 0065-0065-0065-0065', '102 0066-0066-0066-0066',
                                  '110 006E-006E-006E-006E', '999 03E7-03E7-03E7-03E7'])
        self.assertEqual(entries.call_count, 4 * (2 + 3 + 4))

    @unittest.skipUnless(all(shutil.which(tool) for tool in ('ca65', 'ld65', 'rgbasm', 'rgblink')),
                         'requires the portable firmware build tools')
    def test_links_full_mapping_with_custom_palette_on_both_regions(self):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as name:
            directory = Path(name)
            path = directory / 'palettes.txt'
            path.write_text(''.join(f'{index:04}-0000-0000 001F-03E0-7C00-7FFF\n'
                                    for index in range(256)), encoding='utf-8')
            indices = directory / 'indices.txt'
            indices.write_text(''.join(f'{index:03} 001F-03E0-7C00-7FFF\n'
                                       for index in range(1000)), encoding='utf-8')
            for region in ('ntsc', 'pal'):
                with self.subTest(region=region):
                    result = subprocess.run(
                        [sys.executable, '-B', root / 'scripts/build_sgb_portable.py', directory / region,
                         '--region', region, '--firmware-only', '--palette-passwords', path,
                         '--palette-indices', indices, '--palette-presets', indices,
                         '--custom-palette', '001F-03E0-7C00-7FFF'], capture_output=True, text=True, timeout=60)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    for model in ('sgb1', 'sgb2'):
                        self.assertTrue((directory / region / f'{model}.program.rom').is_file())


if __name__ == '__main__':
    unittest.main()
