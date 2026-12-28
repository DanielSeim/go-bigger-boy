#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare steady uploaded-score gains against caller-supplied SGB images."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import random
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import assets, bank, payload


VOLUMES = (0, 16, 32, 48, 64, 80, 96, 127, 160, 192, 224, 255)
PAN_LEVELS = {'pan-balanced': (255, 192, 15), 'pan-mid': (224, 187, 13),
              'pan-soft': (176, 165, 11), 'pan-upper': (255, 242, 14)}
SWEEPS = {
    'song': VOLUMES,
    'voice': VOLUMES,
    'velocity': tuple(range(16)),
    'pan': (0, 1, 2, 4, 6, 8, 9, 10, 11, 12, 14, 16, 18, 19, 20),
    'joint': (32, 64, 96, 127, 160, 192, 224, 255),
    'edge-pan': tuple(range(21)),
    'edge-velocity': tuple(range(16)),
    'gain-holdout': (254, 210, 178, 143, 254, 107, 177, 253, 182, 149, 207, 63, 227, 223),
    'pan-holdout': (255, 240, 216, 248, 255, 224, 232, 247, 185, 255, 225, 238),
    **dict.fromkeys(PAN_LEVELS, tuple(range(21))),
}
HOLDOUT = ((253, 194, 109, 253, 254, 246, 184, 231, 141, 206, 80, 207, 251, 163),
           (10, 4, 12, 0, 7, 18, 19, 8, 10, 5, 6, 10, 17, 7),
           (15, 14, 12, 9, 3, 10, 11, 8, 13, 14, 6, 15, 10, 13))
PAN_HOLDOUT = ((192, 255, 255, 176, 224, 247, 208, 240, 255, 248, 217, 255),
               (0, 17, 4, 16, 20, 2, 1, 15, 6, 13, 19, 9),
               (15, 14, 15, 15, 15, 12, 13, 11, 15, 14, 15, 15))


def steady_grid():
    cases = {}
    for block in range(4):
        volumes = range(block * 64, (block + 1) * 64)
        cases[f'song-{block}'] = tuple((volume, 255, 15, 20) for volume in volumes)
        cases[f'voice-{block}'] = tuple((255, volume, 15, 20) for volume in volumes)
    caps = ((255, 255), (255, 249), (247, 255), (253, 245),
            (192, 255), (255, 192), (248, 200), (201, 243))
    for block, gains in enumerate(caps):
        cases[f'velocity-{block}'] = tuple((*gains, velocity, pan)
                                          for velocity in range(16) for pan in (20, 10, 7, 3))
    for block, seed in enumerate((37001, 49371, 58271, 73829)):
        randomizer = random.Random(seed)
        cases[f'combined-{block}'] = tuple((randomizer.randrange(128, 256), randomizer.randrange(128, 256),
                                           index % 16, randomizer.randrange(21))
                                          for index in range(64))
    return cases


STEADY_GRID = steady_grid()
SWEEPS.update(STEADY_GRID)


def grid_fixture(inputs):
    score = bytearray(768)
    struct.pack_into('<2H', score, 0, 0x2B10, 0)
    struct.pack_into('<2H', score, 0x10, 0x2B20, 0)
    struct.pack_into('<H', score, 0x24, 0x2B60)
    events = bytearray((0xE0, 2, 0xE7, 96))
    for index, (song, voice, velocity, pan) in enumerate(inputs):
        events.extend((0xE5, song, 0xED, voice, 0xE1, pan, 4, 0x70 | velocity, 0x80 + index))
    score[0x60:0x60 + len(events)] = events
    descriptor = (2, 255, 224, 184, 4, 0)
    return build_cartridge((payload(((0x2B00, score),)), payload(assets(descriptor=descriptor))),
                           ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))


def fixture(case):
    if case in STEADY_GRID:
        return grid_fixture(STEADY_GRID[case])
    mixed = {'gain-holdout': HOLDOUT, 'pan-holdout': PAN_HOLDOUT}.get(case)
    default_gain = (255, 255, 15) if case.startswith('edge-') or mixed else (160, 127, 15)
    song, voice, initial_velocity = PAN_LEVELS.get(case, default_gain)
    notes = bytearray((0xE0, 2))
    if case not in PAN_LEVELS:
        notes.extend((0xE1, 10))  # The pan-level sweeps set pan before each note.
    notes.extend((0xE5, song, 0xED, voice, 0xE7, 96))
    if case not in ('velocity', 'edge-velocity') and not mixed:
        notes.extend((16, 0x70 | initial_velocity))
    for index, value in enumerate(SWEEPS[case]):
        if case in ('song', 'joint') or mixed:
            notes.extend((0xE5, value))
        if case in ('voice', 'joint'):
            notes.extend((0xED, value))
        if case in ('pan', 'edge-pan') or case in PAN_LEVELS:
            notes.extend((0xE1, value))
        if case in ('velocity', 'edge-velocity'):
            notes.extend((16, 0x70 | value))
        if mixed:
            voice, pan, velocity = (row[index] for row in mixed)
            notes.extend((0xED, voice, 0xE1, pan, 16, 0x70 | velocity))
        notes.append(0x98 + index)
    notes.append(0)
    score = bytearray(bank(echo=False))
    score[0x60:0x60 + len(notes)] = notes
    return build_cartridge((payload(((0x2B00, score),)),
                            payload(assets(descriptor=(2, 255, 224, 184, 2, 176)))),
                           ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))


