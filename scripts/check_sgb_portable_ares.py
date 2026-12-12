#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify portable SGB cold boot and controller input in ares v147 on X11."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from PIL import Image, ImageGrab

from check_sgb_portable_libretro import BUTTONS, HEIGHT, WIDTH, verify_frame

# ares v147 Xlib keyboard group, with A through H at input IDs 35..42.
# Bind each key to a separate position on the emulated SNES controller.
ARES_BINDINGS = ('Pad.Right', 'Pad.Left', 'Pad.Up', 'Pad.Down',
                 'B..East', 'A..South', 'Select', 'Start')


def viewport(display):
    screen = ImageGrab.grab(xdisplay=display).convert('RGB')
    # At 2x integer scale, each edge of the SNES screen is a white strip.
    # Find the top edge by its width instead of relying on window decorations.
    white = b'\xff' * (2 * WIDTH * 3)
    for y in range(screen.height - 2 * HEIGHT + 1):
        stripe = screen.crop((0, y, screen.width, y + 1)).tobytes()
        offset = stripe.find(white)
        if offset < 0 or offset % 3:
            continue
        x = offset // 3
        if screen.getpixel((x, y + 2 * HEIGHT - 1)) == (255, 255, 255):
            frame = screen.crop((x, y, x + 2 * WIDTH, y + 2 * HEIGHT))
            return frame.resize((WIDTH, HEIGHT), Image.Resampling.NEAREST)
    raise ValueError('could not locate the 512x448 ares picture')


def check(app, display, output, boot_model, name, button=None, max_wait=10):
    deadline = time.monotonic() + max_wait
    error = 'no frame captured'
    while time.monotonic() < deadline:
        if app.poll() is not None:
            raise RuntimeError(f'ares exited ({app.returncode}); see ares.log')
        try:
            frame = viewport(display)
            red, green, blue = frame.split()
            if red.tobytes() != green.tobytes() or red.tobytes() != blue.tobytes():
                raise ValueError('ares picture was not grayscale')
            verify_frame(red.tobytes(), boot_model, button)
            frame.save(output / f'{name}.png')
            return
        except ValueError as exc:
            error = str(exc)
        time.sleep(0.1)
    ImageGrab.grab(xdisplay=display).save(output / f'{name}-failure.png')
    raise RuntimeError(f'{name}: {error}; see ares.log and failure screenshot')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ares', type=Path, help='ares executable, with libraries on its search path')
    parser.add_argument('database', type=Path, help='ares v147 Database directory')
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh directory for captures and the report')
    args = parser.parse_args()
    if not os.environ.get('DISPLAY'):
        parser.error('run in an isolated X11 display, for example xvfb-run -a')
    for name in ('Super Famicom.bml', 'Super Famicom Boards.bml'):
        if not (args.database / name).is_file():
            parser.error(f'ares database is missing {name}')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    data = output / 'data/ares'
    data.mkdir(parents=True)
    (data / 'Database').symlink_to(args.database.resolve(), target_is_directory=True)
    settings = 'VirtualPad1\n' + ''.join(f'  {name}: 0x1/0/{35 + i};;\n'
                                         for i, name in enumerate(ARES_BINDINGS))
    (data / 'settings.bml').write_text(settings)
    env = dict(os.environ, XDG_DATA_HOME=str(data.parent), XDG_CONFIG_HOME=str(output / 'config'),
               SDL_AUDIODRIVER='dummy')
    firmware = args.suite.resolve() / f'{args.model}.sfc'
    cart = args.suite.resolve() / 'viewport.gb'
    boot = args.suite.resolve() / f'{args.model}.boot.rom'
    if firmware.read_bytes()[-256:] != boot.read_bytes():
        raise ValueError('SFC boot trailer differs from the standalone GB boot image')
    command = [str(args.ares.resolve()), '--system', 'Super Famicom', '--no-file-prompt',
               '--setting', 'Video/Multiplier=2', '--setting', 'Video/AspectCorrectionMode=None',
               '--setting', 'Video/ColorEmulation=false', '--setting',
               f'Paths/Saves={output}', str(firmware), str(cart)]
    boot_model = int(args.model[-1])
    display = env['DISPLAY']
    with (output / 'ares.log').open('w') as log:
        app = subprocess.Popen(command, env=env, cwd=output, stdout=log, stderr=subprocess.STDOUT)
        try:
            check(app, display, output, boot_model, 'cold')
            window, = subprocess.check_output(['xdotool', 'search', '--onlyvisible', '--pid',
                                               str(app.pid)], text=True, timeout=5).splitlines()
            subprocess.run(['xdotool', 'windowfocus', window], check=True, timeout=5)
            for button, key in zip(BUTTONS, 'abcdefgh'):
                subprocess.run(['xdotool', 'keydown', key], check=True, timeout=5)
                try:
                    check(app, display, output, boot_model, button, button)
                finally:
                    subprocess.run(['xdotool', 'keyup', key], check=True, timeout=5)
                check(app, display, output, boot_model, f'{button}-released')
        finally:
            if app.poll() is None:
                app.terminate()
                try:
                    app.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    app.kill()
                    app.wait(timeout=5)
    report = {
        'core': 'ares', 'model': args.model, 'expected_boot_marker': boot_model,
        'boot_overlay_source': '256-byte SFC trailer', 'cold_boot': 'pass',
        'native_snes_viewport': 'pixel-exact shade pattern',
        'buttons_pressed_and_released': list(BUTTONS),
        'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in (args.ares, firmware, cart, boot)},
    }
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
