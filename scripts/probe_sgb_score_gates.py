#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure uploaded-note key-on and key-off timing using caller-owned SGB images."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import assets, bank, payload


CASES = {
    'short': (96, (8,) * 8, 15),
    'medium': (96, (17,) * 8, 15),
    'long': (96, (64,) * 8, 15),
    'slow': (45, (40,) * 8, 13),
    'fast': (192, (39,) * 8, 13),
    'tiny': (96, (2,) * 8, 15),
    'holdout': (77, (27, 38, 19, 51, 24, 37, 29, 46), 11),
}
TIMER_PULSE = 2048


def fixture(tempo, durations, velocity, tracks, leading_rest=0):
    score = bytearray(bank(echo=False))
    # Each note gets a distinct pitch so a partial run cannot be mistaken for
    # all eight articulations. A rest isolates the last gate from natural end.
    track = bytearray((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, tempo))
    if leading_rest:
        track.extend((leading_rest, 0xC9))
    for index, duration in enumerate(durations):
        track.extend((duration, index << 4 | velocity, 0x98 + index))
    track.extend((8, 0xC9, 0))
    score[0x60:0x90] = bytes(48)
    score[0x60:0x60 + len(track)] = track
    if tracks == 'paired':
        # A quieter peer spans the whole passage without ending the pattern.
        # Its independent gate changes also exercise the shared KOF mask.
        struct.pack_into('<H', score, 0x26, 0x2C00)
        peer = bytes((0xE0, 2, 0xE1, 20, 0xED, 64, 127, 0x2A))
        peer += b'\x90' * (1 + (leading_rest + sum(durations) + 8) // 127) + b'\x00'
        score.extend(peer)
    return build_cartridge(
        (payload(((0x2B00, score),)),
         payload(assets(descriptor=(2, 255, 224, 184, 2, 176)))),
        ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)),
    )


def note_events(path):
    registers, notes = {}, []
    count = 0
    with path.open() as stream:
        trace = csv.DictReader(stream)
        if trace.fieldnames != ['kind', 'master_clock', 'spc_cycle', 'pcm_sample', 'address', 'value']:
            raise ValueError('incompatible DSP trace header')
        previous_cycle = -1
        for count, row in enumerate(trace, 1):
            if count > 32768:
                raise ValueError('DSP trace exceeds its row bound')
            if row['kind'] != 'D':
                continue
            cycle, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
            if cycle < previous_cycle or not 0 <= address < 128 or not 0 <= value < 256:
                raise ValueError('invalid or unordered DSP event')
            previous_cycle = cycle
            registers[address] = value
            if address == 0x4C and value & 4 and registers.get(0x24) == 2:
                if 0x22 not in registers or 0x23 not in registers:
                    raise ValueError('key-on lacks a complete pitch')
                pitch = registers[0x22] | registers[0x23] << 8
                notes.append({'pitch': pitch, 'on': cycle, 'off': None})
            if address == 0x5C and value & 4 and notes and notes[-1]['off'] is None:
                notes[-1]['off'] = cycle
    notes = notes[-8:]
    if (len(notes) != 8 or any(note['off'] is None or note['off'] <= note['on'] for note in notes)
            or any(b['pitch'] <= a['pitch'] or a['off'] > b['on']
                   for a, b in zip(notes, notes[1:]))):
        raise ValueError(f'not a complete eight-note gate trace: {notes}')
    # Idle register refreshes can fill the trace after the bounded passage.
    # Coverage is established by all eight distinct onsets and releases.
    return {'notes': notes, 'trace_reached_limit': count == 32768}


