#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify portable SGB cold boot and controller input in ares on X11."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from PIL import Image, ImageGrab

from check_sgb_portable_libretro import (
    BUTTONS, HEIGHT, WIDTH, WITNESS_ROMS,
    add_witness_options, verify_battery_picture, verify_picture, witness_steps,
)

# ares v147 Xlib keyboard group, with A through H at input IDs 35..42.
# Bind each key to a separate position on the emulated SNES controller.
ARES_BINDINGS = ('Pad.Right', 'Pad.Left', 'Pad.Up', 'Pad.Down',
                 'B..East', 'A..South', 'Select', 'Start', 'Y..North')
INPUT_KEYS = dict(zip(BUTTONS, 'abcdefgh', strict=True))
REGION_PREFERENCES = {'ntsc': 'NTSC-J, NTSC-U, NTSC, PAL', 'pal': 'PAL, NTSC-J, NTSC-U, NTSC'}
HOTKEYS = {'SaveState': 5, 'LoadState': 8, 'QuitEmulator': 12}


def viewport_origin(screen, color=(255, 255, 255)):
    # Find the top edge at 2x integer scale without using window decorations.
    edge = bytes(color) * (2 * WIDTH)
    for y in range(screen.height - 2 * HEIGHT + 1):
        stripe = screen.crop((0, y, screen.width, y + 1)).tobytes()
        offset = stripe.find(edge)
        if offset < 0 or offset % 3:
            continue
        x = offset // 3
        if screen.getpixel((x, y + 2 * HEIGHT - 1)) == color:
            return x, y
    raise ValueError('could not locate the 512x448 ares picture')


def monochrome_origin(screen):
    # Look at the first scanline of a full repeating border tile.
    tile_width = 16
    for y in range(screen.height - 2 * HEIGHT + 1):
        stripe = screen.crop((0, y, screen.width, y + 1)).tobytes()
        for x in range(screen.width - 2 * WIDTH + 1):
            offset = x * 3
            tile = stripe[offset:offset + tile_width * 3]
            if tile == tile[:3] * tile_width:
                continue
            if stripe[offset:offset + 2 * WIDTH * 3] == tile * 32:
                return x, y
    raise ValueError('could not locate the 512x448 ares monochrome picture')


def check(app, display, output, boot_model, name, button=None, *, origin=None,
          witness='viewport', step=None, timeout=10, verify=None):
    deadline = time.monotonic() + timeout
    error = 'no frame captured'
    while time.monotonic() < deadline:
        if app.poll() is not None:
            raise RuntimeError(f'ares exited ({app.returncode}); see ares.log')
        try:
            screen = ImageGrab.grab(xdisplay=display).convert('RGB')
            edge = (255, 0, 0) if witness.startswith('header-invalid') else (255, 255, 255)
            if origin is not None:
                x, y = origin
            elif witness.startswith('header-invalid'):
                x, y = viewport_origin(screen, edge)
            else:
                x, y = monochrome_origin(screen)
            frame = screen.crop((x, y, x + 2 * WIDTH, y + 2 * HEIGHT))
            frame = frame.resize((WIDTH, HEIGHT), Image.Resampling.NEAREST)
            if verify:
                verify(frame.tobytes())
            else:
                verify_picture(frame.tobytes(), boot_model, button, witness=witness, step=step)
            frame.save(output / f'{name}.png')
            return x, y
        except ValueError as exc:
            error = str(exc)
        time.sleep(0.1)
    ImageGrab.grab(xdisplay=display).save(output / f'{name}-failure.png')
    raise RuntimeError(f'{name}: {error}; see ares.log and failure screenshot')


def press(key):
    subprocess.run(['xdotool', 'key', '--delay', '250', key], check=True, timeout=5)


def hold_hotkey(key):
    # ares samples keys while running frames. Keep the key down across
    # a polling interval even if the host is slower than real time.
    subprocess.run(['xdotool', 'keydown', key], check=True, timeout=5)
    try:
        time.sleep(0.5)
    finally:
        subprocess.run(['xdotool', 'keyup', key], check=True, timeout=5)


