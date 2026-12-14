#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify Game Boy battery writes across fresh Libretro subsystem sessions."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check_sgb_portable_libretro import Harness, verify_battery_picture
from check_sgb_portable_suite import verify_inventory

STAGES = ('write', 'read', 'erase', 'empty')


def session(core, firmware, game, storage, model, stage):
    harness = Harness(core, storage)
    harness.core.retro_init()
    try:
        harness.load(firmware, game)
        try:
            region = 'pal' if harness.core.retro_get_region() == 1 else 'ntsc'
            expected_region = 'pal' if firmware.read_bytes()[0x7FD9] == 2 else 'ntsc'
            if region != expected_region:
                raise ValueError(f'expected {expected_region} mode, got {region}')

            def check(saved, button=None, frames=30):
                harness.exercise(storage, model, stage, frames, button, capture=False,
                                 verifier=lambda rgb: verify_battery_picture(
                                     rgb, model, button, saved=saved))

            check(stage in ('read', 'erase'), frames=200)
            if stage in ('write', 'erase'):
                saved = stage == 'write'
                check(saved, 'start' if saved else 'select')
                check(saved)
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh report file')
    parser.add_argument('--stage', choices=STAGES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    core, suite, output = (path.resolve() for path in (args.core, args.suite, args.output))
    firmware = suite / f'{args.model}.sfc'
    game = suite / 'battery.gb'
    try:
        if args.stage:
            session(core, firmware, game, suite / 'saves', int(args.model[-1]), args.stage)
            return
        verify_inventory(suite)
        with TemporaryDirectory(prefix='gbb-sgb-battery-') as name:
            scratch = Path(name)
            saves = scratch / 'saves'
            saves.mkdir()
            for source in (firmware, game):
                (scratch / source.name).write_bytes(source.read_bytes())
            checks = {}
            for stage in STAGES:
                process = subprocess.run([sys.executable, __file__, str(core), str(scratch),
                                          args.model, str(output), '--stage', stage],
                                         capture_output=True, text=True, timeout=360)
                if process.returncode:
                    checks[stage] = process.stderr.strip() or f'exit {process.returncode}'
                    break
                checks[stage] = 'pass'
            saved_files = {str(path.relative_to(saves)): {
                'size': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                for path in saves.rglob('*') if path.is_file()}
            report = {'model': args.model, 'separate_processes': True, 'checks': checks,
                      'save_files_after_last_process': saved_files,
                      'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                 for path in (core, firmware, game)}}
        with output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        print(f'{args.model}: {sum(value == "pass" for value in checks.values())}/4 battery stages passed')
        if len(checks) != len(STAGES) or any(value != 'pass' for value in checks.values()):
            raise SystemExit(1)
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB battery observation failed: {error}\n')


if __name__ == '__main__':
    main()
