# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned IO-stack ROM validation, measurement preservation and cold-boot display."""
import copy
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_hdma_eligibility_probe as original
import cgb_io_stack_boot_check as boot
import cgb_io_stack_compare as comparison
import cgb_io_stack_hardware as probe
import cgb_io_stack_result as display
import gb_hardware_rom as header

ADAPTER = (Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and
           not sys.argv[1].startswith(('-', 'HardwareSuite')) else None)
filters = argparse.ArgumentParser(add_help=False)
filters.add_argument('--model', choices=('cgb-c', 'cgb-e'))
filters.add_argument('--family', choices=('wram', 'ff55', 'lcdc'))
FILTERS, sys.argv[1:] = filters.parse_known_args(sys.argv[1:])


class HardwareSuite(unittest.TestCase):
    def test_twenty_distinct_controlled_roms(self):
        cases = probe.cases()
        pins = json.loads((ROOT / 'tests/fixtures/cgb-io-stack-hardware-v1.json').read_text())['roms']
        self.assertEqual(len(cases), 20)
        self.assertEqual(len(pins), 20)
        self.assertEqual(len({c['name'] for c in cases}), 20)
        self.assertEqual(len({probe.image(c) for c in cases}), 20)
        for case, pin in zip(cases, pins):
            with self.subTest(case=case['name']):
                rom = probe.image(case)
                self.assertEqual(case['name'], pin['name'])
                self.assertEqual(hashlib.sha256(rom).hexdigest(), pin['sha256'])
                self.assertTrue(all(probe.validate_rom(rom, case).values()))
                self.assertEqual(rom, probe.image(case))
                self.assertIsNone(case['expected_hardware_values'])
                self.assertTrue(all(len(row) <= 20 for row in display.layout(case)))
                self.assertEqual(rom[0x2000:0x2020], bytes([0x5a]) * 32)

    def test_original_epoch_and_primary_irq_capture_preserved(self):
        pins = json.loads((ROOT / 'tests/fixtures/cgb-io-stack-hardware-v1.json').read_text())['roms']
        for case, pin in zip(probe.cases(), pins):
            original_code = original.program(original.stack_write(case['fast'], case['family'] == 'lcdc'))
            start = original_code.index(bytes.fromhex('af e0 04 e0 06'))
            end = case['return_pc'] - 0x150
            new = probe.parts(case)[0x150]
            self.assertEqual(new[start:end], original_code[start:end])
            self.assertEqual(new[start:end].hex(), pin['div_through_halt_hex'])
            self.assertEqual(case['return_pc'], pin['return_pc'])
            self.assertEqual(probe.PRIMARY.hex(), pin['primary_reads_hex'])
            self.assertEqual(new[4:7], bytes.fromhex('c3 00 26'))
            self.assertEqual(new[:4], bytes.fromhex('f3 31 fe ff'))
            self.assertEqual(new[end - 1], 0x76)
            if case['irq']:
                self.assertEqual(probe.parts(case)[0x50][:len(probe.PRIMARY)], probe.PRIMARY)
                expected = bytes.fromhex('f0 55 22 fa 00 90 22 f0 40 22')
                self.assertEqual(probe.PRIMARY, expected)
            else:
                offset = end + (8 if case['software'] else 0)
                self.assertEqual(new[offset:offset + len(probe.PRIMARY)], probe.PRIMARY)

    def test_fail_closed_all_headers_code_assets_and_unused_bytes(self):
        for case in probe.cases():
            image = probe.image(case)
            locations = (0x100, 0x104, 0x133, 0x134, 0x143, 0x147, 0x148, 0x149, 0x14d,
                         0x150, case['return_pc'] - 1, 0x50, 0x2000, probe.STARTUP,
                         probe.CAPTURE, display.MARKER, 0x3000, 0x4000, 0x4400, 0x7000)
            for pos in locations:
                with self.subTest(case=case['name'], address=hex(pos)):
                    bad = bytearray(image)
                    bad[pos] ^= 1
                    # Repairing checksums must not hide corruption elsewhere.
                    with self.assertRaises(ValueError):
                        probe.validate_rom(bad if pos == 0x14d else header.checksums(bad), case)
            for bad in (image[:-1], image + b'\0'):
                with self.assertRaises(ValueError):
                    probe.validate_rom(bad, case)
            bad = bytearray(image)
            bad[0x104:0x134] = bytes(48)
            with self.assertRaisesRegex(ValueError, 'logo'):
                probe.validate_rom(header.checksums(bad), case)

    def test_complete_manifest_template_and_tamper(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'suite'
            manifest = probe.suite(path)
            self.assertEqual(probe.validate_suite(path), manifest)
            records = json.loads((path / 'physical-results-template.json').read_text())
            self.assertEqual(records['cpu_revision'], 'unknown')
            self.assertEqual(len(records['measurements']), 20)
            self.assertTrue(all(all(v is None for v in row['observed'].values()) for row in records['measurements']))
            bad = copy.deepcopy(manifest)
            bad['roms'][0]['fast'] = True
            (path / 'manifest.json').write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                probe.validate_suite(path)
            (path / 'manifest.json').write_text(json.dumps(manifest))
            records['measurements'][0]['observed']['ff55'] = 255
            (path / 'physical-results-template.json').write_text(json.dumps(records))
            with self.assertRaises(ValueError):
                probe.validate_suite(path)
            (path / 'physical-results-template.json').write_text(json.dumps(probe.physical_template(manifest['roms'])))
            (path / 'unknown.gbc').write_bytes(probe.image(probe.cases()[0]))
            with self.assertRaises(ValueError):
                probe.validate_suite(path)
            with self.assertRaises(FileExistsError):
                probe.suite(path)

    @unittest.skipUnless(ADAPTER, 'provide GBB cold-boot observer for result display')
    def test_every_case_profile_repeat_screen_and_observation_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            probe.suite(path / 'suite')
            for case in probe.cases():
                if FILTERS.family and case['family'] != FILTERS.family:
                    continue
                for model in ('cgb-c', 'cgb-e'):
                    if FILTERS.model and model != FILTERS.model:
                        continue
                    with self.subTest(case=case['name'], model=model):
                        boot.qualify(ADAPTER, path / 'suite' / (case['name'] + '.gbc'), case,
                                     model, path / (case['name'] + '-' + model))

    def test_comparison_rejects_unqualified_or_misidentified_results(self):
        # Synthetic observer-protocol fixtures, never numeric hardware evidence.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            manifest = probe.suite(path / 'suite')
            reports = {}
            for core in ('gbb', 'sameboy'):
                records = []
                for rom in manifest['roms']:
                    for model in ('cgb-c', 'cgb-e'):
                        record = dict(case=rom['name'], model=model, rom_sha256=rom['sha256'],
                                      core=core, initial_pc=0, measurement_only=False,
                                      boot='private-full-overlay' if core == 'gbb' else 'private-full',
                                      firmware_sha256='1' * 64, raw=[0] * len(display.FIELDS),
                                      post_recovery=[0, 0, 0],
                                      observations={k: 0 for k in display.FIELDS})
                        record['observations'].update(key1=128 if rom['fast'] else 0, ie=4, tac=5)
                        record['raw'] = [record['observations'][key] for key in display.FIELDS]
                        for key in ('handoff', 'entry', 'measurement', 'presentation', 'structural_validation',
                                    'screen_pixels_verified', 'repeat_identical', 'captured_evidence_unchanged',
                                    'measurement_only_equal', 'primary_only_equal'):
                            record[key] = True
                        records.append(record)
                reports[core] = dict(records=records)
                (path / (core + '.json')).write_text(json.dumps(reports[core]))
            result = comparison.combine(path / 'suite', path / 'gbb.json', path / 'sameboy.json')
            self.assertEqual(len(result['rows']), 40)
            self.assertIsNone(result['hardware_expectations'])
            for key, value in (('rom_sha256', '2' * 64), ('firmware_sha256', '2' * 64),
                               ('boot', 'replacement'), ('repeat_identical', False),
                               ('observations', {})):
                bad = copy.deepcopy(reports['gbb'])
                bad['records'][0][key] = value
                (path / 'gbb.json').write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    comparison.combine(path / 'suite', path / 'gbb.json', path / 'sameboy.json')
            bad = copy.deepcopy(reports['gbb'])
            bad['records'][1] = bad['records'][0]
            (path / 'gbb.json').write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                comparison.combine(path / 'suite', path / 'gbb.json', path / 'sameboy.json')


if __name__ == '__main__':
    unittest.main()
