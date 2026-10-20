# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_hdma_probe as probe
ADAPTER = Path(sys.argv.pop(1)).resolve()
EVIDENCE = ROOT / 'tests/fixtures/external-reference/cgb-hdma.json'


class HdmaProbe(unittest.TestCase):
    def test_fixed_work_duration_matches_independent_observations(self):
        evidence = json.loads(EVIDENCE.read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); boot = root / 'owned.bin'; boot.write_bytes(probe.phase.anchor.owned_boot())
            for (model, fast, blocks), expected in zip(probe.cases(), evidence['after']):
                self.assertEqual((model, fast, blocks), (expected['model'], expected['double_speed'], expected['blocks']))
                clocks = []
                for active in (False, True):
                    output = root / f'{model}-{fast}-{blocks}-{active}'; output.mkdir()
                    rom = output / 'probe.gbc'; rom.write_bytes(probe.witness(fast, blocks, active))
                    result = probe.phase.compare(ADAPTER, rom, boot, model, output, 'gbb')
                    clocks.append(result['result']['clock_8mhz'])
                self.assertEqual(clocks[1] - clocks[0], expected['delay_8mhz']['sameboy'])

    def test_scope_provenance_and_bounded_construction(self):
        e = json.loads(EVIDENCE.read_text())
        self.assertFalse(e['qualification']); self.assertFalse(e['baseline_modified'])
        self.assertEqual(e['sameboy_commit'], '208ba4afabffab9edde416f2dbb8ae459e34adb8')
        self.assertEqual(len(e['before']), 16); self.assertEqual(len(e['after']), 16)
        self.assertTrue(all(r['delay_8mhz'] == 0 for r in e['before']))
        for row in e['after']:
            self.assertTrue(row['match'] and row['observer_neutral'])
            self.assertEqual(row['delay_8mhz']['sameboy'], row['blocks'] * (68 if row['double_speed'] else 72))
            for active in (False, True):
                data = probe.witness(row['double_speed'], row['blocks'], active)
                self.assertEqual(len(data), 32768)
                self.assertEqual(data[0x104:0x134], bytes(48))
                self.assertEqual(data[0x2000:0x2800], bytes([0x5a]) * 2048)
                self.assertEqual(hashlib.sha256(data).hexdigest(), row['rom_sha256'][str(active)])
        for values in ((1, 1, True), (False, True, True), (False, 129, True), (False, 0, True)):
            with self.assertRaises(ValueError): probe.witness(*values)


if __name__ == '__main__':
    unittest.main()
