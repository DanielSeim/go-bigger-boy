#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare long authored SGB scores without storing licensed images or raw traces."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import LONG_SCORE_CASES, long_score
from check_sgb_portable_duet import observe


PITCHES = (1068, 1132, 1200, 1272, 1348, 1428, 1512, 1604, 1700, 1800, 1908, 2020)


def run(args):
    firmware = args.images / f'{args.model}.program.rom'
    boot = args.images / ('sgb.boot.rom' if args.original and args.model == 'sgb1'
                          else f'{args.model}.boot.rom')
    ipl = args.images / 'spc700.rom'
    with TemporaryDirectory(prefix='gbb-sgb-score-limits-') as name:
        work = Path(name)
        game, inputs, trace = work / 'score.gb', work / 'input.txt', work / 'events.csv'
        game.write_bytes(long_score(args.case))
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [args.trace, firmware, ipl, f'--sync-gb-{args.model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '12500000' if args.original else '7100000',
                   '--sound-event-trace-output', trace]
        if args.original and args.model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        if not args.original:
            ram = work / 'spc.ram'
            command.extend(('--apu-ram-output', ram))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'GBB trace exited with {result.returncode} before the observation bound')
        events = observe(trace)
        report = {'case': args.case, 'model': args.model, 'original': args.original,
                  'keyons': events, 'sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                                             for image in (game, firmware, boot, ipl)}}
        if not args.original:
            memory = ram.read_bytes()
            if len(memory) != 0x10000:
                raise ValueError('incomplete SPC RAM observation')
            report['player_state'] = {'read_budget': int.from_bytes(memory[0x28:0x2A], 'little'),
                                      'patterns': memory[0x45], 'events': memory[0x46],
                                      'status': memory[0xD6]}
    return report


def verify(report):
    patterns, notes = LONG_SCORE_CASES[report['case']]
    keyons = report['keyons']
    expected = [PITCHES[index % len(PITCHES)] for index in range(notes)] * patterns
    if report['case'] == 'notes-256-invalid':
        expected = []
    elif report['case'] == 'notes-upper-tie':
        expected[127] = PITCHES[0]
        expected = [pitch for index, pitch in enumerate(expected) if index not in (128, 129, 135, 136)]
    if len(keyons) != len(expected):
        raise ValueError(f'expected {len(expected)} key-ons, observed {len(keyons)}')
    for index, ((_, mask, pitches), pitch) in enumerate(zip(keyons, expected)):
        if mask != 4 or pitches.keys() != {2} or abs(pitches[2] - pitch) > 5:
            raise ValueError(f'key-on {index + 1} has voice mask {mask:#x} and pitches {pitches}')
    if report['case'] == 'notes-upper-tie':
        for before in (127, 132):
            interval = keyons[before + 1][0] - keyons[before][0]
            if not 48_800 <= interval <= 49_500:
                raise ValueError(f'two ties after key-on {before + 1} lasted {interval} clocks')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=lambda path: Path(path).resolve())
    parser.add_argument('images', type=lambda path: Path(path).resolve())
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--case', choices=LONG_SCORE_CASES, required=True)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--verify', action='store_true', help='require all notes, in pitch order')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        report = run(args)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if args.verify:
            verify(report)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB score limit probe failed: {error}\n')


if __name__ == '__main__':
    main()
