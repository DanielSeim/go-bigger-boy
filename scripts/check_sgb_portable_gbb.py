#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify portable ROM startup and audible SOUND with the GBB diagnostic host."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import wave


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path, help='gameboy_snes_65c816_apu_trace executable')
    parser.add_argument('suite', type=Path, help='portable firmware build output')
    parser.add_argument('output', type=Path, help='fresh report directory')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    held = args.output / 'sound-input.txt'
    held.write_text('GBB SGB input v1\n30 right\n58 none\n')
    results = {}
    for model in ('sgb1', 'sgb2'):
        firmware = args.suite / f'{model}.program.rom'
        output = args.output / f'{model}.wav'
        command = [str(args.trace), str(firmware), str(args.suite / 'spc700.rom'),
                   f'--sync-gb-{model}', str(args.suite / 'audio-commands.gb'),
                   str(args.suite / f'{model}.boot.rom'), '--instruction-limit', '1150000',
                   '--ppu-dma-timing', '--core-apu-engine', '--allow-unanchored-pcm',
                   '--native-gb-input', '--input-script', str(held), '--pcm-output', str(output)]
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
        if sounds != 1 or frames < 58 or nonzero < 1000:
            raise RuntimeError(f'{model}: expected one delivered SOUND and audible PCM, got {counters.groups()}')
        with wave.open(str(output), 'rb') as wav:
            if wav.getnchannels() != 2 or wav.getsampwidth() != 2 or wav.getnframes() < nonzero:
                raise ValueError(f'{model}: invalid stereo PCM artifact')
        results[model] = {
            'firmware_sha256': hashlib.sha256(firmware.read_bytes()).hexdigest(),
            'gb_frames': frames, 'sound_packets_delivered': sounds, 'nonzero_pcm_samples': nonzero,
        }
    report = json.dumps(results, indent=2)
    (args.output / 'report.json').write_text(report + '\n')
    print(report)


if __name__ == '__main__':
    main()
