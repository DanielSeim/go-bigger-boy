#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired fixed-work CPU witnesses for HBlank VRAM DMA suspension.

One, two, 80 and 128 blocks, CGB-C/E and both speeds. Source bytes are
initialized in the authored ROM; no undefined power-on data affects duration.
The reference is behavioral evidence, never an approved commercial baseline.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import cgb_phase_probe as phase
from cgb_lcd_bus_phase_probe import checksum

def witness(fast, blocks, active):
    if type(fast) is not bool or type(active) is not bool or type(blocks) is not int or not 1 <= blocks <= 128:
        raise ValueError("invalid bounded HDMA witness")
    r=bytearray(phase.anchor.probe_rom());c=bytearray.fromhex('f3 31 fe ff af e0 40 ea ff ff e0 0f e0 41 e0 26 e0 07')
    if fast:c+=bytes.fromhex('3e 01 e0 4d 10 00 00')
    c+=bytes.fromhex('3e 20 e0 51 af e0 52 e0 53 e0 54 3e 91 e0 40')
    c+=bytes(64 if fast else 32)
    c+=bytes((0x3e,0x80+blocks-1,0xe0,0x55 if active else 0x75))
    c+=bytes.fromhex('01 10 27 0b 78 b1 20 fb af e0 40 40')
    r[0x150:0x150+len(c)]=c
    r[0x2000:0x2800]=bytes([0x5a])*0x800
    return checksum(r)

def cases():
    for model in ('cgb-c', 'cgb-e'):
        for fast in (False, True):
            for blocks in (1, 2, 80, 128):
                yield model, fast, blocks


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gbb', type=Path, required=True)
    p.add_argument('--sameboy', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    try:
        adapters = {c: e.resolve(strict=True) for c, e in (('gbb', a.gbb), ('sameboy', a.sameboy))}
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        pins = {str(e): digest(e) for e in adapters.values()}
        a.output.mkdir(parents=True, exist_ok=False)
        boot = a.output / 'owned.bin'; boot.write_bytes(phase.anchor.owned_boot())
        rows = []
        for model, fast, blocks in cases():
            captures = {}
            for active in (False, True):
                d = a.output / f'{model}-{fast}-{blocks}-{active}'; d.mkdir()
                rom = d / 'probe.gbc'; rom.write_bytes(witness(fast, blocks, active))
                captures[active] = {c: phase.compare(e, rom, boot, model, d, c) for c,e in adapters.items()}
            delay = {c: captures[True][c]['result']['clock_8mhz'] - captures[False][c]['result']['clock_8mhz']
                                                for c in adapters}
            rows.append(dict(model=model, double_speed=fast, blocks=blocks, delay_8mhz=delay,
                                                                                observer_neutral=True, match=delay['gbb'] == delay['sameboy']))
        if any(digest(Path(e)) != v for e,v in pins.items()):
            raise ValueError('adapter changed during comparison')
        report = dict(schema='gbb-cgb-hdma-suspension-v1', qualification=False, baseline_modified=False,
                                                                boot_sha256=digest(boot), adapter_sha256=pins, rows=rows)
        (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(rows, indent=2))
        return 0 if all(r['match'] for r in rows) else 1
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        p.exit(2, f'HDMA research failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
