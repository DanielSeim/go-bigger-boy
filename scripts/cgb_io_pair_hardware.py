#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned IO write-pair witnesses. Emulator predictions are never hardware oracles."""
import argparse
import hashlib
import json
from pathlib import Path

import cgb_io_stack_hardware as v1
import cgb_io_stack_result as display
import gb_hardware_rom as header

ROOT = Path(__file__).resolve().parents[1]
PAIR, HALT, MARKER = 0x01c0, 0x01bf, display.MARKER
COMMON, IRQ_TAIL, MAIN_TAIL = 0x2280, 0x2240, 0x2250
SOURCE = bytes([0x5a] * 16 + [0x6b] * 16 + [0x7c] * 16 + [0x8d] * 16)
FIELDS = display.FIELDS[:12] + ('capture_path', 'measurement_guard')
POST_FIELDS = ('vram9000', 'vram90c0', 'vram90d0')
SPECS = (('ff55', False, 'irq'), ('ff55', False, 'push'),
         ('ff55', False, 'stores'), ('ff55', False, 'word'),
         ('ff55', True, 'irq'), ('ff55', True, 'push'),
         ('lcdc', True, 'irq'), ('lcdc', True, 'push'))


def cases():
    rows = []
    for fast in (False, True):
        for family, active, method in SPECS:
            target = 0xff55 if family == 'ff55' else 0xff40
            name = f'{"double" if fast else "normal"}-{family}-{"active" if active else "inactive"}-{method}'
            rows.append(dict(name=name, id=f'{len(rows) + 1:02d}-{"D" if fast else "N"}',
                             fast=fast, family=family, active=active, method=method,
                             screen_category=f'{family.upper()} {"ON" if active else "OFF"} {method.upper()}',
                             target=target, return_pc=PAIR, irq=method == 'irq',
                             software=method != 'irq', sp=PAIR if method == 'word' else
                             target + 1 if method in ('irq', 'push') else 0xdffe,
                             expected_capture_path=0x49 if method == 'irq' else 0x4d))
    return rows


def layout(case):
    target = case['target']
    writes = [(target, 1), (target - 1, PAIR & 255)]
    if case['method'] == 'word':
        writes.reverse()
    rows = ['GBB IO PAIR V2', case['id'],
            f'{case["family"].upper()} {"ON" if case["active"] else "OFF"} {case["method"].upper()}',
            'MEASUREMENT DONE', 'FF55:00 VR:00', 'LCDC:00 KEY1:00',
            'LY:00 STAT:00', 'IF:00 IE:00', 'TIMA:00 DIV:00', 'TMA:00 TAC:00',
            'PATH GUARD:00 00', 'WRITE ORDER INFERRED',
            *[f'{i}:{address:04X}:{value:02X}' for i, (address, value) in enumerate(writes, 1)],
            'PAIR 01C0', 'POST:00 00 00', 'POST 9000 90C0 90D0', 'NO HARDWARE ORACLE']
    if len(rows) != 18 or any(len(row) > 20 for row in rows):
        raise ValueError('invalid result screen geometry')
    return rows


def rows(case, raw, post):
    # Same hexadecimal field positions as V1; names/meaning of the last two
    # cells and the post-recovery addresses are explicitly different.
    if len(raw) != 14 or len(post) != 3 or any(type(x) is not int or not 0 <= x <= 255 for x in raw + post):
        raise ValueError('invalid measurement record')
    result = [list(row.ljust(20)) for row in layout(case)]
    for index, y, x in display.PLACEMENTS:
        result[y][x:x + 2] = f'{raw[index]:02X}'
    for i, value in enumerate(post):
        result[15][5 + 3 * i:7 + 3 * i] = f'{value:02X}'
    return [''.join(row) for row in result]


def assets(case):
    font = display.base.assets(False, False, 1)[0]
    screen = b''.join(display.base.tile(row.ljust(32)) for row in layout(case))
    return font, screen


def renderer(case):
    # Reuse the already validated renderer without changing V1. Only relocate
    # its two late samples; all measurement cells remain untouched.
    code = display.program(case)
    old = bytes.fromhex('fa a0 90 ea 21 c0 fa b0 90 ea 22 c0')
    new = bytes.fromhex('fa c0 90 ea 21 c0 fa d0 90 ea 22 c0')
    if code.count(old) != 1:
        raise ValueError('review V1 renderer before changing the recovery adapter')
    return code.replace(old, new)


