#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the DSP pitch trajectory of a standalone F9 on authored scores."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import struct

from build_sgb_vendor_music_fixture import assets, bank, build_cartridge, payload
from check_sgb_slide_context import measure


# Start, target, delay, duration, tempo, channel transpose, fine tune, tuning.
CASES = {
    'two-octaves-up': (0x98, 0xb0, 0, 8, 96, 0, 0, 1024),
    'two-octaves-down': (0xb0, 0x98, 0, 8, 96, 0, 0, 1024),
    'one-semitone-delayed': (0x98, 0x99, 2, 7, 96, 0, 0, 1024),
    'thirteen-semitones': (0x97, 0xa4, 0, 5, 77, 0, 0, 1024),
    'tuned-fast-up': (0x9a, 0xb2, 1, 13, 192, -5, 57, 1536),
    'tuned-down': (0xa2, 0x8b, 1, 9, 96, 7, 192, 1152),
    'from-zero-pitch': (0x80, 0x98, 0, 8, 96, -1, 0, 1024),
    'upper-octave': (0xb8, 0xc0, 0, 3, 96, 12, 53, 1024),
}
PAIRED_CASES = ('two-octaves-up', 'two-octaves-down', 'tuned-fast-up', 'tuned-down')


def build(case, *, paired):
    note, target, delay, duration, tempo, transpose, fine, tuning = CASES[case]
    setup = (0xe0, 2, 0xe1, 10, 0xe5, 160, 0xed, 127, 0xe7, tempo)
    score = bytearray(bank(echo=False))
    score[0x60:0xd0] = bytes(112)
    lead = bytes((*setup, 0xea, transpose & 255, 0xf4, fine, 48, 127, note,
                  0xf9, delay, duration, target, 16, 127, 0x9a, 0))
    score[0x60:0x60 + len(lead)] = lead
    if paired:
        struct.pack_into('<H', score, 0x26, 0x2ba0)
        peer = bytes((*setup, 96, 127, 0xa0, 0))
        score[0xa0:0xa0 + len(peer)] = peer
    uploads = (payload(((0x2b00, score),)),)
    requests = ()
    if tuning != 1024:
        uploads += (payload(assets(descriptor=(2, 255, 224, 184, tuning >> 8, tuning & 255))),)
        requests = ((6, bytes((0x49,)), 1),)
    return build_cartridge(uploads, (*requests, (35, bytes((0x41, 0, 0, 0, 1)), None)))


def ordered_writes(observed, target):
    index = 0
    for _, pitch in observed:
        if index < len(target) and pitch == target[index]:
            index += 1
    return index == len(target)


def compare(original, replacement):
    if original['cartridge_sha256'] != replacement['cartridge_sha256']:
        raise ValueError('the two captures used different test cartridges')
    keyons = [row['keyons'] for row in (original, replacement)]
    if not all(len(events) == 2 for events in keyons):
        raise ValueError('a capture missed the opening or closing key-on')
    before, after = (row['pitch_writes'] for row in (original, replacement))
    if not before or not after:
        raise ValueError('a capture missed the pitch trajectory')
    held_pairs = []
    position = 0
    actual = keyons[1][0][2][2]
    for tick, reference in before:
        while position < len(after) and after[position][0] <= tick:
            actual = after[position][1]
            position += 1
        held_pairs.append([tick, reference, actual])
    return {'same_keyon_values': [event[1:] for event in keyons[0]] == [event[1:] for event in keyons[1]],
            'same_endpoint': before[-1][1] == after[-1][1],
            'max_held_pitch_error': max(abs(expected - measured) for _, expected, measured in held_pairs),
            'held_pitch_pairs': held_pairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('reference_images', type=Path)
    parser.add_argument('portable_images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    cases = [(model, case, paired) for model in ('sgb1', 'sgb2')
             for case in CASES for paired in (False, True) if not paired or case in PAIRED_CASES]

    def observe_case(case):
        model, name, paired = case
        contents = build(name, paired=paired)
        original = measure(args.trace, args.reference_images, model, name, paired,
                           original=True, contents=contents)
        replacement = measure(args.trace, args.portable_images, model, name, paired, contents=contents)
        result = compare(original, replacement)
        if name.startswith('two-octaves'):
            anchors = (1068, 1272, 1512, 1800, 2140, 2548, 3028, 3604, 4284)
            expected = anchors[1:] if name.endswith('-up') else anchors[-2::-1]
            result['semitone_anchors'] = expected
            result['original_has_anchors'] = ordered_writes(original['pitch_writes'], expected)
            result['replacement_has_anchors'] = ordered_writes(replacement['pitch_writes'], expected)
        return {'model': model, 'case': name, 'paired': paired, 'parameters': CASES[name],
                'original': original, 'replacement': replacement, **result}

    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        rows = list(executor.map(observe_case, cases))
    args.output.write_text(json.dumps({'format': 'gbb-sgb-pitch-shape-v1', 'cases': rows}, indent=2) + '\n')
    print(f'{len(rows)} matched input and trajectory observations')


if __name__ == '__main__':
    main()
