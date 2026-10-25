# SPDX-License-Identifier: GPL-3.0-or-later
"""Strict contracts against all twenty external hardware observations."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_io_stack_observations as hardware
import cgb_io_stack_hardware as suite
import cgb_io_stack_boot_check as boot

p = argparse.ArgumentParser(add_help=False)
p.add_argument('--adapter', type=Path)
p.add_argument('--suite', type=Path)
p.add_argument('--model', choices=('cgb-c', 'cgb-e'))
p.add_argument('--report', type=Path)
OPTIONS, sys.argv[1:] = p.parse_known_args(sys.argv[1:])


class PhysicalIOStack(unittest.TestCase):
    def test_complete_immutable_transcription_and_exact_rom_identities(self):
        data = hardware.load()
        self.assertEqual(hashlib.sha256(hardware.EVIDENCE.read_bytes()).hexdigest(), hardware.DIGEST)
        self.assertEqual(len(data['records']), 20)
        cases = suite.cases()
        for record, case in zip(data['records'], cases):
            image = suite.image(case)
            hardware.verify_rom(record, image)
            self.assertTrue(all(suite.validate_rom(image, case).values()))
            # Verify emitted instructions/addresses, not field names alone.
            for start, part in suite.parts(case).items():
                self.assertEqual(image[start:start + len(part)], part)
        self.assertEqual(data['records'][3]['post_raw_sequence'], [0, 0x5a, 0x5a])
        self.assertEqual(data['records'][13]['post_raw_sequence'], [0, 0, 0x5a])
        self.assertEqual(data['records'][3]['primary']['cpu_read_vram_9000'], 0)
        self.assertEqual(data['records'][13]['primary']['cpu_read_vram_9000'], 0)

    def test_changed_physical_values_or_provenance_and_changed_rom_reject(self):
        data = hardware.load()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'altered.json'
            for mutation in ('missing', 'primary', 'post', 'revision', 'photo', 'repeat', 'identity'):
                bad = copy.deepcopy(data)
                if mutation == 'missing': bad['records'].pop()
                if mutation == 'primary': bad['records'][2]['primary']['ff55'] = 0x80
                if mutation == 'post': bad['records'][3]['post_raw_sequence'][0] = 0x5a
                if mutation == 'revision': bad['provenance']['hardware_revision'] = 'CGB-E'
                if mutation == 'photo': bad['records'][0]['photograph']['independently_inspected'] = True
                if mutation == 'repeat': bad['provenance']['repeated_cold_launches_established'] = True
                if mutation == 'identity': bad['records'][0]['intended_rom']['executed_binary_identity_independently_verified'] = True
                path.write_text(json.dumps(bad))
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    hardware.load(path)
        image = bytearray(suite.image(suite.cases()[0])); image[0x150] ^= 1
        with self.assertRaises(ValueError): hardware.verify_rom(data['records'][0], image)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.json'
            output = Path(directory) / 'comparison.json'
            rows = []
            for record in data['records']:
                for model in ('cgb-c', 'cgb-e'):
                    rows.append(dict(case=record['scenario'], model=model, core='gbb',
                                     rom_sha256=record['intended_rom']['sha256'], initial_pc=0,
                                     raw=[0] * 14, raw_after=[0] * 14, post_recovery=[0] * 3,
                                     **{k: True for k in ('structural_validation', 'screen_pixels_verified',
                                        'repeat_identical', 'captured_evidence_unchanged',
                                        'measurement_only_equal', 'primary_only_equal',
                                        'handoff', 'entry', 'measurement', 'presentation')}))
            for mutation in ('missing', 'duplicate', 'rom', 'entry', 'screen', 'guard', 'after'):
                bad = copy.deepcopy(rows)
                if mutation == 'missing': bad.pop()
                if mutation == 'duplicate': bad[-1] = copy.deepcopy(bad[0])
                if mutation == 'rom': bad[0]['rom_sha256'] = '0' * 64
                if mutation == 'entry': bad[0]['initial_pc'] = 0x150
                if mutation == 'screen': bad[0]['screen_pixels_verified'] = False
                if mutation == 'guard': bad[0]['primary_only_equal'] = False
                if mutation == 'after': bad[0]['raw_after'][0] = 1
                path.write_text(json.dumps(dict(records=bad)))
                with self.subTest(report_mutation=mutation), self.assertRaises(ValueError):
                    hardware.compare_report(path, output)
                self.assertFalse(output.exists())

    @unittest.skipUnless(OPTIONS.adapter, 'provide a cold-boot observer for strict physical assertions')
    def test_all_twenty_physical_observations(self):
        data = hardware.load()
        rows = []
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            for record, case in zip(data['records'], suite.cases()):
                if OPTIONS.suite:
                    rom = OPTIONS.suite / record['intended_rom']['filename']
                else:
                    # Identical pinned bytes for public CI, never new physical expectations.
                    rom = out / record['intended_rom']['filename']
                    rom.write_bytes(suite.image(case))
                hardware.verify_rom(record, rom.read_bytes())
                for model in ([OPTIONS.model] if OPTIONS.model else ('cgb-c', 'cgb-e')):
                    with self.subTest(case=record['display_id'], model=model):
                        observed = boot.run(OPTIONS.adapter.resolve(), rom.resolve(), case, model,
                                            out / (record['scenario'] + '-' + model))
                        checks = hardware.agreement(record, observed)
                        rows.append(dict(id=record['display_id'], model=model, raw=observed['raw'],
                                         post_recovery=observed['post_recovery'], agreement=checks))
                        if OPTIONS.report:
                            OPTIONS.report.write_text(json.dumps(rows, indent=2) + '\n')
                        for field, agrees in checks.items():
                            if agrees is not None:
                                with self.subTest(field=field):
                                    self.assertTrue(agrees, f"{record['display_id']} {field}: raw={observed['raw'][:4]}, "
                                                    f"POST={observed['post_recovery']}; physical primary={record['primary']}, "
                                                    f"POST={record['post_raw_sequence']}. Late POST never replaces primary VR.")


if __name__ == '__main__':
    unittest.main()
