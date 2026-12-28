#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe DSP pitch at all fine-tune settings on an authored SGB note."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import assets, payload
from check_sgb_portable_duet import observe


NOTES = (0, 1, 12, 24, 36, 60)
TUNINGS = (0x0400, 0x0600)


def build(note, tuning):
    score = bytearray(1024)
    struct.pack_into('<2H', score, 0, 0x2B10, 0)
    struct.pack_into('<2H', score, 0x10, 0x2B20, 0)
    struct.pack_into('<H', score, 0x24, 0x2B60)
    events = bytearray((0xE0, 2, 0xED, 224, 0xE5, 224, 0xE7, 96, 2, 127))
    for fine in range(256):
        events.extend((0xF4, fine, 0x80 + note))
    events.append(0)
    score[0x60:0x60 + len(events)] = events
    descriptor = (2, 255, 224, 184, tuning >> 8, tuning & 255)
    return build_cartridge((payload(((0x2B00, score),)), payload(assets(descriptor=descriptor))),
                           ((6, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))


def run(trace, images, model, original, note, tuning):
    image = build(note, tuning)
    boot_name = 'sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom'
    program, boot, ipl = (images / name for name in
                          (f'{model}.program.rom', boot_name, 'spc700.rom'))
    with TemporaryDirectory(prefix='gbb-sgb-pitch-steps-') as name:
        work = Path(name)
        game, inputs, events = (work / filename for filename in ('score.gb', 'input.txt', 'dsp.csv'))
        game.write_bytes(image)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '12500000' if original else '5500000', '--sound-event-trace-output', events]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
            raise ValueError(f'{model}, note {note}: trace stopped with {result.returncode}: {diagnostic}')
        observations = [voices[2] for _, mask, voices in observe(events) if mask == 4]
    if len(observations) != 256 or any(after < before for before, after in zip(observations, observations[1:])):
        raise ValueError(f'{model}, note {note}: expected all 256 ordered fine-tune observations')
    return {'note': note, 'tuning': tuning, 'values': observations,
            'cartridge_sha256': hashlib.sha256(image).hexdigest(),
            'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in (program, boot, ipl)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--note', type=int, choices=range(72), metavar='0..71', action='append')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        cases = [run(args.trace.resolve(), args.images.resolve(), args.model, args.original, note, tuning)
                 for note in args.note or NOTES for tuning in TUNINGS]
        with args.output.open('x') as stream:
            json.dump({'schema': 'gbb-sgb-pitch-steps-v1', 'model': args.model,
                       'original': args.original, 'cases': cases}, stream, indent=2)
            stream.write('\n')
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB pitch-step observation failed: {error}\n')


if __name__ == '__main__':
    main()
