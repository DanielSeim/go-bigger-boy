#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure timer batches and DSP pitches for short authored SGB slides."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import bank, payload
from check_sgb_portable_duet import observe
from probe_sgb_pan_clock import timer_polls


SHORT_SLIDE_REFERENCE = (Path(__file__).resolve().parents[1] /
                         'tests/fixtures/sgb/portable/pitch-slide-fraction.json')
SOLO_PHASE_REFERENCE = SHORT_SLIDE_REFERENCE.with_name('pitch-slide-solo-phase.json')
SHORT_SLIDE_CASES = tuple((96, 0, 1, paired, later, downward)
                         for paired, later, downward in
                         ((False, False, False), (False, False, True),
                          (True, False, False), (True, True, False)))


def build(tempo, delay, duration, *, paired, later, downward, tie_at=None, envelope=False):
    song = bytearray(bank(echo=False))
    start, target = (0xA4, 0x98) if downward else (0x98, 0xA4)
    prefix = (16, 127, 0x84) if later else ()
    shape = (0xF1, 1, 16, 12) if envelope else ()
    target = 0x9F if envelope or tie_at is not None else target
    slide = (0xF9, delay, duration, target)
    length = tie_at if tie_at is not None else 48
    continuation = (48 - length, 127, 0xC8) if tie_at is not None else ()
    lead = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, tempo,
                  *prefix, *shape, length, 127, start, *slide, *continuation, 16, 127, 0x9A, 0))
    song[0x60:0x90] = lead.ljust(48, b'\0')
    if paired:
        struct.pack_into('<H', song, 0x26, 0x2BF0)
        peer = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 112, 127, 0xA0, 0))
        song[0xF0:0xF0 + len(peer)] = peer
    return build_cartridge((payload(((0x2B00, song),)),), ((35, b'\x41\0\0\0\1', None),))


