#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded HALT/HDMA bus-readable witness; never a private image baseline.

Pan Docs and Mealybug's hardware-verified hdma_during_halt-C establish that
pending HBlank blocks pause in HALT. This independently authored ROM observes
FF55/VRAM after a line-3 coincidence wake and after two subsequent HBlanks.
No reference emulator implementation or hardware test code is included.
"""
import argparse
import hashlib
import json
from pathlib import Path

import cgb_phase_probe as phase
from cgb_lcd_bus_phase_probe import checksum


def witness(fast, ime):
    r = bytearray(phase.anchor.probe_rom())
    r[0x48] = 0xd9  # RETI; no software graphics/DMA writes in the handler.
    c = bytearray.fromhex('f3 31 fe ff af e0 40 ea ff ff e0 0f e0 41 e0 26 e0 07')
    if fast:
        c += bytes.fromhex('3e 01 e0 4d 10 00 00')
    c += bytes.fromhex(
        'af e0 4f ea 00 90 ea 10 90'
        '3e 20 e0 51 af e0 52 e0 54 3e 10 e0 53'
        '3e 03 e0 45 3e 40 e0 41 af e0 0f 3e 02 ea ff ff'
        '21 00 c0 3e 91 e0 40 f0 44 fe 01 20 fa 3e 81 e0 55')
    if ime:
        c += bytes.fromhex('fb 00')
    c += bytes.fromhex('76 f0 55 22 fa 00 90 22')
    # At LY=5 both post-wake HBlanks (3 and 4) have completed their blocks.
    c += bytes.fromhex('f0 44 fe 05 20 fa f0 55 22 fa 00 90 22 af e0 40 40')
    r[0x150:0x150 + len(c)] = c
    r[0x2000:0x2020] = bytes([0x5a]) * 32
    return checksum(r)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gbb', type=Path, required=True)
    p.add_argument('--sameboy', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    boot = a.output / 'owned.bin'
    boot.write_bytes(phase.anchor.owned_boot())
    adapters = {k: v.resolve(strict=True) for k, v in (('gbb', a.gbb), ('sameboy', a.sameboy))}
    pins = {str(v): hashlib.sha256(v.read_bytes()).hexdigest() for v in adapters.values()}
    rows = []
    for model in ('cgb-c', 'cgb-e'):
        for fast in (False, True):
            for ime in (False, True):
                d = a.output / f'{model}-{int(fast)}-{int(ime)}'
                d.mkdir()
                rom = d / 'probe.gbc'
                rom.write_bytes(witness(fast, ime))
                captures = {k: phase.compare(v, rom, boot, model, d, k) for k, v in adapters.items()}
                values = {k: v['result']['values'][:4] for k, v in captures.items()}
                rows.append(dict(model=model, double_speed=fast, ime=ime, values=values,
                                 rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
                                 expected=[1, 0, 255, 90],
                                 passed={k: v == [1, 0, 255, 90] for k, v in values.items()},
                                 observer_neutral=True))
    if any(hashlib.sha256(Path(k).read_bytes()).hexdigest() != v for k, v in pins.items()):
        raise ValueError('adapter changed during witness execution')
    report = dict(schema='gbb-cgb-halt-hdma-v1', baseline_modified=False,
                  qualification=False,
                  evidence_scope='Documented HALT gating; exact wake-edge timing not qualified',
                  boot_sha256=hashlib.sha256(boot.read_bytes()).hexdigest(),
                  adapter_sha256=pins, rows=rows)
    (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(rows, indent=2))
    return 0 if all(all(r['passed'].values()) for r in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
