#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the owned SGB viewport/cartridge witness through a Libretro SNES core."""

import argparse
from array import array
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct
import sys
import wave
from gb_hardware_rom import checksums
from build_sgb_portable import SETTLED_GAIN_FIELDS, SETTLED_GAIN_WITNESSES, standard_palette_indices
from build_sgb_noise_fixture import CASES as NOISE_CASES
from build_sgb_slide_context_fixture import (
    CASES as SLIDE_CONTEXT_CASES, OVERLAP_CASES as SLIDE_OVERLAP_CASES,
)
from build_sgb_subroutine_fixture import ZERO_CALL_CASES
from build_sgb_vendor_music_fixture import (
    LIVE_TEMPO_CASES, TEMPO_ORDER_CASES, SONG_GAIN_ORDER_CASES, VOICE_GAIN_ORDER_CASES,
    SOLO_GAIN_CASES, PAN_CANCEL_CASES, PAN_ASSIGN_CASES, PATTERN_LEADING_CASES, PATTERN_CARRY_CASES, VOICE_FADE_CASES,
    PATTERN_TAIL_PAN_CASES, PATTERN_TAIL_GAIN_CASES, SOLO_TAIL_GAIN_CASES,
    PAIRED_ENVELOPE_CASES,
    PAIRED_SLIDE_CASES, PAIRED_TREMOLO_CASES, ECHO_CHAIN_PLAYBACK_CASES, ECHO_PRELOAD_CASES,
    RAPID_FALLBACK_ECHO_CASES, ENVELOPE_SLIDE_CASES,
    ACTIVE_CATALOG_ORDERS, APPENDED_SAMPLE_CASES, BOUND_CATALOG_UPDATES, BOUND_SAMPLE_UPDATES,
    BRR_ALTERNATE_LOOP_CASES, BRR_SPLIT_CASES, LEGACY_SCORE_SAMPLE_CASES, RESIDENT_CATALOG_CASES,
    LOW_SAMPLE_SOURCE_CASES,
    ASSET_RELOCATION_CASES, ASSET_STREAM_CASES, ASSET_TUNING_CASE, FAST_SAMPLE_STREAM_CASES, PHRASE_BRANCH_CASES,
    BOUNDARY_CASES, BOUNDARY_CONTROL_CASES, PATTERN_FINAL_CASES, PATTERN_HANDOFF_CASES, SCORE_RANGE_CASES,
    SOUND_UPLOAD_ORDER_CASES, TRANSPOSE_OWNER_CASES, TRANSPOSE_TAIL_CASES, LONG_SCORE_CASES,
    EMPTY_CHANNEL_CASES, FAST_LONG_SCORE_CASES, LONG_SCORE_REJECTIONS, LONG_SCORE_TEMPOS, MAX_COUNT_SCORE_CASES,
    PHRASE_EMPTY_STOP_CASES, PHRASE_LOOP_CASES, REPEAT_WIDTH_CASES,
    WIDE_COUNTED_THEN_CROSS_LOOP_CASE, WIDE_COUNTED_THEN_LOOP_CASE,
    WIDE_COUNTED_THEN_OFFSET_LOOP_CASE,
    WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_COUNTED_CASE, WIDE_CROSS_EXTENDED_CASE,
    WIDE_CROSS_FOUR_CASE, WIDE_CROSS_FULL_CASE, WIDE_CROSS_FULL_PLANE_CASE, WIDE_CROSS_LARGE_COUNTS,
    WIDE_CROSS_LARGE_INVALID_CASE, WIDE_CROSS_OFFSET_CASE,
    WIDE_CROSS_READ_BUDGET_CASE, WIDE_CROSS_THREE_CASE, WIDE_CROSS_TWO_CASE, WIDE_CROSS_VERBOSE_CASE,
    WIDE_HISTORY_RESET_CASE,
    WIDE_PHRASE_LOOP_CASES, WIDE_SEQUENTIAL_COUNTED_CASE)

WIDTH, HEIGHT = 256, 224
LEFT, TOP = 48, 40
BUTTONS = {'right': 7, 'left': 6, 'up': 4, 'down': 5,
           'a': 8, 'b': 0, 'select': 2, 'start': 3}
SNES_BUTTONS = BUTTONS | {'l': 10, 'r': 11, 'x': 9, 'y': 1}
ATTR_STEPS = ('palette-pairs', 'vertical-split', 'horizontal-split', 'lines',
              'blocks', 'row-major-360', 'column-major', 'invalid-counts')
ATTR_BOUND_STEPS = ('palette-pairs', 'right-edge', 'bottom-edge', 'both-edges',
                    'wholly-outside', 'far-edge', 'in-range')
ATTR_DIVIDER_STEPS = ('palette-pairs', 'outside-right', 'outside-bottom', 'far-right',
                      'far-bottom', 'last-column', 'last-row')
TRANSFER_STEPS = ('before-transfer', 'setup-freeze', 'first-transfer', 'set-while-frozen',
                  'cancel-freeze', 'black-transfer', 'set-replacement', 'unmasked-transfer')
ATTRIBUTE_FILE_STEPS = ('before-transfer', 'setup-freeze', 'first-transfer', 'set-last-file',
                        'reject-invalid-files', 'set-first-file', 'replace-and-apply', 'palettes-only')
BORDER_STEPS = ('low-tiles', 'first-map', 'high-tiles', 'freeze', 'black', 'backdrop',
                'cancel-freeze', 'replace-map')
WRAM_STEPS = ('send-near-code', 'jump-near', 'palette-after-return', 'transfer-far-code',
              'reject-wrapping-write', 'jump-far', 'transfer-mirror-code', 'jump-mirror')
LCD_STEPS = (('right', 'lcd-off'), ('left', 'lcd-on'))
RETAIL_COMMAND_STEPS = tuple(zip(tuple(BUTTONS)[:6], (
    'control-yellow', 'test-enable', 'obj-enable', 'test-disable', 'obj-disable', 'control-cyan')))
MONOCHROME_WITNESSES = tuple(f'header-{case}' for case in (
    'dmg', 'old-license', 'marioland', 'marioland2', 'same-prefix', 'same-title',
    'marioland-new-license', 'marioland2-alternate', 'marioland-dual',
    'alleyway-unlicensed', 'tetris-unrelated', 'tetris-prefix',
    'alleyway', 'balloon-kid', 'baseball', 'cookie-japan', 'dr-mario', 'f1race', 'gbwars', 'golf', 'hoshinoka-bi',
    'kaeru', 'kaeru-other-license', 'kaeru-prefix', 'kid-icarus', 'kirby',
    'kirby-pinball', 'kirby-pinball-other-license',
    'mario-yoshi', 'metroid2', 'qix', 'qix-other-license', 'solarstriker', 'tennis', 'tetris', 'tetris-2',
    'wario', 'world-cup', 'x', 'x-prefix', 'yakuman', 'yoshi-cookie', 'yoshi-japan', 'zelda', 'zelda-other-license'))
HEADER_CASES = tuple(name.removeprefix('header-') for name in MONOCHROME_WITNESSES) + (
    'invalid-logo', 'invalid-checksum')
WITNESS_ROMS = {'viewport': 'viewport.gb', 'commands': 'display-commands.gb',
                'attributes': 'attribute-commands.gb', 'transfers': 'palette-transfer.gb',
                'masked-palettes': 'masked-palettes.gb',
                'attribute-files': 'attribute-files.gb', 'attribute-only': 'attribute-only.gb',
                'attribute-bounds': 'attribute-bounds.gb',
                'attribute-divider': 'attribute-divider.gb',
                'borders': 'border-commands.gb',
                'multiplayer': 'multiplayer.gb', 'audio': 'audio-commands.gb',
                'sound-transfers': 'sound-transfers.gb', 'wram': 'wram-commands.gb',
                'all-effects': 'all-effects.gb', 'attraction': 'attraction.gb',
                'resident-music': 'resident-music.gb',
                'lcd': 'lcd-lifecycle.gb', 'retail-commands': 'retail-commands.gb',
                'menu-commands': 'menu-commands.gb'}
RGB = {
    'w': bytes((255, 255, 255)), 'r': bytes((255, 0, 0)), 'g': bytes((0, 255, 0)),
    'b': bytes((0, 0, 255)), 'y': bytes((255, 255, 0)), 'c': bytes((0, 255, 255)),
    'm': bytes((255, 0, 255)),
}

ENV_GET_SYSTEM_DIRECTORY = 9
ENV_SET_PIXEL_FORMAT = 10
ENV_GET_LOG_INTERFACE = 27
ENV_GET_CORE_ASSETS_DIRECTORY = 30
ENV_GET_SAVE_DIRECTORY = 31
ENV_SET_SUBSYSTEM_INFO = 34
DEVICE_JOYPAD = 1
DEVICE_MOUSE = 2
DEVICE_MULTITAP = 257
XRGB8888 = 1


class Game(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p),
                ('size', C.c_size_t), ('meta', C.c_char_p)]


class SystemInfo(C.Structure):
    _fields_ = [('name', C.c_char_p), ('version', C.c_char_p),
                ('extensions', C.c_char_p), ('need_fullpath', C.c_bool),
                ('block_extract', C.c_bool)]


class SystemAvInfo(C.Structure):
    _fields_ = [('base_width', C.c_uint), ('base_height', C.c_uint),
                ('max_width', C.c_uint), ('max_height', C.c_uint), ('aspect_ratio', C.c_float),
                ('fps', C.c_double), ('sample_rate', C.c_double)]


class SubsystemRom(C.Structure):
    _fields_ = [('description', C.c_char_p), ('extensions', C.c_char_p),
                ('need_fullpath', C.c_bool), ('block_extract', C.c_bool),
                ('required', C.c_bool), ('memory', C.c_void_p),
                ('num_memory', C.c_uint)]


class Subsystem(C.Structure):
    _fields_ = [('description', C.c_char_p), ('identifier', C.c_char_p),
                ('roms', C.POINTER(SubsystemRom)), ('num_roms', C.c_uint), ('id', C.c_uint)]


def expected_frame(boot_model, pressed=None, *, command_fixture=False, changed=False, players=None):
    expected = bytearray(WIDTH * HEIGHT)
    pressed_column = tuple(BUTTONS).index(pressed) if pressed else None
    for row in range(18):
        for column in range(20):
            color = (row + column * 3) & 3
            if row == column == 0:
                color = boot_model
            elif players is not None and 1 <= row <= 4 and column <= len(BUTTONS):
                keys = players[row - 1] if row <= len(players) else ()
                color = 2 if column == len(BUTTONS) and row <= len(players) else 0
                if column < len(BUTTONS) and tuple(BUTTONS)[column] in keys:
                    color = 3
            elif not command_fixture and row == 1 and column < len(BUTTONS):
                color = 3 if column == pressed_column else 0
            elif changed and (row, column) == (2, 1):
                color = 3
            for line in range(8):
                start = (TOP + row * 8 + line) * WIDTH + LEFT + column * 8
                expected[start:start+8] = bytes([color]) * 8
    return expected


def with_default_border(picture, model):
    # Construct the replacement's geometric pattern and its solid bevel.
    levels = (214, 173, 123) if model == 1 else (206, 148, 107)
    frame = bytearray(picture)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if LEFT <= x < LEFT + 160 and TOP <= y < TOP + 144:
                continue
            if LEFT - 8 <= x < LEFT + 168 and TOP - 8 <= y < TOP + 152:
                level = levels[2]
            elif model == 1:
                level = levels[(x + y) % 2]
            else:
                level = levels[((x + y - 2) % 4) == 0]
            offset = (y * WIDTH + x) * 3
            frame[offset:offset + 3] = bytes([level]) * 3
    return frame


