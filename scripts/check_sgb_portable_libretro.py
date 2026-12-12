#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the owned SGB viewport/cartridge witness through a Libretro SNES core."""

import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import sys

WIDTH, HEIGHT = 256, 224
LEFT, TOP = 48, 40
BUTTONS = {'right': 7, 'left': 6, 'up': 4, 'down': 5,
           'a': 8, 'b': 0, 'select': 2, 'start': 3}
COMMAND_STEPS = ('right', 'left', 'up', 'down', 'a', 'b', 'select', 'start')

ENV_GET_SYSTEM_DIRECTORY = 9
ENV_SET_PIXEL_FORMAT = 10
ENV_GET_LOG_INTERFACE = 27
ENV_GET_CORE_ASSETS_DIRECTORY = 30
ENV_GET_SAVE_DIRECTORY = 31
ENV_SET_SUBSYSTEM_INFO = 34
DEVICE_JOYPAD = 1
XRGB8888 = 1


class Game(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p),
                ('size', C.c_size_t), ('meta', C.c_char_p)]


class SystemInfo(C.Structure):
    _fields_ = [('name', C.c_char_p), ('version', C.c_char_p),
                ('extensions', C.c_char_p), ('need_fullpath', C.c_bool),
                ('block_extract', C.c_bool)]


class SubsystemRom(C.Structure):
    _fields_ = [('description', C.c_char_p), ('extensions', C.c_char_p),
                ('need_fullpath', C.c_bool), ('block_extract', C.c_bool),
                ('required', C.c_bool), ('memory', C.c_void_p),
                ('num_memory', C.c_uint)]


class Subsystem(C.Structure):
    _fields_ = [('description', C.c_char_p), ('identifier', C.c_char_p),
                ('roms', C.POINTER(SubsystemRom)), ('num_roms', C.c_uint), ('id', C.c_uint)]


def expected_frame(boot_model, pressed=None, *, command_fixture=False, changed=False):
    expected = bytearray(WIDTH * HEIGHT)
    pressed_column = tuple(BUTTONS).index(pressed) if pressed else None
    for row in range(18):
        for column in range(20):
            color = (row + column * 3) & 3
            if row == column == 0:
                color = boot_model
            elif not command_fixture and row == 1 and column < len(BUTTONS):
                color = 3 if column == pressed_column else 0
            elif changed and (row, column) == (2, 1):
                color = 3
            for line in range(8):
                start = (TOP + row * 8 + line) * WIDTH + LEFT + column * 8
                expected[start:start+8] = bytes([color]) * 8
    return expected


def verify_frame(frame, boot_model, pressed=None, *, command_fixture=False):
    """Check every pixel while allowing different cores' RGB color conversion."""
    colors = sorted(set(frame), reverse=True)
    if len(frame) != WIDTH * HEIGHT or len(colors) != 4:
        raise ValueError(f'expected a 256x224 four-shade frame, got {len(frame)} pixels and {len(colors)} shades')
    shade = bytes.maketrans(bytes(colors), bytes(range(4)))
    actual = frame.translate(shade)
    expected = expected_frame(boot_model, pressed, command_fixture=command_fixture)
    if actual != expected:
        first = next(i for i, pixel in enumerate(actual) if pixel != expected[i])
        raise ValueError(f'{pressed or "idle"}: pixel ({first % WIDTH},{first // WIDTH}) '
                         f'has shade {actual[first]}, expected {expected[first]}')


