#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe FB voice-command handling in caller-owned SGB firmware."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from build_sgb_vendor_music_fixture import VOICE_OPCODE_PROBES, voice_opcode_probe
from check_sgb_portable_duet import observe


def run(trace, images, output, model, case):
    program = images / f'{model}.program.rom'
    ipl = images / 'spc700.rom'
    boot = images / ('sgb.boot.rom' if model == 'sgb1' else 'sgb2.boot.rom')
    cart = output / f'{case}.gb'
    events = output / f'{model}-{case}.csv'
    command = [trace, program, ipl, f'--sync-gb-{model}', cart, boot,
               '--instruction-limit', '10400000', '--ppu-dma-timing',
               '--input-script', output / 'input.txt', '--native-gb-input',
               '--fractional-apu-sync', '--host-bus-timing', '--sound-event-trace-output', events]
    capture = subprocess.run(command, capture_output=True, timeout=180, check=False)
    (output / f'{model}-{case}.log').write_bytes(capture.stdout + capture.stderr)
    if capture.returncode != 4 or b'SNES CPU trace reached instruction bound' not in capture.stderr:
        raise ValueError(f'{model}/{case} did not reach the trace bound')
    keyons = observe(events)
    pitches = (1068, 1132, 1200)
    paired = case.endswith('-paired')
    expected = [(12, {2: a, 3: b}) if paired else (4, {2: a})
                for a, b in zip(pitches, (2140, 2268, 2404))]
    if case.startswith('fb-'):
        expected = expected[:1]
    if [(mask, voices) for _, mask, voices in keyons] != expected:
        raise ValueError(f'{model}/{case} returned unexpected key-on sequence: {keyons}')
    return {'keyons': keyons, 'sha256': {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (cart, program, boot, ipl)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'input.txt').write_text('GBB SGB input v1\n0 none\n')
    for case in VOICE_OPCODE_PROBES:
        (args.output / f'{case}.gb').write_bytes(voice_opcode_probe(case))
    results = {f'{model}-{case}': run(args.trace, args.images, args.output, model, case)
               for model in ('sgb1', 'sgb2') for case in VOICE_OPCODE_PROBES}
    (args.output / 'report.json').write_text(json.dumps(results, indent=2) + '\n')
    print('Eight SGB reference voice-opcode observations reproduced')


if __name__ == '__main__':
    main()