def verify_viewport_shades(rgb, indices, label):
    # Cores convert RGB555 differently. Match ordered shades in the viewport
    # exactly, including each channel, and check the frame art separately.
    def rows(pixels, channels):
        for y in range(TOP, TOP + 144):
            start = y * WIDTH + LEFT
            yield pixels[start * channels:(start + 160) * channels]

    viewport = b''.join(rows(rgb, 3))
    colors = sorted(set(viewport[::3]), reverse=True)
    if len(colors) != 4 or viewport[::3] != viewport[1::3] or viewport[::3] != viewport[2::3]:
        raise ValueError(f'{label}: expected four grayscale viewport shades')
    shade = bytes.maketrans(bytes(colors), bytes(range(4)))
    actual = viewport[::3].translate(shade)
    expected = b''.join(rows(indices, 1))
    if actual != expected:
        first = next(i for i, pixel in enumerate(actual) if pixel != expected[i])
        raise ValueError(f'{label}: viewport pixel ({first % 160},{first // 160}) '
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
    verify_rgb(rgb, with_default_border(expected, boot_model), step)


def attribute_map(step):
    grid = [[0] * 20 for _ in range(18)]
    if step == 'palette-pairs':
        return grid
    if step == 'vertical-split':
        return [[0] * 5 + [1] + [2] * 14 for _ in grid]
    for row in range(18):
        grid[row] = [1 if row < 4 else 2 if row == 4 else 3] * 20
    if step == 'horizontal-split':
        return grid
    if step == 'lines':
        for row in grid:
            row[0], row[19] = 1, 2
        grid[0] = [3] * 19 + [2]
        grid[-1] = [0] * 20
        return grid
    if step == 'blocks':
        for row in range(18):
            for col in range(20):
                if 2 < col < 7 and 2 < row < 6:
                    grid[row][col] = 1
                elif 2 <= col <= 7 and 2 <= row <= 6:
                    grid[row][col] = 2
                else:
                    grid[row][col] = 3
                if row <= 1 and col <= 1 or (10 <= row <= 13 and 10 <= col <= 13
                                            and (row in (10, 13) or col in (10, 13))):
                    grid[row][col] = 0
        return grid
    row_pattern = (0, 1, 2, 3, 3, 2, 1, 0, 0, 3, 2, 1)
    grid = [[row_pattern[(row * 20 + col) % 12] for col in range(20)] for row in range(18)]
    if step == 'row-major-360':
        return grid
    column_pattern = (3, 2, 1, 0, 0, 3, 1, 2, 3, 0, 2, 1, 1, 2, 3, 0)
    for i in range(45):
        col, row = divmod(i + 16, 18)
        grid[row][col] = column_pattern[i % 16]
    if step == 'invalid-counts':
        for row in range(18):
            for col in range(20):
                if not (4 < row < 15 and 4 < col < 15):
                    grid[row][col] = 1
    return grid


def verify_attribute_frame(rgb, boot_model, step):
    verify_tile_palettes(rgb, boot_model, step, ('wrgb', 'wgbr', 'wycm', 'wmyc'),
                         attribute_map(step))


def verify_attribute_bounds(rgb, boot_model, step):
    grid = [[0] * 20 for _ in range(18)]
    rectangles = {'right-edge': (16, 2, 20, 6), 'bottom-edge': (3, 14, 7, 18),
                  'both-edges': (16, 14, 20, 18), 'far-edge': (16, 14, 255, 255),
                  'in-range': (16, 2, 19, 6)}
    if step in rectangles:
        left, top, right, bottom = rectangles[step]
        for y, row in enumerate(grid):
            for x in range(len(row)):
                if left < x < right and top < y < bottom:
                    row[x] = 1
                elif left <= x <= right and top <= y <= bottom:
                    row[x] = 2
                else:
                    row[x] = 3
    elif step == 'wholly-outside':
        grid = [[3] * 20 for _ in grid]
    verify_tile_palettes(rgb, boot_model, step, ('wrgb', 'wgbr', 'wycm', 'wmyc'), grid)


def verify_attribute_divider(rgb, boot_model, step):
    grid = [[0 if step == 'palette-pairs' else 3] * 20 for _ in range(18)]
    if step == 'last-column':
        for row in grid:
            row[-1] = 2
    elif step == 'last-row':
        grid[-1] = [2] * 20
    verify_tile_palettes(rgb, boot_model, step, ('wrgb', 'wgbr', 'wycm', 'wmyc'), grid)


def verify_transfer_frame(rgb, boot_model, step):
    if step == 'before-transfer':
        verify_picture(rgb, boot_model, witness='transfers')
        return
    if step in ('black-transfer', 'black-before-first-palette'):
        expected = bytearray(RGB['w'] * WIDTH * HEIGHT)
        for row in range(TOP, TOP + 144):
            start = (row * WIDTH + LEFT) * 3
            expected[start:start + 160 * 3] = bytes(160 * 3)
        verify_rgb(rgb, with_default_border(expected, boot_model), step)
        return
    palettes = {
        'setup-freeze': ('wrgb', 'wgbr', 'wycm', 'wmyc'),
        'first-transfer': ('wrgb', 'wgbr', 'wycm', 'wmyc'),
        'set-while-frozen': ('wrgb', 'wgbr', 'wycm', 'wmyc'),
        'cancel-freeze': ('wrgb', 'wmcg', 'wcyr', 'wbry'),
        'set-replacement': ('mryc', 'mgbr', 'myrg', 'mybc'),
        'unmasked-transfer': ('ymcg', 'yrgb', 'ybry', 'ycyr'),
    }
    verify_tile_palettes(rgb, boot_model, step, palettes[step],
                         [[col // 5 for col in range(20)]] * 18,
                         changed=step in ('cancel-freeze', 'set-replacement', 'unmasked-transfer'))


def verify_tile_palettes(rgb, boot_model, step, palettes, grid, *, changed=False):
    indices = expected_frame(boot_model, command_fixture=True, changed=changed)
    expected = bytearray(RGB[palettes[0][0]] * WIDTH * HEIGHT)
    for row, attributes in enumerate(grid):
        for col, palette in enumerate(attributes):
            x, y = LEFT + 8 * col, TOP + 8 * row
            color = RGB[palettes[palette][indices[y * WIDTH + x]]]
            for line in range(8):
                start = ((y + line) * WIDTH + x) * 3
                expected[start:start+24] = color * 8
    verify_rgb(rgb, with_default_border(expected, boot_model), step)


def verify_attribute_file_frame(rgb, boot_model, step):
    if step == 'before-transfer':
        verify_picture(rgb, boot_model, witness='attribute-files')
        return
    default_palettes = ('wrgb', 'wgbr', 'wycm', 'wmyc')
    palettes = default_palettes
    changed = False
    if step in ('setup-freeze', 'first-transfer'):
        rows = ('0' * 20,)
    elif step in ('set-last-file', 'reject-invalid-files'):
        rows = ('22110123000033331032', '01231111222203213210')
    elif step == 'set-first-file':
        rows = ('01233210032110322103',)
        changed = True
    else:
        rows = ('32103333111122220123',)
        changed = True
        if step == 'replace-and-apply':
            palettes = ('ymyc', 'yycm', 'ygbr', 'yrgb')
    grid = [tuple(map(int, rows[row % len(rows)])) for row in range(18)]
    verify_tile_palettes(rgb, boot_model, step, palettes, grid, changed=changed)


def verify_attribute_only(rgb, boot_model, step):
    palette = 0 if step == 'upload-attributes' else 1
    verify_tile_palettes(rgb, boot_model, step, ('wrgb', 'wgbr', 'wycm', 'wmyc'),
                         [[palette] * 20] * 18)


def verify_border_frame(rgb, boot_model, step):
    if step == 'low-tiles':
        verify_picture(rgb, boot_model, witness='borders')
        return
    expected = bytearray(RGB['w'] * WIDTH * HEIGHT)
    if step != 'backdrop':
        if step == 'black':
            shades = (bytes(3),) * 4
        else:
            shades = tuple(bytes([level]) * 3 for level in (255, 173, 82, 16))
        indices = expected_frame(boot_model, command_fixture=True,
                                 changed=step in ('cancel-freeze', 'replace-map'))
        for y in range(TOP, TOP + 144):
            for x in range(LEFT, LEFT + 160):
                position = y * WIDTH + x
                expected[3 * position:3 * position + 3] = shades[indices[position]]
    palettes = ({1: 'r', 2: 'g', 3: 'c', 12: 'm', 15: 'w'},
                {1: 'y', 2: 'c', 3: 'r', 12: 'b', 15: 'w'},
                {1: 'm', 2: 'y', 3: 'g', 12: 'b', 15: 'y'})
    if step == 'replace-map':
        palettes = palettes[1:] + palettes[:1]
    for row in range(HEIGHT // 8):
        for col in range(WIDTH // 8):
            if (row, col) == (5, 6):
                tile, palette, flip_x, flip_y = 1, 2, False, False
            elif (row, col) == (12, 12) or (row == 27 and col not in (0, 31)):
                tile, palette, flip_x, flip_y = 128, 1, False, False
            elif 5 <= row < 23 and 6 <= col < 26:
                continue
            elif col in (0, 31):
                tile, palette, flip_x, flip_y = (127, 1, False, False) if col == 0 else (255, 2, False, False)
            else:
                tile, palette, flip_x, flip_y = 1, col % 3, col % 2, row % 2
            if tile >= 128 and step == 'first-map':
                continue
            for y in range(8):
                for x in range(8):
                    if tile == 1:
                        if bool(y >= 4) != bool(flip_y):
                            continue
                        color = 2 if bool(x >= 4) != bool(flip_x) else 1
                    else:
                        color = {127: 3, 128: 12, 255: 15}[tile]
                    output_y = row * 8 + y - 1
                    if output_y < 0:
                        continue
                    offset = (output_y * WIDTH + col * 8 + x) * 3
                    expected[offset:offset+3] = RGB[palettes[palette][color]]
    verify_rgb(rgb, expected, step)


def verify_rgb(rgb, expected, step, *, origin=0):
    if len(rgb) != len(expected):
        raise ValueError(f'{step}: unexpected RGB framebuffer size')
    for channel, (actual, target) in enumerate(zip(rgb, expected)):
        if abs(actual - target) > 24:
            pixel = channel // 3
            offset = pixel * 3
            absolute_pixel = origin + pixel
            raise ValueError(f'{step}: pixel ({absolute_pixel % WIDTH},{absolute_pixel // WIDTH}) '
                             f'has RGB {tuple(rgb[offset:offset+3])}, expected {tuple(expected[offset:offset+3])}')


def verify_picture(rgb, boot_model, button=None, *, witness='viewport', step=None, players=None):
    if witness.startswith('header-invalid'):
        verify_cartridge_error(rgb, witness)
        return
    if witness in MONOCHROME_WITNESSES:
        verify_monochrome_picture(rgb, boot_model, button, witness)
        return
    if witness == 'wram' and step:
        backdrop = {
            'send-near-code': 'w', 'jump-near': 'r', 'jump-far': 'b',
            'transfer-mirror-code': 'b', 'jump-mirror': 'm',
        }.get(step, 'g')
        shades = (RGB[backdrop],) + tuple(bytes([level]) * 3 for level in (173, 82, 16))
        indices = expected_frame(boot_model, command_fixture=True)
        verify_rgb(rgb, with_default_border(b''.join(shades[index] for index in indices), boot_model), step)
        return
    if witness == 'borders' and step:
        verify_border_frame(rgb, boot_model, step)
        return
    if witness == 'attribute-files' and step:
        verify_attribute_file_frame(rgb, boot_model, step)
        return
    if witness == 'attribute-only' and step:
        verify_attribute_only(rgb, boot_model, step)
        return
    if witness == 'transfers' and step:
        verify_transfer_frame(rgb, boot_model, step)
        return
    if witness == 'attributes' and step:
        verify_attribute_frame(rgb, boot_model, step)
        return
    if witness == 'attribute-bounds' and step:
        verify_attribute_bounds(rgb, boot_model, step)
        return
    if witness == 'attribute-divider' and step:
        verify_attribute_divider(rgb, boot_model, step)
        return
    if witness == 'commands' and step:
        verify_command_frame(rgb, boot_model, step)
        return
    if witness == 'retail-commands' and step:
        shades = (RGB['c' if step == 'control-cyan' else 'y'], RGB['r'], RGB['g'], RGB['b'])
        indices = expected_frame(boot_model, command_fixture=True)
        verify_rgb(rgb, with_default_border(b''.join(shades[index] for index in indices), boot_model), step)
        return
    if witness == 'lcd' and step == 'lcd-on':
        shades = (255, 173, 82, 16)
        expected = expected_frame(boot_model, command_fixture=True, changed=True)
        for line in range(8):
            start = (TOP + 17 * 8 + line) * WIDTH + LEFT + 8
            expected[start:start + 8] = bytes([3]) * 8
        picture = b''.join(bytes([shades[index]]) * 3 for index in expected)
        verify_rgb(rgb, with_default_border(picture, boot_model), step)
        return
    shades = tuple(bytes([level]) * 3 for level in (255, 173, 82, 16))
    indices = expected_frame(boot_model, button, command_fixture=witness != 'viewport', players=players)
    label = step or button or 'idle'
    verify_viewport_shades(rgb, indices, label)
    verify_rgb(rgb, with_default_border(b''.join(shades[index] for index in indices), boot_model), label)


def verify_battery_picture(rgb, boot_model, button=None, *, saved):
    indices = expected_frame(boot_model, button)
    for row in range(TOP + 17 * 8, TOP + 18 * 8):
        offset = row * WIDTH + LEFT + 19 * 8
        indices[offset:offset + 8] = bytes([3 if saved else 0]) * 8
    verify_viewport_shades(rgb, indices, f'battery marker, saved={saved}')


def verify_monochrome_picture(rgb, boot_model, button, witness):
    expected = expected_frame(boot_model, button, command_fixture=True)
    palette_witness = {
        'header-alleyway-unlicensed': 'header-alleyway',
        'header-marioland-new-license': 'header-marioland',
        'header-marioland2-alternate': 'header-marioland2',
        'header-same-title': 'header-marioland',
        'header-tetris-unrelated': 'header-tetris',
    }.get(witness, witness)
    colors = {
        'header-marioland': (0x7BFF, 0x4F5F, 0x2D5A, 0x1C89),
        'header-marioland2': (0x7FBB, 0x6AB5, 0x49D4, 0x202B),
        'header-alleyway': (0x7FFF, 0x7F13, 0x614A, 0x2803),
        'header-baseball': (0x7BDE, 0x5AD5, 0x354B, 0x1803),
        'header-cookie-japan': (0x7FFE, 0x67B7, 0x3ECB, 0x0903),
        'header-dr-mario': (0x6BFE, 0x46F7, 0x2D89, 0x18C3),
        'header-f1race': (0x73FF, 0x571B, 0x2CEC, 0x1C45),
        'header-gbwars': (0x7FBC, 0x7A52, 0x6570, 0x3865),
        'header-golf': (0x7BFE, 0x6FF0, 0x2A4B, 0x090B),
        'header-hoshinoka-bi': (0x77FF, 0x5EFF, 0x7CB3, 0x3C0C),
        'header-kaeru': (0x7FFB, 0x6FB0, 0x56C9, 0x29C6),
        'header-kaeru-other-license': (0x7FFB, 0x6FB0, 0x56C9, 0x29C6),
        'header-kid-icarus': (0x73FF, 0x575D, 0x1514, 0x0829),
        'header-kirby': (0x77FF, 0x5EFF, 0x7CB3, 0x3C0C),
        'header-kirby-pinball': (0x77FF, 0x5EFF, 0x7CB3, 0x3C0C),
        'header-kirby-pinball-other-license': (0x77FF, 0x5EFF, 0x7CB3, 0x3C0C),
        'header-mario-yoshi': (0x73FF, 0x5F31, 0x3A89, 0x1203),
        'header-metroid2': (0x7FBD, 0x7EDD, 0x5D76, 0x2C89),
        'header-qix': (0x7FFE, 0x7EB1, 0x4533, 0x2CB1),
        'header-qix-other-license': (0x7FFE, 0x7EB1, 0x4533, 0x2CB1),
        'header-solarstriker': (0x7FFF, 0x46F7, 0x1134, 0x0841),
        'header-tennis': (0x7FFF, 0x7E4B, 0x3945, 0x2124),
        'header-tetris': (0x7FFE, 0x5359, 0x25B2, 0x082C),
        'header-wario': (0x7FFF, 0x53DB, 0x32D0, 0x1208),
        'header-x': (0x7FFF, 0x79F6, 0x44CE, 0x2487),
        'header-yakuman': (0x7FFF, 0x7DD7, 0x6514, 0x40CE),
        'header-yoshi-cookie': (0x7FFE, 0x67B7, 0x3ECB, 0x0903),
        'header-yoshi-japan': (0x73FF, 0x5F31, 0x3A89, 0x1203),
        'header-zelda': (0x7FBE, 0x6F31, 0x396E, 0x21A8),
        'header-zelda-other-license': (0x7FBE, 0x6F31, 0x396E, 0x21A8),
    }.get(palette_witness, (0x7FFF, 0x56B5, 0x294A, 0x0842))
    shades = tuple(bytes(round(((word >> shift) & 31) * 255 / 31) for shift in (0, 5, 10))
                   for word in colors)
    for y in range(TOP, TOP + 144):
        offset = y * WIDTH + LEFT
        row = b''.join(shades[index] for index in expected[offset:offset + 160])
        verify_rgb(rgb[offset * 3:(offset + 160) * 3], row, f'{witness} viewport row {y - TOP}')
    pattern = border_tile_pattern(rgb)
    if len(set(pattern)) != 2 or not (16 <= sum(pattern) <= 48):
        raise ValueError(f'{witness}: missing built-in monochrome frame')


def verify_cartridge_error(rgb, witness):
    row_bytes = WIDTH * 3
    verify_rgb(rgb[:96 * row_bytes], RGB['r'] * (WIDTH * 96), witness)
    verify_rgb(rgb[112 * row_bytes:], RGB['r'] * (WIDTH * (HEIGHT - 112)), witness)
    verify_cartridge_labels(rgb, ((96, 'CARTRIDGE ERROR'), (104, 'RELOAD GAME')))


def verify_cartridge_labels(rgb, labels):
    # Read the authored glyph strokes independently of the tilemap layout.
    letters = {
        'A': (56, 68, 68, 124, 68, 68, 68), 'C': (56, 68, 64, 64, 64, 68, 56),
        'B': (120, 68, 68, 120, 68, 68, 120), 'D': (120, 68, 68, 68, 68, 68, 120),
        'E': (124, 64, 64, 120, 64, 64, 124),
        'G': (60, 64, 64, 76, 68, 68, 56), 'I': (16, 16, 16, 16, 16, 16, 16),
        'L': (64, 64, 64, 64, 64, 64, 124), 'M': (68, 108, 84, 84, 68, 68, 68),
        'N': (68, 100, 84, 76, 68, 68, 68), 'Y': (68, 68, 40, 16, 16, 16, 16),
        'O': (56, 68, 68, 68, 68, 68, 56), 'R': (120, 68, 68, 120, 80, 72, 68),
        'T': (124, 16, 16, 16, 16, 16, 16), ' ': (0,) * 7,
    }
    row_bytes = WIDTH * 3
    for row, message in labels:
        for column, letter in enumerate(message):
            x = 80 + column * 8
            strokes = []
            for y in range(row + 1, row + 8):
                start = y * row_bytes + x * 3
                strokes.append(sum(1 << (7 - pixel) for pixel in range(8)
                                   if min(rgb[start + pixel * 3:start + (pixel + 1) * 3]) >= 225))
            if tuple(strokes) != letters[letter]:
                raise ValueError(f'missing cartridge label {message!r} in column {column}')


def add_witness_options(parser, *, libretro=False):
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--header', choices=HEADER_CASES,
                           help='exercise a modified cartridge header')
    selection.add_argument('--commands', action='store_const', const='commands', dest='witness',
                           help='run the palette and mask command witness')
    selection.add_argument('--attributes', action='store_const', const='attributes', dest='witness',
                           help='run the direct attribute command witness')
    selection.add_argument('--transfers', action='store_const', const='transfers', dest='witness',
                           help='run the palette transfer witness')
    selection.add_argument('--attribute-files', action='store_const', const='attribute-files',
                           dest='witness', help='run the attribute file transfer witness')
    if libretro:
        selection.add_argument('--attribute-only', action='store_const', const='attribute-only',
                               dest='witness', help='apply PAL_SET attributes before loading a palette bank')
        selection.add_argument('--attribute-bounds', action='store_const', const='attribute-bounds',
                               dest='witness', help='check visible intersections of attribute rectangles')
        selection.add_argument('--attribute-divider', action='store_const', const='attribute-divider',
                               dest='witness', help='check attribute divisions at and beyond the viewport edge')
        selection.add_argument('--masked-palettes', action='store_const', const='masked-palettes',
                               dest='witness', help='check palette updates held by MASK_EN')
    selection.add_argument('--borders', action='store_const', const='borders', dest='witness',
                           help='run the game border transfer witness')
    selection.add_argument('--wram', action='store_const', const='wram', dest='witness',
                           help='run the RAM transfer and cartridge code witness')
    selection.add_argument('--lcd-lifecycle', action='store_const', const='lcd', dest='witness',
                           help='exercise a stopped and restarted Game Boy LCD')
    if libretro:
        selection.add_argument('--startup', action='store_const', const='startup', dest='witness',
                               help='verify the startup screen and handoff after cartridge validation')
        selection.add_argument('--retail-commands', action='store_const', const='retail-commands',
                               dest='witness', help='check the two unused retail command slots')
        selection.add_argument('--multiplayer', action='store_const', const='multiplayer', dest='witness',
                               help='exercise controller routing with and without a port 2 multitap')
        selection.add_argument('--audio', action='store_const', const='audio', dest='witness',
                               help='exercise the SPC700 SOUND command and check stereo PCM')
        selection.add_argument('--all-effects', action='store_const', const='all-effects', dest='witness',
                               help='exercise every documented resident effect index')
        selection.add_argument('--resident-music', action='store_const', const='resident-music', dest='witness',
                               help='exercise the complete resident music selection range')
        selection.add_argument('--sound-transfers', action='store_const', const='sound-transfers',
                               dest='witness', help='exercise SOU_TRN uploads and score playback')
        selection.add_argument('--uploaded-music', choices=('split-assets', 'stop', 'invalid', 'effects',
                                                          'effects-allocation',
                                                          'calls', 'call-replaces-return', 'call-recursive-invalid',
                                                          *ZERO_CALL_CASES,
                                                          'duet', 'duet-rest-0',
                                                          'duet-rest-4', 'duet-rest-8',
                                                          'solo-2', 'solo-3', 'multi',
                                                          'multi-async', 'multi-invalid', 'fade',
                                                          'tie', 'tie-rest', 'tie-invalid', 'directory',
                                                          'transpose', 'tune', *TRANSPOSE_OWNER_CASES,
                                                          *TRANSPOSE_TAIL_CASES,
                                                          'pitch-slide-up', 'pitch-slide-down',
                                                          'pitch-slide-asset', 'pitch-slide-invalid',
                                                          'echo-slide', 'echo-slide-zero', 'echo-slide-off',
                                                          'echo-paired', 'echo-paired-zero', 'echo-paired-off',
                                                          'echo-paired-send', 'echo-paired-setup', 'echo-restart',
                                                          *ECHO_CHAIN_PLAYBACK_CASES,
                                                          *ECHO_PRELOAD_CASES,
                                                          'percussion', 'percussion-paired', 'percussion-invalid',
                                                          'percussion-resident-tail', *RESIDENT_CATALOG_CASES,
                                                          *LOW_SAMPLE_SOURCE_CASES,
                                                          'percussion-late-owner', 'percussion-late-peer',
                                                          'pitch-envelope-to', 'pitch-envelope-from',
                                                          'tempo-fade', 'tempo-zero', 'tempo-steady',
                                                          'tempo-paired', 'tempo-paired-fade', 'tempo-paired-steady',
                                                          'volume-paired', 'volume-paired-fade', 'volume-paired-steady',
                                                          'vibrato', 'vibrato-steady',
                                                          'vibrato-paired', 'vibrato-paired-steady',
                                                          'vibrato-fade', 'vibrato-fade-zero', 'vibrato-fade-paired',
                                                          'tremolo',
                                                          'long-form', 'long-form-invalid', *LONG_SCORE_CASES,
                                                          *EMPTY_CHANNEL_CASES,
                                                          'poly-tie', 'poly-tie-rest', 'poly-tie-invalid',
                                                          'repeat-two', 'repeat-loop', 'repeat-invalid',
                                                          'pan-phase', 'pan-phase-paired',
                                                          'mix-slide-pan', 'mix-slide-voice',
                                                          'mix-slide-global', 'mix-slide-pan-zero',
                                                          'mix-slide-paired',
                                                          'inherit-solo', 'inherit-paired',
                                                          'asset-redirect', 'asset-redirect-invalid',
                                                          'asset-pair', 'asset-pair-invalid',
                                                          'asset-packed', 'asset-packed-invalid',
                                                          'asset-extended', 'asset-extended-invalid',
                                                          'poly-outer', 'poly-middle', 'poly-all', 'poly-invalid')
                               + LIVE_TEMPO_CASES + TEMPO_ORDER_CASES + SONG_GAIN_ORDER_CASES + VOICE_GAIN_ORDER_CASES
                               + SOLO_GAIN_CASES + PAN_CANCEL_CASES + PAN_ASSIGN_CASES
                               + PATTERN_LEADING_CASES + PATTERN_CARRY_CASES
                               + PATTERN_TAIL_PAN_CASES + PATTERN_TAIL_GAIN_CASES + SOLO_TAIL_GAIN_CASES
                               + VOICE_FADE_CASES
                               + tuple(f'noise-{case}' for case in NOISE_CASES)
                               + tuple(f'slide-context-{tracks}-{case}' for tracks in ('solo', 'paired')
                                       for case in (*SLIDE_CONTEXT_CASES, *SLIDE_OVERLAP_CASES))
                               + PAIRED_ENVELOPE_CASES + PAIRED_SLIDE_CASES + PAIRED_TREMOLO_CASES + ENVELOPE_SLIDE_CASES
                               + SOUND_UPLOAD_ORDER_CASES + ASSET_RELOCATION_CASES + ASSET_STREAM_CASES
                               + tuple(ACTIVE_CATALOG_ORDERS) + tuple(BOUND_CATALOG_UPDATES) + tuple(BOUND_SAMPLE_UPDATES)
                               + tuple(BRR_SPLIT_CASES) + tuple(BRR_ALTERNATE_LOOP_CASES) + tuple(APPENDED_SAMPLE_CASES)
                               + tuple(LEGACY_SCORE_SAMPLE_CASES)
                               + SCORE_RANGE_CASES + PHRASE_BRANCH_CASES
                               + tuple(f'pattern-{case}' for case in BOUNDARY_CASES)
                               + tuple(f'boundary-{case}' for case in BOUNDARY_CONTROL_CASES
                                       if case.rsplit('-', 1)[0] not in ('echo-off', 'echo-ring'))
                               + tuple(PATTERN_HANDOFF_CASES)
                               + (ASSET_TUNING_CASE,)
                               + tuple(f'voice-{voice}' for voice in range(8)),
                               help='exercise native-format score data and independently authored samples')
        selection.add_argument('--menu', action='store_const', const='menu',
                               dest='witness', help='exercise the SNES settings panel')
        selection.add_argument('--menu-commands', action='store_const', const='menu-commands',
                               dest='witness', help='verify PAL_PRI and ICON_EN together with user settings')
        selection.add_argument('--palette-presets', action='store_const', const='palette-presets',
                               dest='witness', help='check all four groups of eight user palettes')
        selection.add_argument('--menu-port2', action='store_const', const='menu-port2',
                               dest='witness', help='let player two use settings during play')
        selection.add_argument('--credits', action='store_const', const='credits',
                               dest='witness', help='exercise the hidden credits and gameplay recovery')
        selection.add_argument('--palette-editor', action='store_const', const='palette-editor',
                               dest='witness', help='exercise custom RGB555 editing')
        selection.add_argument('--palette-code', action='store_const', const='palette-code',
                               dest='witness', help='export, cancel and apply a custom palette code')
        selection.add_argument('--palette-code-decimal', action='store_const', const='palette-code-decimal',
                               dest='witness', help='validate decimal mode using the authored local mappings')
        selection.add_argument('--palette-code-indices', action='store_const', const='palette-code-indices',
                               dest='witness', help='verify per-shade imports and whole-password overrides')
        selection.add_argument('--palette-code-standard', action='store_const', const='palette-code-standard',
                               dest='witness', help='verify standalone decimal import and export')
        selection.add_argument('--palette-chart', action='store_const', const='palette-chart',
                               dest='witness', help='check the two color chart pages and shade editing')
        selection.add_argument('--attraction', action='store_const', const='attraction',
                               dest='witness', help='exercise built-in borders and ATRC_EN')
        selection.add_argument('--attraction-idle', action='store_const', const='attraction-idle',
                               dest='witness', help='exercise the seven-minute idle trigger')
        selection.add_argument('--border-banks', action='store_const', const='border-banks',
                               dest='witness', help='switch the SGB2 border bank from the plain border')
        selection.add_argument('--default-border', action='store_const', const='default-border',
                               dest='witness', help='cycle SGB2 default border colors and verify reset')
        selection.add_argument('--replay', action='store_const', const='replay',
                               dest='witness', help='restore the whole SGB with active sound')
        selection.add_argument('--palette-still', action='store_const', const='palette-still',
                               dest='witness', help='test the palette editor still preview and resume')
        selection.add_argument('--mouse', action='store_const', const='mouse',
                               dest='witness', help='drive the settings panel with a port-2 SNES mouse')
        selection.add_argument('--mouse-decimal', action='store_const', const='mouse-decimal',
                               dest='witness', help='import an authored decimal mapping with the mouse')
        selection.add_argument('--paint', action='store_const', const='paint',
                               dest='witness', help='exercise drawing, restriction, undo and clear')
        selection.add_argument('--paint-brush', action='store_const', const='paint-brush',
                               dest='witness', help='measure the coarse and quadrant brushes pixel by pixel')
        selection.add_argument('--paint-detail', action='store_const', const='paint-detail',
                               dest='witness', help='check independent two-pixel marks and drawing replay')
        selection.add_argument('--paint-pixel', action='store_const', const='paint-pixel',
                               dest='witness', help='check one-pixel pen and mouse strokes, erasure and Undo')
        selection.add_argument('--paint-capacity', action='store_const', const='paint-capacity',
                               dest='witness', help='check the colors in 96 mixed drawing tiles')
        selection.add_argument('--paint-recovery', action='store_const', const='paint-recovery',
                               dest='witness', help='recover one mixed tile after the drawing character pool fills')
        selection.add_argument('--paint-sharing', action='store_const', const='paint-sharing',
                               dest='witness', help='reuse drawing characters and isolate edits to one tile')
        selection.add_argument('--paint-collisions', action='store_const', const='paint-collisions',
                               dest='witness', help='retain two alternating mixed patterns across the canvas')
        selection.add_argument('--mouse-stroke', action='store_const', const='mouse-stroke',
                               dest='witness', help='check a full mouse diagonal and reverse erase')
        selection.add_argument('--paint-eraser', action='store_const', const='paint-eraser',
                               dest='witness', help='verify preview, cancellation and selective erase')
        selection.add_argument('--paint-wram', action='store_const', const='paint-wram',
                               dest='witness', help='ensure drawing preserves uploaded cartridge code')
    parser.set_defaults(witness='viewport')


def witness_steps(witness):
    if witness == 'attributes':
        return zip(BUTTONS, ATTR_STEPS)
    if witness == 'attribute-bounds':
        return zip(BUTTONS, ATTR_BOUND_STEPS)
    if witness == 'attribute-divider':
        return zip(BUTTONS, ATTR_DIVIDER_STEPS)
    if witness == 'transfers':
        return zip(BUTTONS, TRANSFER_STEPS)
    if witness == 'attribute-files':
        return zip(BUTTONS, ATTRIBUTE_FILE_STEPS)
    if witness == 'attribute-only':
        return zip(BUTTONS, ('upload-attributes', 'pal-set-attributes', 'attr-set-control'))
    if witness == 'borders':
        return zip(BUTTONS, BORDER_STEPS)
    if witness == 'wram':
        return zip(BUTTONS, WRAM_STEPS)
    if witness == 'lcd':
        return LCD_STEPS
    if witness == 'retail-commands':
        return RETAIL_COMMAND_STEPS
    return ((button, button if witness == 'commands' else None) for button in BUTTONS)


class Harness:
    def __init__(self, path, output):
        self.core = C.CDLL(str(path))
        self.directory = C.create_string_buffer(str(output).encode())
        self.subsystem = None
        self.pixel_format = None
        self.video_frame = None
        self.pressed = set()
        self.mouse = (0, 0, 0, 0)
        self.samples = None
        self.callbacks = []
        # A frontend may supply a no-op logger. Libretro log arguments are C
        # varargs, so this callback consumes only the fixed argument prefix.
        self.log_callback = C.CFUNCTYPE(None, C.c_int, C.c_char_p)(lambda level, message: None)
        self.callback('environment', C.c_bool, (C.c_uint, C.c_void_p), self.environment)
        self.callback('video_refresh', None, (C.c_void_p, C.c_uint, C.c_uint, C.c_size_t), self.video)
        self.video_callback = self.callbacks[-1]
        self.discard_video_callback = type(self.video_callback)(lambda *_: None)
        self.callback('audio_sample', None, (C.c_int16, C.c_int16), self.audio_sample)
        self.callback('audio_sample_batch', C.c_size_t, (C.c_void_p, C.c_size_t), self.audio_batch)
        self.callback('input_poll', None, (), lambda: None)
        self.callback('input_state', C.c_int16, (C.c_uint,) * 4, self.input)
        self.core.retro_load_game_special.argtypes = (C.c_uint, C.POINTER(Game), C.c_size_t)
        self.core.retro_load_game_special.restype = C.c_bool
        self.core.retro_get_region.restype = C.c_uint
        self.core.retro_get_system_av_info.argtypes = (C.POINTER(SystemAvInfo),)
        self.core.retro_serialize_size.restype = C.c_size_t
        self.core.retro_serialize.argtypes = (C.c_void_p, C.c_size_t)
        self.core.retro_serialize.restype = C.c_bool
        self.core.retro_unserialize.argtypes = (C.c_void_p, C.c_size_t)
        self.core.retro_unserialize.restype = C.c_bool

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
        if port == 1 and device == DEVICE_MOUSE and index == 0 and button < len(self.mouse):
            return self.mouse[button]
        return int(index == 0 and device == DEVICE_JOYPAD and (port, button) in self.pressed)

    def video(self, data, width, height, pitch):
        if data:
            self.video_frame = (C.string_at(data, height * pitch), width, height, pitch)

    def audio_sample(self, left, right):
        if self.samples is not None:
            self.samples.extend((left, right))

    def audio_batch(self, data, frames):
        if self.samples is not None:
            self.samples.frombytes(C.string_at(data, 4 * frames))
        return frames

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

    def snapshot(self):
        size = self.core.retro_serialize_size()
        if not 0 < size < 16 * 1024 * 1024:
            raise RuntimeError(f'invalid Libretro state size {size}')
        data = C.create_string_buffer(size)
        if not self.core.retro_serialize(data, size):
            raise RuntimeError('Libretro core did not save its state')
        return data

    def restore(self, snapshot):
        if not self.core.retro_unserialize(snapshot, len(snapshot)):
            raise RuntimeError('Libretro core did not restore its state')

    def exercise(self, output, boot_model, name, frames, button=None, *,
                 witness='viewport', step=None, pads=(), players=None, verifier=None,
                 capture=True):
        self.pressed = {(player, SNES_BUTTONS[key]) for player, keys in enumerate(pads) for key in keys}
        if button:
            self.pressed.add((0, BUTTONS[button]))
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
        if capture:
            (output / f'{name}.ppm').write_bytes(f'P6\n{WIDTH} {HEIGHT}\n255\n'.encode() + rgb)
        if verifier is None:
            verify_picture(rgb, boot_model, button, witness=witness, step=step, players=players)
        else:
            verifier(rgb)


def exercise_multiplayer(harness, output, boot_model):
    observed = []
    for tap in (False, True):
        harness.core.retro_set_controller_port_device(1, DEVICE_MULTITAP if tap else DEVICE_JOYPAD)
        harness.core.retro_reset()
        ident = 'tap' if tap else 'direct'

        def capture(name, players, pads=(), frames=36):
            harness.exercise(output, boot_model, f'{ident}-{name}', frames,
                             witness='multiplayer', pads=pads, players=players)
            observed.append(f'{ident}-{name}')

        capture('cold', ((),), frames=150)
        capture('single', (('a',),), (('a',), ('a',), ('up',), ('down',)))
        reserved_extra = (('b',), ('left',)) if tap else ((), ())
        reserved_pads = (('down',), ('a',), ('b',), ('left',))
        reserved_players = (('down',), ('a',)) + reserved_extra
        capture('reserved-from-one', reserved_players, reserved_pads)
        capture('one-again', (('up',),), (('up',),))
        capture('two', (('right',), ('a',)), (('right',), ('a',), ('left',), ('up',)))
        capture('two-release', ((), ()))
        capture('reserved-from-two', reserved_players, reserved_pads)
        capture('two-again', (('right',), ()), (('right',),))
        extra = (('right', 'b'), ('down', 'a')) if tap else ((), ())
        four = (('left',), ('left',)) + extra
        capture('four', four, (('left',), ('left',), ('right', 'b'), ('down', 'a')))
        capture('four-release', ((), (), (), ()))
        capture('reserved-from-four', (('down',), (), (), ()), (('down',),))
        capture('back-to-one', (('up',),), (('up',), ('left',), ('right',), ('down',)))
        harness.core.retro_reset()
        capture('reset', ((),), frames=150)
    return observed


def exercise_display(harness, output, boot_model, witness):
    harness.exercise(output, boot_model, 'cold', 150, witness=witness)
    for button, step in witness_steps(witness):
        pressed_frames = 32 if witness in ('viewport', 'commands') else 60
        if step == 'before-transfer' and witness == 'transfers':
            harness.exercise(output, boot_model, 'black-before-first-palette', 10, button,
                             witness=witness, step='black-before-first-palette')
            pressed_frames -= 10
        harness.exercise(output, boot_model, button, pressed_frames, button, witness=witness, step=step)
        harness.exercise(output, boot_model, f'{button}-released', 20, witness=witness, step=step)
    harness.core.retro_reset()
    harness.exercise(output, boot_model, 'reset', 150, witness=witness)
    if witness in ('transfers', 'attribute-files'):
        if witness == 'transfers':
            harness.exercise(output, boot_model, 'reset-mask-before-first-palette', 10, 'right',
                             witness=witness, step='black-before-first-palette')
        harness.exercise(output, boot_model, 'reset-uninitialized-store', 60, 'right',
                         witness=witness, step='before-transfer')


def verify_masked_palette(rgb, boot_model, label, shades, fill=None):
    indices = expected_frame(boot_model, command_fixture=True)
    pixels = b''.join(RGB[shades[index]] for index in indices)
    if fill is not None:
        pixels = bytearray(pixels)
        for y in range(TOP, TOP + 144):
            offset = (y * WIDTH + LEFT) * 3
            pixels[offset:offset+160*3] = fill * 160
    verify_rgb(rgb, with_default_border(pixels, boot_model), label)


def exercise_masked_palettes(harness, output, boot_model):
    def observe(label, button, shades, *, fill=None, pads=()):
        harness.exercise(output, boot_model, label, 44, button,
                         pads=pads, verifier=lambda rgb: verify_masked_palette(
                             rgb, boot_model, label, shades, fill))
        harness.pressed.clear()
        harness.core.retro_run()

    harness.exercise(output, boot_model, 'cold', 150, witness='masked-palettes')
    observe('initial', 'right', 'yrgb')
    state = harness.snapshot()
    steps = []
    masks = (
        ('freeze', 'left', None),
        ('black', 'up', bytes(3)),
        ('color-zero', 'down', RGB['y']),
    )
    for mode, button, fill in masks:
        harness.restore(state)
        for action, key in (('mask', button), ('direct', 'a'), ('upload', 'b'), ('stored', 'start')):
            label = f'{mode}-{action}'
            observe(label, key, 'yrgb', fill=fill)
            steps.append(label)
        observe(f'{mode}-reveal', 'select', 'mcyg')
        steps.append(f'{mode}-reveal')
    # A direct palette change must also survive on its own.
    harness.restore(state)
    observe('direct-only-freeze', 'left', 'yrgb')
    observe('direct-only-queued', 'a', 'yrgb')
    queued = harness.snapshot()
    observe('direct-only-reveal', 'select', 'cmyr')
    steps.append('direct-only-reveal')
    harness.restore(queued)
    observe('restored-freeze', None, 'yrgb')
    observe('restored-reveal', 'select', 'cmyr')
    steps.extend(('restored-freeze', 'restored-reveal'))
    harness.restore(queued)
    observe('frozen-ignore-user-toggle', None, 'yrgb', pads=(('x',),))
    observe('unmasked-after-ignored-toggle', 'select', 'cmyr')
    observe('unmasked-user-toggle', None, 'wygr', pads=(('x',),))
    steps.extend(('frozen-ignore-user-toggle', 'unmasked-after-ignored-toggle', 'unmasked-user-toggle'))
    for first, button, fill in masks:
        for second, switch, next_fill in masks:
            if first == second and second != 'color-zero':
                continue
            label = f'{first}-to-{second}'
            harness.restore(state)
            observe(f'{label}-initial', button, 'yrgb', fill=fill)
            observe(f'{label}-direct', 'a', 'yrgb', fill=fill)
            if second == 'freeze':
                next_fill = fill
            elif second == 'color-zero':
                next_fill = RGB['c']
            observe(label, switch, 'yrgb', fill=next_fill)
            observe(f'{label}-cancel', 'select', 'cmyr')
            steps.append(label)
    harness.restore(state)
    observe('stored-color-zero-initial', 'down', 'yrgb', fill=RGB['y'])
    observe('stored-color-zero-upload', 'b', 'yrgb', fill=RGB['y'])
    observe('stored-color-zero-select', 'start', 'yrgb', fill=RGB['y'])
    observe('stored-color-zero-repeat', 'down', 'yrgb', fill=RGB['m'])
    filled = harness.snapshot()
    observe('stored-color-zero-freeze', 'left', 'yrgb', fill=RGB['m'])
    observe('stored-color-zero-ignore-toggle', None, 'yrgb', fill=RGB['m'], pads=(('x',),))
    observe('stored-color-zero-cancel-after-toggle', 'select', 'mcyg')
    harness.restore(filled)
    observe('stored-color-zero-restored', None, 'yrgb', fill=RGB['m'])
    observe('stored-color-zero-restored-cancel', 'select', 'mcyg')
    steps.extend(('stored-color-zero-repeat', 'stored-color-zero-ignore-toggle', 'stored-color-zero-restored'))
    for mode, button, fill in masks:
        harness.restore(state)
        observe(f'preset-before-{mode}', None, 'wygr', pads=(('x',),))
        observe(f'preset-held-{mode}', button, 'wygr', fill=fill)
        observe(f'preset-ignored-toggle-{mode}', None, 'wygr', fill=fill, pads=(('x',),))
        observe(f'preset-pending-game-palette-{mode}', 'a', 'wygr', fill=fill)
        observe(f'preset-cancel-{mode}', 'select', 'wygr')
        observe(f'preset-show-game-palette-{mode}', None, 'cmyr', pads=(('x',),))
        steps.append(f'preset-ignored-toggle-{mode}')
    harness.core.retro_reset()
    harness.exercise(output, boot_model, 'reset', 150, witness='masked-palettes')
    return steps


def exercise_header(harness, output, boot_model, witness):
    for phase in ('cold', 'reset'):
        harness.exercise(output, boot_model, phase, 150, witness=witness)
        # This command would replace the default palette with saturated colors.
        harness.exercise(output, boot_model, f'{phase}-palette-attempt', 32,
                         button='right', witness=witness)
        if phase == 'cold':
            harness.core.retro_reset()


def exercise_startup(harness, output, boot_model):
    labels = ((88, 'GO BIGGER BOY'), (104, 'READING GAME'))
    background = bytes((255, 255, 255))
    fill = bytes((2, 5, 30))
    progress = []

    def verify_progress(rgb):
        verify_cartridge_labels(rgb, labels)
        first = (120 * WIDTH + 13 * 8) * 3
        row = bytes(rgb[first:first + 6 * 8 * 3])
        filled = next((index for index in range(6)
                       if row[index * 24:(index + 1) * 24] != fill * 8), 6)
        verify_rgb(row, fill * (filled * 8) + background * ((6 - filled) * 8), 'startup progress')
        progress.append(filled)

    for phase in ('cold', 'reset'):
        # Verify the original startup card during the APU upload and again
        # while the GB bootstrap is sending cartridge header packets.
        for elapsed, frames in ((25, 25), (50, 25)):
            harness.exercise(output, boot_model, f'{phase}-{elapsed}', frames,
                             verifier=verify_progress)
        if not progress[-1] > progress[-2]:
            raise ValueError(f'{phase}: cartridge progress did not advance: {progress[-2:]}')
        harness.exercise(output, boot_model, f'{phase}-game', 100)
        harness.exercise(output, boot_model, f'{phase}-input', 32, 'a')
        if phase == 'cold':
            harness.core.retro_reset()
    return {'header_chunks_rendered': {'cold': progress[:2], 'reset': progress[2:]}}


def exercise_menu(harness, output, boot_model):
    results = []
    gray = tuple(bytes([level]) * 3 for level in (255, 173, 82, 16))
    user = tuple(RGB[key] for key in 'wygr')

    def capture(name, keys=(), *, row=None, palette=gray, game_button=None, border=True):
        def verify_menu(rgb):
            indices = expected_frame(boot_model, game_button)
            expected = b''.join(palette[index] for index in indices)
            if border:
                expected = with_default_border(expected, boot_model)
            if row is None:
                verify_rgb(rgb, expected, name)
                return
            width = WIDTH * 3
            for y in range(HEIGHT):
                start = y * width
                if 64 <= y < 144:
                    for left, right in ((0, 56), (200, 256)):
                        offset, end = start + left * 3, start + right * 3
                        verify_rgb(rgb[offset:end], expected[offset:end], name)
                else:
                    verify_rgb(rgb[start:start + width], expected[start:start + width], name)
            ink = bytes((255, 255, 255))
            for item in range(4):
                offset = ((80 + 16 * item + 4) * WIDTH + 64 + 2) * 3
                color = rgb[offset:offset+3]
                if (color == ink) != (row == item):
                    raise ValueError(f'{name}: incorrect cursor at row {item}: {tuple(color)}')
            panel = (64 * WIDTH + 56) * 3
            if max(rgb[panel:panel+3]) > 120:
                raise ValueError(f'{name}: settings panel is missing')

        harness.samples = array('h')
        try:
            harness.exercise(output, boot_model, name, 150 if name in ('cold', 'reset') else 24,
                             pads=(keys,), verifier=verify_menu)
            peak = max(map(abs, harness.samples), default=0)
        finally:
            harness.samples = None
        if name in ('open', 'close') and peak < 100:
            raise ValueError(f'{name}: expected an audible settings cue, peak {peak}')
        if name == 'standard-y' and peak > 8:
            raise ValueError(f'{name}: ordinary game input played a settings cue, peak {peak}')
        results.append(name)

    capture('cold')
    capture('standard-y', ('y',), game_button='b')
    capture('standard-y-release')
    capture('open', ('l', 'r'), row=0)
    capture('palette', ('a',), row=0, palette=user)
    capture('border-item', ('down',), row=1, palette=user)
    capture('border-toggle', ('a',), row=1, palette=user, border=False)
    capture('mapping-item', ('down',), row=2, palette=user, border=False)
    capture('mapping-toggle', ('a',), row=2, palette=user, border=False)
    capture('close', ('l', 'r'), palette=user, border=False)
    capture('alternate-buttons', ('b',), palette=user, game_button='a', border=False)
    capture('alternate-a', ('a',), palette=user, game_button='a', border=False)
    capture('alternate-y', ('y',), palette=user, game_button='b', border=False)
    capture('alternate-y-release', palette=user, border=False)
    capture('game-color', ('x',), border=False)
    capture('user-color', border=False)
    capture('restore-user-color', ('x',), palette=user, border=False)
    harness.core.retro_reset()
    capture('reset')
    capture('standard-mapping', ('b',), game_button='b')
    return results


def exercise_palette_presets(harness, output, boot_model):
    observed = {}
    # Measure all four shades in the top viewport row above the panel.
    shades = expected_frame(boot_model)
    samples = [shades.index(shade, 40 * WIDTH + 48) * 3 for shade in range(4)]

    def capture(name, buttons=()):
        def verify(screen):
            observed[name] = [tuple(screen[offset:offset + 3]) for offset in samples]

        harness.exercise(output, boot_model, name, 12, pads=(buttons,), verifier=verify)

    def action(name, *buttons):
        capture(f'{name}-pressed', buttons)
        capture(name)

    harness.exercise(output, boot_model, 'cold', 150)
    action('open-settings', 'l', 'r')
    for index in range(1, 33):
        action(f'preset-{index}', 'right')
    action('custom', 'right')
    action('game-colors', 'right')
    action('group-1', 'start')
    action('next-in-group', 'right')
    for group in (2, 3, 4, 1):
        action(f'group-{group}-second', 'start')
    for index in range(1, 33):
        if observed[f'preset-{index}'] in (observed['game-colors'], observed['custom']):
            raise ValueError(f'preset {index} resolves to the custom or game palette')
    if len({tuple(observed[f'preset-{index}']) for index in range(1, 33)}) != 32:
        raise ValueError('the four groups do not expose 32 distinct presets')
    if observed['group-1'] != observed['preset-1'] or observed['next-in-group'] != observed['preset-2']:
        raise ValueError('the group control did not enter the first preset group')
    for group in range(1, 5):
        if observed[f'group-{group}-second'] != observed[f'preset-{8 * (group - 1) + 2}']:
            raise ValueError(f'the group control did not preserve the position in group {group}')
    return observed


def exercise_menu_commands(harness, output, boot_model):
    results = []
    gray = tuple(bytes([level]) * 3 for level in (255, 173, 82, 16))
    user = tuple(RGB[key] for key in 'wygr')
    cyan = tuple(RGB[key] for key in 'crgb')
    magenta = tuple(RGB[key] for key in 'mbgr')

    def check(name, *buttons, palette=None):
        def verify(screen):
            if palette is None:
                return
            indices = expected_frame(boot_model, command_fixture=True)
            picture = with_default_border(b''.join(palette[index] for index in indices), boot_model)
            verify_rgb(screen, picture, name)

        harness.exercise(output, boot_model, f'{name}-pressed', 32, pads=(buttons,),
                         verifier=lambda _: None)
        harness.exercise(output, boot_model, name, 32, verifier=verify)
        results.append(name)

    harness.exercise(output, boot_model, 'cold', 150, witness='menu-commands')
    check('open', 'l', 'r')
    check('choose-user-color', 'a')
    check('close', 'l', 'r', palette=user)
    check('non-priority-color', 'right', palette=user)
    check('enable-priority', 'up', palette=user)
    check('priority-color', 'left', palette=magenta)
    check('restore-user-color', 'x', palette=user)
    check('disable-priority', 'down', palette=user)
    check('non-priority-again', 'right', palette=user)
    check('disable-colors', 'a', palette=user)
    check('color-toggle-disabled', 'x', palette=user)
    check('color-menu-open', 'l', 'r')
    check('color-menu-disabled', 'a')
    check('color-menu-close', 'l', 'r', palette=user)
    check('queue-colors-while-disabled', 'left', palette=user)
    check('re-enable-settings', 'select', palette=user)
    check('show-queued-game-colors', 'x', palette=magenta)
    check('color-toggle-restored', 'x', palette=user)
    check('disable-colors-again', 'a', palette=user)
    check('enable-priority-while-disabled', 'up', palette=user)
    check('priority-reclaims-colors-while-disabled', 'right', palette=cyan)
    check('user-colors-still-disabled', 'x', palette=cyan)
    check('re-enable-user-colors-after-priority', 'select', palette=cyan)
    check('restore-user-colors-after-priority', 'x', palette=user)
    check('disable-buttons', 'b', palette=user)
    check('mapping-open', 'l', 'r')
    check('mapping-border-row', 'down')
    check('mapping-item', 'down')
    check('mapping-disabled', 'a')
    check('mapping-close', 'l', 'r', palette=user)
    # B must still reach the fixture as Game Boy B and keep colors enabled.
    # If remapped, it sends the A command which disables user colors.
    check('mapping-unchanged', 'b', palette=user)
    check('lock-packets', 'start', palette=user)
    check('select-game-colors', 'x', palette=cyan)
    check('blocked-palette', 'left', palette=cyan)
    check('blocked-unlock', 'select', palette=cyan)
    check('still-blocked-palette', 'left', palette=cyan)
    harness.core.retro_reset()
    harness.exercise(output, boot_model, 'reset', 150, witness='menu-commands')
    check('palette-after-reset', 'left', palette=magenta)
    results.extend(exercise_active_editor_lock(harness, output, boot_model))
    return results


def exercise_active_editor_lock(harness, output, boot_model):
    results = []
    model_palette = tuple(bytes([level]) * 3 for level in (255, 173, 66, 5))
    changed = (model_palette[0], bytes((181, 173, 173)), *model_palette[2:])
    pattern = expected_frame(boot_model, command_fixture=True)

    def observe(label, primary=(), secondary=(), *, colors=None, editor=False):
        def verify(screen):
            if colors is None:
                return
            # Use the first three unobscured game rows. The settings layer
            # shares the screen with the editor and can change border colors.
            for y in range(TOP, 64):
                offset = y * WIDTH + LEFT
                expected = b''.join(colors[index] for index in pattern[offset:offset+160])
                if screen[offset*3:(offset+160)*3] != expected:
                    raise ValueError(f'{label}: unexpected game palette on row {y}')
            start = (84 * WIDTH + 106) * 3
            if (screen[start:start+3] == colors[1]) != editor:
                raise ValueError(f'{label}: unexpected palette editor visibility')

        harness.exercise(output, boot_model, f'{label}-pressed', 16, pads=(primary, secondary),
                         verifier=lambda _: None)
        harness.exercise(output, boot_model, label, 20, verifier=verify)
        results.append(label)

    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
    observe('editor-port2-open-settings', secondary=('l', 'r'))
    observe('editor-port2-open-colors', secondary=('y',))
    observe('editor-port2-select-shade', secondary=('right',), colors=model_palette, editor=True)
    pending = harness.snapshot()
    observe('editor-mapping-lock', primary=('b',), colors=model_palette, editor=True)
    observe('editor-mapping-lock-allows-edit', secondary=('a',), colors=changed, editor=True)
    harness.restore(pending)
    observe('editor-colors-lock', primary=('a',), colors=model_palette)
    observe('editor-colors-lock-blocks-reopen', secondary=('y',), colors=model_palette)
    observe('editor-unlock-keeps-settings', primary=('select',), colors=model_palette)
    observe('editor-explicit-reopen', secondary=('y',), colors=model_palette, editor=True)
    observe('editor-unlock-allows-edit', secondary=('a',), colors=changed, editor=True)
    return results


def exercise_menu_port2(harness, output, boot_model):
    results = []
    gray = tuple(bytes([level]) * 3 for level in (255, 173, 82, 16))
    user = tuple(RGB[key] for key in 'wygr')
    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)

    def observe(name, primary=(), secondary=(), *, row=None, players=((), ()),
                palette=gray, frames=30):
        def verify(rgb):
            indices = expected_frame(boot_model, players=players)
            expected = with_default_border(b''.join(palette[index] for index in indices), boot_model)
            if row is None:
                verify_rgb(rgb, expected, name)
                return
            cutoff = 64 * WIDTH * 3
            verify_rgb(rgb[:cutoff], expected[:cutoff], name)
            for item in range(4):
                offset = ((80 + 16 * item + 4) * WIDTH + 66) * 3
                if (rgb[offset:offset+3] == RGB['w']) != (row == item):
                    raise ValueError(f'{name}: incorrect port-2 settings cursor')
        harness.exercise(output, boot_model, name, frames, pads=(primary, secondary),
                         verifier=verify)
        results.append(name)

    observe('cold', players=((),), frames=150)
    observe('two-players', ('right',), ('a',), players=(('right',), ('a',)))
    observe('open-from-port2', ('a',), ('l', 'r'), row=0, players=(('a',), ()))
    observe('port1-keeps-playing', ('b',), row=0, players=(('b',), ()))
    observe('port2-selects-palette', ('start',), ('a',), row=0, players=(('start',), ()),
            palette=user)
    observe('port2-moves-cursor', ('select',), ('down',), row=1, players=(('select',), ()),
            palette=user)
    observe('port1-chord-leaves-panel-open', ('l', 'r'), row=1, palette=user)
    observe('port2-closes-panel', ('b',), ('l', 'r'), players=(('b',), ()), palette=user)
    observe('both-players-resume', ('a',), ('b',), players=(('a',), ('b',)), palette=user)
    harness.core.retro_reset()
    observe('reset', players=((),), frames=150)
    return results


def exercise_palette_editor(harness, output, boot_model):
    results = []
    # bsnes 115 color conversion of the firmware's four default RGB555 words.
    gray = tuple(bytes([level]) * 3 for level in (255, 173, 66, 5))
    colors = list(gray)

    def capture(name, keys=(), *, editor=False, shade=0, component=0, effective=None,
                settings=False):
        palette = colors if effective is None else effective

        def verify_editor(rgb):
            indices = expected_frame(boot_model)
            # Default palettes begin as the same four colors for each model.
            expected = with_default_border(b''.join(palette[index] for index in indices), boot_model)
            if settings:
                verify_rgb(rgb[:64 * WIDTH * 3], expected[:64 * WIDTH * 3], name)
                verify_rgb(rgb[144 * WIDTH * 3:], expected[144 * WIDTH * 3:], name)
                offset = (64 * WIDTH + 56) * 3
                if max(rgb[offset:offset+3]) > 120:
                    raise ValueError(f'{name}: settings panel is missing')
                return
            if not editor:
                verify_rgb(rgb, expected, name)
                return

            def at(x, y):
                offset = (y * WIDTH + x) * 3
                return rgb[offset:offset+3]

            verify_rgb(rgb[:64 * WIDTH * 3], expected[:64 * WIDTH * 3], name)
            verify_rgb(rgb[144 * WIDTH * 3:], expected[144 * WIDTH * 3:], name)
            for index in range(4):
                if at(90 + 16 * index, 84) != colors[index]:
                    raise ValueError(f'{name}: incorrect shade {index} swatch')
                if (at(90 + 16 * index, 92) == RGB['w']) != (shade == index):
                    raise ValueError(f'{name}: incorrect shade cursor {index}')
            for index in range(4):
                if (at(66, 100 + 8 * index) == RGB['w']) != (component == index):
                    raise ValueError(f'{name}: incorrect component cursor {index}')

        harness.exercise(output, boot_model, name, 150 if name in ('cold', 'reset') else 24,
                         pads=(keys,), verifier=verify_editor)
        results.append(name)

    def action(name, *keys, **state):
        capture(name, keys, **state)
        capture(f'{name}-released', **state)

    capture('cold')
    action('open-settings', 'l', 'r', settings=True)
    action('open-editor', 'y', editor=True)
    action('select-shade', 'right', editor=True, shade=1)
    action('select-green', 'down', editor=True, shade=1, component=1)
    colors[1] = bytes((173, 181, 173))
    action('increase-green', 'a', editor=True, shade=1, component=1)
    colors[1] = bytes((173, 189, 173))
    action('increase-green-again', 'a', editor=True, shade=1, component=1)
    colors[1] = bytes((173, 181, 173))
    action('decrease-green', 'x', editor=True, shade=1, component=1)
    colors[1] = bytes((173, 189, 173))
    action('undo-decrease', 'select', editor=True, shade=1, component=1)
    action('repeat-undo', 'select', editor=True, shade=1, component=1)
    colors[1] = gray[1]
    action('clear-to-game', 'y', editor=True, shade=1, component=1)
    colors[1] = bytes((173, 189, 173))
    action('undo-clear', 'select', editor=True, shade=1, component=1)
    action('repeat-undo-clear', 'select', editor=True, shade=1, component=1)
    action('select-blue', 'down', editor=True, shade=1, component=2)
    action('select-lightness', 'down', editor=True, shade=1, component=3)
    colors[1] = bytes((181, 198, 181))
    action('lighten-shade', 'a', editor=True, shade=1, component=3)
    colors[1] = bytes((173, 189, 173))
    action('recover-lightness', 'select', editor=True, shade=1, component=3)
    action('select-white', 'left', editor=True, shade=0, component=3)
    action('lighten-saturated-white', 'a', editor=True, shade=0, component=3)
    colors[0] = bytes((247, 247, 247))
    action('darken-white', 'x', editor=True, shade=0, component=3)
    colors[0] = gray[0]
    action('recover-white', 'select', editor=True, shade=0, component=3)
    action('return-to-settings', 'b', settings=True)
    action('close-settings', 'l', 'r')
    action('restore-game-colors', 'x', effective=gray)
    action('restore-edited-colors', 'x')
    harness.core.retro_reset()
    capture('reset', effective=gray)
    return results


def exercise_palette_chart(harness, output, boot_model):
    observed = {}

    def at(rgb, x, y):
        offset = (y * WIDTH + x) * 3
        return tuple(rgb[offset:offset+3])

    def step(name, *keys, frames=12):
        def verify(rgb):
            observed[name] = {
                'rows': [[at(rgb, 76 + 8 * i, y) for i in range(13)] for y in (84, 100)],
                'cursor': [[i for i in range(13) if at(rgb, 74 + 8 * i, y) == (255, 255, 255)]
                           for y in (92, 108)],
                'editor': [at(rgb, 90 + 16 * i, 84) for i in range(4)],
            }
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify)

    def key(name, *keys):
        step(f'{name}-pressed', *keys)
        step(name)

    harness.exercise(output, boot_model, 'cold', 150)
    key('settings', 'l', 'r')
    key('rgb-editor', 'y')
    key('shade-one', 'right')
    key('first-page', 'r')
    key('last-column', 'left')
    key('last-row', 'up')
    key('third-row', 'up')
    key('first-column', 'right')
    key('apply-color', 'a')
    key('undo-color', 'select')
    key('reopen-chart', 'r')
    key('move-before-cancel', 'down')
    key('cancel', 'b')
    if len(set(sum(observed['first-page']['rows'] + observed['last-row']['rows'], []))) != 52:
        raise ValueError('the two chart pages did not contain 52 distinct colors')
    for name, cursor in (('first-page', [[0], []]), ('last-column', [[12], []]),
                         ('last-row', [[], [12]]), ('third-row', [[12], []]),
                         ('first-column', [[0], []]), ('reopen-chart', [[0], []]),
                         ('move-before-cancel', [[], [0]])):
        if observed[name]['cursor'] != cursor:
            raise ValueError(f'{name}: incorrect palette chart cursor {observed[name]["cursor"]}')
    first_page = observed['first-page']['rows']
    if first_page[0][5:11] != [(255, 0, 0), (0, 255, 0), (0, 0, 255),
                              (255, 255, 0), (0, 255, 255), (255, 0, 255)]:
        raise ValueError(f'wrong primary and secondary swatches: {first_page[0]}')
    original = observed['shade-one']['editor']
    picked_color = observed['first-column']['rows'][0][0]
    if observed['apply-color']['editor'] != [original[0], picked_color, *original[2:]]:
        raise ValueError('the chart did not apply the selected second-page color to shade one')
    for name in ('undo-color', 'cancel'):
        if observed[name]['editor'] != original:
            raise ValueError(f'{name}: the custom palette did not restore its previous colors')
    harness.core.retro_reset()
    harness.exercise(output, boot_model, 'reset', 150)
    return {'distinct_swatches': 52, 'applied_color': picked_color, 'shade': 1}


DECIMAL_TEST_PASSWORDS = ('0000-0000-0000', '0012-5670-4999', '9999-9999-9999')


def expected_export(table, password):
    digits = password.replace('-', '')
    indices = [int(digits[start:start + 3]) for start in range(0, 12, 3)]
    words = [struct.unpack_from('<H', table, 2 * (shade * 1000 + index))[0]
             for shade, index in enumerate(indices)]
    return '-'.join(f'{word:04X}' for word in words)


def canonical_password(table, rgb555):
    indices = []
    for shade, word in enumerate(rgb555.split('-')):
        color = int(word, 16)
        index = next((index for index in range(1000)
                      if struct.unpack_from('<H', table, 2 * (shade * 1000 + index))[0] == color), None)
        if index is None:
            return None
        indices.append(f'{index:03}')
    digits = ''.join(indices)
    return '-'.join(digits[start:start + 4] for start in range(0, 12, 4))


def verify_passwords(harness, output, model, table, *, check_export=False):
    codes = tuple((password, expected_export(table, password)) for password in DECIMAL_TEST_PASSWORDS)
    local_export = None
    if check_export:
        exported = canonical_password(table, codes[1][1])
        if exported is None or exported == DECIMAL_TEST_PASSWORDS[0]:
            raise ValueError('the export witness requires a nonzero canonical password')
        local_export = codes[1][1], exported
    return exercise_palette_code(harness, output, model, local_codes=codes, local_export=local_export)


def exercise_palette_code(harness, output, boot_model, initial_palette=None, *, decimal=False,
                          indices=False, local_codes=(), local_export=None):
    results = []
    glyphs = {
        '0': (56, 68, 76, 84, 100, 68, 56), '1': (16, 48, 16, 16, 16, 16, 56),
        '2': (56, 68, 4, 8, 16, 32, 124), '3': (120, 4, 4, 56, 4, 4, 120),
        '4': (8, 24, 40, 72, 124, 8, 8), '5': (124, 64, 64, 120, 4, 4, 120),
        '6': (56, 64, 64, 120, 68, 68, 56), '7': (124, 4, 8, 16, 32, 32, 32),
        '8': (56, 68, 68, 56, 68, 68, 56), '9': (56, 68, 68, 60, 4, 4, 56),
        'A': (56, 68, 68, 124, 68, 68, 68), 'B': (120, 68, 68, 120, 68, 68, 120),
        'C': (56, 68, 64, 64, 64, 68, 56), 'D': (120, 68, 68, 68, 68, 68, 120),
        'E': (124, 64, 64, 120, 64, 64, 124), 'F': (124, 64, 64, 120, 64, 64, 64),
        '-': (0, 0, 0, 124, 0, 0, 0),
    }

    def capture(name, keys=(), *, code=None, cursor=0, colors=None, alternate=False, unknown=None, frames=12):
        def verify(rgb):
            if name in ('cold', 'reset'):
                verify_picture(rgb, boot_model)

            def at(x, y):
                offset = (y * WIDTH + x) * 3
                return rgb[offset:offset+3]
            if code is not None:
                for column, digit in enumerate(code):
                    rows = tuple(sum(1 << (7 - x) for x in range(8)
                                     if at(56 + 8 * column + x, y) == RGB['w'])
                                 for y in range(97, 104))
                    if rows != glyphs[digit]:
                        raise ValueError(f'{name}: wrong glyph at column {column}: {rows}')
                digits = 12 if alternate else 16
                for digit in range(digits):
                    x = 56 + 8 * (digit + digit // 4)
                    if (at(x + 2, 108) == RGB['w']) != (digit == cursor):
                        raise ValueError(f'{name}: wrong code cursor at digit {digit}')
                if alternate and any(at(x, y) == RGB['w']
                                     for y in range(97, 104) for x in range(168, 208)):
                    raise ValueError(f'{name}: stale RGB digits remain on the decimal panel')
            if colors is not None:
                observed = [at(90 + 16 * index, 84) for index in range(4)]
                if any(expected is not None and actual != expected
                       for actual, expected in zip(observed, colors)):
                    raise ValueError(f'{name}: wrong preview swatches: {observed}')
            if unknown is not None:
                # The first label glyph is C for CODE NOT SET and D for
                # DECIMAL CODE. Check its actual pixels as well as the digits.
                rows = tuple(sum(1 << (7 - x) for x in range(8)
                                 if at(80 + x, y) == RGB['w']) for y in range(81, 88))
                if rows != glyphs['C' if unknown else 'D']:
                    raise ValueError(f'{name}: wrong decimal status label: {rows}')
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify,
                         capture=not local_codes)
        results.append(name)

    original = '7FFF-56B5-294A-0842'
    swatches = [bytes([v]) * 3 for v in (255, 173, 66, 5)]
    changed = [bytes((255, 255, 222)), *swatches[1:-1], bytes((10, 5, 5))]

    def action(name, *keys, **expected):
        capture(name, keys, **expected)
        capture(f'{name}-released', **expected)

    capture('cold', frames=150)
    action('settings', 'l', 'r')
    if indices or local_codes:
        action('index-editor', 'y', colors=swatches)
        action('index-open-code', 'l', code=original)
        zero = '0000-0000-0000'
        action('index-open', 'r', code=zero, alternate=True, unknown=False)

        def enter(password):
            digits = list('0' * 12)

            def show():
                return '-'.join(''.join(digits[start:start + 4]) for start in (0, 4, 8))

            for position, digit in enumerate(password.replace('-', '')):
                value = int(digit)
                step = 1 if value <= 5 else -1
                for press in range(min(value, 10 - value)):
                    digits[position] = str((int(digits[position]) + step) % 10)
                    action(f'index-{password}-{position}-{press}', 'up' if step == 1 else 'down',
                           code=show(), cursor=position, alternate=True)
                if position < 11:
                    action(f'index-{password}-advance-{position}', 'right', code=show(),
                           cursor=position+1, alternate=True)

        if local_codes:
            for index, (password, rgb555) in enumerate(local_codes):
                if index:
                    action('index-reopen-code', 'l', code=original)
                    action('index-reopen', 'r', code=zero, alternate=True)
                enter(password)
                action('import-local-index-shades', 'a')
                action('export-local-index-color', 'l', code=rgb555)
                action('close-local-index-color', 'b')
                action('undo-local-index-color', 'select', colors=swatches)
            if local_export is not None:
                # Set a known palette, then reopen the empty decimal
                # panel and ask it to describe the current colors.
                rgb555, code = local_export
                action('open-local-export-rgb', 'l', code=original)
                action('open-local-export-decimal', 'r', code=zero, alternate=True)
                enter(local_codes[1][0])
                action('set-local-export-colors', 'a')
                action('reopen-local-export-rgb', 'l', code=rgb555)
                action('reopen-local-export-decimal', 'r', code=zero, alternate=True)
                action('generate-local-export', 'x', code=code, alternate=True, unknown=False)
                action('apply-generated-local-export', 'a')
                action('reopen-exported-colors', 'l', code=rgb555)
            return results

        # The final index is deliberately absent. Earlier colors must not
        # be applied or destroy the entered code.
        missing = '0012-5670-4000'
        enter(missing)
        action('partial-index-rejected', 'a', code=missing, cursor=11, alternate=True, unknown=True)
        action('partial-index-cancel', 'b', colors=swatches)
        action('index-reopen-code', 'l', code=original)
        action('index-reopen', 'r', code=zero, alternate=True)
        mixed = '0012-5670-4999'
        enter(mixed)
        action('import-index-shades', 'a', colors=[RGB['r'], RGB['b'], bytes(3), RGB['b']])
        action('export-index-color', 'l', code='001F-7C00-0000-7C00')
        action('close-index-color', 'b')
        action('undo-index-color', 'select', colors=swatches)
        action('index-override-code', 'l', code=original)
        action('index-override-open', 'r', code=zero, alternate=True)
        enter('9999-9999-9999')
        action('index-whole-password-override', 'a', colors=[RGB['b'], RGB['r'], RGB['g'], bytes(3)])
        action('export-index-override', 'l', code='7C00-001F-03E0-0000')
        harness.core.retro_reset()
        capture('reset', frames=150)
        return results
    if decimal:
        action('decimal-editor', 'y', colors=swatches)
        action('decimal-open-code', 'l', code=original)
        zero = '0000-0000-0000'
        action('decimal-open', 'r', code=zero, alternate=True, unknown=False)
        action('unknown-password-keeps-panel', 'a', code=zero, alternate=True, unknown=True)
        action('decimal-cancel', 'b', colors=swatches)
        action('decimal-reopen-code', 'l', code=original)
        action('decimal-reopen', 'r', code=zero, alternate=True)
        action('decimal-wrap-cursor', 'left', code=zero, cursor=11, alternate=True)
        action('decimal-wrap-value', 'down', code='0000-0000-0009', cursor=11, alternate=True)
        action('decimal-wrap-up', 'up', code=zero, cursor=11, alternate=True)
        action('first-import-digit', 'up', code='0000-0000-0001', cursor=11, alternate=True)
        pending = harness.snapshot()
        colors = [RGB[key] for key in ('r', 'g', 'b', 'w')]
        action('import-decimal', 'a', colors=colors)
        action('decimal-shows-imported-rgb', 'l', code='001F-03E0-7C00-7FFF')
        harness.restore(pending)
        action('import-decimal-replay', 'a', colors=colors)
        action('undo-decimal-import', 'select', colors=swatches)
        action('undo-decimal-shows-original-rgb', 'l', code=original)
        action('decimal-toggle-to-password', 'r', code=zero, alternate=True)
        for digit in range(12):
            code = '-'.join(('9' * (digit + 1) + '0' * (11 - digit))[i:i + 4] for i in (0, 4, 8))
            action(f'select-second-password-digit-{digit}', 'down', code=code, cursor=digit, alternate=True)
            if digit < 11:
                action(f'advance-to-decimal-digit-{digit + 1}', 'right', code=code,
                       cursor=digit + 1, alternate=True)
        action('import-second-decimal', 'a', colors=[RGB[key] for key in ('b', 'r', 'g')] + [bytes(3)])
        action('export-second-decimal', 'l', code='7C00-001F-03E0-0000')
        action('close-second-decimal-export', 'b')
        action('undo-second-decimal', 'select', colors=swatches)
        action('reopen-after-second-decimal', 'l', code=original)
        action('decimal-toggle-to-password-again', 'r', code=zero, alternate=True)
        action('decimal-toggle-to-rgb', 'r', code=original)
        harness.core.retro_reset()
        capture('reset', frames=150)
        return results
    if initial_palette is not None:
        # Core-specific color conversion can differ between these endpoints.
        # Verify directly rendered primaries and the full 15-bit code.
        def endpoint_color(word):
            value = int(word, 16)
            levels = [(value >> shift) & 31 for shift in (0, 5, 10)]
            return bytes(level * 255 // 31 for level in levels) if all(
                level in (0, 31) for level in levels) else None

        seeded = [endpoint_color(word) for word in initial_palette.split('-')]
        action('seeded-editor', 'y', colors=seeded)
        action('seeded-code', 'l', code=initial_palette)
        changed_digit = f'{(int(initial_palette[0], 16) + 1) % 8:X}'
        action('change-seeded-code', 'up', code=changed_digit + initial_palette[1:])
        action('apply-seeded-edit', 'a', colors=[None, *seeded[1:]])
        action('undo-seeded-edit', 'select', colors=seeded)
        action('export-restored-seed', 'l', code=initial_palette)
        action('close-seeded-code', 'b', colors=seeded)
        action('copy-game-colors', 'y', colors=swatches)
        action('show-game-color-code', 'l', code=original)
        harness.core.retro_reset()
        capture('reset', frames=150)
        action('reset-settings', 'l', 'r')
        action('reset-seeded-editor', 'y', colors=seeded)
        action('reset-seeded-code', 'l', code=initial_palette)
        return results
    action('editor', 'y', colors=swatches)
    action('export', 'l', code=original)
    action('wrap-first-digit', 'up', code='0FFF-56B5-294A-0842')
    action('cancel', 'b', colors=swatches)
    action('reopen', 'l', code=original)
    action('edit-first-digit', 'down', code='6FFF-56B5-294A-0842')
    action('select-last-digit', 'left', code='6FFF-56B5-294A-0842', cursor=15)
    action('edit-last-digit', 'up', code='6FFF-56B5-294A-0843', cursor=15)
    action('apply', 'a', colors=changed)
    action('export-accepted', 'l', code='6FFF-56B5-294A-0843')
    action('close-code', 'b', colors=changed)
    action('clear-two-shades', 'y', colors=swatches)
    action('restore-two-shades', 'select', colors=changed)
    action('new-code', 'l', code='6FFF-56B5-294A-0843')
    action('change-code', 'up', code='7FFF-56B5-294A-0843')
    partly_changed = [*swatches[:-1], changed[-1]]
    action('apply-new-code', 'a', colors=partly_changed)
    action('undo-applied-code', 'select', colors=changed)
    action('verify-restored-code', 'l', code='6FFF-56B5-294A-0843')
    harness.core.retro_reset()
    capture('reset', frames=150)
    action('reset-settings', 'l', 'r')
    action('reset-editor', 'y', colors=swatches)
    action('reset-code', 'l', code=original)
    return results


def exercise_palette_still(harness, output, boot_model):
    observed = {}
    marker = (TOP + 17 * 8) * WIDTH * 3 + (LEFT + 8) * 3

    def observe(name, keys=(), frames=24):
        harness.exercise(output, boot_model, name, frames, pads=(keys,),
                         verifier=lambda rgb: observed.update({name: rgb[marker:marker + 3]}))

    observe('cold', frames=150)
    observe('queue-gb-update', ('up',))
    observe('open-settings', ('l', 'r'))
    observe('open-editor', ('y',))
    observe('freeze', ('start',))
    observe('hold-frozen', frames=260)
    observe('resume', ('start',))
    for name in ('queue-gb-update', 'open-settings', 'open-editor', 'freeze', 'hold-frozen'):
        if observed[name] != observed['cold']:
            raise ValueError(f'{name}: still preview did not retain the pre-update pixel')
    if max(observed['resume']) >= 25 or max(observed['cold']) < 60:
        raise ValueError('still preview did not resume with the new Game Boy tile')
    return {name: list(rgb) for name, rgb in observed.items()}


def exercise_mouse(harness, output, boot_model, *, decimal=False):
    observed = {}
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)

    def observe(name, mouse=(0, 0, 0, 0), frames=24, primary=()):
        def verify(rgb):
            cursor = [(80 + 16 * item + 4) * WIDTH * 3 + (64 + 2) * 3 for item in range(4)]
            observed[name] = [item for item, offset in enumerate(cursor)
                              if rgb[offset:offset + 3] == RGB['w']]
            if primary:
                # The guest draws its input marker in the viewport above the panel.
                colors = tuple(bytes([level]) * 3 for level in (255, 173, 82, 16))
                stop = 64 * WIDTH * 3
                indices = expected_frame(boot_model, primary[0])
                expected = with_default_border(b''.join(colors[index] for index in indices), boot_model)
                verify_rgb(rgb[:stop], expected[:stop], name)
        harness.mouse = mouse
        harness.exercise(output, boot_model, name, frames, pads=(primary,), verifier=verify)
        harness.mouse = (0, 0, 0, 0)

    def captured(name):
        return (output / f'{name}.ppm').read_bytes().split(b'\n', 3)[3]

    def swatches(name):
        screen = captured(name)
        offsets = [(84 * WIDTH + 90 + 16 * index) * 3 for index in range(4)]
        return [tuple(screen[offset:offset + 3]) for offset in offsets]

    if decimal:
        def verify_digit(name, column, expected):
            rgb = captured(name)
            rows = tuple(sum(1 << (7 - x) for x in range(8)
                             if rgb[(y * WIDTH + 56 + 8 * column + x) * 3:
                                    (y * WIDTH + 57 + 8 * column + x) * 3] == RGB['w'])
                         for y in range(97, 104))
            if rows != expected:
                raise ValueError(f'{name}: wrong decimal digit at column {column}: {rows}')

        observe('cold', frames=150)
        observe('open-for-decimal', (0, 0, 1, 1))
        observe('release-open-for-decimal')
        observe('decimal-rgb-editor', (0, 0, 0, 1))
        observe('release-decimal-rgb-editor')
        observe('mouse-open-rgb-code', (0, 9, 0, 1), 1)
        observe('mouse-rgb-code-ready')
        observe('mouse-toggle-decimal', (0, 9, 0, 1), 1)
        observe('mouse-decimal-ready')
        verify_digit('mouse-decimal-ready', 0, (56, 68, 76, 84, 100, 68, 56))
        ready = captured('mouse-decimal-ready')
        if any(ready[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3] == RGB['w']
               for y in range(97, 104) for x in range(168, 208)):
            raise ValueError('mouse left the RGB digits on the code panel')
        observe('mouse-wrap-decimal-cursor', (-9, 0, 0, 0), 1)
        observe('mouse-wrapped-decimal-cursor')
        cursor = (108 * WIDTH + 56 + 8 * 13 + 2) * 3
        if captured('mouse-wrapped-decimal-cursor')[cursor:cursor+3] != RGB['w']:
            raise ValueError('mouse did not move to the last decimal digit')
        # Two downward moves above left a positive sub-cell remainder.
        observe('mouse-select-decimal-one', (0, -16, 0, 0), 1)
        observe('mouse-decimal-one-ready')
        verify_digit('mouse-decimal-one-ready', 13, (16, 48, 16, 16, 16, 16, 56))
        observe('mouse-apply-decimal', (0, 0, 1, 0))
        imported = [RGB[key] for key in ('r', 'g', 'b', 'w')]
        actual = swatches('mouse-apply-decimal')
        if actual != [tuple(color) for color in imported]:
            raise ValueError(f'mouse did not apply the mapped decimal palette: {actual}')
        observe('mouse-release-decimal-apply')
        observe('mouse-close-after-decimal', (0, 0, 1, 1))
        viewport = with_default_border(
            b''.join(imported[index] for index in expected_frame(boot_model)), boot_model)
        verify_rgb(captured('mouse-close-after-decimal'), viewport, 'mouse imported decimal viewport')
        harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
        return observed

    observe('cold', frames=150)
    observe('both-buttons', (0, 0, 1, 1))
    observe('release')
    observe('port1-direction-with-mouse-panel', primary=('down',))
    observe('port1-action-with-mouse-panel', primary=('a',))
    observe('move-down', (0, 9, 0, 0), 1)
    observe('border-selected')
    observe('move-up', (0, -9, 0, 0), 1)
    observe('palette-selected')
    observe('first-short-motion', (0, 11, 0, 0), 1)
    observe('first-short-motion-settled')
    observe('second-short-motion', (0, 5, 0, 0), 1)
    observe('accumulated-motion')
    observe('short-return-one', (0, -11, 0, 0), 1)
    observe('short-return-one-settled')
    observe('short-return-two', (0, -5, 0, 0), 1)
    observe('after-short-return')
    observe('left-click', (0, 0, 1, 0))
    observe('release-again')
    observe('close', (0, 0, 1, 1))
    for name, expected in (('both-buttons', [0]), ('port1-direction-with-mouse-panel', [0]),
                           ('port1-action-with-mouse-panel', [0]),
                           ('border-selected', [1]),
                           ('palette-selected', [0]), ('first-short-motion-settled', [1]),
                           ('accumulated-motion', [2]), ('short-return-one-settled', [1]),
                           ('after-short-return', [0]), ('left-click', [0])):
        if observed[name] != expected:
            raise ValueError(f'{name}: mouse selected rows {observed[name]}, expected {expected}')
    closed = (output / 'close.ppm').read_bytes().split(b'\n', 3)[3]
    colors = tuple(RGB[key] for key in ('w', 'y', 'g', 'r'))
    expected = with_default_border(b''.join(colors[index] for index in expected_frame(boot_model)), boot_model)
    verify_rgb(closed, expected, 'mouse selected palette after closing')
    # A mouse-only path can open the drawing surface from the Border row,
    # leave a mark and return to gameplay without borrowing port 1.
    observe('release-close')
    observe('open-for-drawing', (0, 0, 1, 1))
    observe('release-open-drawing')
    observe('move-drawing-row', (0, 9, 0, 0), 1)
    observe('drawing-row')
    observe('open-drawing', (0, 0, 0, 1))
    observe('release-drawing')
    observe('mouse-only-paint', (0, 0, 1, 0))
    observe('release-paint')
    observe('close-drawing', (0, 0, 1, 1))
    painted = (output / 'close-drawing.ppm').read_bytes().split(b'\n', 3)[3]
    mark = (28 * WIDTH + 36) * 3
    if painted[mark:mark + 3] != RGB['r']:
        raise ValueError(f'mouse could not paint without using the gamepad: {painted[mark:mark + 3].hex()}')
    harness.core.retro_reset()
    observe('reset-for-editor', frames=150)
    observe('open-for-editor', (0, 0, 1, 1))
    observe('release-open-editor')
    observe('open-rgb-editor', (0, 0, 0, 1))
    observe('release-open-rgb')
    observe('select-second-shade', (9, 0, 0, 0), 1)
    observe('second-shade')
    observe('increase-red', (0, 0, 1, 0))
    observe('release-increase')
    observe('decrease-red', (0, 0, 0, 1))
    observe('release-decrease')
    observe('open-chart-with-mouse', (0, -9, 0, 1), 1)
    observe('mouse-chart')
    observe('cancel-mouse-chart', (0, 0, 0, 1))
    observe('release-chart-cancel')
    observe('open-code-with-mouse', (0, 9, 0, 1), 1)
    observe('mouse-code')
    observe('cancel-mouse-code', (0, 0, 0, 1))
    observe('release-code-cancel')
    observe('close-editor', (0, 0, 1, 1))

    original = [(level,) * 3 for level in (255, 173, 66, 5)]
    edited = original.copy()
    edited[1] = (181, 173, 173)
    for name, expected in (('open-rgb-editor', original), ('increase-red', edited),
                           ('decrease-red', original), ('cancel-mouse-chart', original),
                           ('cancel-mouse-code', original)):
        if swatches(name) != expected:
            raise ValueError(f'{name}: incorrect RGB editor swatches {swatches(name)}')
    chart = captured('mouse-chart')
    chart_swatch = (84 * WIDTH + 76 + 8 * 5) * 3
    if chart[chart_swatch:chart_swatch + 3] != RGB['r']:
        raise ValueError('right-button upward motion did not open the color chart')
    code = captured('mouse-code')
    first_digit = tuple(sum(1 << (7 - x) for x in range(8)
                            if code[(row * WIDTH + 56 + x) * 3: (row * WIDTH + 57 + x) * 3] == RGB['w'])
                        for row in range(97, 104))
    if first_digit != (124, 4, 8, 16, 32, 32, 32):
        raise ValueError('right-button downward motion did not open the palette code')
    colors = tuple(bytes(color) for color in original)
    closed = captured('close-editor')
    expected = with_default_border(b''.join(colors[index] for index in expected_frame(boot_model)), boot_model)
    verify_rgb(closed, expected, 'mouse closed RGB editor')
    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
    return observed


def exercise_credits(harness, output, boot_model):
    observed = {}
    peaks = {}

    def observe(name, frames=4, keys=(), keep=False, sound=False):
        verifier = lambda rgb: observed.update({name: rgb}) if keep else None
        if sound:
            harness.samples = array('h')
        try:
            harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verifier)
            if sound:
                peaks[name] = max(map(abs, harness.samples), default=0)
        finally:
            harness.samples = None

    def enter():
        for index, key in enumerate('lllrrrlllrrrrrrr'):
            observe(f'shoulder-{index}', keys=(key,))
            observe(f'gap-{index}')

    def ink(picture):
        rows = [y for y in range(HEIGHT) if any(picture[y * WIDTH * 3:(y + 1) * WIDTH * 3])]
        if not rows:
            raise ValueError('credits had no rendered text')
        if len(rows) > 40:
            raise ValueError('credits covered more rows than the authored text')
        return rows

    observe('cold', frames=150, keep=True)
    enter()
    observe('credits-first', frames=92, keep=True, sound=True)
    state = harness.snapshot()
    observe('credits-second', frames=64, keep=True, sound=True)
    harness.restore(state)
    observe('credits-restored', frames=64, keep=True, sound=True)
    first, second = [ink(observed[name]) for name in ('credits-first', 'credits-second')]
    if not first[0] - 18 <= second[0] <= first[0] - 14:
        raise ValueError(f'credits did not scroll 16 pixels: {first[0]}, {second[0]}')
    if observed['credits-second'] != observed['credits-restored']:
        raise ValueError('credits did not replay the same frame after restoring')
    if any(peak < 64 for peak in peaks.values()):
        raise ValueError(f'credits cue was silent in a sampled interval: {peaks}')
    observe('after', frames=1100, keep=True)
    if observed['after'] != observed['cold']:
        raise ValueError('credits did not restore the cold gameplay picture')
    observe('resumed-input', frames=30, keys=('right',), keep=True, sound=True)
    if peaks['resumed-input'] > 32:
        raise ValueError(f'credits cue continued after gameplay resumed: {peaks}')
    verify_picture(observed['resumed-input'], boot_model, 'right')
    harness.core.retro_reset()
    observe('reset', frames=150, keep=True)
    if observed['reset'] != observed['cold']:
        raise ValueError('reset retained the credits state')
    return {'first_visible_row': first[0], 'later_visible_row': second[0], 'pcm_peaks': peaks}


