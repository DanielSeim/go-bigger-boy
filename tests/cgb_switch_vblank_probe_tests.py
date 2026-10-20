# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_switch_vblank_probe as probe
ADAPTER = Path(sys.argv.pop(1)).resolve()
EVIDENCE = ROOT / 'tests/fixtures/external-reference/cgb-vblank-entry.json'


class EntryProbe(unittest.TestCase):
    def test_all_cpu_observations_against_independent_reference(self):
        evidence = json.loads(EVIDENCE.read_text())
        rows = evidence['after']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            boot = root / 'owned.bin'; boot.write_bytes(probe.anchor.owned_boot())
            for (name, data, count), row in zip(probe.cases(), rows):
                self.assertEqual(name, row['case'])
                self.assertEqual(hashlib.sha256(data).hexdigest(), row['rom_sha256'])
                rom = root / (name + '.gbc'); rom.write_bytes(data)
                takes = [probe.capture(ADAPTER, rom, boot, count) for _ in range(2)]
                self.assertEqual(takes[0], takes[1], name)
                # Every byte is compared strictly. Endpoint clocks are not
                # used as fitted offsets or accepted hardware timing pins.
                self.assertEqual(takes[0]['values'], row['captures']['sameboy']['values'], name)
        self.assertEqual(len(rows), len(list(probe.cases())))

    def test_headers_grid_and_provenance(self):
        e = json.loads(EVIDENCE.read_text())
        self.assertFalse(e['qualification']); self.assertFalse(e['baseline_modified'])
        self.assertEqual(e['sameboy_commit'], '208ba4afabffab9edde416f2dbb8ae459e34adb8')
        self.assertEqual(sum(r['values_match'] for r in e['before']), 40)
        self.assertEqual(sum(r['values_match'] for r in e['after']), 52)
        self.assertEqual(len(list(probe.cases())), 52)
        for name, digest in e.get('runtime_source_sha256', e['source_sha256']).items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(hashlib.sha256(probe.anchor.owned_boot()).hexdigest(), e['boot_sha256'])
        for name, rom, _ in probe.cases():
            self.assertEqual(len(rom), 32768, name)
            self.assertEqual(rom[0x104:0x134], bytes(48))
            checksum = 0
            for value in rom[0x134:0x14d]:
                checksum = (checksum - value - 1) & 255
            self.assertEqual(rom[0x14d], checksum, name)
        # Original hardware-expectation bytes stay present, including the
        # two unresolved LCD-alignment cases. They are never approved pins.
        hardware = e['hardware_vblank']
        self.assertEqual(sum(r['result'] == r['expected'] for r in hardware), 12)
        self.assertEqual(sum(r['after'] == r['expected'] for r in hardware), 20)

    def test_reject_invalid_and_incomplete_observations(self):
        for kwargs in ({'phase': -1}, {'phase': 4}, {'speed': 1}, {'kind': 'unknown'}):
            with self.assertRaises(ValueError): probe.vblank_rom(**kwargs)
        with self.assertRaises(ValueError): probe.switch_rom(lcd='unknown')
        valid = dict(pc=0x7000, clocks_8mhz=100, values=[0])
        for field, value in (('pc', 0), ('clocks_8mhz', True), ('clocks_8mhz', 100000000),
                             ('values', [True]), ('values', [256]), ('values', [])):
            changed = {**valid, field: value}
            result = subprocess.CompletedProcess([], 0, json.dumps(changed), '')
            with patch.object(probe.subprocess, 'run', return_value=result):
                with self.assertRaises(ValueError): probe.capture(ADAPTER, Path('rom'), Path('boot'), 1)
        result = subprocess.CompletedProcess([], 3, json.dumps(valid), 'incomplete')
        with patch.object(probe.subprocess, 'run', return_value=result):
            with self.assertRaises(ValueError): probe.capture(ADAPTER, Path('rom'), Path('boot'), 1)


if __name__ == '__main__':
    unittest.main()
