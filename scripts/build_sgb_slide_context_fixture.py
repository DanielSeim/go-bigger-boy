#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score slides attached to a tie or rest, with adjacent placement controls."""

import struct

from build_sgb_vendor_music_fixture import assets, bank, build_cartridge, payload

CASES = {
    'tie': (0xc8, 6, ()),
    'rest': (0xc9, 6, ()),
    'tie-zero': (0xc8, 0, ()),
    'rest-zero': (0xc9, 0, ()),
    'pan-between': (0xc8, 6, (0xe1, 13)),
    'gain-between': (0xc9, 6, (0xed, 90)),
    'vibrato': (0xc8, 6, ()),
    'vibrato-control': (0xc8, None, ()),
}


def build(case, *, paired):
    event, duration, interposed = CASES[case]
    score = bytearray(bank(echo=False))
    score[0x60:0xc0] = bytes(96)
    setup = (0xe0, 2, 0xe1, 10, 0xe5, 160, 0xed, 127, 0xe7, 96)
    modulation = (0xe3, 0, 15, 32) if case.startswith('vibrato') else ()
    slide = (0xf9, 1, duration, 0xa4) if duration is not None else ()
    track = bytes((*setup, *modulation, 12, 127, 0x98, 24, 127, event,
                   *interposed, *slide, 16, 127, 0x9a, 0))
    score[0x60:0x60 + len(track)] = track
    if paired:
        offset, duration = (0xa0, 96) if modulation else (0x90, 80)
        struct.pack_into('<H', score, 0x26, 0x2b00 + offset)
        peer = bytes((*setup, duration, 127, 0xa0, 0))
        score[offset:offset + len(peer)] = peer
    catalog = assets() if modulation else ()
    return build_cartridge((payload(((0x2b00, score), *catalog)),),
                           ((35, bytes((0x41, 0, 0, 0, 1)), None),))
