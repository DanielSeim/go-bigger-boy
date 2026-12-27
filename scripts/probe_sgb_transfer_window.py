#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe DATA_TRN frame selection and overlapping DATA_SND writes in Mesen."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from gb_hardware_rom import LOGO, checksums


FIXTURE = Path(__file__).resolve().parents[1] / 'tests/fixtures/sgb/portable/transfer_window.asm'


def build_cart(work, follow_up, rgbasm, rgblink, *, delay=None):
    tag = 'stamp' if follow_up is None else f'follow-up-{follow_up}'
    if delay is not None:
        tag = f'stamp-delay-{delay}'
    obj = work / f'{tag}.o'
    linked = work / f'{tag}.raw'
    defines = [] if follow_up is None else ['-D', f'FOLLOW_UP={follow_up}']
    if delay is not None:
        defines += ['-D', f'REQUEST_DELAY={delay}']
    subprocess.run([rgbasm, '-Wall', '-Wextra', '-I', str(FIXTURE.parent) + '/', *defines,
                    '-o', obj, FIXTURE], check=True, timeout=30)
    subprocess.run([rgblink, '-o', linked, obj], check=True, timeout=30)
    rom = bytearray(linked.read_bytes())
    if len(rom) > 0x8000 or rom[0x100:0x104] != bytes.fromhex('00c35001') or any(rom[0x104:0x150]):
        raise ValueError('invalid linked cartridge layout')
    rom.extend(bytes(0x8000 - len(rom)))
    rom[0x104:0x134] = LOGO
    rom[0x134:0x140] = b'GBB SGB XFER'
    rom[0x146] = 3
    rom[0x14b] = 0x33
    path = work / f'{tag}.gb'
    path.write_bytes(checksums(rom))
    return tag, path


def read_observation(lines, ipl):
    events = []
    markers = {}
    rows = {index: {} for index in range(13)}
    edges = None
    for line in lines:
        kind, *data = line.split(',')
        values = tuple(map(int, data))
        if kind == 'marker':
            field, phase, clock = values
            markers[phase] = (field, clock)
        elif kind == 'row':
            row, value, count = values
            rows[row][value] = count
        elif kind == 'edges':
            edges = values
        elif kind in ('packet', 'write'):
            events.append((kind, *values))
    if ipl is not None:
        reset = int.from_bytes(ipl.read_bytes()[-2:], 'little')
        if f'ipl,{reset}' not in lines:
            raise ValueError('replacement IPL reset vector did not execute')
    if set(markers) != {0x57, 0xA5, *range(1, 8)} or edges is None:
        raise ValueError('incomplete guest execution or WRAM readback')
    if any(sum(row.values()) != min(320, 4096 - index * 320) for index, row in rows.items()):
        raise ValueError('incomplete per-row WRAM records')
    return {'markers': markers, 'bus': events, 'rows': rows, 'edges': edges}


def run(args, work):
    executable = work / 'Mesen'
    shutil.copy2(args.mesen, executable)
    script = work / 'probe_sgb_transfer_window.lua'
    shutil.copyfile(Path(__file__).with_suffix('.lua'), script)
    firmware = work / 'Firmware'
    firmware.mkdir()
    model = int(args.model[-1])
    program = args.images / f'{args.model}.program.rom'
    boot_name = 'sgb.boot.rom' if args.original and model == 1 else f'{args.model}.boot.rom'
    boot = args.images / boot_name
    ipl = None if args.original else (args.images / 'spc700.rom').resolve()
    shutil.copyfile(program, firmware / f'SGB{model}.sfc')
    shutil.copyfile(boot, firmware / ('sgb_boot.bin' if model == 1 else 'sgb2_boot.bin'))
    (work / 'settings.json').write_text('{}\n')
    trace = work / 'transfer.csv'
    env = dict(os.environ, GBB_TRANSFER_TRACE=str(trace), GBB_TRANSFER_IPL=str(ipl) if ipl else '')
    env.setdefault('SDL_AUDIODRIVER', 'dummy')
    command = [executable, '--testRunner', f'--timeout={args.timeout}',
               f'--snes.region={args.region.capitalize()}', '--gameBoy.model=SuperGameboy',
               f'--gameBoy.useSgb2={str(model == 2).lower()}',
               '--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros',
               '--debug.scriptWindow.allowIoOsAccess=true']
    cases = {}
    phases = ((None, delay) for delay in dict.fromkeys(args.delay)) if args.delay else (
        (follow_up, None) for follow_up in dict.fromkeys(args.follow_up or (None,)))
    for follow_up, delay in phases:
        tag, cartridge = build_cart(work, follow_up, args.rgbasm, args.rgblink, delay=delay)
        trace.unlink(missing_ok=True)
        result = subprocess.run([*command, cartridge, script], cwd=work, env=env,
                                capture_output=True, timeout=args.timeout + 15)
        lines = trace.read_text().splitlines() if trace.is_file() else []
        if result.returncode or not lines or not lines[-1].startswith('complete,'):
            detail = (result.stdout + result.stderr).decode(errors='replace')[-350:]
            raise ValueError(f'{tag}: Mesen exited {result.returncode} before readback ({detail})')
        cases[tag] = {'cartridge_sha256': sha256(cartridge.read_bytes()).hexdigest(),
                      **read_observation(lines, ipl)}
    inputs = (args.mesen, script, program, boot) + ((ipl,) if ipl else ())
    return {'model': args.model, 'region': args.region, 'original': args.original, 'cases': cases,
            'image_sha256': {path.name: sha256(path.read_bytes()).hexdigest() for path in inputs}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mesen', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('region', choices=('ntsc', 'pal'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--original', action='store_true', help='use caller-owned reference firmware')
    experiment = parser.add_mutually_exclusive_group()
    experiment.add_argument('--follow-up', action='append', type=int, choices=(0, 1, 4),
                            help='send overlapping DATA_SND after this many guest frames')
    experiment.add_argument('--delay', action='append', type=int,
                            help='shift DATA_TRN from VBlank by 1–2400 iterations of 28 guest clocks')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--rgbasm', default='rgbasm')
    parser.add_argument('--rgblink', default='rgblink')
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink() or args.timeout < 1:
        parser.error('expected a fresh output path and a positive timeout')
    if args.delay and any(not 1 <= delay <= 2400 for delay in args.delay):
        parser.error('--delay must be between 1 and 2400 iterations')
    try:
        with TemporaryDirectory(prefix='gbb-sgb-transfer-window-') as name:
            report = run(args, Path(name))
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'SGB transfer observation failed: {error}\n')


if __name__ == '__main__':
    main()
