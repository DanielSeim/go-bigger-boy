#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert retail palette passwords through the caller's local firmware."""

import argparse
import hashlib
import re
import struct
from pathlib import Path
import tempfile

from check_sgb_portable_libretro import Harness, SNES_BUTTONS, WIDTH, HEIGHT


CORE_SHA256 = '65ce563f6f16a6e72f0c6b8ddf58b7e0be1e65656a392b956f55aa8072bde345'
VIEWPORT_SHA256 = '6308294368d7eebdd535a7a80a36563fec9874fb927e747cd321523663287597'
CGRAM = 197871                  # Exact bsnes 115 Libretro serialization build above.
STATE_SIZE = 336044
INITIAL = '704704704704'
DIGIT_X = (96, 104, 112, 120, 136, 144, 152, 160, 176, 184, 192, 200)


class DigitPositionError(ValueError):
    """The cursor did not edit the requested field."""


def password(text):
    if not re.fullmatch(r'(?:[0-9]{12}|[0-9]{4}-[0-9]{4}-[0-9]{4})', text):
        raise argparse.ArgumentTypeError('enter twelve digits as XXXX-XXXX-XXXX')
    return text.replace('-', '')


def read_passwords(path):
    requested = {}
    with path.open(encoding='utf-8') as source:
        for line_number, line in enumerate(source, 1):
            value = line.split('#', 1)[0].strip()
            if not value:
                continue
            try:
                key = password(value)
            except argparse.ArgumentTypeError as error:
                raise ValueError(f'{path}:{line_number}: {error}') from error
            if key in requested:
                raise ValueError(f'{path}:{line_number}: duplicate decimal palette password')
            requested[key] = None
            if len(requested) > 256:
                raise ValueError(f'{path}: expected 1–256 decimal palette passwords')
    if not requested:
        raise ValueError(f'{path}: expected 1–256 decimal palette passwords')
    return list(requested)


def index_selection(text):
    requested = set()
    for field in text.split(','):
        if not re.fullmatch(r'[0-9]{1,3}(?:-[0-9]{1,3})?', field):
            raise argparse.ArgumentTypeError('use decimal indices 0–999 or inclusive ranges')
        start, _, end = field.partition('-')
        start, end = int(start), int(end or start)
        if end < start or requested.intersection(range(start, end + 1)):
            raise argparse.ArgumentTypeError('index ranges must be increasing and disjoint')
        requested.update(range(start, end + 1))
    return sorted(requested)


def move(harness, frames, *keys):
    harness.pressed = {(0, SNES_BUTTONS[key]) for key in keys}
    for _ in range(frames):
        harness.core.retro_run()


def digit_masks(harness):
    data, width, height, pitch = harness.video_frame
    if (width, height) != (WIDTH, HEIGHT) or pitch < width * 4:
        raise ValueError(f'unexpected retail framebuffer {width}x{height}')
    return [tuple(sum(1 << (7 - column) for column in range(8)
                      if max(data[y * pitch + (x + column) * 4:y * pitch + (x + column) * 4 + 3]) < 75)
                  for y in range(23, 31)) for x in DIGIT_X]


def read_colors(harness):
    state = harness.snapshot()
    if len(state) != STATE_SIZE:
        raise ValueError(f'unrecognized bsnes state size {len(state)}')
    return struct.unpack_from('<4H', state, CGRAM)


def rendered_password(harness, digits):
    return ''.join(digits.get(mask, '?') for mask in digit_masks(harness))


def press_digit(harness, button):
    move(harness, 4, button)
    move(harness, 4)


def calibrate(harness, initial):
    # Authors supply no retail font and no table. Learn each displayed glyph
    # from one ordered sweep, then match the requested password in full.
    digits = {}
    move(harness, 14, 'left')
    move(harness, 4)
    if read_colors(harness) != initial:
        raise ValueError('moving to the password altered its initial palette')
    for value in (4, 5, 6, 7, 8, 9, 0, 1, 2, 3):
        at_digit = harness.snapshot()
        move(harness, 18, 'down')
        move(harness, 4)
        *prefix, mask = digit_masks(harness)
        if mask in digits or not any(mask):
            raise ValueError('retail editor did not display ten distinct digits')
        if value == 4:
            baseline = prefix
        elif prefix != baseline:
            raise ValueError('retail editor changed an unrelated password digit')
        digits[mask] = str(value)
        harness.restore(at_digit)
        press_digit(harness, 'a')
    return digits


