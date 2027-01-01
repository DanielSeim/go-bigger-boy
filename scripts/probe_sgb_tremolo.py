#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare DSP gain write timing for an authored Super Game Boy tremolo score."""

import argparse
from bisect import bisect_right
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import bank, payload


# The first five notes change only the delay. The remaining notes vary
# rate and depth, then explicitly disable the modulation before key-on.
MODULATIONS = ((0, 48, 176), (1, 48, 176), (2, 48, 176), (4, 48, 176),
               (8, 48, 176), (4, 24, 176), (4, 80, 112), None)
TIMER_PULSE = 2048
RESIDENT_SQUARE_SOURCES = (0, 2, 0x26)
SEED_REFERENCE = (Path(__file__).resolve().parents[1] /
                  'tests/fixtures/sgb/portable/tremolo-running-onset.json')


def fixture(tempo, paired):
    score = bytearray(bank(echo=False))
    first = bytearray((0xE0, 2, 0xE1, 10, 0xE5, 200, 0xED, 192, 0xE7, tempo))
    for note, effect in enumerate(MODULATIONS):
        first.extend((0xEB, *effect) if effect else (0xEC,))
        first.extend((36, 127, 0x98 + note) if note == 0 else (0x98 + note,))
    first.extend((4, 0xC9, 0))
    score[0x60:0x90] = bytes(48)
    struct.pack_into('<H', score, 0x24, 0x2C00)
    score.extend(first)
    if paired:
        # A held voice crosses all lead notes without a shared KON after
        # the first event. It plays another pitch and has no modulation.
        struct.pack_into('<H', score, 0x26, 0x2C00 + len(first))
        score.extend((0xE0, 2, 0xE1, 20, 0xED, 64, 127, 127, 0x90,
                      0xC8, 0xC8, 0))
    return build_cartridge((payload(((0x2B00, score),)),),
                           ((35, bytes((0x41, 0, 0, 0, 1)), None),))


def gain_events(path):
    registers, notes, writes = {}, [], []
    previous = -1
    with path.open() as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ['kind', 'master_clock', 'spc_cycle', 'pcm_sample', 'address', 'value']:
            raise ValueError('incompatible DSP trace header')
        for count, row in enumerate(reader, 1):
            if count > 32768:
                raise ValueError('DSP trace exceeds its row bound')
            if row['kind'] != 'D':
                continue
            clock, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
            if clock < previous or not 0 <= address < 128 or not 0 <= value < 256:
                raise ValueError('invalid or unordered DSP event')
            previous = clock
            registers[address] = value
            if address == 0x20:
                writes.append((clock, value))
            if address == 0x4C and value & 4 and registers.get(0x24) in RESIDENT_SQUARE_SOURCES:
                if not {0x20, 0x22, 0x23} <= registers.keys():
                    raise ValueError('key-on lacks a complete pitch or gain')
                notes.append((clock, registers[0x22] | registers[0x23] << 8, registers[0x20]))
    notes = notes[-len(MODULATIONS):]
    if len(notes) != len(MODULATIONS) or any(b[1] <= a[1] for a, b in zip(notes, notes[1:])):
        raise ValueError(f'not a complete eight-note tremolo score: {notes}')
    if previous < notes[-1][0] + 24000:
        raise ValueError('trace did not cover the steady control')
    result = []
    for index, (on, pitch, key_gain) in enumerate(notes):
        # End early enough to exclude gain setup for the next key-on.
        end = notes[index + 1][0] - 5000 if index + 1 < len(notes) else on + 24000
        gain = [(tick - on, value) for tick, value in writes if on < tick < end]
        changes = [tick for tick, value in gain if value != key_gain]
        levels = [key_gain] + [value for _, value in gain]
        trough, peak = min(levels), max(levels)
        edges = [tick for (tick, level), (_, following) in zip(gain, gain[1:])
                 if 2 * level >= peak + trough > 2 * following]
        result.append({'pitch': pitch, 'key_gain': key_gain, 'first_write': gain[0][0] if gain else None,
                       'first_change': changes[0] if changes else None, 'range': [trough, peak],
                       'falling_midpoints': edges, 'first_writes': gain[:24], 'write_count': len(gain)})
    return result


def compare_timing(expected, actual, *, check_key_gain=False):
    measurements, errors = [], []
    for index, (effect, ref, test) in enumerate(zip(MODULATIONS, expected, actual, strict=True)):
        if abs(ref['pitch'] - test['pitch']) * 100 > ref['pitch']:
            raise ValueError('the reference and candidate runs contain different authored pitches')
        if check_key_gain and ref['key_gain'] != test['key_gain']:
            errors.append(f'note {index + 1} key-on gain {test["key_gain"]} differs from {ref["key_gain"]}')
        if effect is None:
            if any(note['write_count'] for note in (ref, test)):
                errors.append('gain writes continued after EC')
            continue
        if any(note['first_write'] is None or note['first_change'] is None or not note['falling_midpoints']
               for note in (ref, test)):
            errors.append(f'note {index + 1} has no complete modulation')
            continue
        offset = test['first_write'] - ref['first_write']
        # A zero-delay first note includes the initial timer/voice setup
        # phase. The subsequent pitched notes isolate the delay counter.
        if effect[0] and abs(offset) > TIMER_PULSE:
            errors.append(f'note {index + 1} first gain write differs by {offset} SPC clocks')
        measurements.append({'note': index + 1, 'delay': effect[0], 'first_write_offset': offset,
                             'first_change_offset': test['first_change'] - ref['first_change']})
    return measurements, errors


