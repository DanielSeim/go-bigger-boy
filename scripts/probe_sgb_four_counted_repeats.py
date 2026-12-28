#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate or check the authored score spanning three earlier counted repeats."""

import argparse
import hashlib
import json
from pathlib import Path

from build_sgb_vendor_music_fixture import (
    WIDE_CROSS_FOUR_CASE, cross_four_counted_score,
)


PITCHES = (1068, 1348, 1800, 1908, 2020, 2140, 2268, 2404, 2548)
INTRO = (0,) * 318 + (1, 2)
CYCLE = (1, 2, 1, 2, 3, 4, 3, 4, 5, 6, 5, 6, 7, 8, 2)


def build(*, pitch_control=False):
    return cross_four_counted_score(WIDE_CROSS_FOUR_CASE, pitch_control=pitch_control)


def verify_pitch_control(keyons):
    observed = [(mask, len(voices), voices.get(2, voices.get('2'))) for _, mask, voices in keyons]
    if observed != [(4, 1, pitch) for pitch in PITCHES[-2:]]:
        raise ValueError(f'expected the two high voice-2 pitches, got {observed}')


def verify(keyons):
    if len(keyons) < len(INTRO) + 2 * len(CYCLE):
        raise ValueError(f'expected at least two complete repeat cycles, got {len(keyons)} key-ons')
    for index, (_, mask, voices) in enumerate(keyons):
        note = INTRO[index] if index < len(INTRO) else CYCLE[(index - len(INTRO)) % len(CYCLE)]
        expected = PITCHES[note]
        pitch = voices.get(2, voices.get('2'))
        # The linear control independently establishes the two high notes
        # on both boards. The remaining scale keeps its observed tolerance.
        tolerance = 0 if note in (7, 8) else 5
        if mask != 4 or len(voices) != 1 or pitch is None or abs(pitch - expected) > tolerance:
            raise ValueError(f'key-on {index + 1}: expected voice 2 at {expected}, got {voices} / {mask:#04x}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--build', type=Path, help='new Game Boy cartridge file')
    mode.add_argument('--verify', type=Path, help='bounded Mesen CSV or native score JSON')
    parser.add_argument('--pitch-control', action='store_true',
                        help='build or verify the two high notes as a short linear score')
    args = parser.parse_args()
    try:
        if args.build:
            image = build(pitch_control=args.pitch_control)
            with args.build.open('xb') as output:
                output.write(image)
            print(f'{hashlib.sha256(image).hexdigest()}  {args.build}')
        else:
            if args.verify.suffix == '.csv':
                from check_sgb_late_voice_mesen import observe

                keyons = observe(args.verify)
            else:
                keyons = json.loads(args.verify.read_text())['keyons']
            if args.pitch_control:
                verify_pitch_control(keyons)
            else:
                verify(keyons)
            print(f'{len(keyons)} matching voice-2 key-ons')
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'SGB four-command witness: {error}\n')


if __name__ == '__main__':
    main()
