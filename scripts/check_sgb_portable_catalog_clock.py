#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify uploaded score timing against pinned black-box DSP measurements."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from check_sgb_portable_suite import verify_inventory
from probe_sgb_score_gates import compare, verify


REFERENCE = (Path(__file__).resolve().parents[1] /
             'tests/fixtures/sgb/portable/paired-catalog-clock.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('suite', type=Path, help='portable firmware suite with fixtures')
    parser.add_argument('output', type=Path, help='fresh observation report')
    parser.add_argument('--reference', type=Path, default=REFERENCE,
                        help='pinned score gate observations (default: paired catalog startup)')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        suite = args.suite.resolve()
        verify_inventory(suite)
        reference_bytes = args.reference.read_bytes()
        reference = json.loads(reference_bytes)
        cases = reference.get('observations')
        if (reference.get('format') != 'gbb-sgb-score-gates-v1' or
                not isinstance(cases, list) or not cases):
            raise ValueError('invalid score gate reference format')
        observed, failed = [], 0
        # compare() checks the saved report's board, score and cartridge
        # SHA-256 before running a candidate. It accepts the same fixture
        # description here without needing any caller-owned images.
        for case in cases:
            result = compare(args.trace.resolve(), case, suite, case['case'], case['model'],
                             case['tracks'], tempo=case['tempo'],
                             leading_rest=case.get('leading_rest', 0),
                             resident=case.get('instrument') == 'resident' and 'upload' not in case,
                             aligned=case.get('peer') == 'aligned',
                             combined=case.get('upload') == 'combined',
                             spare_asset=case.get('upload') == 'spare-asset')
            try:
                verify(result)
                result['status'] = 'pass'
            except ValueError as error:
                result['status'] = 'fail'
                result['failure'] = str(error)
                failed += 1
            observed.append(result)
        with args.output.open('x') as stream:
            json.dump({'reference_sha256': hashlib.sha256(reference_bytes).hexdigest(),
                       'cases': observed, 'failed': failed}, stream, indent=2)
            stream.write('\n')
        label = 'paired startup' if args.reference == REFERENCE else 'score timing'
        print(f'{len(observed) - failed}/{len(observed)} {label} cases passed')
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'catalog clock check failed: {error}\n')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