def load_reference(path, identity):
    saved = json.loads(path.read_text())
    if saved.get('format') != 'gbb-sgb-tremolo-v1':
        raise ValueError('incompatible tremolo reference format')
    matches = [row for row in saved.get('observations', [saved])
               if all(row.get(key) == value for key, value in identity.items())]
    if len(matches) != 1:
        raise ValueError('saved reference used a different tremolo score or board')
    return matches[0]['reference']


def gain_error(expected, actual, *, stop):
    """Compare held DSP gain on the same elapsed-clock sample grid."""
    ticks = range(0, stop, 512)

    def held_gains(note):
        times = [time for time, _ in note['first_writes']]
        gains = [note['key_gain'], *(gain for _, gain in note['first_writes'])]
        return (gains[bisect_right(times, time)] for time in ticks)

    error = sum(abs(a - b) for a, b in zip(held_gains(expected), held_gains(actual), strict=True))
    return error / len(ticks)


def compare_running_onset(identity, expected, actual):
    reference = json.loads(SEED_REFERENCE.read_text())
    if reference['format'] != 'gbb-sgb-tremolo-running-onset-v1':
        raise ValueError('incompatible running-onset observations')
    matches = [case for case in reference['cases']
               if all(case.get(key) == value for key, value in identity.items())]
    if len(matches) != 1:
        raise ValueError('running-onset reference used a different cartridge or board')
    saved = matches[0]
    if saved['key_gain'] != expected['key_gain']:
        raise ValueError('the onset and delay reference disagree on the initial gain')
    if actual['key_gain'] != saved['key_gain'] or not actual['first_writes']:
        raise ValueError('the zero-delay onset has no comparable DSP gains')
    if min(saved['first_writes'][-1][0], actual['first_writes'][-1][0]) < saved['sample_until_spc_clocks']:
        raise ValueError('the timer trace ends before the complete comparison window')
    error = gain_error(saved, actual, stop=saved['sample_until_spc_clocks'])
    return {'mean_gain_error': error, 'maximum_mean_gain_error': saved['max_mean_error'],
            'sample_until_spc_clocks': saved['sample_until_spc_clocks']}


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
    return {'images_sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                              for image in (program, boot, ipl)}, 'notes': gain_events(events)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('reference', type=Path, help='caller-owned images or a saved observation report')
    parser.add_argument('candidate', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--tempo', type=int, default=96, choices=(77, 96, 192))
    parser.add_argument('--paired', action='store_true')
    parser.add_argument('--verify', action='store_true', help='require agreement within one timer pulse for nonzero delays')
    parser.add_argument('--key-gain', action='store_true',
                        help='also require exact observed key-on gains with --verify')
    parser.add_argument('--running-onset', action='store_true',
                        help='check the sampled gain after a zero-delay key-on')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        image = fixture(args.tempo, args.paired)
        identity = {'model': args.model, 'tempo': args.tempo, 'paired': args.paired,
                    'cartridge_sha256': hashlib.sha256(image).hexdigest()}
        trace = args.trace.resolve()
        with TemporaryDirectory(prefix='gbb-sgb-tremolo-') as name:
            work = Path(name)
            game, schedule = work / 'score.gb', work / 'input.txt'
            game.write_bytes(image)
            schedule.write_text('GBB SGB input v1\n0 none\n')
            if args.reference.is_file():
                expected = load_reference(args.reference, identity)
            else:
                expected = observe(trace, args.reference.resolve(), args.model, True, game, schedule, work / 'ref.csv')
            actual = observe(trace, args.candidate.resolve(), args.model, False, game, schedule, work / 'test.csv')
        timings, errors = compare_timing(expected['notes'], actual['notes'], check_key_gain=args.key_gain)
        running_onset = None
        if args.running_onset:
            running_onset = compare_running_onset(identity, expected['notes'][0], actual['notes'][0])
            if running_onset['mean_gain_error'] > running_onset['maximum_mean_gain_error']:
                errors.append('zero-delay running gain exceeds the pinned comparison window')
        with args.output.open('x') as stream:
            report = {'format': 'gbb-sgb-tremolo-v1', **identity, 'modulations': MODULATIONS,
                      'reference': expected, 'candidate': actual, 'timings': timings, 'errors': errors}
            if running_onset is not None:
                report['running_onset'] = running_onset
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if args.verify and errors:
            raise ValueError('\n'.join(errors))
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'tremolo timing probe failed: {error}\n')


if __name__ == '__main__':
    main()
