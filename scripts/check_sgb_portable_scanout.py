#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check portable SGB1 PAL scanout across the Select-release boundary."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from check_sgb_portable_libretro import BUTTONS, Harness, WIDTH, verify_picture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    firmware = (args.suite / 'sgb1.sfc').resolve()
    cartridge = (args.suite / 'viewport.gb').resolve()
    if firmware.read_bytes()[0x7FD9] != 2:
        parser.error('the reproduction requires the SGB1 PAL image')
    harness = Harness(args.core.resolve(), output)
    mismatches = []
    harness.core.retro_init()
    try:
        harness.load(firmware, cartridge)
        try:
            if harness.core.retro_get_region() != 1:
                raise ValueError('the core did not select PAL timing')
            harness.exercise(output, 1, 'cold', 150)
            for button in BUTTONS:
                harness.exercise(output, 1, f'{button}-pressed', 32, button)
                harness.exercise(output, 1, f'{button}-released', 20, verifier=lambda _: None)
                # Observe later frames independently of the gameplay test
                # window, so a transient mismatch cannot look persistent.
                previous = 0
                intervals = (0, 1, 2, 3, 4, 8, 16, 32) if button == 'select' else (0,)
                for interval in intervals:
                    if interval:
                        harness.exercise(output, 1, f'{button}-released-plus-{interval}',
                                         interval - previous, verifier=lambda _: None)
                        name = f'{button}-released-plus-{interval}'
                    else:
                        name = f'{button}-released'
                    previous = interval
                    rgb = (output / f'{name}.ppm').read_bytes().split(b'\n', 3)[3]
                    try:
                        verify_picture(rgb, 1)
                    except ValueError as error:
                        mismatches.append({'capture': name, 'observation': str(error)})
                if button == 'select':
                    break
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()
    report = {'board': 'sgb1', 'region': 'pal', 'width': WIDTH,
              'checkpoints': sorted(path.stem for path in output.glob('*-releas*.ppm')),
              'mismatches': mismatches,
              'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (args.core, firmware, cartridge)}}
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return bool(mismatches)


if __name__ == '__main__':
    sys.exit(main())
