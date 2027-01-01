#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned trailing shared controls before, on and after a ready track end."""

import struct

from build_sgb_score_order_fixture import bank
from build_sgb_song_selection_fixture import build_cartridge


POSITIONS = ('control', 'before', 'ending', 'clipped')
CONTROLS = {
    'tempo': (0xE7, 48),
    'gain': (0xE5, 80),
    'echo': (0xF5, 0x04, 0x20, 0x30),
    'echo-ring': (0xF7, 2, 32, 0),
    'echo-off': (0xF6,),
    'echo-disable': (0xF6,),
    'echo-resize': (0xF7, 2, 32, 0),
}
ECHO_ORDERS = {
    'echo-send-disable-same': ((0xF5, 0x04, 0x20, 0x30, 0xF6), ()),
    'echo-disable-send-same': ((0xF6, 0xF5, 0x04, 0x20, 0x30), ()),
    'echo-send-disable-split': ((0xF5, 0x04, 0x20, 0x30), (0xF6,)),
    'echo-disable-send-split': ((0xF6,), (0xF5, 0x04, 0x20, 0x30)),
}
ECHO_RESIZES = {
    'echo-resizes-before': ((0xF7, 4, 32, 0, 0xF7, 2, 64, 0), ()),
    'echo-resizes-ending': ((), (0xF7, 4, 32, 0, 0xF7, 2, 64, 0)),
    'echo-resizes-split': ((0xF7, 4, 32, 0), (0xF7, 2, 64, 0)),
    'echo-resizes-clipped': ((), (0xF7, 4, 32, 0, 0xF7, 2, 64, 0)),
}
ECHO_ORDER_SETTLED = 'echo-send-disable-split-settled'
ECHO_ORDERS_SETTLED = tuple(f'{case}-settled' for case in ECHO_ORDERS)
ECHO_DISABLE_SETTLED = 'echo-disable-before-settled'
ECHO_DISABLE_CATALOG = 'echo-disable-before-catalog'
CASES = (tuple(f'{control}-{position}' for control in CONTROLS for position in POSITIONS)
         + tuple(ECHO_ORDERS) + tuple(ECHO_RESIZES)
         + ECHO_ORDERS_SETTLED + (ECHO_DISABLE_SETTLED, ECHO_DISABLE_CATALOG))


def build(case):
    catalog = case == ECHO_DISABLE_CATALOG
    if catalog:
        case = ECHO_DISABLE_SETTLED
    settled = case in ECHO_ORDERS_SETTLED or case == ECHO_DISABLE_SETTLED
    case = case.removesuffix('-settled') if settled else case
    control, _, position = case.rpartition('-')
    echo_order = ECHO_ORDERS.get(case) or ECHO_RESIZES.get(case)
    if echo_order is None and (control not in CONTROLS or position not in POSITIONS):
        raise ValueError(f'unknown boundary control case: {case}')
    data = bytearray(bank(127, 'end-2-note' if position == 'clipped' else 'end-3-note'))
    for channel, offset in ((2, 0x2F1), (3, 0x4F5)):
        prefix = (0xE0, 2, 0xE1, 10, 0xED, 127)
        if channel == 2:
            prefix += (0xE5, 160, 0xE7, 96)
            if control == 'echo-off':
                prefix += (0xF7, 1, 32, 0, 0xF5, 0x0C, 16, 24)
        target = 2 if position == 'before' else 3
        if echo_order is not None:
            tail = echo_order[channel - 2]
        else:
            tail = CONTROLS[control] if channel == target and position != 'control' else ()
        ending = 2 if position == 'clipped' else 3
        peer = (8, 127, 0xA0) if channel != ending else ()
        # Enable a real ring on the first shared event while keeping the
        # two original cartridge sequences available under their old names.
        ring = ((0xF7, 1, 32, 0, 0xF5, 0x0C, 0x20, 0xE8)
                if channel == 2 and (echo_order is not None or control in ('echo-disable', 'echo-resize'))
                else ())
        stream = bytes((*prefix, *ring, 16, 127, 0x98, 0x99, *tail, *peer, 0))
        data[offset:offset + len(stream)] = stream
    payload = struct.pack('<HH', len(data), 0x2B00) + data
    if catalog:
        # These sources are copied even if the song uses resident instruments.
        # Slots 4 and 7 cover the old handler and mute entry points.
        sample_address = 0x4DB0
        pointer = struct.pack('<HH', sample_address, sample_address)
        patch = bytes((7, 0x8F, 0x6F, 0x40, 6, 0))
        for address, record in ((0x4B10, pointer), (0x4B1C, pointer),
                                (0x4C5A, patch),
                                (sample_address, bytes.fromhex('a3 33 33 33 33 dd dd dd dd'))):
            payload += struct.pack('<HH', len(record), address) + record
    payload += struct.pack('<HH', 0, 0x0400)
    return build_cartridge(payload + bytes(4096 - len(payload)), (1,),
                           wait_frames=96 if settled else 16)
