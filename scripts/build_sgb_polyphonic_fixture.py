#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned scores for sparse groups, eight voices and a malformed clipped tail."""

import struct

from build_sgb_vendor_music_fixture import build_cartridge, payload

VOICES = {'outer': (0, 7), 'middle': (1, 5), 'all': tuple(range(8))}


def build(case):
    voices = VOICES['all' if case == 'invalid' else case]
    bank = bytearray(0x140)
    struct.pack_into('<H', bank, 0, 0x2B10)
    struct.pack_into('<HHH', bank, 0x10, 0x2B20, 0x2B30, 0)
    for pattern in range(2):
        for index, voice in enumerate(voices):
            track = 0x40 + pattern * 0x80 + index * 16
            struct.pack_into('<H', bank, 0x20 + pattern * 16 + voice * 2, 0x2B00 + track)
            events = bytes((0xE0, 2, 0xE1, 10, 0xED, 127))
            if index == 0 and pattern == 0:
                events += bytes((0xE5, 160, 0xE7, 96))
            if pattern == 0:
                events += bytes((8 if index % 2 == 0 else 12, 127, 0x98 + voice,
                                 16, 0xFF if case == 'invalid' and voice == 7 else 0x99 + voice, 0))
            else:
                events += bytes((16, 127, 0xA0 + voice, 0))
            bank[track:track + len(events)] = events
    return build_cartridge((payload(((0x2B00, bytes(bank)),)),),
                           ((35, bytes((0x41, 0, 0, 0, 1)), None),))
