#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify uploaded one-tick gates against observations of authored scores."""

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


CASES = {
    'one-next': (1, 2, 7, 0xA4),
    'one-next-long': (1, 8, 7, 0xA4),
    'one-next-low-articulation': (1, 8, 0, 0xA4),
    'two-next': (2, 1, 7, 0xA4),
    'three-next': (3, 1, 7, 0xA4),
    'one-rest': (1, 2, 7, 0xC8),
    'one-tie-to-rest': (1, 8, 7, 0xC8),
    'two-tie-to-rest': (2, 8, 7, 0xC8),
}
FORMAT = 'gbb-sgb-short-score-gates-v1'
REFERENCE = (Path(__file__).resolve().parents[1] /
             'tests/fixtures/sgb/portable/short-score-gates.json')


def build(case, tracks):
    duration, following, articulation, event = CASES[case]
    score = bytearray(0x160)
    for offset, pointer in ((0, 0x2B20), (0x20, 0x2B40), (0x44, 0x2B60)):
        struct.pack_into('<H', score, offset, pointer)
    if tracks == 'paired':
        struct.pack_into('<H', score, 0x46, 0x2C00)
    peer = bytes((0xE0, 2, 0xE1, 16, 0xED, 64, 0xE5, 160, 0xE7, 128, 112, 0x7F, 0xA0, 0))
    score[0x100:0x100 + len(peer)] = peer
    track = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, 128, 1, 0x7F,
                   *([0x99] * 8), duration, articulation << 4 | 15, 0x98, following, 0x7F, event))
    if event == 0xC8:
        track += bytes((2, 0x7F, 0xC9))
    score[0x60:0x60 + len(track)] = track
    return build_cartridge((payload(((0x2B00, score),)),), ((35, b'\x41\0\0\0\1', None),))


def measure(trace, images, model, tracks, case, *, original):
    program = images / f'{model}.program.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    ipl = images / 'spc700.rom'
    contents = build(case, tracks)
    with TemporaryDirectory(prefix='gbb-sgb-short-gates-') as name:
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
        result = subprocess.run(command, capture_output=True, timeout=180, check=False)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'{model}/{tracks}/{case}: incomplete trace: {result.stderr[-500:]!r}')
        notes = [event for event in observe(dsp) if event[1] & 4]
        pitches = [values[2] for _, _, values in notes]
        expected = [1132] * 8 + [1068] + ([2140] if CASES[case][3] == 0xA4 else [])
        if pitches != expected:
            raise ValueError(f'{model}/{tracks}/{case}: key-on pitches {pitches}, expected {expected}')
        masks = [mask for _, mask, _ in notes]
        if masks != [12 if tracks == 'paired' else 4] + [4] * (len(notes) - 1):
            raise ValueError(f'{model}/{tracks}/{case}: unexpected key-on masks {masks}')
        onset = notes[8][0]
        with dsp.open() as stream:
            releases = [(int(row['spc_cycle']) - onset, int(row['value'])) for row in csv.DictReader(stream)
                        if row['kind'] == 'D' and int(row['address']) == 0x5C
                        and int(row['value']) & 4 and int(row['spc_cycle']) > onset]
        if not releases:
            raise ValueError(f'{model}/{tracks}/{case}: no release for the measured notes')
    return {'cartridge_sha256': hashlib.sha256(contents).hexdigest(),
            'images_sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                              for image in (program, boot, ipl)},
            'onsets_spc_clocks': [clock - onset for clock, _, _ in notes[8:]],
            'keyoffs_spc_clocks_and_masks': releases[:6]}


def verify(actual, reference):
    if actual['cartridge_sha256'] != reference['cartridge_sha256']:
        raise ValueError('cartridge differs from the original witness')
    onsets, expected_onsets = actual['onsets_spc_clocks'], reference['onsets_spc_clocks']
    if any(abs(a - b) > TIMER_PULSE for a, b in zip(onsets, expected_onsets, strict=True)):
        raise ValueError(f'key-on interval differs by more than one timer period: {onsets}')
    keyoff = actual['keyoffs_spc_clocks_and_masks'][0][0]
    expected_keyoff = reference['keyoffs_spc_clocks_and_masks'][0][0]
    # The gate's relation to the next onset must agree even if the absolute
    # phase differs. The longer control intentionally releases before KON.
    if len(onsets) > 1 and (keyoff < onsets[1]) != (expected_keyoff < expected_onsets[1]):
        raise ValueError(f'key-off on the wrong side of the successor key-on: {keyoff}, {onsets[1]}')
    if abs(keyoff - expected_keyoff) > TIMER_PULSE:
        raise ValueError(f'first key-off differs by more than one timer period: {keyoff}, expected {expected_keyoff}')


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
        parser.error('incompatible short gate reference')
    cases = [(model, tracks, case) for model in ('sgb1', 'sgb2')
             for tracks in ('solo', 'paired') for case in CASES]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(lambda case: measure(args.trace, args.images, *case, original=args.original),
                             cases))
    reports = {'/'.join(case): row for case, row in zip(cases, rows, strict=True)}
    failures = {}
    if reference:
        for label, row in reports.items():
            try:
                verify(row, reference['cases'][label])
            except ValueError as error:
                failures[label] = str(error)
    report = {'format': FORMAT, 'original': args.original, 'cases': reports}
    if reference:
        report['failures'] = failures
    with args.output.open('x') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    print(f'{len(rows) - len(failures)}/{len(rows)} short-score gate checks')
    if failures:
        raise SystemExit('\n'.join(f'{label}: {error}' for label, error in failures.items()))


if __name__ == '__main__':
    main()