def key_ons(path, count):
    registers, notes = {}, []
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            if address == 0x4C and value & 4 and registers.get(0x24) == 2:
                pitch = registers[0x22] | registers[0x23] << 8
                notes.append((int(row['spc_cycle']), pitch, registers[0x20], registers[0x21], 2))
    # Discard startup activity, then verify the uploaded run is complete.
    notes = notes[-count:]
    if len(notes) != count or any(b[1] <= a[1] for a, b in zip(notes, notes[1:])):
        raise ValueError(f'expected {count} ascending key-ons for uploaded sample 2: {notes}')
    return notes


def observe(trace, images, model, case, original, game, schedule, events):
    program, ipl = images / f'{model}.program.rom', images / 'spc700.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
               '--native-gb-input', '--input-script', schedule, '--ppu-dma-timing',
               '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
               '10500000' if original else '5500000', '--sound-event-trace-output', events]
    if original and model == 'sgb1':
        command.extend(('--apu-clock-hz', '1025280'))
    result = subprocess.run(command, capture_output=True, timeout=600)
    if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
        diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
        raise ValueError(f'{model}, {case}: trace stopped with {result.returncode}: {diagnostic}')
    return {'notes': key_ons(events, len(SWEEPS[case])),
            'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in (program, boot, ipl)}}


def compare(trace, reference, candidate, case, model):
    image = fixture(case)
    identities = {'case': case, 'model': model, 'cartridge_sha256': hashlib.sha256(image).hexdigest()}
    maximum_total, maximum_channel = None, None
    with TemporaryDirectory(prefix='gbb-sgb-score-gain-') as name:
        work = Path(name)
        game, schedule = work / 'score.gb', work / 'input.txt'
        game.write_bytes(image)
        schedule.write_text('GBB SGB input v1\n0 none\n')
        if reference.is_file():
            saved = json.loads(reference.read_text())
            if saved.get('format') != 'gbb-sgb-score-pan-v1':
                raise ValueError('incompatible saved gain observations')
            matched = [row for row in saved['observations']
                       if all(row.get(key) == value for key, value in identities.items())]
            if len(matched) != 1:
                raise ValueError('saved observations used another board or cartridge')
            if case in STEADY_GRID and matched[0].get('inputs') != [list(row) for row in STEADY_GRID[case]]:
                raise ValueError('saved gain observations used another input sequence')
            expected = matched[0]['reference']
            maximum_total = matched[0]['maximum_total_error']
            maximum_channel = matched[0].get('maximum_channel_error')
            if type(maximum_total) is not int or maximum_total < 0:
                raise ValueError('invalid saved stereo gain error bound')
            if maximum_channel is not None and (type(maximum_channel) is not int or maximum_channel < 0):
                raise ValueError('invalid saved per-channel gain error bound')
        else:
            expected = observe(trace, reference, model, case, True, game, schedule, work / 'ref.csv')
        actual = observe(trace, candidate, model, case, False, game, schedule, work / 'current.csv')
    pairs = list(zip(expected['notes'], actual['notes'], strict=True))
    # Keep historical observations usable with builds before the exact
    # pitch correction. The tolerance disallows a shifted note sequence.
    pitch_tolerance_percent = 0 if case in STEADY_GRID else 1
    if any(abs(ref[1] - test[1]) * 100 > ref[1] * pitch_tolerance_percent for ref, test in pairs):
        raise ValueError('the reference and candidate runs contain different authored pitches')
    errors = [abs(ref[channel] - test[channel]) for ref, test in pairs for channel in (2, 3)]
    report = {**identities, 'inputs': SWEEPS[case],
              'reference': expected, 'candidate': actual,
              'absolute_error': sum(errors), 'maximum_error': max(errors),
              'maximum_total_error': maximum_total}
    if maximum_channel is not None:
        report['maximum_channel_error'] = maximum_channel
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('reference', type=Path, help='caller-owned images or saved DSP observations')
    parser.add_argument('candidate', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--case', choices=SWEEPS, required=True)
    parser.add_argument('--verify', action='store_true', help='require agreement with the saved error bound')
    args = parser.parse_args()
    try:
        if args.verify and not args.reference.is_file():
            raise ValueError('--verify requires saved gain observations')
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        report = compare(args.trace.resolve(), args.reference.resolve(),
                         args.candidate.resolve(), args.case, args.model)
        with args.output.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        print(f"{args.model} {args.case}: error {report['absolute_error']}, "
              f"maximum {report['maximum_error']}")
        if args.verify:
            if report['absolute_error'] > report['maximum_total_error']:
                raise ValueError('total stereo gain error exceeds the independent observation bound')
            if 'maximum_channel_error' in report and report['maximum_error'] > report['maximum_channel_error']:
                raise ValueError('per-channel gain error exceeds the independent observation bound')
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB score gain observation failed: {error}\n')


if __name__ == '__main__':
    main()
