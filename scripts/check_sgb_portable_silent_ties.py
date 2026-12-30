#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that ties after a rest leave the voice silent and continue playback."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import build_cartridge, payload
from check_sgb_portable_duet import observe
from probe_sgb_score_gates import TIMER_PULSE


FORMAT = 'gbb-sgb-silent-ties-v1'
REFERENCE = (Path(__file__).resolve().parents[1] /
             'tests/fixtures/sgb/portable/silent-ties.json')


def build(tracks, prior, next_event):
    score = bytearray(0x160)
    for offset, pointer in ((0, 0x2B20), (0x20, 0x2B40), (0x44, 0x2B60)):
        struct.pack_into('<H', score, offset, pointer)
    if tracks == 'paired':
        struct.pack_into('<H', score, 0x46, 0x2C00)
    setup = (0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, 128)
    peer = bytes((*setup, 112, 0x7F, 0xA0, 0))
    score[0x100:0x100 + len(peer)] = peer
    prefix = (8, 0x7F, 0x98) if prior else ()
    track = bytes((*setup, *prefix, 8, 0x7F, 0xC9, next_event, 0xA4, 0))
    score[0x60:0x60 + len(track)] = track
    return build_cartridge((payload(((0x2B00, score),)),), ((35, b'\x41\0\0\0\1', None),))


def measure(images, trace, model, tracks, prior, next_event, *, original):
    program = images / f'{model}.program.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    ipl = images / 'spc700.rom'
    contents = build(tracks, prior, next_event)
    with TemporaryDirectory(prefix='gbb-sgb-silent-ties-') as name:
        game, inputs, dsp = (Path(name) / file for file in ('score.gb', 'input.txt', 'dsp.csv'))
        game.write_bytes(contents)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '10500000' if original else '2800000', '--sound-event-trace-output', dsp,
                   '--sound-notes-only']
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=220, check=False)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'{model}/{tracks}: incomplete trace: {result.stderr[-500:]!r}')
        keys = [row for row in observe(dsp) if set(row[2]) & {2, 3}]
        onset = keys[0][0] if keys else 0
        closing = keys[-1][0] if keys else 0
        with dsp.open() as stream:
            releases = [int(row['spc_cycle']) - onset for row in csv.DictReader(stream)
                        if row['kind'] == 'D' and int(row['address']) == 0x5C
                        and int(row['value']) & 4 and onset < int(row['spc_cycle']) < closing]
    return {'cartridge_sha256': hashlib.sha256(contents).hexdigest(),
            'images_sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                              for image in (program, boot, ipl)},
            'keyons_spc_clocks': [[tick - onset, mask, {str(voice): pitch for voice, pitch in notes.items()}]
                                  for tick, mask, notes in keys],
            'keyoffs_before_final_note_spc_clocks': releases}


def verify(actual, reference, prior):
    if actual['cartridge_sha256'] != reference['cartridge_sha256']:
        raise ValueError('cartridge differs from the original witness')
    notes, expected = actual['keyons_spc_clocks'], reference['keyons_spc_clocks']
    if [row[1:] for row in notes] != [row[1:] for row in expected]:
        raise ValueError(f'key-on sequence differs: {notes}')
    if any(abs(a[0] - b[0]) > TIMER_PULSE for a, b in zip(notes, expected, strict=True)):
        raise ValueError(f'key-on spacing differs by more than one Timer 0 period: {notes}')
    releases = actual['keyoffs_before_final_note_spc_clocks']
    # A sounded lead note must be released before its eight-tick rest ends.
    # This leaves a separate silent interval through the following tie.
    if prior and (not releases or releases[0] >= notes[-1][0] // 2):
        raise ValueError(f'lead voice did not release before its silent continuation: {releases}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=lambda path: Path(path).resolve())
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--original', action='store_true', help='record caller-owned original firmware observations')
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('specify at least one job')
    if args.output.exists() or args.output.is_symlink():
        parser.error('output must be a new file')
    reference = None if args.original else json.loads(REFERENCE.read_text())
    if reference and reference['format'] != FORMAT:
        parser.error('incompatible silent tie reference')
    cases = [(model, tracks, prior, event) for model in ('sgb1', 'sgb2')
             for tracks in ('solo', 'paired') for prior in (False, True) for event in (0xC8, 0xC9)]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(lambda case: measure(args.images, args.trace, *case, original=args.original),
                             cases))
    reports = {}
    failures = {}
    for (model, tracks, prior, event), row in zip(cases, rows, strict=True):
        label = f'{model}/{tracks}/{"note" if prior else "opening"}/{"tie" if event == 0xC8 else "rest"}'
        reports[label] = row
        if reference:
            try:
                verify(row, reference['cases'][label], prior)
            except ValueError as error:
                failures[label] = str(error)
    report = {'format': FORMAT, 'original': args.original, 'cases': reports}
    if reference:
        report['failures'] = failures
    with args.output.open('x') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    print(f'{len(rows) - len(failures)}/{len(rows)} silent tie observations')
    if failures:
        raise SystemExit('\n'.join(f'{label}: {error}' for label, error in failures.items()))


if __name__ == '__main__':
    main()
