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
RELEASE_CASES = {
    'release-envelope-rest': ('envelope', True),
    'release-envelope-gate': ('envelope', False),
    'release-slide-rest': ('slide', True),
    'release-slide-gate': ('slide', False),
    'release-combined-rest': ('combined', True),
    'release-combined-gate': ('combined', False),
}


def build(case, *, paired):
    score = bytearray(bank(echo=False))
    score[0x60:0xc0] = bytes(96)
    setup = (0xe0, 2, 0xe1, 10, 0xe5, 160, 0xed, 127, 0xe7, 96)
    modulation = (0xe3, 0, 15, 32) if case.startswith('vibrato') else ()
    if case in RELEASE_CASES:
        effect, rest = RELEASE_CASES[case]
        shape = (0xf1, 1, 16, 12) if effect != 'slide' else ()
        slide = (0xf9, 1, 12, 0x9c) if effect != 'envelope' else ()
        note_length, gate = (4, 127) if rest else (36, 0x0f)
        continuation = (32, 127, 0xc9) if rest else ()
        events = (*shape, note_length, gate, 0x98, *slide, *continuation)
    else:
        event, duration, interposed = CASES[case]
        slide = (0xf9, 1, duration, 0xa4) if duration is not None else ()
        events = (*modulation, 12, 127, 0x98, 24, 127, event, *interposed, *slide)
    track = bytes((*setup, *events, 16, 127, 0x9a, 0))
    score[0x60:0x60 + len(track)] = track
    if paired:
        offset, duration = (0xa0, 96) if modulation or case in RELEASE_CASES else (0x90, 80)
        struct.pack_into('<H', score, 0x26, 0x2b00 + offset)
        peer = bytes((*setup, duration, 127, 0xa0, 0))
        score[offset:offset + len(peer)] = peer
    catalog = assets() if modulation else ()
    return build_cartridge((payload(((0x2b00, score), *catalog)),),
                           ((35, bytes((0x41, 0, 0, 0, 1)), None),))