def exercise_paint(harness, output, boot_model):
    observed = {}
    cells = ((4, 3), (6, 5), (5, 3), (6, 3), (7, 3))

    def observe(name, keys=(), frames=24, *, mouse=(0, 0, 0, 0)):
        def verify(rgb):
            offsets = [((y * 8 + 4) * WIDTH + x * 8 + 4) * 3 for x, y in cells]
            observed[name] = [tuple(rgb[offset:offset + 3]) for offset in offsets]
        harness.mouse = mouse
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify)
        harness.mouse = (0, 0, 0, 0)

    def key(name, *keys, frames=24):
        observe(f'{name}-pressed', keys, frames)
        observe(name, frames=frames)

    observe('cold', frames=150)
    key('menu', 'l', 'r')
    key('border', 'down')
    key('open-paint', 'y')
    key('red', 'a')
    key('step-right', 'right')
    key('undo', 'x')
    key('second-color', 'y')
    key('step-left', 'left')
    key('green', 'a')
    key('move-towards-game', 'right', 'down')
    key('enter-game', 'right', 'down')
    key('restricted', 'a')
    key('allow-game', 'start')
    key('draw-over-game', 'a')
    key('close', 'b')
    key('hide-drawing-menu', 'l', 'r')
    key('hide-drawing', 'x')
    key('show-game-without-drawing', 'b')
    key('restore-drawing-menu', 'l', 'r')
    key('restore-drawing', 'x')
    key('show-game-with-drawing', 'b')
    key('choose-border-menu', 'l', 'r')
    key('choose-theme', 'right')
    key('show-theme', 'b')
    key('choose-drawing-menu', 'l', 'r')
    key('recover-art-over-theme', 'x')
    key('show-art-over-theme', 'b')
    key('reopen-menu', 'l', 'r')
    key('reopen-paint', 'y')
    key('clear', 'select')
    key('close-cleared', 'b')
    key('choose-game-border-menu', 'l', 'r')
    key('choose-game-border', 'left')
    key('close-game-border-menu', 'b')
    harness.core.retro_reset()
    observe('reset', frames=150)
    key('stroke-menu', 'l', 'r', frames=8)
    key('stroke-border', 'down', frames=8)
    key('stroke-open', 'y', frames=8)
    observe('hold-draw', ('a',), frames=2)
    observe('hold-draw-and-move', ('a', 'right'), frames=12)
    observe('release-stroke', frames=8)
    key('close-stroke', 'b', frames=8)
    key('pad-undo-menu', 'l', 'r', frames=8)
    key('pad-undo-paint', 'y', frames=8)
    key('pad-undo', 'x', frames=8)
    key('close-pad-undo', 'b', frames=8)
    key('mouse-stroke-menu', 'l', 'r', frames=8)
    key('mouse-stroke-open', 'y', frames=8)
    key('clear-stroke', 'select', frames=8)
    key('mouse-stroke-start', 'left', frames=8)
    key('mouse-stroke-left', 'left', frames=8)
    key('mouse-stroke-origin', 'left', frames=8)
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    observe('hold-left-button', frames=3, mouse=(0, 0, 1, 0))
    for step in range(3):
        observe(f'mouse-stroke-step-{step}', frames=1, mouse=(9, 0, 1, 0))
    observe('release-mouse-stroke', frames=8)
    key('close-mouse-stroke', 'b', frames=8)
    key('mouse-undo-menu', 'l', 'r', frames=8)
    key('mouse-undo-paint', 'y', frames=8)
    key('previous-stroke-color', 'y', frames=8)
    key('separate-stroke', 'a', frames=8)
    key('crossing-stroke-color', 'y', frames=8)
    observe('crossing-start', mouse=(0, 0, 1, 0), frames=2)
    observe('crossing-left', mouse=(-24, 0, 1, 0), frames=1)
    observe('crossing-right', mouse=(24, 0, 1, 0), frames=1)
    observe('release-crossing', frames=8)
    key('crossing-undo', 'x', frames=8)
    key('close-crossing-undo', 'b', frames=8)
    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
    white, initial = observed['cold'][:2]
    red = (255, 0, 0)
    if (observed['step-right'][0] != (255, 0, 0) or observed['undo'][0] != white
            or observed['move-towards-game'][0] != (0, 255, 0)
            or observed['restricted'][1] != initial
            or observed['close'][:2] != [(0, 255, 0), (0, 255, 0)]
            or observed['show-game-without-drawing'][:2] != [white, initial]
            or observed['show-game-with-drawing'] != observed['close']
            or observed['show-theme'][1] != initial
            or observed['show-art-over-theme'][:2] != observed['close'][:2]
            or observed['close-cleared'][:2] != observed['show-theme'][:2]
            or observed['close-game-border-menu'][:2] != [white, initial]
            or observed['reset'][:2] != [white, initial]):
        raise ValueError(f'paint observations differ from authored tile and viewport colors: {observed}')
    for name in ('close-stroke', 'close-mouse-stroke'):
        if observed[name] != [red, initial, red, red, red]:
            raise ValueError(f'{name}: drawing stroke did not preserve all four cells: {observed[name]}')
    if observed['close-pad-undo'] != [white, initial, white, white, white]:
        raise ValueError(f'Undo did not remove the whole pad stroke: {observed["close-pad-undo"]}')
    if observed['close-crossing-undo'] != [red, initial, red, red, (0, 255, 0)]:
        raise ValueError(f'Undo did not preserve the earlier paint: {observed["close-crossing-undo"]}')
    return observed


