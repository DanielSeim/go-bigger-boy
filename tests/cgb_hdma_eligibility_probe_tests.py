#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bus-visible regression: a deferred block resumes once in its HBlank."""
import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import cgb_hdma_eligibility_probe as eligibility
import cgb_phase_probe as phase
import cgb_timer_halt_probe as timer
ADAPTER = Path(sys.argv.pop(1)).resolve()


class Eligibility(unittest.TestCase):
    def test_single_and_repeated_wakes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); boot = root / 'owned.bin'; boot.write_bytes(phase.anchor.owned_boot())
            for model in ('cgb-c', 'cgb-e'):
                for fast in (False, True):
                    for ime in (False, True):
                        for kind in ('single', 'repeated'):
                            with self.subTest(model=model, fast=fast, ime=ime, kind=kind):
                                rom = root / 'probe.gbc'
                                rom.write_bytes(timer.witness(fast, ime, True) if kind == 'single' else eligibility.repeated(fast, ime))
                                data, _, _ = phase.capture(ADAPTER, rom, boot, model, True)
                                values = data['values']
                                if kind == 'single':
                                    self.assertEqual(values[2:6], [0, 0x5a, 0xff, 0x5a])
                                else:
                                    self.assertEqual(values[:2], [0, 0], 'a second wake cannot consume a second block in the same HBlank')


if __name__ == '__main__':
    unittest.main()
