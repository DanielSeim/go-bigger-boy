#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify uploaded SGB score behavior when the shared tempo reaches zero."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import bank, payload


CONTROLS = {
    'steady': (),
    'set-zero': (0xE7, 0),
    'fade-zero': (0xE8, 4, 0),
    'zero-then-set': (0xE7, 0, 0xE7, 96),
}


def build(control, paired):
    score = bytearray(bank(echo=False))
    if paired:
        struct.pack_into('<H', score, 0x26, 0x2B90)
        peer = bytes((0xE0, 2, 16, 127, 0xA0, 16, 127, 0xA1, 16, 127, 0xA2, 0))
        score[0x90:0x90 + len(peer)] = peer
    track = bytes((0xE0, 2, 0xE7, 96, 16, 127, 0x98,
                   *control, 16, 127, 0x99, 16, 127, 0x9A, 0))
    score[0x60:0x60 + len(track)] = track
    return build_cartridge((payload(((0x2B00, score),)),),
                           ((35, bytes((0x41, 0, 0, 0, 1)), None),
                            (112, bytes((0x41, 0, 0, 0, 0x80)), None),
                            (40, bytes((0x41, 0, 0, 0, 1)), None)))


def key_events(path):
    levels, notes = {}, []
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value, cycle = (int(row[key]) for key in ('address', 'value', 'spc_cycle'))
            levels[address] = value
            if address in (0x4C, 0x5C) and value & 4:
                pitch = levels.get(0x22, 0) | levels.get(0x23, 0) << 8
                notes.append((cycle, address, value, pitch))
    return notes


def command_port_windows(bus, deliveries):
    begin_times = [int(line.partition(' SNES_master_clock=')[2].split()[0]) for line in deliveries]
    windows = []
    for index, begin in enumerate(begin_times):
        end = begin_times[index + 1] if index + 1 < len(begin_times) else begin + 2_000_000
        events = [(event['kind'], event['master_clock'] - begin, event['value']) for event in bus['events']
                  if begin <= event['master_clock'] < end and
                  (event['kind'], event['address']) in (('H', 0x2140), ('W', 0xF4))]
        host = next((event for event in events if event[0] == 'H'), None)
        reply = next((event for event in events if host and event[0] == 'W' and event[1] > host[1]), None)
        windows.append({'first_host_write': host, 'first_later_spc_write': reply,
                        'host_writes': sum(event[0] == 'H' for event in events),
                        'spc_writes': sum(event[0] == 'W' for event in events),
                        'window_master_clocks': end - begin})
    return windows


def observe(trace, suite, model, case, paired, original, *, port_trace=False):
    image = build(CONTROLS[case], paired)
    program, ipl = suite / f'{model}.program.rom', suite / 'spc700.rom'
    boot = suite / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    with TemporaryDirectory(prefix='gbb-sgb-tempo-freeze-') as name:
        work = Path(name)
        game, inputs, events = (work / filename for filename in ('tempo.gb', 'input.txt', 'dsp.csv'))
        game.write_bytes(image)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '13500000' if original else '6700000', '--sound-event-trace-output', events]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        if port_trace:
            bus_path = work / 'ports.json'
            command.extend(('--apu-bus-output', bus_path, '--apu-upload-trace'))
        result = subprocess.run(command, capture_output=True, timeout=600)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
            raise ValueError(f'{model}, {case}: trace stopped with {result.returncode}: {diagnostic}')
        deliveries = [line for line in result.stdout.decode().splitlines()
                      if line.startswith('host SOUND delivery index=')]
        notes = key_events(events)
        report = {'model': model, 'case': case, 'tracks': 'paired' if paired else 'solo',
                  'cartridge_sha256': hashlib.sha256(image).hexdigest(),
                  'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                    for path in (program, boot, ipl)},
                  'key_events': notes, 'command_deliveries': deliveries}
        if port_trace:
            report['command_port_windows'] = command_port_windows(json.loads(bus_path.read_text()), deliveries)
    return report


def verify(report):
    name = report['case']
    mask = 12 if report['tracks'] == 'paired' else 4
    if len(report['command_deliveries']) != 3:
        raise ValueError(f'{name}: expected play, stop and play to reach the SNES host')
    keyons = [note for note in report['key_events'] if note[1] == 0x4C]
    if name in ('steady', 'zero-then-set'):
        pitches = (1068, 1132, 1200) * 2
    elif report['original']:
        pitches = (1068, 1132)
    else:
        pitches = (1068, 1132) * 2
    if len(keyons) != len(pitches) or any(row[2] != mask or abs(row[3] - pitch) > 5
                                         for row, pitch in zip(keyons, pitches, strict=True)):
        raise ValueError(f'{name}: unexpected key-ons {keyons}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--tracks', choices=('solo', 'paired'), required=True)
    parser.add_argument('--case', choices=CONTROLS, required=True)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--port-trace', action='store_true',
                        help='summarize the host and SPC port-zero writes around the three requests')
    parser.add_argument('--observe-only', action='store_true',
                        help='retain the report without checking the expected score outcome')
    args = parser.parse_args()
    try:
        report = observe(args.trace.resolve(), args.images.resolve(), args.model, args.case,
                         args.tracks == 'paired', args.original, port_trace=args.port_trace)
        report['original'] = args.original
        with args.output.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        if not args.observe_only:
            verify(report)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB tempo-freeze observation failed: {error}\n')


if __name__ == '__main__':
    main()