def prepare(harness):
    for frames, keys in ((655, ()), (4, ('l', 'r')), (4, ()), (56, ('down',)), (4, ()),
                         (52, ('right',)), (4, ()), (4, ('a',)), (300, ()), (106, ('up',)), (4, ())):
        move(harness, frames, *keys)
    top = harness.snapshot()
    initial = read_colors(harness)
    digits = calibrate(harness, initial)
    harness.restore(top)
    move(harness, 1)
    if rendered_password(harness, digits) != INITIAL:
        raise ValueError('initial retail password differs from the verified editor layout')
    return top, initial, digits


def enter_digit(harness, at_digit, shown, index, digit, glyphs, *, save_position=False):
    harness.restore(at_digit)
    old = shown[index]
    distance = (int(digit) - int(old)) % 10
    for _ in range(min(distance, 10 - distance)):
        press_digit(harness, 'a' if distance <= 5 else 'b')
    colors = read_colors(harness)
    if any(word >= 0x8000 for word in colors):
        raise ValueError('the displayed palette contains an invalid RGB555 word')
    edited = harness.snapshot() if save_position else None
    # Read all digits with the cursor parked away from the password.
    move(harness, 8, 'down')
    move(harness, 4)
    expected = shown[:index] + digit + shown[index + 1:]
    actual = rendered_password(harness, glyphs)
    if actual != expected or read_colors(harness) != colors:
        raise DigitPositionError(f'password entry could not be verified at digit {index + 1} '
                                 f'(expected {expected}, rendered {actual})')
    return colors, edited


def locate_digit(harness, position, shown, index, glyphs, button, travel_times):
    probe = str((int(shown[index]) + 1) % 10)
    for travel in travel_times:
        harness.restore(position)
        move(harness, travel, button)
        move(harness, 4)
        focused = harness.snapshot()
        try:
            enter_digit(harness, focused, shown, index, probe, glyphs)
        except DigitPositionError:
            continue
        return focused
    raise DigitPositionError(f'could not locate editable password digit {index + 1}')


def convert_index_shade(harness, prepared, shade, requested):
    # Each shade uses the same three positioned fields. Save intermediate
    # states once and reuse them for all requested suffixes.
    top, initial, glyphs = prepared
    first = shade * 3
    values = {}

    def next_digit(edited, shown, index):
        try:
            return locate_digit(harness, edited, shown, index, glyphs,
                                'right', (4, 5, 3, 6, 2, 7, 1))
        except DigitPositionError:
            # The cursor can be on the edge of a cell. Go around via the
            # editor's top and right stops, then qualify the new position.
            harness.restore(edited)
            move(harness, 100, 'right', 'up')
            move(harness, 4)
            return from_right(harness.snapshot(), shown, index)

    def from_right(position, shown, index):
        travel = 14 + (DIGIT_X[-1] - DIGIT_X[index]) // 2
        return locate_digit(harness, position, shown, index, glyphs, 'left',
                            (travel + offset for offset in (0, -1, 1, -2, 2, -3, 3, -4, 4)))

    def sweep(depth, prefix, shown, at_digit, requests):
        index = first + depth
        groups = {}
        for text in requests:
            groups.setdefault(text[depth], []).append(text)
        for digit, group in groups.items():
            measured, edited = enter_digit(harness, at_digit, shown, index, digit, glyphs,
                                           save_position=depth < 2)
            if any(word != initial[col] for col, word in enumerate(measured) if col != shade):
                raise ValueError('editing a password index altered an unrelated shade')
            key = prefix + digit
            updated = shown[:index] + digit + shown[index + 1:]
            if depth == 2:
                values[key] = measured[shade]
            else:
                focused = next_digit(edited, updated, index + 1)
                sweep(depth + 1, key, updated, focused, group)

    focused = from_right(top, INITIAL, first)
    sweep(0, '', INITIAL, focused, requested)
    return values


def convert_indices(harness, prepared, requested):
    indices = [f'{index:03}' for index in requested]
    columns = [convert_index_shade(harness, prepared, shade, indices) for shade in range(4)]
    return [f'{index} ' + '-'.join(f'{column[index]:04X}' for column in columns) for index in indices]