def exercise_paint_brush(harness, output, boot_model):
    observed = {}
    green_pixels = {}
    left = {(x, y) for y in range(4) for x in range(4)}
    right = {(x + 4, y) for x, y in left}
    whole = {(x, y) for y in range(8) for x in range(8)}

    def observe(name, keys=(), frames=8, mouse=(0, 0, 0, 0)):
        def verify(rgb):
            colors = {}
            for x, y in whole:
                start = ((24 + y) * WIDTH + 32 + x) * 3
                colors.setdefault(bytes(rgb[start:start + 3]), set()).add((x, y))
            observed[name] = colors.get(RGB['r'], set())
            green_pixels[name] = colors.get(RGB['g'], set())
        harness.mouse = mouse
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify)
        harness.mouse = (0, 0, 0, 0)

    def key(name, *keys):
        observe(f'{name}-pressed', keys)
        observe(name)

    observe('cold', frames=150)
    key('menu', 'l', 'r')
    key('border', 'down')
    key('paint', 'y')
    key('fine', 'r')
    key('fine-first', 'a')
    key('right', 'right')
    key('green', 'y')
    key('fine-second', 'a')
    key('show-both', 'right')
    key('undo', 'x')
    key('return-to-cell', 'left')
    key('coarse', 'r')
    for index in range(11):
        key(f'cycle-color-{index}', 'y')
    key('coarse-paint', 'a')
    key('fine-again', 'r')
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    # Give detection a neutral report, then hold the right button until
    # the next manual mouse read. Repeated reports leave the brush still.
    observe('attach-mouse')
    observe('erase-right-quadrant', frames=3, mouse=(0, 0, 0, 1))
    observe('release-erase')
    observe('move-away', frames=4, mouse=(4, 0, 0, 0))
    observe('after-move')
    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
    key('closed', 'b')
    harness.core.retro_reset()
    observe('reset', frames=150)
    expected = {'show-both': left, 'undo': left, 'after-move': whole - right,
                'closed': whole - right, 'reset': set()}
    for name, pixels in expected.items():
        if observed[name] != pixels:
            raise ValueError(f'{name}: brush footprint differs at {sorted(observed[name] ^ pixels)}')
    if green_pixels['show-both'] != right or green_pixels['undo']:
        raise ValueError('independent green quadrant was lost or survived Undo')
    return {name: len(observed[name]) for name in expected}


