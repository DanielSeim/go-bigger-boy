#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the Commander speed cycle on both SGB boards."""

import argparse
from itertools import pairwise
import json
from pathlib import Path
import re
import subprocess


CONTROL = re.compile(r'^ICD_CONTROL clocks=(\d+) value=(\d+) gb_cycles=(\d+)$', re.M)
SEQUENCE = (0x20, 0x10, 0x10, 0x20, 0x20, 0x10)
DIVIDER = (4, 5, 7, 9)
FIELD_CLOCKS = {'ntsc': 357366, 'pal': 425568}
MASTER_HZ = {'ntsc': 21_477_273, 'pal': 21_281_370}
SGB2_OSCILLATOR_HZ = 20_971_520


def firmware_region(suite):
    return json.loads((suite / 'manifest.json').read_text())['region']


def input_script(path, fast, boot_field):
    events = [(0, 0x0800 if fast else 0), (boot_field + 6, 0)]
    # One deliberately timed-out prefix ahead of the four valid sequences.
    for offset, key in ((30, 0x20), (47, 0x10)):
        events += [(boot_field + offset, key), (boot_field + offset + 2, 0)]
    for repetition in range(4):
        for index, key in enumerate(SEQUENCE):
            frame = boot_field + 71 + repetition * 45 + index * 4
            events += [(frame, key), (frame + 2, 0)]
    path.write_text('GBB SNES pad v1\n' + ''.join(f'{at} {word:04X}\n' for at, word in events))


def observe(trace, suite, output, model, name, script=None, limit='7000000'):
    command = [trace, suite / f'{model}.program.rom', suite / 'spc700.rom',
               f'--sync-gb-{model}', suite / 'viewport.gb', suite / f'{model}.boot.rom',
               '--instruction-limit', limit, '--ppu-dma-timing',
               '--core-apu-engine', '--allow-unanchored-pcm', '--host-bus-timing', '--icd-control-trace']
    if script is not None:
        command.extend(('--snes-pad-script', script))
    capture = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
    (output / f'{name}.log').write_text(capture.stdout + capture.stderr)
    if capture.returncode != 4 or 'SNES CPU trace reached instruction bound' not in capture.stderr:
        raise ValueError(f'{name} did not reach the trace bound')
    return [tuple(map(int, event)) for event in CONTROL.findall(capture.stdout)]


def run(trace, suite, output, model, fast, region, release_clock):
    name = f'{model}-{"fast-enabled" if fast else "standard"}'
    script = output / f'{name}.txt'
    input_script(script, fast, release_clock // FIELD_CLOCKS[region])
    writes = observe(trace, suite, output, model, name, script)
    expected = [0, 0x81, 0x83, 0x82, 0x80 if fast else 0x81, 0x81 if fast else 0x83]
    if [value for _, value, _ in writes] != expected:
        raise ValueError(f'{name} unexpected speed changes: {writes}')
    master_hz = MASTER_HZ[region]
    oscillator = SGB2_OSCILLATOR_HZ if model == 'sgb2' else master_hz
    for (before, mode, gb_before), (after, _, gb_after) in pairwise(writes[1:]):
        cycles = (after - before) * oscillator // (master_hz * DIVIDER[mode & 3])
        if abs((gb_after - gb_before) - cycles) > 24:
            raise ValueError(f'{name} divider reset or lost elapsed clock: {writes}')
    return writes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    region = firmware_region(args.suite)
    runs = {}
    for model in ('sgb1', 'sgb2'):
        control = observe(args.trace, args.suite, args.output, model, f'{model}-cold', limit='1500000')
        if [value for _, value, _ in control] != [0, 0x81]:
            raise ValueError(f'{model} unexpected cold divider writes: {control}')
        release_clock = control[1][0]
        runs[model] = {
            'release_clock': release_clock,
            'standard': run(args.trace, args.suite, args.output, model, False, region, release_clock),
            'fast_enabled': run(args.trace, args.suite, args.output, model, True, region, release_clock),
        }
    (args.output / 'report.json').write_text(json.dumps(runs, indent=2) + '\n')
    print('Four SGB speed cycle checks passed')


if __name__ == '__main__':
    main()
