#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the paired late-score-command observations with local retail firmware."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import LATE_VOICE_OPCODES, late_voice_opcode_probe

FIRST_PAIR = (0x0C, {2: 1068, 3: 2140})
CONTROL = (FIRST_PAIR, (0x0C, {2: 1132, 3: 2268}), (0x0C, {2: 1200, 3: 2404}),
           (0x0C, {2: 1272, 3: 2548}), (0x04, {2: 4284}), (0x04, {2: 4540}),
           (0x08, {3: 2700}), (0x08, {3: 2860}))


def observe(path):
    results = []
    for line in path.read_text().splitlines():
        frame, mask, *voices = line.split(',')
        pitches = {int(voice): int(pitch, 16)
                   for voice, pitch in (entry.split(':') for entry in voices)}
        results.append((int(frame), int(mask, 16), pitches))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mesen', type=Path)
    parser.add_argument('images', type=Path, help='caller-owned program and GB boot images')
    parser.add_argument('output', type=Path, help='new report directory')
    args = parser.parse_args()
    mesen, images, output = (path.resolve() for path in (args.mesen, args.images, args.output))
    lua = Path(__file__).with_suffix('.lua').resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {'mesen_sha256': hashlib.sha256(mesen.read_bytes()).hexdigest(), 'cases': {}}
    with TemporaryDirectory(prefix='gbb-sgb-late-voice-') as name:
        root = Path(name)
        firmware = root / 'Firmware'
        firmware.mkdir()
        app = root / 'Mesen'
        shutil.copy2(mesen, app)
        (root / 'settings.json').write_text('{}\n')
        for model in (1, 2):
            shutil.copyfile(images / f'sgb{model}.program.rom', firmware / f'SGB{model}.sfc')
            boot = 'sgb.boot.rom' if model == 1 else 'sgb2.boot.rom'
            shutil.copyfile(images / boot, firmware / ('sgb_boot.bin' if model == 1 else 'sgb2_boot.bin'))
        for case in LATE_VOICE_OPCODES:
            rom = root / f'{case}.gb'
            rom.write_bytes(late_voice_opcode_probe(case))
            for model in (1, 2):
                label = f'sgb{model}-{case}'
                keys = root / f'{label}.csv'
                env = dict(os.environ, GBB_SGB_KEYONS=str(keys))
                env.setdefault('SDL_AUDIODRIVER', 'dummy')
                command = [str(app), '--testRunner', '--timeout=120',
                           '--gameBoy.model=SuperGameboy', f'--gameBoy.useSgb2={str(model == 2).lower()}',
                           '--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros',
                           '--debug.scriptWindow.allowIoOsAccess=true', str(rom), str(lua)]
                run = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=135)
                if run.returncode:
                    (output / f'{label}.log').write_bytes(run.stdout + run.stderr)
                    raise ValueError(f'{label}: Mesen exited {run.returncode}')
                keyons = observe(keys)
                expected = CONTROL if case == 'control' else (FIRST_PAIR,)
                if tuple((mask, pitches) for _, mask, pitches in keyons) != expected:
                    raise ValueError(f'{label}: unexpected score key-ons {keyons}')
                report['cases'][label] = {'cartridge_sha256': hashlib.sha256(rom.read_bytes()).hexdigest(),
                                          'keyons': keyons}
                print(f'{label}: {len(keyons)} score key-ons', flush=True)
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
