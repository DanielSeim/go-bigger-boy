#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify all resident SOUND voice groups with the GBB ICD and DSP trace."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess


SOLO_A = {3, 9, 0x0F, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1F, 0x20, 0x21, 0x2D}
PAIRED_B = {2, 4, 8, 9, 0x0A, 0x0C, 0x0D}
FOUR_VOICE_B = {3, 7, 0x17}


def expected(channel, index):
    if channel == 'a':
        return 0x80 if index in SOLO_A else 0xC0
    if index in FOUR_VOICE_B:
        return 0x33
    if index == 6:
        return 0x32
    return 0x30 if index in PAIRED_B else 0x20


def check(trace, suite, output, model, channel, last):
    rom = suite / 'all-effects.gb'
    program = suite / f'{model}.program.rom'
    keyboard = output / f'{channel}.input'
    files = output / f'{model}-{channel}'
    report = subprocess.run([
        str(trace), str(program), str(suite / 'spc700.rom'),
        f'--sync-gb-{model}', str(rom), str(suite / f'{model}.boot.rom'),
        '--instruction-limit', '11500000', '--ppu-dma-timing',
        '--native-gb-input', '--input-script', str(keyboard),
        '--fractional-apu-sync', '--host-bus-timing', '--sound-keys-only',
        '--sound-event-trace-output', str(files.with_suffix('.csv')),
    ], capture_output=True, text=True, timeout=300)
    log = report.stdout + report.stderr
    files.with_suffix('.log').write_text(log)
    if report.returncode != 4 or 'SNES CPU trace reached instruction bound' not in log:
        raise ValueError(f'{model} channel {channel}: incomplete host trace')
    with files.with_suffix('.csv').open() as stream:
        keys = [(int(row['pcm_sample']), int(row['value'])) for row in csv.DictReader(stream)
                if row['kind'] == 'D' and row['address'] == '76']
    packets = [(int(sample), int(a, 16), int(b, 16)) for sample, a, b in re.findall(
        r'PCM_sample=(\d+) packet= 41 (\w{2}) (\w{2}) 00 80 ', log)]
    if len(packets) != last:
        raise ValueError(f'{model} channel {channel}: expected {last} packets, saw {len(packets)}')
    masks, failures = {}, []
    for index, (sample, a, b) in enumerate(packets, 1):
        if (a, b) != ((index, 0x80) if channel == 'a' else (0x80, index)):
            raise ValueError(f'{model} channel {channel}: unexpected request {a:02x}/{b:02x}')
        actual = [value for time, value in keys if sample <= time < sample + 2048]
        want = expected(channel, index)
        masks[f'{index:02X}'] = actual
        if actual != [want]:
            failures.append(f'{model} {channel.upper()}{index:02X}: expected {want:02X}, got {actual}')
    return {'masks': masks, 'sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                      for path in (rom, program)}, 'failures': failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    results = {}
    for channel, button, last in (('a', 'right', 0x30), ('b', 'left', 0x19)):
        taps = [f'{75+index*16} {button}\n{78+index*16} none\n' for index in range(last)]
        (args.output / f'{channel}.input').write_text('GBB SGB input v1\n0 none\n' + ''.join(taps))
        for model in ('sgb1', 'sgb2'):
            results[f'{model}-{channel}'] = check(args.trace, args.suite, args.output, model, channel, last)
    (args.output / 'report.json').write_text(json.dumps(results, indent=2) + '\n')
    failures = [failure for result in results.values() for failure in result['failures']]
    for failure in failures:
        print(failure)
    print(f'{146 - len(failures)}/146 resident sound allocations passed')
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
