#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe DSP pitch at all fine-tune settings on an authored SGB note."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import assets, payload
from check_sgb_portable_duet import observe


NOTES = (0, 1, 12, 24, 36, 60)
TUNINGS = (0x0400, 0x0600)
REFERENCE = Path(__file__).resolve().parents[1] / 'tests/fixtures/sgb/portable/pitch-steps.json'


def build(note, tuning, transpose=0):
    score = bytearray(1024)
    struct.pack_into('<2H', score, 0, 0x2B10, 0)
    struct.pack_into('<2H', score, 0x10, 0x2B20, 0)
    struct.pack_into('<H', score, 0x24, 0x2B60)
    events = bytearray((0xE0, 2, 0xED, 224, 0xE5, 224, 0xE7, 96, 2, 127))
    if transpose:
        events.extend((0xEA, transpose & 255))
    for fine in range(256):
        events.extend((0xF4, fine, 0x80 + note))
    events.append(0)
    score[0x60:0x60 + len(events)] = events
    descriptor = (2, 255, 224, 184, tuning >> 8, tuning & 255)
    return build_cartridge((payload(((0x2B00, score),)), payload(assets(descriptor=descriptor))),
                           ((6, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))


def run(trace, images, model, original, note, tuning, transpose=0):
    image = build(note, tuning, transpose)
    boot_name = 'sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom'
    program, boot, ipl = (images / name for name in
                          (f'{model}.program.rom', boot_name, 'spc700.rom'))
    with TemporaryDirectory(prefix='gbb-sgb-pitch-steps-') as name:
        work = Path(name)
        game, inputs, events = (work / filename for filename in ('score.gb', 'input.txt', 'dsp.csv'))
        game.write_bytes(image)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '12500000' if original else '5500000', '--sound-event-trace-output', events]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
            raise ValueError(f'{model}, note {note}: trace stopped with {result.returncode}: {diagnostic}')
        observations = [voices[2] for _, mask, voices in observe(events) if mask == 4]
    if len(observations) != 256 or any(after < before for before, after in zip(observations, observations[1:])):
        raise ValueError(f'{model}, note {note}: expected all 256 ordered fine-tune observations')
    return {'note': note, 'tuning': tuning, 'values': observations,
            'cartridge_sha256': hashlib.sha256(image).hexdigest(),
            'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in (program, boot, ipl)},
            **({'transpose': transpose} if transpose else {})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--note', type=int, choices=range(72), metavar='0..71', action='append')
    parser.add_argument('--transpose', type=int, choices=range(-128, 128), metavar='-128..127', default=0)
    parser.add_argument('--verify', action='store_true', help='check the saved cross-board DSP observations')
    args = parser.parse_args()
    if args.verify and (args.original or args.transpose):
        parser.error('--verify uses the untransposed authored score on the replacement images')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        notes = args.note or NOTES
        reference = {}
        if args.verify:
            fixture = json.loads(REFERENCE.read_text())
            if fixture['schema'] != 'gbb-sgb-pitch-steps-v1':
                raise ValueError('unexpected saved observation format')
            reference = {(row['note'], row['tuning']): row for row in fixture['cases']}
            notes = args.note or sorted({note for note, _ in reference})
            if any((note, tuning) not in reference for note in notes for tuning in TUNINGS):
                raise ValueError('the requested notes are missing saved observations')
        cases = [run(args.trace.resolve(), args.images.resolve(), args.model, args.original, note, tuning,
                     args.transpose)
                 for note in notes for tuning in TUNINGS]
        failures = []
        if args.verify:
            for case in cases:
                note, tuning = case['note'], case['tuning']
                expected = reference[note, tuning]
                if expected['cartridge_sha256'] != case['cartridge_sha256']:
                    raise ValueError(f'note {note}, tuning {tuning:04X}: wrong cartridge hash')
                observed = case['values']
                errors = [abs(actual - value)
                          for actual, value in zip(observed, expected['values'], strict=True)]
                case['maximum_error'] = max(errors)
                case['absolute_error'] = sum(errors)
                # The neutral setting and low-note gate have exact evidence.
                # Interior interpolation has a small observed rounding error.
                if (errors[0] or max(errors) > expected['maximum_error'] or
                        sum(errors) > expected['absolute_error']):
                    failures.append(f'note {note}, tuning {tuning:04X}: '
                                    f'neutral error {errors[0]}, max {max(errors)}, sum {sum(errors)}')
        with args.output.open('x') as stream:
            json.dump({'schema': 'gbb-sgb-pitch-steps-v1', 'model': args.model,
                       'original': args.original, 'cases': cases, **({'failures': failures} if args.verify else {})},
                      stream, indent=2)
            stream.write('\n')
        if args.verify:
            for failure in failures:
                print(failure)
            print(f'{len(cases) - len(failures)}/{len(cases)} cases passed')
            return bool(failures)
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB pitch-step observation failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
