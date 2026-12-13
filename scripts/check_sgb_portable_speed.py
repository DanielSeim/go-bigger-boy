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


def input_script(path, fast):
    events = [(0, 0x0800 if fast else 0), (30, 0)]
    # One deliberately timed-out prefix ahead of the four valid sequences.
    events += [(49, 0x20), (51, 0), (66, 0x10), (68, 0)]
    for repetition in range(4):
        for index, key in enumerate(SEQUENCE):
            frame = 90 + repetition * 45 + index * 4
            events += [(frame, key), (frame + 2, 0)]
    path.write_text('GBB SNES pad v1\n' + ''.join(f'{at} {word:04X}\n' for at, word in events))


def run(trace, suite, output, model, fast):
    name = f'{model}-{"fast-enabled" if fast else "standard"}'
    script = output / f'{name}.txt'
    input_script(script, fast)
    command = [trace, suite / f'{model}.program.rom', suite / 'spc700.rom',
               f'--sync-gb-{model}', suite / 'viewport.gb', suite / f'{model}.boot.rom',
               '--instruction-limit', '5800000', '--ppu-dma-timing',
               '--snes-pad-script', script, '--core-apu-engine', '--allow-unanchored-pcm',
               '--host-bus-timing', '--icd-control-trace']
    capture = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
    (output / f'{name}.log').write_text(capture.stdout + capture.stderr)
    writes = [tuple(map(int, event)) for event in CONTROL.findall(capture.stdout)]
    if capture.returncode != 4 or 'SNES CPU trace reached instruction bound' not in capture.stderr:
        raise ValueError(f'{name} did not reach the trace bound')
    expected = [0, 0x81, 0x83, 0x82, 0x80 if fast else 0x81, 0x81 if fast else 0x83]
    if [value for _, value, _ in writes] != expected:
        raise ValueError(f'{name} unexpected speed changes: {writes}')
    for (before, mode, gb_before), (after, _, gb_after) in pairwise(writes[1:]):
        oscillator = 20_971_520 if model == 'sgb2' else 21_477_273
        cycles = (after - before) * oscillator // (21_477_273 * DIVIDER[mode & 3])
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
    runs = {model: {'standard': run(args.trace, args.suite, args.output, model, False),
                    'fast_enabled': run(args.trace, args.suite, args.output, model, True)}
            for model in ('sgb1', 'sgb2')}
    (args.output / 'report.json').write_text(json.dumps(runs, indent=2) + '\n')
    print('Four SGB speed cycle checks passed')


if __name__ == '__main__':
    main()
