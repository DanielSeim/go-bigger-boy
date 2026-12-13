#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the portable Hori mute shortcut on both boards and audio drivers."""

import argparse
import csv
from itertools import groupby
import json
from pathlib import Path
import subprocess

from build_sgb_prototype import assemble
from build_sgb_vendor_music_fixture import bank, build_cartridge, payload
from check_sgb_portable_speed import CONTROL


KEYS = (0x10, 0x20, 0x20, 0x10, 0x10, 0x20)


def input_script(path):
    events = [(0, 0)]
    # A sequence missing its deadline must leave the amplifier alone.
    for frame, key in [(50, KEYS[0]), (65, KEYS[1]),
                       *zip(range(100, 124, 4), KEYS), *zip(range(170, 194, 4), KEYS)]:
        events += [(frame, key), (frame + 2, 0)]
    path.write_text('GBB SNES pad v1\n' + ''.join(f'{at} {word:04X}\n' for at, word in events))


def witness(owner):
    upload, score = (payload(((0x2B00, bank(echo=False)),)), 1) if owner == 'uploaded' else (
        payload(()), 0)
    return build_cartridge((upload,), (
        (60, bytes((0x41, 0, 0x19, 0, score)), None),
        (64, bytes((0x41, 0, 0x19, 0, score)), None),
    ))


def amplifier_witness():
    # Continuously play a GB pulse while an independent SPC upload changes
    # FLG every 64 timer increments. The SPC provides no audible signal.
    code = assemble("""
    mov $fa, #$80
    mov $f1, #$81
    mov $f2, #$6c
    mov $f3, #$20
    mov $20, #$20
    mov $21, #$40
wait:
    mov a, $fd
    beq wait
    dec $21
    bne wait
    mov $21, #$40
    mov a, $20
    .byte $48,$40
    mov $20, a
    mov $f3, a
    bra wait
""", 'spc', 0x0200)
    gb_apu = ((0x26, 0x80), (0x24, 0x77), (0x25, 0x11),
              (0x11, 0x80), (0x12, 0xF0), (0x13, 0x21), (0x14, 0x87))
    return build_cartridge((payload(((0x0200, code),), 0x0200),),
                           ((8, None, None),), io_writes=(gb_apu,))


def run(trace, suite, output, pad, model, owner):
    name = f'{model}-{owner}'
    rom = output / f'{owner}.gb'
    events = output / f'{name}.csv'
    command = [trace, suite / f'{model}.program.rom', suite / 'spc700.rom',
               f'--sync-gb-{model}', rom, suite / f'{model}.boot.rom',
               '--instruction-limit', '3200000', '--ppu-dma-timing',
               '--snes-pad-script', pad, '--fractional-apu-sync',
               '--host-bus-timing', '--icd-control-trace', '--sound-event-trace-output', events]
    capture = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
    (output / f'{name}.log').write_text(capture.stdout + capture.stderr)
    if capture.returncode != 4 or 'SNES CPU trace reached instruction bound' not in capture.stderr:
        raise ValueError(f'{name} did not reach the trace bound')
    controls = [int(value) for _, value, _ in CONTROL.findall(capture.stdout)]
    if controls != [0, 0x81]:
        raise ValueError(f'{name} unexpected divider write: {controls}')
    with events.open() as stream:
        rows = [{key: value if key == 'kind' else int(value) for key, value in row.items()}
                for row in csv.DictReader(stream)]
    flags = [(event['spc_cycle'], event['value']) for event in rows
             if event['kind'] == 'D' and event['address'] == 0x6C]
    changes = [state for state, _ in groupby([0, *(value & 0x40 for _, value in flags)])]
    if changes != [0, 0x40, 0]:
        raise ValueError(f'{name} unexpected amplifier transitions: {flags}')
    mute = next(clock for clock, value in flags if value & 0x40)
    unmute = next(clock for clock, value in flags if clock > mute and not value & 0x40)
    keys = [event['spc_cycle'] for event in rows
            if event['kind'] == 'D' and event['address'] == 0x4C and event['value']]
    if not any(mute < clock < unmute for clock in keys):
        raise ValueError(f'{name} did not accept a new SOUND while muted: {keys}')
    return {'flg': flags, 'key_on': keys, 'control': controls}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    pad = args.output / 'pad.txt'
    input_script(pad)
    for owner in ('resident', 'uploaded'):
        (args.output / f'{owner}.gb').write_bytes(witness(owner))
    (args.output / 'amplifier.gb').write_bytes(amplifier_witness())
    runs = {f'{model}-{owner}': run(args.trace, args.suite, args.output, pad, model, owner)
            for model in ('sgb1', 'sgb2') for owner in ('resident', 'uploaded')}
    (args.output / 'report.json').write_text(json.dumps(runs, indent=2) + '\n')
    print('Four SGB amplifier shortcut checks passed')


if __name__ == '__main__':
    main()
