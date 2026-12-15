#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the open SPC700 IPL in a disposable ares v147 AMD64 executable."""

import argparse
import hashlib
from pathlib import Path

from check_sgb_portable_suite import verify_inventory


# Debian package ares_147+dfsg-3_amd64.deb. Offsets refer to its ELF files.
IPL_SLOTS = {
    '1fa0db27109a1531de5d80f36132100be42745ccc78a0c2e9d496934ef438323': 0xB49540,
    'a2ba49f7921207daf39ca49ee2fdc33f7724ed10195960c1490924f52f7ec5aa': 0xB40760,
}
BUILTIN_IPL_SHA256 = 'c95f88b299030d5afa55b1031e2b5ef2dff650c4b4e6bb6f8b1359436521278f'


def patch_ipl(executable, ipl):
    offset = IPL_SLOTS.get(hashlib.sha256(executable).hexdigest())
    if offset is None:
        raise ValueError('unsupported ares executable; expected Debian v147+dfsg-3 AMD64')
    if len(ipl) != 64 or ipl[-2:] != b'\xC0\xFF':
        raise ValueError('expected a 64-byte open SPC700 IPL with vector $FFC0')
    old = executable[offset:offset + 64]
    if hashlib.sha256(old).hexdigest() != BUILTIN_IPL_SHA256 or executable.count(old) != 1:
        raise ValueError('expected exactly one original IPL in the verified resource slot')
    if ipl == old:
        raise ValueError('the supplied IPL is the original embedded image')
    return executable[:offset] + ipl + executable[offset + 64:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ares', type=Path, help='supported ares-simd or ares-no-simd executable')
    parser.add_argument('suite', type=Path, help='verified portable suite containing spc700.rom')
    parser.add_argument('output', type=Path, help='new local executable path')
    args = parser.parse_args()
    try:
        verify_inventory(args.suite)
        original = args.ares.read_bytes()
        ipl = (args.suite / 'spc700.rom').read_bytes()
        patched = patch_ipl(original, ipl)
        with args.output.open('xb') as destination:
            destination.write(patched)
        args.output.chmod(0o700)
        for label, data in (('ares input', original), ('replacement IPL', ipl), ('ares output', patched)):
            print(f'{hashlib.sha256(data).hexdigest()}  {label}')
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f'ares IPL preparation failed: {error}\n')


if __name__ == '__main__':
    main()
