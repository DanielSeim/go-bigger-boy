# SPDX-License-Identifier: GPL-3.0-or-later
"""Strict live authored CPU observations with retained pre-correction evidence."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_ly153_probe as ly
import cgb_svbk_probe as svbk

ADAPTER = Path(sys.argv.pop(1)).resolve()
FIXTURE = ROOT / 'tests/fixtures/external-reference/cgb-vblank-followup.json'


class VBlankProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.output = Path(cls.tmp.name)
        cls.evidence = json.loads(FIXTURE.read_text())
        cls.boot = cls.output / 'owned.bin'
        cls.boot.write_bytes(ly.anchor.owned_boot())

    def run_rom(self, data, count, name):
        rom = self.output / (name + '.gbc')
        rom.write_bytes(data)
        takes = []
        for _ in range(2):
            result = subprocess.run([str(ADAPTER), str(rom), str(self.boot), str(count)],
                                    capture_output=True, text=True, timeout=240)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = json.loads(result.stdout)
            self.assertEqual(result['pc'], 0x7000)
            self.assertEqual(len(result['values']), count)
            takes.append(result)
        self.assertEqual(takes[0], takes[1], 'authored CPU observation must repeat exactly')
        return takes[0]['values']

    def test_native_vblank_cpu_reads(self):
        for speed in (False, True):
            cases = ly.cases(speed)
            actual = self.run_rom(ly.probe_rom(speed), len(cases), f'ly-{speed}')
            rows = [r for r in self.evidence['after'] if r['double_speed'] == speed]
            self.assertEqual(len(cases), len(rows))
            for i, ((register, lyc, phase), row) in enumerate(zip(cases, rows)):
                self.assertEqual((register, lyc, phase), (row['register'], row['lyc'], row['phase']))
                # Every recorded CPU phase remains a strict reference assertion.
                self.assertEqual(actual[i], row['values']['sameboy'], (speed, register, lyc, phase))

    def test_settled_last_line_lyc_writes(self):
        for speed in (False, True):
            values = self.run_rom(ly.write_rom(speed), 12, f'write-{speed}')
            self.assertEqual(values, self.evidence['lyc_writes'][str(speed)]['sameboy']['values'])

    def test_svbk_readback_and_echo_alias(self):
        expected = svbk.expected()
        self.assertEqual(self.run_rom(svbk.probe_rom(), len(expected), 'svbk'), expected)
        reference = self.evidence['svbk_after']['captures']['sameboy']['values']
        self.assertEqual(expected, reference)
        self.assertFalse(self.evidence['svbk_before']['match'])
        self.assertTrue(self.evidence['svbk_after']['match'])

    def test_authored_headers_and_bounds(self):
        for rom in (ly.probe_rom(), ly.probe_rom(True), svbk.probe_rom()):
            self.assertEqual(len(rom), 32768)
            self.assertEqual(rom[0x104:0x134], bytes(48))
            checksum = 0
            for b in rom[0x134:0x14d]:
                checksum = (checksum - b - 1) & 255
            self.assertEqual(rom[0x14d], checksum)
        rom = self.output / 'bounds.gbc'
        rom.write_bytes(svbk.probe_rom())
        for count in ('0', '513', '-1', '1x'):
            result = subprocess.run([str(ADAPTER), str(rom), str(self.boot), count],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
        bad_boot = self.output / 'bad.bin'
        bad_boot.write_bytes(bytes(256))
        result = subprocess.run([str(ADAPTER), str(rom), str(bad_boot), '19'],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2)

    def test_provenance_and_unqualified_evidence(self):
        e = self.evidence
        self.assertFalse(e['qualification'])
        self.assertFalse(e['baseline_modified'])
        self.assertEqual(len(e['before']), 288)
        self.assertEqual(sum(row['match'] for row in e['before']), 159)
        self.assertEqual(sum(row['match'] for row in e['after']), 288)
        self.assertTrue(all(row['match'] for row in e['after'] if row['register'] != 'ly'))
        for name, digest in e.get('runtime_source_sha256', e['source_sha256']).items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(hashlib.sha256(self.boot.read_bytes()).hexdigest(), e['boot_sha256'])


if __name__ == '__main__':
    unittest.main()
