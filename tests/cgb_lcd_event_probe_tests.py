# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored witnesses: memory control, passive tracing, and known DMA debt.

The expected failures assert the reference transfer time and LY readback,
not GBB's known current behavior. A future correction becomes an unexpected success and requires review.
The public comparison tool itself returns failure while this gap exists.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_lcd_event_probe as probe
import compare_lcd_event_traces as comparison

ADAPTER = Path(sys.argv.pop(1)).resolve()
FIXTURE = ROOT / 'tests/fixtures/external-reference/cgb-lcd-event-probe.json'


class LcdEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.output = Path(cls.temporary.name)
        cls.evidence = json.loads(FIXTURE.read_text())
        cls.durations = {}
        cls.hram_observed = None
        for kind, blocks, speed in [('hram', 1, False), ('cart', 1, False)] + [
                (kind, blocks, speed) for speed in (False, True)
                for blocks in (1, 2, 128) for kind in ('control', 'gdma')]:
            label = f'{kind}-{blocks}-{speed}'
            rom = cls.output / (label + '.gbc')
            rom.write_bytes(probe.witness(kind, blocks, speed))
            runs = []
            for observed in (True, False):
                prefix = cls.output / f'{label}-{observed}'
                event_path = Path(str(prefix) + '.jsonl')
                command = [str(ADAPTER), str(rom), 'owned', str(probe.TARGET), str(prefix)]
                if observed:
                    command += ['--events', str(event_path)]
                result = subprocess.run(command, capture_output=True, text=True, timeout=30)
                if result.returncode:
                    raise AssertionError(result.stderr)
                metadata = [json.loads(line) for line in result.stdout.splitlines()]
                runs.append((metadata, Path(str(prefix) + f'-{probe.TARGET}.ppm').read_bytes()))
                if observed:
                    events = probe.read_events(event_path)
                    cls.durations[kind, blocks, speed] = probe.lcd_duration(events)
                    if kind == 'hram':
                        cls.hram_observed = events
            if runs[0] != runs[1]:
                raise AssertionError('observation changes execution or capture')

    def test_memory_control_regressions(self):
        for kind in ('hram', 'cart'):
            row = self.evidence['memory_controls'][kind]
            self.assertEqual(self.durations[kind, 1, False], row['controlled_duration_8mhz'])
            self.assertNotEqual(row['native_duration_8mhz'], row['controlled_duration_8mhz'])

    @unittest.expectedFailure
    def test_known_ly153_early_zero_during_vblank(self):
        reference = self.evidence['measurements']['hram-1-normal-sameboy-True']['first_visible_ly_zero']
        actual = next(row for row in self.hram_observed if row['event'] == 'ppu_transition'
                      and row['ly'] == 0 and row['old_ly'] != 0)
        self.assertEqual(actual['mode'], reference['mode'],
                         'Known native CGB LY=153 readback gap; no parity qualification')

    def test_exact_capture_anchor_and_bounded_trace(self):
        self.assertLessEqual(len(self.hram_observed), 262144)
        self.assertTrue(any(x['event'] == 'frame_notification' for x in self.hram_observed))
        self.assertTrue(any(x['event'] == 'ppu_transition' and x['mode'] == 1
                            for x in self.hram_observed))
        self.assertTrue(all(not x['first_observed_difference'] for x in
                            comparison.compare(self.hram_observed, self.hram_observed)['categories'].values()))

    def test_first_difference_uses_intervals_and_event_values(self):
        def event(begin, end, count=1):
            return dict(event='frame_notification', begin_8mhz=begin,
                        end_8mhz=end, count=count, pc=256, ly=144)
        result = comparison.compare([event(10, 20)], [event(15, 30)])
        self.assertIsNone(result['categories']['frame_notification']['first_observed_difference'])
        for right, reason in (([event(21, 30)], 'disjoint_clock_intervals'),
                              ([event(10, 20, 2)], 'event_value'), ([], 'missing_event')):
            difference = comparison.compare([event(10, 20)], right)['categories']['frame_notification']
            self.assertEqual(difference['first_observed_difference']['index'], 0)
            self.assertEqual(difference['first_observed_difference']['reason'], reason)

    def test_pinned_authored_evidence(self):
        self.assertEqual(self.evidence['measurements']['hram-1-normal-sameboy-True']
                         ['first_visible_ly_zero']['mode'], 1)
        self.assertEqual(len(self.evidence['dma']), 6)
        self.assertTrue(all(row['delay_8mhz']['sameboy'] > 0 for row in self.evidence['dma']))
        for name, digest in self.evidence['sources'].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)
        self.assertFalse(self.evidence['qualification'])
        self.assertFalse(self.evidence['baseline_modified'])
        self.assertEqual(self.evidence['boot_sha256'], hashlib.sha256(probe.anchor.owned_boot()).hexdigest())
        self.assertEqual(self.evidence['sameboy_commit'], '208ba4afabffab9edde416f2dbb8ae459e34adb8')
        self.assertTrue(all(x['repeatable'] and x['observer_equivalent']
                            for x in self.evidence['measurements'].values()))

    def test_exclusive_trace_output(self):
        existing = self.output / 'keep.jsonl'
        existing.write_bytes(b'keep')
        rom = self.output / 'exclusive.gbc'
        rom.write_bytes(probe.witness('control'))
        result = subprocess.run([str(ADAPTER), str(rom), 'owned', '1000',
                                 str(self.output / 'exclusive'), '--events', str(existing)],
                                capture_output=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(existing.read_bytes(), b'keep')
        self.assertFalse(list(self.output.glob('exclusive-*.ppm')))


def dma_test(blocks, speed):
    @unittest.expectedFailure
    def test(self):
        expected = next(row['delay_8mhz']['sameboy'] for row in self.evidence['dma']
                        if row['blocks'] == blocks and row['double_speed'] == speed)
        actual = self.durations['gdma', blocks, speed] - self.durations['control', blocks, speed]
        self.assertEqual(actual, expected, 'Known missing GDMA CPU stall; do not approve parity')
    return test


for double_speed in (False, True):
    for blocks in (1, 2, 128):
        setattr(LcdEvents, f'test_known_gdma_stall_{blocks}_{"double" if double_speed else "normal"}',
                dma_test(blocks, double_speed))

if __name__ == '__main__':
    unittest.main()
