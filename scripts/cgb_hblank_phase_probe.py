#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored paired STAT/VRAM CPU reads around fine-scroll HBlank entry.

No window/objects, interrupts disabled, identical owned boot. Each register is
sampled in a separate run of an otherwise identical schedule, at both speeds
and on the startup/next line. Results are research evidence, never baselines.
"""
import argparse
import json
from pathlib import Path
import cgb_phase_probe as phase
from cgb_lcd_bus_phase_probe import checksum


def cases(fast=False):
    return [(line, scx, dot) for line in (0, 1) for scx in range(8)
            for dot in range(232, 282, 2 if fast else 4)]


def probe_rom(fast=False, register='stat'):
    if type(fast) is not bool or register not in ('stat', 'vram'):
        raise ValueError('invalid speed/register')
    rom = bytearray(phase.anchor.probe_rom())
    code = bytearray.fromhex('f3 31 fe ff af e0 40 e0 26 ea ff ff e0 41 e0 0f 21 00 c0')
    if fast:
        code += bytes.fromhex('3e 01 e0 4d 10 00 00')
    code += bytes.fromhex('3e ff e0 45 3e 5a ea 00 80 c3 00 10')
    rom[0x150:0x150 + len(code)] = code
    code = bytearray()
    address = 0xff41 if register == 'stat' else 0x8000
    for index, (line, scx, dot) in enumerate(cases(fast)):
        code += bytes.fromhex('af e0 40') + bytes((0x3e, scx, 0xe0, 0x43))
        code += bytes((0x11, address & 255, address >> 8)) + bytes.fromhex('3e 91 e0 40')
        # These are instruction schedules, not fitted per-core clock offsets.
        # LD BC; loop; LD A,[DE] costs 28*N+16 CPU T-cycles (last JR untaken).
        delay = (452 * line + dot) * (2 if fast else 1) - 16
        count, remainder = divmod(delay, 28)
        code += bytes((0x01, count & 255, count >> 8)) + bytes.fromhex('0b 78 b1 20 fb')
        code += bytes(remainder // 4)
        code += bytes((0x1a, 0xea, index & 255, 0xc0 + (index >> 8)))
    code += bytes.fromhex('c3 00 70')
    if len(code) > 0x6000:
        raise ValueError('probe overlaps terminal PC')
    rom[0x1000:0x1000 + len(code)] = code
    return checksum(rom)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gbb', type=Path, required=True)
    parser.add_argument('--sameboy', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        args.output.mkdir(parents=True, exist_ok=False)
        boot = args.output / 'owned.bin'; boot.write_bytes(phase.anchor.owned_boot())
        report = dict(qualification=False, baseline_modified=False, rows=[])
        for fast in (False, True):
            captures = {}
            for register in ('stat', 'vram'):
                data = probe_rom(fast, register)
                rom = args.output / f'{fast}-{register}.gbc'; rom.write_bytes(data)
                for model in ('cgb-c', 'cgb-e'):
                    subdir = args.output / f'{model}-{fast}-{register}'; subdir.mkdir()
                    captures[model, register] = {
                        core: phase.compare(adapter.resolve(), rom, boot, model, subdir, core)
                        for core, adapter in (('gbb', args.gbb), ('sameboy', args.sameboy))}
            for model in ('cgb-c', 'cgb-e'):
                for index, (line, scx, dot) in enumerate(cases(fast)):
                    values = {reg: {core: captures[model, reg][core]['result']['values'][index]
                                    for core in ('gbb', 'sameboy')} for reg in ('stat', 'vram')}
                    report['rows'].append(dict(model=model, double_speed=fast, line=line,
                                               scx=scx, scheduled_dot=dot, values=values))
        report['differences'] = [row for row in report['rows'] if any(
            row['values'][reg]['gbb'] != row['values'][reg]['sameboy'] for reg in ('stat', 'vram'))]
        (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(f"Research: {len(report['differences'])}/{len(report['rows'])} differing paired observations")
        return 0
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f'HBlank research failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
