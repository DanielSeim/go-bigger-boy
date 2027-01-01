#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the cartridge-side SGB interface through authored ROMs."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from check_sgb_portable_libretro import Harness
from cgb_hardware_result import GLYPHS
from gb_hardware_rom import LOGO, checksums


FIXTURES = Path(__file__).resolve().parents[1] / 'tests/fixtures/sgb/portable'
ICD_PHASES = ('before', 'reset', 'rf1_bit7', 'rf1_bit8', 'no_stop', 'after_stop', 'after_rf0')
ICD_SETTLE_FIELDS = 3000


def glyph(character):
    rows = bytes.fromhex(GLYPHS.get(character, '00 00 00 00 00 00 00'))
    return bytes(row << 2 for row in rows) + b'\0'


def build_fixture(work, alias, lcd_off, jump_return=None, *, icd_probe=None):
    flags = ['-D', f'LCD_DISABLED={int(lcd_off)}']
    fixture = 'cartridge_abi'
    if jump_return:
        fixture = 'cartridge_jump'
        flags = ['-D', f'LONG_RETURN={int(jump_return == "rtl")}',
                 '-D', f'CHECK_NULL_NMI={int(jump_return == "null-nmi")}',
                 '-D', f'SKIP_JUMP={int(jump_return == "control")}']
    if icd_probe:
        fixture = 'cartridge_icd2_stages' if icd_probe == 'stages' else 'cartridge_icd2'
        flags = ['-D', 'OMIT_NEWEST=1'] if icd_probe == 'control' else []
    if icd_probe == 'stages':
        (work / 'icd_stages_font.bin').write_bytes(b''.join(
            glyph(chr(code)) for code in range(ord(' '), ord('Z') + 1)))
    obj = work / 'caller.o'
    binary = work / f'{fixture}_snes.bin'
    gb_obj = work / 'guest.o'
    cart = work / 'cartridge-abi.gb'
    subprocess.run(['ca65', *flags, '-D', f'ENTRY_ALIAS={int(alias)}', '--bin-include-dir', work, '-o', obj,
                    FIXTURES / f'{fixture}_snes.asm'], check=True)
    subprocess.run(['ld65', '-C', FIXTURES / f'{fixture}.cfg', '-o', binary, obj], check=True)
    subprocess.run(['rgbasm', '-Wall', '-Wextra', '-I', f'{FIXTURES}/', '-I', f'{work}/',
                    *flags, '-o', gb_obj, FIXTURES / f'{fixture}_gb.asm'], check=True)
    subprocess.run(['rgblink', '-o', cart, gb_obj], check=True)
    rom = bytearray(cart.read_bytes())
    if len(rom) > 0x8000 or rom[0x100:0x104] != bytes.fromhex('00 c3 50 01') or any(rom[0x104:0x150]):
        raise ValueError('invalid linked cartridge layout')
    rom.extend(bytes(0x8000 - len(rom)))
    rom[0x104:0x134] = LOGO
    title = 'ICD2 STAGES' if icd_probe == 'stages' else 'GBB ICD ROC' if icd_probe else 'GBB SGB ABI'
    rom[0x134:0x13F] = title.encode('ascii')
    rom[0x144:0x147] = b'00\x03'
    rom[0x14B] = 0x33
    data = checksums(rom)
    if icd_probe == 'stages':
        validate_icd_cartridge(data)
    cart.write_bytes(data)
    return cart


def validate_icd_cartridge(data):
    header_checksum = (-sum(data[0x134:0x14d]) - 25) & 0xff
    global_checksum = (sum(data[:0x14e]) + sum(data[0x150:])) & 0xffff
    if (len(data) != 0x8000 or data[0x100:0x104] != bytes.fromhex('00c35001')
            or data[0x104:0x134] != LOGO
            or data[0x134:0x144] != b'ICD2 STAGES' + bytes(5)
            or data[0x144:0x14d] != b'00\x03\0\0\0\0\x33\0'
            or data[0x14d] != header_checksum
            or int.from_bytes(data[0x14e:0x150], 'big') != global_checksum
            or data[0x150:0x154] != bytes.fromhex('f331feff')):
        raise ValueError('invalid ICD witness header or executable entry')