def convert(harness, prepared, requested):
    top, initial, digits = prepared
    harness.restore(top)
    shown = list(INITIAL)
    colors = list(initial)
    # Work right to left. At the top edge the cursor can always be returned
    # to the right boundary. Account for the extra gap between each group.
    for digit in range(len(requested) - 1, -1, -1):
        old, new = shown[digit], requested[digit]
        if old == new:
            continue
        travel = 14 + (DIGIT_X[-1] - DIGIT_X[digit]) // 2
        step = (int(new) - int(old)) % 10
        for offset in (0, -1, 1, -2, 2, -3, 3, -4, 4):
            harness.restore(top)
            move(harness, travel + offset, 'left')
            move(harness, 4)
            on_digit = harness.snapshot()
            # Qualify the location by checking that one A edge changes
            # exactly the requested digit. Restore before entering it.
            press_digit(harness, 'a')
            move(harness, 18, 'down')
            move(harness, 4)
            expected = shown[:]
            expected[digit] = str((int(old) + 1) % 10)
            if rendered_password(harness, digits) == ''.join(expected):
                harness.restore(on_digit)
                break
        else:
            raise ValueError(f'could not locate editable password digit {digit + 1}')
        for _ in range(min(step, 10 - step)):
            press_digit(harness, 'a' if step <= 5 else 'b')
        measured = read_colors(harness)
        move(harness, 18, 'down')
        move(harness, 4)
        shown[digit] = new
        rendered = rendered_password(harness, digits)
        if rendered != ''.join(shown) or read_colors(harness) != measured:
            raise ValueError(f'password entry could not be verified at digit {digit + 1} '
                             f'(expected {"".join(shown)}, rendered {rendered})')
        shade = digit // 3
        if any(measured[index] != colors[index] for index in range(4) if index != shade):
            raise ValueError('editing a password digit altered an unrelated shade')
        colors[shade] = measured[shade]
        move(harness, 100, 'right', 'up')
        move(harness, 4)
        top = harness.snapshot()
    if shown != list(requested) or read_colors(harness) != tuple(colors):
        raise ValueError('final palette differs from the verified password edits')
    if any(word >= 0x8000 for word in colors):
        raise ValueError('the displayed palette contains an invalid RGB555 word')
    return '-'.join(f'{word:04X}' for word in colors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path, help='the documented bsnes 115 Libretro build')
    parser.add_argument('original', type=Path, help='your local SGB1 or SGB2 program image')
    parser.add_argument('viewport', type=Path, help='the authored portable suite viewport.gb')
    parser.add_argument('password', type=password, nargs='?')
    parser.add_argument('--password-file', type=Path, help='convert up to 256 passwords into builder mapping lines')
    parser.add_argument('--indices', type=index_selection, metavar='0-999',
                        help='measure each selected index at all four shade positions')
    parser.add_argument('--grouped-indices', action='store_true',
                        help='share verified editor states across indices with common prefixes')
    parser.add_argument('--mapping-line', action='store_true',
                        help='print a line for the portable builder’s --palette-passwords file')
    args = parser.parse_args()
    if sum(value is not None for value in (args.password, args.password_file, args.indices)) != 1:
        parser.error('supply a password, --password-file or --indices')
    if args.indices is not None and args.mapping_line:
        parser.error('--indices already uses the decimal index table format')
    if args.grouped_indices and args.indices is None:
        parser.error('--grouped-indices requires --indices')
    try:
        if args.indices is not None:
            requested = [f'{index:03}' * 4 for index in args.indices]
        else:
            requested = read_passwords(args.password_file) if args.password_file else [args.password]
        if hashlib.sha256(args.core.read_bytes()).hexdigest() != CORE_SHA256:
            raise ValueError('this reader requires the documented bsnes state layout')
        if hashlib.sha256(args.viewport.read_bytes()).hexdigest() != VIEWPORT_SHA256:
            raise ValueError('use the unmodified portable viewport input witness')
        with tempfile.TemporaryDirectory(prefix='gbb-sgb-palette-') as name:
            harness = Harness(args.core.resolve(), Path(name))
            harness.core.retro_init()
            try:
                harness.load(args.original.resolve(), args.viewport.resolve())
                try:
                    prepared = prepare(harness)
                    if args.grouped_indices:
                        lines = convert_indices(harness, prepared, args.indices)
                    else:
                        lines = []
                        for key in requested:
                            code = convert(harness, prepared, key)
                            if args.indices is not None:
                                code = f'{key[:3]} {code}'
                            elif args.password_file or args.mapping_line:
                                legacy = '-'.join(key[index:index + 4] for index in (0, 4, 8))
                                code = f'{legacy} {code}'
                            lines.append(code)
                finally:
                    harness.core.retro_unload_game()
            finally:
                harness.core.retro_deinit()
        print('\n'.join(lines))
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