def sequence(case):
    # Same timer program as the established middle-phase V1 experiment.
    return bytes.fromhex('af e0 04 e0 06') + bytes((0x3e, 0xe0 if case['fast'] else 0xf0)) + bytes.fromhex('e0 05 3e 05 e0 07 76')


def parts(case):
    sp = case['sp']
    prefix = bytearray.fromhex('f3 31 fe ff c3 00 26')
    prefix += bytes((0x31, sp & 255, sp >> 8))
    prefix += bytes.fromhex('e0 0f e0 41 e0 26 e0 07')
    if case['fast']:
        prefix += bytes.fromhex('3e 01 e0 4d 10 00 00')
    prefix += bytes.fromhex('af e0 4f ea 00 90 ea 10 90 3e 20 e0 51 af e0 52 e0 54 3e 10 e0 53')
    prefix += bytes.fromhex('3e 03 e0 45 af e0 41 e0 0f 3e 04 ea ff ff 21 00 c0 01 c0 01')
    # Padding is exclusively LCD-off, before the LY wait and DIV epoch. Both
    # speeds have the same HALT successor/byte pair, unlike V1's A9/B0 pair.
    tail = bytes.fromhex('3e 91 e0 40 f0 44 fe 01 20 fa')
    tail += bytes((0x3e, 0x81, 0xe0, 0x55 if case['active'] else 0x75))
    tail += bytes.fromhex('fb 00' if case['irq'] else 'f3 00')
    timing = sequence(case)
    padding = PAIR - (0x150 + len(prefix) + len(tail) + len(timing))
    if padding < 0:
        raise ValueError('setup no longer fits the controlled return address')
    code = prefix + bytes(padding) + tail + timing
    if len(code) + 0x150 != PAIR or code[-1] != 0x76:
        raise ValueError('HALT/return-PC alignment changed')
    if case['method'] == 'push':
        code += bytes((0xc5,))  # PUSH BC, high 01 then low C0.
    elif case['method'] == 'stores':
        code += bytes.fromhex('3e 01 e0 55 3e c0 e0 54')
    elif case['method'] == 'word':
        code += bytes.fromhex('08 54 ff')  # LD [FF54],SP: C0 then 01.
    code += v1.PRIMARY + bytes((0xc3, MAIN_TAIL & 255, MAIN_TAIL >> 8))
    irq = v1.PRIMARY + bytes((0xc3, IRQ_TAIL & 255, IRQ_TAIL >> 8))
    path = lambda value: bytes((0x3e, value, 0xea, 0x30, 0xc0, 0xc3, COMMON & 255, COMMON >> 8))
    capture = bytearray()
    for register in (0x4d, 0x44, 0x41, 0x0f, 0xff, 0x05, 0x04, 0x06, 0x07):
        capture += bytes((0xf0, register, 0x22))
    capture += bytes.fromhex('fa 30 c0 22 3e a5 22 c3 00 28')
    font, screen = assets(case)
    return {0x150: bytes(code), 0x50: irq, IRQ_TAIL: path(0x49), MAIN_TAIL: path(0x4d),
            COMMON: bytes(capture), v1.STARTUP: v1.startup(), MARKER: bytes.fromhex('40 c3 00 30'),
            display.base.START: renderer(case), display.base.FONT: font,
            display.base.MAP: screen, 0x2000: SOURCE, 0x48: bytes([0xd9])}


def image(case):
    data = bytearray(header.ROM_SIZE)
    occupied = set(range(0x100, 0x150))
    for address, code in parts(case).items():
        cells = set(range(address, address + len(code)))
        if cells & occupied or address < 0 or address + len(code) > len(data):
            raise ValueError('overlapping or out-of-range ROM section')
        data[address:address + len(code)] = code
        occupied |= cells
    return header.finalize(data, 'GBBIOPAIR')


