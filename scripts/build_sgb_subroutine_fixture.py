#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build owned songs isolating finite subroutine repetition and return."""
import argparse
import hashlib
from pathlib import Path
import struct
from build_sgb_song_selection_fixture import build_cartridge

CASES = {'once': 1, 'twice': 2, 'thrice': 3}
ZERO_CALL_CASES = ('call-zero', 'call-zero-paired', 'call-zero-tie')


def score_payload(case='once'):
    if case not in CASES:
        raise ValueError('unknown subroutine fixture case')
    bank = bytearray(64)
    struct.pack_into('<H', bank, 0, 0x2B10)
    struct.pack_into('<HH', bank, 16, 0x2B14, 0)
    struct.pack_into('<H', bank, 24, 0x2B24)  # Pattern channel 2 only.
    # Caller sets controls, calls $2B40, then plays a distinguishable continuation
    # without setting duration/articulation: those come from the callee.
    bank[36:53] = bytes((0xE0,2,0xE1,10,0xE5,160,0xED,127,0xE7,96,
                         0xEF,0x40,0x2B,CASES[case],0xA4,0x98,0))
    bank.extend((16,0x7F,0x98,0x99,0))
    data = struct.pack('<HH',len(bank),0x2B00) + bank + struct.pack('<HH',0,0x0400)
    return data + bytes(4096-len(data))


def build(case='once'):
    return build_cartridge(score_payload(case),(1,))


def build_zero_call(case):
    if case not in ZERO_CALL_CASES:
        raise ValueError('unknown zero-count subroutine case')
    source = score_payload('once')
    size, address = struct.unpack_from('<HH', source)
    bank = bytearray(source[4:4 + size])
    bank[0x31] = 0
    if case == 'call-zero-paired':
        struct.pack_into('<H', bank, 0x1A, 0x2B50)
        bank.extend(bytes(0x50 - len(bank)))
        bank.extend((0xE0, 2, 0xE1, 10, 0xED, 127, 64, 0x7F, 0xA0, 0))
    if case == 'call-zero-tie':
        # Hold the caller's first note through the callee's leading tie.
        # The notes following EF remain distinct from all callee notes.
        bank[0x2E:0x38] = bytes((16, 0x7F, 0x98, 0xEF, 0x40, 0x2B, 0, 0xA4, 0x98, 0))
        bank[0x42] = 0xC8
    transfer = struct.pack('<HH', len(bank), address) + bank + struct.pack('<HH', 0, 0x0400)
    return build_cartridge(transfer.ljust(4096, b'\0'), (1,))


def build_nested(*, recursive=False):
    payload = score_payload('twice')
    size, address = struct.unpack_from('<HH', payload)
    bank = bytearray(payload[4:4 + size])
    bank.extend(bytes(0x58 - len(bank)))
    # The outer call plays one note before calling the two-note phrase.
    # Its original repeat count and return address are still distinguishable.
    bank[0x40:0x48] = bytes((16, 0x7F, 0x98, 0xEF, 0x40 if recursive else 0x50, 0x2B, 2, 0))
    bank[0x50:0x53] = bytes((0x99, 0x9A, 0))
    transfer = struct.pack('<HH', len(bank), address) + bank + struct.pack('<HH', 0, 0x0400)
    return build_cartridge(transfer.ljust(4096, b'\0'), (1,))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=(*CASES, *ZERO_CALL_CASES),default='once')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        image=build_zero_call(args.case) if args.case in ZERO_CALL_CASES else build(args.case)
        with args.output.open('xb') as output:
            output.write(image)
    except (OSError,ValueError) as error:
        parser.error(str(error))
    print(f'Original subroutine fixture: {hashlib.sha256(image).hexdigest()}')


if __name__=='__main__':
    main()
