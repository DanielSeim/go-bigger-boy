#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify uploaded-note tremolo gain against authored stereo observations."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import assets, payload
from probe_sgb_score_gain_curve import key_ons


REFERENCE = (Path(__file__).resolve().parents[1] /
             'tests/fixtures/sgb/portable/tremolo-gain-rounding.json')


def gain_inputs():
    # Keep the draws that distinguish at least three gain placements among
    # the original hypotheses. Pin the draw order for repeatable cartridges.
    rng = random.Random(301726)
    rows = []
    # Coefficients used when selecting the original witness, independent of
    # the current firmware being qualified.
    velocity = (0, 50, 76, 101, 114, 127, 140, 152, 165, 178, 191, 203, 216, 229, 242, 252)
    pan_curve = (0, 0, 3, 7, 13, 21, 30, 41, 52, 66, 81, 94, 103, 110, 115, 119, 122, 124, 125, 126, 127)
    while len(rows) < 128:
        song, voice, strength, pan, rate, depth = (
            rng.randrange(105, 256), rng.randrange(115, 256), rng.randrange(7, 16),
            rng.randrange(21), rng.randrange(1, 256), rng.randrange(1, 256))
        factor = 256 - ((2 * min(rate, 255 - rate) * depth) >> 8)
        scaled_song = song - 1
        level = scaled_song * velocity[strength] >> 8
        total = level * voice >> 8
        possibilities = (level * (voice * factor >> 8) >> 8, total * factor >> 8,
                         scaled_song * (velocity[strength] * factor >> 8) * voice >> 16,
                         ((scaled_song * factor >> 8) * velocity[strength] >> 8) * voice >> 8,
                         (level * factor >> 8) * voice >> 8, level * voice * factor >> 16, total)
        gains = {((value * value >> 8) * pan_curve[pan] >> 8,
                  (value * value >> 8) * pan_curve[20 - pan] >> 8)
                 for value in possibilities}
        if len(gains) >= 3:
            rows.append((song, voice, strength, pan, rate, depth))
    return rows


def fixture(rows, paired=False):
    score = bytearray(1024)
    struct.pack_into('<2H', score, 0, 0x2B10, 0)
    struct.pack_into('<2H', score, 0x10, 0x2B20, 0)
    struct.pack_into('<H', score, 0x24, 0x2B60)
    events = bytearray((0xE0, 2, 0xE7, 96))
    for index, (song, voice, strength, pan, rate, depth) in enumerate(rows):
        events.extend((0xE5, song, 0xED, voice, 0xE1, pan, 0xEB, 0, rate, depth,
                       8, 0x70 | strength, 0x90 + index))
    events.append(0)
    score[0x60:0x60 + len(events)] = events
    if paired:
        # A separate held voice, with no tremolo and a different sample.
        offset = 0x380
        if 0x60 + len(events) > offset:
            raise ValueError('lead track overlaps the held voice')
        struct.pack_into('<H', score, 0x26, 0x2B00 + offset)
        peer = bytes((0xE0, 10, 0xE1, 20, 0xED, 64, 127, 127, 0x90, 0xC8, 0xC8, 0))
        score[offset:offset + len(peer)] = peer
    return build_cartridge(
        (payload(((0x2B00, score),)), payload(assets(descriptor=(2, 255, 224, 184, 4, 0)))),
        ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))


def observe(trace, images, model, image, count, original):
    program, ipl = images / f'{model}.program.rom', images / 'spc700.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    with TemporaryDirectory(prefix='gbb-sgb-tremolo-gain-') as name:
        work = Path(name)
        cart, schedule, events = (work / f for f in ('score.gb', 'input.txt', 'dsp.csv'))
        cart.write_bytes(image)
        schedule.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', cart, boot, '--native-gb-input',
                   '--input-script', schedule, '--ppu-dma-timing', '--fractional-apu-sync',
                   '--host-bus-timing', '--instruction-limit', '12500000' if original else '4600000',
                   '--sound-event-trace-output', events]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
            raise ValueError(f'{model}: native trace stopped with {result.returncode}: {diagnostic}')
        notes = key_ons(events, count)
    return {'images_sha256': {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                              for f in (program, boot, ipl)},
            'gains': [list(note[2:4]) for note in notes]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--original', action='store_true', help='observe caller-owned reference images')
    parser.add_argument('--verify', action='store_true', help='compare with saved hardware-reference observations')
    parser.add_argument('--paired', action='store_true')
    parser.add_argument('--jobs', type=int, choices=range(1, 5), default=1,
                        help='number of cartridge observations to run concurrently')
    parser.add_argument('--block', type=int, choices=range(4), action='append',
                        help='select a block of 32 notes, repeat for additional blocks')
    args = parser.parse_args()
    if args.original and args.verify:
        parser.error('--original and --verify must be run separately')
    try:
        inputs = gain_inputs()
        tracks = 'paired' if args.paired else 'solo'
        trace, images = args.trace.resolve(), args.images.resolve()
        reference = json.loads(REFERENCE.read_text()) if args.verify else None
        if reference and reference['format'] != 'gbb-sgb-tremolo-gain-rounding-v1':
            raise ValueError('incompatible tremolo gain reference')

        def capture(index):
            rows = inputs[index * 32:(index + 1) * 32]
            image = fixture(rows, args.paired)
            identity = hashlib.sha256(image).hexdigest()
            measured = observe(trace, images, args.model, image, len(rows), args.original)
            result = {'block': index, 'cartridge_sha256': identity, **measured}
            if reference is not None:
                pinned = reference['boards'][args.model][tracks][str(index)]
                if pinned['cartridge_sha256'] != identity or len(pinned['gains']) != len(rows):
                    raise ValueError(f'block {index}: saved reference is for a different cartridge')
                result['matches'] = sum(a == b for a, b in zip(measured['gains'], pinned['gains'], strict=True))
            return result

        indices = args.block if args.block is not None else range(4)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            observations = list(pool.map(capture, indices))
        with args.output.open('x') as stream:
            json.dump({'format': 'gbb-sgb-tremolo-gain-rounding-v1', 'model': args.model,
                       'tracks': tracks, 'original': args.original, 'cases': observations}, stream, indent=2)
            stream.write('\n')
        if args.verify:
            matched = sum(result['matches'] for result in observations)
            count = 32 * len(observations)
            print(f'{matched}/{count} {tracks} tremolo key-on stereo gains matched')
            if matched != count:
                raise ValueError('tremolo key-on gains differ from the original observations')
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB tremolo gain observation failed: {error}\n')


if __name__ == '__main__':
    main()