def trace_gbb(executable, firmware, ipl, model, cartridge, boot, work, icd_stages=False):
    dump = work / 'host.wram'
    input_options = []
    if not icd_stages:
        inputs = work / 'input.txt'
        inputs.write_text('GBB SGB input v1\n0 none\n')
        input_options = ['--native-gb-input', '--input-script', inputs]
    result = subprocess.run([executable, firmware, ipl, f'--sync-gb-{model}', cartridge, boot,
                             *input_options,
                             '--ppu-dma-timing', '--host-bus-timing',
                             '--instruction-limit', '24000000' if icd_stages else '5200000',
                             '--host-wram-output', dump],
                            capture_output=True, text=True, timeout=360)
    if result.returncode != 4 or 'SNES CPU trace reached instruction bound' not in result.stderr:
        raise RuntimeError(f'GBB stopped before the observation bound:\n{result.stdout}\n{result.stderr}')
    wram = dump.read_bytes()
    if len(wram) != 0x20000:
        raise ValueError('incorrect SNES WRAM dump size')
    if icd_stages:
        if wram[0x1858] != 0xA7:
            raise ValueError('GBB did not reach the ICD measurement end')
        return icd_result(wram[0x1840:0x1856], wram[0x1859:0x1860])
    return {'stage': f'{wram[0x1828]:02X}', 'buffer': f'{word(wram, 0x182A):04X}',
            'offset': f'{word(wram, 0x182C):04X}', 'value': f'{word(wram, 0x182E):04X}',
            'last_command': f'{wram[0x02C2]:02X}', 'last_packet': wram[0x0600:0x0610].hex(),
            'trace_bound': next(line for line in result.stderr.splitlines()
                                if line.startswith('SNES CPU trace reached instruction bound'))}


def word(data, address):
    return int.from_bytes(data[address:address + 2], 'little')


def icd_result(values, ready):
    if len(values) != 22 or len(ready) != 7 or any(bit not in (0, 1) for bit in (*values[:21:3], *ready)):
        raise ValueError('invalid ICD result length or ready bit')
    if (ready[0] != 1 or tuple(ready[-2:]) != (1, 0)
            or bytes(values[:3]) != b'\x01\xA1\x57'
            or bytes(values[15:]) != b'\x01\xC3\xB2\x00\xC3\xB2\x79'):
        raise ValueError(f'ICD marker or stop/ack controls failed: {bytes(ready).hex()} / {bytes(values).hex()}')
    report = {phase: {'ready_only': ready[index], 'ready_with_rf_reads': values[index * 3],
                      'rf1': f'{values[index * 3 + 1]:02X}',
                      'rf5': f'{values[index * 3 + 2]:02X}'}
              for index, phase in enumerate(ICD_PHASES)}
    report['rf0'] = f'{values[21]:02X}'
    return report


def read_icd_screen(rgb):
    digits = {glyph(char): char for char in '0123456789ABCDEF'}

    def tile(x, y, offset):
        return bytes(sum((rgb[((y * 8 + row + offset) * 256 + x * 8 + pixel) * 3 + 1] > 128)
                         << (7 - pixel) for pixel in range(8)) for row in range(8))

    done = 'MEASUREMENT DONE'
    offsets = [offset for offset in range(-1, 9)
               if all(tile(3 + index, 24, offset) == glyph(letter) for index, letter in enumerate(done))]
    if len(offsets) != 1:
        raise ValueError('ICD witness did not display MEASUREMENT DONE')
    offset = offsets[0]
    def number(column, row, width):
        try:
            return int(''.join(digits[tile(column + digit, row, offset)] for digit in range(width)), 16)
        except KeyError as error:
            raise ValueError(f'ICD witness did not display a hex value at {column},{row}') from error

    ready = []
    values = []
    for row in range(8, 22, 2):
        ready.append(number(18, row, 1))
        values.extend((number(20, row, 1), number(22, row, 2), number(25, row, 2)))
    values.append(number(18, 22, 2))
    return icd_result(values, ready)