def verify_replay(args, app, display, output, boot_model, origin):
    if not args.replay:
        return {}
    with Image.open(output / 'cold.png') as image:
        cold = image.tobytes()

    def verify_changed_palette(pixels):
        shades = {pixels[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
                  for y in range(44, 184, 8) for x in range(52, 208, 8)}
        if len(shades) != 4 or all(max(shade) == min(shade) for shade in shades):
            raise ValueError('the gameplay palette has not changed')

    hold_hotkey('F5')
    results = {}
    try:
        # A persistent color change distinguishes a successful load from
        # simply replaying input on the current state.
        subprocess.run(['xdotool', 'keydown', 'i'], check=True, timeout=5)
        try:
            check(app, display, output, boot_model, 'changed-palette', origin=origin,
                  verify=verify_changed_palette)
        finally:
            subprocess.run(['xdotool', 'keyup', 'i'], check=True, timeout=5)
        results['changed-palette'] = 'pass'
        hold_hotkey('F8')
        check(app, display, output, boot_model, 'replay-cold', origin=origin)
        with Image.open(output / 'replay-cold.png') as restored:
            if restored.tobytes() != cold:
                raise ValueError('restored cold SNES picture differs')
        results['replay-cold'] = 'pass'
        key = INPUT_KEYS['a']
        subprocess.run(['xdotool', 'keydown', key], check=True, timeout=5)
        try:
            check(app, display, output, boot_model, 'replay-a', 'a', origin=origin)
        finally:
            subprocess.run(['xdotool', 'keyup', key], check=True, timeout=5)
        results['replay-a'] = 'pass'
        check(app, display, output, boot_model, 'replay-released', origin=origin)
        results['replay-released'] = 'pass'
        for expected, observed in (('a', 'replay-a'), ('a-released', 'replay-released')):
            with Image.open(output / f'{expected}.png') as before, Image.open(output / f'{observed}.png') as after:
                if before.tobytes() != after.tobytes():
                    raise ValueError(f'{observed}: replayed SNES picture differs')
    except (RuntimeError, ValueError) as error:
        results['error'] = str(error)
    return results


def battery_stage(app, display, output, boot_model, stage, timeout):
    def observe(label, button=None, *, saved, origin=None):
        return check(app, display, output, boot_model, label, origin=origin,
                     timeout=timeout if origin is None else 10,
                     verify=lambda rgb: verify_battery_picture(rgb, boot_model, button, saved=saved))

    origin = observe(f'{stage}-cold', saved=stage in ('read', 'erase'))
    focus(app)
    if stage not in ('write', 'erase'):
        return
    saved = stage == 'write'
    button = 'start' if saved else 'select'
    key = INPUT_KEYS[button]
    subprocess.run(['xdotool', 'keydown', key], check=True, timeout=5)
    try:
        observe(f'{stage}-pressed', button, saved=saved, origin=origin)
    finally:
        subprocess.run(['xdotool', 'keyup', key], check=True, timeout=5)
    observe(f'{stage}-released', saved=saved, origin=origin)


def focus(app):
    window, = subprocess.check_output(['xdotool', 'search', '--onlyvisible', '--pid',
                                       str(app.pid)], text=True, timeout=5).splitlines()
    subprocess.run(['xdotool', 'windowfocus', window], check=True, timeout=5)


def shutdown_ares(app, *, graceful):
    if app.poll() is not None:
        return 'exited' if app.returncode == 0 else 'quit error'
    if graceful:
        try:
            press('F12')
            return 'quit hotkey' if app.wait(timeout=5) == 0 else 'quit error'
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
    app.terminate()
    try:
        app.wait(timeout=5)
        return 'terminated'
    except subprocess.TimeoutExpired:
        app.kill()
    try:
        app.wait(timeout=5)
        return 'forced'
    except subprocess.TimeoutExpired:
        return 'timed out'


def run_battery(args, command, env, workspace, output, boot_model):
    results = {}
    for stage in ('write', 'read', 'erase', 'empty'):
        completed = False
        with (output / f'{stage}.log').open('w') as log:
            app = subprocess.Popen(command, env=env, cwd=workspace, stdout=log, stderr=subprocess.STDOUT)
            try:
                battery_stage(app, env['DISPLAY'], output, boot_model, stage, args.boot_timeout)
                completed = True
            except (RuntimeError, ValueError, subprocess.SubprocessError) as error:
                results[stage] = str(error)
            finally:
                status = shutdown_ares(app, graceful=completed)
        if not completed:
            break
        results[stage] = 'pass' if status == 'quit hotkey' else status
        if results[stage] != 'pass':
            break
    return results


def exercise_ares(args, output, workspace):
    data = workspace / 'data/ares'
    data.mkdir(parents=True)
    saves = workspace / 'saves'
    saves.mkdir()
    (data / 'Database').symlink_to(args.database.resolve(), target_is_directory=True)
    settings = 'VirtualPad1\n' + ''.join(f'  {name}: 0x1/0/{35 + i};;\n'
                                         for i, name in enumerate(ARES_BINDINGS))
    settings += 'Hotkey\n' + ''.join(f'  {name}: 0x1/0/{index};;\n'
                                    for name, index in HOTKEYS.items())
    (data / 'settings.bml').write_text(settings)
    env = dict(os.environ, XDG_DATA_HOME=str(data.parent), XDG_CONFIG_HOME=str(workspace / 'config'),
               SDL_AUDIODRIVER='dummy')
    source_firmware = args.suite.resolve() / f'{args.model}.sfc'
    firmware = workspace / source_firmware.name
    # ares v147 can write its slot alongside the SNES program even with
    # Paths/Saves set. Keep the validation suite sealed by its manifest.
    firmware.write_bytes(source_firmware.read_bytes())
    witness = f'header-{args.header}' if args.header else args.witness
    if args.battery:
        witness = 'battery'
        cart = workspace / 'battery.gb'
        cart.write_bytes((args.suite / 'battery.gb').read_bytes())
    else:
        cart = args.suite.resolve() / (f'{witness}.gb' if args.header else WITNESS_ROMS[witness])
    boot = args.suite.resolve() / f'{args.model}.boot.rom'
    image = firmware.read_bytes()
    if image[-256:] != boot.read_bytes():
        raise ValueError('SFC boot trailer differs from the standalone GB boot image')
    region_code = image[0x7FD9]
    regions = {0: 'ntsc', 2: 'pal'}
    if region_code not in regions:
        raise ValueError(f'unknown portable firmware region byte ${region_code:02X}')
    region = regions[region_code]
    preference = REGION_PREFERENCES[region]
    window_options = (['Video/WindowWidth=768', 'Video/WindowHeight=672',
                       'Video/Output=IntegerFixed', 'Video/FixedScale=2'] if args.ares_version == 148
                      else ['Video/Multiplier=2'])
    settings = [f'Boot/Prefer={preference}', 'Video/AspectCorrectionMode=None',
                'Video/ColorEmulation=false', f'Paths/Saves={saves}/', *window_options]
    command = [str(args.ares.resolve()), '--system', 'Super Famicom', '--no-file-prompt']
    for setting in settings:
        command.extend(('--setting', setting))
    command.extend((str(firmware), str(cart)))
    boot_model = int(args.model[-1])
    display = env['DISPLAY']
    shutdown = 'exited'
    replay = {}
    if args.battery:
        results = run_battery(args, command, env, workspace, output, boot_model)
        report = {'core': 'ares', 'ares_version': args.ares_version, 'model': args.model, 'firmware_region': region,
                  'region_preference': preference, 'battery_checks': results,
                  'save_files': {str(path.relative_to(saves)): path.stat().st_size
                                 for path in saves.rglob('*') if path.is_file()},
                  'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in (args.ares, firmware, cart, boot)}}
        (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))
        if len(results) != 4 or any(value != 'pass' for value in results.values()):
            raise SystemExit('ares battery witness failed, see report.json')
        return
    with (output / 'ares.log').open('w') as log:
        app = subprocess.Popen(command, env=env, cwd=workspace, stdout=log, stderr=subprocess.STDOUT)
        succeeded = False
        try:
            origin = check(app, display, output, boot_model, 'cold', witness=witness,
                           timeout=args.boot_timeout)
            focus(app)
            steps = (('right', None),) if args.header else witness_steps(witness)
            for button, step in steps:
                key = INPUT_KEYS[button]
                options = {'origin': origin, 'witness': witness, 'step': step}
                subprocess.run(['xdotool', 'keydown', key], check=True, timeout=5)
                try:
                    # The freeze witness must retain the frame across a later GB VRAM
                    # update. Start transmits two continuation packets after PAL12.
                    if witness not in ('viewport', 'commands'):
                        time.sleep(1.0)
                    elif witness == 'commands':
                        time.sleep(0.6)
                    check(app, display, output, boot_model, button, button, **options)
                finally:
                    subprocess.run(['xdotool', 'keyup', key], check=True, timeout=5)
                check(app, display, output, boot_model, f'{button}-released', **options)
            replay = verify_replay(args, app, display, output, boot_model, origin)
            succeeded = True
        finally:
            shutdown = shutdown_ares(app, graceful=succeeded)
    report = {
        'core': 'ares', 'ares_version': args.ares_version, 'model': args.model, 'expected_boot_marker': boot_model,
        'firmware_region': region, 'region_preference': preference,
        'witness': witness,
        'boot_overlay_source': '256-byte SFC trailer', 'cold_boot': 'pass',
        'native_snes_viewport': 'pixel-exact shade pattern',
        'shutdown': shutdown,
        'replay': replay,
        'buttons_pressed_and_released': list(BUTTONS) if witness == 'viewport' else [],
        'display_command_steps': [step for _, step in witness_steps(args.witness) if step],
        'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in (args.ares, firmware, cart, boot)},
    }
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    if 'error' in replay or shutdown in ('timed out', 'quit error'):
        raise SystemExit('ares replay or teardown failed, see report.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ares', type=Path, help='ares executable, with libraries on its search path')
    parser.add_argument('database', type=Path, help='ares v147 Database directory')
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh directory for captures and the report')
    parser.add_argument('--boot-timeout', type=int, default=10,
                        help='seconds to wait for the full initial viewport on this host')
    parser.add_argument('--ares-version', type=int, choices=(147, 148), default=147,
                        help='ares desktop settings schema')
    parser.add_argument('--replay', action='store_true', help='save and restore the viewport with ares hotkeys')
    parser.add_argument('--battery', action='store_true', help='test cartridge battery RAM across four fresh launches')
    add_witness_options(parser)
    args = parser.parse_args()
    if not 1 <= args.boot_timeout <= 120:
        parser.error('--boot-timeout must be between 1 and 120 seconds')
    if args.replay and (args.header or args.witness != 'viewport'):
        parser.error('--replay requires the viewport witness')
    if args.battery and (args.replay or args.header or args.witness != 'viewport'):
        parser.error('--battery selects its own cartridge and cannot be combined with another witness')
    if not os.environ.get('DISPLAY'):
        parser.error('run in an isolated X11 display, for example xvfb-run -a')
    for name in ('Super Famicom.bml', 'Super Famicom Boards.bml'):
        if not (args.database / name).is_file():
            parser.error(f'ares database is missing {name}')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(prefix='gbb-sgb-ares-') as workspace:
        exercise_ares(args, output, Path(workspace))


if __name__ == '__main__':
    main()
