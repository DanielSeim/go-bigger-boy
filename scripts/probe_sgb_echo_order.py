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


CASES = ('send', 'fade', 'send-fade', 'fade-send', 'active-fade-send', 'off-fade', 'fade-off',
         'send-fade-off', 'send-off-fade', 'fade-send-off', 'fade-off-send',
         'off-send-fade', 'off-fade-send', 'send-off', 'off-send', 'send-resize', 'resize-send',
         'assign-fade-send', 'send-fade-assign', 'feedback-send', 'send-feedback')
ORDER_GROUPS = {
    'pairs': ('send-fade', 'fade-send', 'active-fade-send', 'off-fade', 'fade-off'),
    'send-first': ('send-fade-off', 'send-off-fade', 'send-off'),
    'fade-first': ('fade-send-off', 'fade-off-send'),
    'inhibit-first': ('off-send-fade', 'off-fade-send', 'off-send'),
    'reassign': ('assign-fade-send', 'send-fade-assign'),
    'feedback': ('feedback-send', 'send-feedback'),
}
STEPS = {'send-fade': (0x28, 0x2C), 'fade-send': (0x28, 0x24),
         'active-fade-send': (0x28, 0x24), 'off-fade': (0, 0x06), 'fade-off': (0, 0xFC),
         'send-fade-off': (0, 0x04), 'send-off-fade': (0, 0x06), 'fade-send-off': (0, 0xFC),
         'fade-off-send': (0x28, 0x24), 'off-send-fade': (0x28, 0x2C), 'off-fade-send': (0x28, 0x2E),
         'assign-fade-send': (0x28, 0x29), 'send-fade-assign': (0x68, 0x6C)}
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
        old_delay, new_delay = ((3, 3) if 'feedback' in args.case else (args.old_delay, args.new_delay))
        game.write_bytes(compound_echo_score(args.case, old_delay=old_delay, new_delay=new_delay))
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [args.trace.resolve(), program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '12500000' if args.original else '5200000', '--sound-event-trace-output', trace]
        if args.original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'GBB trace exited with {result.returncode} before the observation bound')
        keyons = observe(trace)
        _, second, _ = verify_echo_chords(keyons)
        return {'model': model, 'original': args.original, 'case': args.case,
                'old_delay': old_delay, 'new_delay': new_delay, 'keyons': keyons,
                'echo_writes': reduce_writes(trace, second),
                'sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                           for image in (game, program, boot, ipl)}}


def verify(report):
    case = report['case']
    if 'resize' in case:
        raise ValueError(f'no reference assertions are defined for {case}')
    writes = report['echo_writes']
    if 'feedback' in case:
        recent = [(time, register, value) for time, register, value in writes if time > -24000]
        if any(register in (0x6C, 0x7D, 0x6D) for _, register, _ in recent):
            raise ValueError(f'feedback changed the ring or write inhibit: {recent}')
        expected = {0x4D: 4, 0x0D: 0x40, 0x2C: 0x30, 0x3C: 0x28}
        actual = {register: (time, value) for time, register, value in recent if register in expected}
        if (len(recent) != len(expected) or actual.keys() != expected.keys()
                or any(not 0 < time < 2048 or value != expected[register]
                       for register, (time, value) in actual.items())):
            raise ValueError(f'feedback or sends were not published once after the due chord: {recent}')
        if not actual[0x4D][0] < actual[0x0D][0] < min(actual[0x2C][0], actual[0x3C][0]):
            raise ValueError(f'feedback was published out of order: {recent}')
        return
    early = {register: value for cycle, register, value in writes if cycle < 0}
    if early.get(0x4D) != 0x0C or early.get(0x7D) != 1 or early.get(0x6C, 0x20) & 0x20:
        raise ValueError('the control ring was inactive before the due chord')
    due = [(cycle, register, value) for cycle, register, value in writes if cycle >= 0]
    sends = [(cycle, value) for cycle, register, value in due if register == 0x4D]
    commands = case.split('-')
    off = 'off' in commands and ('send' not in commands or commands.index('off') > commands.index('send'))
    last_assignment = next((command for command in reversed(commands)
                            if command in ('send', 'off', 'assign')), None)
    if 'send' not in commands or last_assignment == 'assign':
        if sends:
            raise ValueError('a fade or write inhibit changed the channel send mask')
    elif len(sends) != 1 or sends[0][1] != 4 or not 0 < sends[0][0] < 2048:
        raise ValueError(f'the send mask was not published once after the due chord: {sends}')
    flags = [(cycle, value) for cycle, register, value in due if register == 0x6C]
    if off:
        if len(flags) != 1 or not flags[0][1] & 0x20 or not 0 < flags[0][0] < 2048:
            raise ValueError(f'echo writes were not inhibited once after the due chord: {flags}')
        if sends and flags[0][0] >= sends[0][0]:
            raise ValueError('the send mask was updated before the due write inhibit')
    elif flags:
        raise ValueError('the send or fade changed the echo write inhibit')
    if any(register == 0x7D for _, register, _ in due):
        raise ValueError('the return change unexpectedly resized the echo buffer')
    left = [value for _, register, value in due if register == 0x2C]
    right = [value for _, register, value in due if register == 0x3C]
    if case in ('send', 'off-send'):
        if (left, right) != ([0x30], [0x28]):
            raise ValueError(f'a send alone changed the returns more than once: {left}, {right}')
        return
    if case == 'send-off':
        if (left, right) != ([0, 0x30], [0, 0x28]):
            raise ValueError(f'an inhibited send failed to restore its assigned levels: {left}, {right}')
        return
    if len(left) < 7 or len(right) < 7 or (left[-1], right[-1]) != (0x48, 0x90):
        raise ValueError('the fade failed to reach both return targets after the due chord')
    # The originals publish the first interpolated value at the event.
    # The replacement can first publish the assignment itself.
    if case in STEPS:
        assigned, expected = STEPS[case]
        first_step = next((value for value in right if value != assigned), None)
        if first_step != expected:
            raise ValueError(f'{case} first right fade step expected {expected:02X}, observed {first_step}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--case', choices=CASES)
    selection.add_argument('--group', choices=ORDER_GROUPS)
    parser.add_argument('--old-delay', type=int, default=1)
    parser.add_argument('--new-delay', type=int, default=2)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if any(not 0 <= delay <= 15 for delay in (args.old_delay, args.new_delay)):
        parser.error('echo delays must be within 0..15')
    if args.verify and (args.old_delay, args.new_delay) != (1, 2):
        parser.error('reference assertions use the default echo delays')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        if args.group:
            reports = {}
            for args.case in ORDER_GROUPS[args.group]:
                reports[args.case] = run(args)
                if args.verify:
                    verify(reports[args.case])
                print(f'{args.model} {args.case}', flush=True)
            report = reports
        else:
            report = run(args)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if args.verify and not args.group:
            verify(report)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB echo-order probe failed: {error}\n')


if __name__ == '__main__':
    main()