def exercise_paint_detail(harness, output, boot_model):
    red = {(32, 24): 'r'}
    neighbors = red | {(34, 24): 'g'}
    crossing = neighbors | {(x, 24): 'g' for x in (36, 38, 40)}
    completed = []

    def run(name, *buttons, frames=8, verifier=lambda _: None):
        harness.exercise(output, boot_model, name, frames, pads=(buttons,), verifier=verifier)

    def key(name, *buttons):
        run(f'{name}-pressed', *buttons)
        run(name)

    def open_paint(name):
        key(f'{name}-menu', 'l', 'r')
        key(f'{name}-paint', 'y')

    def expect(name, pixels, *, bounds=(32, 24, 48, 32)):
        expected = {(x + dx, y + dy): RGB[color] for (x, y), color in pixels.items()
                    for dx in range(2) for dy in range(2)}
        left, top, right, bottom = bounds

        def verify(screen):
            for y in range(top, bottom):
                for x in range(left, right):
                    offset = (y * WIDTH + x) * 3
                    wanted = expected.get((x, y), baseline[offset:offset+3])
                    if screen[offset:offset+3] != wanted:
                        raise ValueError(f'{name}: incorrect drawing pixel at ({x},{y})')

        run(name, verifier=verify)
        completed.append(name)

    def mouse(name, *, dx=0, right=0):
        harness.mouse = (dx, 0, 0, right)
        run(name, frames=3 if right else 1)
        harness.mouse = (0, 0, 0, 0)
        run(f'{name}-release')

    run('cold', frames=150)
    baseline = (output / 'cold.ppm').read_bytes().split(b'\n', 3)[3]
    key('menu', 'l', 'r')
    key('border', 'down')
    key('paint', 'y')
    key('detail', 'r', 'y')
    key('red', 'a')
    key('move-two', 'right')
    key('green-ink', 'y')
    key('green', 'a')
    key('close-neighbors', 'b')
    expect('neighbors', neighbors)
    open_paint('reopen-neighbors')
    saved = harness.snapshot()
    for label in ('first', 'replay'):
        if label == 'replay':
            harness.restore(saved)
        key(f'{label}-undo', 'x')
        key(f'{label}-close-undo', 'b')
        expect(f'{label}-undo-neighbor', red)
    open_paint('stroke')
    # A remains held while the direction is pressed three times.
    for index in range(3):
        run(f'hold-{index}', 'a')
        run(f'drag-{index}', 'a', 'right', frames=1)
    run('release-stroke')
    key('close-crossing', 'b')
    expect('crossing', crossing)
    open_paint('clear')
    key('clear-canvas', 'select')
    key('close-clear', 'b')
    expect('clear', {})
    open_paint('recover')
    key('recover-canvas', 'x')
    run('restore-settle', frames=60)
    key('close-restored', 'b')
    expect('clear-recovery', crossing)

    open_paint('mouse-erase')
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    run('mouse-attached')
    mouse('mouse-move-left', dx=-2)
    mouse('mouse-erase-mark', right=1)
    key('close-mouse-erase', 'b')
    reduced = {point: color for point, color in crossing.items() if point != (38, 24)}
    expect('mouse-erase-leaves-neighbors', reduced)
    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
    open_paint('quadrant-erase')
    key('quadrant-brush', 'r')
    key('start-preview', 'l')
    key('mark-quadrant', 'a')
    key('apply-preview', 'select')
    key('close-preview', 'b')
    expect('erase-quadrant-keeps-other-marks', red | {(34, 24): 'g', (40, 24): 'g'})
    open_paint('undo-preview')
    key('undo-quadrant', 'x')
    key('close-undo-preview', 'b')
    expect('undo-erase-restores-details', reduced)
    return completed


