#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare DSP-visible echo command order using an authored two-voice score."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import compound_echo_score
from check_sgb_portable_duet import observe, verify_echo_chords


CASES = ('send', 'fade', 'send-fade', 'fade-send', 'active-fade-send')
ECHO_REGISTERS = {0x4D, 0x2C, 0x3C, 0x6C, 0x7D, 0x6D, 0x0D}


def reduce_writes(trace, onset):
    last = {}
    changes = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            cycle, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
            if address in ECHO_REGISTERS and last.get(address) != value:
                last[address] = value
                if -180000 < cycle - onset < 155000:
                    changes.append((cycle - onset, address, value))
    return changes


def run(args):
    model = args.model
    images = args.images.resolve()
    program = images / f'{model}.program.rom'
    boot = images / ('sgb.boot.rom' if args.original and model == 'sgb1' else f'{model}.boot.rom')
    ipl = images / 'spc700.rom'
    with TemporaryDirectory(prefix='gbb-sgb-echo-order-') as name:
        work = Path(name)
        game, inputs, trace = work / 'echo.gb', work / 'input.txt', work / 'events.csv'
        game.write_bytes(compound_echo_score(args.case))
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [args.trace.resolve(), program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '12500000' if args.original else '7100000', '--sound-event-trace-output', trace]
        if args.original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'GBB trace exited with {result.returncode} before the observation bound')
        keyons = observe(trace)
        _, second, _ = verify_echo_chords(keyons)
        return {'model': model, 'original': args.original, 'case': args.case, 'keyons': keyons,
                'echo_writes': reduce_writes(trace, second),
                'sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                           for image in (game, program, boot, ipl)}}


def verify(report):
    case = report['case']
    writes = report['echo_writes']
    early = {register: value for cycle, register, value in writes if cycle < 0}
    if early.get(0x4D) != 0x0C or early.get(0x7D) != 1 or early.get(0x6C, 0x20) & 0x20:
        raise ValueError('the control ring was inactive before the due chord')
    due = [(cycle, register, value) for cycle, register, value in writes if cycle >= 0]
    sends = [(cycle, value) for cycle, register, value in due if register == 0x4D]
    if case == 'fade':
        if sends:
            raise ValueError('a return fade changed the channel send mask')
    elif len(sends) != 1 or sends[0][1] != 4 or not 0 < sends[0][0] < 2048:
        raise ValueError(f'the send mask was not published once after the due chord: {sends}')
    if any(register in (0x6C, 0x7D) for _, register, _ in due):
        raise ValueError('the send or fade interrupted the live echo ring')
    left = [value for _, register, value in due if register == 0x2C]
    right = [value for _, register, value in due if register == 0x3C]
    if case == 'send':
        if (left, right) != ([0x30], [0x28]):
            raise ValueError(f'a send alone changed the returns more than once: {left}, {right}')
        return
    if len(left) < 7 or len(right) < 7 or (left[-1], right[-1]) != (0x48, 0x90):
        raise ValueError('the fade failed to reach both return targets after the due chord')
    # The originals publish the first interpolated value at the event.
    # The replacement can first publish the assignment itself.
    first_step = next((value for value in right if value != 0x28), None)
    if case == 'send-fade' and first_step != 0x2C:
        raise ValueError('send then fade must increase from the newly assigned right level')
    if case in ('fade-send', 'active-fade-send') and first_step != 0x24:
        raise ValueError('a later send changed the descending step of the right fade')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--case', choices=CASES, required=True)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--verify', action='store_true')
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
        parser.exit(1, f'SGB echo-order probe failed: {error}\n')


if __name__ == '__main__':
    main()
