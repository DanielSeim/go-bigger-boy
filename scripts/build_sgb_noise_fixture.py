#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Own score passages that select DSP noise and uploaded PCM instruments."""

import struct

from build_sgb_vendor_music_fixture import assets, bank, build_cartridge, payload

CASES = {
    'solo-pcm': ((2, 2, 2), (), False),
    'solo-noise': ((3, 3, 3), (), False),
    'solo-no-sample': ((3, 3, 3), (), True),
    'solo-switch': ((3, 2, 4), (), False),
    'paired-switch': ((3, 2, 4), (2, 4, 2), False),
    'paired-rates': ((3, 4, 3), (4, 3, 4), True),
}
NOISE_DESCRIPTORS = {
    'zero-tuning': (2, 0),
    'zero-rate': (0, 0x1000),
    'zero-rate-tuning': (0, 0),
}
CASES.update(dict.fromkeys(NOISE_DESCRIPTORS, CASES['solo-no-sample']))
SETUP = (0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96, 16, 127)
PLAY = bytes((0x41, 0, 0, 0, 1))


def build(case):
    lead, peer, omit_sample = CASES[case]
    score = bytearray(bank(echo=False))
    score[0x60:0xc0] = bytes(96)
    struct.pack_into('<H', score, 0x26, 0x2b90 if peer else 0)
    for channel, instruments in enumerate((lead, peer)):
        if not instruments:
            continue
        notes = (0x98, 0x9a, 0x9b) if channel == 0 else (0xa4, 0xa5, 0xa6)
        events = bytearray(SETUP)
        for instrument, note in zip(instruments, notes):
            events.extend((0xe0, instrument, note))
        events.extend((1, 0xc9, 0))
        start = 0x60 + 48 * channel
        score[start:start + len(events)] = events
    catalog = []
    if any(instrument > 2 for instrument in (*lead, *peer)):
        rate, tuning = NOISE_DESCRIPTORS.get(case, (2, 0x1000))
        catalog.append((0x4c42, bytes((0x80 | rate, 0x8e, 0xaf, 0, tuning >> 8, tuning & 255,
                                      0x87, 0x8e, 0xaf, 0, 0x10, 0))))
    if not omit_sample:
        catalog.extend(assets())
    return build_cartridge((payload(((0x2b00, score), *catalog)),), ((35, PLAY, None),))
