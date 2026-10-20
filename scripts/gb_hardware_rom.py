#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Strict headers for owned 32-KiB CGB-only, ROM-only hardware witnesses.

The standard interoperability logo is the same header data already used in
src/cartridge.cpp and cartridge mapper tests. No boot-ROM code is used.
Checksums alone deliberately do not imply a bootable cartridge.
"""

LOGO = bytes.fromhex(
    'ce ed 66 66 cc 0d 00 0b 03 73 00 83 00 0c 00 0d '
    '00 08 11 1f 88 89 00 0e dc cc 6e e6 dd dd d9 99 '
    'bb bb 67 63 6e 0e ec cc dd dc 99 9f bb b9 33 3e')
ROM_SIZE = 32768
ENTRY = bytes.fromhex('c3 50 01 00')


def header(title):
    encoded = title.encode('ascii')
    if not 1 <= len(encoded) <= 11 or any(v < 32 or v > 90 for v in encoded):
        raise ValueError('hardware title must be 1..11 printable uppercase ASCII bytes')
    data = bytearray(80)
    data[:4] = ENTRY
    data[4:52] = LOGO
    data[52:52 + len(encoded)] = encoded
    data[63:67] = b'GBB2'
    data[67] = 0xc0
    # No license claim, SGB support, mapper, SRAM or ROM banking.
    data[74] = 1  # Destination: overseas.
    data[76] = 2  # Owned witness revision, not an accuracy expectation.
    value = 0
    for byte in data[52:77]:
        value = (value - byte - 1) & 255
    data[77] = value
    return bytes(data)


def checksums(image):
    if len(image) != ROM_SIZE:
        raise ValueError('hardware ROM must be exactly 32 KiB')
    data = bytearray(image)
    value = 0
    for byte in data[0x134:0x14d]:
        value = (value - byte - 1) & 255
    data[0x14d] = value
    data[0x14e:0x150] = bytes(2)
    data[0x14e:0x150] = (sum(data) & 65535).to_bytes(2, 'big')
    return bytes(data)


def validate(image, title):
    if len(image) != ROM_SIZE or image[0x148] != 0:
        raise ValueError('incorrect ROM size or declared size code')
    if image[0x104:0x134] != LOGO:
        raise ValueError('invalid Nintendo cartridge-header logo')
    if image[0x100:0x104] != ENTRY:
        raise ValueError('entry point must execute JP $0150 with reserved byte zero')
    if image[0x143] != 0xc0 or image[0x147] != 0 or image[0x149] != 0:
        raise ValueError('expected CGB-only ROM-only cartridge without SRAM')
    value = 0
    for byte in image[0x134:0x14d]:
        value = (value - byte - 1) & 255
    if image[0x14d] != value:
        raise ValueError('incorrect cartridge header checksum')
    if image[0x14e:0x150] != ((sum(image[:0x14e]) + sum(image[0x150:])) & 65535).to_bytes(2, 'big'):
        raise ValueError('incorrect global ROM checksum')
    if image[0x100:0x14e] != header(title)[:78]:
        raise ValueError('hardware header metadata overwritten')
    if image[0x150:0x154] != bytes.fromhex('f3 31 fe ff'):
        raise ValueError('missing executable test entry (DI; LD SP,$FFFE)')
    return dict(rom_size=True, logo=True, entry_point=True, cgb_flag=True,
                cartridge_type=True, header_checksum=True, global_checksum=True,
                executable_entry=True, header_preserved=True)


def finalize(image, title):
    data = bytearray(image)
    if len(data) != ROM_SIZE:
        raise ValueError('hardware ROM must be exactly 32 KiB')
    data[0x100:0x150] = header(title)
    result = checksums(data)
    validate(result, title)
    return result
