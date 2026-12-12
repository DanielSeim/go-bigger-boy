#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise portable firmware with the bounded GBB diagnostic host."""

import argparse
from array import array
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import wave


WRAM_MARKERS = {0x1820: 0x12, 0xB110: 0xD2, 0xBFFF: 0x53, 0x1F110: 0xB4, 0x1FFFF: 0xA6}
WRAM_EVENTS = [
    (30, 'right'), (38, 'none'), (45, 'left'), (53, 'none'),
    (60, 'up'), (68, 'none'), (75, 'down'), (100, 'none'),
    (105, 'a'), (114, 'none'), (120, 'b'), (129, 'none'),
    (135, 'select'), (164, 'none'), (170, 'start'), (180, 'none'),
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
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    button = 'start' if args.extended_effects else 'right'
    events = WRAM_EVENTS if args.wram else [(30, button), (58, 'none')]
    witness = 'wram-commands.gb' if args.wram else 'all-effects.gb' if args.extended_effects else 'audio-commands.gb'
    instruction_limit = '3100000' if args.wram else '1150000'
    if args.uploaded_effects:
        witness = 'uploaded-music-effects.gb'
        events = [(0, 'none')]
        instruction_limit = '2400000'
    held = args.output / 'input.txt'
    held.write_text('GBB SGB input v1\n' + ''.join(f'{frame} {button}\n' for frame, button in events))
    results = {}
    for model in ('sgb1', 'sgb2'):
        firmware = args.suite / f'{model}.program.rom'
        output = args.output / f'{model}.{"wram" if args.wram else "wav"}'
        cartridge = args.suite / witness
        command = [str(args.trace), str(firmware), str(args.suite / 'spc700.rom'),
                   f'--sync-gb-{model}', str(cartridge), str(args.suite / f'{model}.boot.rom'),
                   '--instruction-limit', instruction_limit,
                   '--ppu-dma-timing', '--core-apu-engine', '--allow-unanchored-pcm',
                   '--native-gb-input', '--input-script', str(held),
                   '--host-wram-output' if args.wram else '--pcm-output', str(output)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        log = result.stdout + result.stderr
        (args.output / f'{model}.log').write_text(log)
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
            wram = output.read_bytes()
            if len(wram) != 0x20000 or frames < 180:
                raise ValueError(f'{model}: incomplete WRAM observation')
            actual = {offset: wram[offset] for offset in WRAM_MARKERS}
            if actual != WRAM_MARKERS:
                raise ValueError(f'{model}: incorrect WRAM markers {actual}')
            results[model]['wram_markers'] = {f'{0x7E0000 + offset:06X}': f'{value:02X}'
                                             for offset, value in actual.items()}
            continue
        expected_sounds = 4 if args.uploaded_effects else 1
        if sounds != expected_sounds or frames < 58 or nonzero < 1000:
            raise RuntimeError(f'{model}: expected {expected_sounds} SOUND and audible PCM, got {counters.groups()}')
        if args.extended_effects and 'first SOUND packet= 41 30 19 00 80 ' not in log:
            raise RuntimeError(f'{model}: expected simultaneous A30 and B19')
        with wave.open(str(output), 'rb') as wav:
            if wav.getnchannels() != 2 or wav.getsampwidth() != 2 or wav.getnframes() < nonzero:
                raise ValueError(f'{model}: invalid stereo PCM artifact')
            if args.uploaded_effects:
                results[model].update(measure_effects_during_music(wav, log, model))
        results[model].update(sound_packets_delivered=sounds, nonzero_pcm_samples=nonzero)
    report = json.dumps(results, indent=2)
    (args.output / 'report.json').write_text(report + '\n')
    print(report)


if __name__ == '__main__':
    main()
