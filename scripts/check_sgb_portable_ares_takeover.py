#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify cartridge code calls both sound-transfer entries in ares."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from PIL import ImageGrab

from check_sgb_portable_ares import focus, shutdown_ares
from check_sgb_portable_suite import verify_inventory
from prepare_sgb_portable_ares import patch_ipl
from probe_sgb_apu_takeover import single_program_fixture


def check(args, work, manifest):
    ares = work / 'ares'
    ipl = (args.suite / 'spc700.rom').read_bytes()
    ares.write_bytes(patch_ipl(args.ares.read_bytes(), ipl))
    ares.chmod(0o700)
    firmware = (args.suite / f'{args.model}.sfc').resolve()
    game = work / 'takeover.gb'
    game.write_bytes(single_program_fixture(lead_frames=4, hook=args.alias, display=True))
    data = work / 'data/ares'
    data.mkdir(parents=True)
    (data / 'Database').symlink_to(args.database.resolve(), target_is_directory=True)
    env = dict(os.environ, XDG_DATA_HOME=str(data.parent), XDG_CONFIG_HOME=str(work / 'config'),
               SDL_AUDIODRIVER='dummy')
    (data / 'settings.bml').write_text('Hotkey\n  QuitEmulator: 0x1/0/12;;\n')
    region = manifest['region']
    preference = 'PAL, NTSC' if region == 'pal' else 'NTSC, PAL'
    command = [str(ares), '--system', 'Super Famicom', '--no-file-prompt',
               '--setting', f'Boot/Prefer={preference}', '--setting', 'Video/Multiplier=2',
               '--setting', 'Video/AspectCorrectionMode=None', '--setting', 'Video/ColorEmulation=false',
               str(firmware), str(game)]
    with (work / 'ares.log').open('w+') as log:
        app = subprocess.Popen(command, env=env, cwd=work, stdout=log, stderr=subprocess.STDOUT)
        observation = None
        try:
            limit = time.monotonic() + 70
            while time.monotonic() < limit and app.poll() is None:
                # The cartridge replaces the entire SNES picture with the
                # green backdrop only after the open IPL executes its code.
                screen = ImageGrab.grab(xdisplay=os.environ['DISPLAY']).convert('RGB')
                colors = screen.getcolors(maxcolors=screen.width * screen.height)
                green = sum(count for count, (r, g, b) in colors if r < 24 and g > 225 and b < 24)
                if green >= 512 * 440:
                    observation = green
                    focus(app)
                    break
                time.sleep(0.25)
            if observation is None:
                log.seek(0)
                raise RuntimeError(f'no completion backdrop: {log.read()[-500:]}')
        finally:
            shutdown = shutdown_ares(app, graceful=observation is not None)
    return {'format': 'gbb-ares-open-spc-takeover-v1', 'region': region,
            'model': args.model, 'alias': 'c576' if args.alias else 'c573',
            'result': 'green completion backdrop', 'green_pixels': observation, 'shutdown': shutdown,
            'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in (ares, firmware, game)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ares', type=Path)
    parser.add_argument('database', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--alias', action='store_true', help='call $C576 instead of $C573')
    args = parser.parse_args()
    if not os.environ.get('DISPLAY'):
        parser.error('run in an isolated X11 display with xvfb-run')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        verify_inventory(args.suite)
        manifest = json.loads((args.suite / 'manifest.json').read_text())
        with TemporaryDirectory(prefix='gbb-sgb-ares-takeover-') as name:
            report = check(args, Path(name), manifest)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if report['shutdown'] != 'quit hotkey':
            raise RuntimeError(f'{report["shutdown"]} after successful SPC takeover; see {args.output}')
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'ares SPC takeover check failed: {error}\n')


if __name__ == '__main__':
    main()
