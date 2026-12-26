#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify an MBC3 timer-only cartridge across fresh SGB subsystem sessions."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from build_sgb_portable import FIXTURE
from check_sgb_portable_libretro import Harness, LEFT, TOP, WIDTH, expected_frame, verify_viewport_shades
from check_sgb_portable_suite import verify_inventory
from gb_hardware_rom import LOGO, checksums

STAGES = ('freeze', 'resume', 'cleared')


def build_rtc(work):
    obj = work / 'rtc.o'
    cart = work / 'rtc.gb'
    subprocess.run(['rgbasm', '-Wall', '-Wextra', '-I', str(FIXTURE.parent) + '/',
                    '-DGBB_RTC_WITNESS=1', '-o', obj, FIXTURE], check=True)
    subprocess.run(['rgblink', '-o', cart, obj], check=True)
    rom = bytearray(cart.read_bytes())
    if len(rom) > 0x8000 or rom[0x100:0x104] != bytes.fromhex('00 c3 50 01') or any(rom[0x104:0x150]):
        raise ValueError('invalid linked RTC cartridge layout')
    rom.extend(bytes(0x8000 - len(rom)))
    rom[0x104:0x134] = LOGO
    rom[0x134:0x140] = b'GBB SGB RTC '
    rom[0x144:0x147] = b'00\x03'
    rom[0x147] = 0x0F         # MBC3 timer and battery, no SRAM.
    rom[0x14B] = 0x33
    cart.write_bytes(checksums(rom))
    obj.unlink()
    return cart


def check_stage(core, work, model, stage):
    firmware = work / f'sgb{model}.sfc'
    harness = Harness(core, work)
    harness.core.retro_init()
    try:
        harness.load(firmware, work / 'rtc.gb')
        try:
            expected_region = int(firmware.read_bytes()[0x7FD9] == 2)
            if harness.core.retro_get_region() != expected_region:
                raise ValueError('core selected a different video region')

            def sample(marker, button=None, frames=30):
                indices = expected_frame(model, button)
                for y in range(TOP + 17 * 8, TOP + 18 * 8):
                    offset = y * WIDTH + LEFT + 19 * 8
                    indices[offset:offset + 8] = bytes([marker]) * 8
                harness.exercise(work, model, stage, frames, button, capture=False,
                                 verifier=lambda rgb: verify_viewport_shades(
                                     rgb, indices, f'{stage} RTC marker {marker}'))

            sample(3 if stage == 'resume' else 0, frames=200)
            if stage == 'freeze':
                sample(3, 'start')
                sample(3, frames=120)   # The seconds must remain frozen across two seconds.
            elif stage == 'resume':
                harness.exercise(work, model, stage, 8, 'a', capture=False, verifier=lambda _: None)
                sample(2, frames=180)
                sample(0, 'select')
                sample(0)
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh observation JSON')
    parser.add_argument('--stage', choices=STAGES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    core, suite, output = (path.resolve() for path in (args.core, args.suite, args.output))
    try:
        if args.stage:
            check_stage(core, suite, int(args.model[-1]), args.stage)
            return
        if output.exists():
            raise ValueError('report already exists')
        verify_inventory(suite)
        with TemporaryDirectory(prefix='gbb-sgb-rtc-') as name:
            work = Path(name)
            cart = build_rtc(work)
            firmware = work / f'{args.model}.sfc'
            firmware.write_bytes((suite / firmware.name).read_bytes())
            checks = {}
            for stage in STAGES:
                child = subprocess.run([sys.executable, '-B', __file__, str(core), str(work),
                                        args.model, str(output), '--stage', stage],
                                       capture_output=True, text=True, timeout=360)
                checks[stage] = 'pass' if child.returncode == 0 else child.stderr.strip() or f'exit {child.returncode}'
                if child.returncode:
                    break
            report = {'model': args.model, 'region': json.loads((suite / 'manifest.json').read_text())['region'],
                      'checks': checks, 'separate_processes': True,
                      'save_files': {p.name: p.stat().st_size for p in work.iterdir()
                                     if p.is_file() and p not in (cart, firmware)},
                      'sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in (core, cart, firmware)}}
        with output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        count = sum(value == 'pass' for value in checks.values())
        print(f'{args.model}: {count}/{len(STAGES)} RTC stages passed')
        if count != len(STAGES):
            raise SystemExit(1)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'SGB RTC observation failed: {error}\n')


if __name__ == '__main__':
    main()
