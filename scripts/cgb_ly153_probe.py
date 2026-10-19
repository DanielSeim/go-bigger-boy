#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored CPU reads across the last VBlank line; no baseline approval."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import cgb_frame_anchor_probe as anchor
from cgb_lcd_bus_phase_probe import checksum

REGISTERS = {'ly': 0x44, 'stat': 0x41, 'if': 0x0f}


def cases(speed):
    return [(register, lyc, phase) for register in REGISTERS for lyc in (0, 152, 153)
            for phase in (range(35, 56) if speed else range(15, 26))]


def probe_rom(speed=False):
    rom = bytearray(anchor.probe_rom())
    code = bytearray.fromhex('f3 31 fe ff af e0 40 ea ff ff')
    if speed:
        code += bytes.fromhex('3e 01 e0 4d 10 00')
    code += bytes.fromhex('c3 00 10')
    rom[0x150:0x150 + len(code)] = code
    code = bytearray()
    for i, (register, lyc, phase) in enumerate(cases(speed)):
        code += bytes.fromhex('af e0 40')
        code += bytes((0x3e, lyc, 0xe0, 0x45))
        code += bytes.fromhex('3e 40 e0 41 af e0 0f 3e 91 e0 40')
        count = 2488 * (2 if speed else 1)
        code += bytes((0x01, count & 255, count >> 8))
        code += bytes.fromhex('0b 78 b1 20 fb')
        code += bytes(phase)
        code += bytes((0xf0, REGISTERS[register], 0xea, i & 255, 0xc0 + (i >> 8)))
    code += bytes.fromhex('c3 00 70')
    if len(code) > 0x6000:
        raise ValueError('probe overlaps terminal PC')
    rom[0x1000:0x1000 + len(code)] = code
    return checksum(rom)


def write_rom(speed=False):
    """Rewrite LYC after the last-line comparator has settled to zero."""
    rom = bytearray(anchor.probe_rom())
    setup = bytearray.fromhex('f3 31 fe ff af e0 40 ea ff ff')
    if speed:
        setup += bytes.fromhex('3e 01 e0 4d 10 00')
    setup += bytes.fromhex('c3 00 10')
    rom[0x150:0x150 + len(setup)] = setup
    code = bytearray()
    offset = 0
    for initial in (0, 153):
        for value in (0, 152, 153):
            code += bytes.fromhex('af e0 40') + bytes((0x3e, initial, 0xe0, 0x45))
            code += bytes.fromhex('3e 40 e0 41 af e0 0f 3e 91 e0 40')
            count = 2488 * (2 if speed else 1)
            code += bytes((0x01, count & 255, count >> 8)) + bytes.fromhex('0b 78 b1 20 fb')
            code += bytes(70 if speed else 32)
            code += bytes.fromhex('af e0 0f') + bytes((0x3e, value, 0xe0, 0x45))
            for register in (0x41, 0x0f):
                code += bytes((0xf0, register, 0xea, offset, 0xc0))
                offset += 1
    code += bytes.fromhex('c3 00 70')
    rom[0x1000:0x1000 + len(code)] = code
    return checksum(rom)


def run_probe(gbb, sameboy, output):
    output.mkdir(parents=True, exist_ok=False)
    boot = output / 'owned.bin'
    boot.write_bytes(anchor.owned_boot())
    report = dict(schema='gbb-cgb-ly153-v1', qualification=False, baseline_modified=False,
                  sameboy_commit='208ba4afabffab9edde416f2dbb8ae459e34adb8',
                  boot_sha256=hashlib.sha256(boot.read_bytes()).hexdigest(), rows=[], writes={})
    for speed in (False, True):
        rom = output / f'ly153-{speed}.gbc'
        rom.write_bytes(probe_rom(speed))
        captures = {}
        for core, adapter in (('gbb', gbb), ('sameboy', sameboy)):
            takes = []
            for take in range(2):
                command = [str(adapter), str(rom), str(boot), str(len(cases(speed)))]
                result = subprocess.run(command, capture_output=True, text=True, timeout=180)
                (output / f'{speed}-{core}-{take}.stderr').write_text(result.stderr)
                if result.returncode:
                    raise ValueError(f'{core} failed: {result.stderr}')
                data = json.loads(result.stdout)
                if (data.get('pc') != 0x7000 or not 0 < data.get('clocks_8mhz', 0) < 100000000
                        or len(data.get('values', [])) != len(cases(speed))):
                    raise ValueError('incomplete probe')
                takes.append(data)
            if takes[0] != takes[1]:
                raise ValueError('non-repeatable observation')
            captures[core] = takes[0]
        for i, (register, lyc, phase) in enumerate(cases(speed)):
            values = {core: data['values'][i] for core, data in captures.items()}
            report['rows'].append(dict(double_speed=speed, register=register, lyc=lyc,
                                       phase=phase, values=values, match=values['gbb'] == values['sameboy']))
        rom = output / f'lyc-write-{speed}.gbc'
        rom.write_bytes(write_rom(speed))
        captures = {}
        for core, adapter in (('gbb', gbb), ('sameboy', sameboy)):
            takes = []
            for _ in range(2):
                result = subprocess.run([str(adapter), str(rom), str(boot), '12'],
                                        capture_output=True, text=True, timeout=60)
                if result.returncode:
                    raise ValueError(f'{core}: LYC write probe failed')
                takes.append(json.loads(result.stdout))
            if (takes[0] != takes[1] or takes[0].get('pc') != 0x7000
                    or len(takes[0].get('values', [])) != 12):
                raise ValueError('incomplete or non-repeatable LYC writes')
            captures[core] = takes[0]
        report['writes'][str(speed)] = captures
    report['passed'] = sum(row['match'] for row in report['rows'])
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gbb', type=Path, required=True)
    p.add_argument('--sameboy', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    try:
        r = run_probe(a.gbb.resolve(), a.sameboy.resolve(), a.output.resolve())
        print(f"LY153: {r['passed']}/{len(r['rows'])} matching CPU reads")
        return 0 if (all(row['match'] for row in r['rows']) and all(
            x['gbb']['values'] == x['sameboy']['values'] for x in r['writes'].values())) else 1
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        p.exit(2, f'LY153 probe failed: {e}\n')


if __name__ == '__main__':
    raise SystemExit(main())