def check_icd_stages(executable, firmware, cartridge, output, work):
    harness = Harness(executable, work)
    harness.core.retro_init()
    try:
        harness.load(firmware, cartridge)
        try:
            observed = []
            harness.exercise(work, 0, 'icd-first', ICD_SETTLE_FIELDS,
                             verifier=lambda rgb: observed.append(read_icd_screen(rgb)),
                             capture=False)
            harness.exercise(output.parent, 0, output.stem, 60,
                             verifier=lambda rgb: observed.append(read_icd_screen(rgb)))
            if observed[0] != observed[1]:
                raise ValueError('ICD result screen changed after the measurement')
            return observed[0]
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()


def measure_icd_mesen(executable, firmware, boot, ipl, cartridge, model, output, work):
    region = 'pal' if firmware.read_bytes()[0x7fd9] == 2 else 'ntsc'
    board = int(model[-1])
    firmware_directory = work / 'Firmware'
    firmware_directory.mkdir()
    shutil.copyfile(firmware, firmware_directory / f'SGB{board}.sfc')
    shutil.copyfile(boot, firmware_directory / ('sgb_boot.bin' if board == 1 else 'sgb2_boot.bin'))
    (work / 'settings.json').write_text('{}\n')
    app = work / 'Mesen'
    shutil.copy2(executable, app)
    observer = Path(__file__).with_name('check_sgb_icd_stages_mesen.lua').resolve()
    env = dict(os.environ, GBB_ICD_IPL=str(ipl), DOTNET_BUNDLE_EXTRACT_BASE_DIR=str(work / 'bundle'))
    env.setdefault('SDL_AUDIODRIVER', 'dummy')
    result = subprocess.run(
        [app, '--testRunner', '--timeout=140', f'--snes.region={region.capitalize()}',
         '--gameBoy.model=SuperGameboy', f'--gameBoy.useSgb2={str(board == 2).lower()}',
         '--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros',
         '--debug.scriptWindow.allowIoOsAccess=true', cartridge, observer],
        capture_output=True, timeout=155, cwd=work, env=env)
    if result.returncode:
        detail = (result.stdout + result.stderr).decode(errors='replace')[-600:]
        raise RuntimeError(f'Mesen did not complete the ICD witness ({result.returncode}): {detail}')
    data = (work / 'stages.bin').read_bytes()
    if len(data) != 32 or data[24] != 0xA7:
        raise ValueError('Mesen did not record the ICD completion marker')
    observed = icd_result(data[:22], data[25:])
    for image in (work / 'first.ppm', work / 'last.ppm'):
        tag, size, maximum, rgb = image.read_bytes().split(b'\n', 3)
        width, height = map(int, size.split())
        if tag != b'P6' or maximum != b'255' or width != 256 or height < 224 or len(rgb) != 3 * width * height:
            raise ValueError(f'unexpected ICD witness image {width}x{height}')
        if read_icd_screen(rgb) != observed:
            raise ValueError('Mesen ICD witness screen differs from the saved measurements')
    shutil.copyfile(work / 'last.ppm', output.with_suffix('.ppm'))
    return observed