def verify_command_frame(rgb, boot_model, step):
    black, red, green, blue = (0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255)
    yellow, cyan, magenta, white = (255, 255, 0), (0, 255, 255), (255, 0, 255), (255, 255, 255)
    color_zero = {'b': cyan, 'select': magenta, 'start': white}.get(step, yellow)
    shades = (color_zero, green, blue, red) if step in ('select', 'start') else (color_zero, red, green, blue)
    if step in ('up', 'down'):
        expected = bytearray(bytes(yellow) * WIDTH * HEIGHT)
        if step == 'up':
            for row in range(TOP, TOP + 144):
                start = (row * WIDTH + LEFT) * 3
                expected[start:start + 160 * 3] = bytes(black) * 160
    else:
        changed = step in ('a', 'b', 'select', 'start')
        indices = expected_frame(boot_model, command_fixture=True, changed=changed)
        expected = b''.join(bytes(shades[index]) for index in indices)
    if len(rgb) != len(expected):
        raise ValueError(f'{step}: unexpected RGB framebuffer size')
    for channel, (actual, target) in enumerate(zip(rgb, expected)):
        if abs(actual - target) > 24:
            pixel = channel // 3
            offset = pixel * 3
            raise ValueError(f'{step}: pixel ({pixel % WIDTH},{pixel // WIDTH}) '
                             f'has RGB {tuple(rgb[offset:offset+3])}, expected {tuple(expected[offset:offset+3])}')


def verify_picture(rgb, boot_model, button=None, *, command_fixture=False, step=None):
    if command_fixture and step:
        verify_command_frame(rgb, boot_model, step)
        return
    if rgb[0::3] != rgb[1::3] or rgb[0::3] != rgb[2::3]:
        raise ValueError('framebuffer was not grayscale')
    verify_frame(rgb[0::3], boot_model, button, command_fixture=command_fixture)


