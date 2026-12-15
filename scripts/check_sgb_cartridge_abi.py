#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify cartridge-callable capture and packet polling without reading firmware code."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from check_sgb_portable_libretro import Harness
from gb_hardware_rom import LOGO, checksums


FIXTURES = Path(__file__).resolve().parents[1] / 'tests/fixtures/sgb/portable'


def build_fixture(work, alias, lcd_off):
    flags = ['-D', f'LCD_DISABLED={int(lcd_off)}']
    obj = work / 'caller.o'
    binary = work / 'cartridge_abi_snes.bin'
    gb_obj = work / 'guest.o'
    cart = work / 'cartridge-abi.gb'
    subprocess.run(['ca65', *flags, '-D', f'ENTRY_ALIAS={int(alias)}', '-o', obj,
                    FIXTURES / 'cartridge_abi_snes.asm'], check=True)
    subprocess.run(['ld65', '-C', FIXTURES / 'cartridge_abi.cfg', '-o', binary, obj], check=True)
    subprocess.run(['rgbasm', '-Wall', '-Wextra', '-I', f'{FIXTURES}/', '-I', f'{work}/',
                    *flags, '-o', gb_obj, FIXTURES / 'cartridge_abi_gb.asm'], check=True)
    subprocess.run(['rgblink', '-o', cart, gb_obj], check=True)
    rom = bytearray(cart.read_bytes())
    if len(rom) > 0x8000 or rom[0x100:0x104] != bytes.fromhex('00 c3 50 01') or any(rom[0x104:0x150]):
        raise ValueError('invalid linked cartridge layout')
    rom.extend(bytes(0x8000 - len(rom)))
    rom[0x104:0x134] = LOGO
    rom[0x134:0x13F] = b'GBB SGB ABI'
    rom[0x144:0x147] = b'00\x03'
    rom[0x14B] = 0x33
    cart.write_bytes(checksums(rom))
    return cart


def trace_gbb(executable, firmware, ipl, model, cartridge, boot, work):
    dump = work / 'host.wram'
    inputs = work / 'input.txt'
    inputs.write_text('GBB SGB input v1\n0 none\n')
    result = subprocess.run([executable, firmware, ipl, f'--sync-gb-{model}', cartridge, boot,
                             '--native-gb-input', '--input-script', inputs,
                             '--ppu-dma-timing', '--host-bus-timing',
                             '--instruction-limit', '5200000', '--host-wram-output', dump],
                            capture_output=True, text=True, timeout=360)
    if result.returncode != 4 or 'SNES CPU trace reached instruction bound' not in result.stderr:
        raise RuntimeError(f'GBB stopped before the observation bound:\n{result.stdout}\n{result.stderr}')
    wram = dump.read_bytes()
    if len(wram) != 0x20000:
        raise ValueError('incorrect SNES WRAM dump size')
    return {'stage': f'{wram[0x1828]:02X}', 'buffer': f'{word(wram, 0x182A):04X}',
            'offset': f'{word(wram, 0x182C):04X}', 'value': f'{word(wram, 0x182E):04X}',
            'last_command': f'{wram[0x02C2]:02X}', 'last_packet': wram[0x0600:0x0610].hex(),
            'trace_bound': next(line for line in result.stderr.splitlines()
                                if line.startswith('SNES CPU trace reached instruction bound'))}


def word(data, address):
    return int.from_bytes(data[address:address + 2], 'little')


def check_libretro(executable, firmware, cartridge, work):
    harness = Harness(executable, work)
    harness.core.retro_init()
    rgb_at_corners = []
    try:
        harness.load(firmware, cartridge)
        try:
            def measure(rgb):
                for x, y in ((12, 12), (244, 12), (12, 211), (244, 211)):
                    index = (y * 256 + x) * 3
                    rgb_at_corners.append(list(rgb[index:index + 3]))

            harness.exercise(work, 0, 'capture', 330, verifier=measure, capture=False)
            region = 'pal' if harness.core.retro_get_region() == 1 else 'ntsc'
            expected = 'pal' if firmware.read_bytes()[0x7FD9] == 2 else 'ntsc'
            if region != expected:
                raise ValueError(f'expected {expected}, got {region}')
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()
    return {'region': region, 'rgb_at_corners': rgb_at_corners}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh observation JSON')
    engine = parser.add_mutually_exclusive_group(required=True)
    engine.add_argument('--gbb', type=Path, help='native 65C816 trace executable')
    engine.add_argument('--libretro', type=Path, help='SNES core with an SGB subsystem')
    parser.add_argument('--alias', action='store_true', help='use $C590/$BBF0')
    parser.add_argument('--lcd-off', action='store_true', help='check capture timeout and stale data')
    args = parser.parse_args()
    case = 'lcd-off' if args.lcd_off else 'capture-and-poll'
    report = {'model': args.model, 'case': case, 'entry': 'C590/BBF0' if args.alias else 'C58D/BBED'}
    firmware = (args.suite / f'{args.model}.program.rom').resolve()
    boot = (args.suite / f'{args.model}.boot.rom').resolve()
    ipl = (args.suite / 'spc700.rom').resolve()
    with TemporaryDirectory(prefix='gbb-sgb-cartridge-abi-') as name:
        work = Path(name)
        cartridge = build_fixture(work, args.alias, args.lcd_off)
        if args.gbb:
            executable = args.gbb.resolve()
            observed = trace_gbb(executable, firmware, ipl, args.model, cartridge, boot, work)
            passed = observed['stage'] == 'A7'
        else:
            executable = args.libretro.resolve()
            combined = (args.suite / f'{args.model}.sfc').resolve()
            if combined.read_bytes() != firmware.read_bytes() + boot.read_bytes():
                raise ValueError('unexpected SFC program and boot trailer')
            observed = check_libretro(executable, combined, cartridge, work)
            passed = all(red < 24 and green > 225 and blue < 24
                         for red, green, blue in observed['rgb_at_corners'])
        report.update(observed=observed, passed=passed, sha256={path.name: sha(path) for path in
                      (firmware, boot, ipl, executable, cartridge)})
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(f'{args.model} {case} {report["entry"]}: {observed}')
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
