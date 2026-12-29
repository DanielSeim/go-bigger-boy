#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate or check authored scores spanning earlier counted repeats."""

import argparse
import hashlib
import json
from pathlib import Path

from build_sgb_vendor_music_fixture import (
    COMPACT_REPEAT_COUNT, WIDE_CROSS_LARGE_COUNTS,
    EXTENDED_REPEAT_COUNT, FULL_PLANE_REPEAT_COUNT,
    WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_FOUR_CASE, WIDE_CROSS_FULL_CASE, WIDE_CROSS_READ_BUDGET_CASE,
    WIDE_CROSS_EXTENDED_CASE, WIDE_CROSS_FULL_PLANE_CASE, WIDE_CROSS_VERBOSE_CASE,
    cross_four_counted_score,
)


PITCHES = (1068, 1348, 1800, 1908, 2020, 2140, 2268, 2404, 2548)
INTRO = (0,) * 318 + (1, 2)
CYCLE = (1, 2, 1, 2, 3, 4, 3, 4, 5, 6, 5, 6, 7, 8, 2)


def crossing_cycle(repeat_count):
    return CYCLE[:-3] + tuple(
        note for repeat in range(3, repeat_count)
        for note in ((3, 4, 3, 4) if repeat % 2 else (5, 6, 5, 6))
    ) + CYCLE[-3:]


FULL_HISTORY_CYCLE = crossing_cycle(18)
COMPACT_HISTORY_CYCLE = crossing_cycle(COMPACT_REPEAT_COUNT)
HISTORY_CYCLES = {WIDE_CROSS_FOUR_CASE: CYCLE, WIDE_CROSS_FULL_CASE: FULL_HISTORY_CYCLE,
                  WIDE_CROSS_COMPACT_CASE: COMPACT_HISTORY_CYCLE, WIDE_CROSS_READ_BUDGET_CASE: crossing_cycle(27),
                  WIDE_CROSS_EXTENDED_CASE: crossing_cycle(EXTENDED_REPEAT_COUNT),
                  WIDE_CROSS_FULL_PLANE_CASE: crossing_cycle(FULL_PLANE_REPEAT_COUNT),
                  WIDE_CROSS_VERBOSE_CASE: crossing_cycle(FULL_PLANE_REPEAT_COUNT),
                  **{case: crossing_cycle(count) for case, count in WIDE_CROSS_LARGE_COUNTS.items()}}


def build(*, pitch_control=False, full_history=False):
    case = WIDE_CROSS_FULL_CASE if full_history else WIDE_CROSS_FOUR_CASE
    return cross_four_counted_score(case, pitch_control=pitch_control)


def verify_pitch_control(keyons):
    observed = [(mask, len(voices), voices.get(2, voices.get('2'))) for _, mask, voices in keyons]
    if observed != [(4, 1, pitch) for pitch in PITCHES[-2:]]:
        raise ValueError(f'expected the two high voice-2 pitches, got {observed}')


def verify(keyons, *, intro=INTRO, cycle=CYCLE):
    if len(keyons) < len(intro) + 2 * len(cycle):
        raise ValueError(f'expected at least two complete repeat cycles, got {len(keyons)} key-ons')
    for index, (_, mask, voices) in enumerate(keyons):
        note = intro[index] if index < len(intro) else cycle[(index - len(intro)) % len(cycle)]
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
    witness = parser.add_mutually_exclusive_group()
    witness.add_argument('--pitch-control', action='store_true',
                         help='build or verify the two high notes as a short linear score')
    witness.add_argument('--full-history', action='store_true',
                         help='exercise all 18 retained repeat intervals')
    args = parser.parse_args()
    try:
        if args.build:
            image = build(pitch_control=args.pitch_control, full_history=args.full_history)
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
                verify(keyons, cycle=FULL_HISTORY_CYCLE if args.full_history else CYCLE)
            print(f'{len(keyons)} matching voice-2 key-ons')
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'SGB four-command witness: {error}\n')


if __name__ == '__main__':
    main()