def observe(trace, images, model, original, game, schedule, events):
    program, ipl = images / f'{model}.program.rom', images / 'spc700.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
               '--native-gb-input', '--input-script', schedule, '--ppu-dma-timing',
               '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
               '14000000' if original else '8000000', '--sound-event-trace-output', events]
    if original and model == 'sgb1':
        command.extend(('--apu-clock-hz', '1025280'))
    result = subprocess.run(command, capture_output=True, timeout=600)
    if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
        diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
        raise ValueError(f'{model}: trace stopped with {result.returncode}: {diagnostic}')
    return {**note_events(events),
            'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in (program, boot, ipl)}}


def compare(trace, reference, candidate, case, model, tracks, *, tempo=None, leading_rest=0):
    default_tempo, durations, velocity = CASES[case]
    tempo = default_tempo if tempo is None else tempo
    image = fixture(tempo, durations, velocity, tracks, leading_rest)
    identity = {'case': case, 'model': model, 'tempo': tempo, 'durations': list(durations),
                'velocity': velocity, 'cartridge_sha256': hashlib.sha256(image).hexdigest()}
    if leading_rest:
        identity['leading_rest'] = leading_rest
    with TemporaryDirectory(prefix='gbb-sgb-score-gates-') as name:
        work = Path(name)
        game, schedule = work / 'score.gb', work / 'input.txt'
        game.write_bytes(image)
        schedule.write_text('GBB SGB input v1\n0 none\n')
        if reference.is_file():
            saved = json.loads(reference.read_text())
            if (saved.get('tracks', 'solo') != tracks or
                    any(saved.get(key) != value for key, value in identity.items())):
                raise ValueError('saved reference used a different witness or board')
            expected = saved['reference']
        else:
            expected = observe(trace, reference, model, True, game, schedule, work / 'reference.csv')
        actual = observe(trace, candidate, model, False, game, schedule, work / 'portable.csv')
    pairs = list(zip(expected['notes'], actual['notes'], strict=True))
    if any(abs(ref['pitch'] - test['pitch']) * 100 > ref['pitch'] for ref, test in pairs):
        raise ValueError('reference and candidate pitches identify different notes')
    return {**identity, 'tracks': tracks, 'reference': expected, 'candidate': actual}


def verify(report):
    pairs = list(zip(report['reference']['notes'], report['candidate']['notes'], strict=True))
    if len(pairs) != 8:
        raise ValueError('expected all eight note pairs')
    errors = []
    for index, (ref, test) in enumerate(pairs):
        error = abs((ref['off'] - ref['on']) - (test['off'] - test['on']))
        if error > 2 * TIMER_PULSE + 32:
            errors.append(f'articulation {index}: release differs by {error} SPC clocks')
    for index, ((ref, test), (next_ref, next_test)) in enumerate(zip(pairs, pairs[1:])):
        error = abs((next_ref['on'] - ref['on']) - (next_test['on'] - test['on']))
        if error > 2 * TIMER_PULSE:
            errors.append(f'articulation {index}: next onset differs by {error} SPC clocks')
    if errors:
        raise ValueError(', '.join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('reference', type=Path, help='local original firmware directory or saved report')
    parser.add_argument('candidate', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--tracks', choices=('solo', 'paired'), default='solo')
    parser.add_argument('--tempo', type=int, help='override the case tempo (1–255)')
    parser.add_argument('--leading-rest', type=int, default=0,
                        help='rest for this many score ticks before the first note (0–127)')
    parser.add_argument('--verify', action='store_true',
                        help='check the two-pulse key-off and note-onset windows')
    args = parser.parse_args()
    if args.tempo is not None and not 1 <= args.tempo <= 255:
        parser.error('--tempo must be between 1 and 255')
    if not 0 <= args.leading_rest <= 127:
        parser.error('--leading-rest must be between 0 and 127')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        report = compare(args.trace.resolve(), args.reference.resolve(),
                         args.candidate.resolve(), args.case, args.model, args.tracks,
                         tempo=args.tempo, leading_rest=args.leading_rest)
        with args.output.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        for engine in ('reference', 'candidate'):
            gates = [round((note['off'] - note['on']) / TIMER_PULSE, 2)
                     for note in report[engine]['notes']]
            print(f"{args.model} {args.case} {engine}: {gates} timer pulses")
        if args.verify:
            verify(report)
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB score gate observation failed: {error}\n')


if __name__ == '__main__':
    main()
