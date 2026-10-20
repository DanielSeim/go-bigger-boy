#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored CPU observations at VBlank entry and LCD-on/off speed transitions.

Adapters execute the same owned boot and ROM; CPU instructions sample registers
into WRAM. Endpoint clocks remain separate observations, never fitted offsets.
The reference is optional research input, not hardware qualification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import cgb_frame_anchor_probe as anchor
from cgb_lcd_bus_phase_probe import checksum

def vblank_rom(speed=False, phase=0, kind='if', pattern='nop'):
    """Sample entry with EI disabled, or retain the CPU's stacked return PC."""
    if type(speed) is not bool or type(phase) is not int or not 0 <= phase < 4:
        raise ValueError('invalid speed/phase')
    if kind not in ('if', 'ly', 'stat', 'irq') or pattern not in ('nop', 'incjr'):
        raise ValueError('invalid observation/workload')
    rom = bytearray(anchor.probe_rom())
    code = bytearray.fromhex('f3 31 fe ff af e0 40 e0 26 ea ff ff e0 41 e0 0f')
    if speed:
        code += bytes.fromhex('3e 01 e0 4d 10 00 00')
    code += bytes.fromhex('01 00 00 21 00 c0 3e 01 ea ff ff 3e 91 e0 40')
    # A taken DEC DE; LD A,D; OR E; JR NZ loop costs 28 CPU T-cycles.
    # Identical machine code schedules the observation before first VBlank.
    count = (456 * 144 * (2 if speed else 1)) // 28 - 12
    code += bytes((0x11, count & 255, count >> 8)) + bytes.fromhex('1b 7a b3 20 fb')
    if kind == 'irq':
        code += bytes.fromhex('fb 00')  # EI; NOP: enable before measured window.
    code += bytes.fromhex('c3 00 10')
    rom[0x150:0x150 + len(code)] = code
    code = bytearray(phase)
    if kind == 'irq':
        code += (bytes.fromhex('03 18 fd') if pattern == 'incjr'
                 else bytes(250 - phase) + bytes.fromhex('c3 00 70'))
        rom[0x40:0x43] = bytes.fromhex('c3 00 03')
        handler = bytes.fromhex('78 22 79 22 d1 7b 22 7a 22 f0 44 22 f0 41 22 f0 0f 22 c3 00 70')
        rom[0x300:0x300 + len(handler)] = handler
    else:
        register = {'if': 15, 'ly': 68, 'stat': 65}[kind]
        code += bytes((0xf0, register, 0x22)) * 32  # LDH read; LD [HL+],A.
        code += bytes.fromhex('c3 00 70')
    rom[0x1000:0x1000 + len(code)] = code
    return checksum(rom)


def switch_rom(initial=False, lcd='off', switch=True):
    """Compare STOP and NOP with LCD-off and fixed LCD-on instruction delays.

    Delay names are schedules, not assertions about the PPU's current mode.
    Each direction first establishes its initial speed with the LCD disabled.
    """
    if type(initial) is not bool or type(switch) is not bool:
        raise ValueError('invalid speed/switch')
    if lcd not in ('off', 'pad0', 'pad30', 'pad70', 'vblank'):
        raise ValueError('invalid LCD schedule')
    rom = bytearray(anchor.probe_rom())
    code = bytearray.fromhex('f3 31 fe ff af e0 40 e0 26 ea ff ff e0 0f e0 07 3e 30 e0 00 3e ff e0 45')
    if initial:
        code += bytes.fromhex('3e 01 e0 4d 10 00 00')
    code += bytes.fromhex('af e0 04 e0 06 e0 0f 3e 30 e0 05 3e 04 e0 07 06 00')
    if lcd != 'off':
        code += bytes.fromhex('3e 91 e0 40')
        if lcd == 'vblank':
            code += bytes.fromhex('f0 44 fe 90 20 fa')  # Wait until readable LY=144.
        else:
            code += bytes({'pad0': 0, 'pad30': 30, 'pad70': 70}[lcd])
    code += bytes((0x3e, int(switch), 0xe0, 0x4d)) + bytes.fromhex('c3 00 10')
    rom[0x150:0x150 + len(code)] = code
    code = bytearray.fromhex('10 00') if switch else bytearray(1)
    code += bytes.fromhex('0c 00')  # INC C once, then a nominal-cadence NOP.
    for i, register in enumerate((0x4d, 0x04, 0x05, 0x44, 0x41, 0x0f)):
        code += bytes((0xf0, register, 0xea, i, 0xc0))
    code += bytes.fromhex('78 ea 06 c0 79 ea 07 c0 c3 00 70')
    rom[0x1000:0x1000 + len(code)] = code
    return checksum(rom)


def cases():
    for speed in (False, True):
        for kind in ('if', 'ly', 'stat', 'irq'):
            for phase in range(4):
                yield (f'vblank-{speed}-{kind}-{phase}', vblank_rom(speed, phase, kind),
                       7 if kind == 'irq' else 32)
        for lcd in ('off', 'pad0', 'pad30', 'pad70', 'vblank'):
            for switch in (False, True):
                yield (f'switch-{speed}-{lcd}-{switch}', switch_rom(speed, lcd, switch), 8)


def capture(executable, rom, boot, count):
    result = subprocess.run([str(executable), str(rom), str(boot), str(count)],
                            capture_output=True, text=True, timeout=240)
    if result.returncode:
        raise ValueError(f'adapter failed ({result.returncode}): {result.stderr}')
    data = json.loads(result.stdout)
    if (not isinstance(data, dict) or data.get('pc') != 0x7000 or
            type(data.get('clocks_8mhz')) is not int or not 0 < data['clocks_8mhz'] < 100000000 or
            not isinstance(data.get('values'), list) or len(data['values']) != count or
            any(type(v) is not int or not 0 <= v <= 255 for v in data['values'])):
        raise ValueError('invalid terminal CPU observation')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gbb', type=Path, required=True)
    parser.add_argument('--sameboy', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        executables = {'gbb': args.gbb.resolve(strict=True), 'sameboy': args.sameboy.resolve(strict=True)}
        args.output.mkdir(parents=True, exist_ok=False)
        boot = args.output / 'owned.bin'; boot.write_bytes(anchor.owned_boot())
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        report = dict(schema='gbb-cgb-switch-vblank-v1', qualification=False,
                      baseline_modified=False, boot_sha256=digest(boot),
                      adapter_sha256={k: digest(v) for k, v in executables.items()}, rows=[])
        for name, data, count in cases():
            rom = args.output / (name + '.gbc'); rom.write_bytes(data)
            captures = {}
            for core, executable in executables.items():
                takes = [capture(executable, rom, boot, count) for _ in range(2)]
                if takes[0] != takes[1]:
                    raise ValueError(f'non-deterministic {core}: {name}')
                captures[core] = takes[0]
            report['rows'].append(dict(case=name, rom_sha256=digest(rom), captures=captures,
                values_match=captures['gbb']['values'] == captures['sameboy']['values'],
                clock_difference_8mhz=captures['gbb']['clocks_8mhz'] - captures['sameboy']['clocks_8mhz']))
        report['values_matching'] = sum(r['values_match'] for r in report['rows'])
        (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(f"CPU observations: {report['values_matching']}/{len(report['rows'])}; endpoint clock differences retained")
        return 0 if all(r['values_match'] for r in report['rows']) else 1
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f'probe failed: {error}', file=__import__('sys').stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
