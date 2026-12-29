#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify attached and detached F9 commands on tie and rest events."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_slide_context_fixture import CASES, OVERLAP_CASES, RELEASE_CASES, build
from check_sgb_portable_duet import observe

REFERENCE = (Path(__file__).resolve().parents[1] /
             'tests/fixtures/sgb/portable/pitch-slide-context.json')
SCORE_TICK_WINDOW = 5462  # 2,048 SPC clocks per pulse, 96/256 score ticks per pulse.


def measure(trace, images, model, case, paired, *, original=False, contents=None):
    program = images / f'{model}.program.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    ipl = images / 'spc700.rom'
    if contents is None:
        if original or not (images / 'manifest.json').exists():
            contents = build(case, paired=paired)
        else:
            tracks = 'paired' if paired else 'solo'
            contents = (images / f'uploaded-music-slide-context-{tracks}-{case}.gb').read_bytes()
    with TemporaryDirectory(prefix='gbb-sgb-slide-context-') as name:
        work = Path(name)
        cart, inputs, output = (work / f for f in ('score.gb', 'input.txt', 'dsp.csv'))
        cart.write_bytes(contents)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', cart, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '10400000' if original else '3300000', '--sound-event-trace-output', output]
        result = subprocess.run(command, capture_output=True, timeout=300, check=False)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'{model}/{case}: incomplete trace: {result.stderr[-500:]!r}')
        keys = [event for event in observe(output) if event[1] & 12]
        lead = [tick for tick, mask, _ in keys if mask & 4]
        writes = []
        releases = []
        if len(lead) == 2:
            low = 0
            with output.open() as stream:
                for row in csv.DictReader(stream):
                    if row['kind'] != 'D':
                        continue
                    tick, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
                    if not lead[0] < tick < lead[1] - 3000:
                        continue
                    if address == 0x22:
                        low = value
                    elif address == 0x23:
                        writes.append([tick - lead[0], low | value << 8])
                    elif address == 0x5c and value & 4:
                        releases.append(tick - lead[0])
    return {'model': model, 'paired': paired, 'case': case, 'keyons': keys,
            'pitch_writes': writes, 'keyoffs': releases,
            'cartridge_sha256': hashlib.sha256(contents).hexdigest(),
            'images_sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                              for image in (program, boot, ipl)}}


def identity(row):
    return row['model'], row['paired'], row['case']


def key_states(row):
    return [(mask, {str(voice): pitch for voice, pitch in notes.items()})
            for _, mask, notes in row['keyons']]


def verify(row, reference):
    if row['cartridge_sha256'] != reference['cartridge_sha256']:
        raise ValueError('cartridge differs from the original witness')
    if key_states(row) != key_states(reference):
        raise ValueError(f'key-on state differs: {row["keyons"]}')
    observed = row['pitch_writes']
    first, last = reference['first_pitch'], reference['last_pitch']
    if row['case'] in OVERLAP_CASES:
        index = 0
        for expected_tick, target in reference['overlap_targets']:
            for index in range(index, len(observed)):
                tick, value = observed[index]
                if value == target and abs(tick - expected_tick) <= 2 * SCORE_TICK_WINDOW:
                    index += 1
                    break
            else:
                raise ValueError(f'ordered target {target} near {expected_tick} missing: {observed}')
        if not observed or observed[-1][1] != last[1]:
            raise ValueError(f'wrong final pitch: {observed}')
        return
    if row['case'] in RELEASE_CASES:
        keyoffs = row['keyoffs']
        # A release still has to occur early enough for the subsequent
        # pitch writes to be evidence of an advancing keyed-off voice.
        if (not keyoffs or not observed or observed[-1][1] != last[1]
                or abs(observed[-1][0] - last[0]) > 2 * SCORE_TICK_WINDOW
                or abs(keyoffs[0] - reference['first_keyoff']) > 2 * SCORE_TICK_WINDOW
                or not any(tick >= keyoffs[0] + SCORE_TICK_WINDOW for tick, _ in observed)):
            raise ValueError(f'pitch did not finish during release: {keyoffs}, {observed}')
        return
    if row['case'].startswith('vibrato'):
        # Compare the sustained bands and the allowed excursion while a
        # slide is being prepared. The wave shape has separate coverage.
        pitch = key_states(reference)[0][1]['2']
        target = reference['late_pitch']
        early = [value for tick, value in observed if 40000 <= tick < 60000]
        late = [value for tick, value in observed if 134000 <= tick < 170000]
        if (len(early) < 4 or len(late) < 4
                or any(not pitch - 100 <= value <= target + 100 for _, value in observed)
                or any(abs(value - pitch) > 100 for value in early)
                or any(abs(value - target) > 100 for value in late)):
            raise ValueError(f'continuation disturbed the uploaded instrument vibrato: {observed}')
        return
    if first is None:
        if observed:
            raise ValueError('a detached or stationary slide changed pitch')
        return
    expected_target = last[1]
    pitches = [pitch for _, pitch in observed]
    if (len(pitches) < 2 or pitches != sorted(set(pitches)) or pitches[-1] != expected_target
            or abs(observed[0][0] - first[0]) > SCORE_TICK_WINDOW
            or abs(observed[-1][0] - last[0]) > SCORE_TICK_WINDOW):
        raise ValueError(f'wrong continuation trajectory: {observed}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--jobs', type=int, default=2)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--release', action='store_true', help='observe active ramps after key-off')
    selection.add_argument('--overlap', action='store_true', help='observe new attachments during an active ramp')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--original', action='store_true')
    modes.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    cases = OVERLAP_CASES if args.overlap else RELEASE_CASES if args.release else CASES
    tasks = [(model, case, paired) for model in ('sgb1', 'sgb2')
             for paired in (False, True) for case in cases]
    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        proofs = [executor.submit(measure, args.trace, args.images, *task, original=args.original)
                  for task in tasks]
        rows = [proof.result() for proof in proofs]
    failures = []
    if args.verify:
        expected = json.loads(REFERENCE.read_text())
        reference = {identity(row): row for row in expected['cases'] if row['case'] in cases}
        if expected['format'] != 'gbb-sgb-slide-context-v1' or reference.keys() != {identity(row) for row in rows}:
            raise ValueError('missing or invalid continuation reference')
        for row in rows:
            try:
                verify(row, reference[identity(row)])
            except ValueError as error:
                failures.append(f'{identity(row)}: {error}')
    args.report.write_text(json.dumps({'cases': rows, 'failures': failures}, indent=2) + '\n')
    for failure in failures:
        print(failure)
    print(f'{len(rows) - len(failures)}/{len(rows)} continuation-slide cases')
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