class Harness:
    def __init__(self, path, output):
        self.core = C.CDLL(str(path))
        self.directory = C.create_string_buffer(str(output).encode())
        self.subsystem = None
        self.pixel_format = None
        self.video_frame = None
        self.button = None
        self.callbacks = []
        # A frontend may supply a no-op logger. Libretro log arguments are C
        # varargs, so this callback consumes only the fixed argument prefix.
        self.log_callback = C.CFUNCTYPE(None, C.c_int, C.c_char_p)(lambda level, message: None)
        self.callback('environment', C.c_bool, (C.c_uint, C.c_void_p), self.environment)
        self.callback('video_refresh', None, (C.c_void_p, C.c_uint, C.c_uint, C.c_size_t), self.video)
        self.callback('audio_sample', None, (C.c_int16, C.c_int16), lambda left, right: None)
        self.callback('audio_sample_batch', C.c_size_t, (C.c_void_p, C.c_size_t), lambda data, frames: frames)
        self.callback('input_poll', None, (), lambda: None)
        self.callback('input_state', C.c_int16, (C.c_uint,) * 4, self.input)
        self.core.retro_load_game_special.argtypes = (C.c_uint, C.POINTER(Game), C.c_size_t)
        self.core.retro_load_game_special.restype = C.c_bool

    def callback(self, name, result, args, handler):
        prototype = C.CFUNCTYPE(result, *args)
        callback = prototype(handler)
        setter = getattr(self.core, f'retro_set_{name}')
        setter.argtypes = (prototype,)
        setter.restype = None
        setter(callback)
        self.callbacks.append(callback)

    def environment(self, command, data):
        if command in (ENV_GET_SYSTEM_DIRECTORY, ENV_GET_CORE_ASSETS_DIRECTORY, ENV_GET_SAVE_DIRECTORY):
            C.cast(data, C.POINTER(C.c_void_p))[0] = C.addressof(self.directory)
            return True
        if command == ENV_SET_PIXEL_FORMAT:
            pixel_format = C.cast(data, C.POINTER(C.c_uint))[0]
            if pixel_format != XRGB8888:
                return False
            self.pixel_format = pixel_format
            return True
        if command == ENV_GET_LOG_INTERFACE:
            C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(self.log_callback, C.c_void_p).value
            return True
        if command == ENV_SET_SUBSYSTEM_INFO:
            for subsystem in C.cast(data, C.POINTER(Subsystem)):
                if not subsystem.identifier:
                    break
                if subsystem.identifier == b'sgb' and subsystem.num_roms == 2:
                    extensions = [subsystem.roms[i].extensions.split(b'|') for i in range(2)]
                    if sum(b'gb' in entry for entry in extensions) == 1:
                        self.subsystem = (subsystem.id, tuple(b'gb' in entry for entry in extensions))
            return True
        return False

    def input(self, port, device, index, button):
        return int(port == index == 0 and device == DEVICE_JOYPAD and button == self.button)

    def video(self, data, width, height, pitch):
        if data:
            self.video_frame = (C.string_at(data, height * pitch), width, height, pitch)

    def load(self, firmware, cartridge):
        if self.subsystem is None:
            raise RuntimeError('core did not advertise a two-ROM SGB subsystem')
        subsystem, slots = self.subsystem
        paths = [cartridge if is_gb else firmware for is_gb in slots]
        self.rom_buffers = [C.create_string_buffer(path.read_bytes()) for path in paths]
        games = (Game * 2)(*(Game(str(path).encode(), C.addressof(buf), len(buf) - 1, None)
                             for path, buf in zip(paths, self.rom_buffers)))
        if not self.core.retro_load_game_special(subsystem, games, len(games)):
            raise RuntimeError('core rejected the supplied SGB subsystem content')
        self.core.retro_set_controller_port_device(0, DEVICE_JOYPAD)

    def exercise(self, output, boot_model, name, frames, button=None, *, command_fixture=False, step=None):
        self.button = BUTTONS[button] if button else None
        for _ in range(frames):
            self.core.retro_run()
        if self.pixel_format != XRGB8888 or self.video_frame is None:
            raise RuntimeError('core did not supply an XRGB8888 frame')
        data, width, height, pitch = self.video_frame
        if (width, height) != (WIDTH, HEIGHT) or pitch < width * 4:
            raise RuntimeError(f'unexpected raw framebuffer dimensions {width}x{height}, pitch {pitch}')
        rgb = bytearray()
        for row in range(HEIGHT):
            for offset in range(row * pitch, row * pitch + WIDTH * 4, 4):
                pixel = int.from_bytes(data[offset:offset+4], sys.byteorder)
                rgb.extend(((pixel >> 16) & 255, (pixel >> 8) & 255, pixel & 255))
        (output / f'{name}.ppm').write_bytes(f'P6\n{WIDTH} {HEIGHT}\n255\n'.encode() + rgb)
        verify_picture(rgb, boot_model, button, command_fixture=command_fixture, step=step)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh directory for captures and the report')
    parser.add_argument('--commands', action='store_true', help='run the display command witness')
    args = parser.parse_args()
    suite, output = args.suite.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    firmware = suite / f'{args.model}.sfc'
    cartridge = suite / ('display-commands.gb' if args.commands else 'viewport.gb')
    boot = suite / f'{args.model}.boot.rom'
    if firmware.read_bytes()[-256:] != boot.read_bytes():
        raise ValueError('SFC boot trailer differs from the standalone GB boot image')
    harness = Harness(args.core.resolve(), output)
    info = SystemInfo()
    harness.core.retro_get_system_info(C.byref(info))
    boot_model = int(args.model[-1])
    harness.core.retro_init()
    try:
        harness.load(firmware, cartridge)
        try:
            harness.exercise(output, boot_model, 'cold', 150, command_fixture=args.commands)
            if args.commands:
                for button in COMMAND_STEPS:
                    harness.exercise(output, boot_model, button, 32, button, command_fixture=True, step=button)
                    harness.exercise(output, boot_model, f'{button}-released', 16, command_fixture=True, step=button)
            else:
                for button in BUTTONS:
                    harness.exercise(output, boot_model, button, 20, button)
                    harness.exercise(output, boot_model, f'{button}-released', 20)
            harness.core.retro_reset()
            harness.exercise(output, boot_model, 'reset', 150, command_fixture=args.commands)
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()
    report = {
        'core': info.name.decode(), 'core_version': info.version.decode(),
        'model': args.model, 'expected_boot_marker': boot_model,
        'boot_overlay_source': 'core-dependent; no external system files supplied',
        'cold_boot': 'pass', 'native_snes_viewport': 'pixel-exact shade pattern',
        'buttons_pressed_and_released': list(BUTTONS) if not args.commands else [],
        'display_command_steps': list(COMMAND_STEPS) if args.commands else [], 'reset': 'pass',
        'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in (args.core, firmware, cartridge)},
    }
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
