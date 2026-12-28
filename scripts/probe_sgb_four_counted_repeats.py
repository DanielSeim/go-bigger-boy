#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate or check the authored score spanning three earlier counted repeats."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

from build_sgb_vendor_music_fixture import build_cartridge, payload
from check_sgb_late_voice_mesen import observe


PRELUDE = 318
PHRASES = [0] * PRELUDE + [
    1, 2, (2, PRELUDE), 3, 4, (1, PRELUDE + 3),
    5, 6, (1, PRELUDE + 6), 7, 8, (3, PRELUDE + 1), 9, None,
]
NOTE_CODES = (0x98, 0x9C, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0xA8)
PITCHES = (1068, 1348, 1800, 1908, 2020, 2140, 2268, 2404, 2548)
INTRO = (0,) * PRELUDE + (1, 2)
CYCLE = (1, 2, 1, 2, 3, 4, 3, 4, 5, 6, 5, 6, 7, 8, 2)


def build():
    base = 0x2B00
    phrase_start = 0x20
    score = bytearray(phrase_start + 2 * sum(2 if isinstance(word, tuple) else 1 for word in PHRASES))
    struct.pack_into('<H', score, 0, base + phrase_start)
    tables = []
    for pitch in NOTE_CODES:
        address = base + len(score)
        tables.append(address)
        score.extend(struct.pack('<8H', 0, 0, address + 16, 0, 0, 0, 0, 0))
        score.extend((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, 96, 3, 127, pitch, 0))

    addresses = []
    cursor = phrase_start
    for word in PHRASES:
        addresses.append(base + cursor)
        cursor += 4 if isinstance(word, tuple) else 2
    cursor = phrase_start
    for word in PHRASES:
        if isinstance(word, tuple):
            count, target = word
            struct.pack_into('<HH', score, cursor, count, addresses[target])
            cursor += 4
        else:
            struct.pack_into('<H', score, cursor, 0 if word is None else tables[word])
            cursor += 2
    return build_cartridge((payload(((base, score),)),), ((35, b'\x41\0\0\0\1', None),))


def verify(keyons):
    if len(keyons) < len(INTRO) + 2 * len(CYCLE):
        raise ValueError(f'expected at least two complete repeat cycles, got {len(keyons)} key-ons')
    for index, (_, mask, voices) in enumerate(keyons):
        note = INTRO[index] if index < len(INTRO) else CYCLE[(index - len(INTRO)) % len(CYCLE)]
        expected = PITCHES[note]
        pitch = voices.get(2, voices.get('2'))
        if mask != 4 or len(voices) != 1 or pitch is None or abs(pitch - expected) > 5:
            raise ValueError(f'key-on {index + 1}: expected voice 2 at {expected}, got {voices} / {mask:#04x}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--build', type=Path, help='new Game Boy cartridge file')
    mode.add_argument('--verify', type=Path, help='bounded Mesen CSV or native score JSON')
    args = parser.parse_args()
    try:
        if args.build:
            image = build()
            with args.build.open('xb') as output:
                output.write(image)
            print(f'{hashlib.sha256(image).hexdigest()}  {args.build}')
        else:
            keyons = (observe(args.verify) if args.verify.suffix == '.csv'
                      else json.loads(args.verify.read_text())['keyons'])
            verify(keyons)
            print(f'{len(keyons)} matching voice-2 key-ons')
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'SGB four-command witness: {error}\n')


if __name__ == '__main__':
    main()
