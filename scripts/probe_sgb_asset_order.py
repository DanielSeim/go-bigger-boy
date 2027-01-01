#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare equivalent SGB sound uploads in different asset/score orders."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from check_sgb_portable_duet import VENDOR_DSP_DIRECTORY, VENDOR_DSP_SQUARE
from build_sgb_vendor_music_fixture import (
    ACTIVE_CATALOG_ORDERS, APPENDED_SAMPLE_CASES, BOUND_CATALOG_UPDATES, BOUND_SAMPLE_UPDATES,
    BRR_ALTERNATE_LOOP_CASES, BRR_FLAG_CASES, BRR_SPLIT_CASES, ECHO_PRELOAD_CASES,
    ECHO_PRELOAD_MARKER, INITIAL_BRR, RAPID_FALLBACK_ECHO_CASES, REPLACEMENT_BRR, SCORE_ASSET_ORDERS,
    active_catalog_fixture, bank, bound_asset_fixture, brr_alternate_loop_sample, brr_flags_sample,
    brr_split_samples, build,
    compound_echo_score, payload,
)


ORDERS = {
    'score-first': ('score', 'sample', 'catalog'),
    'sample-first': ('sample', 'score', 'catalog'),
    'assets-first': ('assets', 'score'),
    'catalog-first': ('catalog', 'sample', 'score'),
    'early-sound': ('assets', 'score'),
}
LARGE_ASSET_ORDER = 'cache-overlap'
LARGE_ASSET_SCHEDULE = ('sample', 'sample-1', 'sample-2', 'sample-3',
                        'sample-4', 'sample-5', 'sample-6', 'sample-7', 'catalog', 'score')
ECHO_ASSET_ORDER = 'echo-overlap'
ECHO_ASSET_SCHEDULE = ('echo-score', 'score', 'sample-1', 'sample-2', 'sample-3-with-catalog')
ECHO_SAMPLE_ADDRESS = 0x88A0
ECHO_SAMPLE = bytes.fromhex('a3445566778899aabb')
ECHO_SCORE_NOTES = [(1068, VENDOR_DSP_SQUARE), (1602, 4), (1698, 4), (1800, 4)]
FALLBACK_ECHO_SCHEDULE = ('sample-preload', 'score', 'play', 'replay')
REJECTED_PRELOAD_SCHEDULES = {
    'rejected-preload': ('sample-preload', 'score', 'rejected-score', 'play'),
    'rejected-preload-catalog': ('sample-preload', 'score-and-catalog', 'rejected-score-with-slot', 'play'),
}
SCHEDULES = {**ORDERS, LARGE_ASSET_ORDER: LARGE_ASSET_SCHEDULE,
             ECHO_ASSET_ORDER: ECHO_ASSET_SCHEDULE,
             **dict.fromkeys(RAPID_FALLBACK_ECHO_CASES, FALLBACK_ECHO_SCHEDULE),
             **REJECTED_PRELOAD_SCHEDULES,
             **ACTIVE_CATALOG_ORDERS,
             **SCORE_ASSET_ORDERS,
             **BRR_FLAG_CASES,
             **BRR_SPLIT_CASES,
             **BRR_ALTERNATE_LOOP_CASES,
             **APPENDED_SAMPLE_CASES,
             **{case: ('assets-and-score', table) for case, table in BOUND_CATALOG_UPDATES.items()},
             **dict.fromkeys(BOUND_SAMPLE_UPDATES, ('assets-and-score', 'sample-overwrite'))}
BOUND_ASSET_UPDATES = (*BOUND_CATALOG_UPDATES, *BOUND_SAMPLE_UPDATES)
BRR_CASES = {**BRR_FLAG_CASES, **BRR_SPLIT_CASES, **BRR_ALTERNATE_LOOP_CASES}
LIVE_SCORE_UPDATES = ('score-only-after-play', 'score-with-live-sample-patch')
SCORE_SAMPLE_PATCHES = ('score-with-sample-patch', 'score-with-live-sample-patch', 'score-with-patch-and-instrument')
SCORE_INSTRUMENT_UPDATES = ('score-with-instrument', 'score-with-patch-and-instrument')
TWO_PLAYS = ('early-sound', ECHO_ASSET_ORDER, *RAPID_FALLBACK_ECHO_CASES,
             *ACTIVE_CATALOG_ORDERS, *BOUND_ASSET_UPDATES, *LIVE_SCORE_UPDATES,
             *(order for order in APPENDED_SAMPLE_CASES if order != 'sample-append-before-play'))
