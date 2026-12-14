#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the SGB standalone qualification runner's report identity checks."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_sgb_portable_suite import CAPTURE_MARKER, clear_interrupted_captures, saved_pass, write_complete


class QualificationResumeTests(unittest.TestCase):
    def test_requires_matching_witness_and_rom_hashes(self):
        manifest = {'region': 'ntsc', 'files': {
            'sgb1.sfc': {'sha256': 'program'},
            'uploaded-music.gb': {'sha256': 'split-assets'},
            'viewport.gb': {'sha256': 'viewport'},
        }}
        case = 'sgb1-uploaded-music-split-assets'
        core = ('core.so', 'core')
        report = {'model': 'sgb1', 'region': 'ntsc', 'cold_boot': 'pass',
                  'witness': 'uploaded-music-split-assets',
                  'sha256': {'sgb1.sfc': 'program', 'core.so': 'core', 'uploaded-music.gb': 'split-assets'}}
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            path = output / f'{case}.json'
            write_complete(path, json.dumps(report))
            self.assertTrue(saved_pass(output, case, 'sgb1', core, manifest))
            for field, value in (('model', 'sgb2'), ('region', 'pal'), ('cold_boot', 'fail'),
                                 ('witness', 'viewport'), ('sha256', None),
                                 ('sha256', {'sgb1.sfc': 'program', 'core.so': 'core', 'viewport.gb': 'viewport'}),
                                 ('sha256', dict(report['sha256'], **{'sgb1.sfc': 'different'}))):
                with self.subTest(field=field, value=value):
                    write_complete(path, json.dumps(dict(report, **{field: value})))
                    self.assertFalse(saved_pass(output, case, 'sgb1', core, manifest))
            path.write_text('{')
            self.assertFalse(saved_pass(output, case, 'sgb1', core, manifest))
            self.assertEqual(list(output.iterdir()), [path])

    def test_removes_only_interrupted_capture_directories(self):
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            with tempfile.TemporaryDirectory(prefix='gbb-sgb-suite-', dir=output) as capture:
                path = Path(capture)
                (path / CAPTURE_MARKER).touch()
                (path / 'frame.ppm').write_text('temporary capture')
                evidence = output / 'gbb-sgb-suite-evidence'
                evidence.mkdir()
                clear_interrupted_captures(output)
                self.assertFalse(path.exists())
                self.assertTrue(evidence.exists())


if __name__ == '__main__':
    unittest.main()
