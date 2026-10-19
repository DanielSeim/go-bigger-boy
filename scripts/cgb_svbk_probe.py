#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored SVBK latch/readback and bank-one alias witness."""
import argparse
import json
from pathlib import Path
import subprocess
import cgb_frame_anchor_probe as anchor
from cgb_lcd_bus_phase_probe import checksum

WRITES = (0, 1, 2, 7, 0xff, 0xf8)


def probe_rom():
    rom = bytearray(anchor.probe_rom())
    code = bytearray.fromhex('f3 af e0 40 ea ff ff c3 00 10')
    rom[0x150:0x150 + len(code)] = code
    code = bytearray()
    for bank in range(1, 8):
        code += bytes((0x3e, bank, 0xe0, 0x70, 0x3e, 0xa0 + bank, 0xea, 0x00, 0xd0))
    offset = 0
    for value in WRITES:
        code += bytes((0x3e, value, 0xe0, 0x70))
        for read in (bytes.fromhex('f0 70'), bytes.fromhex('fa 00 d0'), bytes.fromhex('fa 00 f0')):
            code += read + bytes((0xea, offset, 0xc0)); offset += 1
    code += bytes.fromhex('af e0 70 3e 5a ea 00 f0 3e 01 e0 70 fa 00 d0')
    code += bytes((0xea, offset, 0xc0)) + bytes.fromhex('c3 00 70')
    rom[0x1000:0x1000 + len(code)] = code
    return checksum(rom)


def expected():
    values = []
    for value in WRITES:
        bank = (value & 7) or 1
        values += [0xf8 | (value & 7), 0xa0 + bank, 0xa0 + bank]
    return values + [0x5a]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gbb', type=Path, required=True)
    p.add_argument('--sameboy', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    try:
        a.output.mkdir(parents=True, exist_ok=False)
        rom, boot = a.output / 'svbk.gbc', a.output / 'owned.bin'
        rom.write_bytes(probe_rom()); boot.write_bytes(anchor.owned_boot())
        report = dict(qualification=False, baseline_modified=False, expected=expected(), captures={})
        for core, tool in (('gbb', a.gbb), ('sameboy', a.sameboy)):
            takes = []
            for take in range(2):
                result = subprocess.run([str(tool.resolve()), str(rom.resolve()), str(boot.resolve()),
                                         str(len(expected()))], capture_output=True, text=True, timeout=60)
                if result.returncode:
                    raise ValueError(f'{core}: {result.stderr}')
                takes.append(json.loads(result.stdout))
            if takes[0] != takes[1] or takes[0].get('pc') != 0x7000:
                raise ValueError('incomplete or non-repeatable SVBK probe')
            report['captures'][core] = takes[0]
        report['match'] = all(c['values'] == expected() for c in report['captures'].values())
        (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report))
        return 0 if report['match'] else 1
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        p.exit(2, f'SVBK probe failed: {e}\n')


if __name__ == '__main__':
    raise SystemExit(main())
