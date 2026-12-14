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


def fixture(tempo, durations, velocity, tracks, leading_rest=0, *,
            resident=False, aligned=False, combined=False, spare_asset=False):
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
        peer = bytearray((0xE0, 2, 0xE1, 20, 0xED, 64))
        if aligned:
            if leading_rest:
                peer.extend((leading_rest, 0xC9))
            for index, duration in enumerate(durations):
                peer.extend((duration, 0x2A, 0xA8 + index))
            peer.extend((8, 0xC9, 0))
        else:
            peer.extend((127, 0x2A))
            peer.extend(b'\x90' * (1 + (leading_rest + sum(durations) + 8) // 127) + b'\x00')
        score.extend(peer)
    chunks = ((0x2B00, score),)
    commands = [(35, bytes((0x41, 0, 0, 0, 1)), None)]
    if spare_asset:
        # Use the same score and sample bytes but add a distinct catalog
        # entry. The due voices still request the resident instrument 2.
        transfers = (payload(chunks), payload((
            (0x4B0C, struct.pack('<HH', 0x3B00, 0x3B00)),
            (0x4C42, bytes((3, 255, 224, 184, 2, 176))),
            assets()[-1])))
        commands.insert(0, (4, bytes((0x49,)), 1))
    elif resident:
        transfers = (payload(chunks),)
    elif combined:
        transfers = (payload(chunks + assets(descriptor=(2, 255, 224, 184, 2, 176))),)
        # Match the split case's frame wait without asking for another upload.
        commands[0] = (41, commands[0][1], None)
    else:
        transfers = (payload(chunks), payload(assets(descriptor=(2, 255, 224, 184, 2, 176))))
        commands.insert(0, (4, bytes((0x49,)), 1))
    return build_cartridge(transfers, commands)


def note_events(path, *, source=2):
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
            if address == 0x4C and value & 4 and (source is None or registers.get(0x24) == source):
                if any(register not in registers for register in (0x22, 0x23, 0x24)):
                    raise ValueError('key-on lacks a complete pitch or source')
                pitch = registers[0x22] | registers[0x23] << 8
                note = {'pitch': pitch, 'on': cycle, 'off': None}
                if source is None:
                    note['source'] = registers[0x24]
                notes.append(note)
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


def timer_events(path, notes):
    # Keep observations of hardware registers only. The diagnostic may
    # also report intermediate reads and writes to the driver's workspace.
    data = json.loads(path.read_text())
    access = data['events']
    if data['format'] != 'gbb-apu-bus-v2' or not 1 <= len(access) <= 262144:
        raise ValueError('incompatible timer trace')
    first, second = (note['on'] * 2 for note in notes[:2])
    records = []
    for row in access:
        kind, address, value, half = (row[key] for key in ('kind', 'address', 'value', 'spc_half_clock'))
        if not (kind == 'K' and address == 0xF3 and value & 4
                or kind == 'W' and address in (0xF1, 0xFA, 0xFB, 0xFC)
                or kind == 'R' and address in (0xFD, 0xFE, 0xFF) and value):
            continue
        if first - 8 * TIMER_PULSE <= half <= second + 3 * TIMER_PULSE:
            records.append(dict(kind=kind, address=address, value=value, half_after_first_key=half - first))
    onsets = [record['half_after_first_key'] for record in records if record['kind'] == 'K']
    if len(records) > 1024 or not {0, second - first} <= set(onsets):
        raise ValueError('timer trace does not cover the first two measured key-ons')
    return records


def observe(trace, images, model, original, game, schedule, events, *, resident=False, timers=False):
    program, ipl = images / f'{model}.program.rom', images / 'spc700.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
               '--native-gb-input', '--input-script', schedule, '--ppu-dma-timing',
               '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
               '14000000' if original else '8000000', '--sound-event-trace-output', events]
    if original and model == 'sgb1':
        command.extend(('--apu-clock-hz', '1025280'))
    if timers:
        bus = events.with_suffix('.bus.json')
        command.extend(('--timer-poll-trace', '--apu-bus-output', bus))
    result = subprocess.run(command, capture_output=True, timeout=600)
    if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
        diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
        raise ValueError(f'{model}: trace stopped with {result.returncode}: {diagnostic}')
    try:
        measured = note_events(events, source=None if resident else 2)
        if timers:
            measured['timer_events'] = timer_events(bus, measured['notes'])
    except ValueError as error:
        raise ValueError(f'{model} {"reference" if original else "candidate"}: {error}') from error
    return {**measured, 'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                        for path in (program, boot, ipl)}}


def verify_reference(saved, identity, tracks, *, timers=False):
    if (saved.get('tracks', 'solo') != tracks or
            any(saved.get(key) != value for key, value in identity.items())):
        raise ValueError('saved reference used a different witness or board')
    expected = saved['reference']
    if timers and 'timer_events' not in expected:
        raise ValueError('saved reference does not include timer observations')
    return expected


def compare(trace, reference, candidate, case, model, tracks, *, tempo=None, leading_rest=0,
            resident=False, aligned=False, combined=False, spare_asset=False, timers=False):
    default_tempo, durations, velocity = CASES[case]
    tempo = default_tempo if tempo is None else tempo
    image = fixture(tempo, durations, velocity, tracks, leading_rest,
                    resident=resident, aligned=aligned, combined=combined, spare_asset=spare_asset)
    identity = {'case': case, 'model': model, 'tempo': tempo, 'durations': list(durations),
                'velocity': velocity, 'cartridge_sha256': hashlib.sha256(image).hexdigest()}
    if leading_rest:
        identity['leading_rest'] = leading_rest
    if resident or spare_asset:
        identity['instrument'] = 'resident'
    if aligned:
        identity['peer'] = 'aligned'
    if combined:
        identity['upload'] = 'combined'
    if spare_asset:
        identity['upload'] = 'spare-asset'
    with TemporaryDirectory(prefix='gbb-sgb-score-gates-') as name:
        work = Path(name)
        game, schedule = work / 'score.gb', work / 'input.txt'
        game.write_bytes(image)
        schedule.write_text('GBB SGB input v1\n0 none\n')
        if isinstance(reference, dict) or reference.is_file():
            saved = reference if isinstance(reference, dict) else json.loads(reference.read_text())
            expected = verify_reference(saved, identity, tracks, timers=timers)
        else:
            expected = observe(trace, reference, model, True, game, schedule, work / 'reference.csv',
                               resident=resident or spare_asset, timers=timers)
        actual = observe(trace, candidate, model, False, game, schedule, work / 'portable.csv',
                         resident=resident or spare_asset, timers=timers)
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
    upload = parser.add_mutually_exclusive_group()
    upload.add_argument('--resident', action='store_true', help='omit the instrument 2 asset transfer')
    upload.add_argument('--combined', action='store_true', help='upload the instrument with the score')
    upload.add_argument('--spare-asset', action='store_true',
                        help='upload a different instrument while playing resident instrument 2')
    parser.add_argument('--aligned', action='store_true', help='retrigger the peer at each measured onset')
    parser.add_argument('--timers', action='store_true', help='retain bounded hardware timer and key-on events')
    parser.add_argument('--verify', action='store_true',
                        help='check the two-pulse key-off and note-onset windows')
    args = parser.parse_args()
    if args.tempo is not None and not 1 <= args.tempo <= 255:
        parser.error('--tempo must be between 1 and 255')
    if not 0 <= args.leading_rest <= 127:
        parser.error('--leading-rest must be between 0 and 127')
    if args.aligned and args.tracks != 'paired':
        parser.error('--aligned requires --tracks paired')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        report = compare(args.trace.resolve(), args.reference.resolve(),
                         args.candidate.resolve(), args.case, args.model, args.tracks,
                         tempo=args.tempo, leading_rest=args.leading_rest,
                         resident=args.resident, aligned=args.aligned, combined=args.combined,
                         spare_asset=args.spare_asset, timers=args.timers)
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
