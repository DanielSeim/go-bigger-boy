# SPDX-License-Identifier: GPL-3.0-or-later
"""All twelve hardware witnesses, malformed headers, and exact measured bytes."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cgb_tima_halt_boundary_probe as probe
import gb_hardware_rom as header
import cgb_hardware_boot_check as boot_check

ADAPTER = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else None


class HardwareRoms(unittest.TestCase):
    def test_all_twelve_headers_and_original_instructions(self):
        original = json.loads((ROOT / 'tests/fixtures/cgb-halt-tima-measurements.json').read_text())['rows']
        self.assertEqual(len(original), 12)
        for (name, options), saved in zip(probe.variants(), original):
            with self.subTest(name=name):
                self.assertEqual(name, saved['name'])
                rom = probe.witness(**options)
                self.assertTrue(all(probe.validate_rom(rom, **options).values()))
                measured = bytes.fromhex(saved['measurement_hex'])
                self.assertEqual(rom[0x150:0x150 + len(measured)], measured)
                self.assertEqual(0x150 + len(measured) - 1, saved['marker_pc'])
                handler = bytes.fromhex(saved['handler_hex'])
                self.assertEqual(rom[0x50:0x50 + len(handler)], handler)
                if shutil.which('rgbfix'):
                    with tempfile.TemporaryDirectory() as directory:
                        path = Path(directory) / 'check.gbc'
                        path.write_bytes(rom)
                        subprocess.run(['rgbfix', '-v', str(path)], check=True, capture_output=True)
                        self.assertEqual(path.read_bytes(), rom)

    def test_fail_closed_even_with_recomputed_checksums(self):
        for name, options in probe.variants():
            original = probe.witness(**options)
            for pos in (0x100, 0x104, 0x11c, 0x133, 0x134, 0x13f, 0x143,
                        0x147, 0x148, 0x149, 0x14a, 0x14c, 0x150, 0x175,
                        0x3000, 0x4000, 0x4400, 0x2000, 0x48, 0x50):
                with self.subTest(name=name, corrupt=hex(pos)):
                    bad = bytearray(original)
                    bad[pos] ^= 1
                    with self.assertRaises(ValueError):
                        probe.validate_rom(header.checksums(bad), **options)
            for pos in (0x14d, 0x14e, 0x14f, 0x7000):
                bad = bytearray(original)
                bad[pos] ^= 1
                with self.assertRaises(ValueError):
                    probe.validate_rom(bad, **options)
            for bad in (original[:-1], original + b'\0'):
                with self.assertRaises(ValueError):
                    probe.validate_rom(bad, **options)
            bad = bytearray(original)
            bad[0x104:0x134] = bytes(48)  # Exact original physical-boot defect.
            with self.assertRaisesRegex(ValueError, 'logo'):
                probe.validate_rom(header.checksums(bad), **options)

    def test_manifest_readback_all_twelve_and_tamper(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'suite'
            result = probe.suite(path)
            self.assertEqual(len(result['roms']), 12)
            self.assertEqual(probe.validate_suite(path), result)
            rom = path / 'double-stack-p3.gbc'
            rom.write_bytes(rom.read_bytes()[:-1])
            with self.assertRaises(ValueError):
                probe.validate_suite(path)
            with self.assertRaises(FileExistsError):
                probe.suite(path)

    @unittest.skipUnless(ADAPTER, 'provide GBB cold-boot observer to exercise presentation')
    def test_all_twelve_cold_replacement_boot_and_every_screen_pixel(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            probe.suite(path / 'suite')
            for name, options in probe.variants():
                for model in ('cgb-c', 'cgb-e'):
                    with self.subTest(name=name, model=model):
                        boot_check.run(ADAPTER, path / 'suite' / (name + '.gbc'), options,
                                       model, path / (name + model))


if __name__ == '__main__':
    unittest.main()