def exercise_paint_pixel(harness, output, boot_model):
    observed = []
    bounds = (24, 16, 234, 40)
    capacity = 40

    def run(name, *buttons, frames=8, mouse=None, verify=lambda _: None):
        harness.mouse = mouse or (0, 0, 0, 0)
        harness.exercise(output, boot_model, name, frames, pads=(buttons,), verifier=verify)

    def key(name, *buttons):
        run(f'{name}-pressed', *buttons)
        run(name)

    def open_paint(name):
        key(f'{name}-menu', 'l', 'r')
        key(f'{name}-canvas', 'y')

    def expect(name, pixels):
        def verify(screen):
            left, top, right, bottom = bounds
            for y in range(top, bottom):
                for x in range(left, right):
                    offset = (y * WIDTH + x) * 3
                    wanted = pixels.get((x, y), baseline[offset:offset+3])
                    if screen[offset:offset+3] != wanted:
                        raise ValueError(f'{name}: incorrect drawing pixel at ({x},{y})')
        run(name, verify=verify)
        observed.append(name)

    run('cold', frames=150, verify=lambda picture: verify_picture(picture, boot_model))
    baseline = (output / 'cold.ppm').read_bytes().split(b'\n', 3)[3]
    key('menu', 'l', 'r')
    key('border', 'down')
    key('canvas', 'y')
    key('pixel-pen', 'r', 'x')
    key('red', 'a')
    key('one-right', 'right')
    key('one-up', 'up')
    key('green-ink', 'y')
    key('green', 'a')
    key('close-two-colors', 'b')
    marks = {(32, 24): RGB['r'], (33, 23): RGB['g']}
    expect('isolated-one-pixel-marks', marks)

    open_paint('undo')
    saved = harness.snapshot()
    for label in ('first', 'replay'):
        if label == 'replay':
            harness.restore(saved)
        key(f'{label}-undo', 'x')
        key(f'{label}-close', 'b')
        expect(f'{label}-undo-color', {(32, 24): RGB['r']})

    open_paint('mouse')
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    run('mouse-neutral')
    run('mouse-diagonal', frames=1, mouse=(5, 5, 1, 0))
    run('mouse-release', frames=20)
    key('close-diagonal', 'b')
    stroke = {(33 + step, 23 + step): RGB['g'] for step in range(6)}
    drawing = {(32, 24): RGB['r']} | stroke
    expect('mouse-paints-each-pixel', drawing)

    open_paint('erase')
    run('mouse-erase-endpoint', frames=3, mouse=(0, 0, 0, 1))
    run('mouse-release-erase')
    key('close-erased', 'b')
    drawing.pop((38, 28))
    expect('right-click-erases-one-pixel', drawing)
    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
    open_paint('clear')
    key('clear-pixels', 'select')
    key('close-clear', 'b')
    expect('cleared', {})
    open_paint('recover')
    key('undo-clear', 'x')
    run('recover-settle', frames=64)
    key('close-recovered', 'b')
    expect('clear-undo-restores-pixels', drawing)

    open_paint('preview')
    key('quadrant-preview', 'r')
    key('start-preview', 'l')
    key('mark-quadrant', 'a')
    key('confirm-quadrant-erase', 'select')
    run('erase-settle', frames=16)
    key('close-preview', 'b')
    expect('quadrant-erase-keeps-surrounding-pixels',
           {point: color for point, color in drawing.items()
            if not (36 <= point[0] < 40 and 28 <= point[1] < 32)})
    open_paint('undo-preview')
    key('undo-quadrant-erase', 'x')
    key('close-undo-preview', 'b')
    expect('undo-quadrant-erase-restores-pixels', drawing)

    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    run('mouse-attached')
    run('mouse-opens-menu', frames=3, mouse=(0, 0, 1, 1))
    run('release-open')
    # The settings cursor is still on Border. Open the pixel pen using
    # only the mouse, then move exactly one pixel and place a mark.
    run('mouse-opens-pixel-pen', frames=1, mouse=(0, -8, 0, 1))
    run('release-entry')
    run('mouse-moves-one-pixel', frames=1, mouse=(1, 0, 0, 0))
    run('settle-move')
    run('mouse-draws-one-pixel', frames=3, mouse=(0, 0, 1, 0))
    run('release-draw')
    run('mouse-closes-canvas', frames=3, mouse=(0, 0, 1, 1))
    drawing[(37, 28)] = RGB['g']
    expect('mouse-only-pixel-pen', drawing)

    # Two distinct cells are already marked. Fill the free slots, then
    # try one more without disturbing any occupied slot.
    harness.core.retro_set_controller_port_device(1, DEVICE_JOYPAD)
    open_paint('capacity')
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    run('capacity-mouse-neutral')
    x, y = 37, 28
    for advance in range(1, capacity):
        if advance == 15:
            # Use yellow in the upper slots to check both color planes.
            key('high-slot-blue-ink', 'y')
            key('high-slot-yellow-ink', 'y')
        dx, dy = (0, -8) if advance == 23 else (8 if advance < 23 else -8, 0)
        run(f'capacity-move-{advance}', frames=1, mouse=(dx, dy, 0, 0))
        x += dx
        y += dy
        run(f'capacity-ink-{advance}', frames=3, mouse=(0, 0, 1, 0))
        run(f'capacity-release-{advance}')
        if advance < capacity - 1:
            drawing[(x, y)] = RGB['y' if advance >= 15 else 'g']
    last_x, last_y = x, y
    key('capacity-close', 'b')
    expect('pixel-pool-full-preserves-art', drawing)
    open_paint('high-slots-clear')
    key('clear-full-pool', 'select')
    key('close-empty-full-pool', 'b')
    expect('full-pool-cleared', {})
    open_paint('high-slots-undo')
    key('undo-full-pool-clear', 'x')
    run('restore-full-pool', frames=64)
    key('close-restored-full-pool', 'b')
    expect('clear-undo-restores-all-pixel-tiles', drawing)
    open_paint('reuse')
    run('reuse-move-to-occupied-cell', frames=1, mouse=(8, 0, 0, 0))
    run('reuse-erase-last', frames=3, mouse=(0, 0, 0, 1))
    run('reuse-release-erase')
    run('reuse-return-to-free-cell', frames=1, mouse=(-8, 0, 0, 0))
    run('reuse-ink', frames=3, mouse=(0, 0, 1, 0))
    run('reuse-release-ink')
    key('reuse-close', 'b')
    drawing.pop((last_x + 8, last_y))
    drawing[(last_x, last_y)] = RGB['y']
    expect('erasure-releases-a-pixel-character', drawing)

    # All slots are occupied again. Complete a two-by-two yellow
    # square without changing any preceding pixels. The now exact detail
    # representation should let the next single pixel use its freed slot.
    open_paint('fold')
    run('fold-move-left', frames=1, mouse=(-1, 0, 0, 0))
    run('fold-top-left', frames=3, mouse=(0, 0, 1, 0))
    run('fold-top-right', frames=1, mouse=(1, 0, 1, 0))
    run('fold-bottom-right', frames=1, mouse=(0, 1, 1, 0))
    run('fold-bottom-left', frames=1, mouse=(-1, 0, 1, 0))
    run('fold-release', frames=20)
    key('fold-close', 'b')
    separate = drawing.copy()
    drawing.pop((last_x, last_y))
    drawing.update({(x, y): RGB['y'] for x in (last_x - 1, last_x) for y in (last_y, last_y + 1)})
    expect('complete-small-square-keeps-all-pixels', drawing)
    folded = harness.snapshot()
    open_paint('fold-undo')
    key('undo-fold', 'x')
    run('fold-undo-settle', frames=64)
    key('fold-undo-close', 'b')
    expect('undo-fold-restores-the-original-pixel-slot', separate)
    harness.restore(folded)
    open_paint('fold-reuse')
    run('fold-reuse-move', frames=1, mouse=(0, 16, 0, 0))
    run('fold-reuse-ink', frames=3, mouse=(0, 0, 1, 0))
    run('fold-reuse-release')
    key('fold-reuse-close', 'b')
    drawing[(last_x - 1, last_y + 17)] = RGB['y']
    expect('completed-square-frees-one-pixel-slot', drawing)
    harness.core.retro_reset()
    run('reset', frames=150, verify=lambda picture: verify_picture(picture, boot_model))
    return observed


def exercise_paint_capacity(harness, output, boot_model, *, full=False, shared=False, collisions=False):
    def run(frames, keys=(), motion=(0, 0), drawing=False, erasing=False):
        harness.pressed = {(0, SNES_BUTTONS[key]) for key in keys}
        harness.mouse = (*motion, int(drawing), int(erasing))
        for _ in range(frames):
            harness.core.retro_run()
        harness.mouse = (0, 0, 0, 0)

    def key(*keys):
        run(8, keys)
        run(8)

    harness.exercise(output, boot_model, 'cold', 150)
    key('l', 'r')
    key('down')
    key('y')
    key('r')
    key('start')
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    run(8)

    columns, rows = (16, 14) if full or shared or collisions else (12, 8)

    def paint_rows(count=rows):
        # A single relative report spans up to 32 fine squares. Alternate
        # directions so each row starts where the previous one ended.
        for row in range(count):
            distance = (columns * 8 - 4) * (1 if row % 2 == 0 else -1)
            run(1, motion=(distance, 0), drawing=True)
            run(24)
            if row < count - 1:
                run(1, motion=(0, 8))
                run(2)

    if full:
        return exercise_distinct_paint_tiles(harness, output, boot_model, run, key)
    top = 24
    paint_rows()
    if not collisions:
        key('y')
    run(1, motion=(0, 4 - 8 * (rows - 1)))
    run(2)
    paint_rows()
    if collisions:
        return exercise_colliding_paint_tiles(harness, output, boot_model, run, key, columns, rows)
    if shared:
        def verify_quadrants(label, left_tile, expected):
            def verify(rgb):
                for dy in range(8):
                    start = ((top + (rows - 1) * 8 + dy) * WIDTH + 32) * 3
                    for column in range(columns):
                        colors = left_tile if column == 0 else expected
                        index = (dy >= 4) * 2
                        target = RGB[colors[index]] * 4 + RGB[colors[index + 1]] * 4
                        offset = start + column * 8 * 3
                        verify_rgb(rgb[offset:offset + 8 * 3], target, f'{label} tile {column}, row {dy}')
            harness.exercise(output, boot_model, label, 8, verifier=verify)

        # Move off the sample row so the drawing caret cannot mask a tile.
        run(1, motion=(0, -8))
        run(12)
        state = harness.snapshot()
        verify_quadrants('shared-canvas', 'rrgg', 'rrgg')
        for replay in ('first', 'restored'):
            if replay == 'restored':
                harness.restore(state)
            key('y')
            run(1, motion=(0, 8))
            run(2)
            run(3, drawing=True)
            run(2)
            run(1, motion=(0, -8))
            verify_quadrants(f'{replay}-edited', 'rrbg', 'rrgg')
            key('x')
            verify_quadrants(f'{replay}-undo', 'rrgg', 'rrgg')
        return {'canvas_tiles': columns * rows, 'edit_and_undo_replayed': True}
    key('b')

    def verify(rgb):
        for y in range(24, 88):
            expected = RGB['r' if y % 8 < 4 else 'g']
            for x in range(32, 128):
                offset = (y * WIDTH + x) * 3
                if rgb[offset:offset + 3] != expected:
                    raise ValueError(f'paint capacity: pixel ({x},{y}) has RGB '
                                     f'{tuple(rgb[offset:offset + 3])}, expected {tuple(expected)}')

    harness.exercise(output, boot_model, 'mixed-canvas', 8, verifier=verify)
    return {'mixed_tiles': 96, 'checked_pixels': 96 * 64}