TRACE_LIMITS = {LARGE_ASSET_ORDER: '11200000', ECHO_ASSET_ORDER: '8600000',
                **dict.fromkeys(RAPID_FALLBACK_ECHO_CASES, '8500000'),
                **dict.fromkeys(REJECTED_PRELOAD_SCHEDULES, '8500000'),
                **dict.fromkeys((*ACTIVE_CATALOG_ORDERS, *BOUND_ASSET_UPDATES, *SCORE_ASSET_ORDERS, *BRR_CASES),
                                '5200000'),
                **dict.fromkeys(APPENDED_SAMPLE_CASES, '6500000')}
OBSERVATION_FIELDS = 720
FIRST = 0x7200
SECOND = 0xEE00


def fixture(order):
    if order == ECHO_ASSET_ORDER:
        return echo_overlap_fixture()
    if order in (*RAPID_FALLBACK_ECHO_CASES, *SCORE_ASSET_ORDERS, *BRR_CASES, *APPENDED_SAMPLE_CASES):
        return build(order)
    if order in REJECTED_PRELOAD_SCHEDULES:
        return compound_echo_score('resize-send', old_delay=1, new_delay=1, preload_size=0x9FB0,
                                   reject_before_play=True, preload_catalog=order == 'rejected-preload-catalog')
    if order in ACTIVE_CATALOG_ORDERS:
        return active_catalog_fixture(ACTIVE_CATALOG_ORDERS[order])
    if order in BOUND_ASSET_UPDATES:
        return bound_asset_fixture(order)
    authored = bytearray(bank(echo=False))
    notes = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127,
                   0xE7, 96, 16, 127, 0x98, 0xE0, 8, 0x99, 0x9A, 0))
    authored[0x60:0x90] = notes.ljust(48, b'\0')
    sample = ((FIRST, bytes((0xA3,)) + b'\x11' * 8),
              (SECOND, bytes((0xA3,)) + bytes((0x55, 0xFF)) * 4))
    catalog = ((0x4B10, struct.pack('<4H', FIRST, FIRST, SECOND, SECOND)),
               (0x4C5A, bytes((4, 0x8F, 0x6F, 0x40, 6, 0, 5, 0x8E, 0xAF, 0x60, 6, 0))))
    lists = {'score': ((0x2B00, authored),), 'sample': sample,
             'catalog': catalog, 'assets': catalog + sample}
    schedule = SCHEDULES[order]
    if order == LARGE_ASSET_ORDER:
        # A large upload crosses the boot cache at $CB00 after relocation.
        # Leave room for the second sample at $EE00 in the cartridge layout.
        extra = bytes(0x6E00)
        lists.update({f'sample-{1 + i // 0xFF8}': ((FIRST + 9 + i, extra[i:i + 0xFF8]),)
                      for i in range(0, len(extra), 0xFF8)})
    blocks = tuple(payload(lists[name]) for name in schedule)
    commands = [(35, b'\x49', index) for index in range(1, len(blocks))]
    play = bytes((0x41, 0, 0, 0, 1))
    if order == 'early-sound':
        commands.insert(0, (25, play, None))
    commands.append((35, play, None))
    markers = [((0x80, 0x57),) if packet == play else () for _, packet, _ in commands]
    return build_cartridge(blocks, commands, lead_frames=4,
                           io_writes=markers)


