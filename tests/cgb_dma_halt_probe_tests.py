# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import cgb_dma_halt_probe as probe
ADAPTER = Path(sys.argv.pop(1)).resolve()


class HaltHdma(unittest.TestCase):
    def test_pending_blocks_pause_until_cpu_wakes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            boot = root / 'owned.bin'; boot.write_bytes(probe.phase.anchor.owned_boot())
            for model in ('cgb-c', 'cgb-e'):
                for fast in (False, True):
                    for ime in (False, True):
                        out = root / f'{model}-{fast}-{ime}'; out.mkdir()
                        rom = out / 'probe.gbc'; image = probe.witness(fast, ime); rom.write_bytes(image)
                        self.assertEqual(len(image), 32768)
                        self.assertEqual(image[0x104:0x134], bytes(48))
                        self.assertEqual(image[0x2000:0x2020], bytes([90]) * 32)
                        result = probe.phase.compare(ADAPTER, rom, boot, model, out, 'gbb')
                        self.assertEqual(result['result']['values'][:4], [1, 0, 255, 90])


if __name__ == '__main__':
    unittest.main()
