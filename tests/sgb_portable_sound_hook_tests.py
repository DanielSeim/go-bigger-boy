#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise standalone SGB sound uploads in GBB."""

import argparse
from array import array
import csv
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_sgb_vendor_music_fixture import (
    ACTIVE_CATALOG_ORDERS, APPENDED_SAMPLE_CASES, BOUND_CATALOG_UPDATES, BOUND_SAMPLE_UPDATES,
    BRR_ALTERNATE_LOOP_CASES, BRR_FLAG_CASES, BRR_SPLIT_CASES,
    ECHO_PRELOAD_CASES, ECHO_PRELOAD_MARKER, RAPID_FALLBACK_ECHO_CASES, SCORE_ASSET_ORDERS,
    EMPTY_CHANNEL_CASES, MAX_COUNT_SCORE_CASES, PHRASE_EMPTY_STOP_CASES, PHRASE_LOOP_REJECTIONS,
    WIDE_COUNTED_CASES, WIDE_CROSS_LARGE_COUNTS, WIDE_CROSS_LARGE_INVALID_CASE,
    WIDE_HISTORY_RESET_CASE, WIDE_PHRASE_LOOP_CASES, WIDE_SCORE_CASES,
    build, compound_echo_score, modulation_peer_score,
)
from check_sgb_portable_duet import VENDOR_DSP_DIRECTORY, VENDOR_DSP_SQUARE, observe, verify_asset_redirect
from probe_sgb_asset_order import observations
from probe_sgb_boot_gain import build_resident_fade, measure as measure_boot_gain, verify_resident_fade

preload_size_48, echo_delay_48, _ = ECHO_PRELOAD_CASES['echo-preload-fallback-48']
FALLBACK_ECHO_CHECKS = {
    **{case: ECHO_PRELOAD_CASES[case] for case in RAPID_FALLBACK_ECHO_CASES},
    'echo-preload-fallback-40': (preload_size_48, echo_delay_48, 40),
}


def verify_first_play(trace, suite, work, model):
    cartridge = work / 'play-then-stop.gb'
    cartridge.write_bytes(build('stop'))
    inputs = work / 'play-then-stop.input'
    inputs.write_text('GBB SGB input v1\n0 none\n')
    events = work / f'{suite.name}-{model}-play-then-stop.csv'
    result = subprocess.run([trace, suite / f'{model}.program.rom', suite / 'spc700.rom',
                             f'--sync-gb-{model}', cartridge, suite / f'{model}.boot.rom',
                             '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                             '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit', '3300000',
                             '--sound-event-trace-output', events, '--sound-notes-only'],
                            capture_output=True, timeout=180)
    if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
        raise ValueError(f'{suite.name} {model}: incomplete play/stop capture')
    deliveries = [(int(sample), int(request, 16)) for sample, request in re.findall(
        rb'^host SOUND delivery [^\n]*PCM_sample=(\d+) packet= 41 00 00 00 (01|80) ', result.stdout,
        re.MULTILINE)]
    if [command for _, command in deliveries] != [1, 0x80]:
        raise ValueError(f'{suite.name} {model}: expected one play and one stop, observed {deliveries}')
    play, stop = (sample for sample, _ in deliveries)
    notes = [note for note in observations(events, clock_field='pcm_sample')
             if note['voice'] == 2 and note['time'] >= play]
    if (not notes or notes[0]['pitch'] != 1068 or
            not all(play <= note['time'] < stop for note in notes)):
        raise ValueError(f'{suite.name} {model}: wrong score onset or stop, observed {deliveries} and {notes}')


