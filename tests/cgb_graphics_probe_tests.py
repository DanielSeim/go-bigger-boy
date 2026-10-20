# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_graphics_probe as probe
import cgb_hdma_probe as hdma
ADAPTER = Path(sys.argv.pop(1)).resolve()


class GraphicsProbe(unittest.TestCase):
    def test_state_memory_pixels_and_inspection_neutrality(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory); boot = out / 'owned.bin'; boot.write_bytes(hdma.phase.anchor.owned_boot())
            rom = out / 'probe.gbc'; rom.write_bytes(hdma.witness(False, 2, True))
            result, images, memories = probe.capture(ADAPTER, rom, boot, [10000, 20000], out, 'gbb')
            self.assertTrue(result['observation_neutral'])
            self.assertEqual(len(images), 2)
            self.assertEqual(memories[0][:32], bytes([0x5a]) * 32)
            self.assertTrue(all(len(m) == probe.MEMORY_SIZE for m in memories))
            for record in result['records']:
                self.assertIn('output_x', record['pipeline'])
                self.assertTrue(0 <= record['pipeline']['output_x'] <= 160)
            saved = (out / 'gbb-observed-10000.state').read_bytes()
            with self.assertRaises(ValueError): probe.gbb_pipeline(bytes(probe.MEMORY_SIZE), saved, images[0])

    def test_diff_coordinates_rgb_and_invalid_capture(self):
        a = bytes(160 * 144 * 3); b = bytearray(a); offset = (111 * 160 + 83) * 3
        b[offset:offset+3] = bytes((1, 2, 3))
        self.assertEqual(probe.pixel_differences(a, b), [dict(x=83, y=111, gbb=[0, 0, 0], sameboy=[1, 2, 3])])
        with self.assertRaises(ValueError): probe.pixel_differences(a, b[:-1])
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory); rom = out / 'probe.gbc'; rom.write_bytes(hdma.witness(False, 1, True))
            for targets in ('0', '1,1', '2,1', '200000001', '1,'):
                r = subprocess.run([str(ADAPTER), str(rom), targets, str(out / 'capture')], capture_output=True, timeout=10)
                self.assertEqual(r.returncode, 2)
            capture = out / 'preserved-10000.ppm'; capture.write_bytes(b'prior evidence')
            r = subprocess.run([str(ADAPTER), str(rom), '10000', str(out / 'preserved'), '--plain'], capture_output=True, timeout=30)
            self.assertEqual(r.returncode, 3)
            self.assertEqual(capture.read_bytes(), b'prior evidence')


if __name__ == '__main__':
    unittest.main()
