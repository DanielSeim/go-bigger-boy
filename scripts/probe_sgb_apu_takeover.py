#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify two successive cartridge-owned SPC programs through SGB SOU_TRN."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_prototype import assemble
from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import payload


PROGRAM = '''
    mov $f7, #$a1
    mov a, $0600
    mov $f6, a
    mov a, $0700
    mov $f6, a
    mov $f7, #$a2
    mov $f1, #$80
    jmp $ffc0
'''
REPLACEMENT = '''
    mov $f7, #$b1
    mov a, $0600
    mov $f6, a
    mov a, $0700
    mov $f6, a
    mov $f7, #$b2
hold:
    bra hold
'''
PORT_SEQUENCE = ((0xF7, 0xA1), (0xF6, 0x3C), (0xF6, 0xC3), (0xF7, 0xA2),
                 (0xF4, 0xAA), (0xF5, 0xBB),
                 (0xF7, 0xB1), (0xF6, 0x5D), (0xF6, 0xD5), (0xF7, 0xB2))


def fixture():
    # A 257-byte data block exercises rollover of the IPL byte token.
    # Code and data use separate blocks, and the second list revisits
    # both addresses after the first program returns itself to IPL.
    data = bytes((0x3C,)) + bytes(255) + bytes((0xC3,))
    first = payload(((0x0600, data), (0x0400, assemble(PROGRAM, 'spc', 0x0400))))
    data = bytes((0x5D,)) + bytes(255) + bytes((0xD5,))
    second = payload(((0x0500, assemble(REPLACEMENT, 'spc', 0x0500)), (0x0600, data)), entry=0x0500)
    # The shared builder issues the first SOU_TRN immediately after
    # presenting the first payload. Only request the second one here.
    return build_cartridge((first, second), ((20, bytes((0x49,)), 1),))


def single_program_fixture():
    # Isolate transport and execution from the second request and the
    # data block. The cartridge marks the end of its wait in GB HRAM.
    entry = 0x2A00
    program = assemble('mov $f7, #$a1\nhold:\n    bra hold\n', 'spc', entry)
    first = payload(((entry, program),), entry=entry)
    return build_cartridge((first,), ((35, None, None),), io_writes=(((0x80, 0x57),),))


def measure_ports(events, *, ipl_pair_limit):
    observed = []
    for clock, port, value in events:
        pair = (port, value)
        if pair not in PORT_SEQUENCE:
            continue
        if not observed and pair != PORT_SEQUENCE[0]:
            continue
        # A protocol token can also have the value AA. The real IPL
        # entry has an adjacent BB write. Keep that pair only.
        if pair == (0xF4, 0xAA) and len(observed) != 4:
            continue
        observed.append((clock, port, value))
    if not observed:
        raise ValueError('first uploaded SPC program did not run')
    start = observed[0][0]
    result = [{'clock_after_first_marker': clock - start, 'port': port, 'value': value}
              for clock, port, value in observed]
    signature = tuple((port, value) for _, port, value in observed)
    # Mesen's SNES clock is sampled at synchronization points. Multiple
    # writes from one SPC run can carry the same master-clock value.
    passed = (signature == PORT_SEQUENCE and 0 <= observed[5][0] - observed[4][0] < ipl_pair_limit
              and observed[6][0] > observed[5][0] > start
              and all(before[0] <= after[0] for before, after in zip(observed, observed[1:])))
    return result, passed


def measure(path):
    trace = json.loads(path.read_text())
    if (trace['format'] != 'gbb-apu-bus-v1' or trace.get('port_writes_from_reset') is not True
            or not 1 <= len(trace['events']) <= 262144):
        raise ValueError('incompatible APU bus trace')
    writes = ((row['spc_half_clock'], row['address'], row['value']) for row in trace['events']
              if row['kind'] == 'W')
    return measure_ports(writes, ipl_pair_limit=32)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--original', action='store_true', help='use the caller-owned input names and clock profile')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        images = args.images.resolve()
        program, ipl = images / f'{args.model}.program.rom', images / 'spc700.rom'
        boot = images / ('sgb.boot.rom' if args.original and args.model == 'sgb1' else f'{args.model}.boot.rom')
        witness = fixture()
        with TemporaryDirectory(prefix='gbb-sgb-apu-takeover-') as name:
            work = Path(name)
            game, schedule, bus = work / 'takeover.gb', work / 'input.txt', work / 'bus.json'
            game.write_bytes(witness)
            schedule.write_text('GBB SGB input v1\n0 none\n')
            command = [args.trace.resolve(), program, ipl, f'--sync-gb-{args.model}', game, boot,
                       '--native-gb-input', '--input-script', schedule, '--ppu-dma-timing',
                       '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                       '10500000' if args.original else '2300000', '--apu-upload-trace', '--apu-bus-output', bus]
            if args.original and args.model == 'sgb1':
                command.extend(('--apu-clock-hz', '1025280'))
            result = subprocess.run(command, capture_output=True, timeout=600)
            if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
                diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
                raise ValueError(f'{args.model}: trace stopped with {result.returncode}: {diagnostic}')
            observations, passed = measure(bus)
        report = {'format': 'gbb-sgb-apu-takeover-v1', 'model': args.model, 'original': args.original,
                  'clock_domain': 'SPC700 half clocks',
                  'cartridge_sha256': hashlib.sha256(witness).hexdigest(),
                  'images_sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                                    for image in (program, boot, ipl)},
                  'observations': observations, 'passed': passed}
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if not passed:
            raise ValueError('unexpected port writes or missing second program')
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SPC takeover probe failed: {error}\n')


if __name__ == '__main__':
    main()
