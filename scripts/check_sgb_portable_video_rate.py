#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure how many distinct complete guest frames the SGB display presents."""

import argparse
from collections import Counter
import ctypes as C
import hashlib
import json
from pathlib import Path

from check_sgb_portable_libretro import (
    HEIGHT, Harness, LEFT, SystemAvInfo, TOP, WIDTH, verify_rgb, with_default_border,
)


def default_border_spans(model):
    """Return the expected border rows and x spans outside the viewport."""
    expected = with_default_border(bytes(HEIGHT * WIDTH * 3), model)
    for y in range(HEIGHT):
        spans = ((0, LEFT), (LEFT + 160, WIDTH)) if TOP <= y < TOP + 144 else ((0, WIDTH),)
        for start, stop in spans:
            offset = (y * WIDTH + start) * 3
            yield offset, expected[offset:offset + (stop - start) * 3]


def verify_viewport_border(screen, border):
    for offset, expected in border:
        actual = screen[offset:offset + len(expected)]
        if actual != expected:
            verify_rgb(actual, expected, 'default border', origin=offset // 3)


def decode_frame(screen, *, model, all_rows=False, tile_centers=False):
    def level(x, y):
        index = ((TOP + y) * WIDTH + LEFT + x) * 3
        return bytes(screen[index:index + 3])

    levels = (level(36, 4), level(28, 4), level(20, 4), level(12, 4))
    if len(set(levels)) != 4 or level(4, 4) != levels[model]:
        raise ValueError(f'wrong board marker or palette reference: {levels}')
    rows = range(18) if all_rows else (1, 16)
    start = 8 if all_rows else 0
    digits = 4 if all_rows else 8
    palette = levels if all_rows else (levels[0], levels[3])
    counts = []
    for row in rows:
        shades = [level(8 * column + 4, 8 * row + 4) for column in range(start, start + digits)]
        if any(channel not in palette for channel in shades):
            raise ValueError(f'not a complete counter row: {shades}')
        counts.append(sum(palette.index(channel) * len(palette) ** digit
                          for digit, channel in enumerate(shades)))
    if len(set(counts)) != 1:
        raise ValueError(f'rows came from different guest frames: {counts}')
    count = counts[0]
    stamp = [palette[count // len(palette) ** digit % len(palette)] for digit in range(digits)]
    for row in range(18):
        tile_shades = [levels[(row + column * 3) & 3] for column in range(20)]
        if row == 0:
            tile_shades[0] = levels[model]
        if row in rows:
            tile_shades[start:start + digits] = stamp
        if tile_centers:
            for column, color in enumerate(tile_shades):
                if level(column * 8 + 4, row * 8 + 4) != color:
                    raise ValueError(f'wrong viewport shade at tile center ({column}, {row})')
            continue
        expected = b''.join(color * 8 for color in tile_shades)
        for y in range(8 * row, 8 * row + 8):
            offset = ((TOP + y) * WIDTH + LEFT) * 3
            actual = screen[offset:offset + len(expected)]
            if actual != expected:
                for x in range(160):
                    if actual[3 * x:3 * x + 3] != expected[3 * x:3 * x + 3]:
                        raise ValueError(f'wrong viewport shade at pixel ({x}, {y})')
    return count


def image_region(program):
    with program.open('rb') as image:
        image.seek(0x7FD9)
        code = image.read(1)
    if not code:
        raise ValueError('program is too short to contain the LoROM video region byte')
    regions = {0: ('ntsc', 0, 60), 2: ('pal', 1, 50)}
    if code[0] not in regions:
        raise ValueError(f'unknown video region byte ${code[0]:02X}')
    return regions[code[0]]


def sample_frames(args, program, rom, directory, video_region):
    model = int(args.model[-1])
    region, expected_region, expected_fps = video_region
    harness = Harness(args.core.resolve(), directory)
    frames = []
    border = tuple(default_border_spans(model)) if args.check_border else ()

    def observe(rgb):
        verify_viewport_border(rgb, border)
        frames.append(decode_frame(rgb, model=model, all_rows=args.all_rows, tile_centers=args.tile_centers))

    harness.core.retro_init()
    try:
        harness.load(program, rom)
        try:
            av = SystemAvInfo()
            harness.core.retro_get_system_av_info(C.byref(av))
            if harness.core.retro_get_region() != expected_region or not expected_fps - 1 < av.fps < expected_fps + 1:
                raise ValueError(f'core did not select {region} timing for the cadence sample')
            harness.exercise(directory, model, 'cold', args.settle_frames,
                             verifier=lambda _: None, capture=args.keep_captures)
            for index in range(180):
                try:
                    harness.exercise(directory, model, f'frame-{index:03d}', 1,
                                     verifier=observe,
                                     capture=args.keep_captures)
                except ValueError as error:
                    raise ValueError(f'frame {index}: {error}') from error
        finally:
            harness.core.retro_unload_game()
    finally:
        harness.core.retro_deinit()
    return region, av.fps, frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--firmware', type=Path)
    parser.add_argument('--settle-frames', type=int, default=150)
    parser.add_argument('--min-updates', type=int, default=0)
    parser.add_argument('--all-rows', action='store_true', help='check a counter in every tile row')
    parser.add_argument('--tile-centers', action='store_true',
                        help='compare tile centers when the reference frame clips tile edges')
    parser.add_argument('--check-border', action='store_true',
                        help='check the replacement default border on every sampled frame')
    parser.add_argument('--keep-captures', action='store_true', help='retain the sampled PPM frames')
    args = parser.parse_args()
    if not 0 <= args.min_updates <= 179 or args.settle_frames < 1:
        parser.error('expected 0–179 minimum updates and at least one settling frame')
    if args.check_border and args.tile_centers:
        parser.error('--check-border requires full viewport pixel checks')
    rom = args.suite.resolve() / ('video-rate-all-rows.gb' if args.all_rows else 'video-rate.gb')
    program = (args.firmware or args.suite).resolve() / f'{args.model}.sfc'
    try:
        video_region = image_region(program)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    region, fps, frames = sample_frames(args, program, rom, output, video_region)
    advances = Counter((after - before) % 256 for before, after in zip(frames, frames[1:]))
    report = {'model': args.model, 'region': region, 'fps': fps, 'settle_frames': args.settle_frames,
              'new_frames': sum(count for delta, count in advances.items() if delta),
              'counter_rows': 18 if args.all_rows else 2,
              'pixel_coverage': 'tile centers' if args.tile_centers else 'all viewport pixels',
              'default_border': args.check_border,
              'frame_advances': dict(advances), 'counters': frames,
              'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (args.core, rom, program)}}
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'{args.model}: {report["new_frames"]}/179 display updates, guest frame steps {dict(advances)}')
    if report['new_frames'] < args.min_updates:
        raise SystemExit(f'expected at least {args.min_updates} complete guest frames')


if __name__ == '__main__':
    main()
