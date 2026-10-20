#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded graphics-state comparison with repeat/plain observation guards.

Memory artifacts: VRAM bank 0, bank 1, OAM, BG palette RAM, OBJ palette RAM.
Reference equality is distinct from an approved private regression baseline.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import struct

MEMORY_SIZE = 16672
REGISTERS = ('lcdc', 'stat', 'scy', 'scx', 'ly', 'lyc', 'dma', 'bgp', 'obp0',
             'obp1', 'wy', 'wx', 'key1', 'vbk', 'bgpi', 'obpi')


def ppm(path):
    data = path.read_bytes()
    header = b'P6\n160 144\n255\n'
    if not data.startswith(header) or len(data) != len(header) + 160 * 144 * 3:
        raise ValueError('invalid fixed-size RGB capture')
    return data[len(header):]


def pixel_differences(a, b):
    if len(a) != 160 * 144 * 3 or len(b) != len(a):
        raise ValueError('invalid image size')
    return [dict(x=n % 160, y=n // 160, gbb=list(a[n*3:n*3+3]),
                 sameboy=list(b[n*3:n*3+3]))
            for n in range(160 * 144) if a[n*3:n*3+3] != b[n*3:n*3+3]]


def gbb_pipeline(memory, state, pixels):
    """Inspect our own v46–49 codec, without changing or loading its state.

    Locate the unique full PPU base block and validate the known memory/image
    contents. Reference serialized fields are deliberately not decoded here.
    """
    if len(memory) != MEMORY_SIZE or len(state) < 28 or struct.unpack_from('<I', state, 8)[0] not in (46, 47, 48, 49):
        raise ValueError('unsupported GBB state snapshot')
    framebuffer = b''.join(bytes((pixels[n+2], pixels[n+1], pixels[n], 255))
                           for n in range(0, len(pixels), 3))
    needle = memory[:8192] + memory[16384:16544] + framebuffer
    start = state.find(needle, 28)
    if start < 0 or state.find(needle, start + 1) >= 0:
        raise ValueError('missing or ambiguous complete PPU base block')
    end = start + len(needle)
    p = end + 18 + 13  # PPU registers/phase, then our timer base codec.
    serial_size = struct.unpack_from('<I', state, p)[0]
    if serial_size > 1048576:
        raise ValueError('invalid bounded serial state')
    p += 4 + serial_size + 4 + 7  # serial, OAM-DMA base.
    mode3_end = struct.unpack_from('<I', state, p)[0]
    p += 4 + 8 + 0x6000 + 8192 + 128 + 14
    fifo_size = state[p]; p += 1
    fifo = [list(state[p+n*3:p+n*3+3]) for n in range(16)]
    p += 48
    objects = [list(state[p+n*4:p+n*4+4]) for n in range(160)]
    p += 640
    sprites = list(state[p:p+10]); p += 10
    names = ('phase', 'phase_ticks', 'tile_index', 'tile', 'attributes', 'low', 'high',
             'row', 'sprite_count', 'next_sprite', 'output_x', 'startup_delay',
             'scroll_discard', 'window_delay', 'sprite_delay')
    result = dict(zip(names, state[p:p+15]))
    if len(result) != 15 or fifo_size > 16 or result['output_x'] > 160:
        raise ValueError('invalid PPU pipeline snapshot')
    result.update(mode3_end_dot=mode3_end, fifo_size=fifo_size, fifo=fifo[:fifo_size],
                  selected_sprites=sprites[:result['sprite_count']], objects=objects,
                  using_window=bool(state[p+20]))
    return result


