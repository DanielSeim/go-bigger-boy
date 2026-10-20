#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned TIMA/HALT witness and bootable, photographable hardware suite.

Only code after LD B,B (the bounded measurement marker) renders results.
No observed value is a hardware PASS/FAIL expectation. Masked controls may
intentionally remain in HALT and do not constitute completed measurements.
"""
import argparse
import hashlib
import json
from pathlib import Path

import cgb_phase_probe as phase
import gb_hardware_rom as hardware
import cgb_hardware_result as display


def witness(fast=False, ime=False, padding=2, ie=4, lcd=False, hdma=False, stack=False):
    if (any(type(v) is not bool for v in (fast, ime, lcd, hdma, stack)) or
            type(padding) is not int or not 0 <= padding <= 4 or
            type(ie) is not int or ie not in (0, 2, 4, 6) or (hdma and not lcd) or (stack and not ime)):
        raise ValueError('invalid or unbounded TIMA/HALT witness')
    c = bytearray(measurement(fast, ime, padding, ie, lcd, hdma))
    r = bytearray(phase.anchor.probe_rom())
    r[0x48] = r[0x50] = 0xd9
    terminal = 0x150 + len(c) - 1
    if stack:
        # Record the CPU-pushed return PC before any RETI can re-enter HALT.
        # A second timer IRQ is not needed to observe the first decision.
        handler = bytes.fromhex('f8 00 7e ea 00 c0 23 7e ea 01 c0') + bytes((0xc3, terminal & 255, terminal >> 8))
        r[0x50:0x50 + len(handler)] = handler
    # Keep every measured byte and its address unchanged. The jump, font and
    # renderer are strictly post-measurement; no graphics setup precedes HALT.
    c += bytes((0xc3, display.START & 255, display.START >> 8))
    r[0x150:0x150 + len(c)] = c
    r[0x2000:0x2020] = bytes([0x5a]) * 32
    renderer = display.program(fast, stack, padding)
    font, screen = display.assets(fast, stack, padding)
    r[display.START:display.START + len(renderer)] = renderer
    r[display.FONT:display.FONT + len(font)] = font
    r[display.MAP:display.MAP + len(screen)] = screen
    result = hardware.finalize(r, title(fast, stack, padding))
    validate_rom(result, fast, ime, padding, ie, lcd, hdma, stack)
    return result


def measurement(fast, ime, padding, ie, lcd, hdma):
    """Original measured program; do not relocate or insert setup here."""
    c = bytearray.fromhex('f3 31 fe ff af e0 40 e0 26 e0 07 ea ff ff e0 0f')
    c += bytes.fromhex('3e a6 e0 f0 21 00 c0 af 22 22 22 21 00 c0')
    if fast:
        c += bytes.fromhex('3e 01 e0 4d 10 00 00')
    if lcd:
        c += bytes.fromhex('af e0 41 e0 43 e0 42 3e 91 e0 40')
    if hdma:
        c += bytes.fromhex('3e 20 e0 51 af e0 52 e0 54 3e 10 e0 53 3e 81 e0 55')
    c += bytes((0x3e, ie, 0xea, 0xff, 0xff))
    if ime:
        c += bytes.fromhex('fb 00')
    # DIV/TMA reset pattern also marks the observer's normalized epoch.
    c += bytes.fromhex('af e0 04 e0 06 3e ff e0 05 3e 05 e0 07')
    c += bytes(padding)
    c += bytes.fromhex('76 f0 55 22 f0 0f 22 f0 05 22 40')
    return bytes(c)


def title(fast, stack, padding):
    return f'GBBH{"D" if fast else "N"}{"S" if stack else "O"}P{padding}'


def validate_rom(image, fast=False, ime=False, padding=2, ie=4,
                 lcd=False, hdma=False, stack=False):
    checks = hardware.validate(image, title(fast, stack, padding))
    # This length is derived from the original bounded program, not from a
    # renderer scan (which could accidentally select a boot-ROM opcode).
    expected = measurement(fast, ime, padding, ie, lcd, hdma)
    if image[0x150:0x150 + len(expected)] != expected:
        raise ValueError('timing-sensitive measurement program overwritten')
    marker = 0x150 + len(expected) - 1
    if image[marker:marker + 4] != bytes((0x40, 0xc3, 0, 0x30)):
        raise ValueError('measurement marker or executable renderer entry overwritten')
    handler = (bytes.fromhex('f8 00 7e ea 00 c0 23 7e ea 01 c0') +
               bytes((0xc3, marker & 255, marker >> 8))) if stack else b'\xd9'
    if image[0x50:0x50 + len(handler)] != handler:
        raise ValueError('interrupt result handler overwritten')
    if image[0x48] != 0xd9:
        raise ValueError('STAT interrupt vector overwritten')
    for offset, data in ((display.START, display.program(fast, stack, padding)),
                         (display.FONT, display.assets(fast, stack, padding)[0]),
                         (display.MAP, display.assets(fast, stack, padding)[1]),
                         (0x2000, bytes([0x5a]) * 32)):
        if image[offset:offset + len(data)] != data:
            raise ValueError(f'executable result program or asset overwritten at {offset:04x}')
    checks['result_program'] = True
    return checks


def variants():
    for fast in (False, True):
        for stack in (False, True):
            for padding in (1, 2, 3):
                name = f'{"double" if fast else "normal"}-{"stack" if stack else "operand"}-p{padding}'
                yield name, dict(fast=fast, ime=stack, padding=padding, stack=stack)


def suite(directory):
    # Validate the entire set before creating any downloadable ROM.
    rows, images = [], {}
    for name, options in variants():
        image = witness(**options)
        checks = validate_rom(image, **options)
        filename = name + '.gbc'
        images[filename] = image
        rows.append(dict(filename=filename, variant=name, options=options,
                         hardware_models=['CGB-C', 'CGB-E'], rom_size=len(image),
                         hardware_requirements='Native Game Boy Color cold boot; initially normal CPU speed; identify CPU revision',
                         sha256=hashlib.sha256(image).hexdigest(),
                         header_validation=checks, display=display.layout(options['fast'], options['stack'], options['padding']),
                         display_values='00 and 0000 are hexadecimal placeholders, not hardware expectations',
                         interpretation='MEASUREMENT DONE means captured, not PASS. Hexadecimal values; see hardware-testing.md.'))
    instructions = Path(__file__).resolve().parents[1] / 'docs/cgb-halt-tima-hardware.md'
    instruction_text = instructions.read_text()
    sources = {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
               for name in ('cgb_tima_halt_boundary_probe.py', 'gb_hardware_rom.py', 'cgb_hardware_result.py')}
    directory.mkdir(parents=True, exist_ok=False)
    for filename, image in images.items():
        (directory / filename).write_bytes(image)
    (directory / 'hardware-testing.md').write_text(instruction_text)
    manifest = dict(schema='gbb-cgb-halt-tima-hardware-v2', qualification=False,
                    physical_hardware_tested=False, source_sha256=sources,
                    measurement='original instruction bytes and PCs retained', roms=rows)
    (directory / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (directory / 'SHA256SUMS').write_text(''.join(f'{row["sha256"]}  {row["filename"]}\n' for row in rows))
    validate_suite(directory)
    return manifest


def validate_suite(directory):
    manifest = json.loads((directory / 'manifest.json').read_text())
    if (manifest.get('schema') != 'gbb-cgb-halt-tima-hardware-v2' or
            not isinstance(manifest.get('roms'), list) or len(manifest['roms']) != 12):
        raise ValueError('incorrect hardware-suite manifest')
    expected = {name + '.gbc': options for name, options in variants()}
    files = set(expected) | {'manifest.json', 'SHA256SUMS', 'hardware-testing.md'}
    if {p.name for p in directory.iterdir()} != files:
        raise ValueError('unexpected or missing files in hardware artifact directory')
    if {row['filename'] for row in manifest['roms']} != set(expected) or set(p.name for p in directory.glob('*.gbc')) != set(expected):
        raise ValueError('hardware suite must contain exactly the twelve named variants')
    sums = ''
    for row in manifest['roms']:
        image = (directory / row['filename']).read_bytes()
        checks = validate_rom(image, **expected[row['filename']])
        digest = hashlib.sha256(image).hexdigest()
        options = expected[row['filename']]
        if (row['options'] != options or row['variant'] != Path(row['filename']).stem or
                row['hardware_models'] != ['CGB-C', 'CGB-E'] or
                row['display'] != display.layout(options['fast'], options['stack'], options['padding']) or
                row['rom_size'] != len(image) or row['sha256'] != digest or row['header_validation'] != checks):
            raise ValueError('manifest does not match validated ROM')
        sums += f'{digest}  {row["filename"]}\n'
    if (directory / 'SHA256SUMS').read_text() != sums:
        raise ValueError('checksum list does not match manifest')
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    outputs = p.add_mutually_exclusive_group(required=True)
    outputs.add_argument('--output', type=Path)
    outputs.add_argument('--suite-output', type=Path)
    outputs.add_argument('--validate-suite', type=Path)
    p.add_argument('--double-speed', action='store_true')
    p.add_argument('--ime', action='store_true')
    p.add_argument('--padding', type=int, choices=range(5), default=2)
    p.add_argument('--ie', type=lambda v: int(v, 0), choices=(0, 2, 4, 6), default=4)
    p.add_argument('--lcd-on', action='store_true')
    p.add_argument('--pending-hdma', action='store_true')
    p.add_argument('--stack-signature', action='store_true', help='IME required; expose first interrupt return-PC bytes at C000/C001')
    a = p.parse_args()
    try:
        if a.suite_output or a.validate_suite:
            manifest = suite(a.suite_output) if a.suite_output else validate_suite(a.validate_suite)
            print(json.dumps(manifest))
            return
        rom = witness(a.double_speed, a.ime, a.padding, a.ie, a.lcd_on, a.pending_hdma, a.stack_signature)
        with a.output.open('xb') as f:
            f.write(rom)
        print(json.dumps(dict(schema='gbb-tima-halt-boundary-v2', qualification=False,
                              rom_sha256=hashlib.sha256(rom).hexdigest(),
                              double_speed=a.double_speed, ime=a.ime, ie=a.ie,
                              padding_nops=a.padding, lcd=a.lcd_on, hdma=a.pending_hdma,
                              result_address='C000', stack_signature=a.stack_signature, display='V2 hexadecimal observation screen; MEASUREMENT DONE, not PASS/FAIL')))
    except (OSError, ValueError) as error:
        p.exit(2, f'witness generation failed: {error}\n')


if __name__ == '__main__':
    main()