def validate_rom(data, case):
    checks = header.validate(data, 'GBBIOPAIR')
    if data != image(case):
        raise ValueError('executable/data section or unaccounted byte changed')
    if data[HALT] != 0x76 or data[PAIR - len(sequence(case)):PAIR] != sequence(case):
        raise ValueError('timing sequence or successor PC changed')
    return dict(**checks, exact_owned_image=True, fixed_pair=True, timing_sequence=True)


def validate_suite(directory):
    manifest = json.loads((directory / 'manifest.json').read_text())
    if len(manifest['roms']) != len(cases()) or manifest['physical_results_collected'] is not False:
        raise ValueError('invalid witness-only manifest')
    if {p.name for p in directory.glob('*.gbc')} != {c['name'] + '.gbc' for c in cases()}:
        raise ValueError('missing or extra ROM')
    for case, record in zip(cases(), manifest['roms']):
        data = (directory / (case['name'] + '.gbc')).read_bytes()
        if record['sha256'] != hashlib.sha256(data).hexdigest() or record['name'] != case['name']:
            raise ValueError('ROM identity mismatch')
        if any(record.get(k) != v for k, v in case.items()) or record.get('physical_expected_values') is not None:
            raise ValueError('changed experiment plan or invented physical expectation')
        if (record.get('filename') != case['name'] + '.gbc' or record.get('size') != header.ROM_SIZE or
                record.get('display_fields') != list(FIELDS) or record.get('post_addresses') != ['9000', '90C0', '90D0']):
            raise ValueError('changed capture or cartridge metadata')
        validate_rom(data, case)
    expected_sums = ''.join(f'{r["sha256"]}  {r["filename"]}\n' for r in manifest['roms'])
    if (directory / 'SHA256SUMS').read_text() != expected_sums:
        raise ValueError('checksum list differs from complete manifest')
    return manifest


def suite(directory):
    directory.mkdir(parents=True, exist_ok=False)
    records = []
    for case in cases():
        data = image(case)
        checks = validate_rom(data, case)
        name = case['name'] + '.gbc'
        (directory / name).write_bytes(data)
        records.append(dict(**case, filename=name, sha256=hashlib.sha256(data).hexdigest(),
                            size=len(data), structural_validation=checks, display_fields=list(FIELDS),
                            post_addresses=['9000', '90C0', '90D0'], written_pair_inferred='01C0',
                            physical_expected_values=None, hardware_requirement='native Nintendo CGB; revision may remain unknown',
                            completion='MEASUREMENT DONE, PATH 49 for IRQ / 4D otherwise, GUARD A5'))
    manifest = dict(schema='gbb-cgb-io-pair-hardware-v2', physical_results_collected=False, roms=records,
                    limitations=['Not cycle-equivalent between IRQ, PUSH and separate instructions',
                                 'IO bus writes are inferred from code, not externally measured',
                                 'Cannot uniquely locate a DMA read among otherwise commuting IRQ idle cycles'])
    (directory / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (directory / 'SHA256SUMS').write_text(''.join(f'{r["sha256"]}  {r["filename"]}\n' for r in records))
    template = dict(schema='gbb-cgb-io-pair-physical-v2', source='physical console - not yet collected',
                    cpu_revision='unknown', revision_evidence=None, flashcart=None, firmware=None,
                    runs=[dict(filename=r['filename'], sha256=r['sha256'], id=r['id'], cold_launch=None,
                               logo_seen=None, measurement_done=None, photo=None, observed={k: None for k in FIELDS},
                               post_raw=None, notes=None) for r in records])
    (directory / 'physical-results-template.json').write_text(json.dumps(template, indent=2) + '\n')
    (directory / 'hardware-testing.md').write_bytes((ROOT / 'docs/cgb-io-pair-hardware.md').read_bytes())
    validate_suite(directory)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--suite-output', type=Path)
    group.add_argument('--validate-suite', type=Path)
    a = p.parse_args()
    try:
        result = suite(a.suite_output) if a.suite_output else validate_suite(a.validate_suite)
        print(f'{len(result["roms"])} structurally valid hardware witnesses; no physical expectations supplied')
    except (OSError, ValueError, KeyError) as error:
        p.exit(2, f'IO-pair generation/validation failed: {error}\n')


if __name__ == '__main__':
    main()
