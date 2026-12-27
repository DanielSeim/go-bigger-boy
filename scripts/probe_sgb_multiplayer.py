#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure JOYP IDs and button rows from the project's owned multiplayer ROM."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check_sgb_portable_libretro import (
    BUTTONS, LEFT, TOP, WIDTH, Harness, expected_frame, exercise_multiplayer,
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode(rgb, boot_model):
    rgb = bytes(rgb)

    def tile(row, column):
        # The retail viewport can clip a tile edge with its frame. Decode
        # the central four rows and columns, and require each to agree.
        x, y = LEFT + 8 * column + 2, TOP + 8 * row + 2
        return {rgb[(py * WIDTH + px) * 3:(py * WIDTH + px) * 3 + 3]
                for py in range(y, y + 4) for px in range(x, x + 4)}

    colors = [tile(5, column) for column in (1, 0, 3, 2)]
    if not all(len(color) == 1 for color in colors) or len(set.union(*colors)) != 4:
        raise ValueError(f'not four distinct shade references: {colors}')
    palette = {next(iter(color)): shade for shade, color in enumerate(colors)}
    pattern = expected_frame(boot_model, players=())
    rows = []
    for row in range(18):
        for column in range(20):
            pixels = tile(row, column)
            if len(pixels) != 1 or next(iter(pixels)) not in palette:
                raise ValueError(f'nonuniform or unknown tile {(row, column)}')
            shade = palette[next(iter(pixels))]
            if 1 <= row <= 4 and column <= len(BUTTONS):
                if column == 0:
                    rows.append([])
                rows[-1].append(shade)
            elif pattern[(TOP + 8 * row) * WIDTH + LEFT + 8 * column] != shade:
                raise ValueError(f'wrong static fixture tile {(row, column)}')
    if any(row[-1] not in (0, 2) or any(shade not in (0, 3) for shade in row[:-1])
           for row in rows):
        raise ValueError(f'invalid controller markers: {rows}')
    return [{'id': row[-1] == 2,
             'keys': [name for name, shade in zip(BUTTONS, row) if shade == 3]}
            for row in rows]


class Observation(Harness):
    def __init__(self, path, output):
        super().__init__(path, output)
        self.rows = {}

    def exercise(self, output, boot_model, name, frames, **kwargs):
        def observe(rgb):
            self.rows[name] = decode(rgb, boot_model)
        # Allow the original startup and reset sequence to finish, and keep
        # input held across the guest fixture's poll-and-command cycle.
        super().exercise(output, boot_model, name, 650 if frames == 150 else 60,
                         pads=kwargs['pads'], capture=False, verifier=observe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('cartridge', type=Path)
    parser.add_argument('program', type=Path)
    parser.add_argument('model', type=int, choices=(1, 2))
    parser.add_argument('report', type=Path)
    parser.add_argument('--boot', type=Path)
    args = parser.parse_args()
    if args.report.exists() or args.report.is_symlink():
        parser.error('report path already exists')
    with TemporaryDirectory(prefix='gbb-sgb-multiplayer-') as name:
        work = Path(name)
        firmware = args.program
        if args.boot:
            firmware = work / f'sgb{args.model}.sfc'
            firmware.write_bytes(args.program.read_bytes() + args.boot.read_bytes())
        harness = Observation(args.core.resolve(), work)
        harness.core.retro_init()
        try:
            harness.load(firmware, args.cartridge)
            try:
                exercise_multiplayer(harness, work, args.model)
            finally:
                harness.core.retro_unload_game()
        finally:
            harness.core.retro_deinit()
    inputs = [args.core, args.program, args.cartridge]
    if args.boot:
        inputs.append(args.boot)
    with args.report.open('x') as out:
        json.dump({'sha256': {path.name: sha(path) for path in inputs},
                   'checks': harness.rows}, out, indent=2)
        out.write('\n')
    for label, rows in harness.rows.items():
        markers = ['+'.join(row['keys']) or 'released' if row['id'] else 'absent'
                   for row in rows]
        print(f'{label:20} ' + ', '.join(markers))


if __name__ == '__main__':
    main()