def exercise_colliding_paint_tiles(harness, output, boot_model, run, key, columns, rows):
    cells = [(32 + x * 8, 24 + y * 8) for y in range(rows) for x in range(columns)]
    cursor = (32, cells[-1][1] + 4)

    def move(position):
        nonlocal cursor
        for axis in (0, 1):
            delta = position[axis] - cursor[axis]
            while delta:
                step = min(112, max(-112, delta))
                run(1, motion=(step, 0) if axis == 0 else (0, step))
                run(1)
                delta -= step
        cursor = position

    key('y')
    for column, (x, y) in enumerate(cells):
        # Two patterns with the same XOR of their packed color bytes.
        move((x, y + (column % 2) * 4))
        run(2, drawing=True)
        run(2)
    key('b')

    def verify(rgb):
        mismatches = []
        for column, (x, y) in enumerate(cells):
            for dy in range(8):
                left = 'g' if (dy // 4) == column % 2 else 'r'
                expected = RGB[left] * 4 + RGB['r'] * 4
                offset = ((y + dy) * WIDTH + x) * 3
                if rgb[offset:offset + 8 * 3] != expected:
                    mismatches.append((x, y))
                    break
        if mismatches:
            raise ValueError(f'{len(mismatches)} of {len(cells)} alternating tiles differ, first at {mismatches[0]}')

    harness.exercise(output, boot_model, 'alternating-mixed-tiles', 36, verifier=verify)
    return {'canvas_tiles': len(cells), 'distinct_patterns': 2}


def exercise_distinct_paint_tiles(harness, output, boot_model, run, key):
    # Each tile has a unique four-quadrant color word. Painting all tiles
    # of each color in one pass limits menu changes. Every move is made
    # with the pen up, and a separate press writes only the intended cell.
    colors = tuple(tuple(RGB[color]) for color in 'rgbycm')
    cells = [(32 + x * 8, 24 + y * 8) for y in range(14) for x in range(16)]
    patterns = [(index // 216, index // 36 % 6, index // 6 % 6, index % 6)
                for index in range(1, len(cells) + 1)]
    cursor = (32, 24)

    def move(position):
        nonlocal cursor
        for axis in (0, 1):
            delta = position[axis] - cursor[axis]
            while delta:
                step = min(112, max(-112, delta))
                run(1, motion=(step, 0) if axis == 0 else (0, step))
                run(1)
                delta -= step
        cursor = position

    def paint(position):
        move(position)
        run(2, drawing=True)
        run(2)

    for color in range(len(colors)):
        for (x, y), pattern in zip(cells, patterns):
            for quadrant, shade in enumerate(pattern):
                if shade == color:
                    paint((x + quadrant % 2 * 4, y + quadrant // 2 * 4))
        if color != len(colors) - 1:
            key('y')
    key('b')

    def observe(label):
        captured = {}

        def verify(rgb):
            for x, y in cells:
                pixels = []
                for dx, dy in ((1, 1), (5, 1), (1, 5), (5, 5)):
                    offset = ((y + dy) * WIDTH + x + dx) * 3
                    pixels.append(tuple(rgb[offset:offset + 3]))
                captured[x, y] = pixels

        harness.exercise(output, boot_model, label, 36, verifier=verify)
        return captured

    before = observe('distinct-canvas-at-capacity')
    expected = {cell: [colors[color] for color in pattern] for cell, pattern in zip(cells, patterns)}
    visible = [cell for cell in cells if before[cell] == expected[cell]]
    deferred = [cell for cell in cells if before[cell] != expected[cell]]
    if len(visible) != 208 or len(deferred) != 16:
        inconsistent = [(cell, expected[cell], before[cell]) for cell in deferred
                        if len(set(before[cell])) > 1]
        raise ValueError(f'expected 208 distinct colorful tiles and 16 deferred, got {len(visible)} and '
                         f'{len(deferred)} with {inconsistent[:3]} unexpected mixed patterns')
    # Overpaint the first slot in one color, releasing exactly one mixed
    # character. An unclaimed cell should publish its original colors.
    key('l', 'r')
    key('y')
    move(visible[0])
    key('r')
    key('a')
    run(120)
    key('b')
    after = observe('distinct-canvas-after-release')
    recovered = [cell for cell in deferred if after[cell] == expected[cell]]
    if len(recovered) != 1 or any(after[cell] != expected[cell] for cell in visible[1:]):
        raise ValueError(f'expected one waiting tile to recover without changing other tiles, got {recovered}')
    return {'distinct_tiles': len(cells), 'colorful_tiles_before': len(visible), 'recovered_tile': recovered[0]}


def exercise_mouse_stroke(harness, output, boot_model):
    observed = {}
    cells = tuple((x, y) for y in (16, 24, 28, 32) for x in range(0, WIDTH, 4))

    def observe(name, keys=(), frames=8, mouse=(0, 0, 0, 0)):
        def verify(rgb):
            observed[name] = {(x, y) for x, y in cells
                              if rgb[((y + 2) * WIDTH + x + 2) * 3:
                                     ((y + 2) * WIDTH + x + 2) * 3 + 3] == RGB['r']}
        harness.mouse = mouse
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify)
        harness.mouse = (0, 0, 0, 0)

    def key(name, *keys):
        observe(f'{name}-pressed', keys)
        observe(name)

    harness.exercise(output, boot_model, 'cold', 150)
    key('menu', 'l', 'r')
    key('border', 'down')
    key('paint', 'y')
    key('fine', 'r')
    key('overlay', 'start')
    harness.core.retro_set_controller_port_device(1, DEVICE_MOUSE)
    observe('start-stroke', mouse=(0, 0, 1, 0))
    observe('fast-diagonal', frames=1, mouse=(16, 8, 1, 0))
    observe('quiet-report', mouse=(0, 0, 1, 0))
    key('leave-drawing', 'b')
    diagonal = {(32, 24), (36, 24), (40, 28), (44, 28), (48, 32)}
    if observed['leave-drawing'] != diagonal:
        raise ValueError(f'one motion report did not draw the full diagonal: {observed["leave-drawing"]}')
    # The hidden cursor cannot leave phantom paint when it is restored.
    key('reopen-menu', 'l', 'r')
    key('reopen-paint', 'y')
    observe('reverse-erase', frames=1, mouse=(-16, -8, 0, 1))
    observe('quiet-erase', mouse=(0, 0, 0, 1))
    key('leave-after-erase', 'b')
    # The reverse traversal must visit the same intermediate coordinates.
    if observed['leave-after-erase']:
        raise ValueError(f'reverse stroke left painted cells: {observed["leave-after-erase"]}')
    key('open-long-stroke-menu', 'l', 'r')
    key('open-long-stroke-paint', 'y')
    observe('reposition', frames=1, mouse=(-32, -8, 0, 0))
    observe('reposition-settle')
    observe('hold-draw', mouse=(0, 0, 1, 0))
    observe('large-motion', frames=1, mouse=(127, 0, 1, 0))
    observe('fractional-carry', frames=1, mouse=(1, 0, 1, 0))
    observe('publish-long-stroke', mouse=(0, 0, 1, 0))
    key('leave-long-stroke', 'b')
    expected = {(x, 16) for x in range(0, 132, 4)}
    if observed['leave-long-stroke'] != expected:
        raise ValueError(f'long stroke lost or repeated cells: {observed["leave-long-stroke"] ^ expected}')
    key('clear-long-stroke-menu', 'l', 'r')
    key('clear-long-stroke-paint', 'y')
    key('clear-long-stroke', 'select')
    key('leave-blank', 'b')
    if observed['leave-blank']:
        raise ValueError('clear left a portion of the long stroke')
    key('recover-long-stroke-menu', 'l', 'r')
    key('recover-long-stroke-paint', 'y')
    observe('start-clear-undo', ('x',), frames=2)
    restore_point = harness.snapshot()
    observe('finish-clear-undo', frames=40)
    key('leave-recovered', 'b')
    harness.restore(restore_point)
    observe('replay-clear-undo', frames=40)
    key('leave-replayed-undo', 'b')
    for name in ('leave-recovered', 'leave-replayed-undo'):
        if observed[name] != expected:
            raise ValueError(f'{name}: clear Undo lost part of the drawing: {observed[name] ^ expected}')
    harness.core.retro_reset()
    harness.exercise(output, boot_model, 'reset', 150)
    return {'diagonal_cells': sorted(diagonal), 'remaining_after_erase': 0,
            'long_stroke_cells': len(expected), 'restored_after_clear': len(expected)}


def exercise_paint_eraser(harness, output, boot_model):
    observed = {}
    left = tuple((x, y) for y in range(24, 28) for x in range(32, 36))
    right = tuple((x + 4, y) for x, y in left)
    neighbor = tuple((x + 8, y) for x, y in left)

    def observe(name, keys=(), frames=8):
        def verify(rgb):
            def sample(points):
                return {tuple(rgb[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3])
                        for x, y in points}
            observed[name] = [sample(points) for points in (left, right, neighbor)]
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify)

    def key(name, *keys):
        observe(f'{name}-pressed', keys)
        observe(name)

    observe('cold', frames=150)
    key('menu', 'l', 'r')
    key('border', 'down')
    key('paint', 'y')
    key('red-left', 'a')
    key('next-cell', 'right')
    key('green', 'y')
    key('green-right', 'a')
    key('previous-cell', 'left')
    key('fine', 'r')
    key('eraser', 'l')
    key('mark-left', 'a')
    key('next-quadrant', 'right')
    key('move-off-mark', 'right')
    observe('animated', frames=16)
    key('cancel', 'x')
    observe('show-cancelled')
    key('mark-again-enable', 'l')
    key('back-to-left', 'left')
    key('back-to-mark', 'left')
    key('mark-again', 'a')
    key('next-quadrant-again', 'right')
    key('move-off-second-mark', 'right')
    snapshot = harness.snapshot()
    key('commit', 'select')
    key('close', 'b')
    harness.restore(snapshot)
    key('commit-replay', 'select')
    key('close-replay', 'b')
    key('recover-menu', 'l', 'r')
    key('recover-paint', 'y')
    key('recover-erasure', 'x')
    key('close-recovered', 'b')
    key('clear-menu', 'l', 'r')
    key('clear-paint', 'y')
    key('clear-canvas', 'select')
    key('clear-again', 'select')
    key('close-empty', 'b')
    key('recover-clear-menu', 'l', 'r')
    key('recover-clear-paint', 'y')
    key('recover-clear', 'x')
    key('close-recovered-clear', 'b')
    harness.core.retro_reset()
    observe('reset', frames=150)

    cold = observed['cold'][0]
    red, green = {(255, 0, 0)}, {(0, 255, 0)}
    for name in ('move-off-mark', 'animated', 'move-off-second-mark'):
        mark = observed[name][0]
        if len(mark) != 1 or mark in (cold, red, green):
            raise ValueError(f'{name}: missing eraser preview: {observed[name]}')
    if observed['move-off-mark'][0] == observed['animated'][0]:
        raise ValueError('eraser preview did not change color')
    if observed['show-cancelled'][:2] != [red, red]:
        raise ValueError(f'cancel changed the painting: {observed["show-cancelled"]}')
    for name in ('close', 'close-replay'):
        if observed[name] != [cold, red, green]:
            raise ValueError(f'{name}: wrong result after erasing: {observed[name]}')
    if observed['close-recovered'] != [red, red, green]:
        raise ValueError(f'Undo did not recover the erased quadrant: {observed["close-recovered"]}')
    if observed['close-empty'] != observed['cold']:
        raise ValueError('clear retained parts of the drawing')
    if observed['close-recovered-clear'] != [red, red, green]:
        raise ValueError(f'Undo did not recover the cleared canvas: {observed["close-recovered-clear"]}')
    if observed['reset'] != observed['cold']:
        raise ValueError('reset retained the eraser or drawing')
    return {name: [sorted(colors) for colors in samples] for name, samples in observed.items()}


def exercise_paint_wram(harness, output, boot_model):
    observed = {}
    offset = (TOP * WIDTH + LEFT + 32) * 3

    def observe(name, keys=(), frames=32):
        harness.exercise(output, boot_model, name, frames, pads=(keys,),
                         verifier=lambda rgb: observed.update({name: rgb[offset:offset + 3]}))

    observe('cold', frames=150)
    observe('upload', ('right',), 60)
    observe('release-upload')
    observe('verify-before-drawing', ('left',), 60)
    if observed['verify-before-drawing'] != RGB['r']:
        raise ValueError(f'initial uploaded WRAM code produced {list(observed["verify-before-drawing"])}')
    observe('release-first-execution')
    observe('restore-background', ('up',), 60)
    observe('release-background')
    observe('open-menu', ('l', 'r'))
    observe('select-border', ('down',))
    observe('open-drawing', ('y',))
    observe('select-pixel-pen', ('r', 'x'))
    observe('draw-one-pixel', ('a',))
    observe('release-pen')
    observe('clear-drawing', ('select',))
    observe('release-clear')
    observe('undo-clear', ('x',))
    observe('close-drawing', ('l', 'r'))
    observe('release-menu')
    observe('execute-uploaded-code', ('left',), 60)
    if observed['execute-uploaded-code'] != RGB['r']:
        raise ValueError('drawing clear erased cartridge-owned WRAM code')
    return {name: list(rgb) for name, rgb in observed.items()}


def border_tile_pattern(rgb):
    tile = [bytes(rgb[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3])
            for y in range(17, 25) for x in range(8)]
    colors = tuple(dict.fromkeys(tile))
    if len(colors) != 2:
        raise ValueError('expected two colors in the frame pattern')
    return tuple(colors.index(color) for color in tile)


def exercise_attraction(harness, output, boot_model, idle_frames=None):
    results = {}
    marks = {}
    audio_peaks = {}
    patterns = set()
    themes_to_sample = {f'theme-{index}' for index in range(1, 9)}

    def observe(name, keys=(), frames=18):
        def verify(rgb):
            # Compare side pixels outside both the editor and game viewport.
            results[name] = bytes(rgb[:32 * 3])
            if name in themes_to_sample:
                patterns.add(border_tile_pattern(rgb))
            lanes = []
            for y in (20, 204):
                colors = {}
                for x in range(WIDTH):
                    start = (y * WIDTH + x) * 3
                    colors.setdefault(bytes(rgb[start:start + 3]), []).append(x)
                accent = [pixels for pixels in colors.values() if 4 <= len(pixels) <= 8]
                lanes.append({x // 8 for pixels in accent for x in pixels})
            marks[name] = lanes
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify)

    def chord():
        for key in ('l', 'l', 'l', 'l', 'r'):
            harness.pressed = {(0, SNES_BUTTONS[key])}
            for _ in range(3):
                harness.core.retro_run()
            harness.pressed.clear()
            for _ in range(3):
                harness.core.retro_run()

    def observe_trigger(name):
        samples = array('h')
        harness.samples = samples
        try:
            chord()
            observe(name, frames=45)
        finally:
            harness.samples = None
        audio_peaks[name] = max(map(abs, samples))

    observe('cold', frames=150)
    observe('open-menu', ('l', 'r'))
    observe('border-row', ('down',))
    for theme in range(1, 9):
        observe(f'theme-{theme}', ('right',), frames=8)
        harness.pressed.clear()
        for _ in range(4):
            harness.core.retro_run()
    observe('plain-border', ('right',))
    observe('plain-border-release')
    observe('game-border', ('right',))
    observe('game-border-release')
    observe('return-theme-one', ('right',))
    observe('close-menu', ('l', 'r'))
    observe('theme-one-idle')
    if idle_frames is not None:
        # Skip rendering/copying to Python while the firmware counts full
        # emulated SNES frames. Resume the observer near the idle threshold.
        original_callback = harness.video_callback
        harness.core.retro_set_video_refresh(harness.discard_video_callback)
        try:
            for _ in range(idle_frames - 120):
                harness.core.retro_run()
        finally:
            harness.core.retro_set_video_refresh(original_callback)
        observe('before-idle-trigger', frames=16)
        # A core's frontend frame callback need not correspond 1:1 with
        # a firmware pad sample. Allow up to 3% schedule variance while
        # still distinguishing 21,000 PAL from 25,200 NTSC samples.
        for sample in range(1, 21):
            checkpoint = f'after-idle-trigger-{sample}'
            observe(checkpoint, frames=40)
            if results[checkpoint] != results['theme-1']:
                break
        base = results['theme-1']
        if results['before-idle-trigger'] != base or results[checkpoint] == base:
            raise ValueError(f'wrong idle trigger boundary for {idle_frames} frames')
        return list(results)
    observe_trigger('animated')
    observe('moved', frames=8)
    observe('interrupted', ('a',))
    observe('disable', ('select',))
    observe_trigger('remains-static')
    observe('enable', ('start',))
    observe_trigger('animated-again')
    harness.core.retro_reset()
    observe('reset', frames=150)
    themes = {results[f'theme-{theme}'] for theme in range(1, 9)}
    if len(themes) != 8 or results['cold'] in themes:
        raise ValueError('expected eight visibly distinct user border themes')
    if len(patterns) != 8:
        raise ValueError(f'expected eight independently patterned user borders, got {len(patterns)}')
    base = results['theme-1']
    if any(results[name] != base for name in ('theme-one-idle', 'interrupted', 'remains-static')):
        raise ValueError('idle theme, stop or ATRC_EN suppression failed')
    if results['animated'] == base or results['animated-again'] == base:
        raise ValueError('attraction mode failed to animate')
    for name in ('animated', 'moved', 'animated-again'):
        upper, lower = marks[name]
        if len(upper) != 1 or lower != {31 - x for x in upper}:
            raise ValueError(f'{name}: expected two counter-moving border marks, got {upper}, {lower}')
    if marks['animated'] == marks['moved']:
        raise ValueError('attraction marks did not move between captures')
    for name in ('theme-one-idle', 'interrupted', 'remains-static', 'reset'):
        if any(marks[name]):
            raise ValueError(f'{name}: attraction marks should be hidden')
    if (audio_peaks['remains-static'] >= 32
            or min(audio_peaks[name] for name in ('animated', 'animated-again')) < 128):
        raise ValueError(f'wrong attraction chime levels: {audio_peaks}')
    if results['cold'] != results['reset']:
        raise ValueError('reset did not restore game border selection')
    if results['plain-border'] != bytes(32 * 3) or results['game-border'] != results['cold']:
        raise ValueError('plain black border did not cycle back to the game border')
    return {'checkpoints': list(results), 'chime_pcm_peaks': audio_peaks}


def exercise_border_banks(harness, output, boot_model):
    observed = {}
    patterns = {}

    def observe(name, keys=(), frames=12):
        def verify(rgb):
            observed[name] = rgb[:32 * 3]
            if name in ('initial-theme', 'switched-theme', 'reset-theme'):
                patterns[name] = border_tile_pattern(rgb)
        harness.exercise(output, boot_model, name, frames, pads=(keys,), verifier=verify)

    def tap(name, *keys):
        observe(f'{name}-pressed', keys)
        observe(name)

    def select_from_game(name, *direction):
        tap(f'{name}-menu', 'l', 'r')
        tap(f'{name}-border', 'down')
        tap(name, *direction)
        tap(f'{name}-close', 'l', 'r')

    observe('cold', frames=150)
    select_from_game('initial-theme', 'right')
    tap('to-plain-menu', 'l', 'r')
    tap('to-game', 'left')
    tap('plain', 'left')
    tap('leave-plain-menu', 'l', 'r')
    for index, key in enumerate('llllr'):
        tap(f'border-chord-{index}', key)
    tap('switched-menu', 'l', 'r')
    tap('switch-game', 'right')
    tap('switched-theme', 'right')
    tap('switched-close', 'l', 'r')
    harness.core.retro_reset()
    observe('reset', frames=150)
    select_from_game('reset-theme', 'right')
    if observed['plain'] != bytes(32 * 3) or observed['cold'] != observed['reset']:
        raise ValueError('plain border or reset did not preserve the game viewport configuration')
    changed = observed['initial-theme'] != observed['switched-theme']
    if changed != (boot_model == 2) or observed['reset-theme'] != observed['initial-theme']:
        raise ValueError('incorrect board-specific border bank selection')
    pattern_changed = patterns['initial-theme'] != patterns['switched-theme']
    if pattern_changed != changed or patterns['reset-theme'] != patterns['initial-theme']:
        raise ValueError('incorrect board-specific border pattern selection')
    return {'changed_theme_bank': changed,
            'changed_tile_pattern': pattern_changed,
            'initial': observed['initial-theme'][:6].hex(),
            'switched': observed['switched-theme'][:6].hex()}


def exercise_default_border(harness, output, boot_model):
    borders = {}
    peaks = {}

    def observe(label, frames=12, keys=()):
        def verify(rgb):
            verify_viewport_shades(rgb, expected_frame(boot_model, command_fixture=True), label)
            # The viewport starts at line 40. Compare only the top frame.
            borders[label] = bytes(rgb[:TOP * WIDTH * 3])
        harness.exercise(output, boot_model, label, frames, pads=(keys,), verifier=verify)

    def chord(label, keys):
        harness.samples = array('h')
        try:
            for key in keys:
                harness.pressed = {(0, SNES_BUTTONS[key])}
                for _ in range(4):
                    harness.core.retro_run()
                harness.pressed.clear()
                for _ in range(4):
                    harness.core.retro_run()
            observe(label)
            peaks[label] = max(map(abs, harness.samples), default=0)
        finally:
            harness.samples = None

    observe('cold', frames=150)
    chord('short-chord', 'lllr')
    if borders['short-chord'] != borders['cold'] or peaks['short-chord'] >= 32:
        raise ValueError('incomplete shortcut changed the default border')
    chord('first-color', 'llllr')
    observe('first-color-settled', frames=100)
    if (borders['first-color'] != borders['cold']) != (boot_model == 2):
        raise ValueError('default border shortcut did not select the board-specific color')
    if borders['first-color-settled'] != borders['first-color']:
        raise ValueError('default border color did not stay selected')
    observe('disable-attraction', keys=('select',))
    observe('disable-released')
    chord('disabled-chord', 'llllr')
    if borders['disabled-chord'] != borders['first-color'] or peaks['disabled-chord'] >= 32:
        raise ValueError('ATRC_EN did not suppress the default border shortcut')
    observe('enable-attraction', keys=('start',))
    observe('enable-released')
    color_steps = ('first-color', 'second-color', 'third-color', 'fourth-color',
                   'fifth-color', 'sixth-color')
    for label in color_steps[1:]:
        chord(label, 'llllr')
    colors = {borders[label] for label in color_steps}
    if len(colors | {borders['cold']}) != (7 if boot_model == 2 else 1):
        raise ValueError('default border did not expose seven distinct color choices')
    chord('wrap-color', 'llllr')
    if borders['wrap-color'] != borders['cold']:
        raise ValueError('default border color did not wrap to the cold choice')
    cues = [peaks[label] for label in color_steps]
    if (boot_model == 2 and min(cues) < 128) or (boot_model == 1 and max(cues) >= 32):
        raise ValueError(f'wrong default border cue levels: {peaks}')
    harness.core.retro_reset()
    observe('reset', frames=150)
    if borders['reset'] != borders['cold']:
        raise ValueError('reset did not restore the cold default border')
    return {'distinct_color_choices': len(colors | {borders['cold']}), 'cue_peaks': peaks}


def exercise_audio(harness, output, boot_model, witness):
    results = {}
    info = SystemAvInfo()
    harness.core.retro_get_system_av_info(C.byref(info))
    sample_rate = round(info.sample_rate)
    if sample_rate <= 0:
        raise ValueError(f'core reported an invalid PCM rate {info.sample_rate}')

    def capture(name, button=None, frames=90):
        harness.samples = array('h')
        harness.exercise(output, boot_model, name, frames, button, witness=witness)
        samples, harness.samples = harness.samples, None
        if len(samples) < 40000 or len(samples) % 2:
            raise ValueError(f'{name}: unexpected PCM sample count {len(samples)}')
        channel = samples[-sample_rate::2]
        result = {
            'sample_rate': sample_rate,
            'sample_frames': len(samples) // 2,
            'peak': max(map(abs, channel)),
            'rising_crossings': sum(a <= 0 < b for a, b in zip(channel, channel[1:])),
            'first_half_peak': max(map(abs, samples[:len(samples)//2])),
        }
        results[name] = result
        if sys.byteorder == 'big':
            samples.byteswap()
        with wave.open(str(output / f'{name}.wav'), 'wb') as wav:
            wav.setparams((2, 2, sample_rate, 0, 'NONE', 'not compressed'))
            wav.writeframes(samples.tobytes())
        return result

    def silent(name, **options):
        peak = capture(name, **options)['peak']
        if peak > 128:
            raise ValueError(f'{name}: expected silence, peak={peak}')

    def audible(name, **options):
        result = capture(name, **options)
        if result['peak'] < 512:
            raise ValueError(f'{name}: expected audible PCM, got {result}')
        return result['rising_crossings']

    if witness == 'sound-transfers':
        silent('cold', frames=150)
        default = audible('resident-score', button='right', frames=180)
        low = audible('first-upload', button='left', frames=180)
        retained = audible('invalid-upload', button='up', frames=180)
        high = audible('second-upload', button='down', frames=180)
        if abs(low - retained) > 4 or high < low * 4 or default < low * 1.1:
            raise ValueError(f'unexpected score pitches: resident={default}, first={low}, '
                             f'invalid={retained}, second={high}')
        silent('stop-score', button='a')
        restored = audible('restore-score', button='b', frames=180)
        if restored > low * 2.5:
            raise ValueError(f'resident score recovery failed: first={low}, restored={restored}')
        harness.core.retro_reset()
        silent('reset', frames=150)
        audible('after-reset', button='right', frames=180)
        return results

    silent('cold', frames=150)
    low = audible('effect-b-low', button='right')
    high = audible('effect-b-high', button='left')
    if high < 2 * low or low < 8:
        raise ValueError(f'pitch did not increase: low={low}, high={high}')
    audible('score', button='up')
    silent('stop', button='down')
    effect = capture('effect-a-decay', button='a')
    if effect['first_half_peak'] < 512 or effect['peak'] > 128:
        raise ValueError(f'effect A failed to decay: {effect}')
    audible('effect-b-restart', button='b')
    # Measure a full settled second after the observed 1.12-second ramp.
    silent('mute', button='select', frames=150)
    audible('unmute', button='start', frames=150)
    harness.core.retro_reset()
    silent('reset', frames=150)
    audible('after-reset', button='right')
    return results


def observe_sound(harness, button, frames):
    pcm = array('h')
    harness.samples = pcm
    harness.pressed = {(0, BUTTONS[button])} if button else set()
    try:
        for _ in range(frames):
            harness.core.retro_run()
    finally:
        harness.samples = None
    if not pcm or len(pcm) % 2:
        raise ValueError('missing stereo PCM')
    return pcm


def exercise_resident_music(harness, output, boot_model):
    results = {}

    def observe(button, frames):
        pcm = observe_sound(harness, button, frames)
        channel = pcm[::2]
        # Halfway through each of the first two 256-ms notes, well away
        # from key-on and playback transients.
        pitch = []
        for start in (5000, 17288):
            note = channel[start:start + 4096]
            pitch.append(sum(a <= 0 < b for a, b in zip(note, note[1:])))
        return {'peak': max(map(abs, channel[-12000:])), 'pitch': pitch}

    harness.exercise(output, boot_model, 'cold', 150, witness='audio')
    for number in range(1, 16):
        if number > 1:
            stopped = observe('down', 20)
            if stopped['peak'] > 128:
                raise ValueError(f'previous resident track did not stop: {stopped}')
        results[f'{number:02X}'] = observe('right', 42)
    results['continue'] = observe('up', 30)
    results['invalid'] = observe('a', 30)
    # Allow the measured 1.12-second master ramp to finish before
    # the final 12,000 samples used for the settled peak.
    results['mute'] = observe('b', 100)
    results['unmute'] = observe('select', 100)
    results['stop'] = observe('down', 60)
    results['restart'] = observe('left', 42)
    results['effect'] = observe('start', 42)
    harness.core.retro_reset()
    results['reset'] = observe(None, 150)
    return results


def verify_resident_music(results):
    selected = [results[f'{number:02X}'] for number in range(1, 16)]
    if any(entry['peak'] < 256 for entry in selected):
        raise ValueError(f'resident track selection was silent: {results}')
    if len({tuple(entry['pitch']) for entry in selected}) != 15:
        raise ValueError(f'resident selections did not play distinct phrases: {results}')
    if any(results[key]['peak'] < 256 for key in ('continue', 'invalid', 'unmute', 'restart', 'effect')):
        raise ValueError(f'resident track stopped unexpectedly: {results}')
    if any(results[key]['peak'] > 128 for key in ('mute', 'stop', 'reset')):
        raise ValueError(f'expected muted or stopped resident playback: {results}')
    if results['effect']['peak'] <= results['restart']['peak']:
        raise ValueError(f'concurrent effect was inaudible: {results}')
    if any(abs(a - b) > 4 for a, b in zip(results['0F']['pitch'], results['restart']['pitch'])):
        raise ValueError(f'resident selection did not restart from the same phrase: {results}')


def exercise_all_effects(harness, output, boot_model):
    results = {}

    def silent(button, frames=30):
        peak = max(map(abs, observe_sound(harness, button, frames)[-8000:]))
        if peak > 128:
            raise ValueError(f'{button}: expected silence, peak={peak}')

    def effect(button, label, decays):
        pcm = observe_sound(harness, button, 85 if decays else 30)
        peak = max(map(abs, pcm))
        tail_peak = max(map(abs, pcm[-8000:]))
        if peak < 256 or (tail_peak > 128 if decays else tail_peak < 256):
            raise ValueError(f'{label}: unexpected sound envelope {peak}/{tail_peak}')
        results[label] = {'peak': peak, 'tail_peak': tail_peak,
                          'sha256': hashlib.sha256(pcm.tobytes()).hexdigest()}
        observe_sound(harness, None, 4)

    harness.exercise(output, boot_model, 'cold', 150, witness='all-effects')
    for channel, button, last in (('A', 'right', 0x30), ('B', 'left', 0x19)):
        harness.core.retro_reset()
        silent(None, 150)
        for number in range(1, last + 1):
            effect(button, f'{channel}{number:02X}', channel == 'A')

    silent('up')
    silent('a')
    silent('b')
    effect('start', 'A30-B19', False)
    effect('down', 'retrigger', False)
    silent('up')
    return results


def exercise_replay(harness, output, boot_model):
    harness.exercise(output, boot_model, 'cold', 200, witness='audio')
    harness.exercise(output, boot_model, 'start-tone', 32, 'right', witness='audio')
    state = harness.snapshot()

    def sample_interval(label):
        pcm = array('h')
        pictures = []
        harness.samples = pcm
        try:
            for name, button in (('held', 'right'), ('released', None), ('pitch', 'left'),
                                 ('released-again', None), ('stop', 'down')):
                harness.exercise(output, boot_model, f'{label}-{name}', 25,
                                 button, witness='audio', verifier=lambda rgb: pictures.append(bytes(rgb)))
        finally:
            harness.samples = None
        if len(pcm) < 40000 or max(map(abs, pcm[:10000])) < 512 or max(map(abs, pcm[-10000:])) > 128:
            raise ValueError(f'{label}: replay missed the sustained tone or subsequent stop')
        return pictures, pcm

    original = sample_interval('original')
    harness.restore(state)
    restored = sample_interval('restored')
    if original[0] != restored[0]:
        raise ValueError('framebuffer diverged after restoring portable SGB state')
    first_audio, restored_audio = original[1], restored[1]
    with (output / 'replay-original.pcm').open('wb') as stream:
        first_audio.tofile(stream)
    with (output / 'replay-restored.pcm').open('wb') as stream:
        restored_audio.tofile(stream)
    first_difference = next((index for index, pair in enumerate(zip(first_audio, restored_audio))
                             if pair[0] != pair[1]), None)
    if first_difference is None and len(first_audio) != len(restored_audio):
        first_difference = min(len(first_audio), len(restored_audio))
    return {'state_size': len(state), 'framebuffer_checkpoints': len(original[0]),
            'stereo_frames': [len(pcm) // 2 for pcm in (first_audio, restored_audio)],
            'active_peak': [max(map(abs, pcm[:10000])) for pcm in (first_audio, restored_audio)],
            'pcm_first_differing_sample': first_difference, 'pcm_byte_exact': first_audio == restored_audio}


def uploaded_music_boot_pcm(harness, output, firmware, cartridge):
    # Keep the cartridge header the boot ROM sees. On handoff this control
    # stays in a tight loop, so its audible output comes only from startup.
    idle = bytearray(cartridge.read_bytes())
    entry = int.from_bytes(idle[0x101:0x103], 'little')
    if idle[0x100] != 0xC3 or idle[0x103] or entry not in (0x150, 0x3FC0):
        raise ValueError('unsupported upload witness entry point')
    idle[entry:entry + 2] = bytes.fromhex('18fe')  # JR to itself.
    control = output / 'boot-control.gb'
    if len(idle) == 32768:
        control.write_bytes(checksums(idle))
    else:
        # The idle control only changes code, so keep its header and mapper.
        idle[0x14E:0x150] = b'\0\0'
        idle[0x14E:0x150] = (sum(idle) & 0xFFFF).to_bytes(2, 'big')
        control.write_bytes(idle)
    samples = array('h')
    harness.load(firmware, control)
    harness.samples = samples
    try:
        for _ in range(120):
            harness.core.retro_run()
    finally:
        harness.samples = None
        harness.core.retro_unload_game()
    if len(samples) < 80000 or max(map(abs, samples[-24000:])) >= 32:
        raise ValueError('upload witness startup control did not reach silence')
    with (output / 'boot-control.pcm').open('wb') as stream:
        samples.tofile(stream)
    return samples


def verify_echo_restart_pcm(intervals):
    passages = []
    for frame, peak in intervals:
        if peak < 32:
            continue
        if passages and frame - passages[-1]['last'] < 8192:
            passages[-1]['last'] = frame
            passages[-1]['peak'] = max(passages[-1]['peak'], peak)
        else:
            passages.append({'first': frame, 'last': frame, 'peak': peak})
    if len(passages) != 2 or any(passage['last'] - passage['first'] < 8192 for passage in passages):
        raise ValueError(f'echo restart must produce two sustained audible passages, observed {passages}')
    peaks = [passage['peak'] for passage in passages]
    if max(peaks) > 2 * min(peaks):
        raise ValueError(f'replaying the same score produced inconsistent peak levels: {peaks}')
    return passages


def verify_rapid_fallback_pcm(intervals, variant):
    # This cartridge's replay can begin before the first echo tail has
    # reached silence. Check its active span and peak here. The GBB and
    # Mesen traces check each note and the packed sample data independently.
    active = [(frame, peak) for frame, peak in intervals if peak >= 32]
    span = active[-1][0] - active[0][0]
    peak = max(level for _, level in active)
    # Each eight fewer guest fields moves replay about 6,400 output
    # samples earlier at 48 kHz. Preserve each prior control's bound.
    minimum_span = {'echo-preload-fallback-56': 29000,
                    'echo-preload-fallback-48': 23000,
                    'echo-preload-near-capacity-40': 16600,
                    'echo-preload-full-capacity-40': 16600}.get(variant, 36000)
    if not minimum_span <= span <= 80000 or not 128 <= peak < 512:
        raise ValueError(f'wrong rapid fallback PCM span or peak: {span}, {peak}')
    return {'span': span, 'peak': peak}


def exercise_uploaded_music(harness, output, boot_model, variant, boot_pcm):
    samples = array('h')
    harness.samples = samples
    try:
        # A cold run includes the cartridge's automatic sequence of screen
        # transfers and SOUND requests. The cartridge APU remains silent.
        frames = {'fade': 500, 'repeat-loop': 400, 'asset-stream-capacity-full': 500,
                  'asset-stream-capacity-full-rapid': 500,
                  # Nine screen uploads and the guest's wait for the SPC move.
                  'asset-stream-sparse-retained-large': 560,
                  # The 48-field upload control reaches its last note after
                  # field 340 in NTSC. Keep the same trailing-silence check.
                  'asset-stream-sparse-retained-bridges-32-third-control': 380,
                  # The 48-field three- and four-screen controls must
                  # include the complete score and trailing silence.
                  'asset-stream-sparse-retained-bridges-32-queue-three-full-control': 420,
                  'asset-stream-sparse-retained-bridges-32-queue-four-full-control': 470,
                  # Five transfers at 48-field spacing plus score playback.
                  'asset-stream-sparse-retained-bridges-32-queue-five-full-control': 520,
                  'asset-stream-sparse-retained-bridges-32-queue-five-full-overlap-control': 520,
                  'asset-stream-sparse-retained-bridges-32-queue-eight-full-control': 720,
                  # The rapid overlap can still be moving the last high
                  # sample ranges when the guest requests playback.
                  'asset-stream-sparse-retained-bridges-32-queue-eight-full-overlap': 590,
                  'asset-stream-sparse-retained-bridges-32-queue-eight-full-overlap-control': 720,
                  **dict.fromkeys(FAST_SAMPLE_STREAM_CASES, 500),
                  **dict.fromkeys(APPENDED_SAMPLE_CASES, 550),
                  'echo-preload-replay': 600, 'echo-preload-fallback': 600,
                  **dict.fromkeys(RAPID_FALLBACK_ECHO_CASES, 600),
                  'notes-255': 550, 'notes-256': 550, 'notes-page-tie': 550,
                  'patterns-255': 600, 'patterns-256-limit': 600,
                  'patterns-384': 750, 'patterns-512': 950, 'patterns-320-counted': 750,
                  WIDE_SEQUENTIAL_COUNTED_CASE: 750,
                  WIDE_HISTORY_RESET_CASE: 650,
                  **dict.fromkeys((WIDE_COUNTED_THEN_LOOP_CASE, WIDE_COUNTED_THEN_CROSS_LOOP_CASE,
                                   WIDE_COUNTED_THEN_OFFSET_LOOP_CASE), 1100),
                  **dict.fromkeys((WIDE_CROSS_COUNTED_CASE, WIDE_CROSS_FOUR_CASE, WIDE_CROSS_OFFSET_CASE,
                                   WIDE_CROSS_THREE_CASE, WIDE_CROSS_TWO_CASE), 900),
                  WIDE_CROSS_FULL_CASE: 1100, WIDE_CROSS_COMPACT_CASE: 1200, WIDE_CROSS_READ_BUDGET_CASE: 1200,
                  WIDE_CROSS_EXTENDED_CASE: 1200, WIDE_CROSS_FULL_PLANE_CASE: 1200,
                  WIDE_CROSS_VERBOSE_CASE: 1200,
                  # Include enough fields to cross the oldest predecessor
                  # twice, at the shorter field duration of the NTSC build.
                  **{case: 400 + count * 8 for case, count in WIDE_CROSS_LARGE_COUNTS.items()},
                  WIDE_CROSS_LARGE_INVALID_CASE: 680,
                  **dict.fromkeys(PHRASE_EMPTY_STOP_CASES, 1100),
                  **dict.fromkeys(REPEAT_WIDTH_CASES, 900),
                  **dict.fromkeys(EMPTY_CHANNEL_CASES, 680),
                  'notes-page-loop': 750, 'notes-call-loop': 1100, **dict.fromkeys(PHRASE_LOOP_CASES, 750),
                  **dict.fromkeys(WIDE_PHRASE_LOOP_CASES, 1100),
                  'notes-1024': 1400, 'notes-1025': 1400,
                  **dict.fromkeys(FAST_LONG_SCORE_CASES, 550),
                  **dict.fromkeys(MAX_COUNT_SCORE_CASES, 1000),
                  # At tempo 128, 4095 events take about 16.4 seconds.
                  'notes-4095-tie': 1350, 'notes-7800': 1900, 'notes-8200-read-limit': 2000,
                  'notes-16400-read-limit': 3700, 'notes-16656-read-limit': 3800}.get(
                      variant, 430 if variant.startswith('patterns-') else 340)
        if boot_model == 1 and variant in SETTLED_GAIN_WITNESSES:
            frames += SETTLED_GAIN_FIELDS
        harness.exercise(output, boot_model, 'cold', frames,
                         verifier=lambda _: None)
    finally:
        harness.samples = None
    if len(samples) < 200000:
        raise ValueError(f'{variant}: insufficient PCM')
    # Match the startup chime against the idle control. Frontend buffering
    # can start each recording at a different sample within the silent lead.
    # Keep the original assertion floor when the measured chime ends earlier.
    def active_edge(pcm, reverse=False):
        indexes = range(len(pcm) - 1, -1, -1) if reverse else range(len(pcm))
        return next((index // 2 for index in indexes if abs(pcm[index]) >= 32), None)

    start = active_edge(boot_pcm)
    first_score_sample = 32000
    if start is not None:
        end = active_edge(boot_pcm, reverse=True) + 1
        matching = active_edge(samples)
        if matching is None or boot_pcm[start*2:end*2] != samples[matching*2:(matching + end - start)*2]:
            raise ValueError('upload witness startup chime differs from its idle control')
        first_score_sample = max(first_score_sample, matching + end - start)
    intervals = [(index // 2, max(map(abs, samples[index:index + 2048])))
                 for index in range(first_score_sample * 2, len(samples), 2048)]
    active = [index for index, peak in intervals if peak >= 32]
    with (output / 'uploaded-music.pcm').open('wb') as stream:
        samples.tofile(stream)
    if variant in ('invalid', 'multi-invalid', 'poly-invalid', 'call-recursive-invalid',
                   'long-form-invalid', *LONG_SCORE_REJECTIONS, 'repeat-invalid',
                   'branch-target-invalid', 'branch-odd-invalid', 'branch-command-loop-invalid',
                   'loop-offset-empty-invalid',
                   'asset-redirect-invalid', 'asset-pair-invalid', 'asset-packed-invalid', 'pitch-slide-invalid',
                   'asset-extended-invalid', 'asset-relocated-invalid', 'asset-streamed-invalid',
                   'asset-stream-gap-invalid', 'asset-stream-rapid-invalid',
                   'asset-stream-sparse-missing-invalid',
                   'asset-stream-sparse-separate-overlap-invalid',
                   'score-upper-bank-invalid',
                   'score-rapid-bank-invalid', 'score-six-frame-bank-invalid', 'score-word-page-invalid',
                   'score-word-wrap-invalid',
                   'percussion-invalid', 'resident-instruments-pitched-3f',
                   'resident-instruments-percussion-3f', 'pitch-slide-paired-invalid',
                   'brr-split-loop-gap-invalid', 'brr-split-loop-short-invalid', 'brr-loop-tail-invalid'):
        if active:
            raise ValueError('invalid score played an audible prefix')
    elif variant == 'brr-loop-tail-once':
        # A non-looping tail is an impulse, so measure each attack at PCM
        # sample resolution and check that it ends between the three notes.
        bursts = []
        for index in range(first_score_sample, len(samples) // 2):
            peak = max(abs(samples[2 * index]), abs(samples[2 * index + 1]))
            if peak < 32:
                continue
            if not bursts or index - bursts[-1][1] > 128:
                bursts.append([index, index])
            else:
                bursts[-1][1] = index
        if (len(bursts) != 3 or any(end - start >= 1800 for start, end in bursts)
                or any(not 3000 <= second[0] - first[0] <= 6000
                       for first, second in zip(bursts, bursts[1:]))):
            raise ValueError(f'{variant}: expected three separated short BRR tails, observed {bursts}')
    elif not active or active[-1] - active[0] < 1024:
        raise ValueError(f'{variant}: the uploaded score was not audible')
    waveform_ratios = None
    if variant == WIDE_HISTORY_RESET_CASE:
        # The fast seed score completes within this span. The second
        # selection starts after 384 guest fields, so no subsequent
        # passage should be audible anywhere in the capture.
        if not 88_000 <= active[-1] - active[0] <= 110_000:
            raise ValueError(f'{variant}: expected only the first score, observed audible span '
                             f'{active[-1] - active[0]} frames')
    if variant in EMPTY_CHANNEL_CASES:
        passages = 1 + sum(after - before > 49_152 for before, after in zip(active, active[1:]))
        expected = 1 if variant.startswith('empty-channels-head') or variant.endswith('-reachable') else 2
        if passages != expected:
            raise ValueError(f'{variant}: expected {expected} playback passages, observed {passages}')
    if variant in APPENDED_SAMPLE_CASES:
        passages = 1 + sum(after - before > 8192 for before, after in zip(active, active[1:]))
        expected = 1 if variant == 'sample-append-before-play' else 2
        if passages != expected:
            raise ValueError(f'{variant}: expected {expected} sustained PCM passages, observed {passages}')
    if variant in ACTIVE_CATALOG_ORDERS or variant in BOUND_CATALOG_UPDATES or variant in BOUND_SAMPLE_UPDATES:
        passages = [[active[0]]]
        for sample in active[1:]:
            if sample - passages[-1][-1] > 8192:
                passages.append([])
            passages[-1].append(sample)
        if variant in ACTIVE_CATALOG_ORDERS:
            if len(passages) != 2 or len(passages[1]) <= len(passages[0]):
                raise ValueError(f'{variant}: expected both resident and uploaded PCM passages, got {passages}')
        elif variant == 'catalog-update-directory-invalid':
            if len(passages) != 1:
                raise ValueError(f'{variant}: invalid sample pointer played a second passage')
        else:
            if len(passages) != 2 or min(map(len, passages)) < 3:
                raise ValueError(f'{variant}: expected two sustained PCM passages, got {passages}')
            waveform_ratios = []
            for passage in passages:
                start = passage[1]
                window = samples[2 * start:2 * (start + 1024):2]
                # Normalize out volume. The second authored BRR waveform
                # has more short-period variation at the same note pitch.
                energy = sum(level * level for level in window)
                waveform_ratios.append(sum((a - b) ** 2 for a, b in zip(window, window[1:])) / energy)
            if waveform_ratios[1] < 3 * waveform_ratios[0]:
                raise ValueError(f'{variant}: the second note retained the old waveform: {waveform_ratios}')
    if (variant in FAST_LONG_SCORE_CASES or variant == 'notes-16400-read-limit') and variant not in LONG_SCORE_REJECTIONS:
        notes = LONG_SCORE_CASES[variant][1]
        # Compare against the 192-tempo reference duration scaled by the
        # fixture's tempo. The dense-tie score runs for two pulses per event.
        tempo = LONG_SCORE_TEMPOS.get(variant, 192)
        if not (155000 * notes * 192 // (1280 * tempo)
                <= active[-1] - active[0] <= 172000 * notes * 192 // (1280 * tempo)):
            raise ValueError(f'{variant}: PCM does not span the complete long score')
    repeat_notes = {'patterns-320-counted': 5, WIDE_SEQUENTIAL_COUNTED_CASE: 7}
    if variant in ('patterns-81', 'patterns-112', 'patterns-128', 'patterns-129-limit',
                   'patterns-255', 'patterns-256-limit', 'patterns-384', 'patterns-512', *repeat_notes):
        # A pattern in this cartridge plays one three-tick note.
        patterns = LONG_SCORE_CASES[variant][0] + repeat_notes.get(variant, 0)
        if not 735 * patterns <= active[-1] - active[0] <= 790 * patterns:
            raise ValueError(f'{variant}: PCM does not span the complete phrase list')
    if variant == 'effects' and (not active or active[-1] - active[0] < 14000):
        raise ValueError('sustained effect did not outlive the music stop')
    if variant == 'calls' and active[-1] - active[0] < 21000:
        raise ValueError('finite calls did not produce the repeated body and continuation')
    if variant in ZERO_CALL_CASES:
        # A returning call would play two further 16-tick notes. The tied
        # variant holds its first note for two durations before the second.
        span = active[-1] - active[0]
        low, high = (10_240, 14_336) if variant == 'call-zero-tie' else (6_144, 9_216)
        if not low <= span <= high:
            raise ValueError(f'{variant}: expected only the callee and its held notes, got {span} PCM frames')
    loop_span = {'repeat-loop': 120000, 'loop-offset': 66000, 'loop-offset-tie': 66000,
                 'repeat-shared-11': 66000, 'repeat-shared-12': 66000, 'repeat-shared-21': 66000,
                 'patterns-255-late-loop': 220000,
                 **dict.fromkeys((WIDE_COUNTED_THEN_LOOP_CASE, WIDE_COUNTED_THEN_CROSS_LOOP_CASE,
                                  WIDE_COUNTED_THEN_OFFSET_LOOP_CASE), 405000),
                 **dict.fromkeys(WIDE_PHRASE_LOOP_CASES, 335000)}
    loop_span.update((case, 39000) for case in PATTERN_LEADING_CASES if '-loop-' in case)
    if variant in loop_span and active[-1] - active[0] < loop_span[variant]:
        raise ValueError('persistent phrase stopped before the explicit stop request')
    running_loop = variant in ('notes-call-loop', WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_COUNTED_CASE,
                               WIDE_CROSS_EXTENDED_CASE, WIDE_CROSS_FOUR_CASE, WIDE_CROSS_FULL_CASE,
                               WIDE_CROSS_FULL_PLANE_CASE, WIDE_CROSS_OFFSET_CASE, WIDE_CROSS_READ_BUDGET_CASE,
                               WIDE_CROSS_THREE_CASE, WIDE_CROSS_TWO_CASE, WIDE_CROSS_VERBOSE_CASE,
                               *WIDE_CROSS_LARGE_COUNTS) or variant.startswith('repeat-width-loop-')
    if running_loop and active[-1] < len(samples) // 2 - 4096:
        raise ValueError(f'{variant}: the loop did not remain audible')
    if variant in ('tie', 'tie-rest'):
        # Near the middle of the first note and its successor. At the
        # core's 48 kHz rate these samples precede the second key-on.
        center = active[0] + 4400
        sustained = max(map(abs, samples[center*2:(center+512)*2]))
        if (sustained >= 32) != (variant == 'tie'):
            raise ValueError(f'{variant}: wrong PCM during the first gate, peak {sustained}')
    if variant == 'fade':
        regions = [active[0]]
        for before, after in zip(active, active[1:]):
            if after - before > 4096:
                regions.append(after)
        if len(regions) != 2 or not 120000 <= regions[1] - regions[0] <= 210000:
            raise ValueError(f'expected audible fade, muted interval and resumption: {regions}')
    if variant == 'directory':
        regions = [active[0]] + [after for before, after in zip(active, active[1:])
                                 if after - before > 4096]
        if len(regions) != 3:
            raise ValueError(f'expected three accepted directory selections: {regions}')
    terminal_span = None
    if variant in PATTERN_FINAL_CASES:
        # This fixture has two 16-tick notes before the terminal event.
        # Exclude the chime and check the score's extension separately from
        # its eventual instrument decay.
        score = [frame for frame in active if frame >= 60000]
        if not score:
            raise ValueError('terminal fixture did not play its opening score')
        terminal_span = score[-1] - score[0]
        if (terminal_span >= 20000) != (variant == 'final-note'):
            raise ValueError(f'wrong terminal PCM duration: {terminal_span} frames')
    # Fixtures with no stop request have their trailing playback checked above.
    if not running_loop and max(map(abs, samples[-24000:])) >= 32:
        raise ValueError(f'{variant}: the score did not stop or complete')
    report = {'variant': variant, 'stereo_frames': len(samples) // 2,
              'first_score_sample': first_score_sample,
              'peak': max(map(abs, samples)), 'terminal_span': terminal_span,
              'active_loud_frames': [active[0], active[-1]] if active else []}
    if variant == 'brr-loop-tail-once':
        report['one_shot_bursts'] = bursts
    if variant in RAPID_FALLBACK_ECHO_CASES:
        report['rapid_fallback_pcm'] = verify_rapid_fallback_pcm(intervals, variant)
    elif variant == 'echo-delay-zero' and active[-1] - active[0] < 16_384:
        raise ValueError(f'{variant}: the score ended before the complete third chord')
    elif variant == 'echo-restart' or variant in ECHO_PRELOAD_CASES:
        report['passages'] = verify_echo_restart_pcm(intervals)
        if variant in ECHO_PRELOAD_CASES and any(not 128 <= passage['peak'] < 512
                                                 for passage in report['passages']):
            raise ValueError(f'{variant}: preloaded echo peak outside bounds: {report["passages"]}')
    if waveform_ratios is not None:
        report['waveform_difference_energy_ratios'] = waveform_ratios
    return report


def witness_cartridge(witness, model=None):
    if (model == 'sgb1' and witness.startswith('uploaded-music-')
            and witness.removeprefix('uploaded-music-') in SETTLED_GAIN_WITNESSES):
        return f'{witness}-settled-gain.gb'
    if witness == 'uploaded-music-split-assets':
        return 'uploaded-music.gb'
    if witness.startswith(('header-', 'uploaded-music-')):
        return f'{witness}.gb'
    rom_witness = {'startup': 'viewport', 'menu': 'viewport', 'menu-port2': 'multiplayer',
                   'palette-presets': 'viewport',
                   'credits': 'viewport', 'border-banks': 'viewport', 'default-border': 'attraction',
                   'palette-editor': 'viewport', 'palette-code': 'viewport', 'palette-code-decimal': 'viewport',
                   'palette-code-indices': 'viewport', 'palette-code-standard': 'viewport',
                   'palette-chart': 'viewport', 'replay': 'audio',
                   'palette-still': 'lcd', 'mouse': 'viewport', 'mouse-decimal': 'viewport',
                   'paint': 'viewport',
                   'paint-brush': 'viewport', 'paint-detail': 'viewport', 'paint-pixel': 'viewport',
                   'paint-capacity': 'viewport',
                   'paint-recovery': 'viewport', 'paint-sharing': 'viewport',
                   'paint-collisions': 'viewport', 'mouse-stroke': 'viewport',
                   'paint-eraser': 'viewport', 'paint-wram': 'wram',
                   'attraction-idle': 'attraction'}.get(witness, witness)
    return WITNESS_ROMS[rom_witness]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh directory for captures and the report')
    add_witness_options(parser, libretro=True)
    args = parser.parse_args()
    suite, output = args.suite.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    firmware = suite / f'{args.model}.sfc'
    witness = args.witness
    if args.header:
        witness = f'header-{args.header}'
    if args.uploaded_music:
        witness = f'uploaded-music-{args.uploaded_music}'
    cartridge = suite / witness_cartridge(witness, args.model)
    boot = suite / f'{args.model}.boot.rom'
    if firmware.read_bytes()[-256:] != boot.read_bytes():
        raise ValueError('SFC boot trailer differs from the standalone GB boot image')
    harness = Harness(args.core.resolve(), output)
    info = SystemInfo()
    harness.core.retro_get_system_info(C.byref(info))
    boot_model = int(args.model[-1])
    if args.uploaded_music:
        harness.core.retro_init()
        try:
            boot_pcm = uploaded_music_boot_pcm(harness, output, firmware, cartridge)
        finally:
            harness.core.retro_deinit()
    harness.core.retro_init()
    try:
        harness.load(firmware, cartridge)
        try:
            region = 'pal' if harness.core.retro_get_region() == 1 else 'ntsc'
            av = SystemAvInfo()
            harness.core.retro_get_system_av_info(C.byref(av))
            expected_region = 'pal' if firmware.read_bytes()[0x7FD9] == 2 else 'ntsc'
            if region != expected_region or not {'pal': 49, 'ntsc': 59}[region] < av.fps < {
                    'pal': 51, 'ntsc': 61}[region]:
                raise ValueError(f'firmware selected {region} at {av.fps} Hz, expected {expected_region}')
            menu_steps = []
            replay = None
            if args.uploaded_music:
                multiplayer_steps = []
                audio_results = exercise_uploaded_music(harness, output, boot_model, args.uploaded_music, boot_pcm)
            elif args.header:
                multiplayer_steps = []
                audio_results = {}
                exercise_header(harness, output, boot_model, witness)
            elif args.witness == 'startup':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_startup(harness, output, boot_model)
            elif args.witness == 'multiplayer':
                multiplayer_steps = exercise_multiplayer(harness, output, boot_model)
                audio_results = {}
            elif args.witness in ('audio', 'sound-transfers'):
                multiplayer_steps = []
                audio_results = exercise_audio(harness, output, boot_model, args.witness)
            elif args.witness == 'all-effects':
                multiplayer_steps = []
                audio_results = exercise_all_effects(harness, output, boot_model)
            elif args.witness == 'resident-music':
                multiplayer_steps = []
                audio_results = exercise_resident_music(harness, output, boot_model)
                verify_resident_music(audio_results)
            elif args.witness == 'menu':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_menu(harness, output, boot_model)
            elif args.witness == 'menu-commands':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_menu_commands(harness, output, boot_model)
            elif args.witness == 'palette-presets':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_palette_presets(harness, output, boot_model)
            elif args.witness == 'menu-port2':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_menu_port2(harness, output, boot_model)
            elif args.witness == 'credits':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_credits(harness, output, boot_model)
            elif args.witness == 'palette-editor':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_palette_editor(harness, output, boot_model)
            elif args.witness == 'palette-code-standard':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = verify_passwords(harness, output, boot_model, standard_palette_indices(),
                                              check_export=True)
            elif args.witness in ('palette-code', 'palette-code-decimal', 'palette-code-indices'):
                multiplayer_steps = []
                audio_results = {}
                manifest = json.loads((suite / 'manifest.json').read_text())
                menu_steps = exercise_palette_code(harness, output, boot_model,
                                                   manifest.get('custom_palette'),
                                                   decimal=args.witness == 'palette-code-decimal',
                                                   indices=args.witness == 'palette-code-indices')
            elif args.witness == 'palette-chart':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_palette_chart(harness, output, boot_model)
            elif args.witness == 'palette-still':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_palette_still(harness, output, boot_model)
            elif args.witness in ('mouse', 'mouse-decimal'):
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_mouse(harness, output, boot_model,
                                            decimal=args.witness == 'mouse-decimal')
            elif args.witness == 'paint':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_paint(harness, output, boot_model)
            elif args.witness == 'paint-brush':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_paint_brush(harness, output, boot_model)
            elif args.witness == 'paint-detail':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_paint_detail(harness, output, boot_model)
            elif args.witness == 'paint-pixel':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_paint_pixel(harness, output, boot_model)
            elif args.witness in ('paint-capacity', 'paint-recovery', 'paint-sharing', 'paint-collisions'):
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_paint_capacity(harness, output, boot_model,
                                                     full=args.witness == 'paint-recovery',
                                                     shared=args.witness == 'paint-sharing',
                                                     collisions=args.witness == 'paint-collisions')
            elif args.witness == 'mouse-stroke':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_mouse_stroke(harness, output, boot_model)
            elif args.witness == 'paint-eraser':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_paint_eraser(harness, output, boot_model)
            elif args.witness == 'paint-wram':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_paint_wram(harness, output, boot_model)
            elif args.witness == 'attraction':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_attraction(harness, output, boot_model)
            elif args.witness == 'attraction-idle':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_attraction(harness, output, boot_model,
                                                 21000 if region == 'pal' else 25200)
            elif args.witness == 'border-banks':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_border_banks(harness, output, boot_model)
            elif args.witness == 'default-border':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_default_border(harness, output, boot_model)
            elif args.witness == 'replay':
                multiplayer_steps = []
                audio_results = {}
                replay = exercise_replay(harness, output, boot_model)
            elif args.witness == 'masked-palettes':
                multiplayer_steps = []
                audio_results = {}
                menu_steps = exercise_masked_palettes(harness, output, boot_model)
            else:
                multiplayer_steps = []
                audio_results = {}
                exercise_display(harness, output, boot_model, args.witness)
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()
    report = {
        'core': info.name.decode(), 'core_version': info.version.decode(),
        'region': region, 'fps': av.fps,
        'model': args.model, 'expected_boot_marker': boot_model,
        'witness': witness,
        'boot_overlay_source': 'core-dependent; no external system files supplied',
        'cold_boot': 'pass',
        'native_snes_viewport': 'not compared' if args.uploaded_music else 'pixel-exact shade pattern',
        'buttons_pressed_and_released': list(BUTTONS) if witness == 'viewport' else [],
        'display_command_steps': [step for _, step in witness_steps(args.witness) if step],
        'reset': 'not exercised' if replay is not None or args.uploaded_music
                 or witness in ('palette-still', 'mouse', 'mouse-decimal', 'paint-wram', 'attraction-idle')
                 else 'pass',
        'multiplayer_steps': multiplayer_steps,
        'audio_results': audio_results,
        'menu_steps': menu_steps,
        'replay': replay,
        'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in (args.core, firmware, cartridge)},
    }
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
