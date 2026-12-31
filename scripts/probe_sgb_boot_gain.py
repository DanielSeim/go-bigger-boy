#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe master gain after SGB bootstrap handoff without exporting audio."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from compare_sgb_boot_timeline import validate


def build_resident_fade():
    # Keep the built-in player active. The cartridge uploads no image and
    # requests one sustained effect, then changes its master gain twice.
    return build_cartridge((), ((95, bytes.fromhex('41 80 13 00 80'), None),
                                (80, bytes.fromhex('41 80 00 0c 80'), None),
                                (100, bytes.fromhex('41 80 00 00 80'), None),
                                (95, bytes.fromhex('41 80 80 00 80'), None)))


def measure(trace, images, model, cartridge, *, original=False, resident_fade=False):
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    if resident_fade:
        instructions = 19_000_000 if original else 11_500_000
    else:
        instructions = 11_500_000 if original else 4_500_000
    with TemporaryDirectory(prefix='gbb-sgb-boot-gain-') as name:
        scratch = Path(name)
        inputs = scratch / 'idle.input'
        inputs.write_text('GBB SGB input v1\n0 none\n')
        output = scratch / 'boot.json'
        command = [trace, images / f'{model}.program.rom', images / 'spc700.rom',
                   f'--sync-gb-{model}', cartridge, boot, '--native-gb-input',
                   '--input-script', inputs, '--ppu-dma-timing', '--host-bus-timing',
                   '--fractional-apu-sync', '--instruction-limit', str(instructions),
                   '--boot-timeline-output', output, '--boot-master-volume']
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        run = subprocess.run(command, capture_output=True, timeout=420)
        if run.returncode != 4 or b'reached instruction bound' not in run.stderr:
            raise ValueError(f'{model}: incomplete startup trace: {run.stderr[-500:]!r}')
        data = json.loads(output.read_text())
    events = validate(data, 'gbb')
    releases = [event for event in events if event['kind'] == 'B']
    if len(releases) != 1:
        raise ValueError(f'{model}: missing or repeated guest bootstrap handoff')
    writes = data['master_volume']
    if not writes or any(write['address'] not in (0x0c, 0x1c) for write in writes):
        raise ValueError(f'{model}: missing or invalid master register capture')
    release = releases[0]['spc_half_clock_snapshot'] // 2
    return {'model': model, 'original': original,
            'cartridge_sha256': hashlib.sha256(cartridge.read_bytes()).hexdigest(),
            'apu_clock_hz': data['apu_half_hz'] // 2, 'handoff_spc_cycle': release,
            'sound_packets': [{'spc_cycle': event['spc_half_clock_snapshot'] // 2 - release,
                               'parameters': event['value']} for event in events if event['kind'] == 'S'],
            'last_pre_handoff': {f'{register:02x}': next(
                (write['value'] for write in reversed(writes)
                 if write['address'] == register and write['spc_cycle'] < release), None)
                for register in (0x0c, 0x1c)},
            'post_handoff': [{**write, 'spc_cycle': write['spc_cycle'] - release}
                             for write in writes if write['spc_cycle'] >= release]}


def verify_resident_fade(report):
    packets = report['sound_packets']
    expected_packets = [0x80001380, 0x800c0080, 0x80000080, 0x80008080]
    if [packet['parameters'] for packet in packets] != expected_packets:
        raise ValueError('missing or out-of-order SOUND requests')
    start, mute, unmute, stop = (packet['spc_cycle'] for packet in packets)
    writes = report['post_handoff']
    for register in (0x0c, 0x1c):
        muted = [(w['spc_cycle'], w['value']) for w in writes
                 if w['address'] == register and mute <= w['spc_cycle'] < unmute]
        restored = [(w['spc_cycle'], w['value']) for w in writes
                    if w['address'] == register and unmute <= w['spc_cycle'] < stop]
        if [value for _, value in muted] != list(range(95, -1, -1)):
            raise ValueError(f'${register:02X} did not fade to zero in single steps')
        if [value for _, value in restored] != list(range(1, 97)):
            raise ValueError(f'${register:02X} did not restore full gain in single steps')
        for ramp in (muted, restored):
            intervals = [after[0] - before[0] for before, after in zip(ramp, ramp[1:])]
            if any(not (10000 <= interval <= 12600) for interval in intervals):
                raise ValueError(f'${register:02X} master fade has an out-of-range interval')
            phases = list(range(44))
            for interval in intervals:
                count = (interval + 1024) // 2048
                phases = [phase + 44 * count - 256 for phase in phases
                          if 256 <= phase + 44 * count < 300]
            if not phases:
                raise ValueError(f'${register:02X} master fade has the wrong fractional cadence')
    if any(w['spc_cycle'] >= start and not mute <= w['spc_cycle'] < stop for w in writes):
        raise ValueError('unexpected master writes after start or stop of the effect')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('cartridge', help='path to an authored startup witness, or resident-fade')
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--original', action='store_true', help='use caller-owned original images')
    args = parser.parse_args()
    with TemporaryDirectory(prefix='gbb-sgb-boot-gain-cartridge-') as name:
        resident_fade = args.cartridge == 'resident-fade'
        cartridge = Path(args.cartridge)
        if resident_fade:
            cartridge = Path(name) / 'resident-fade.gb'
            cartridge.write_bytes(build_resident_fade())
        result = measure(args.trace, args.images, args.model, cartridge,
                         original=args.original, resident_fade=resident_fade)
    with args.output.open('x') as output:
        json.dump(result, output, indent=2)
        output.write('\n')
    if resident_fade:
        try:
            verify_resident_fade(result)
        except ValueError as error:
            parser.exit(1, f'{args.model}: {error}\n')


if __name__ == '__main__':
    main()