def capture(adapter, rom, boot, targets, output, core):
    takes = []
    memories = []
    images = []
    for take, plain in (('observed', False), ('repeat', False), ('plain', True)):
        prefix = output / f'{core}-{take}'
        command = [str(adapter), str(rom)]
        if core == 'sameboy':
            command.append(str(boot))
        command += [','.join(map(str, targets)), str(prefix)]
        if plain:
            command.append('--plain')
        result = subprocess.run(command, capture_output=True, text=True, timeout=240)
        Path(str(prefix) + '.stderr').write_text(result.stderr)
        if result.returncode:
            raise ValueError(f'{core} {take}: capture failed ({result.returncode}): {result.stderr[-500:]}')
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        if len(rows) != len(targets):
            raise ValueError('missing capture records')
        for target, row in zip(targets, rows):
            if (row.get('schema') != 'gbb-graphics-snapshot-v1' or row.get('core') != core or
                    row.get('model') != 'cgb-e' or row.get('target_8mhz') != target or
                    type(row.get('clocks_8mhz')) is not int or
                    not target <= row['clocks_8mhz'] <= target + 20000 or
                    not isinstance(row.get('io'), list) or len(row['io']) != len(REGISTERS) or
                    not all(type(v) is int and 0 <= v < 256 for v in row['io']) or
                    type(row.get('state_fnv1a64')) is not int or
                    not 0 <= row['state_fnv1a64'] < 2**64):
                raise ValueError('invalid capture state/identity')
        picture = [ppm(Path(str(prefix) + f'-{t}.ppm')) for t in targets]
        if not plain:
            memory = [Path(str(prefix) + f'-{t}.mem').read_bytes() for t in targets]
            if any(len(m) != MEMORY_SIZE for m in memory):
                raise ValueError('incomplete graphics memory')
            states = [Path(str(prefix) + f'-{t}.state').read_bytes() for t in targets]
            if any(not 0 < len(s) <= 2097152 or len(s) != row['state_bytes'] for s, row in zip(states, rows)):
                raise ValueError('invalid state artifact')
            memories.append((memory, states))
        images.append(picture)
        takes.append(rows)
        Path(str(prefix) + '.json').write_text(json.dumps(rows, indent=2) + '\n')
    if takes[0] != takes[1] or takes[0] != takes[2] or images[0] != images[1] or images[0] != images[2] or memories[0] != memories[1]:
        raise ValueError(f'{core}: repetition or extra inspection changed state/output')
    if core == 'gbb':
        for row, mem, saved, image in zip(takes[0], memories[0][0], memories[0][1], images[0]):
            row['pipeline'] = gbb_pipeline(mem, saved, image)
    return dict(observation_neutral=True, records=takes[0]), images[0], memories[0][0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('gbb', 'sameboy', 'rom', 'boot', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--targets', required=True)
    a = p.parse_args()
    try:
        targets = [int(t) for t in a.targets.split(',')]
        if not 1 <= len(targets) <= 8 or targets != sorted(set(targets)) or not 0 < targets[0] <= targets[-1] <= 200000000:
            raise ValueError('invalid bounded capture targets')
        paths = [x.resolve(strict=True) for x in (a.gbb, a.sameboy, a.rom, a.boot)]
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        pins = {str(x): digest(x) for x in paths}
        if digest(paths[3]) != 'c8937124cd7dcafc036dcad3ad46008ea57b4e76abfa3da6012ff8bdbd7687d0':
            raise ValueError('expected the same owned boot')
        a.output.mkdir(parents=True, exist_ok=False)
        runs = {core: capture(adapter, paths[2], paths[3], targets, a.output, core)
                for core, adapter in zip(('gbb', 'sameboy'), paths[:2])}
        rows = []
        for i, target in enumerate(targets):
            pixels = pixel_differences(runs['gbb'][1][i], runs['sameboy'][1][i])
            memory = [dict(offset=n, gbb=x, sameboy=y) for n, (x, y) in
                      enumerate(zip(runs['gbb'][2][i], runs['sameboy'][2][i])) if x != y]
            rows.append(dict(target_8mhz=target, different_pixels=len(pixels), pixels=pixels,
                             differing_rows=dict(Counter(x['y'] for x in pixels)),
                             memory_differences=memory,
                             states={c: {**runs[c][0]['records'][i], 'registers':
                                        dict(zip(REGISTERS, runs[c][0]['records'][i]['io']))}
                                     for c in runs}))
        if any(digest(Path(path)) != value for path, value in pins.items()):
            raise ValueError('input changed during comparison')
        report = dict(schema='gbb-cgb-graphics-research-v1', qualification=False,
                      baseline_modified=False, input_sha256=pins,
                      observation_neutral=True, rows=rows)
        (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        for r in rows:
            print(r['target_8mhz'], 'pixels', r['different_pixels'],
                  'graphics bytes', len(r['memory_differences']))
        return 0  # Successful research; mismatches remain explicitly recorded.
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        p.exit(2, f'graphics research failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
