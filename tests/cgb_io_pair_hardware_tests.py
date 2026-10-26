# SPDX-License-Identifier: GPL-3.0-or-later
"""Structural/protocol contracts, never emulator-derived physical expectations."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import cgb_io_pair_hardware as probe


class IOPairHardware(unittest.TestCase):
    def test_all_sixteen_headers_sections_and_fixed_write_pairs(self):
        cases = probe.cases()
        identities = json.loads((Path(__file__).parent / 'fixtures' /
                                 'cgb-io-pair-hardware-v2.json').read_text())
        self.assertFalse(identities['physical_results_collected'])
        self.assertEqual(len(identities['roms']), len(cases))
        self.assertEqual(len(cases), 16)
        self.assertEqual(len({c['name'] for c in cases}), 16)
        for case in cases:
            with self.subTest(case=case['name']):
                image = probe.image(case)
                pinned = identities['roms'][cases.index(case)]
                self.assertEqual((pinned['name'], pinned['id'], pinned['filename']),
                                 (case['name'], case['id'], case['name'] + '.gbc'))
                self.assertEqual(hashlib.sha256(image).hexdigest(), pinned['sha256'])
                self.assertTrue(all(probe.validate_rom(image, case).values()))
                self.assertEqual(len(image), 32768)
                self.assertEqual(image[0x104:0x134], probe.header.LOGO)
                self.assertEqual(image[probe.HALT], 0x76)
                self.assertEqual(image[probe.PAIR - len(probe.sequence(case)):probe.PAIR], probe.sequence(case))
                self.assertEqual(image[0x2000:0x2040], probe.SOURCE)
                for address, part in probe.parts(case).items():
                    self.assertEqual(image[address:address + len(part)], part)
                body = image[probe.PAIR:probe.PAIR + 16]
                if case['method'] == 'push':
                    self.assertEqual(body[0], 0xc5)
                    self.assertEqual(case['sp'], case['target'] + 1)
                elif case['method'] == 'stores':
                    self.assertEqual(body[:8], bytes.fromhex('3e 01 e0 55 3e c0 e0 54'))
                elif case['method'] == 'word':
                    self.assertEqual(body[:3], bytes.fromhex('08 54 ff'))
                    self.assertEqual(case['sp'], 0x01c0)
                else:
                    self.assertEqual(image[0x50:0x50 + len(probe.v1.PRIMARY)], probe.v1.PRIMARY)

    def test_invalid_headers_timing_and_extra_code_are_rejected(self):
        for case in probe.cases():
            original = probe.image(case)
            for address in (0x100, 0x104, 0x143, 0x147, 0x148, 0x14d, 0x14f,
                            0x150, probe.HALT, 0x2000, 0x2280, 0x7000):
                image = bytearray(original)
                image[address] ^= 1
                with self.subTest(case=case['name'], address=hex(address)), self.assertRaises(ValueError):
                    probe.validate_rom(image, case)
            image = bytearray(original)
            image[probe.HALT] = 0
            image = probe.header.checksums(image)
            with self.assertRaises(ValueError):
                probe.validate_rom(image, case)

    def test_complete_manifest_blank_physical_template_and_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'suite'
            manifest = probe.suite(root)
            self.assertEqual(len(manifest['roms']), 16)
            self.assertFalse(manifest['physical_results_collected'])
            template = json.loads((root / 'physical-results-template.json').read_text())
            self.assertEqual(template['cpu_revision'], 'unknown')
            for record, run in zip(manifest['roms'], template['runs']):
                self.assertIsNone(record['physical_expected_values'])
                self.assertTrue(all(v is None for v in run['observed'].values()))
                self.assertIsNone(run['post_raw'])
                self.assertEqual(run['sha256'], hashlib.sha256((root / run['filename']).read_bytes()).hexdigest())
            self.assertEqual(probe.validate_suite(root), manifest)
            bad = copy.deepcopy(manifest)
            bad['roms'][0]['sha256'] = '0' * 64
            (root / 'manifest.json').write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                probe.validate_suite(root)
            (root / 'manifest.json').write_text(json.dumps(manifest))
            bad = copy.deepcopy(manifest)
            bad['roms'][0]['physical_expected_values'] = [255, 0, 145]
            (root / 'manifest.json').write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                probe.validate_suite(root)
            (root / 'manifest.json').write_text(json.dumps(manifest))
            (root / 'SHA256SUMS').write_text('')
            with self.assertRaises(ValueError):
                probe.validate_suite(root)
            (root / 'SHA256SUMS').write_text(''.join(f'{r["sha256"]}  {r["filename"]}\n' for r in manifest['roms']))
            (root / 'extra.gbc').write_bytes(bytes(32768))
            with self.assertRaises(ValueError):
                probe.validate_suite(root)

    def test_display_uses_supported_glyphs_and_preserves_fields(self):
        raw = list(range(12)) + [0x49, 0xa5]
        post = [0, 0x5a, 0x6b]
        for case in probe.cases():
            rows = probe.rows(case, raw, post)
            self.assertEqual(len(rows), 18)
            self.assertTrue(all(len(row) == 20 for row in rows))
            self.assertIn('MEASUREMENT DONE', rows[3])
            self.assertEqual(rows[15][5:13], '00 5A 6B')
            for row in rows:
                self.assertTrue(all(c == ' ' or c in probe.display.base.GLYPHS for c in row), row)
            for index, y, x in probe.display.PLACEMENTS:
                self.assertEqual(rows[y][x:x + 2], f'{raw[index]:02X}')
            renderer = probe.renderer(case)
            self.assertIn(bytes.fromhex('fa c0 90 ea 21 c0 fa d0 90 ea 22 c0'), renderer)
            self.assertNotIn(bytes.fromhex('fa a0 90 ea 21 c0 fa b0 90 ea 22 c0'), renderer)


if __name__ == '__main__':
    unittest.main()