def verify_modulation_voices(trace, suite, work, model):
    inputs = work / 'modulation.input'
    inputs.write_text('GBB SGB input v1\n0 none\n')
    for mode in ('envelope', 'vibrato-fade', 'mixer'):
        observations = []
        for peer in (1, 4):
            cartridge = work / f'{mode}-{peer}.gb'
            cartridge.write_bytes(modulation_peer_score(mode, peer))
            events = cartridge.with_suffix('.csv')
            result = subprocess.run([trace, suite / f'{model}.program.rom', suite / 'spc700.rom',
                                     f'--sync-gb-{model}', cartridge, suite / f'{model}.boot.rom',
                                     '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                                     '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit', '4500000',
                                     '--sound-event-trace-output', events, '--sound-notes-only'],
                                    capture_output=True, timeout=220)
            if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
                raise ValueError(f'{suite.name} {model}: incomplete {mode} capture for voice {peer}')
            keyons = observe(events)
            if len(keyons) != 2 or any(mask != (1 | (1 << peer)) for _, mask, _ in keyons):
                raise ValueError(f'{mode} voice {peer}: expected two paired key-ons, observed {keyons}')

            # Compare the first note in both registers, with the second
            # key-on setup outside the measurement window. Move the peer
            # to a different hardware voice without changing its score.
            start, end = keyons[0][0], keyons[1][0] - 4096
            pitch_ranges = [[keyons[0][2][voice]] for voice in (0, peer)]
            low, high = (peer * 16 + 2, peer * 16 + 3)
            writes = {2: pitch_ranges[0][0] & 255, low: pitch_ranges[1][0] & 255}
            with events.open() as stream:
                for event in csv.DictReader(stream):
                    cycle, address, value = (int(event[k]) for k in ('spc_cycle', 'address', 'value'))
                    if event['kind'] != 'D' or not start < cycle < end:
                        continue
                    if address in writes:
                        writes[address] = value
                    elif address in (3, high):
                        pitch_ranges[int(address == high)].append(writes[address - 1] | value << 8)
            pitches = [tuple(pitch[voice] for voice in (0, peer)) for _, _, pitch in keyons]
            spans = [(min(pitch), max(pitch)) for pitch in pitch_ranges]
            observations.append((pitches, spans))
        minimum_span = {'envelope': (1000, 20), 'vibrato-fade': (5, 0), 'mixer': (0, 20)}[mode]
        if observations[0] != observations[1] or any(
                hi - lo < minimum for (lo, hi), minimum in zip(observations[0][1], minimum_span)):
            raise ValueError(f'{mode}: moving the peer changed the observed pitch trajectories: {observations}')
        if mode == 'vibrato-fade':
            low, high = observations[0][1][0]
            if high - low > 22:
                raise ValueError(f'{mode}: fade no longer limits pitch excursion: {low}–{high}')


def verify_preloaded_echo(trace, suite, work, model, *, preload_size, delay, replay_after=None,
                          reject_before_play=False, preload_catalog=False):
    cartridge = work / 'preload-before-echo.gb'
    cartridge.write_bytes(compound_echo_score('resize-send', old_delay=1, new_delay=delay,
                                              replay_after=replay_after, preload_size=preload_size,
                                              reject_before_play=reject_before_play,
                                              preload_catalog=preload_catalog))
    inputs = work / 'preload-before-echo.input'
    inputs.write_text('GBB SGB input v1\n0 none\n')
    case = 'catalog' if preload_catalog else 'echo'
    events = work / f'{suite.name}-{model}-preload-{case}-{preload_size:x}-{delay}-{replay_after}.csv'
    pcm = events.with_suffix('.wav')
    ram = events.with_suffix('.ram')
    result = subprocess.run([trace, suite / f'{model}.program.rom', suite / 'spc700.rom',
                             f'--sync-gb-{model}', cartridge, suite / f'{model}.boot.rom',
                             '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                             '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit', '8500000',
                             '--sound-event-trace-output', events, '--sound-notes-only', '--pcm-output', pcm,
                             '--apu-ram-output', ram], capture_output=True, timeout=220)
    if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
        detail = result.stderr.decode(errors='replace').strip().splitlines()[-1:]
        raise ValueError(f'{suite.name} {model}: incomplete preload echo capture ({result.returncode}): {detail}')
    plays = [int(sample) for sample in re.findall(
        rb'^host SOUND delivery [^\n]*PCM_sample=(\d+) packet= 41 00 00 00 01 ', result.stdout,
        re.MULTILINE)]
    notes = [note for note in observations(events, clock_field='pcm_sample') if note['voice'] == 2]
    pitches = [1602, 1698, 1800] if preload_catalog else [1068, 1132, 1200]
    expected_source = 4 if preload_catalog else VENDOR_DSP_SQUARE
    expected_notes = [(pitch, expected_source) for pitch in pitches]
    passages = [[(note['pitch'], note['sample']) for note in notes if start <= note['time'] < end]
                for start, end in zip(plays, (*plays[1:], float('inf')))]
    if passages != [expected_notes] * (1 + (replay_after is not None)):
        raise ValueError(f'{suite.name} {model}: expected three notes after each play, got {plays} and {notes}')
    packed = bytes(preload_size - len(ECHO_PRELOAD_MARKER)) + ECHO_PRELOAD_MARKER
    aram = ram.read_bytes()
    if aram[0x5DB0:0x5DB0 + len(packed)] != packed:
        raise ValueError(f'{suite.name} {model}: cleanup or echo touched packed sample bytes')
    if preload_catalog:
        # Source 4 relocates to the accepted sample marker. The rejected
        # source 5 must stay outside the active DSP directory.
        source = 0x5DB0 + preload_size - len(ECHO_PRELOAD_MARKER)
        if aram[VENDOR_DSP_DIRECTORY + 0x10:VENDOR_DSP_DIRECTORY + 0x18] != struct.pack('<4H', source, source, 0, 0):
            raise ValueError(f'{suite.name} {model}: rejected catalog changed the DSP directory')
        print(f'{suite.name} {model}: accepted catalog and {preload_size:#x} sample bytes intact')
        return
    with wave.open(str(pcm)) as source:
        samples = array('h')
        samples.frombytes(source.readframes(source.getnframes()))
    if sys.byteorder == 'big':
        samples.byteswap()
    start = notes[0]['time'] - 256
    peak = max(map(abs, samples[start * 2:]))
    if not 128 <= peak < 512:
        raise ValueError(f'{suite.name} {model}: unexpected fallback echo peak {peak}')
    print(f'{suite.name} {model}: {sum(map(len, passages))} expected notes, PCM peak {peak}, '
          f'{preload_size:#x} sample bytes intact')


