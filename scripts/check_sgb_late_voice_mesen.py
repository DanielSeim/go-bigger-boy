#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure authored score playback with caller-supplied SGB programs in Mesen."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_subroutine_fixture import ZERO_CALL_CASES, build_zero_call
from build_sgb_vendor_music_fixture import (
    EMPTY_CHANNEL_CASES, FAST_LONG_SCORE_CASES, LONG_SCORE_CASES, LATE_VOICE_OPCODES, MAX_COUNT_SCORE_CASES,
    WIDE_COUNTED_CASES, WIDE_HISTORY_RESET_CASE, WIDE_PHRASE_LOOP_CASES,
    empty_channel_score, late_voice_opcode_probe, long_score,
)
from check_sgb_portable_duet import verify_zero_call_notes
from probe_sgb_score_limits import verify as verify_score_limits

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
    long_score_case = parser.add_mutually_exclusive_group()
    long_score_case.add_argument('--long-score', dest='long_score', action='store_const', const='notes-1280-tie',
                                 help='check the 1280-event traversal')
    long_score_case.add_argument('--score-case', dest='long_score',
                                 choices=FAST_LONG_SCORE_CASES + EMPTY_CHANNEL_CASES + ('notes-call-loop',) + tuple(
                                     case for case in LONG_SCORE_CASES
                                     if case.startswith('patterns-') and case != WIDE_HISTORY_RESET_CASE),
                                 help='check an authored long score in pitch order')
    long_score_case.add_argument('--zero-call', action='store_true',
                                 help='check zero-count calls in solo, paired and tied passages')
    parser.add_argument('--model', choices=(1, 2), type=int,
                        help='check one original board instead of both')
    parser.add_argument('--timeout', type=int, help='set a wall-clock limit in seconds')
    args = parser.parse_args()
    if args.timeout is not None and not 1 <= args.timeout <= 1200:
        parser.error('--timeout must be between 1 and 1200 seconds')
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
        models = (args.model,) if args.model else (1, 2)
        for model in models:
            program = f'sgb{model}.program.rom'
            shutil.copyfile(images / program, firmware / f'SGB{model}.sfc')
            boot = 'sgb.boot.rom' if model == 1 else 'sgb2.boot.rom'
            shutil.copyfile(images / boot, firmware / ('sgb_boot.bin' if model == 1 else 'sgb2_boot.bin'))
        cases = ZERO_CALL_CASES if args.zero_call else (args.long_score,) if args.long_score else LATE_VOICE_OPCODES
        for case in cases:
            rom = root / f'{case}.gb'
            if args.zero_call:
                rom.write_bytes(build_zero_call(case))
            elif case in EMPTY_CHANNEL_CASES:
                rom.write_bytes(empty_channel_score(case))
            else:
                rom.write_bytes(long_score(case) if args.long_score else late_voice_opcode_probe(case))
            for model in models:
                label = f'sgb{model}-{case}'
                keys = root / f'{label}.csv'
                env = dict(os.environ, GBB_SGB_KEYONS=str(keys))
                for setting in ('GBB_SGB_MAX_KEYONS', 'GBB_SGB_LAST_FIELD'):
                    env.pop(setting, None)
                if args.long_score:
                    env.update(GBB_SGB_MAX_KEYONS='2048', GBB_SGB_LAST_FIELD='950')
                if args.zero_call:
                    env.update(GBB_SGB_MAX_KEYONS='12', GBB_SGB_LAST_FIELD='750')
                if args.long_score in ('patterns-384', 'patterns-512', *WIDE_PHRASE_LOOP_CASES, *WIDE_COUNTED_CASES):
                    env['GBB_SGB_LAST_FIELD'] = '1900'
                if args.long_score in MAX_COUNT_SCORE_CASES:
                    env.update(GBB_SGB_MAX_KEYONS='8192', GBB_SGB_LAST_FIELD='1400')
                if args.long_score == 'notes-7800':
                    env['GBB_SGB_LAST_FIELD'] = '1960'
                if args.long_score == 'notes-16656-read-limit':
                    env.update(GBB_SGB_MAX_KEYONS='16660', GBB_SGB_LAST_FIELD='3700')
                env.setdefault('SDL_AUDIODRIVER', 'dummy')
                timeout = args.timeout or (420 if args.long_score else 120)
                command = [str(app), '--testRunner', f'--timeout={timeout}', '--snes.region=Ntsc',
                           '--gameBoy.model=SuperGameboy', f'--gameBoy.useSgb2={str(model == 2).lower()}',
                           '--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros',
                           '--debug.scriptWindow.allowIoOsAccess=true', str(rom), str(lua)]
                run = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=timeout + 15)
                if run.returncode:
                    (output / f'{label}.log').write_bytes(run.stdout + run.stderr)
                    raise ValueError(f'{label}: Mesen exited {run.returncode}')
                keyons = observe(keys)
                entry = {'cartridge_sha256': hashlib.sha256(rom.read_bytes()).hexdigest(), 'keyons': keyons}
                if args.long_score or args.zero_call:
                    # Several DSP writes share a field observation. Use the independent
                    # run for pitch and event order, and GBB for fine-grained timing.
                    entry.update(clock_domain='NTSC fields', sha256={name: hashlib.sha256(
                        (images / name).read_bytes()).hexdigest() for name in (
                            f'sgb{model}.program.rom', 'sgb.boot.rom' if model == 1 else 'sgb2.boot.rom')})
                    if args.zero_call:
                        verify_zero_call_notes(keyons, case)
                    else:
                        verify_score_limits({'case': case, 'original': True, 'keyons': keyons}, check_timing=False)
                else:
                    expected = CONTROL if case == 'control' else (FIRST_PAIR,)
                    if tuple((mask, pitches) for _, mask, pitches in keyons) != expected:
                        raise ValueError(f'{label}: unexpected score key-ons {keyons}')
                report['cases'][label] = entry
                print(f'{label}: {len(keyons)} score key-ons', flush=True)
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
