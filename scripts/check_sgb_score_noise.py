#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe DSP noise selection with independently authored uploaded instruments."""

import argparse
import concurrent.futures
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from build_sgb_noise_fixture import CASES, build


REFERENCE = (Path(__file__).resolve().parents[1] /
             'tests/fixtures/sgb/portable/uploaded-noise.json')
PAIRED_RATE_CASES = ('paired-switch', 'paired-rates')


def observe(path):
    registers = bytearray(128)
    onsets = []
    writes = []
    pending = None
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            tick = int(row['spc_cycle'])
            if address in (0x3d, 0x4c, 0x6c):
                writes.append([tick, address, value])
            if address == 0x6c and pending is not None:
                delay = tick - pending['tick']
                if delay <= 512:
                    pending['rate_after_key'] = value & 31
                    pending['rate_write_delay'] = delay
                pending = None
            if address == 0x4c and value in (4, 8, 12):
                keys = [voice for voice in range(8) if value & (1 << voice)]
                pending = {
                    'tick': tick,
                    'keys': value, 'noise_mask': registers[0x3d],
                    'noise_rate': registers[0x6c] & 31,
                    'rate_after_key': registers[0x6c] & 31,
                    'pitches': [registers[16 * voice + 2] | (registers[16 * voice + 3] << 8)
                                for voice in keys],
                    'sources': [registers[16 * voice + 4] for voice in keys],
                }
                onsets.append(pending)
    return {'onsets': onsets, 'writes': writes}


def run(trace, images, scratch, model, case, *, original):
    program = images / f'{model}.program.rom'
    boot = images / f'{model}.boot.rom'
    if model == 'sgb1' and not boot.exists():
        boot = images / 'sgb.boot.rom'
    ipl = images / 'spc700.rom'
    cart = scratch / f'{case}.gb'
    output = scratch / f'{model}-{case}.csv'
    command = [trace, program, ipl, f'--sync-gb-{model}', cart, boot,
               '--native-gb-input', '--input-script', scratch / 'input.txt',
               '--ppu-dma-timing', '--fractional-apu-sync', '--host-bus-timing',
               '--instruction-limit', '10400000' if original else '3300000',
               '--sound-event-trace-output', output]
    result = subprocess.run(command, capture_output=True, timeout=180, check=False)
    if result.returncode != 4 or b'SNES CPU trace reached instruction bound' not in result.stderr:
        raise ValueError(f'{model}/{case} did not reach observation bound: {result.stderr[-500:]!r}')
    return {**observe(output), 'sha256': {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (cart, program, boot, ipl)}}


def observable_onsets(entry):
    return [{key: value for key, value in onset.items() if key not in ('tick', 'rate_write_delay')}
            for onset in entry['onsets']]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--jobs', type=int, default=2)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--original', action='store_true', help='use a longer bound for a local retail image')
    modes.add_argument('--verify', action='store_true', help='check the pinned original DSP observations')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='gbb-sgb-noise-') as name:
        scratch = Path(name)
        (scratch / 'input.txt').write_text('GBB SGB input v1\n0 none\n')
        for case in CASES:
            if args.original:
                data = build(case)
            else:
                data = (args.images / f'uploaded-music-noise-{case}.gb').read_bytes()
            (scratch / f'{case}.gb').write_bytes(data)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
            pending = {f'{model}-{case}': executor.submit(run, args.trace, args.images, scratch,
                                                          model, case, original=args.original)
                       for model in ('sgb1', 'sgb2') for case in CASES}
            observed = {key: result.result() for key, result in pending.items()}
    args.report.write_text(json.dumps(observed, indent=2) + '\n')
    if args.verify:
        reference = json.loads(REFERENCE.read_text())
        if reference['format'] != 'gbb-sgb-uploaded-noise-v1' or reference['cases'].keys() != observed.keys():
            raise ValueError('invalid uploaded noise reference inventory')
        expected_delay = reference['paired_rate_write_delay']
        errors = []
        for key, result in observed.items():
            fixture = reference['cases'][key]
            case = key.split('-', 1)[1]
            cart = case + '.gb'
            if result['sha256'][cart] != fixture['sha256'][cart] or observable_onsets(result) != fixture['onsets']:
                errors.append(f'{key}: different cartridge hash or DSP onset state')
                continue
            if case not in PAIRED_RATE_CASES:
                continue
            delays = [onset.get('rate_write_delay') for onset in result['onsets']]
            if any(delay != expected_delay for delay in delays):
                errors.append(f'{key}: expected {expected_delay} SPC clocks, observed {delays}')
        if errors:
            print('\n'.join(errors))
            return 1
    print(f'{len(observed)} SGB uploaded instrument noise observations recorded')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
