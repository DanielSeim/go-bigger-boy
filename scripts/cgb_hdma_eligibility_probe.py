#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Owned-ROM HBlank eligibility research; reference agreement is not hardware qualification."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import cgb_phase_probe as phase
import cgb_timer_halt_probe as timer
from cgb_lcd_bus_phase_probe import checksum


def program(image):
    # Owned witnesses have a terminal LD B,B, never arbitrary ROM input.
    end = image.index(bytes.fromhex('af e0 40 40'), 0x150) + 4
    return bytearray(image[0x150:end])


def repeated(fast=False, ime=False, active=True):
    image = bytearray(timer.witness(fast, ime, active, 'entry'))
    code = program(image)
    # The inactive control can take the HALT-bug path and read FFF0 instead
    # of FF55. Give that CPU-visible byte identical, known initial data.
    code = code.replace(bytes.fromhex("3e 91 e0 40"),
                        bytes.fromhex("3e a6 e0 f0 3e 91 e0 40"))
    start = code.index(bytes.fromhex('3e 05 e0 07 76'))
    # TMA remains zero: one interrupt per programmed overflow, avoiding an
    # interrupt storm when IME is on. Re-arm TIMA only after the first sample.
    code = code[:start] + bytes.fromhex(
        '3e 05 e0 07 76 f0 55 22 af e0 0f 3e ff e0 05 76 f0 55 22 f0 44 22 af e0 40 40')
    image[0x150:0x300] = bytes(0x1b0)
    image[0x150:0x150 + len(code)] = code
    return checksum(image)


def edge(fast, ime, padding, scx=0, window=False, sprites=False):
    if type(padding) is not int or not 0 <= padding <= 8 or type(scx) is not int or not 0 <= scx <= 7:
        raise ValueError('unbounded eligibility witness')
    image = bytearray(timer.witness(fast, ime, True, 'late'))
    code = program(image)
    setup = bytearray((0x3e, scx, 0xe0, 0x43))
    if window:
        setup += bytes.fromhex('3e 01 e0 4a 3e 07 e0 4b')
    if sprites:
        setup += bytes.fromhex('21 00 fe')
        for i in range(10):
            setup += bytes((0x3e, 17, 0x22, 0x3e, 8 + i * 8, 0x22, 0xaf, 0x22, 0x22))
        setup += bytes.fromhex('21 00 c0')
    lcd = 0x91 | (0x20 if window else 0) | (2 if sprites else 0)
    code = code.replace(bytes.fromhex('3e 91 e0 40'), setup + bytes((0x3e, lcd, 0xe0, 0x40)))
    code = code.replace(bytes.fromhex('af e0 04 e0 06'), bytes(padding) + bytes.fromhex('af e0 04 e0 06'))
    image[0x150:0x300] = bytes(0x1b0)
    image[0x150:0x150 + len(code)] = code
    return checksum(image)


def stack_write(fast, lcd_disable):
    image = bytearray(timer.witness(fast, True, True))
    code = program(image)
    code = code.replace(bytes.fromhex('31 fe ff'), bytes.fromhex('31 41 ff' if lcd_disable else '31 56 ff'))
    # The interrupt's high stack write is real CPU traffic to LCDC or FF55;
    # it precedes the handler's first fetch. Do not RETI through IO registers.
    handler = bytes.fromhex('f0 55 22 fa 00 90 22 f0 40 22 40')
    image[0x50:0x50 + len(handler)] = handler
    image[0x150:0x300] = bytes(0x1b0)
    image[0x150:0x150 + len(code)] = code
    return checksum(image)


def cases():
    for model in ('cgb-c', 'cgb-e'):
        for fast in (False, True):
            for ime in (False, True):
                for active in (False, True):
                    yield model, f'repeat-{int(fast)}-{int(ime)}-{int(active)}', repeated(fast, ime, active), 3
                for graphics, scx, window, sprites in (('plain', 0, False, False), ('scx7', 7, False, False),
                                                       ('window-sprites', 7, True, True)):
                    for padding in (0, 1, 2, 4, 8):
                        yield model, f'expiry-{int(fast)}-{int(ime)}-{graphics}-{padding}', edge(fast, ime, padding, scx, window, sprites), 6
            for lcd in (False, True):
                yield model, f'stack-{int(fast)}-{int(lcd)}', stack_write(fast, lcd), 3


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gbb', type=Path, required=True)
    p.add_argument('--sameboy', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    try:
        adapters = {k: v.resolve(strict=True) for k, v in (('gbb', a.gbb), ('sameboy', a.sameboy))}
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        pins = {str(v): digest(v) for v in adapters.values()}
        a.output.mkdir(parents=True, exist_ok=False)
        boot = a.output / 'owned.bin'; boot.write_bytes(phase.anchor.owned_boot())
        rows = []
        for model, name, image, count in cases():
            d = a.output / f'{model}-{name}'; d.mkdir()
            rom = d / 'probe.gbc'; rom.write_bytes(image)
            captures = {k: phase.compare(v, rom, boot, model, d, k) for k, v in adapters.items()}
            values = {k: v['result']['values'][:count] for k, v in captures.items()}
            rows.append(dict(model=model, case=name, values=values, equal=values['gbb'] == values['sameboy'],
                             observer_neutral=True, rom_sha256=digest(rom)))
        if any(digest(Path(k)) != v for k, v in pins.items()):
            raise ValueError('adapter changed during research')
        (a.output / 'report.json').write_text(json.dumps(dict(qualification=False, baseline_modified=False,
                                                            adapters=pins, rows=rows), indent=2) + '\n')
        print(f'{sum(r["equal"] for r in rows)}/{len(rows)} equal CPU-readable results; hardware qualification false')
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        p.exit(2, f'eligibility research failed: {error}\n')


if __name__ == '__main__':
    main()
