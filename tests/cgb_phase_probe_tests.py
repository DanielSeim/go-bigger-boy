# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_phase_probe as probe
import cgb_hblank_phase_probe as hblank
from cgb_lcd_bus_phase_probe import checksum
ADAPTER = Path(sys.argv.pop(1)).resolve()


def rom(overflow=False):
    data = bytearray(probe.anchor.probe_rom())
    code = bytearray.fromhex('f3 31 fe ff af e0 40 e0 26 ea ff ff e0 07 e0 0f 21 00 c0')
    if overflow:
        code += bytes.fromhex('af e0 40 3e 91 e0 40 18 f7')
    else:
        code += bytes.fromhex('3e 91 e0 40')
        for _ in range(3):
            code += bytes.fromhex('3e 01 e0 4d 10 00 00')
        code += bytes.fromhex('11 44 ff 1a 22 11 41 ff 1a 22 40')
    data[0x150:0x150 + len(code)] = code
    return checksum(data)


class PhaseProbe(unittest.TestCase):
    def test_three_switches_and_observer_state_neutrality(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory); boot = out / 'boot.bin'; boot.write_bytes(probe.anchor.owned_boot())
            image = out / 'switches.gbc'; image.write_bytes(rom())
            for model in ('cgb-c', 'cgb-e'):
                observed, events, _ = probe.capture(ADAPTER, image, boot, model)
                plain, _, _ = probe.capture(ADAPTER, image, boot, model, True)
                self.assertEqual(observed, plain)
                stops = [e for e in events if e['event'] == 'stop_entry']
                self.assertEqual([e['switch'] for e in stops], [1, 2, 3])
                self.assertEqual(len([e for e in events if e['event'] == 'cpu_read']), 2)
                for event in stops:
                    for field in ('cpu_t', 'pc', 'ly', 'physical_ly', 'dot', 'stat', 'if', 'ie',
                                  'key1', 'div_counter', 'tima'):
                        self.assertIs(type(event[field]), int)
                if model == 'cgb-e':
                    resumes = [e for e in events if e['event'] == 'resume_instruction_end']
                    self.assertEqual(len(resumes), 3)
                    self.assertTrue(all(b['clock_8mhz'] - a['clock_8mhz'] > 100000
                                        for a, b in zip(stops, resumes)))

    def test_fail_closed_event_limit_and_bad_input(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory); boot = out / 'boot.bin'; boot.write_bytes(probe.anchor.owned_boot())
            image = out / 'limit.gbc'; image.write_bytes(rom(True))
            result = subprocess.run([str(ADAPTER), str(image), str(boot), 'cgb-e'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 3)
            self.assertFalse(result.stdout)
            self.assertEqual(len(result.stderr.splitlines()), probe.MAX_EVENTS)
            boot.write_bytes(bytes(256))
            result = subprocess.run([str(ADAPTER), str(image), str(boot), 'cgb-e'], capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)

    def test_hblank_grid_executes_its_declared_cpu_schedules(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory); boot = out / 'boot.bin'; boot.write_bytes(probe.anchor.owned_boot())
            for fast in (False, True):
                image = out / 'grid.gbc'; image.write_bytes(hblank.probe_rom(fast))
                _, events, _ = probe.capture(ADAPTER, image, boot, 'cgb-e')
                reads = [e for e in events if e['event'] == 'cpu_read']
                cases = hblank.cases(fast)
                self.assertEqual(len(reads), len(cases))
                # Pin the authored schedule only, not unresolved mode values.
                self.assertEqual([(e['physical_ly'], e['dot']) for e in reads],
                                 [(line, dot) for line, _, dot in cases])

    def test_report_rejects_observer_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            result = dict(core='gbb', clock_8mhz=100, state_hash=1)
            with patch.object(probe, 'capture', side_effect=[(result, [], '')] * 2 +
                              [({**result, 'state_hash': 2}, [], '')]):
                with self.assertRaises(ValueError):
                    probe.compare(ADAPTER, Path('rom'), Path('boot'), 'cgb-e', Path(directory), 'gbb')


if __name__ == '__main__':
    unittest.main()
