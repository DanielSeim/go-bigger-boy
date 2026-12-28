#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that a pattern ends its pan fade and retains the reached balance."""

import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import assets, payload


CASES = ('hold', 'no-fade', 'cancel', 'tail', 'tail-set')
PITCHES = (1068, 1132, 1200, 1272)


def build(first_paired, next_paired, case):
    score = bytearray(256)
    struct.pack_into('<4H', score, 0, 0x2B10, 0x2B10, 0x2B10, 0)
    struct.pack_into('<3H', score, 0x10, 0x2B20, 0x2B30, 0)
    struct.pack_into('<2H', score, 0x24, 0x2B50, 0x2B68 if first_paired else 0)
    struct.pack_into('<2H', score, 0x34, 0x2B80, 0x2BA0 if next_paired else 0)

    start = (0xE0, 2, 0xE5, 224, 0xED, 224, 0xE7, 96, 0xE1, 0, 8, 127, 0x98)
    fade = (0xE2, 24, 20)
    live = fade if case in ('hold', 'cancel') else ()
    tail = {'tail': fade, 'tail-set': (*fade, 0xE1, 5)}.get(case, ())
    cancel = (0xE1, 5, 0xE2, 0, 20) if case == 'cancel' else ()
    tracks = ((*start, *live, 0x99, *tail, 0),
              (0xE0, 2, 0xED, 100, 16, 127, 0xA0, 0),
              (*cancel, 48, 127, 0x9A, 16, 127, 0x9B, 0),
              (0xE0, 2, 0xED, 100, 48, 127, 0xA1, 16, 127, 0xA2, 0))
    for offset, track in zip((0x50, 0x68, 0x80, 0xA0), tracks, strict=True):
        score[offset:offset + len(track)] = bytes(track)
    return build_cartridge((payload(((0x2B00, score),)),
                            payload(assets(descriptor=(2, 255, 224, 184, 2, 176)))),
                           ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))


def observe(path):
    notes, writes, dsp = [], [], {}
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
            dsp[address] = value
            if address == 0x21:
                gains = (dsp.get(0x20, 0), value)
                if not writes or gains != writes[-1][1:]:
                    writes.append((time, *gains))
            if address == 0x4C and value & 4 and dsp.get(0x24) == 2:
                pitch = dsp[0x22] | dsp[0x23] << 8
                notes.append((time, pitch, dsp[0x20], dsp[0x21]))
    if len(notes) != 4 or any(abs(pitch * PITCHES[0] - notes[0][1] * expected) >
                              8 * notes[0][1]
                              for (_, pitch, _, _), expected in zip(notes, PITCHES)):
        raise ValueError(f'wrong uploaded pitches across the pattern boundary: {notes}')
    onset, finish = notes[2][0], notes[3][0]
    return {'notes': [(time - onset, pitch, left, right) for time, pitch, left, right in notes],
            'changes_between_returning_notes': [(time - onset, left, right)
                                                for time, left, right in writes
                                                if onset < time < finish]}


def run(trace, images, model, original, first_paired, next_paired, case):
    image = build(first_paired, next_paired, case)
    boot_name = 'sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom'
    program, boot, ipl = (images / name for name in
                          (f'{model}.program.rom', boot_name, 'spc700.rom'))
    with TemporaryDirectory(prefix='gbb-sgb-pan-boundary-') as name:
        work = Path(name)
        game, inputs, events = (work / filename for filename in ('score.gb', 'input.txt', 'dsp.csv'))
        game.write_bytes(image)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '10500000' if original else '2700000', '--sound-event-trace-output', events]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=360)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr + result.stdout:
            raise ValueError(f'{model}, {case}: trace did not reach its instruction bound')
        observed = observe(events)
    return {'case': case, 'first_paired': first_paired, 'next_paired': next_paired,
            'cartridge_sha256': hashlib.sha256(image).hexdigest(),
            'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in (program, boot, ipl)}, **observed}


def verify(report):
    first, second, before, after = [tuple(row[2:]) for row in report['notes']]
    left, right = before
    valid_start = first[0] == second[0] == 0 and first[1] > 0 and abs(first[1] - second[1]) <= 1
    if report['case'] in ('no-fade', 'tail'):
        correctly_panned = before == first
    elif report['case'] == 'hold':
        correctly_panned = 16 <= left < right < first[1]
    else:
        correctly_panned = 0 < left < 16 and left < right < first[1]
    if (not valid_start or not correctly_panned or before != after or
            report['changes_between_returning_notes']):
        raise ValueError(f'{report["case"]}: expected a held balance, got {report["notes"]} '
                         f'and {report["changes_between_returning_notes"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--case', choices=CASES, action='append')
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    try:
        reports = [run(args.trace.resolve(), args.images.resolve(), args.model, args.original,
                       first, next_pattern, case)
                   for first, next_pattern, case in itertools.product((False, True), (False, True),
                                                                        args.case or CASES)]
        with args.output.open('x') as stream:
            json.dump({'schema': 'gbb-sgb-pan-boundary-v1', 'model': args.model,
                       'original': args.original, 'cases': reports}, stream, indent=2)
            stream.write('\n')
        if args.verify:
            for report in reports:
                verify(report)
        print(f'{args.model}: {len(reports)} pattern boundary observations')
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB pan boundary probe: {error}\n')


if __name__ == '__main__':
    main()