def verify_rapid_streams(trace, suite, work, model):
    inputs = work / 'rapid-stream.input'
    inputs.write_text('GBB SGB input v1\n0 none\n')
    for case in ('asset-stream-rapid', 'asset-stream-capacity-rapid'):
        cartridge = work / f'{case}.gb'
        cartridge.write_bytes(build(case))
        events = work / f'{suite.name}-{model}-{case}.csv'
        result = subprocess.run([trace, suite / f'{model}.program.rom', suite / 'spc700.rom',
                                 f'--sync-gb-{model}', cartridge, suite / f'{model}.boot.rom',
                                 '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                                 '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit', '3300000',
                                 '--sound-event-trace-output', events, '--sound-notes-only'],
                                capture_output=True, timeout=180)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'{suite.name} {model} {case}: incomplete audio capture')
        if not re.search(rb'\bSOU_TRN=4\b', result.stderr):
            raise ValueError(f'{suite.name} {model} {case}: missing sound screen transfer')
        verify_asset_redirect(observe(events), events, sparse=case == 'asset-stream-capacity-rapid')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    witness = parser.add_mutually_exclusive_group()
    witness.add_argument('--first-play', action='store_true', help='check that a short score starts before stop')
    witness.add_argument('--resident-fade', action='store_true', help='check the resident stereo master fade')
    witness.add_argument('--fallback-echo', nargs='?', choices=FALLBACK_ECHO_CHECKS,
                         const='echo-preload-fallback-rapid',
                         help='check echo after overwriting the driver cache')
    witness.add_argument('--cached-echo', action='store_true', help='check rapid replay after a sample preload')
    witness.add_argument('--rejected-preload', action='store_true',
                         help='check that a rejected upload preserves a waiting score and packed samples')
    witness.add_argument('--asset-order', action='store_true', help='check uploads before the first score')
    witness.add_argument('--active-catalog', action='store_true', help='check split catalog uploads after playback')
    witness.add_argument('--bound-catalog', action='store_true', help='check updates to previously bound catalog slots')
    witness.add_argument('--bound-samples', action='store_true', help='check writes to samples already in the catalog')
    witness.add_argument('--modulation-voices', action='store_true', help='check independent modulation across voices')
    witness.add_argument('--score-only', action='store_true', help='check sample bindings across score replacements')
    witness.add_argument('--brr-flags', action='store_true', help='check BRR loop flags and bounded sample reads')
    witness.add_argument('--brr-split-loop', action='store_true', help='check BRR loops in disjoint sample uploads')
    witness.add_argument('--brr-alternate-loop', action='store_true',
                         help='check BRR loop targets in unvisited parts of an uploaded range')
    witness.add_argument('--appended-sample', action='store_true', help='check catalog retention when adding samples')
    witness.add_argument('--score-limits', action='store_true', help='check the extended event history')
    witness.add_argument('--score-capacity', action='store_true', help='check maximum count and final tie bits')
    witness.add_argument('--phrase-capacity', action='store_true', help='check long phrase lists and loop targets')
    witness.add_argument('--wide-phrase-branches', action='store_true',
                         help='check terminal branches beyond the compact phrase history')
    witness.add_argument('--wide-counted-branches', nargs='?', const='all',
                         choices=('all', 'finite', 'cross', 'terminal', 'selection', 'large-history'),
                         help='check finite repeats and their continuation beyond the compact phrase history')
    witness.add_argument('--empty-channels', action='store_true',
                         help='check termination at an empty channel table and playback of the next song')
    witness.add_argument('--wide-score', action='store_true', help='check long traversal and solo gate timing')
    witness.add_argument('--echo-restart', action='store_true', help='restart a score after a long echo resize')
    witness.add_argument('--echo-order',
                         choices=('pairs', 'send-first', 'fade-first', 'inhibit-first', 'reassign', 'feedback', 'filter',
                                  'resize', 'resize-delays', 'resize-follow', 'resize-inhibit', 'resize-fade',
                                  'resize-chains', 'resize-call-chains', 'resize-peer-chains', 'resize-solo-chains',
                                  'feedback-continuations', 'resize-deadlines'),
                         help='check observed order of echo commands')
    parser.add_argument('--region', choices=('ntsc', 'pal'))
    parser.add_argument('--model', choices=('sgb1', 'sgb2'))
    for tool in ('ca65', 'ld65', 'rgbasm', 'rgblink'):
        parser.add_argument(f'--{tool}', default=tool)
    args = parser.parse_args()
    scripts = ROOT / 'scripts'
    tool_args = [item for name in ('ca65', 'ld65', 'rgbasm', 'rgblink')
                 for item in (f'--{name}', getattr(args, name))]
    try:
        with TemporaryDirectory(prefix='gbb-sgb-sound-hook-contract-') as name:
            work = Path(name)
            regions = (args.region,) if args.region else ('ntsc', 'pal')
            models = (args.model,) if args.model else ('sgb1', 'sgb2')
            for region in regions:
                suite = work / region
                subprocess.run([sys.executable, '-B', scripts / 'build_sgb_portable.py', suite,
                                '--firmware-only', '--region', region, *tool_args], check=True, timeout=90)
                for model in models:
                    if args.resident_fade:
                        cartridge = work / 'resident-fade.gb'
                        cartridge.write_bytes(build_resident_fade())
                        verify_resident_fade(measure_boot_gain(args.trace.resolve(), suite, model,
                                                               cartridge, resident_fade=True))
                        continue
                    if args.first_play:
                        verify_first_play(args.trace.resolve(), suite, work, model)
                        continue
                    if args.fallback_echo:
                        size, delay, replay = FALLBACK_ECHO_CHECKS[args.fallback_echo]
                        verify_preloaded_echo(args.trace.resolve(), suite, work, model,
                                              preload_size=size, delay=delay, replay_after=replay)
                        continue
                    if args.cached_echo:
                        size, delay, replay = ECHO_PRELOAD_CASES['echo-preload-replay']
                        verify_preloaded_echo(args.trace.resolve(), suite, work, model,
                                              preload_size=size, delay=delay, replay_after=replay)
                        continue
                    if args.rejected_preload:
                        for catalog in (False, True):
                            verify_preloaded_echo(args.trace.resolve(), suite, work, model,
                                                  preload_size=0x9FB0, delay=1, reject_before_play=True,
                                                  preload_catalog=catalog)
                        continue
                    asset_cases = next((cases for enabled, cases in (
                        (args.active_catalog, ACTIVE_CATALOG_ORDERS),
                        (args.bound_catalog, BOUND_CATALOG_UPDATES),
                        (args.bound_samples, BOUND_SAMPLE_UPDATES),
                        (args.score_only, SCORE_ASSET_ORDERS),
                        (args.brr_flags, BRR_FLAG_CASES),
                        (args.brr_split_loop, BRR_SPLIT_CASES),
                        (args.brr_alternate_loop, BRR_ALTERNATE_LOOP_CASES),
                        (args.appended_sample, APPENDED_SAMPLE_CASES),
                    ) if enabled), None)
                    if asset_cases:
                        subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_asset_order.py',
                                        suite, work / f'{region}-{model}-catalog.json',
                                        '--trace', args.trace.resolve(), '--model', model,
                                        *(arg for case in asset_cases for arg in ('--order', case)),
                                        '--require-match'],
                                       check=True, timeout=360)
                        continue
                    if args.echo_restart:
                        print(f'{region} {model} echo restart', flush=True)
                        subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_echo_order.py',
                                        args.trace.resolve(), suite, work / f'{region}-{model}-restart.json',
                                        '--model', model, '--case', 'resize-send', '--old-delay', '1',
                                        '--new-delay', '8', '--ring-state', '--replay-after', '64', '--verify'],
                                       check=True, timeout=450)
                        continue
                    if args.echo_order:
                        print(f'{region} {model} {args.echo_order}', flush=True)
                        subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_echo_order.py',
                                        args.trace.resolve(), suite, work / f'{region}-{model}-echo.json',
                                        '--model', model, '--group', args.echo_order, '--verify'],
                                       check=True, timeout=570)
                        continue
                    if args.modulation_voices:
                        verify_modulation_voices(args.trace.resolve(), suite, work, model)
                        continue
                    if (args.score_limits or args.score_capacity or args.phrase_capacity
                            or args.wide_phrase_branches or args.wide_counted_branches
                            or args.empty_channels or args.wide_score):
                        if args.phrase_capacity:
                            cases = ('patterns-81', 'patterns-112', 'patterns-128', 'patterns-129-limit',
                                     'patterns-late-loop', 'patterns-255', 'patterns-255-late-loop',
                                     'patterns-256-limit', 'patterns-384', 'patterns-512')
                        elif args.wide_phrase_branches:
                            cases = (*WIDE_PHRASE_LOOP_CASES, *PHRASE_LOOP_REJECTIONS, *PHRASE_EMPTY_STOP_CASES)
                        elif args.wide_counted_branches:
                            group = args.wide_counted_branches
                            groups = {'finite': [], 'cross': [], 'terminal': [], 'selection': [],
                                      'large-history': []}
                            for case in WIDE_COUNTED_CASES:
                                if case == WIDE_HISTORY_RESET_CASE:
                                    groups['selection'].append(case)
                                elif case in WIDE_CROSS_LARGE_COUNTS or case == WIDE_CROSS_LARGE_INVALID_CASE:
                                    groups['large-history'].append(case)
                                elif case.endswith('-loop'):
                                    groups['terminal'].append(case)
                                elif '-cross-' in case:
                                    groups['cross'].append(case)
                                else:
                                    groups['finite'].append(case)
                            cases = WIDE_COUNTED_CASES if group == 'all' else groups[group]
                        elif args.empty_channels:
                            cases = EMPTY_CHANNEL_CASES
                        elif args.score_capacity:
                            cases = ('notes-1921-edge-tie', 'notes-1922-late-tie', 'notes-4095', 'notes-4095-tie')
                        elif args.wide_score:
                            cases = WIDE_SCORE_CASES
                        else:
                            cases = ('notes-1280-tie', 'notes-1281-limit', 'notes-1536-tie',
                                     'notes-1537-limit', 'notes-1920-tie', 'notes-1921-limit')
                        for case in cases:
                            print(f'{region} {model} {case}', flush=True)
                            timeout = (540 if case in ('notes-7800', 'notes-8200-read-limit',
                                                       'patterns-384', 'patterns-512', *PHRASE_EMPTY_STOP_CASES,
                                                       *WIDE_PHRASE_LOOP_CASES, *WIDE_COUNTED_CASES) else
                                       300 if case in MAX_COUNT_SCORE_CASES else 180)
                            subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_score_limits.py',
                                            args.trace.resolve(), suite, work / f'{region}-{model}-{case}.json',
                                            '--model', model, '--case', case, '--verify', '--timeout', str(timeout)],
                                           check=True, timeout=timeout + 10)
                        continue
                    if args.asset_order:
                        print(f'{region} {model} uploads before the first score', flush=True)
                        subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_asset_order.py',
                                        suite, work / f'{region}-{model}-asset-order.json',
                                        '--trace', args.trace.resolve(), '--model', model,
                                        '--order', 'sample-first', '--order', 'early-sound',
                                        '--order', 'echo-overlap',
                                        '--require-match', '--require-resident'], check=True, timeout=300)
                        if model == 'sgb1':
                            subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_asset_order.py',
                                            suite, work / f'{region}-{model}-cache-overlap.json',
                                            '--trace', args.trace.resolve(), '--model', model,
                                            '--order', 'cache-overlap', '--require-match'],
                                           check=True, timeout=180)
                        verify_rapid_streams(args.trace.resolve(), suite, work, model)
                        continue
                    for scenario, options in (('c573', ('--hook', 'c573')), ('c576', ('--hook', 'c576')),
                                              ('ownership', ('--port-ownership',))):
                        print(f'{region} {model} {scenario}', flush=True)
                        subprocess.run([sys.executable, '-B', scripts / 'probe_sgb_apu_takeover.py',
                                        args.trace.resolve(), suite, work / f'{region}-{model}-{scenario}.json',
                                        '--model', model, *options], check=True, timeout=90)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'portable SGB sound upload contract failed: {error}\n')


if __name__ == '__main__':
    main()
