# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_hardware_observations as hardware
import cgb_hardware_boot_check as boot
import cgb_tima_halt_boundary_probe as probe

EVIDENCE = ROOT / 'tests/fixtures/hardware/cgb-halt-tima-v2-unknown-revision.json'
ADAPTER = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else None


class PhysicalHalt(unittest.TestCase):
    def test_complete_consistent_immutable_physical_records_and_rom_hashes(self):
        data = hardware.load(EVIDENCE)
        # Pin the user's original transcription, not a live emulator result.
        self.assertEqual(hashlib.sha256(EVIDENCE.read_bytes()).hexdigest(), 'ff46869ee8a30a038e41f93d46bda8d14cb6fa68ec6ec0484888a9863ad46b93')
        self.assertEqual(len(data['records']), 12)
        for record in data['records']:
            image = probe.witness(fast=record['speed'] == 'double', ime=record['category'] == 'stack',
                                  padding=record['phase'], stack=record['category'] == 'stack')
            hardware.verify_rom(record, image)
        self.assertEqual(data['provenance']['photographs'], [])
        self.assertIn('not attached', data['provenance']['photograph_status'])

    def test_incomplete_or_inconsistent_transcriptions_and_changed_rom_are_rejected(self):
        data = hardware.load(EVIDENCE)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'altered.json'
            for mutation in ('missing', 'duplicate', 'speed', 'completion', 'address', 'stack', 'revision'):
                bad = copy.deepcopy(data)
                if mutation == 'missing': bad['records'].pop()
                if mutation == 'duplicate': bad['records'][1] = copy.deepcopy(bad['records'][0])
                if mutation == 'speed': bad['records'][0]['key1'] = 0xfe
                if mutation == 'completion': bad['records'][0]['measurement_completed'] = False
                if mutation == 'address': bad['records'][0]['inferred_read_address'] = 0xfff0
                if mutation == 'stack': bad['records'][3]['stack_low'] ^= 1
                if mutation == 'revision': bad['provenance']['hardware_revision'] = 'CGB-E'
                path.write_text(json.dumps(bad))
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    hardware.load(path)
        record = data['records'][0]
        wrong = bytearray(probe.witness(padding=1)); wrong[0x104] ^= 1
        with self.assertRaises(ValueError): hardware.verify_rom(record, wrong)

    def test_phase_signatures_relative_to_the_actual_halt_address(self):
        records = hardware.load(EVIDENCE)['records']
        for speed in ('normal', 'double'):
            stack = sorted((r for r in records if r['speed'] == speed and r['category'] == 'stack'), key=lambda r: r['phase'])
            offsets = []
            for r in stack:
                code = probe.measurement(speed == 'double', True, r['phase'], 4, False, False)
                halt_pc = 0x150 + code.index(bytes.fromhex('76 f0 55'))
                offsets.append(r['return_pc'] - halt_pc)
            # Each extra NOP moves HALT by one byte. The raw return addresses
            # look like a later transition; relative retirement is +1,0,0.
            self.assertEqual(offsets, [1, 0, 0])

    @unittest.skipUnless(ADAPTER, 'provide a cold-boot adapter for hardware-result assertions')
    def test_all_twelve_hardware_observations_on_both_revision_profiles(self):
        data = hardware.load(EVIDENCE)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for record in data['records']:
                options = dict(fast=record['speed'] == 'double', ime=record['category'] == 'stack',
                               stack=record['category'] == 'stack', padding=record['phase'])
                image = probe.witness(**options)
                hardware.verify_rom(record, image)
                rom = root / record['filename']
                rom.write_bytes(image)
                for model in ('cgb-c', 'cgb-e'):
                    with self.subTest(rom=rom.name, model=model):
                        observation = boot.run(ADAPTER, rom, options, model, root / (rom.stem + model))
                        self.assertTrue(hardware.agrees(record, observation),
                                        f"physical record {record['filename']} disagrees with {observation['raw']}")


if __name__ == '__main__':
    unittest.main()