def check_libretro(executable, firmware, cartridge, work, jump_return):
    harness = Harness(executable, work)
    harness.core.retro_init()
    observed = {}
    try:
        harness.load(firmware, cartridge)
        try:
            region = 'pal' if harness.core.retro_get_region() == 1 else 'ntsc'
            expected = 'pal' if firmware.read_bytes()[0x7FD9] == 2 else 'ntsc'
            if region != expected:
                raise ValueError(f'expected {expected}, got {region}')

            def sample(label, fields, points):
                def measure(rgb):
                    observed[label] = []
                    for x, y in points:
                        index = (y * 256 + x) * 3
                        observed[label].append(list(rgb[index:index + 3]))

                harness.exercise(work, 0, label, fields, verifier=measure, capture=False)

            if jump_return:
                # Sample the guest backdrop after JUMP, then after PAL01.
                settle = 707 if region == 'pal' else 848
                for label, fields in (('before_follow_up', settle), ('after_follow_up', 125)):
                    sample(label, fields, ((52, 48), (128, 100), (198, 180)))
            else:
                sample('rgb_at_corners', 330, ((12, 12), (244, 12), (12, 211), (244, 211)))
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()
    return {'region': region, **observed}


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
    engine.add_argument('--mesen', type=Path, help='Mesen 2.1.1 test runner for --icd-stages')
    engine.add_argument('--build-icd-probe', choices=('newest', 'control', 'stages'),
                        help='write the standalone packet register witness to the output path')
    parser.add_argument('--icd-stages', action='store_true',
                        help='report the ready bit and packet bytes during reception')
    parser.add_argument('--alias', action='store_true', help='use $C590/$BBF0')
    parser.add_argument('--lcd-off', action='store_true', help='check capture timeout and stale data')
    parser.add_argument('--jump-return', choices=('rts', 'rtl', 'null-nmi', 'control'),
                        help='check far JUMP return, zero NMI dispatch, or the no-JUMP control')
    args = parser.parse_args()
    if args.build_icd_probe:
        if args.alias or args.lcd_off or args.jump_return or args.icd_stages:
            parser.error('--build-icd-probe selects its own single cartridge')
        with TemporaryDirectory(prefix='gbb-sgb-cartridge-abi-') as name:
            cartridge = build_fixture(Path(name), False, False, icd_probe=args.build_icd_probe)
            with args.output.open('xb') as output:
                output.write(cartridge.read_bytes())
        print(f'{sha(args.output)}  {args.output}')
        return
    if args.jump_return and (args.gbb or args.alias or args.lcd_off):
        parser.error('--jump-return requires a Libretro core and no capture options')
    if args.icd_stages and (args.alias or args.lcd_off or args.jump_return):
        parser.error('--icd-stages selects its own cartridge')
    if args.mesen and not args.icd_stages:
        parser.error('--mesen requires --icd-stages')
    case = 'lcd-off' if args.lcd_off else 'capture-and-poll'
    if args.jump_return:
        case = f'far-jump-{args.jump_return}'
    if args.icd_stages:
        case = 'icd-ready-stages'
    report = {'model': args.model, 'case': case, 'entry': 'C590/BBF0' if args.alias else 'C58D/BBED'}
    if args.jump_return:
        report['entry'] = '7F:2000' if args.jump_return != 'control' else None
    if args.icd_stages:
        report['entry'] = '7F:2000'
    firmware = (args.suite / f'{args.model}.program.rom').resolve()
    boot = (args.suite / f'{args.model}.boot.rom').resolve()
    ipl = (args.suite / 'spc700.rom').resolve()
    with TemporaryDirectory(prefix='gbb-sgb-cartridge-abi-') as name:
        work = Path(name)
        cartridge = build_fixture(work, args.alias, args.lcd_off, args.jump_return,
                                  icd_probe='stages' if args.icd_stages else None)
        if args.gbb:
            executable = args.gbb.resolve()
            observed = trace_gbb(executable, firmware, ipl, args.model, cartridge, boot, work, args.icd_stages)
            passed = args.icd_stages or observed['stage'] == 'A7'
        elif args.mesen:
            executable = args.mesen.resolve()
            observed = measure_icd_mesen(executable, firmware, boot, ipl, cartridge, args.model, args.output, work)
            passed = True
        else:
            executable = args.libretro.resolve()
            combined = (args.suite / f'{args.model}.sfc').resolve()
            if combined.read_bytes() != firmware.read_bytes() + boot.read_bytes():
                raise ValueError('unexpected SFC program and boot trailer')
            if args.icd_stages:
                observed = check_icd_stages(executable, combined, cartridge, args.output, work)
                passed = True
            elif args.jump_return:
                observed = check_libretro(executable, combined, cartridge, work, args.jump_return)
                green = [0, 255, 0]
                expected = green if args.jump_return == 'control' else [255, 0, 0]
                passed = (all(rgb == green for rgb in observed['before_follow_up'])
                          and all(rgb == expected for rgb in observed['after_follow_up']))
            else:
                observed = check_libretro(executable, combined, cartridge, work, args.jump_return)
                passed = all(red < 24 and green > 225 and blue < 24
                             for red, green, blue in observed['rgb_at_corners'])
        inputs = [firmware, boot, ipl, executable, cartridge]
        if args.libretro:
            inputs.append(combined)
        if args.mesen:
            inputs.append(Path(__file__).with_name('check_sgb_icd_stages_mesen.lua'))
        report.update(observed=observed, passed=passed, sha256={path.name: sha(path) for path in inputs})
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(f'{args.model} {case} {report["entry"]}: {observed}')
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
