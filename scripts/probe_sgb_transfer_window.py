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


def build_cart(work, follow_up, rgbasm, rgblink, *, delay=None, stable=False):
    tag = 'stamp' if follow_up is None else f'follow-up-{follow_up}'
    defines = [] if follow_up is None else ['-D', f'FOLLOW_UP={follow_up}']
    if stable:
        tag = 'stable'
        defines += ['-D', 'STABLE_PAYLOAD=1']
    if delay is not None:
        tag = f'{tag}-delay-{delay}'
        defines += ['-D', f'REQUEST_DELAY={delay}']
    obj = work / f'{tag}.o'
    linked = work / f'{tag}.raw'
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


def read_observation(lines, ipl, *, stable=False):
    events = []
    markers = {}
    rows = {index: {} for index in range(13)}
    edges = None
    deadline = None
    request_end = None
    for line in lines:
        kind, *data = line.split(',')
        if kind == 'deadline':
            if deadline is not None or not stable or len(data) != 1:
                raise ValueError('unexpected transfer deadline snapshot')
            deadline = bytes.fromhex(data[0])
            if len(deadline) != 4096:
                raise ValueError('incorrect transfer deadline snapshot size')
            continue
        values = tuple(map(int, data))
        if kind == 'marker':
            field, phase, clock = values
            markers[phase] = (field, clock)
        elif kind == 'row':
            row, value, count = values
            rows[row][value] = count
        elif kind == 'edges':
            edges = values
        elif kind == 'request_end':
            if request_end is not None or len(values) != 2:
                raise ValueError('unexpected request completion marker')
            request_end = values
        elif kind in ('packet', 'write'):
            events.append((kind, *values))
    if ipl is not None:
        reset = int.from_bytes(ipl.read_bytes()[-2:], 'little')
        if f'ipl,{reset}' not in lines:
            raise ValueError('replacement IPL reset vector did not execute')
    expected_markers = {0x57, 0xA5} if stable else {0x57, 0xA5, *range(1, 8)}
    if set(markers) != expected_markers or edges is None or request_end is None:
        raise ValueError('incomplete guest execution or WRAM readback')
    if not markers[0x57][1] < request_end[1] < markers[0xA5][1]:
        raise ValueError('request completion outside observation window')
    if any(sum(row.values()) != min(320, 4096 - index * 320) for index, row in rows.items()):
        raise ValueError('incomplete per-row WRAM records')
    observation = {'markers': markers, 'request_end': request_end, 'bus': events, 'rows': rows, 'edges': edges}
    if stable:
        if deadline is None:
            raise ValueError('missing transfer deadline snapshot')
        expected = bytes(value for tile in range(256) for line in range(8)
                         for value in (tile ^ (line * 17), (tile * 3 + line * 37) & 0xFF))
        observation['deadline'] = {
            'bytes': len(deadline), 'sha256': sha256(deadline).hexdigest(),
            'expected_sha256': sha256(expected).hexdigest(),
            'mismatched_bytes': sum(a != b for a, b in zip(deadline, expected, strict=True))}
    return observation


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
    env = dict(os.environ, GBB_TRANSFER_TRACE=str(trace), GBB_TRANSFER_IPL=str(ipl) if ipl else '',
               GBB_TRANSFER_STABLE=str(int(args.stable)))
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
        tag, cartridge = build_cart(work, follow_up, args.rgbasm, args.rgblink, delay=delay, stable=args.stable)
        trace.unlink(missing_ok=True)
        result = subprocess.run([*command, cartridge, script], cwd=work, env=env,
                                capture_output=True, timeout=args.timeout + 15)
        lines = trace.read_text().splitlines() if trace.is_file() else []
        if result.returncode or not lines or not lines[-1].startswith('complete,'):
            detail = (result.stdout + result.stderr).decode(errors='replace')[-350:]
            raise ValueError(f'{tag}: Mesen exited {result.returncode} before readback ({detail})')
        cases[tag] = {'cartridge_sha256': sha256(cartridge.read_bytes()).hexdigest(),
                      **read_observation(lines, ipl, stable=args.stable)}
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
    parser.add_argument('--stable', action='store_true',
                        help='check all 4096 bytes of a stable transfer at the fifth subsequent guest VBlank')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--rgbasm', default='rgbasm')
    parser.add_argument('--rgblink', default='rgblink')
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink() or args.timeout < 1:
        parser.error('expected a fresh output path and a positive timeout')
    if args.delay and any(not 1 <= delay <= 2400 for delay in args.delay):
        parser.error('--delay must be between 1 and 2400 iterations')
    if args.stable and args.follow_up:
        parser.error('--stable does not accept an overlapping DATA_SND')
    try:
        with TemporaryDirectory(prefix='gbb-sgb-transfer-window-') as name:
            report = run(args, Path(name))
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if args.stable and any(case['deadline']['mismatched_bytes'] for case in report['cases'].values()):
            parser.exit(1, 'stable transfer differed at the deadline, see report\n')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'SGB transfer observation failed: {error}\n')


if __name__ == '__main__':
    main()
