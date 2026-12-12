#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify physical DSP key-ons for portable two-track notes and rests."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess


NOTE_MASKS = (12, 4, 8, 0)
PITCHES = {2: 1068, 3: 1132}


def observe(path):
    registers = {}
    events = []
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            if address == 0x4C and value:
                voices = {voice: registers[voice * 16 + 2] | registers[voice * 16 + 3] << 8
                          for voice in range(8) if value & (1 << voice)}
                events.append((int(row['spc_cycle']), value, voices))
    return events


def verify_phrase(events, first_mask):
    expected = [(12, {2: 2136, 3: 2136})]
    if first_mask:
        expected.insert(0, (first_mask, {voice: pitch for voice, pitch in PITCHES.items()
                                         if first_mask & (1 << voice)}))
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'expected key-ons {expected}, observed {events}')
    if len(events) == 2 and not 85000 <= events[1][0] - events[0][0] <= 105000:
        raise ValueError(f'wrong elapsed time between the two patterns: {events}')


def verify_solo(events, voice):
    pitches = (1068, 1132, 1199, 1132, 1199, 1132, 1199, 2136)
    if [(mask, voices) for _, mask, voices in events] != [
            (1 << voice, {voice: pitch}) for pitch in pitches]:
        raise ValueError(f'wrong voice or finite call sequence: {events}')
    if any(not 84000 <= after[0] - before[0] <= 92000 for before, after in zip(events, events[1:])):
        raise ValueError(f'wrong elapsed time between solo notes: {events}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--firmware', type=Path, help='compare with other portable binaries')
    parser.add_argument('--solo', action='store_true', help='check both solo channel fixtures')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    inputs = args.output / 'input.script'
    inputs.write_text('GBB SGB input v1\n0 none\n')
    report, failures = {}, []
    firmware = args.firmware or args.suite
    witnesses = [(f'uploaded-music-solo-{voice}.gb', lambda events, voice=voice: verify_solo(events, voice))
                 for voice in (2, 3)] if args.solo else [
        ('uploaded-music-duet.gb' if mask == 12 else f'uploaded-music-duet-rest-{mask}.gb',
         lambda events, mask=mask: verify_phrase(events, mask)) for mask in NOTE_MASKS]
    for model in ('sgb1', 'sgb2'):
        program = firmware / f'{model}.program.rom'
        for cartridge, verify in witnesses:
            rom = args.suite / cartridge
            name = f'{model}-{rom.stem.removeprefix("uploaded-music-")}'
            output = args.output / f'{name}.csv'
            command = [str(args.trace), str(program), str(firmware / 'spc700.rom'),
                       f'--sync-gb-{model}', str(rom), str(firmware / f'{model}.boot.rom'),
                       '--native-gb-input', '--input-script', str(inputs), '--ppu-dma-timing',
                       '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                       '2300000', '--sound-event-trace-output', str(output)]
            result = subprocess.run(command, capture_output=True, timeout=180)
            log = result.stdout + result.stderr
            (args.output / f'{name}.log').write_bytes(log)
            if result.returncode != 4 or b'SNES CPU trace reached instruction bound' not in log:
                failures.append(f'{name}: CPU did not reach the observation bound')
                continue
            events = observe(output)
            report[name] = {'keyons': events, 'sha256': {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (rom, program)}}
            try:
                verify(events)
            except ValueError as error:
                failures.append(f'{name}: {error}')
    result = {'runs': report, 'failures': failures}
    (args.output / 'report.json').write_text(json.dumps(result, indent=2) + '\n')
    for failure in failures:
        print(failure)
    total = len(witnesses) * 2
    print(f'{total - len(failures)}/{total} cases passed')
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
