#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded timer/HALT/HBlank research, not a hardware oracle or ROM baseline.

The timer is reset and programmed by the ROM. Identical instruction sequences
with/without HDMA separate wake-up from transfer arbitration. C/E and both
speeds use the same owned boot, but clocks must be rebased at the DIV reset:
the unresolved speed-switch startup difference is not silently corrected.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import cgb_phase_probe as phase
from cgb_lcd_bus_phase_probe import checksum

POSITIONS = {
    # Names describe nominal IME-off placement, not hardware timing assertions.
    False: dict(before=0xf8, entry=0xf7, middle=0xf0, late=0xeb, after=0xea),
    True: dict(before=0xe9, entry=0xe7, middle=0xe0, late=0xcf, after=0xcd),
}


def witness(fast, ime, active, position='middle', timer_enabled=True):
    if (any(type(v) is not bool for v in (fast, ime, active, timer_enabled)) or
            position not in POSITIONS[fast]):
        raise ValueError('invalid timer/HALT witness')
    r = bytearray(phase.anchor.probe_rom())
    r[0x48] = r[0x50] = 0xd9
    c = bytearray.fromhex('f3 31 fe ff af e0 40 ea ff ff e0 0f e0 41 e0 26 e0 07')
    if fast:
        c += bytes.fromhex('3e 01 e0 4d 10 00 00')
    c += bytes.fromhex('af e0 4f ea 00 90 ea 10 90 3e 20 e0 51 af e0 52 e0 54 3e 10 e0 53')
    # In the masked control timer IF still sets; line-3 coincidence eventually
    # wakes HALT, preventing an unbounded run with IE=0.
    c += bytes((0x3e, 3, 0xe0, 0x45, 0x3e, 0 if timer_enabled else 0x40,
                0xe0, 0x41, 0xaf, 0xe0, 0x0f, 0x3e, 4 if timer_enabled else 2))
    c += bytes.fromhex('ea ff ff 21 00 c0 3e 91 e0 40 f0 44 fe 01 20 fa')
    c += bytes((0x3e, 0x81, 0xe0, 0x55 if active else 0x75))
    if ime:
        c += bytes.fromhex('fb 00')
    c += bytes.fromhex('af e0 04 e0 06')
    c += bytes((0x3e, POSITIONS[fast][position], 0xe0, 5))
    c += bytes.fromhex('3e 05 e0 07 76 f0 41 22 f0 44 22 f0 55 22 fa 00 90 22')
    c += bytes.fromhex('f0 44 fe 05 20 fa f0 55 22 fa 00 90 22 af e0 40 40')
    r[0x150:0x150 + len(c)] = c
    r[0x2000:0x2020] = bytes([0x5a]) * 32
    return checksum(r)


def repeated_witness(active=True):
    """Normal-speed, IME-off counterexample to an unconditional wake catch-up.

    Both HALTs terminate inside line 1 HBlank. Read FF55 after each wake,
    then LY. These are observations; this ROM has no hardware-derived table.
    """
    r = bytearray(witness(False, False, active))
    c = bytes(r[0x150:0x220]).replace(bytes.fromhex('3e f0 e0 05'), bytes.fromhex('3e f3 e0 05'))
    prefix = c[:c.index(bytes.fromhex('3e 05 e0 07 76'))]
    c = prefix + bytes.fromhex('3e 05 e0 07 3e fe e0 06 76 f0 55 22 af e0 0f 76 f0 55 22 f0 44 22 af e0 40 40')
    r[0x150:0x300] = bytes(0x1b0)
    r[0x150:0x150 + len(c)] = c
    return checksum(r)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gbb', type=Path, required=True)
    p.add_argument('--sameboy', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--position', choices=tuple(POSITIONS[False]), action='append')
    a = p.parse_args()
    try:
        adapters = {k: v.resolve(strict=True) for k, v in (('gbb', a.gbb), ('sameboy', a.sameboy))}
        digest = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
        pins = {str(v): digest(v) for v in adapters.values()}
        a.output.mkdir(parents=True, exist_ok=False)
        boot = a.output / 'owned.bin'; boot.write_bytes(phase.anchor.owned_boot())
        rows = []
        for model in ('cgb-c', 'cgb-e'):
            for fast in (False, True):
                for ime in (False, True):
                    for position in a.position or POSITIONS[False]:
                        for enabled in ((True, False) if position == 'middle' else (True,)):
                            for active in (False, True):
                                d = a.output / f'{model}-{int(fast)}-{int(ime)}-{position}-{int(enabled)}-{int(active)}'
                                d.mkdir(); rom = d / 'probe.gbc'
                                rom.write_bytes(witness(fast, ime, active, position, enabled))
                                captures = {k: phase.compare(v, rom, boot, model, d, k)
                                            for k, v in adapters.items()}
                                values = {k: v['result']['values'][:6] for k, v in captures.items()}
                                rows.append(dict(model=model, double_speed=fast, ime=ime,
                                                 timer_enabled_in_ie=enabled, position=position,
                                                 hdma=active, values=values,
                                                 equal=values['gbb'] == values['sameboy'],
                                                 rom_sha256=digest(rom), observer_neutral=True))
        if any(digest(Path(k)) != v for k, v in pins.items()):
            raise ValueError('adapter changed during research')
        report = dict(schema='gbb-cgb-timer-halt-v1', qualification=False,
                      baseline_modified=False, boot_sha256=digest(boot),
                      adapters=pins, rows=rows)
        (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(f'{len(rows)} cases; {sum(r["equal"] for r in rows)} equal CPU-readable results. '
              'Reference disagreement is recorded, not treated as hardware qualification.')
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        p.exit(2, f'timer/HALT research failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
