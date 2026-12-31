#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise portable firmware with the bounded GBB diagnostic host."""

import argparse
from array import array
from contextlib import nullcontext
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave


WRAM_MARKERS = {0x0AFF: 0xA6, 0x1700: 0xAD, 0x17FF: 0x76, 0x1800: 0x5A,
                0x1820: 0x12, 0x1821: 0x39, 0x1822: 0xC7, 0xB110: 0xD2,
                0xBFFF: 0x53, 0x1F110: 0xB4, 0x1FFFF: 0xA6}
WRAM_MARKERS.update(enumerate(bytes(range(0xA6, 0xB1)) + b'\x6e', start=0x12000))
WRAM_MARKERS.update(enumerate(bytes(range(0xD1, 0xDC)) + b'\x6e', start=0x12010))
WRAM_EVENTS = [
    (30, 'right'), (38, 'none'), (88, 'left'), (96, 'none'),
    (103, 'up'), (111, 'none'), (118, 'down'), (143, 'none'),
    (148, 'a'), (157, 'none'), (163, 'b'), (172, 'none'),
    (178, 'select'), (207, 'none'), (213, 'start'), (223, 'none'),
]


def measure_effects_during_music(wav, log, model):
    landmarks = [(int(sample), bytes.fromhex(packet)) for sample, packet in re.findall(
        r'host SOUND delivery.*?PCM_sample=(\d+) packet= ([0-9A-Fa-f ]+)', log)]
    expected = ('41 00 00 00 01', '41 80 19 00 00', '41 00 00 00 80', '41 80 80 00 00')
    if [packet[:5] for _, packet in landmarks] != [bytes.fromhex(value) for value in expected]:
        raise ValueError(f'{model}: missing ordered music/effect start and stop')
    samples = array('h')
    samples.frombytes(wav.readframes(wav.getnframes()))
    if sys.byteorder != 'little':
        samples.byteswap()
    starts = [index for index, _ in landmarks]
    peaks = [max(map(abs, samples[(first + 256) * 2:last * 2]), default=0)
             for first, last in zip(starts, starts[1:] + [len(samples) // 2])]
    if not (peaks[0] >= 100 and peaks[1] > peaks[0] and peaks[2] >= 100 and peaks[3] <= 8):
        raise ValueError(f'{model}: incorrect music/effect overlap or stop: {peaks}')
    return {'event_stereo_frames': starts, 'window_peaks': peaks}


def measure_fade(path, wav, log):
    with path.open() as stream:
        writes = [row for row in csv.DictReader(stream)
                  if row['kind'] == 'D' and int(row['address']) in (0x0C, 0x1C)]
    left = [(int(row['spc_cycle']), int(row['value'])) for row in writes if int(row['address']) == 0x0C]
    right = [int(row['value']) for row in writes if int(row['address']) == 0x1C]
    expected = list(range(95, -1, -1)) + list(range(1, 97))
    matching = [index for index in range(len(left) - len(expected) + 1)
                if [gain for _, gain in left[index:index+len(expected)]] == expected]
    if len(matching) != 1 or right != [gain for _, gain in left]:
        raise ValueError(f'wrong stereo fade edges: {left}, {right}')
    gains = left[matching[0]:matching[0]+len(expected)]
    for direction in (gains[:96], gains[96:]):
        intervals = [after[0]-before[0] for before, after in zip(direction, direction[1:])]
        if (min(intervals) < 10000 or max(intervals) > 12600
                or not 11800 <= sum(intervals) / len(intervals) <= 12050):
            raise ValueError(f'fade DSP write intervals differ from the reference: {intervals}')
        # Both supplied boards follow the same five/six-pulse ordering
        # under an 8-bit clock with a $2C step. The visible ramp starts
        # at a different phase depending on when the command arrives.
        pulses = [(interval + 1024) // 2048 for interval in intervals]
        phases = range(0x2C)
        for count in pulses:
            phases = [phase + count * 0x2C - 256 for phase in phases
                      if 256 <= phase + count * 0x2C < 256 + 0x2C]
            if not phases:
                raise ValueError(f'fade DSP writes do not follow the observed timer phase: {pulses}')
    starts = [int(sample) for sample in re.findall(r'host SOUND delivery.*?PCM_sample=(\d+)', log)]
    if len(starts) != 4:
        raise ValueError('missing fade or sustained effect requests')
    samples = array('h')
    samples.frombytes(wav.readframes(wav.getnframes()))
    if sys.byteorder != 'little':
        samples.byteswap()
    windows = ((starts[1]-3000, starts[1]), (starts[2]-3000, starts[2]),
               (starts[3]-3000, starts[3]), (starts[3]+2048, len(samples)//2))
    peaks = [max(map(abs, samples[begin*2:end*2]), default=0) for begin, end in windows]
    if peaks[0] < 128 or peaks[1] > 4 or peaks[2] < 128 or peaks[3] > 4:
        raise ValueError(f'expected sustained, silent, resumed and stopped PCM: {peaks}')
    return {'events': gains, 'window_peaks': peaks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path, help='gameboy_snes_65c816_apu_trace executable')
    parser.add_argument('suite', type=Path, help='portable firmware build output')
    parser.add_argument('output', type=Path, help='fresh report directory')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--wram', action='store_true', help='exercise cartridge code and check WRAM markers')
    selection.add_argument('--extended-effects', action='store_true',
                           help='play A30 and B19 simultaneously')
    selection.add_argument('--uploaded-effects', action='store_true',
                           help='check music and effect onset, overlap and independent stops')
    selection.add_argument('--uploaded-fade', action='store_true',
                           help='check physical left and right master volume ramps')
    parser.add_argument('--firmware', type=Path, help='compare with other portable binaries')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    button = 'start' if args.extended_effects else 'right'
    events = WRAM_EVENTS if args.wram else [(30, button), (58, 'none')]
    witness = 'wram-commands.gb' if args.wram else 'all-effects.gb' if args.extended_effects else 'audio-commands.gb'
    # Allow for the boot-time SPC cache and the expanded WRAM witness's
    # additional packets. The observations still require 180 guest frames.
    instruction_limit = '3800000' if args.wram else '1700000'
    if args.uploaded_effects:
        witness = 'uploaded-music-effects-after-startup.gb'
        events = [(0, 'none')]
        instruction_limit = '3700000'
    if args.uploaded_fade:
        witness = 'uploaded-music-fade.gb'
        events = [(0, 'none')]
        instruction_limit = '6900000'
    held = args.output / 'input.txt'
    held.write_text('GBB SGB input v1\n' + ''.join(f'{frame} {button}\n' for frame, button in events))
    results = {}
    source = args.firmware or args.suite
    for model in ('sgb1', 'sgb2'):
        firmware = source / f'{model}.program.rom'
        cartridge = args.suite / witness
        command = [str(args.trace), str(firmware), str(source / 'spc700.rom'),
                   f'--sync-gb-{model}', str(cartridge), str(source / f'{model}.boot.rom'),
                   '--instruction-limit', instruction_limit,
                   '--ppu-dma-timing',
                   '--native-gb-input', '--input-script', str(held)]
        if args.uploaded_fade:
            events_output = args.output / f'{model}.csv'
            command += ['--fractional-apu-sync', '--host-bus-timing', '--sound-event-trace-output',
                        str(events_output)]
        else:
            command += ['--core-apu-engine', '--allow-unanchored-pcm']
        # Keep the verified WRAM markers and trace log. The complete dump is
        # only needed for extraction and may contain private cartridge data.
        capture_dir = (TemporaryDirectory(prefix='gbb-sgb-wram-')
                       if args.wram else nullcontext(args.output))
        with capture_dir as directory:
            output = Path(directory) / f'{model}.{"wram" if args.wram else "wav"}'
            command += ['--host-wram-output' if args.wram else '--pcm-output', str(output)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            log = result.stdout + result.stderr
            (args.output / f'{model}.log').write_text(log)
            wram = output.read_bytes() if args.wram and output.is_file() else b''
        if result.returncode != 4 or 'SNES CPU trace reached instruction bound' not in log:
            raise RuntimeError(f'{model}: the CPU stopped before the observation bound')
        if 'SPC700 entered uploaded program at $0200 (entry $0200)' not in log:
            raise RuntimeError(f'{model}: the resident audio driver did not start')
        counters = re.search(r'SOUND_delivered=(\d+).*?GB_frames=(\d+).*?'
                             r'missing=\$0000 .*?PCM_nonzero=(\d+)', log)
        if counters is None:
            raise RuntimeError(f'{model}: missing ICD2 or PCM observations')
        sounds, frames, nonzero = map(int, counters.groups())
        results[model] = {
            'firmware_sha256': hashlib.sha256(firmware.read_bytes()).hexdigest(),
            'cartridge_sha256': hashlib.sha256(cartridge.read_bytes()).hexdigest(),
            'gb_frames': frames,
        }
        if args.wram:
            if len(wram) != 0x20000 or frames < 180:
                raise ValueError(f'{model}: incomplete WRAM observation')
            actual = {offset: wram[offset] for offset in WRAM_MARKERS}
            if actual != WRAM_MARKERS:
                raise ValueError(f'{model}: incorrect WRAM markers {actual}')
            results[model]['wram_markers'] = {f'{0x7E0000 + offset:06X}': f'{value:02X}'
                                             for offset, value in actual.items()}
            continue
        expected_sounds = 4 if args.uploaded_effects or args.uploaded_fade else 1
        if sounds != expected_sounds or frames < 58 or nonzero < 1000:
            raise RuntimeError(f'{model}: expected {expected_sounds} SOUND and audible PCM, got {counters.groups()}')
        if args.extended_effects and 'first SOUND packet= 41 30 19 00 80 ' not in log:
            raise RuntimeError(f'{model}: expected simultaneous A30 and B19')
        with wave.open(str(output), 'rb') as wav:
            if wav.getnchannels() != 2 or wav.getsampwidth() != 2 or wav.getnframes() < nonzero:
                raise ValueError(f'{model}: invalid stereo PCM artifact')
            if args.extended_effects:
                marker = re.search(r'first_audible_delivery_sample=(\d+)', log)
                count = re.search(r'post_audible_SOUND_nonzero=(\d+)', log)
                if marker is None or count is None:
                    raise ValueError(f'{model}: missing post-request PCM counters')
                wav.setpos(int(marker[1]))
                pcm = struct.iter_unpack('<hh', wav.readframes(wav.getnframes() - wav.tell()))
                observed = sum(bool(left or right) for left, right in pcm)
                if not observed or observed != int(count[1]):
                    raise ValueError(f'{model}: post-request PCM count disagrees with WAV')
                results[model]['post_audible_nonzero_samples'] = observed
            if args.uploaded_effects:
                results[model].update(measure_effects_during_music(wav, log, model))
            if args.uploaded_fade:
                results[model]['fade'] = measure_fade(events_output, wav, log)
        results[model].update(sound_packets_delivered=sounds, nonzero_pcm_samples=nonzero)
    report = json.dumps(results, indent=2)
    (args.output / 'report.json').write_text(report + '\n')
    print(report)


if __name__ == '__main__':
    main()