def echo_overlap_fixture():
    opening = bytearray(bank())
    opening[0x60:0x90] = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                              0xF7, 15, 32, 0, 0xF5, 4, 16, 24, 112, 127, 0x98, 0)).ljust(48, b'\0')
    score = bytearray(bank(echo=False))
    score[0x60:0x90] = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                            16, 127, 0x98, 0x99, 0x9A, 0)).ljust(48, b'\0')
    original_address = 0x4DB0
    marker_offset = ECHO_SAMPLE_ADDRESS - 0x5DB0
    samples = bytearray(0x2C00)
    samples[marker_offset:marker_offset + len(ECHO_SAMPLE)] = ECHO_SAMPLE
    first, second, third = ((original_address + offset, samples[offset:offset + 0xFF8])
                             for offset in range(0, len(samples), 0xFF8))
    pointer = original_address + marker_offset
    catalog = ((0x4B10, struct.pack('<HH', pointer, pointer)),
               (0x4C5A, bytes((4, 0x8F, 0x6F, 0x40, 6, 0))))
    chunks = (payload(((0x2B00, opening),)), payload(((0x2B00, score),)),
              payload((first,)), payload((second,)), payload(catalog + (third,)))
    play = bytes((0x41, 0, 0, 0, 1))
    return build_cartridge(chunks, ((96, play, None), (12, b'\x49', 1), (20, b'\x49', 2),
                                    (20, b'\x49', 3), (20, b'\x49', 4), (35, play, None)))


def observations(path, *, clock_field):
    registers = {}
    notes = []
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if 0x20 <= address <= 0x27 or 0x40 <= address <= 0x47:
                registers[address] = value
            if address == 0x4C:
                for voice in (2, 4):
                    if not value & (1 << voice):
                        continue
                    base = voice << 4
                    notes.append({
                        'time': int(row[clock_field]), 'voice': voice,
                        'pitch': registers.get(base + 2, 0) | registers.get(base + 3, 0) << 8,
                        'sample': registers.get(base + 4),
                        'envelope': [registers.get(base + offset) for offset in (5, 6, 7)],
                    })
    return notes


def mesen_sample_bytes(trace, field, start, size):
    with trace.open() as stream:
        observations = [(int(row['address']), int(row['value'])) for row in csv.DictReader(stream)
                        if row['kind'] == 'S' and int(row['field']) == field
                        and start <= int(row['address']) < start + size]
    expected_addresses = range(start, start + size)
    if [address for address, _ in observations] != list(expected_addresses):
        raise ValueError('incomplete Mesen audio RAM observation')
    return bytes(value for _, value in observations)


def observe_mesen(args, order, work, game, program, boot, ipl, fields, ram_start, ram_size, directory_start):
    executable = work / 'Mesen'
    source_script = Path(__file__).with_suffix('.lua').resolve()
    script = work / source_script.name
    if not executable.exists():
        shutil.copy2(args.mesen, executable)
        shutil.copyfile(source_script, script)
        firmware = work / 'Firmware'
        firmware.mkdir()
        model = int(args.model[-1])
        shutil.copyfile(program, firmware / f'SGB{model}.sfc')
        shutil.copyfile(boot, firmware / ('sgb_boot.bin' if model == 1 else 'sgb2_boot.bin'))
        (work / 'settings.json').write_text('{}\n')
    trace = work / f'{order}.csv'
    env = dict(os.environ, GBB_ORDER_TRACE=str(trace),
               GBB_ORDER_IPL='' if args.original else str(ipl.resolve()),
               GBB_ORDER_FIELDS=str(fields),
               GBB_ORDER_SAMPLE_START='', GBB_ORDER_SAMPLE_SIZE='',
               GBB_ORDER_DIRECTORY_START='' if directory_start is None else str(directory_start))
    if ram_size:
        env.update(GBB_ORDER_SAMPLE_START=str(ram_start), GBB_ORDER_SAMPLE_SIZE=str(ram_size))
    env.setdefault('SDL_AUDIODRIVER', 'dummy')
    expected_end = f'complete,{fields},0,0\n'
    command = [executable, '--testRunner', '--timeout=120', f'--snes.region={args.region.capitalize()}',
               '--gameBoy.model=SuperGameboy', f'--gameBoy.useSgb2={str(args.model == "sgb2").lower()}',
               '--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros',
               '--debug.scriptWindow.allowIoOsAccess=true', game, script]
    result = subprocess.run(command, cwd=work, env=env, capture_output=True, timeout=135)
    log = trace.read_text() if trace.is_file() else ''
    if result.returncode or not log.endswith(expected_end):
        diagnostics = (result.stdout + result.stderr).decode(errors='replace').strip()
        raise ValueError(f'{order}: Mesen exit {result.returncode} did not complete; '
                         f'last probe line {log.splitlines()[-1:]}, diagnostic {diagnostics[-350:]}')
    if not args.original and '\nopen-ipl-reset,0,65472,0\n' not in log:
        raise ValueError(f'{order}: Mesen did not execute the open IPL reset vector')
    requested = 2 if order in TWO_PLAYS else 1
    requests = [int(line.split(',')[1]) for line in log.splitlines() if line.startswith('play,')]
    return trace, (args.mesen, script), len(requests) == requested, requests