def measure(trace, images, model, original, case, *, tie_at=None, envelope=False):
    tempo, delay, duration, paired, later, downward = case
    image = build(tempo, delay, duration, paired=paired, later=later, downward=downward,
                  tie_at=tie_at, envelope=envelope)
    program = images / f'{model}.program.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    ipl = images / 'spc700.rom'
    with TemporaryDirectory(prefix='gbb-sgb-pitch-clock-') as name:
        work = Path(name)
        cartridge, inputs, dsp, bus = (work / f for f in ('score.gb', 'input.txt', 'dsp.csv', 'bus.json'))
        cartridge.write_bytes(image)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', cartridge, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '10500000' if original else '2800000', '--sound-event-trace-output', dsp,
                   '--timer-poll-trace', '--apu-bus-output', bus]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'{model}, {case}: trace did not reach the instruction bound: {result.stderr[-700:]}')
        notes = observe(dsp)
        expected = 3 if later else 2
        if len(notes) != expected or notes[-2][2].get(2) != (2140 if downward else 1068):
            raise ValueError(f'{model}, {case}: unexpected key-ons: {notes}')
        onset, end = [entry[0] for entry in notes[-2:]]
        writes, low = [], 0
        with dsp.open() as stream:
            for row in csv.DictReader(stream):
                if row['kind'] != 'D':
                    continue
                tick, register, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
                if register == 0x22:
                    low = value
                if register == 0x23 and onset < tick < end - 3000:
                    pitch = low | value << 8
                    if not writes or writes[-1][1] != pitch:
                        writes.append((tick - onset, pitch))
        polls = timer_polls(bus, onset, end)
        # These are labels in the replacement driver. The opaque
        # references are compared only through timer and DSP I/O.
        phase = []
        if not original:
            phase = [[row['spc_half_clock'] - 2 * onset, row['address'], row['value']]
                     for row in json.loads(bus.read_text())['events']
                     if row['kind'] == 'w' and row['address'] in (0x14, 0x15, 0x1E, 0x3E, 0x41)
                     and 2 * onset - 5000 <= row['spc_half_clock'] < 2 * onset + 16000]
    return {'model': model, 'original': original, 'tempo': tempo, 'delay': delay, 'duration': duration,
            'paired': paired, 'later': later, 'downward': downward, 'keyons': notes, 'pitch_writes': writes,
            'tie_at': tie_at, 'envelope': envelope,
            'timer_polls_after_onset_half_clocks': polls,
            'replacement_phase_writes': phase,
            'cartridge_sha256': hashlib.sha256(image).hexdigest(),
            'image_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in (program, boot, ipl)}}


def verify_short_slide(row, reference):
    keys = ('model', 'tempo', 'delay', 'duration', 'paired', 'later', 'downward', 'cartridge_sha256')
    expected = [entry for entry in reference['observations']
                if all(entry[key] == row[key] for key in keys)]
    if reference['format'] != 'gbb-sgb-pitch-slide-fraction-v1' or len(expected) != 1:
        raise ValueError(f'{row["model"]}: short slide used a different input')
    observed = row['pitch_writes']
    original = expected[0]['pitch_writes']
    onset, target = row['keyons'][-2][2][2], original[-1][1]
    pitches = [onset, *(pitch for _, pitch in observed)]
    # Each original publishes an intermediate register value. The
    # replacement's score phase and pitch quantization can differ.
    ordered = pitches == sorted(set(pitches), reverse=row['downward'])
    if (len(observed) < 2 or not 0 < observed[0][0] <= original[0][0] + 2048
            or abs(observed[-1][0] - original[-1][0]) > 4096 or pitches[-1] != target or not ordered):
        raise ValueError(f'{row["model"]}: missing, late or nonmonotone short slide: {observed}')


def solo_phase_cases(reference):
    if (reference['format'] != 'gbb-sgb-pitch-slide-solo-phase-v1'
            or reference['model'] != 'sgb1' or reference['duration'] != 8):
        raise ValueError('unsupported solo pitch phase reference')
    return {(row['tempo'], row['delay'], reference['duration'], False, row['later'], False): row
            for row in reference['cases']}


def verify_solo_phase(row, reference):
    if row['cartridge_sha256'] != reference['cartridge_sha256']:
        raise ValueError('solo pitch phase used a different input cartridge')
    observed = [pitch for _, pitch in row['pitch_writes']]
    expected = [pitch for _, pitch in reference['pitch_writes']]
    if observed != expected:
        raise ValueError(f'ordered solo pitches at tempo {row["tempo"]}, delay {row["delay"]}, '
                         f'later={row["later"]}: expected {expected}, observed {observed}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=lambda path: Path(path).resolve())
    parser.add_argument('images', type=lambda path: Path(path).resolve())
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--tempo', type=int, default=96)
    parser.add_argument('--delay', type=int, action='append')
    parser.add_argument('--duration', type=int, action='append')
    parser.add_argument('--paired', action='store_true')
    parser.add_argument('--later', action='store_true')
    parser.add_argument('--downward', action='store_true')
    parser.add_argument('--tie-at', type=int, help='place a tie after this many of the 48 score ticks')
    parser.add_argument('--envelope', action='store_true', help='precede the note with a rising F1 envelope')
    verification = parser.add_mutually_exclusive_group()
    verification.add_argument('--verify-short', action='store_true',
                              help='check the four short-slide witnesses against pinned original observations')
    verification.add_argument('--verify-solo-phase', action='store_true',
                              help='check the ordered SGB1 solo slide register values')
    args = parser.parse_args()
    delays = args.delay if args.delay is not None else (0, 1, 6)
    durations = args.duration if args.duration is not None else (1, 2, 16)
    if not 1 <= args.tempo <= 255 or any(not 0 <= v <= 255 for v in (*delays, *durations)):
        parser.error('specify a nonzero byte tempo and byte-sized delay and duration')
    if args.tie_at is not None and not 1 <= args.tie_at < 48:
        parser.error('--tie-at must be between 1 and 47')
    if args.envelope and args.downward:
        parser.error('--envelope has a fixed rising envelope and cannot use --downward')
    if (args.verify_short or args.verify_solo_phase) and (
            args.tempo != 96 or args.delay is not None or args.duration is not None or args.paired
            or args.later or args.downward or args.tie_at or args.envelope):
        parser.error('verification selects its own authored witnesses')
    if args.verify_solo_phase and (args.model != 'sgb1' or args.original):
        parser.error('--verify-solo-phase checks replacement SGB1 images')
    if args.output.exists():
        parser.error('output must be a new file')
    cases = [(args.tempo, delay, duration, args.paired, args.later, args.downward)
             for delay in delays for duration in durations]
    if args.verify_short:
        cases = SHORT_SLIDE_CASES
    elif args.verify_solo_phase:
        phase_reference = solo_phase_cases(json.loads(SOLO_PHASE_REFERENCE.read_text()))
        cases = tuple(phase_reference)
    with ThreadPoolExecutor(2) as pool:
        data = list(pool.map(lambda case: measure(args.trace, args.images, args.model, args.original, case,
                                                 tie_at=args.tie_at, envelope=args.envelope), cases))
    failures = []
    if args.verify_short:
        reference = json.loads(SHORT_SLIDE_REFERENCE.read_text())
        for row in data:
            try:
                verify_short_slide(row, reference)
            except ValueError as error:
                failures.append(str(error))
    elif args.verify_solo_phase:
        for case, row in zip(cases, data, strict=True):
            try:
                verify_solo_phase(row, phase_reference[case])
            except ValueError as error:
                failures.append(str(error))
    with args.output.open('x') as output:
        json.dump({'format': 'gbb-sgb-pitch-slide-clock-v1', 'cases': data, 'failures': failures},
                  output, indent=2)
        output.write('\n')
    for row in data:
        writes = row['pitch_writes']
        print(args.model, row['delay'], row['duration'], writes[:3], writes[-1:])
    if failures:
        raise SystemExit('\n'.join(failures))


if __name__ == '__main__':
    main()