def run(args, order, work):
    game = work / f'{order}.gb'
    schedule = work / 'input.txt'
    trace = work / f'{order}.csv'
    program = args.images / f'{args.model}.program.rom'
    boot_name = 'sgb.boot.rom' if args.original and args.model == 'sgb1' else f'{args.model}.boot.rom'
    boot = args.images / boot_name
    ipl = args.images / 'spc700.rom'
    image = fixture(order)
    game.write_bytes(image)
    sample_bytes = None
    directory_start = None
    directory = None
    ram_start, ram_size = 0, 0
    if order == ECHO_ASSET_ORDER:
        ram_start, ram_size = ECHO_SAMPLE_ADDRESS, len(ECHO_SAMPLE)
    elif order in RAPID_FALLBACK_ECHO_CASES:
        ram_start, ram_size = 0x5DB0, ECHO_PRELOAD_CASES[order][0]
    elif order in REJECTED_PRELOAD_SCHEDULES:
        ram_start, ram_size = 0x5DB0, 0x9FB0
    elif order in ('catalog-update-directory', 'catalog-update-directory-invalid'):
        ram_start, ram_size = (0x4B10 if args.original else VENDOR_DSP_DIRECTORY + 0x10), 4
    elif order in BOUND_SAMPLE_UPDATES:
        ram_start, ram_size = (0x7200 if args.original else 0x5DB0), len(REPLACEMENT_BRR)
    elif order in SCORE_ASSET_ORDERS:
        legacy = order.startswith('score-only-legacy')
        ram_start, ram_size = (0x3B00 if legacy else (0x7200 if args.original else 0x5DB0)), len(INITIAL_BRR)
        if order == 'score-with-patch-and-instrument' and not args.original:
            ram_start += len(INITIAL_BRR)
    elif order in BRR_FLAG_CASES:
        ram_start, ram_size = (0x7200 if args.original else 0x5DB0), len(brr_flags_sample(order))
    elif order in BRR_SPLIT_CASES:
        loop, intro = brr_split_samples(order)
        ram_start, ram_size = (0x6300, 0xF00 + len(intro)) if args.original else (0x5DB0, len(loop + intro))
        directory_start = 0x4B10 if args.original else VENDOR_DSP_DIRECTORY + 0x10
    elif order in BRR_ALTERNATE_LOOP_CASES:
        original_base, original_start, original_loop, sample = brr_alternate_loop_sample(order)
        ram_start = original_base if args.original or original_base == 0x3B00 else 0x5DB0
        ram_size = len(sample)
        directory_start = 0x4B10 if args.original else VENDOR_DSP_DIRECTORY + 0x10
        expected_directory = (ram_start + original_start - original_base,
                              ram_start + original_loop - original_base)
    elif order in APPENDED_SAMPLE_CASES:
        old_size = 10 if order == 'sample-append-overlap' else 9
        ram_start, ram_size = ((0x6300, 0xF00 + old_size) if args.original else (0x5DB0, old_size + 9))
    if args.mesen:
        fields = OBSERVATION_FIELDS
        if not args.original and order in (*ACTIVE_CATALOG_ORDERS, *BOUND_ASSET_UPDATES,
                                           *SCORE_ASSET_ORDERS, *BRR_CASES, *APPENDED_SAMPLE_CASES):
            fields = 400
        if args.original and order in (*SCORE_ASSET_ORDERS, *BRR_CASES, *APPENDED_SAMPLE_CASES):
            fields = 1000
        if order in RAPID_FALLBACK_ECHO_CASES:
            fields = 600
        if order in REJECTED_PRELOAD_SCHEDULES:
            fields = 650
        trace, tools, score_requested, requests = observe_mesen(args, order, work, game, program, boot, ipl,
                                                               fields, ram_start, ram_size, directory_start)
        if directory_start is not None:
            directory = struct.unpack('<HH', mesen_sample_bytes(trace, fields, directory_start, 4))
        if ram_size:
            sample_bytes = mesen_sample_bytes(trace, fields, ram_start, ram_size)
    else:
        schedule.write_text('GBB SGB input v1\n0 none\n')
        command = [args.trace.resolve(), program.resolve(), ipl.resolve(), f'--sync-gb-{args.model}',
                   game, boot.resolve(), '--native-gb-input', '--input-script', schedule,
                   '--ppu-dma-timing', '--fractional-apu-sync', '--host-bus-timing',
                   '--instruction-limit', '11500000' if args.original else TRACE_LIMITS.get(order, '4000000'),
                   '--sound-event-trace-output', trace]
        if ram_size:
            ram = work / f'{order}-aram.bin'
            command.extend(('--apu-ram-output', ram))
        if order in (ECHO_ASSET_ORDER, *RAPID_FALLBACK_ECHO_CASES, *ACTIVE_CATALOG_ORDERS, *BOUND_ASSET_UPDATES,
                     *REJECTED_PRELOAD_SCHEDULES, *SCORE_ASSET_ORDERS, *BRR_CASES, *APPENDED_SAMPLE_CASES):
            command.append('--sound-notes-only')
        if args.original and args.model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=360)
        trace_error = None
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            trace_error = (f'GBB trace exited {result.returncode}: '
                           f'{result.stderr.decode(errors="replace").strip()[-350:]}')
            if not args.allow_trace_fault:
                raise ValueError(f'{order}: {trace_error}')
        delivered = re.findall(rb'\bSOUND_delivered=(\d+)\b', result.stderr)
        requests = 2 if order in TWO_PLAYS else 1
        score_requested = bool(delivered and int(delivered[-1]) == requests)
        requests = [int(value) for value in re.findall(
            rb'^host SOUND delivery index=\d+ GB_frame=\d+ GB_cycle=\d+ '
            rb'SNES_master_clock=\d+ PCM_sample=(\d+)',
            result.stdout, re.MULTILINE)]
        tools = (args.trace,)
        if trace_error:
            return {'order': list(SCHEDULES[order]),
                    'cartridge_sha256': hashlib.sha256(image).hexdigest(),
                    'image_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                     for path in (program, ipl, boot, *tools)},
                    'matched': False, 'trace_error': trace_error}
        if ram_size:
            contents = ram.read_bytes()
            if len(contents) != 65536:
                raise ValueError('incomplete audio RAM capture')
            sample_bytes = contents[ram_start:ram_start + ram_size]
            if directory_start is not None:
                directory = struct.unpack_from('<HH', contents, directory_start)
    key_ons = observations(trace, clock_field='field' if args.mesen else 'pcm_sample')
    notes = [note for note in key_ons if note['voice'] == 2]
    expected_pitches = (1602, 1698, 1800)
    expected_sources = (4, 5, 5)
    expected_adsr = ([0x8F, 0x6F], [0x8E, 0xAF], [0x8E, 0xAF])
    requested_notes = notes[-3:] if args.original or order == 'early-sound' else notes
    matched = (score_requested and len(requested_notes) == 3 and all(
        note['pitch'] == pitch and note['sample'] == sample and note['envelope'][:2] == adsr
        for note, pitch, sample, adsr in zip(requested_notes, expected_pitches, expected_sources, expected_adsr)))
    resident_key_ons = [note for note in key_ons if note['voice'] == 4]
    if len(notes) > 3:
        resident_key_ons.extend(notes[:-3])
        resident_key_ons.sort(key=lambda note: note['time'])
    resident_before_score = (any(requests[0] <= note['time'] < requests[1] for note in resident_key_ons)
                             if order == 'early-sound' and len(requests) == 2 else None)
    images = (program, boot, *tools)
    if not args.mesen or not args.original:
        images += (ipl,)
    extra = {}
    if order in SCORE_ASSET_ORDERS:
        passages = [[(note['pitch'], note['sample']) for note in notes if start <= note['time'] < end]
                    for start, end in zip(requests, (*requests[1:], float('inf')))]
        replacement = [(1602, 4), (1698, 4), (1800, 4)]
        if order in SCORE_INSTRUMENT_UPDATES:
            replacement = [(1068, 4), (1132, 4), (1200, 4)]
        if order == 'score-only-legacy-overlap':
            replacement = [(pitch, 0 if args.original else VENDOR_DSP_SQUARE) for pitch in (1068, 1132, 1200)]
        expected = [replacement]
        if order in LIVE_SCORE_UPDATES:
            expected.insert(0, [(1602, 4), (1698, 4), (3210, 4)])
        expected_brr = bytes(ram_size) if order == 'score-only-legacy-overlap' else INITIAL_BRR
        if order in SCORE_SAMPLE_PATCHES or order == 'score-only-legacy-replaced-brr':
            expected_brr = REPLACEMENT_BRR
        matched = score_requested and passages == expected and sample_bytes == expected_brr
        if order == 'score-only-legacy-replaced-brr':
            # SGB2's earlier termination is present in the non-overlapping
            # reference control as well. Keep the complete portable phrase.
            if args.original and args.model == 'sgb2':
                matched = score_requested and passages == [replacement[:1]] and sample_bytes == expected_brr
            matched = matched and all(note['envelope'] == [0x8F, 0x6F, 0x40]
                                      for note in notes if note['time'] >= requests[0])
        if order == 'score-only-legacy-overlap' and args.original:
            # The reference observes an overwritten BRR source. Its
            # subsequent playback is outside the portable bounds contract.
            matched = None
        if order in SCORE_INSTRUMENT_UPDATES:
            matched = matched and all(note['envelope'] == [0x8E, 0xAF, 0x60]
                                      for note in notes if note['time'] >= requests[0])
        extra = {'passages': passages, 'sample_address': ram_start, 'sample_bytes': sample_bytes.hex()}
    elif order in APPENDED_SAMPLE_CASES:
        passages = [[(note['pitch'], note['sample']) for note in notes if start <= note['time'] < end]
                    for start, end in zip(requests, (*requests[1:], float('inf')))]
        opening = [(1602, 4), (1698, 4), (3210, 4)]
        updated = [(1602, 4), (1698, 5), (3210, 4)]
        prior_brr = bytes.fromhex('a355443322eeddbbaa') if order == 'sample-append-and-patch' else INITIAL_BRR
        if order == 'sample-append-malformed':
            expected, added_brr = [opening, opening], bytes(9)
        else:
            expected = [opening, updated] if order in TWO_PLAYS else [updated]
            added_brr = REPLACEMENT_BRR
        if order == 'sample-append-overlap':
            prior_brr = INITIAL_BRR[:1] + REPLACEMENT_BRR
        if args.original:
            samples = sample_bytes[-len(prior_brr):] + sample_bytes[:9]
        else:
            samples = sample_bytes
        matched = score_requested and passages == expected and samples == prior_brr + added_brr
        extra = {'passages': passages, 'prior_and_added_brr': samples.hex()}
    elif order in BRR_CASES:
        expected = [] if order.endswith('-invalid') else [(1602, 4), (1698, 4), (3210, 4)]
        observed = [(note['pitch'], note['sample']) for note in notes if note['time'] >= requests[0]] if requests else []
        if order in BRR_SPLIT_CASES:
            samples = loop + intro
            sample_bytes = sample_bytes[:len(loop)] + sample_bytes[-len(intro):]
            expected_directory = (0x7200, 0x6300) if args.original else (ram_start + len(loop), ram_start)
        elif order in BRR_ALTERNATE_LOOP_CASES:
            samples = sample
        else:
            samples = brr_flags_sample(order)
        matched = score_requested and observed == expected and sample_bytes == samples
        extra = {'passages': [observed], 'sample_address': ram_start, 'sample_bytes': sample_bytes.hex()}
        if directory is not None:
            extra['directory_start_loop'] = list(directory)
            if expected:
                matched = matched and directory == expected_directory
    elif order in ACTIVE_CATALOG_ORDERS:
        opening, uploaded = [], []
        if len(requests) == 2:
            start, replace = requests
            opening = [note['pitch'] for note in notes if start <= note['time'] < replace]
            uploaded = [(note['pitch'], note['sample'], note['envelope'])
                        for note in notes if replace <= note['time']]
        expected = [(pitch, 4, [0x8F, 0x6F, 0x40]) for pitch in expected_pitches]
        matched = score_requested and opening == [1068] and uploaded == expected
    elif order in BOUND_ASSET_UPDATES:
        opening, replayed = [], []
        if len(requests) == 2:
            start, replay = requests
            opening = [(note['pitch'], note['sample'], note['envelope'])
                       for note in notes if start <= note['time'] < replay]
            replayed = [(note['pitch'], note['sample'], note['envelope'])
                        for note in notes if replay <= note['time']]
        initial = [(1602, 4, [0x8F, 0x6F, 0x40])]
        if order == 'catalog-update-instrument':
            update = [(1602, 5, [0x8E, 0xAF, 0x60])]
            matched = score_requested and opening == initial and replayed == update
        elif order == 'catalog-update-directory':
            pointer = 0x7209 if args.original else 0x5DB9
            matched = (score_requested and opening == initial and replayed == initial
                       and sample_bytes == struct.pack('<HH', pointer, pointer))
            extra = {'directory_address': ram_start, 'directory_bytes': sample_bytes.hex()}
        elif order == 'catalog-update-directory-invalid':
            matched = (score_requested and opening == initial and not replayed
                       and sample_bytes == bytes.fromhex('b05db05d'))
            extra = {'directory_address': ram_start, 'directory_bytes': sample_bytes.hex()}
        else:
            matched = (score_requested and opening == initial and replayed == initial
                       and sample_bytes == REPLACEMENT_BRR)
            extra = {'sample_address': ram_start, 'sample_bytes': sample_bytes.hex()}
    elif order == ECHO_ASSET_ORDER:
        observed_notes = [(note['pitch'], note['sample']) for note in notes]
        replacement_observed = observed_notes == ECHO_SCORE_NOTES
        if args.mesen:
            # Mesen observes score playback directly through DSP key-ons.
            score_requested = None
            played = replacement_observed
        else:
            played = score_requested and replacement_observed
        matched = played and sample_bytes == ECHO_SAMPLE
        extra = {'sample_address': ECHO_SAMPLE_ADDRESS, 'sample_bytes': sample_bytes.hex(),
                 'replacement_score_observed': replacement_observed}
    elif order in RAPID_FALLBACK_ECHO_CASES:
        expected = bytes(ram_size - len(ECHO_PRELOAD_MARKER)) + ECHO_PRELOAD_MARKER
        intact = sample_bytes == expected
        if args.mesen:
            # This cartridge has no command marker. The trace observes both
            # passages' DSP key-ons directly, as with the echo-overlap case.
            score_requested = None
        matched = (score_requested is not False and intact and
                   [note['pitch'] for note in notes] == [1068, 1132, 1200] * 2)
        extra = {'sample_address': ram_start, 'packed_sample_bytes': ram_size,
                 'packed_samples_intact': intact}
    elif order in REJECTED_PRELOAD_SCHEDULES:
        expected = bytes(ram_size - len(ECHO_PRELOAD_MARKER)) + ECHO_PRELOAD_MARKER
        differences = sum(a != b for a, b in zip(sample_bytes, expected))
        catalog = order == 'rejected-preload-catalog'
        pitches = (1602, 1698, 1800) if catalog else (1068, 1132, 1200)
        expected_notes = [(pitch, 4 if catalog else VENDOR_DSP_SQUARE) for pitch in pitches]
        if args.mesen:
            score_requested = None
        matched = (score_requested is not False and differences == 0 and
                   [(note['pitch'], note['sample']) for note in notes] == expected_notes)
        extra = {'sample_address': ram_start, 'packed_sample_bytes': ram_size,
                 'different_packed_bytes': differences, 'marker': sample_bytes[-len(ECHO_PRELOAD_MARKER):].hex()}
    return {'order': list(SCHEDULES[order]), 'cartridge_sha256': hashlib.sha256(image).hexdigest(),
            'image_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in images},
            'score_requested': score_requested, 'matched': matched, 'voice_2_key_ons': notes,
            'resident_key_ons': resident_key_ons, 'resident_before_score': resident_before_score,
            'marked_request_times': requests, **extra}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    engine = parser.add_mutually_exclusive_group(required=True)
    engine.add_argument('--trace', type=Path, help='GBB bounded APU trace executable')
    engine.add_argument('--mesen', type=Path, help='Mesen standalone executable')
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--region', choices=('ntsc', 'pal'), default='ntsc',
                        help='Mesen video region; GBB instead follows the image region byte')
    parser.add_argument('--original', action='store_true', help='use caller-owned original images and clock profile')
    parser.add_argument('--order', choices=SCHEDULES, action='append')
    parser.add_argument('--require-match', action='store_true', help='fail if any upload-order contract fails')
    parser.add_argument('--require-resident', action='store_true',
                        help='require an observable resident note during early-sound')
    parser.add_argument('--allow-trace-fault', action='store_true',
                        help='record a GBB trace fault in the report for a before/after comparison')
    args = parser.parse_args()
    if args.allow_trace_fault and (not args.trace or args.require_match or args.require_resident):
        parser.error('--allow-trace-fault requires a GBB observation without strict result checks')
    if args.require_resident and 'early-sound' not in (args.order or ORDERS):
        parser.error('--require-resident requires the early-sound case')
    if set(args.order or ()) & {ECHO_ASSET_ORDER, *RAPID_FALLBACK_ECHO_CASES, *REJECTED_PRELOAD_SCHEDULES} and (
            args.original or args.allow_trace_fault):
        parser.error('echo asset probes require a portable image and audio RAM capture')
    if args.original and 'catalog-update-directory-invalid' in (args.order or ()):
        parser.error('the malformed catalog rejection control applies to the portable player')
    if args.original and any(order in BRR_CASES and order.endswith('-invalid') for order in args.order or ()):
        parser.error('the malformed sample rejection controls apply to the portable player')
    if args.original and 'sample-append-malformed' in (args.order or ()):
        parser.error('the malformed sample rejection control applies to the portable player')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        program = args.images / f'{args.model}.program.rom'
        header_region = program.read_bytes()[0x7FD9:0x7FDA]
        region = args.region if args.mesen else {b'\0': 'ntsc', b'\x02': 'pal'}.get(header_region)
        if region is None:
            raise ValueError('unrecognized program video region')
        with TemporaryDirectory(prefix='gbb-sgb-asset-order-') as name:
            results = {order: run(args, order, Path(name)) for order in dict.fromkeys(args.order or ORDERS)}
        with args.output.open('x') as stream:
            json.dump({'model': args.model, 'region': region, 'original': args.original,
                       'engine': 'Mesen' if args.mesen else 'GBB',
                       'time_unit': 'SNES fields' if args.mesen else 'PCM sample indices',
                       'cases': results}, stream, indent=2)
            stream.write('\n')
        failed = [name for name, result in results.items() if not result['matched']]
        if args.require_match and failed:
            raise ValueError(f'upload-order contract failed for {", ".join(failed)}; see {args.output}')
        if args.require_resident and not results['early-sound']['resident_before_score']:
            raise ValueError(f'resident playback did not precede the score upload; see {args.output}')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'SGB asset order probe failed: {error}\n')


if __name__ == '__main__':
    main()
