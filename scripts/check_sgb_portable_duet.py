#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify clocked DSP key-ons for portable solo and two-track scores."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from build_sgb_portable import PAIRED_ECHO_WITNESSES, SOLO_ECHO_WITNESSES
from build_sgb_subroutine_fixture import ZERO_CALL_CASES
from build_sgb_polyphonic_fixture import VOICES
from build_sgb_score_boundary_controls_fixture import (
    ECHO_DISABLE_CATALOG, ECHO_DISABLE_SETTLED, ECHO_ORDERS, ECHO_ORDERS_SETTLED, ECHO_RESIZES,
)
from build_sgb_vendor_music_fixture import (
    ASSET_RELOCATION_CASES, ASSET_STREAM_CASES, ASSET_TUNING_CASE, ASSET_TUNING_WORDS, FAST_SAMPLE_STREAM_CASES,
    PHRASE_BRANCH_CASES, SCORE_RANGE_CASES, RESIDENT_CATALOG_CASES, resident_catalog_case,
    LOW_SAMPLE_SOURCE_CASES, LOW_SOURCE_SAMPLE, WIDE_SAMPLE_CATALOGS, SPLIT_SAMPLE_CATALOGS,
    FRAGMENTED_SAMPLE_CATALOGS, split_catalog_layout, RETAINED_SAMPLE_CASES, BRIDGED_SAMPLE_CASES, retained_sample_layout,
    SAMPLE_PREFLIGHT_OVERFLOW, SAME_SCREEN_SAMPLE_OVERLAP, STAGED_SAMPLE_OVERLAP, CACHE_RESUME_CASES, retained_queue_blocks,
    RETAINED_OVERLAP_CASES, retained_overlap_layout,
    BOUNDARY_CASES, BOUNDARY_CONTROL_CASES, LIVE_TEMPO_CASES, TEMPO_ORDER_CASES,
    SONG_GAIN_ORDER_CASES, VOICE_GAIN_ORDER_CASES, SOLO_GAIN_CASES, PAN_CANCEL_CASES, PAN_ASSIGN_CASES,
    PATTERN_LEADING_CASES,
    PATTERN_CARRY_CASES, PATTERN_TAIL_PAN_CASES, PATTERN_TAIL_GAIN_CASES, SOLO_TAIL_GAIN_CASES,
    VOICE_FADE_CASES, VOICE_BOUNDARY_CASES, PAIRED_ENVELOPE_CASES,
    PAIRED_SLIDE_CASES, PAIRED_TREMOLO_CASES, ENVELOPE_SLIDE_CASES,
    PATTERN_FINAL_CASES, PATTERN_HANDOFF_CASES, TRANSPOSE_OWNER_CASES, TRANSPOSE_TAIL_CASES)


NOTE_MASKS = (12, 4, 8, 0)
PITCHES = {2: 1068, 3: 1132}
VENDOR_DSP_DIRECTORY = 0xFF00
VENDOR_DSP_SQUARE = 0x26
VENDOR_DSP_TRIANGLE = 0x27
TIE_SLIDE_REFERENCE = (Path(__file__).resolve().parents[1] /
                       'tests/fixtures/sgb/portable/pitch-slide-tie-boundary.json')
LEADING_TIE_REFERENCE = (Path(__file__).resolve().parents[1] /
                         'tests/fixtures/sgb/portable/leading-score-ties.json')
VOICE_BOUNDARY_REFERENCE = LEADING_TIE_REFERENCE.with_name('paired-voice-gain-boundary.json')
LEADING_TIE_CASES = ('tie-invalid', 'poly-tie-invalid')


def observe(path, *, mask_only=0):
    registers = {}
    events = []
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            if address == 0x4C and value:
                voices = {voice: registers[voice * 16 + 2] | registers[voice * 16 + 3] << 8
                          for voice in range(8) if (value & ~mask_only) & (1 << voice)}
                events.append((int(row['spc_cycle']), value, voices))
    return events


def verify_leading_tie(events, model, cartridge):
    case = cartridge.stem.removeprefix('uploaded-music-')
    reference = json.loads(LEADING_TIE_REFERENCE.read_text())
    if reference['format'] != 'gbb-sgb-leading-score-ties-v1':
        raise ValueError('incompatible leading tie reference')
    expected = reference['models'][model]['cases'][case]
    if hashlib.sha256(cartridge.read_bytes()).hexdigest() != expected['cartridge_sha256']:
        raise ValueError('cartridge differs from the original leading tie witness')
    onsets = expected['keyons_spc_clocks']
    if [(mask, {str(voice): pitch for voice, pitch in notes.items()})
            for _, mask, notes in events] != [(mask, notes) for _, mask, notes in onsets]:
        raise ValueError(f'leading tie produced the wrong note sequence: {events}')
    # The existing paired scheduler qualification allows two Timer 0
    # periods for note spacing. The exact notes and masks are required.
    if any(abs(actual[0] - events[0][0] - ref[0]) > 4096
           for actual, ref in zip(events, onsets, strict=True)):
        raise ValueError(f'leading tie produced the wrong note intervals: {events}')


def verify_phrase(events, first_mask):
    expected = [(12, {2: 2140, 3: 2140})]
    if first_mask:
        expected.insert(0, (first_mask, {voice: pitch for voice, pitch in PITCHES.items()
                                         if first_mask & (1 << voice)}))
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'expected key-ons {expected}, observed {events}')
    if len(events) == 2 and not 85000 <= events[1][0] - events[0][0] <= 105000:
        raise ValueError(f'wrong elapsed time between the two patterns: {events}')


def verify_solo(events, voice):
    pitches = (1068, 1132, 1200, 1132, 1200, 1132, 1200, 2140)
    if [(mask, voices) for _, mask, voices in events] != [
            (1 << voice, {voice: pitch}) for pitch in pitches]:
        raise ValueError(f'wrong voice or finite call sequence: {events}')
    if any(not 84000 <= after[0] - before[0] <= 92000 for before, after in zip(events, events[1:])):
        raise ValueError(f'wrong elapsed time between solo notes: {events}')


def verify_call_replacement(events):
    expected = (1068, 1132, 1200, 1132, 1200)
    if len(events) != len(expected) or any(
            mask != 4 or voices.keys() != {2} or abs(voices[2] - pitch) > 5
            for (_, mask, voices), pitch in zip(events, expected)):
        raise ValueError(f'wrong single-record subroutine sequence: {events}')
    if any(not 84000 <= after[0] - before[0] <= 94000 for before, after in zip(events, events[1:])):
        raise ValueError(f'wrong elapsed time between repeated subroutine notes: {events}')


def verify_zero_call_notes(events, case):
    paired = case == 'call-zero-paired'
    first = (12, {2: 1068, 3: 1700}) if paired else (4, {2: 1068})
    expected = [first, (4, {2: 1132})]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'zero-count call must play the callee and end its track: {events}')


def verify_zero_call(events, trace, case):
    verify_zero_call_notes(events, case)
    tied = case == 'call-zero-tie'
    onset, after = (event[0] for event in events)
    span = after - onset
    low, high = (168_000, 184_000) if tied else (84_000, 94_000)
    if not low <= span <= high:
        raise ValueError(f'wrong zero-count call note spacing: {span}')
    with trace.open() as stream:
        releases = [int(row['spc_cycle']) - onset for row in csv.DictReader(stream)
                    if row['kind'] == 'D' and int(row['address']) == 0x5C
                    and int(row['value']) & 4 and onset < int(row['spc_cycle']) < after]
    if tied and any(0 < release <= span // 2 for release in releases):
        raise ValueError(f'the leading callee tie released the caller note early: {releases}')
    return {'interval': span, 'voice2_keyoffs_between_notes': releases}


def verify_multi(events, asynchronous=False):
    expected = [(12, {2: 1068, 3: 1132})]
    if asynchronous:
        expected.extend(((4, {2: 1132}), (8, {3: 1068})))
        bounds = ((40000, 48000), (17000, 26000), (63000, 80000))
    else:
        expected.append((12, {2: 1132, 3: 1068}))
        bounds = ((40000, 48000), (40000, 57000))
    expected.append((12, {2: 2140, 3: 2140}))
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong paired note sequence: {events}')
    if any(not low <= after[0]-before[0] <= high
           for (low, high), before, after in zip(bounds, events, events[1:])):
        raise ValueError(f'wrong elapsed time between paired notes: {events}')


def verify_invalid(events):
    if events:
        raise ValueError(f'a malformed later track played a valid prefix: {events}')


def verify_asset_tuning(events):
    expected = [(4, {2: (2268 * word // 1024) & 0xFFFF}) for word in ASSET_TUNING_WORDS]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong truncated or wrapped uploaded pitches: {events}')


def verify_three_note_score(events):
    if [(mask, voices) for _, mask, voices in events] != [(4, {2: pitch}) for pitch in (1068, 1132, 1200)]:
        raise ValueError(f'wrong three-note score sequence: {events}')


def verify_effect_allocation(events):
    score = [voices[6] for _, mask, voices in events if mask == 0x40]
    if score != [1068, 1132, 1200]:
        raise ValueError(f'effect displaced score voice 6: {events}')
    a_effects = [mask for _, mask, _ in events if mask & 0x80]
    b_effects = [mask for _, mask, _ in events if mask & 0x33]
    if a_effects != [0x80] or len(b_effects) != 1 or b_effects[0] != 0x33:
        raise ValueError(f'wrong DSP voices for overlapping A19/B03: {events}')


def verify_directory(events):
    expected = [(4, {2: pitch}) for pitch in (1068, 1132, 1200)]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong sounds for requests 4, 8, 15 and 16: {events}')


def verify_voice(events, voice):
    expected = [(1 << voice, {voice: pitch}) for pitch in (1068, 1132, 2140)]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong pitches or voice {voice}: {events}')
    if any(not 84000 <= after[0] - before[0] <= 92000 for before, after in zip(events, events[1:])):
        raise ValueError(f'wrong elapsed time between voice {voice} notes: {events}')


def verify_asset_redirect(events, trace, *, second_source=None, extended=False, sparse=False, catalog=None):
    reference = [{2: pitch} for pitch in (1602, 1698, 1800)]
    primary = [catalog[0] if catalog else (17 if extended else 4), 0x8F, 0x6F, 0x40]
    expected_setups = [[primary]] * len(reference)
    if extended or catalog:
        expected_setups[1:] = [[[catalog[1] if catalog else 31, 0x8E, 0xAF, 0x60]]] * 2
    elif sparse:
        expected_setups[1:] = [[[5, 0x8E, 0xAF, 0x60]]] * 2
    if second_source is not None:
        other = [second_source, 0x8E, 0xAF, 0x60]
        reference = [{2: 1602, 3: 534}, {2: 566, 3: 1698}, {2: 600, 3: 1800}]
        expected_setups = [[primary, other], [other, primary], [other, primary]]
    if [voices for _, _, voices in events] != reference:
        raise ValueError(f'wrong pitches for uploaded samples: {events}')
    registers, setups = {}, []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            if address == 0x4C and value & 4:
                setups.append([[registers.get(base + field) for field in range(4)]
                               for base in ((0x24, 0x34) if second_source is not None else (0x24,))])
    if setups != expected_setups:
        raise ValueError(f'wrong SRCN or envelope for uploaded samples: {setups}')
    return {'voice_setups': setups}


def sample_region_record(start, packed, size, index):
    offset = 0x5B80 + 6 * index
    expected = bytearray(struct.pack('<3H', start, start + size, (packed - start) & 0xFFFF))
    # These short scores record the first phrase address after asset validation.
    for address, value in ((0x5B80, 0x10), (0x5C7F, 0x2B)):
        if offset <= address < offset + len(expected):
            expected[address - offset] = value
    return offset, expected


def verify_sample_overlap(events, trace, path):
    result = verify_asset_redirect(events, trace, sparse=True)
    ram = path.read_bytes()
    packed = 0x5DB0
    expected = bytes.fromhex('a333333333dddddda355ff55ff55ff55ff')
    offset, region = sample_region_record(0x4DB0, packed, len(expected), 0)
    if (len(ram) != 0x10000 or ram[0x0524] != 1
            or ram[offset:offset + 6] != region
            or ram[packed:packed + len(expected)] != expected):
        raise ValueError('the sample overlap did not produce one range in upload order')
    if struct.unpack_from('<4H', ram, VENDOR_DSP_DIRECTORY + 0x10) != (packed, packed, packed + 8, packed + 8):
        raise ValueError('the overlapping sample pointers do not share the packed range')
    return {**result, 'packed_sample_bytes': len(expected)}


def verify_sparse_catalog_storage(path, *, count, staged, first_source):
    ram = path.read_bytes()
    middle = count // 2
    order = (*range(middle, count), *range(middle)) if staged else range(count)
    if len(ram) != 0x10000 or ram[0x0524] != count:
        raise ValueError(f'sparse catalog did not admit all {count} sample regions')
    expected = bytearray()
    for slot, sample in enumerate(order):
        packed = 0x5DB0 + 9 * slot
        source = first_source + sample
        dsp_slot = 0x24 + source if source < 2 else source
        directory = struct.unpack_from('<2H', ram, VENDOR_DSP_DIRECTORY + 4 * dsp_slot)
        start = 0x4DB0 + 0x100 * sample
        offset, wanted = sample_region_record(start, packed, 9, slot)
        if directory != (packed, packed) or ram[offset:offset + 6] != wanted:
            raise ValueError(f'wrong packed sample extent or DSP directory for sample {source}')
        expected.extend(bytes((0xA3, sample + 1)) + b'\x11' * 7)
    if ram[0x5DB0:0x5DB0 + len(expected)] != expected:
        raise ValueError('one or more packed sample blocks differ from the upload')
    return {'sparse_sample_runs': len(order), 'packed_sample_bytes': len(expected)}


def verify_split_catalog_storage(path, case):
    ram = path.read_bytes()
    directory, groups = split_catalog_layout(case)
    samples = [(start, data) for group in groups for start, data in group if start >= 0x4DB0]
    if case in FRAGMENTED_SAMPLE_CATALOGS:
        # Source-address continuity is independent of upload list order.
        # The complete intro of each sound precedes its disjoint loop in
        # the packed catalog, including where both neighbors are merged.
        samples_by_address = dict(samples)
        regions = []
        for start, loop in directory:
            data = bytearray()
            pointer = start
            while pointer in samples_by_address:
                block = samples_by_address.pop(pointer)
                data.extend(block)
                pointer += len(block)
            regions.extend(((start, bytes(data)), (loop, samples_by_address.pop(loop))))
        if FRAGMENTED_SAMPLE_CATALOGS[case].startswith('preflight-'):
            # These uploads send all sample starts before any loop.
            regions = regions[::2] + regions[1::2]
        if samples_by_address:
            raise ValueError(f'{case}: sample fixture includes unexpected fragments')
        samples = regions
    if len(ram) != 0x10000 or ram[0x0524] != len(samples):
        raise ValueError(f'{case}: expected {len(samples)} separate BRR regions')
    packed = 0x5DB0
    expected_samples = bytearray()
    relocated = {}
    for index, (start, data) in enumerate(samples):
        offset, record = sample_region_record(start, packed, len(data), index)
        if ram[offset:offset + 6] != record:
            raise ValueError(f'{case}: incorrect region record {index}')
        relocated[start] = packed
        expected_samples.extend(data)
        packed += len(data)
    for source, (start, loop) in enumerate(directory):
        slot = 0x24 + source if source < 2 else source
        entry = struct.unpack_from('<2H', ram, VENDOR_DSP_DIRECTORY + 4 * slot)
        if entry != (relocated[start], relocated[loop]):
            raise ValueError(f'{case}: incorrect start or loop for source {source}')
    if ram[0x5DB0:packed] != expected_samples:
        raise ValueError(f'{case}: uploaded BRR data differs at its packed address')
    return {'sparse_sample_runs': len(samples), 'packed_sample_bytes': len(expected_samples)}


def verify_retained_sample(events, trace, path, case):
    expected = [(4, {2: pitch}) for pitch in (1602, 1698, 1800)]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong notes after extending a retained sample: {events}')
    registers, setups = {}, []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            if address == 0x4C and value & 4:
                setups.append([registers.get(field) for field in range(0x24, 0x28)])
    pointers, uploads = retained_sample_layout(case)
    last_source = 0x25 if len(pointers) == 2 else len(pointers) - 1
    first_setup = [0x24, 0x8F, 0x6F, 0x40]
    if setups != [first_setup, [last_source, 0x8E, 0xAF, 0x60], first_setup]:
        raise ValueError(f'wrong retained sample source or envelope: {setups}')
    if '-queue-eight-full-overlap' in case:
        return verify_wide_sample_overlay(path, pointers, uploads, case, setups)
    parts = dict(block for group in uploads for block in group)
    followups = dict(block for group in retained_queue_blocks(case, pointers) for block in group)
    extra_regions = tuple(address for address in followups if address not in parts)
    if '-queue-five-full-overlap' in case:
        # A later full screen overlaps the first. Keep the final bytes
        # for the union, with the original first block's remaining tail.
        patch_start, patch_data = next(reversed(followups.items()))
        original_start = extra_regions[0]
        original_data = followups.pop(original_start)
        patch_end = patch_start + len(patch_data)
        followups[patch_start] += original_data[patch_end - original_start:]
        extra_regions = (patch_start, *extra_regions[1:-1])
    parts.update(followups)
    starts = [start for start, _ in pointers]
    layout = BRIDGED_SAMPLE_CASES.get(case, '')
    if layout == 'bridge-reverse':
        starts.reverse()
    # The large witness's loop ends immediately before source 1. Its
    # bytes can join that retained range once the first gap is open.
    large = RETAINED_SAMPLE_CASES.get(case) == 'large'
    inline_loops = layout.startswith(('bridges-', 'scratch-'))
    if large or inline_loops or layout.startswith(('append-', 'prepend-')):
        order = dict.fromkeys(address for pair in pointers for address in pair)
    else:
        order = dict.fromkeys(starts)
        order.update(dict.fromkeys(loop for _, loop in pointers))
    if layout.startswith('scratch-'):
        order.update(dict.fromkeys(start + 0x40 for start in starts))
    order.update(dict.fromkeys(extra_regions))
    samples = []
    for address in order:
        if address not in parts:
            continue
        data = bytearray(parts.pop(address))
        while address + len(data) in parts:
            next_address = address + len(data)
            if next_address in order and not (large or inline_loops):
                break
            data.extend(parts.pop(address + len(data)))
        samples.append((address, data))
    if parts:
        raise ValueError(f'{case}: sample fixture includes unexpected fragments')
    ram = path.read_bytes()
    packed = 0x5DB0
    offsets = {}
    for index, (address, data) in enumerate(samples):
        for pointer in order:
            if address <= pointer < address + len(data):
                offsets[pointer] = packed + pointer - address
        record_address, record = sample_region_record(address, packed, len(data), index)
        if ram[record_address:record_address + 6] != record or ram[packed:packed + len(data)] != data:
            raise ValueError(f'incorrect retained sample range at {address:04X}')
        packed += len(data)
    directory = tuple(offsets[address] for pair in pointers for address in pair)
    if ram[0x0524] != len(samples):
        raise ValueError('incorrect retained-sample map size')
    for source in range(len(pointers)):
        slot = 0x24 + source if source < 2 else source
        if struct.unpack_from('<2H', ram, VENDOR_DSP_DIRECTORY + 4 * slot) != directory[2 * source:2 * source + 2]:
            raise ValueError(f'incorrect retained sample directory for source {source}')
    return {'voice_setups': setups, 'packed_sample_bytes': packed - 0x5DB0}


def verify_wide_sample_overlay(path, pointers, uploads, case, setups):
    # Overlay the incoming bytes in upload order. Retained catalog
    # ranges stay ahead of the detached screens in the packed band.
    expected = {}
    followups = retained_queue_blocks(case, pointers)
    for group in (*uploads, *followups):
        for start, data in group:
            expected.update((start + offset, value) for offset, value in enumerate(data))
    ram = path.read_bytes()
    packed, offsets, index = 0x5DB0, {}, 0
    for start in dict.fromkeys(address for pair in pointers for address in pair):
        if start not in expected:
            continue
        data = bytearray()
        address = start
        while address in expected:
            offsets[address] = packed + len(data)
            data.append(expected.pop(address))
            address += 1
        record_address, record = sample_region_record(start, packed, len(data), index)
        if ram[record_address:record_address + 6] != record or ram[packed:packed + len(data)] != data:
            raise ValueError(f'{case}: incorrect retained range or sample data at {start:04X}')
        packed += len(data)
        index += 1
    for (start, data), in followups:
        if start not in expected:
            continue
        if any(address not in expected for address in range(start, start + len(data))):
            raise ValueError(f'{case}: expected a detached range at {start:04X}')
        data = bytes(expected.pop(address) for address in range(start, start + len(data)))
        record_address, record = sample_region_record(start, packed, len(data), index)
        if ram[record_address:record_address + 6] != record or ram[packed:packed + len(data)] != data:
            raise ValueError(f'{case}: incorrect detached range or sample data at {start:04X}')
        packed += len(data)
        index += 1
    if expected or ram[0x0524] != index:
        raise ValueError(f'{case}: missing retained or detached ranges')
    for source, (start, loop) in enumerate(pointers):
        slot = 0x24 + source if source < 2 else source
        if struct.unpack_from('<2H', ram, VENDOR_DSP_DIRECTORY + 4 * slot) != (offsets[start], offsets[loop]):
            raise ValueError(f'{case}: incorrect retained start or loop for source {source}')
    return {'voice_setups': setups, 'packed_sample_bytes': packed - 0x5DB0}


def verify_retained_overlap(events, trace, path, case):
    expected_notes = [(4, {2: pitch}) for pitch in (1602, 1698, 1800)]
    if [(mask, voices) for _, mask, voices in events] != expected_notes:
        raise ValueError(f'{case}: wrong notes after the sample overlay: {events}')
    registers = {}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if address == 0x24:
                registers[0x24] = value
            if address == 0x4C and value & 4 and registers.get(0x24) != 4:
                raise ValueError(f'{case}: the updated catalog did not select source 4')
    resident, update = retained_overlap_layout(case)
    sample = bytearray(27)
    for address, data in (*resident, update):
        offset = address - 0x9000
        sample[offset:offset + len(data)] = data
    ram = path.read_bytes()
    start, loop = struct.unpack_from('<HH', ram, VENDOR_DSP_DIRECTORY + 0x10)
    if (loop != start + 18 or ram[start:start + len(sample)] != sample or
            ram[0x5DB0:0x5DB9] != bytes.fromhex('a3 11 22 33 44 55 66 77 88')):
        raise ValueError(f'{case}: wrong BRR data, directory pointers or retained control sample')
    return {'directory': [start, loop], 'sample': sample.hex()}


def verify_low_sample_source(events, trace, ram, *, source):
    if [(mask, voices) for _, mask, voices in events] != [
            (4, {2: pitch}) for pitch in (1602, 1700, 1700)]:
        raise ValueError(f'wrong notes after uploading sample slot {source}: {events}')
    slot = 0x24 + source if source < 2 else source
    fields = range(0x24, 0x28)
    registers, onsets = dict.fromkeys(fields, 0), []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if address in registers:
                registers[address] = value
            if address == 0x4C and value & 4:
                onsets.append(tuple(registers[field] for field in fields))
    expected = [(slot, 0x8E, 0x77, 0x55), (VENDOR_DSP_SQUARE, 0x8F, 0x6F, 0x55),
                (VENDOR_DSP_TRIANGLE, 0x8E, 0xAF, 0x55)]
    if onsets != expected:
        raise ValueError(f'wrong uploaded or built-in sample selection: {onsets}')
    memory = ram.read_bytes()
    if len(memory) != 0x10000:
        raise ValueError('incomplete SPC RAM snapshot')
    directory = struct.unpack_from('<2H', memory, VENDOR_DSP_DIRECTORY + 4 * slot)
    if directory != (0x5DB0, 0x5DB0) or memory[0x5DB0:0x5DB9] != LOW_SOURCE_SAMPLE:
        raise ValueError('the uploaded waveform was not installed at its relocated DSP address')
    resident_entries = VENDOR_DSP_DIRECTORY + 4 * VENDOR_DSP_SQUARE
    square, square_loop, triangle, triangle_loop = struct.unpack_from('<4H', memory, resident_entries)
    if (square != square_loop or triangle != triangle_loop
            or memory[square:square + 9] != bytes.fromhex('a3 33 33 33 33 dd dd dd dd')
            or memory[triangle:triangle + 9] != bytes.fromhex('a3 01 23 43 21 0f ed cd ef')):
        raise ValueError('the upload displaced a built-in waveform')
    return {'voice_setups': onsets, 'uploaded_directory': directory, 'built_in_samples': [square, triangle]}


def verify_contiguous_sample_storage(path, *, full=True):
    ram = path.read_bytes()
    if len(ram) != 0x10000:
        raise ValueError('incomplete SPC RAM snapshot')
    # One admitted region must cover the whole caller span. A partial set
    # could still key on the same samples if a rejected chunk contained zeros.
    length = 0xA150 if full else 0x2C00
    end = 0x5DB0 + length
    last_sample = end - 9
    region = struct.unpack_from('<3H', ram, 0x5B80)
    if (ram[0x0524] != 1 or region != (0x4D10, 0x4DB0 + length, 0x1000) or
            struct.unpack_from('<4H', ram, VENDOR_DSP_DIRECTORY + 0x10) != (0x5DB0, 0x5DB0, last_sample, last_sample)):
        raise ValueError('sample upload did not preserve the complete contiguous region')
    first = bytes.fromhex('a3 33 33 33 33 dd dd dd dd')
    last = bytes.fromhex('a3 55 ff 55 ff 55 ff 55 ff')
    expected = first + bytes(length - len(first) - len(last)) + last
    if ram[0x5DB0:end] != expected:
        raise ValueError('complete packed BRR span differs from the uploaded bytes')
    return {'relocated_sample_bytes': len(expected), 'original_sample_range': [0x4DB0, 0x4DB0 + length]}


def verify_pattern_boundary(events, trace, case):
    tones = (1068, 1132, 1200, 1272, 1348, 1428, 2020, 2140)
    masks = (12, 12, 4, 4, 8, 8, 12, 12)
    expected = [(mask, {v: pitch for v in (2, 3) if mask & (1 << v)})
                for mask, pitch in zip(masks, tones)]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong physical key-ons at pattern transitions: {events}')
    registers, boundary_pitches, levels = {}, [], []
    start, stop = events[1][0], events[2][0]
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            if address == 0x23 and start < int(row['spc_cycle']) < stop:
                boundary_pitches.append(registers[0x22] | value << 8)
            if address == 0x4C and value & 12:
                levels.append({voice: [registers[voice * 16], registers[voice * 16 + 1]]
                               for voice in (2, 3) if value & (1 << voice)})
    reverse = not case.startswith('end-2-')
    expected_pitches = [1700, 1200] if reverse and case.endswith('-note') else [1200]
    if boundary_pitches != expected_pitches:
        raise ValueError(f'wrong voice 2 setup before the next KON: {boundary_pitches}')
    for level in levels[2:]:
        for voice, gains in level.items():
            quieter = voice == 2 or reverse
            previous = levels[0][voice]
            if (quieter and not all(0 < gain < initial for gain, initial in zip(gains, previous))
                    or not quieter and gains != previous):
                raise ValueError(f'wrong inherited voice {voice} volume after first track end: {levels}')
    continuation = events[3][0] - events[2][0]
    low, high = (34000, 54000) if case.startswith('inherit-') else (74000, 100000)
    if not low <= continuation <= high:
        raise ValueError(f'wrong duration after transition: {continuation} clocks')
    return {'unkeyed_pitch_writes': boundary_pitches[:-1], 'continuation_clocks': continuation,
            'voice_volumes': levels}


def verify_pattern_handoff(events, trace, case):
    follows_rest = case.startswith('pending-follow-')
    boundary_note = case not in ('pending-pending-rest', 'pending-follow-rest')
    masks = (12, 12, 12 if boundary_note else 8,
             12 if follows_rest else 8, 4, 4, 12, 12)
    pitches = [(1068, 1068), (1132, 1132), (1700, 1200),
               (1348, 1272), (1428 if follows_rest else 1348, 0),
               (1512 if follows_rest else 1428, 0), (2020, 2020), (2140, 2140)]
    expected = [(mask, {v: pair[v - 2] for v in (2, 3) if mask & (1 << v)})
                for mask, pair in zip(masks, pitches)]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong notes across the held-voice transition: {events}')

    registers, gains, releases, rewrites = {}, [], [], []
    held_onset = events[2][0]
    returned = events[3 if follows_rest else 4][0]
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value, cycle = (int(row[key]) for key in ('address', 'value', 'spc_cycle'))
            registers[address] = value
            if address == 0x4C and value & 12:
                gains.append(tuple(registers.get(register, 0) for register in (0x20, 0x21)))
            if held_onset < cycle < returned:
                if boundary_note and address == 0x5C and value & 4:
                    releases.append(cycle - held_onset)
                if address in (0x20, 0x21, 0x22, 0x23) and cycle < returned - 4096:
                    rewrites.append((address, value))
    if gains[2] != gains[1] or not all(0 < later < prior for later, prior in
                                       zip(gains[3 if follows_rest else 4], gains[1])):
        raise ValueError(f'held gain changed before the returning note: {gains}')
    if rewrites:
        raise ValueError(f'spurious mix or pitch writes during the held interval: {rewrites}')
    if boundary_note and case != 'pending-note-return':
        rest_onset = held_onset
        if not follows_rest:
            rest_duration = 16 if case == 'pending-long-rest-return' else 8
            rest_onset = returned - round((events[1][0] - events[0][0]) * rest_duration / 16)
        if not releases or not rest_onset - 4096 <= held_onset + releases[0] < returned:
            raise ValueError(f'held note release did not follow the returning rest: {releases}')
    elif releases:
        raise ValueError(f'unexpected release while voice 2 is held or idle: {releases}')
    return {'held_voice_gains': gains, 'held_voice_release_clocks': releases}


def verify_pattern_final(events, trace, *, note):
    expected = [(12, {2: pitch, 3: pitch}) for pitch in (1068, 1132)]
    if note:
        expected.append((4, {2: 1700}))
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong terminal key-on sequence: {events}')
    gains, releases, key_values, envelope = [], [], [], []
    last_normal_note = events[1][0]
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            address, value, cycle = (int(row[key]) for key in ('address', 'value', 'spc_cycle'))
            if row['kind'] == 'E' and address == 0x28:
                envelope.append((cycle, value))
            if row['kind'] != 'D' or cycle <= last_normal_note:
                continue
            if address in (0x20, 0x21, 0x30, 0x31):
                gains.append((address, value))
            if address == 0x5C:
                releases.append((cycle, value))
            if address == 0x4C:
                key_values.append((cycle, value))
    if gains:
        raise ValueError(f'departing control changed the installed gain: {gains}')
    if not releases or releases[-1][1]:
        raise ValueError('terminal boundary lacks a bounded post-release observation')
    if note and (key_values[-1][0] <= releases[-1][0]
                 or any(mask & 4 and cycle > events[-1][0] for cycle, mask in releases)):
        raise ValueError('terminal release must clear before KON and stay clear afterward')
    terminal_cycle = events[-1][0] if note else releases[-1][0]
    after_release = [value for cycle, value in envelope if cycle > terminal_cycle + 150000]
    if not after_release or any(bool(value) != note for value in after_release):
        raise ValueError('wrong terminal envelope after all ordinary note gates expire')
    return {'final_key_on': note, 'final_key_off_writes': releases,
            'terminal_envx': after_release[-1], 'terminal_envx_samples': len(after_release)}


def verify_boundary_control(events, trace, case):
    if case == ECHO_DISABLE_CATALOG:
        case = ECHO_DISABLE_SETTLED
    settled = case.endswith('-settled')
    case = case.removesuffix('-settled')
    control, _, position = case.rpartition('-')
    applies = position in ('before', 'ending')
    expected = [(mask, {v: pitch for v in (2, 3) if mask & (1 << v)})
                for mask, pitch in zip((12, 12, 4, 4, 8, 8, 12, 12),
                                       (1068, 1132, 1200, 1272, 1348, 1428, 2020, 2140))]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong notes while observing {case}: {events}')
    intervals = [after[0] - before[0] for before, after in zip(events, events[1:])]
    if control == 'tempo':
        low, high = (150000, 195000) if applies else (70000, 104000)
        if not 70000 <= intervals[0] <= 104000 or not all(low <= t <= high for t in intervals[2:]):
            raise ValueError(f'wrong tempo after the first track terminator: {intervals}')
        return {'onset_intervals': intervals}

    gains = []
    registers = {}
    echo_updates = []
    echo_state = []
    master_left = None
    boundary_gain = None
    return_gains = {0x2C: [], 0x3C: []}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            cycle = int(row['spc_cycle'])
            if address == 0x0C:
                master_left = value
            if address in return_gains and cycle <= events[2][0] + 16000:
                return_gains[address].append((cycle - events[2][0], value, master_left))
            if address in (0x4D, 0x6C, 0x6D, 0x7D, 0x2C, 0x3C) and registers.get(address) != value:
                echo_state.append((cycle - events[2][0], address, value))
            registers[address] = value
            if address == 0x4D and value and events[1][0] < cycle < events[3][0]:
                echo_updates.append((cycle - events[2][0], value))
            if address == 0x4C and value:
                gains.append({voice: [registers[16 * voice], registers[16 * voice + 1]]
                              for voice in (2, 3) if value & (1 << voice)})
                if cycle == events[2][0]:
                    boundary_gain = master_left
    if case in ECHO_RESIZES:
        transition = [(clock, address, value) for clock, address, value in echo_state
                      if events[1][0] - events[2][0] < clock < events[4][0] - events[2][0]]
        ring = [(clock, address, value) for clock, address, value in transition
                if address in (0x6C, 0x6D, 0x7D)]
        if case == 'echo-resizes-clipped':
            expected_ring = []
        else:
            expected_ring = [(0x6C, 0x20), (0x7D, 4), (0x6D, 0xDF),
                             (0x7D, 2), (0x6D, 0xEF), (0x6C, 0)]
        if ([(address, value) for _, address, value in ring] != expected_ring
                or (ring and not ring[-2][0] < 0 < ring[-1][0])):
            raise ValueError(f'wrong echo resize order at the first track end: {transition}')
        return {'echo_transition': transition}
    if case in ECHO_ORDERS:
        before = {address: value for clock, address, value in echo_state if clock <= 0}
        disable = case.startswith('echo-send-disable')
        transition = [(clock, address, value) for clock, address, value in echo_state
                      if 0 < clock <= (16000 if disable else 4096)]
        after = before | {address: value for _, address, value in transition}
        addresses = (0x4D, 0x6C, 0x7D)
        expected_before = (0x0C, 0x00, 1)
        expected_after = (4, 0x20 if disable else 0, 1)
        if (tuple(before.get(address) for address in addresses) != expected_before
                or tuple(after.get(address) for address in addresses) != expected_after
                or not any(address == 0x4D and value == 4 for _, address, value in transition)):
            raise ValueError(f'wrong echo command order at the first track end: {before}, {transition}')
        if boundary_gain is None or not 1 <= boundary_gain <= 0x60 or settled and boundary_gain != 0x60:
            raise ValueError(f'unexpected master gain at the first track end: {boundary_gain}')
        returns = verify_ordered_return_gain(return_gains, transition, disable)
        if disable:
            verify_boundary_returns(transition, *returns)
        return {'echo_transition': transition, 'master_gain_at_boundary': boundary_gain}
    if control in ('echo-disable', 'echo-resize'):
        transition = [(clock, address, value) for clock, address, value in echo_state
                      if -24000 < clock < intervals[2]]
        expected_write = (0x6C, 0x20) if control == 'echo-disable' else (0x7D, 2)
        edges = [clock for clock, address, value in transition if (address, value) == expected_write]
        if applies != bool(edges):
            raise ValueError(f'wrong echo ring transition at the track end: {transition}')
        if applies and control == 'echo-disable':
            if (not 0 < edges[0] <= 4096 or
                    not {0x2C, 0x3C} <= {address for clock, address, value in transition
                                         if clock >= edges[0] and value == 0}):
                raise ValueError(f'echo disable did not clear the returns after KON: {transition}')
            if settled:
                verify_boundary_returns(transition, 0x20, 0xE8)
        if applies and control == 'echo-resize':
            if (edges[0] >= 0 or not any(clock < edges[0] and address == 0x6C and value & 0x20
                                        for clock, address, value in transition)):
                raise ValueError(f'echo resize did not inhibit writes before KON: {transition}')
        return {'echo_transition': transition}
    if control == 'echo':
        if applies and (not echo_updates or echo_updates[0][1] != 4):
            raise ValueError(f'boundary echo send was lost: {echo_updates}')
        if applies and not 0 < echo_updates[0][0] <= 4096:
            raise ValueError(f'boundary echo send did not follow KON: {echo_updates}')
        if not applies and echo_updates:
            raise ValueError(f'clipped or absent echo command changed routing: {echo_updates}')
        return {'echo_updates': echo_updates}
    for onset in gains[2:]:
        for voice, pair in onset.items():
            initial = gains[0][voice]
            if applies and not all(0 < value < original for value, original in zip(pair, initial)):
                raise ValueError(f'boundary gain was lost: {gains}')
            if not applies and pair != initial:
                raise ValueError(f'clipped or absent gain changed the mix: {gains}')
    return {'gains': gains}


def verify_ordered_return_gain(return_gains, transition, disable):
    """Compare signed returns against the master gain at each DSP write."""
    window = 16000 if disable else 4096
    final = []
    for address, initial, target in ((0x2C, 0x20, 0x20), (0x3C, -0x18, 0x30)):
        writes = return_gains[address]
        before = [(value, master) for tick, value, master in writes if tick <= 0 and value]
        if not before:
            raise ValueError(f'missing initial return at {address:02X}')
        for value, master in before:
            if master is None:
                raise ValueError(f'missing master gain for return at {address:02X}')
            scaled = abs(initial) * master // 0x60
            expected = (-scaled if initial < 0 else scaled) & 0xFF
            if value != expected:
                raise ValueError(f'wrong return before KON at {address:02X}: {value:02X}, '
                                 f'expected {expected:02X} at master gain {master}')
        restored = [(value, master) for tick, value, master in writes
                    if 0 < tick <= window and value]
        if not restored and not disable and initial == target:
            restored = before[-1:]
        if not restored or any(master is None or value != target * master // 0x60
                               for value, master in restored):
            raise ValueError(f'wrong restored return at {address:02X}: {restored}, {transition}')
        final.append(restored[-1][0])
    return final


def verify_boundary_returns(transition, left, right):
    inhibit = [clock for clock, address, value in transition if address == 0x6C and value & 0x20]
    if not inhibit or not 0 < inhibit[0] <= 4096:
        raise ValueError(f'echo writes were not inhibited after KON: {transition}')
    if any(address == 0x6C and not value & 0x20 and inhibit[0] < clock <= 16000
           for clock, address, value in transition):
        raise ValueError(f'return refresh re-enabled echo writes: {transition}')
    for register, level in ((0x2C, left), (0x3C, right)):
        writes = [(clock, value) for clock, address, value in transition if address == register
                  and inhibit[0] < clock <= 16000]
        if (len(writes) < 2 or writes[0][1] != 0 or writes[0][0] > 4096
                or writes[-1][1] != level):
            raise ValueError(f'echo disable lost the zero pulse or return level: {transition}')


def verify_pitch_controls(events, case):
    reference = {
        'transpose': ((1068, 1068), (1272, 952), (1700, 1272), (1428, 1428), (1068, 1068)),
        'tune': ((1068, 1068), (1100, 1132), (1100, 1132), (1068, 1068)),
        'transpose-owner-2-initial': ((1428, 1428), (1428, 1428), (1068, 1068), (1068, 1068)),
        'transpose-owner-2-later': ((1068, 1068), (1428, 1428), (1068, 1068), (1068, 1068)),
        'transpose-owner-3-initial': ((1068, 1428), (1428, 1428), (1428, 1068), (1068, 1068)),
        'transpose-owner-3-later': ((1068, 1068), (1068, 1428), (1428, 1068), (1068, 1068)),
        'transpose-tail-control': ((1068, 1068),) * 3,
        'transpose-tail-clipped': ((1068, 1068),) * 3,
        'transpose-tail-end': ((1068, 1068), (1428, 1428), (1428, 1428)),
        'transpose-tail-first': ((1068, 1068), (1428, 1428), (1428, 1428)),
    }[case]
    if len(events) != len(reference) or any(
            mask != 12 or set(voices) != {2, 3}
            or any(abs(voices[voice] - pitch) > 5 for voice, pitch in zip((2, 3), expected))
            for (_, mask, voices), expected in zip(events, reference)):
        raise ValueError(f'wrong per-channel pitches in {case}: {events}')
    if case in TRANSPOSE_TAIL_CASES:
        first, second = (after[0] - before[0] for before, after in zip(events, events[1:]))
        initial = (35000, 64000) if case.endswith('-clipped') else (83000, 102000)
        if not (initial[0] <= first <= initial[1] and 76000 <= second <= 95000):
            raise ValueError(f'wrong pattern intervals in {case}: {events}')
    elif any(not 83000 <= after[0] - before[0] <= 94000 for before, after in zip(events, events[1:])):
        raise ValueError(f'wrong intervals in {case}: {events}')


def verify_tempo_fade(events, case):
    pitches = (1068, 1132, 1200, 1272, 1348, 1428, 1512)
    if [(mask, voices) for _, mask, voices in events] != [(4, {2: pitch}) for pitch in pitches]:
        raise ValueError(f'wrong pitch sequence in {case}: {events}')
    intervals = [after[0] - before[0] for before, after in zip(events, events[1:])]
    bounds = [(83000, 93000)] * 6
    if case == 'tempo-fade':
        bounds[2:] = [(67500, 74000), (47700, 53500), (41400, 46300), (41400, 46700)]
    if any(not low <= interval <= high for interval, (low, high) in zip(intervals, bounds)):
        raise ValueError(f'wrong tempo progression in {case}: {intervals}')


def verify_live_tempo(events, case):
    left = (1068, 1132, 1200, 1272, 1348, 1428, 1512, 1604)
    right = (1700, 1800, 1908, 2020, 2140, 2268, 2404, 2548)
    paired = '-paired-' in case
    expected = [(12, {2: a, 3: b}) if paired else (4, {2: a}) for a, b in zip(left, right)]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong note sequence in {case}: {events}')
    intervals = [after[0] - before[0] for before, after in zip(events, events[1:])]
    tail = {
        'none': ((59000, 66500), (51000, 57000), (43500, 49000), (41000, 46500), (41000, 46500)),
        'zero': ((67500, 72500),) * 5,
        'set': ((56000, 64000), (47500, 55500), (41000, 47000),
                (41000, 47500), (41000, 47500)),
    }
    bounds = ((83000, 94000), (75500, 81500)) + tail[case.rsplit('-', 1)[1]]
    if any(not low <= interval <= high for interval, (low, high) in zip(intervals, bounds)):
        raise ValueError(f'wrong live tempo in {case}: {intervals}')


def verify_tempo_order(events, case):
    left = (1068, 1132, 1200, 1272, 1348, 1428, 1512, 1604)
    right = (1700, 1800, 1908, 2020, 2140, 2268, 2404, 2548)
    if [(mask, voices) for _, mask, voices in events] != [
            (12, {2: a, 3: b}) for a, b in zip(left, right)]:
        raise ValueError(f'wrong tempo-order key-ons in {case}: {events}')
    intervals = [after[0] - before[0] for before, after in zip(events, events[1:])]
    # Both original programs reach 192 after the new fade. Cancelling its
    # predecessor and setting 128 in either order gives a steady 128.
    first_after_commands = {
        'tempo-order-set-fade': (55500, 61000),
        'tempo-order-fade-set': (53000, 58500),
        'tempo-order-sets-around-fade': (49500, 55100),
        'tempo-order-peer': (49500, 55100),
        'tempo-order-cancel-set': (63000, 68200),
        'tempo-order-set-cancel': (63000, 68200),
    }[case]
    if '-cancel' in case:
        tail = ((63000, 68200),) * 4
    else:
        tail = ((40600, 47500),) + ((41000, 46500),) * 3
    bounds = ((88000, 94000), (77500, 83500), first_after_commands) + tail
    if any(not low <= interval <= high for interval, (low, high) in zip(intervals, bounds)):
        raise ValueError(f'wrong ordered tempo progression in {case}: {intervals}')
    return {'intervals': intervals}


def verify_poly_tempo(events, case):
    reference = zip((1068, 1132, 1200, 1272, 1348, 1428),
                    (1700, 1800, 1908, 2020, 2140, 2268))
    if len(events) != 6 or any(mask != 12 or set(pitches) != {2, 3} or
                               abs(pitches[2] - left) > 5 or abs(pitches[3] - right) > 5
                               for (_, mask, pitches), (left, right) in zip(events, reference)):
        raise ValueError(f'wrong paired tempo onsets in {case}: {events}')
    intervals = [after[0] - before[0] for before, after in zip(events, events[1:])]
    bounds = [(88000, 94000)] + [(41000, 48000)] * 4
    if case.endswith('-fade'):
        bounds[1] = (62000, 72000)
    elif case.endswith('-steady'):
        bounds[1:] = [(83000, 91000)] * 4
    if any(not low <= interval <= high for interval, (low, high) in zip(intervals, bounds)):
        raise ValueError(f'wrong shared tempo progression in {case}: {intervals}')
    return {'intervals': intervals}


def verify_poly_gain(events, trace, *, case):
    expected = ((1068, 1700), (1068, 1700), (1132, 1800))
    if len(events) != 3 or any(mask != 12 or set(pitches) != {2, 3} or
                               abs(pitches[2] - left) > 5 or abs(pitches[3] - right) > 5
                               for (_, mask, pitches), (left, right) in zip(events, expected)):
        raise ValueError(f'wrong paired gain onsets: {events}')
    onsets = [time for time, _, _ in events]
    snapshots = []
    fade_writes = {0x21: [], 0x30: []}
    levels = {address: 0 for address in (0x20, 0x21, 0x30, 0x31)}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[field]) for field in ('spc_cycle', 'address', 'value'))
            if address in levels:
                if onsets[0] + 3000 < time < onsets[1] - 4000:
                    raise ValueError('lookahead changed the still-playing first note')
                levels[address] = value
                if address in fade_writes and onsets[1] < time < onsets[2] - 4000:
                    fade_writes[address].append((time - onsets[1], value))
            elif address == 0x4C and value:
                snapshots.append(tuple(levels.values()))
    if len(snapshots) != 3:
        raise ValueError(f'missing paired gain snapshots: {snapshots}')
    left = [snapshot[1] for snapshot in snapshots]
    right = [snapshot[2] for snapshot in snapshots]
    if any(snapshot[0] or snapshot[3] for snapshot in snapshots) or left != right or left[0] < 8:
        raise ValueError(f'shared song gain disturbed independent voice pan: {snapshots}')
    if case == 'volume-paired-steady' and not left[0] == left[1] == left[2]:
        raise ValueError(f'unchanged shared gain varied: {snapshots}')
    if case == 'volume-paired' and not left[0] // 2 >= left[1] == left[2]:
        raise ValueError(f'shared gain did not attenuate both voices together: {snapshots}')
    result = {'gain_registers_at_key_on': snapshots}
    if case == 'volume-paired-fade':
        left_writes, right_writes = fade_writes.values()
        levels = [value for _, value in left_writes]
        if (len(left_writes) < 20 or levels != [value for _, value in right_writes] or
                any(later > earlier for earlier, later in zip(levels, levels[1:])) or
                not left[0] >= left[1] >= levels[0] > levels[-1] == left[2] or
                not 111000 <= left_writes[-1][0] <= 131000):
            raise ValueError(f'wrong shared gain fade: {snapshots}, {fade_writes}')
        result['gain_fade'] = left_writes
    return result


def observe_score_gain(events, trace, case, *, paired=True):
    pitches = ((1068, 1700), (1132, 1800), (1200, 1908), (1272, 2020))
    if [(mask, voices) for _, mask, voices in events] != [
            (12, {2: left, 3: right}) if paired else (4, {2: left}) for left, right in pitches]:
        raise ValueError(f'wrong notes in {case}: {events}')
    onsets = [time for time, _, _ in events]
    limits = ((88000, 95000), (42000, 45000), (127000, 135000)) if paired else (
        (85000, 95000), (41000, 45000), (127000, 135000))
    if any(not low <= after - before <= high for (low, high), before, after in zip(
            limits, onsets, onsets[1:])):
        raise ValueError(f'wrong note timing in {case}: {onsets}')
    registers = {0x20: 0, 0x21: 0, 0x30: 0, 0x31: 0}
    changes = {0x21: [], 0x30: []}
    snapshots = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[field]) for field in ('spc_cycle', 'address', 'value'))
            if address in registers:
                if address in changes and time > onsets[0] and value != registers[address]:
                    changes[address].append((time - onsets[0], value))
                registers[address] = value
            elif address == 0x4C and value:
                snapshots.append((registers[0x21], registers[0x30]))
                if registers[0x20] or registers[0x31]:
                    raise ValueError('voice fade routed a voice to the wrong stereo channel')
    if len(snapshots) != len(onsets):
        raise ValueError(f'missing gains at paired key-ons: {snapshots}')
    return snapshots, changes


def verify_song_gain_order(events, trace, case):
    snapshots, changes = observe_score_gain(events, trace, case)
    if any(left != right for left, right in snapshots):
        raise ValueError(f'song fade changed voices unevenly: {snapshots}')
    initial, second, third, final = (left for left, _ in snapshots)
    if not 0 < third < second <= initial:
        raise ValueError(f'wrong song gain before the third note: {snapshots}')
    if case == 'song-zero':
        after = events[2][0] - events[0][0]
        if final != third or any(time >= after for time, _ in changes[0x21]):
            raise ValueError(f'zero-length song fade did not hold the current level: {snapshots}')
    elif case in ('song-set-fade', 'song-fade-set'):
        # Both commands apply at the third note. An earlier assignment
        # changes the fade's slope, even though its final target is shared.
        # Both originals yield 9 at the third note with a prefix of 22.
        # The previous linear renderer is higher. The relative held
        # slopes are checked separately at the same offset after KON.
        if not initial * 3 // 8 <= third <= initial * 7 // 10 or final != initial:
            raise ValueError(f'wrong start or endpoint for ordered song commands: {snapshots}')
    elif not 0 < final < third:
        raise ValueError(f'song fade stopped before its endpoint: {snapshots}')
    return {'gain_registers_at_key_on': snapshots, 'voice_gain_changes': changes}


def verify_voice_fades(events, trace, case):
    snapshots, changes = observe_score_gain(events, trace, case)
    onsets = [time for time, _, _ in events]
    left, right = zip(*snapshots)
    if left[0] <= right[0] or right[0] == 0:
        raise ValueError(f'missing opposed initial levels: {snapshots}')
    if case.endswith('-steady'):
        if any(changes.values()):
            raise ValueError(f'unchanged control has moving gains: {changes}')
    else:
        # With both voices due the first voice's gain is published during
        # setup, ahead of the second voice and the shared KON write.
        if any(not writes or writes[0][0] < onsets[1] - onsets[0] - 2500
               for writes in changes.values()):
            raise ValueError(f'missing ramp or lookahead changed the first note: {changes}')
        left_ramp, right_ramp = changes.values()
        if not (left[0] > left[2] and right[0] < right[2]):
            raise ValueError(f'wrong independent gain directions: {snapshots}')
        if case.endswith('-song-fade'):
            if not (left[3] * 4 < left[0] and right[3] < right[0]):
                raise ValueError(f'wrong combined voice and song attenuation: {snapshots}')
            if max(value for _, value in right_ramp) <= right[0]:
                raise ValueError('the rising voice fade was lost under the song fade')
        elif case.endswith('-zero-during'):
            if left[3] != left[2] or left_ramp[-1][0] >= onsets[2] - onsets[0]:
                raise ValueError(f'zero-length fade did not hold the current level: {snapshots}')
        elif case.endswith('-set-before'):
            if not (left[3] < left[2] < left[1] and left[1] * 3 < left[0] * 2
                    and 198000 <= left_ramp[-1][0] <= 231000):
                raise ValueError(f'fade ignored the preceding assignment: {snapshots}')
        elif not (left[3] * 2 < left[2] and 198000 <= left_ramp[-1][0] <= 231000):
            raise ValueError(f'voice fade did not reach its target: {left_ramp}')
        if not case.endswith('-song-fade'):
            if not (right[3] == left[0] and 198000 <= right_ramp[-1][0] <= 231000):
                raise ValueError(f'peer voice did not finish its independent ramp: {right_ramp}')
    return {'gain_registers_at_key_on': snapshots, 'voice_gain_changes': changes}


def load_voice_boundaries():
    reference = json.loads(VOICE_BOUNDARY_REFERENCE.read_text())
    if reference['format'] != 'gbb-sgb-paired-voice-gain-boundary-v1':
        raise ValueError('unsupported paired voice boundary fixture')
    if (set(reference['images_sha256']) != {'sgb1', 'sgb2'} or
            set(reference['cases']) != set(VOICE_BOUNDARY_CASES)):
        raise ValueError('incomplete paired voice boundary fixture')
    return reference['cases']


def verify_voice_boundary(trace, cartridge_hash, reference):
    if cartridge_hash != reference['cartridge_sha256']:
        raise ValueError('paired voice boundary cartridge differs from the original witness')
    registers, onsets = {0x20: 0, 0x21: 0, 0x30: 0, 0x31: 0}, []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = (int(row[key]) for key in ('address', 'value'))
            if address in registers:
                registers[address] = value
            elif address == 0x4C and value:
                if registers[0x20] or registers[0x31]:
                    raise ValueError('paired voice boundary changed the stereo routing')
                onsets.append([value, registers[0x21], registers[0x30]])
    expected = reference['key_on_gains']
    if onsets != expected:
        raise ValueError(f'wrong gains and key-on masks at voice boundary: {onsets}, expected {expected}')
    return {'key_on_gains': onsets}


def verify_voice_gain_order(events, trace, case):
    snapshots, changes = observe_score_gain(events, trace, case)
    left, right = zip(*snapshots)
    if left[0] != right[0] or len(set(right)) != 1 or changes[0x30]:
        raise ValueError(f'voice fade changed the peer gain: {snapshots}')
    # A nonzero logical endpoint can quantize to zero in the DSP.
    if not 0 < left[1] < left[0] or not 0 <= left[3] < left[1]:
        raise ValueError(f'wrong start or endpoint for ordered voice gain: {snapshots}')
    if case == 'voice-set-fade' and not left[3] < left[2] < left[1]:
        raise ValueError(f'voice fade ignored its reduced starting gain: {snapshots}')
    # The faster fall can still quantize to the same DSP gain as the
    # endpoint by the third note. The other command order remains higher.
    if case == 'voice-fade-set':
        after = events[2][0] - events[0][0]
        if left[2] > left[3] or not any(gain > left[0] for time, gain in changes[0x21] if time > after):
            raise ValueError(f'voice assignment changed the fade slope or suppressed its wrap: {snapshots}')
    return {'gain_registers_at_key_on': snapshots, 'voice_gain_changes': changes}


def verify_solo_gain(events, trace, case):
    snapshots, changes = observe_score_gain(events, trace, case, paired=False)
    initial, second, third, final = (left for left, _ in snapshots)
    if not 0 < third < second <= initial:
        raise ValueError(f'wrong solo gain before the third note: {snapshots}')
    after = events[2][0] - events[0][0]
    writes = [(time, value) for time, value in changes[0x21] if time >= after]
    if case.endswith('-zero'):
        if final != third or writes:
            raise ValueError(f'zero-length solo fade did not hold the current level: {snapshots}')
    elif not 0 <= final < third or not writes:
        raise ValueError(f'solo fade stopped before its endpoint: {snapshots}')
    return {'gain_registers_at_key_on': snapshots, 'voice_gain_changes': changes}


def verify_long_form(events):
    authored = (1068, 1132, 1200, 1272, 1348, 1428, 1512, 1604, 1700, 1800, 1908, 2020)
    if len(events) != len(authored) or any(
            mask != 4 or set(voices) != {2} or abs(voices[2] - pitch) > 5
            for (_, mask, voices), pitch in zip(events, authored)):
        raise ValueError(f'wrong sequence of twelve single-note patterns: {events}')
    if any(not 42000 <= after[0] - before[0] <= 59000 for before, after in zip(events, events[1:])):
        raise ValueError(f'wrong spacing for consecutive eight-tick patterns: {events}')


def verify_phrase_repeat(events, *, loop):
    pitches = (1068, 1132, 2140)
    if loop:
        if not 24 <= len(events) <= 48:
            raise ValueError(f'infinite phrase did not run until stop: {events}')
        expected = [pitches[index % 3] for index in range(len(events))]
    else:
        expected = [*pitches, *pitches, *pitches, 1200, 1272, 2404]
    if len(events) != len(expected) or any(
            mask != 4 or voices.keys() != {2} or abs(voices[2] - pitch) > 6
            for (_, mask, voices), pitch in zip(events, expected)):
        raise ValueError(f'wrong score phrase sequence: {events}')
    if any(not 74000 <= after[0] - before[0] <= 110000 for before, after in zip(events, events[1:])):
        raise ValueError(f'wrong repeat timing: {events}')


def verify_phrase_branch(events, case):
    tied = case == 'loop-offset-tie'
    if case.startswith('loop-offset'):
        lo, hi = (17, 22) if tied else (34, 41)
        if not lo <= len(events) <= hi:
            raise ValueError(f'wrong number of loop notes before stop: {events}')
        expected = [1068] + [1348] * (len(events) - 1)
    elif case.startswith('repeat-shared-'):
        if not 34 <= len(events) <= 41:
            raise ValueError(f'wrong number of nested repeat notes before stop: {events}')
        pattern = (1068, 1348, 1700)
        if case == 'repeat-shared-12':
            pattern = (1068, 1348, 1348, 1700)
            intro = ()
        else:
            intro = (1068, *((1348,) * (3 if case == 'repeat-shared-21' else 2)), 1700)
        expected = (*intro, *(pattern * len(events)))[:len(events)]
    elif case == 'repeat-disjoint':
        expected = (1068, 1348, 1348, 1700, 1700, 2140)
    else:
        expected = (1068, 1348, 1348, 1348, 1700) if case == 'branch-non-root' else (1068, 1700)
    if len(events) != len(expected) or any(
            mask != 4 or voices.keys() != {2} or abs(voices[2] - pitch) > 5
            for (_, mask, voices), pitch in zip(events, expected)):
        raise ValueError(f'wrong branch note order: {events}')
    for index, (before, after) in enumerate(zip(events, events[1:])):
        lo, hi = (84000, 94000) if tied and index else (42000, 59000)
        if not lo <= after[0] - before[0] <= hi:
            raise ValueError(f'wrong elapsed time between branch notes: {events}')


def verify_pan_phase(events, trace, *, paired):
    expected_mask = 12 if paired else 4
    expected = (1068, 1132, 1200, 1272, 1348, 1428, 1512)
    if len(events) != len(expected) or any(
            mask != expected_mask or any(abs(value - pitch) > 5 for value in voices.values())
            for (_, mask, voices), pitch in zip(events, expected)):
        raise ValueError(f'wrong note sequence while changing pan: {events}')
    volumes = {}
    observations = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if address in (0x20, 0x21, 0x30, 0x31):
                volumes[address] = value - 256 if value >= 128 else value
            if address == 0x4C and value == expected_mask:
                observations.append((volumes[0x20], volumes[0x21],
                                     volumes.get(0x30, 0), volumes.get(0x31, 0)))
    left, right, _, _ = observations[0]
    if left <= 0 or right <= 0:
        raise ValueError(f'expected positive center volumes: {observations[0]}')
    primary = [values[:2] for values in observations]
    if primary != [(left, right), (-left, right), (left, -right), (-left, -right),
                   (0, primary[4][1]), (primary[5][0], 0), (left, right)]:
        raise ValueError(f'wrong center or endpoint panning: {primary}')
    if primary[4][1] <= right or primary[5][0] <= left:
        raise ValueError(f'endpoint gain did not rise: {primary}')
    if paired and [values[2:] for values in observations] != [
            primary[index] for index in (3, 2, 1, 0, 5, 4, 6)]:
        raise ValueError(f'pan phase leaked between voices: {observations}')
    return {'volumes_at_keyon': observations}


def verify_mix_slide(events, trace, *, case):
    if case == 'paired':
        return verify_paired_pan_slide(events, trace)
    expected = (1068, 1132, 1200)
    if len(events) != len(expected) or any(
            mask != 4 or voices.keys() != {2} or abs(voices[2] - pitch) > 5
            for (_, mask, voices), pitch in zip(events, expected)):
        raise ValueError(f'wrong notes while sliding mixer gains: {events}')
    first, middle, final = (event[0] for event in events)
    levels = {}
    changes = []
    prefix = initial = None
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            if address in (0x20, 0x21):
                levels[address] = value
            if address == 0x4C and value == 4:
                if time == first:
                    prefix = levels[0x20], levels[0x21]
                elif time == middle:
                    initial = levels[0x20], levels[0x21]
            if address == 0x21 and middle < time < final - 3000:
                pair = levels[0x20], value
                if not changes or changes[-1][1] != pair:
                    changes.append((time - middle, pair))
    if prefix is None or prefix[0] or initial is None or initial[0] >= initial[1] or initial[1] < 8:
        raise ValueError(f'wrong prefix or initial pan: {prefix}, {initial}')
    if case == 'pan-zero':
        if initial != prefix or any(pair != initial for _, pair in changes):
            raise ValueError('zero-duration pan fade moved the voice')
        return {'initial_volume': initial, 'changed_writes': 0}
    pairs = [initial, *(pair for _, pair in changes)]
    # All three fades run for 23 more score ticks after their first step.
    # The original reaches its last distinct gain earlier when the low
    # register magnitude rounds several successive steps to the same value.
    earliest, latest = (92000, 126000) if case == 'pan' else (84000, 126000)
    if len(changes) < 8 or not earliest <= changes[-1][0] <= latest:
        raise ValueError(f'wrong volume ramp duration or number of steps: {changes}')
    if any(left1 < left0 or right1 > right0
           for (left0, right0), (left1, right1) in zip(pairs, pairs[1:])):
        raise ValueError(f'nonmonotonic gain trajectory: {changes}')
    left, right = pairs[-1]
    if case == 'pan':
        if (left, right) != prefix[::-1]:
            raise ValueError(f'pan ramp did not reach the opposite channel: {changes}')
    elif left or right > initial[1] // 4:
        raise ValueError(f'volume ramp retained too much gain: {changes}')
    return {'initial_volume': initial, 'final_volume': pairs[-1],
            'last_change_offset': changes[-1][0], 'changed_writes': len(changes)}


def verify_paired_pan_slide(events, trace):
    notes = [(12, {2: 1068, 3: 1132}), (4, {2: 1132}),
             (8, {3: 1200}), (12, {2: 1200, 3: 1272})]
    if len(events) != len(notes) or any(
            mask != target_mask or voices.keys() != pitches.keys()
            or any(abs(voices[voice] - pitch) > 5 for voice, pitch in pitches.items())
            for (_, mask, voices), (target_mask, pitches) in zip(events, notes)):
        raise ValueError(f'wrong notes while sliding two voices: {events}')
    first, left_start, right_start, end = [event[0] for event in events]
    if not first < left_start < right_start < end:
        raise ValueError(f'expected staggered note starts: {events}')
    levels, changes, prefix = {}, {2: [], 3: []}, {}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            if address in (32, 33, 48, 49):
                levels[address] = value
            if address == 0x4C and time == first:
                prefix = {voice: (levels[16 * voice], levels[16 * voice + 1])
                          for voice in (2, 3)}
            if address in (33, 49) and first < time < end - 3000:
                pairs = changes[address >> 4]
                pair = levels.get(address - 1, 0), value
                previous = pairs[-1][1] if pairs else prefix[address >> 4]
                if previous != pair:
                    pairs.append((time - first, pair))
    for voice, start, duration in ((2, left_start, 16), (3, right_start, 24)):
        pairs = changes[voice]
        if len(pairs) < 8:
            raise ValueError(f'voice {voice} does not have a visible pan ramp: {pairs}')
        origin = prefix[voice]
        source, destination = (1, 0) if voice == 2 else (0, 1)
        if origin[source] < 8 or origin[destination] or pairs[-1][1] != origin[::-1]:
            raise ValueError(f'voice {voice} did not reach the opposite channel: {pairs}')
        # This voice's gain can change during its note setup, before KON.
        # The interval from the preceding key-on is much larger than
        # the setup window, so an anticipatory change still fails.
        first_change = pairs[0][0] - (start - first)
        completion = pairs[-1][0] - (start - first)
        # The original's quiet gain reaches the endpoint early at this
        # quantization. Its last writes land at about 81k/124k clocks
        # for the 16/24-tick fades at tempo 96.
        score_tick = 2048 * 256 / 96
        if not (-2500 <= first_change <= 20000
                and (duration - 6) * score_tick <= completion <= duration * score_tick):
            raise ValueError(f'voice {voice} panned before its own note or at the wrong rate: {pairs}')
        trajectory = [origin, *(level for _, level in pairs)]
        if any(after[source] > before[source] or after[destination] < before[destination]
               for before, after in zip(trajectory, trajectory[1:])):
            raise ValueError(f'voice {voice} reversed during its slide: {pairs}')
    if changes[2][-1][0] <= changes[3][0][0]:
        raise ValueError('the two pan ramps did not overlap')
    return {'voice_pan_changes': changes}


# Sample the held gains at identical elapsed clocks on both scores. The
# original E1-first and E2-first ranges overlap when sampled at different
# clocks, even though their relative order holds at each of these offsets.
PAN_ORDER_OFFSETS = (40000, 43008, 45056, 47104, 49152, 50999)


def verify_pan_changes(events, trace, case):
    paired = '-paired-' in case
    expected = ((1068, 1700), (1132, 1800), (1200, 1908), (1272, 2020))
    if [(mask, voices) for _, mask, voices in events] != [
            (12, {2: left, 3: right}) if paired else (4, {2: left}) for left, right in expected]:
        raise ValueError(f'wrong notes while changing a pan fade: {events}')
    volumes = {}
    onsets, changes, after_assignment, reversing = [], [], [], []
    timed_changes = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            if address in (0x20, 0x21, 0x30, 0x31):
                volumes[address] = value
            if address == 0x21 and events[2][0] < time < events[3][0]:
                changes.append((volumes[0x20], value))
                timed_changes.append((time - events[2][0], changes[-1]))
                if 40000 <= time - events[2][0] < 51000:
                    after_assignment.append((volumes[0x20], value))
            if address == 0x21 and events[3][0] < time < events[3][0] + 24000:
                reversing.append((volumes[0x20], value))
            if address == 0x4C and value & 4:
                onsets.append((volumes[0x20], volumes[0x21],
                               volumes.get(0x30, 0), volumes.get(0x31, 0)))
    first, second, third, fourth = (entry[:2] for entry in onsets)
    held_gains = [next((gains for offset, gains in reversed(timed_changes) if offset <= limit), third)
                  for limit in PAN_ORDER_OFFSETS]
    if '-assign-' in case:
        control = case.split('-', 3)[-1]
        if first[0] or first != second or not first[1]:
            raise ValueError(f'pan assignment changed the prefix: {onsets}')
        if paired and (not all(onsets[0][2:]) or any(entry[2:] != onsets[0][2:] for entry in onsets)):
            raise ValueError(f'pan assignment changed the peer voice: {onsets}')
        if control == 'set' and third != first:
            raise ValueError(f'E1 did not assign the original position at the third note: {onsets}')
        if control in ('set-fade', 'fade-set') and not 0 < third[0] < third[1] < first[1]:
            raise ValueError(f'the new fade did not start at the assigned position: {onsets}')
        if control == 'fade-set':
            # At the midpoint the fade uses the pre-E1 slope from the old
            # in-flight pan, while the level starts at the E1 assignment.
            if (fourth != first[::-1] or not after_assignment
                    or not any(left > right and left <= first[1] * 4 // 5
                               for left, right in after_assignment)):
                raise ValueError(f'E1 after E2 lost the pre-assignment slope: {onsets}, {after_assignment}')
            return {'volumes_at_keyon': onsets, 'mid_ramp_volumes': after_assignment,
                    'matched_clock_volumes': held_gains}
        if control == 'fade-same':
            # The original keeps running past the stereo pan-table edge.
            # The portable mixer retains the trajectory but saturates the
            # audible level while outside its defined 0–20 index range.
            if third != first[::-1] or fourth != third or any(level != third for level in changes):
                raise ValueError(f'E1 at the target produced an out-of-range stereo level: {onsets}, {changes}')
            return {'volumes_at_keyon': onsets, 'post_boundary_volume_writes': len(changes)}
        if control == 'reverse-edge':
            trajectory = [fourth, *reversing]
            if (third[0] != first[1] or fourth[0] > third[0] or fourth[0] <= fourth[1]
                    or not 0 <= fourth[1] < first[1] or not reversing or reversing[-1] != first
                    or any(sum(level) < first[1] * 4 // 5 for level in trajectory)
                    or any(l1 < l2 or r1 > r2 for (l1, r1), (l2, r2) in zip(trajectory, trajectory[1:]))):
                raise ValueError(f'reverse fade did not move from the audible edge to the opposite channel: '
                                 f'{onsets}, {reversing}')
            return {'volumes_at_keyon': onsets, 'reversing': reversing}
        if control in ('set', 'set-fade'):
            if fourth != first[::-1] or not any(level != third for level in changes):
                raise ValueError(f'pan assignment dropped the fade or its target: {onsets}')
        elif not 0 < third[0] < third[1] < first[1] or fourth != third or any(level != third for level in changes):
            raise ValueError(f'E1 with zero-length E2 did not hold the assigned position: {onsets}')
        return {'volumes_at_keyon': onsets, 'post_boundary_volume_writes': len(changes),
                'mid_ramp_volumes': after_assignment, 'matched_clock_volumes': held_gains}
    if first[0] or first != second or not all(0 < level < first[1] for level in third):
        raise ValueError(f'pan fade never reached an intermediate balance: {onsets}')
    if paired and (not all(onsets[0][2:]) or any(entry[2:] != onsets[0][2:] for entry in onsets)):
        raise ValueError(f'pan cancellation changed the peer voice: {onsets}')
    if case.endswith('-zero'):
        if fourth != third or any(level != third for level in changes):
            raise ValueError(f'zero-length E2 failed to hold the pan: {onsets}')
    elif fourth != first[::-1] or not any(level != third for level in changes):
        raise ValueError(f'pan control did not reach the opposite channel: {onsets}')
    return {'volumes_at_keyon': onsets, 'post_boundary_volume_writes': len(changes)}


def verify_pattern_tail_pan(events, trace, case):
    pitch_pairs = ((1068, 1348), (1132, 1428), (1700, 2140), (1800, 2268), (1908, 2404))
    expected = [(12, {2: own, 3: peer}) for own, peer in pitch_pairs]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong notes across the pan boundary: {events}')
    order, control = case.removeprefix('tail-pan-').split('-first-', 1)
    owner = 2 if order == 'ends' else 3
    gains = {}
    onsets = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = (int(row[key]) for key in ('address', 'value'))
            if address in (0x20, 0x21, 0x30, 0x31):
                gains[address] = value
            if address == 0x4C and value & 12:
                onsets.append({voice: (gains[16 * voice], gains[16 * voice + 1])
                               for voice in (2, 3)})
    first, second, *returned = [onset[owner] for onset in onsets]
    if first[0] or first != second or not first[1]:
        raise ValueError(f'the boundary pan changed a departing note: {onsets}')
    peer = 5 - owner
    if not all(onsets[0][peer]) or any(sample[peer] != onsets[0][peer] for sample in onsets):
        raise ValueError(f'the boundary pan changed the other voice: {onsets}')
    left, right = returned[0]
    steady = all(sample == returned[0] for sample in returned)
    if owner == 2 and control in ('set-fade', 'fade-set', 'set-zero', 'zero-set'):
        if not steady or not 0 < left < right < first[1]:
            raise ValueError(f'the first terminator lost its pan assignment or kept its slide: {onsets}')
    elif control in ('cancel', 'set-zero', 'zero-set'):
        if not steady or not 0 < right < left < first[1]:
            raise ValueError(f'the live slide did not hold across the boundary: {onsets}')
    else:
        expected = first[::-1] if control == 'set' and owner == 2 else first
        if any(sample != expected for sample in returned):
            raise ValueError(f'a clipped pan command leaked into the next pattern: {onsets}')
    return {'volumes_at_keyon': onsets}


def verify_pattern_tail_gain(events, trace, case):
    pitch_pairs = ((1068, 1348), (1132, 1428), (1700, 2140),
                   (1800, 2268), (1908, 2404), (2020, 2548))
    expected = [(12, {2: own, 3: peer}) for own, peer in pitch_pairs]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong notes across the gain boundary: {events}')
    registers = {}
    gains = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if address in (0x20, 0x21, 0x30, 0x31):
                registers[address] = value
            if address == 0x4C and value & 12:
                gains.append((registers[0x21], registers[0x30]))
                if registers[0x20] or registers[0x31]:
                    raise ValueError('track-tail command changed the stereo routing')
    prefix, second, *returned = gains
    _, _, control, order, action = case.split('-', 4)
    if not 63 <= prefix[0] == prefix[1] <= 77:
        raise ValueError(f'wrong departing gain: {gains}')
    if control == 'song':
        levels = [right for right, left in returned if right == left]
        if (len(levels) != 4 or second != prefix or
                not 0 < levels[-1] == levels[-2] < levels[1] < levels[0] < prefix[0]):
            raise ValueError(f'first terminator lost a shared song fade: {gains}')
    else:
        owner = 0 if order == 'first' else 1
        peer = 1 - owner
        levels = [pair[owner] for pair in returned if pair[peer] == prefix[peer]]
        if len(levels) != 4 or second[peer] != prefix[peer]:
            raise ValueError(f'voice command affected the peer: {gains}')
        running = action in ('cancel', 'live', 'replace', 'staggered')
        if running:
            target = 16 if action == 'cancel' else 19
            if not (levels[0] < second[owner] < prefix[owner]):
                raise ValueError(f'pattern did not hold an intermediate gain: {gains}')
        elif action == 'fade':
            target = prefix[owner]
        else:
            target = 22
        if (len(set(levels)) != 1 or abs(levels[0] - target) > 3 or
                (not running and second != prefix)):
            raise ValueError(f'wrong retained gain after {order} voice terminator: {gains}')
    return {'volumes_at_keyon': gains}


def verify_solo_tail_gain(events, trace, case):
    pitches = (1068, 1132, 1700, 1800, 1908, 2020)
    if [(mask, voices) for _, mask, voices in events] != [(4, {2: pitch}) for pitch in pitches]:
        raise ValueError(f'wrong solo pitches across the gain boundary: {events}')
    registers = {}
    gains = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if address in (0x20, 0x21):
                registers[address] = value
            if address == 0x4C and value & 4:
                gains.append(registers[0x21])
                if registers[0x20]:
                    raise ValueError('solo track-tail command changed the stereo routing')
    prefix, second, *returned = gains
    _, _, _, control, action = case.split('-', 4)
    if not 63 <= prefix <= 77:
        raise ValueError(f'wrong departing solo gain: {gains}')
    if control == 'song':
        if not (second == prefix and 0 < returned[-1] == returned[-2]
                < returned[1] < returned[0] < prefix):
            raise ValueError(f'solo terminator lost a shared song fade: {gains}')
    else:
        if action in ('cancel', 'live', 'replace'):
            target = 19
            if not returned[0] < second < prefix:
                raise ValueError(f'solo terminator did not hold an intermediate level: {gains}')
        else:
            target = prefix if action == 'fade' else 22
            if second != prefix:
                raise ValueError(f'solo terminator changed the departing note: {gains}')
        if len(set(returned)) != 1 or abs(returned[0] - target) > 3:
            raise ValueError(f'wrong retained solo voice gain: {gains}')
    return {'volumes_at_keyon': gains}


def verify_pitch_slide(events, trace, *, case):
    if case == 'invalid':
        return verify_invalid(events)
    upward = case != 'down'
    start, target = (1068, 2140) if upward else (2140, 1068)
    follow = 1200
    if case == 'asset':
        start, target, follow = 1602, 3210, 1800
    if len(events) != 2 or any(
            mask != 4 or voices.keys() != {2} or abs(voices[2] - pitch) > 5
            for (_, mask, voices), pitch in zip(events, (start, follow))):
        raise ValueError(f'wrong notes while sliding pitch: {events}')
    onset, after = [item[0] for item in events]
    samples, low = [], 0
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            if address == 0x22:
                low = value
            if address == 0x23 and onset < time < after - 3000:
                pitch = low | (value << 8)
                if not samples or pitch != samples[-1][1]:
                    samples.append((time - onset, pitch))
    if len(samples) < 14:
        raise ValueError(f'insufficient pitch changes: {samples}')
    if not 28000 <= samples[0][0] <= 42000 or not 108000 <= samples[-1][0] <= 130000:
        raise ValueError(f'wrong delayed slide timing: {samples}')
    values = [value for _, value in samples]
    if abs(values[-1] - target) > 5 or values != sorted(values, reverse=not upward):
        raise ValueError(f'slide did not move monotonically to the target: {samples}')
    return {'first_change': samples[0], 'last_change': samples[-1], 'pitch_changes': len(samples)}


def verify_echo_slide(events, trace, *, case, paired=False):
    pitches = [(1068,), (1132,), (1200,)]
    if paired:
        pitches = [(1068, 1700), (1132, 1800), (1200, 1908)]
    voices_expected = {2, 3} if paired else {2}
    if len(events) != 3 or any(
            mask != (12 if paired else 4) or voices.keys() != voices_expected
            or any(abs(voices[voice] - pitch) > 5
                   for voice, pitch in zip(sorted(voices), chord))
            for (_, mask, voices), chord in zip(events, pitches)):
        raise ValueError(f'wrong notes while fading echo: {events}')
    first, second, third = [item[0] for item in events]
    returns = {0x2C: [], 0x3C: []}
    echo_write_disabled = None
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            if first - 60000 < time < third + 130000:
                if address in returns:
                    updates = returns[address]
                    if not updates or value != updates[-1][1]:
                        updates.append((time - first, value))
                elif address == 0x6C and value & 0x20 and time > second and echo_write_disabled is None:
                    echo_write_disabled = time - first
    for address, start, end in ((0x2C, 32, 224), (0x3C, 232, 48)):
        updates = returns[address]
        if start not in [value for time, value in updates if time < second - first]:
            raise ValueError(f'wrong starting echo return for {address:02X}: {updates}')
        changes = [(time, value) for time, value in updates if time >= second - first - 2500]
        if case == 'zero':
            if changes or echo_write_disabled is not None:
                raise ValueError(f'zero duration changed echo: {changes}')
            continue
        if len(changes) < 20 or changes[-1][1] != end:
            raise ValueError(f'wrong echo fade endpoint: {changes}')
        if not 111000 <= changes[-1][0] - (second - first) <= 144000:
            raise ValueError(f'wrong echo fade timing: {changes}')
        if case == 'off':
            reset_step = range(0, 9) if address == 0x2C else (0, 248, 249)
            if echo_write_disabled is None or not any(
                    0 <= time - echo_write_disabled <= 9000 and value in reset_step
                    for time, value in changes):
                raise ValueError(f'echo off did not clear the level and inhibit writes: {changes}')
            if paired and abs(first + echo_write_disabled - third) > 2500:
                raise ValueError(f'echo switched off before the due event: {echo_write_disabled}')
        elif echo_write_disabled is not None:
            raise ValueError(f'fade unexpectedly inhibited echo writes: {echo_write_disabled}')
        else:
            values = [value for _, value in changes]
            if values != sorted(values, reverse=end < start):
                raise ValueError(f'non-monotonic raw echo return: {changes}')
    return {'echo_returns': returns, 'echo_write_disabled': echo_write_disabled}


def verify_echo_chords(events):
    pitches = ((1068, 1700), (1132, 1800), (1200, 1908))
    if len(events) != 3 or any(
            mask != 12 or voices.keys() != {2, 3}
            or any(abs(voices[voice] - pitch) > 5 for voice, pitch in zip((2, 3), expected))
            for (_, mask, voices), expected in zip(events, pitches)):
        raise ValueError(f'wrong notes during the echo command: {events}')
    return tuple(event[0] for event in events)


def verify_echo_send(events, trace):
    first, second, third = verify_echo_chords(events)
    controls = {0x4D: (0x0C, 0x08), 0x2C: (0x10, 0x18), 0x3C: (0x18, 0xE0)}
    with trace.open() as stream:
        rows = [tuple(int(row[key]) for key in ('spc_cycle', 'address', 'value'))
                for row in csv.DictReader(stream) if row['kind'] == 'D']
    writes = {}
    for register, (initial, target) in controls.items():
        relevant = [(time, value) for time, address, value in rows
                    if address == register and first - 60000 < time < third]
        initial_times = [time for time, value in relevant if value == initial]
        target_times = [time for time, value in relevant if value == target]
        if (not initial_times or initial_times[0] >= second or not target_times
                or not second <= target_times[0] <= second + 1500):
            raise ValueError(f'echo register {register:02X} changed before or after its due event: {relevant}')
        writes[f'{register:02X}'] = target_times[0] - second
    return {'echo_send_after_second_keyon': writes}


def verify_echo_setup(events, trace):
    first, second, third = verify_echo_chords(events)
    echo_registers = {0x4D, 0x2C, 0x3C, 0x0D, 0x6C, 0x7D, 0x6D}
    with trace.open() as stream:
        rows = [tuple(int(row[key]) for key in ('spc_cycle', 'address', 'value'))
                for row in csv.DictReader(stream) if row['kind'] == 'D']
    writes = [(time, address, value) for time, address, value in rows
              if address in echo_registers and first < time < third]
    inhibit = next((time for time, address, value in writes
                    if address == 0x6C and value & 0x20), 0)
    if not second - 5000 <= inhibit < second:
        raise ValueError(f'echo writes were not inhibited at the due note: {writes}')
    restored = next((time for time, address, value in writes
                     if time > second and address == 0x6C and not value & 0x20), 0)
    if not 16384 <= restored - inhibit <= 30000:
        raise ValueError(f'echo writes resumed outside the old-ring interval: {writes}')
    before = {(address, value) for time, address, value in writes
              if inhibit <= time < second}
    after = {(address, value) for time, address, value in writes if time >= restored}
    if not {(0x7D, 2), (0x6D, 0xEF)} <= before or not {
            (0x4D, 0x0C), (0x2C, 0x10), (0x3C, 0x18), (0x0D, 0x40)} <= after:
        raise ValueError(f'wrong echo ring parameters or restored registers: {writes}')
    muted = {address: value for time, address, value in writes if time < inhibit}
    if any(muted.get(address) != 0 for address in (0x4D, 0x2C, 0x3C, 0x0D)):
        raise ValueError(f'echo routes, returns or feedback remained live at the ring change: {writes}')
    return {'echo_buffer_change': {'write_inhibit': inhibit - second, 'write_enable': restored - second}}


def verify_percussion(events, trace, *, case):
    if case == 'percussion-invalid':
        return verify_invalid(events)
    if case == 'percussion-paired':
        pitches = [(2140, 3210), (3210, 2140), (1602, 1132)]
        sources = [(4, 5), (5, 4), (5, 4)]
        voice_list = [(2, 3)] * len(pitches)
    elif case in ('percussion-late-owner', 'percussion-late-peer'):
        middle = (4, 2140) if case.endswith('-owner') else (5, 3210)
        pitches = [(2140, 3210), (middle[1],), (3210, 3210), (3210, 3210)]
        sources = [(4, 5), (middle[0],), (5, 5), (5, 5)]
        voice_list = [(2, 3), (3,), (2, 3), (2, 3)]
    else:
        tail_pitch, tail_source = (2140, VENDOR_DSP_TRIANGLE) if case == 'percussion-resident-tail' else (1132, 4)
        pitches = [(2140,), (3210,), (1602,), (2140,), (tail_pitch,)]
        sources = [(4,), (5,), (5,), (4,), (tail_source,)]
        voice_list = [(2,)] * len(pitches)
    if len(events) != len(pitches) or any(
            actual_mask != sum(1 << voice for voice in voices) or actual.keys() != set(voices)
            or any(abs(actual[voice] - pitch) > 5 for voice, pitch in zip(voices, expected))
            for (_, actual_mask, actual), expected, voices in zip(events, pitches, voice_list)):
        raise ValueError(f'wrong percussion or following pitched notes: {events}')
    registers = {}
    instruments = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            registers[address] = value
            if address == 0x4C and value:
                instruments.append(tuple(tuple(registers[voice * 16 + field] for field in range(4, 8))
                                         for voice in voice_list[len(instruments)]))
    # ADSR mode ignores GAIN. The resident patch leaves that register
    # with the previous uploaded setting on this voice.
    patches = {VENDOR_DSP_TRIANGLE: (VENDOR_DSP_TRIANGLE, 0x8E, 0xAF, 0x40),
               4: (4, 0x8F, 0x6F, 0x40), 5: (5, 0x8E, 0xAF, 0x60)}
    if instruments != [tuple(patches[source] for source in notes) for notes in sources]:
        raise ValueError(f'wrong percussion samples or envelopes: {instruments}')
    return {'instruments': instruments}


def verify_resident_catalog(events, trace, *, case):
    kind, instruments = resident_catalog_case(case)
    pitch = 1068 if kind == 'pitched' else 2140
    expected_notes = [(4, {2: 0 if selector == 0x3F else pitch}) for selector in instruments]
    if [(mask, voices) for _, mask, voices in events] != expected_notes:
        raise ValueError(f'wrong resident instrument notes: {events}')
    waveforms = (VENDOR_DSP_SQUARE, VENDOR_DSP_TRIANGLE, 0x22, VENDOR_DSP_TRIANGLE,
                 VENDOR_DSP_SQUARE, 0x23, 0x22, 0x23)
    expected_envelopes = []
    for selector in instruments:
        source = waveforms[selector // 8]
        if selector == 0x3F:
            expected_envelopes.append((0, 0, 0))
        else:
            attack, decay = (0x8E, 0xAF) if source & 1 else (0x8F, 0x6F)
            expected_envelopes.append((source, attack, decay))
    registers, onsets = dict.fromkeys((0x24, 0x25, 0x26, 0x27), 0), []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if address in registers:
                registers[address] = value
            if address == 0x4C and value & 4:
                onsets.append(tuple(registers[reg] for reg in (0x24, 0x25, 0x26)))
                if registers[0x25] == 0 and registers[0x27] != 0:
                    raise ValueError('silent instrument retained a direct gain')
    if onsets != expected_envelopes:
        raise ValueError(f'wrong resident waveform or envelope: {onsets}')
    return {'resident_instruments': list(instruments), 'resident_patches': onsets}


def verify_pitch_envelope(events, trace, *, downward):
    starts = (2140, 2404, 1348) if downward else (1068, 1200, 1348)
    ends = (1068, 1200) if downward else (2140, 2404)
    if len(events) != 3 or any(
            mask != 4 or voices.keys() != {2} or abs(voices[2] - pitch) > 6
            for (_, mask, voices), pitch in zip(events, starts)):
        raise ValueError(f'wrong initial envelope pitches: {events}')
    onsets = [time for time, _, _ in events]
    ramps = [[], [], []]
    with trace.open() as stream:
        low = 0
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            if address == 0x22:
                low = value
            elif address == 0x23:
                for index, (first, last) in enumerate(zip(onsets, onsets[1:] + [onsets[-1] + 80000])):
                    if first < time < last - 3000:
                        pitch = low | (value << 8)
                        if not ramps[index] or ramps[index][-1][1] != pitch:
                            ramps[index].append((time - first, pitch))
    for ramp, target in zip(ramps, ends):
        if len(ramp) < 12 or abs(ramp[-1][1] - target) > 6:
            raise ValueError(f'envelope did not reach its target: {ramp}')
        if not 12000 <= ramp[0][0] <= 24000 or not 75000 <= ramp[-1][0] <= 90000:
            raise ValueError(f'wrong pitch envelope timing: {ramp}')
        values = [value for _, value in ramp]
        if values != sorted(values, reverse=downward):
            raise ValueError(f'wrong pitch envelope direction: {ramp}')
    if ramps[2]:
        raise ValueError(f'the final note kept sliding after envelope-off: {ramps[2]}')
    return {'envelopes': ramps}


def verify_paired_envelope(events, trace, *, active):
    pairs = ((1068, 4278 if active else 2138), (1132, 4533 if active else 2265), (1200, 2401))
    if len(events) != 3 or any(
            mask != 12 or pitches.keys() != {2, 3} or
            any(abs(pitches[voice] - pitch) > 8 for voice, pitch in zip((2, 3), expected))
            for (_, mask, pitches), expected in zip(events, pairs)):
        raise ValueError(f'wrong paired envelope key-ons: {events}')
    onsets = [time for time, _, _ in events]
    ramps = [{2: [], 3: []} for _ in onsets]
    low = {}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            voice, register = divmod(address, 16)
            if voice not in (2, 3):
                continue
            if register == 2:
                low[voice] = value
            if register == 3:
                for ramp, first, end in zip(ramps, onsets, onsets[1:] + [onsets[-1] + 90000]):
                    if first < time < end - 5000:
                        pitch = low[voice] | value << 8
                        if not ramp[voice] or pitch != ramp[voice][-1][1]:
                            ramp[voice].append((time - first, pitch))
    if not active:
        if any(points for ramp in ramps for points in ramp.values()):
            raise ValueError(f'unmodulated pair changed pitch inside a note: {ramps}')
        return {'envelopes': ramps}
    for window in ramps[:2]:
        for voice, points in window.items():
            values = [pitch for _, pitch in points]
            start_bounds = (19000, 33000) if voice == 2 else (41000, 53000)
            if len(values) < 6 or values != sorted(values, reverse=voice == 3) or not (
                    start_bounds[0] <= points[0][0] <= start_bounds[1]):
                raise ValueError(f'wrong independent pitch trajectory: {ramps}')
    if not (abs(ramps[0][2][-1][1] - 2140) <= 6 and
            abs(ramps[0][3][-1][1] - 2140) <= 6 and
            ramps[1][3][-1][1] > 2268 and not any(ramps[2].values())):
        raise ValueError(f'wrong targets or clipped and disabled envelopes: {ramps}')
    return {'envelopes': ramps}


def verify_paired_slide(events, trace, case):
    if case.endswith('-invalid'):
        return verify_invalid(events)
    pairs = ((1068, 2138), (1132, 2265), (1200, 2401))
    if len(events) != 3 or any(
            mask != 12 or pitches.keys() != {2, 3} or
            any(abs(pitches[voice] - pitch) > 5 for voice, pitch in zip((2, 3), expected))
            for (_, mask, pitches), expected in zip(events, pairs)):
        raise ValueError(f'wrong paired slide key-ons: {events}')
    onsets = [time for time, _, _ in events]
    low, ramps = {}, {2: [], 3: []}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            voice, register = divmod(address, 16)
            if voice not in ramps:
                continue
            if register == 2:
                low[voice] = value
            if register == 3 and onsets[0] < time < onsets[1] - 5000:
                ramps[voice].append((time - onsets[0], low[voice] | value << 8))
            if register == 3 and (onsets[1] < time < onsets[2] - 5000 or onsets[2] < time):
                raise ValueError(f'voice {voice} retained a previous note slide after retrigger')
    expected_voices = {2, 3} if case == PAIRED_SLIDE_CASES[0] else {2} if case.endswith('-one') else set()
    if {voice for voice, ramp in ramps.items() if ramp} != expected_voices:
        raise ValueError(f'wrong slide voice selection: {ramps}')
    for voice in expected_voices:
        ramp = ramps[voice]
        start, end, pitch = (19000, 33000, 2140) if voice == 2 else (41000, 53000, 1068)
        values = [value for _, value in ramp]
        if (len(ramp) < 10 or values != sorted(set(values), reverse=voice == 3) or
                not start <= ramp[0][0] <= end or abs(ramp[-1][1] - pitch) > 5):
            raise ValueError(f'wrong paired slide direction or target: {ramps}')
    return {'slides': ramps}


def observe_envelope_slide(events, trace, case):
    paired = '-paired-' in case
    mode = case.split('-', 4)[-1]
    first = {2: 2140 if mode == 'from' else 1068}
    if paired:
        first[3] = 1700
    expected = ((12 if paired else 4, first), (4, {2: 2404 if mode == 'from' else 1200}))
    if tuple((mask, pitches) for _, mask, pitches in events) != expected:
        raise ValueError(f'{case}: incorrect key-ons: {events}')
    onset, after = [item[0] for item in events]
    pitches, second, low = [], [], {}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            voice, register = divmod(address, 16)
            if register == 2:
                low[voice] = value
            if register == 3 and voice == 2 and after < time:
                second.append((time - after, low[voice] | value << 8))
            if register == 3 and onset < time < after - 3000:
                pitch = low[voice] | value << 8
                if voice == 2 and (not pitches or pitches[-1][1] != pitch):
                    pitches.append((time - onset, pitch))
                if voice == 3 and pitch != 1700:
                    raise ValueError(f'{case}: the held peer changed pitch to {pitch}')
    if mode == 'retrigger' and second:
        raise ValueError(f'{case}: queued pitch from the first note leaked into the next note: {second}')
    return pitches


def verify_envelope_slide(events, trace, case, *, model, cartridge):
    pitches = observe_envelope_slide(events, trace, case)
    mode = case.split('-', 4)[-1]
    if mode == 'tie':
        layout = 'paired' if '-paired-' in case else 'solo'
        reference = json.loads(TIE_SLIDE_REFERENCE.read_text())
        expected = [entry for entry in reference['observations']
                    if entry['model'] == model and entry['layout'] == layout]
        if (reference['format'] != 'gbb-sgb-pitch-slide-tie-boundary-v1' or len(expected) != 1
                or expected[0]['cartridge_sha256'] != hashlib.sha256(cartridge.read_bytes()).hexdigest()):
            raise ValueError(f'{case}: original tie observation used a different input')
        expected = expected[0]
        if not pitches or len(events) != expected['keyon_count']:
            raise ValueError(f'{case}: missing original tie trajectory')
        peak = max(range(len(pitches)), key=lambda index: pitches[index][1])
        envelope, slide = pitches[:peak + 1], pitches[peak + 1:]
        # Whole-score-tick interpolation can lag the observed fractional
        # phase by a tick. The pitch window admits the measured one-step
        # quantization difference while excluding the full octave target.
        if (len(envelope) < 8 or len(slide) < 2
                or any(a >= b for (_, a), (_, b) in zip(envelope, envelope[1:]))
                or any(a <= b for (_, a), (_, b) in zip(slide, slide[1:]))
                or abs(envelope[-1][1] - expected['last_rising_write'][1]) > 104
                or any(abs(actual[0] - expected[key][0]) > 5500 for actual, key in
                       ((envelope[-1], 'last_rising_write'), (slide[0], 'first_falling_write'),
                        (slide[-1], 'endpoint')))
                or abs(slide[-1][1] - expected['endpoint'][1]) > 5):
            raise ValueError(f'{case}: did not hand off the clipped envelope at the tie: {pitches}')
        return {'envelope_pitch_writes': envelope, 'queued_slide_pitch_writes': slide,
                'original_tie_observation': expected}
    downward = mode == 'from'
    envelope_target = 1068 if downward else 2140
    turning_point = next((index + 1 for index, (_, pitch) in enumerate(pitches)
                          if abs(pitch - envelope_target) <= 5), len(pitches))
    envelope, slide = pitches[:turning_point], pitches[turning_point:]
    minimum = 8 if mode == 'retrigger' else 16
    envelope_wrong = any((a <= b) if downward else (a >= b)
                         for (_, a), (_, b) in zip(envelope, envelope[1:]))
    if len(envelope) < minimum or envelope_wrong:
        raise ValueError(f'{case}: incorrect first pitch envelope: {pitches}')
    if mode == 'retrigger':
        if slide or envelope[-1][1] >= 2140 or envelope[-1][0] >= 67000:
            raise ValueError(f'{case}: first pitch envelope survived retrigger: {pitches}')
    elif abs(envelope[-1][1] - envelope_target) > 5 or not 88000 <= envelope[-1][0] <= 98000:
        raise ValueError(f'{case}: envelope has the wrong endpoint or note phase: {envelope[-1]}')
    if mode in ('active', 'immediate', 'from'):
        start, end = (0, 9000) if mode == 'immediate' else (29000, 43000)
        if (len(slide) < 6 or abs(slide[-1][1] - 1604) > 5
                or not start <= slide[0][0] - envelope[-1][0] <= end
                or any((a >= b) if downward else (a <= b)
                       for (_, a), (_, b) in zip(slide, slide[1:]))):
            raise ValueError(f'{case}: incorrect queued slide after envelope endpoint: {pitches}')
    elif slide:
        raise ValueError(f'{case}: unexpected slide after envelope endpoint: {pitches}')
    return {'envelope_pitch_writes': envelope, 'queued_slide_pitch_writes': slide}


def verify_inherit(events, trace, *, paired):
    notes = [(4, {2: pitch}) for pitch in (1068, 1700, 1604)]
    if paired:
        notes = [(12, {2: 1068, 3: 1132}), (12, {2: 1700, 3: 1512}),
                 (4, {2: 1604}), (8, {3: 1604})]
    if len(events) != len(notes) or any(
            mask != target_mask or voices.keys() != pitches.keys()
            or any(abs(voices[voice] - pitch) > 5 for voice, pitch in pitches.items())
            for (_, mask, voices), (target_mask, pitches) in zip(events, notes)):
        raise ValueError(f'wrong notes with inherited voice settings: {events}')
    gaps = [after[0] - before[0] for before, after in zip(events, events[1:])]
    if not all(79000 <= gap <= 100000 for gap in gaps[:2]) or (
            paired and not 39000 <= gaps[2] <= 51000):
        raise ValueError(f'voice duration did not survive the pattern transition: {gaps}')
    levels, observations = {}, []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            address, value = int(row['address']), int(row['value'])
            if address in (32, 33, 48, 49):
                levels[address] = value
            if address == 0x4C and value & 12:
                observations.append(tuple(levels.get(index, 0) for index in (32, 33, 48, 49)))
    left, right, peer_left, peer_right = observations[0]
    if left or not right or (paired and (not peer_left or peer_right or peer_left == right)):
        raise ValueError(f'bad starting balance: {observations[0]}')
    if any(item != observations[0] for item in observations):
        raise ValueError(f'pan or gain changed after entering the new pattern: {observations}')
    return {'intervals': gaps, 'gains': observations[0]}


def verify_vibrato(events, trace, *, active):
    if [(mask, voices) for _, mask, voices in events] != [(4, {2: 1068}), (4, {2: 1132})]:
        raise ValueError(f'vibrato changed note onsets: {events}')
    first, after = (event[0] for event in events)
    if not 255000 <= after - first <= 267000:
        raise ValueError(f'vibrato changed note duration: {after - first}')
    low = 0
    modulation = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[field]) for field in ('spc_cycle', 'address', 'value'))
            if address == 0x22:
                low = value
            elif address == 0x23 and first < time < after - 3000:
                modulation.append((time - first, low | value << 8))
            elif address == 0x23 and time >= after:
                raise ValueError('vibrato continued past the second key-on')
    if not active:
        if modulation:
            raise ValueError('unchanged note unexpectedly modulated')
        return {'pitch_writes': 0}
    if not 110 <= len(modulation) <= 125 or not 19000 <= modulation[0][0] <= 25000:
        raise ValueError(f'wrong vibrato delay or number of updates: {modulation}')
    pitches = [pitch for _, pitch in modulation]
    if not 1052 <= min(pitches) <= 1060 or not 1079 <= max(pitches) <= 1088:
        raise ValueError(f'wrong pitch excursion: {min(pitches)}..{max(pitches)}')
    return {'first_pitch_offset': modulation[0][0], 'pitch_writes': len(pitches),
            'min_pitch': min(pitches), 'max_pitch': max(pitches)}


def verify_vibrato_fade(events, trace, *, zero):
    expected = [(4, {2: 1068}), (4, {2: 1068}), (4, {2: 1132})]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong vibrato fade note onsets: {events}')
    onsets = [time for time, _, _ in events]
    if not all(300000 <= b - a <= 313000 for a, b in zip(onsets, onsets[1:])):
        raise ValueError(f'vibrato fade changed note spacing: {onsets}')
    low = 0
    writes = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[field]) for field in ('spc_cycle', 'address', 'value'))
            if address == 0x22:
                low = value
            elif address == 0x23:
                writes.append((time, low | value << 8))
    depths = []
    for onset in onsets[:2]:
        # A few reference writes near onset update DSP pitch in separate
        # byte operations. Sample after both parts of the onset settle.
        ranges = ((30000, 65000), (85000, 120000), (180000, 240000))
        windows = [[abs(pitch - 1068) for time, pitch in writes if begin <= time - onset < end]
                   for begin, end in ranges]
        if any(len(window) < 10 for window in windows):
            raise ValueError(f'missing periodic pitch updates for note at {onset}')
        early, middle, late = (max(window) for window in windows)
        if not 36 <= late <= 46:
            raise ValueError(f'unexpected full excursion: {late}')
        if zero and not 36 <= early <= 46:
            raise ValueError(f'zero duration incorrectly faded in: {early}')
        if not zero and not 5 <= early < middle < late:
            raise ValueError(f'vibrato depth did not rise: {early}, {middle}, {late}')
        depths.append([early, middle, late])
    if any(time > onsets[-1] for time, _ in writes):
        raise ValueError('pitch modulation continued after E4')
    return {'absolute_pitch_excursions': depths}


def verify_poly_vibrato_fade(events, trace):
    expected = ({2: 1068, 3: 1132}, {2: 1068, 3: 1132}, {2: 1132, 3: 1200})
    if len(events) != 3 or any(mask != 12 or pitches.keys() != reference.keys() or
                               any(abs(pitches[voice] - pitch) > 1 for voice, pitch in reference.items())
                               for (_, mask, pitches), reference in zip(events, expected)):
        raise ValueError(f'wrong paired vibrato-fade onsets: {events}')
    onsets = [time for time, _, _ in events]
    if not all(300000 <= b - a <= 320000 for a, b in zip(onsets, onsets[1:])):
        raise ValueError(f'wrong paired note durations: {onsets}')
    low = [0, 0]
    offsets = [[], []]
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[field]) for field in ('spc_cycle', 'address', 'value'))
            if address in (0x22, 0x32):
                low[(address - 0x22) // 16] = value
            elif address in (0x23, 0x33):
                voice = (address - 0x23) // 16
                offsets[voice].append((time, abs((low[voice] | value << 8) - expected[0][voice + 2])))
    results = []
    for onset in onsets[:2]:
        windows = [[max((shift for time, shift in writes if begin <= time - onset < end), default=0)
                    for begin, end in ((33000, 68000), (85000, 120000), (180000, 240000))]
                   for writes in offsets]
        early, middle, late = windows[0]
        if not 5 <= early < middle < late or not 34 <= late <= 48 or not all(34 <= depth <= 50 for depth in windows[1]):
            raise ValueError(f'concurrent vibrato fades interfered: {windows}')
        results.append(windows)
    if any(time > onsets[-1] for writes in offsets for time, _ in writes):
        raise ValueError('paired vibrato continued after E4')
    return {'paired_absolute_pitch_excursions': results}


def verify_tremolo(events, trace):
    expected = [(4, {2: pitch}) for pitch in (1068, 1068, 1132)]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong tremolo key-ons or probe pitches: {events}')
    onsets = [time for time, _, _ in events]
    if not all(300000 <= b - a <= 313000 for a, b in zip(onsets, onsets[1:])):
        raise ValueError(f'tremolo changed note spacing: {onsets}')
    channels = [[], []]
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[field]) for field in ('spc_cycle', 'address', 'value'))
            if address in (0x20, 0x21):
                channels[address - 0x20].append((time, value))
            if address in (0x22, 0x23) and any(start + 3000 < time < end - 5000
                                              for start, end in zip(onsets, onsets[1:])):
                raise ValueError('volume modulation also changed the pitch')
    measurements = []
    for onset, next_onset in zip(onsets, onsets[1:]):
        windows = [[(time - onset, level) for time, level in channel if onset < time < next_onset - 5000]
                   for channel in channels]
        left, right = ([level for _, level in window] for window in windows)
        if left != right or len(left) < 120 or not 13000 <= windows[0][0][0] <= 26000:
            raise ValueError('tremolo did not modulate both centered channels after the delay')
        low, high = min(left), max(left)
        if high < 6 or low * 4 > high or high > 127:
            raise ValueError(f'inadequate volume modulation: {low}..{high}')
        peaks = [time for (time, level), next_level in zip(windows[0], left[1:])
                 if 4 * level >= 3 * high > 4 * next_level]
        if len(peaks) < 7 or not 26000 <= (peaks[-1] - peaks[0]) / (len(peaks) - 1) <= 32000:
            raise ValueError(f'unexpected modulation period: {peaks}')
        measurements.append({'first_update': windows[0][0][0], 'level_range': [low, high],
                             'gain_writes': len(left), 'period': (peaks[-1] - peaks[0]) // (len(peaks) - 1)})
    if any(time > onsets[-1] for channel in channels for time, _ in channel):
        raise ValueError('volume modulation continued after EC')
    return {'tremolo': measurements}


def verify_paired_tremolo(events, trace, *, active):
    pairs = ((1068, 2138), (1132, 2265), (1200, 2401))
    if len(events) != 3 or any(
            mask != 12 or pitches.keys() != {2, 3} or
            any(abs(pitches[voice] - pitch) > 5 for voice, pitch in zip((2, 3), expected))
            for (_, mask, pitches), expected in zip(events, pairs)):
        raise ValueError(f'wrong paired tremolo key-ons: {events}')
    onsets = [time for time, _, _ in events]
    writes = [{voice: {0: [], 1: []} for voice in (2, 3)} for _ in onsets]
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[name]) for name in ('spc_cycle', 'address', 'value'))
            voice, register = divmod(address, 16)
            if voice not in (2, 3) or register > 3:
                continue
            for window, first, end in zip(writes, onsets, onsets[1:] + [onsets[-1] + 80000]):
                if first + 300 < time < end - 6000:
                    if register >= 2:
                        raise ValueError(f'paired tremolo altered voice {voice} pitch at {time}')
                    window[voice][register].append((time - first, value))
    measurements = []
    for index, window in enumerate(writes):
        samples = []
        for voice in (2, 3):
            loud_side = int(voice == 2)
            silent, modulation = window[voice][1 - loud_side], window[voice][loud_side]
            if any(value for _, value in silent):
                raise ValueError(f'paired tremolo changed the panning of voice {voice}')
            if not active or index == 2:
                if modulation or silent:
                    raise ValueError(f'voice {voice} modulated in a steady note: {window}')
                continue
            minimum, maximum = ((12000, 27000) if voice == 2 else (33000, 49000))
            levels = [value for _, value in modulation]
            if len(levels) < 14 or not minimum <= modulation[0][0] <= maximum:
                raise ValueError(f'wrong onset or duration of voice {voice} tremolo: {window}')
            low, high = min(levels), max(levels)
            if (not 6 <= high <= 127 or
                    (low * 4 > high if voice == 2 else not 0 < low < high // 2)):
                raise ValueError(f'wrong depth of voice {voice} tremolo: {low}..{high}')
            samples.append({'first_update': modulation[0][0], 'level_range': [low, high]})
        measurements.append(samples)
    return {'paired_tremolo': measurements}


def verify_poly_vibrato(events, trace, *, active):
    if [(mask, voices) for _, mask, voices in events] != [
            (12, {2: 1068, 3: 1132}), (12, {2: 1200, 3: 1272})]:
        raise ValueError(f'vibrato changed paired note onsets: {events}')
    first, after = (event[0] for event in events)
    if not 255000 <= after - first <= 267000:
        raise ValueError(f'vibrato changed paired note duration: {after - first}')
    low, modulation = {}, {2: [], 3: []}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            time, address, value = (int(row[field]) for field in ('spc_cycle', 'address', 'value'))
            voice, register = divmod(address, 16)
            if voice not in modulation:
                continue
            if register == 2:
                low[voice] = value
            elif register == 3 and first < time < after - 3000:
                modulation[voice].append((time - first, low[voice] | value << 8))
            elif register == 3 and time >= after:
                raise ValueError(f'voice {voice} modulated after E4')
    if not active:
        if any(modulation.values()):
            raise ValueError('unchanged pair unexpectedly modulated')
        return {'pitch_writes': [0, 0]}
    results = {}
    for voice, bounds in ((2, (20000, 30000, 1052, 1060, 1079, 1088)),
                          (3, (40000, 52000, 1108, 1124, 1146, 1160))):
        earliest, latest, min_lo, min_hi, max_lo, max_hi = bounds
        writes = modulation[voice]
        if not writes:
            raise ValueError(f'voice {voice} never modulated')
        pitches = [pitch for _, pitch in writes]
        if (not earliest <= writes[0][0] <= latest or not 85 <= len(writes) <= 125
                or not min_lo <= min(pitches) <= min_hi or not max_lo <= max(pitches) <= max_hi):
            raise ValueError(f'voice {voice}: incorrect delay or modulation {writes}')
        results[voice] = {'delay': writes[0][0], 'writes': len(writes),
                          'low': min(pitches), 'high': max(pitches)}
    return {'vibrato': results}


def verify_polyphony(events, case):
    voices = VOICES[case]
    steps = (voices, voices[::2], voices[1::2], voices)
    notes = (0x98, 0x99, 0x99, 0xA0)
    pitches = (1068, 1132, 1200, 1272, 1348, 1428, 1512, 1604,
               1700, 1800, 1908, 2020, 2140, 2268, 2404, 2548)
    expected = [(sum(1 << voice for voice in active),
                 {voice: pitches[note + voice - 0x98] for voice in active})
                for active, note in zip(steps, notes)]
    if [(mask, active) for _, mask, active in events] != expected:
        raise ValueError(f'wrong voice allocation or pitches in {case}: {events}')
    bounds = ((43000, 54000), (18500, 28000), (65000, 92000))
    if any(not low <= after[0] - before[0] <= high
           for (low, high), before, after in zip(bounds, events, events[1:])):
        raise ValueError(f'wrong sequence intervals in {case}: {events}')


def verify_tie(events, trace, *, rest):
    expected = [(4, {2: 1200}), (4, {2: 1700})]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong key-ons across tie or rest: {events}')
    first, after = (event[0] for event in events)
    if not 171000 <= after - first <= 181000:
        raise ValueError(f'wrong total note and continuation duration: {after - first}')
    with trace.open() as stream:
        keyoffs = [int(row['spc_cycle']) - first for row in csv.DictReader(stream)
                   if row['kind'] == 'D' and int(row['address']) == 0x5C
                   and int(row['value']) & 4 and first <= int(row['spc_cycle']) < after]
    start, end = (30000, 49000) if rest else (115000, 135000)
    if not keyoffs or not start <= keyoffs[0] <= end:
        raise ValueError(f'wrong first key-off during tie or rest: {keyoffs}')
    return {'first_keyoff_offset': keyoffs[0], 'onset_interval': after - first}


def verify_poly_tie(events, trace, *, rest):
    expected = ((12, {2: 1068, 3: 1132}), (8, {3: 1272}), (12, {2: 1700, 3: 1428}))
    if len(events) != len(expected) or any(
            mask != target_mask or voices.keys() != pitches.keys()
            or any(abs(voices[voice] - pitch) > 5 for voice, pitch in pitches.items())
            for (_, mask, voices), (target_mask, pitches) in zip(events, expected)):
        raise ValueError(f'wrong concurrent key-ons across tie or rest: {events}')
    first, middle, last = (event[0] for event in events)
    if not 86000 <= middle - first <= 97000 or not 171000 <= last - first <= 183000:
        raise ValueError(f'tie changed both tracks’ timing: {middle - first}, {last - first}')
    keyoffs = {}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D' or int(row['address']) != 0x5C:
                continue
            time = int(row['spc_cycle'])
            if first < time < last:
                for voice in (2, 3):
                    if int(row['value']) & (1 << voice):
                        keyoffs.setdefault(voice, time - first)
    ranges = {2: (75000, 85000) if rest else (160000, 173000), 3: (75000, 85000)}
    if any(not low <= keyoffs.get(voice, 0) <= high for voice, (low, high) in ranges.items()):
        raise ValueError(f'wrong concurrent key-offs across tie or rest: {keyoffs}')
    return {'first_keyoffs': keyoffs, 'onset_offsets': [middle - first, last - first]}


def verify_pattern_leading(events, trace, case):
    paired = '-paired-' in case
    loop = '-loop-' in case
    intro = (12, {2: 1068, 3: 1700}) if paired else (4, {2: 1068})
    pattern = ((8, {3: 1800}), (12, {2: 1132, 3: 1908})) if paired else ((4, {2: 1132}),)
    repeats, remainder = divmod(len(events) - 1, len(pattern))
    minimum, maximum = (7, 10) if loop else (1, 1)
    if not minimum <= repeats <= maximum or (remainder and not loop):
        raise ValueError(f'wrong number of later patterns before completion or stop: {events}')
    expected = [intro, *(pattern * repeats), *pattern[:remainder]]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong notes across the leading silent slot: {events}')
    boundaries = [events[index][0] for index in range(0, 1 + repeats * len(pattern), len(pattern))]
    if any(not 167000 <= after - before <= 190000 for before, after in zip(boundaries, boundaries[1:])):
        raise ValueError(f'wrong time across the leading silent slot: {events}')
    first = events[0][0]
    first_release = None
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D' or int(row['address']) != 0x5C:
                continue
            offset = int(row['spc_cycle']) - first
            if offset > 0 and int(row['value']) & 4:
                first_release = offset
                break
    if first_release is None or not 54000 <= first_release <= 81000:
        raise ValueError(f'leading tie unexpectedly held the preceding gate: {first_release}')
    return {'first_keyoff_offset': first_release, 'pattern_onset_offsets': [cycle - first for cycle in boundaries[1:]]}


def verify_pattern_carry(events, trace, case):
    next_note = case.endswith('-note')
    absent = case.endswith('-absent')
    closed = case.endswith('-closed')
    expected = [(12, {2: 1068, 3: 1700}),
                (12, {2: 1200, 3: 1800}) if next_note else (8, {3: 1800}),
                (8, {3: 1908}) if absent else (12, {2: 1132, 3: 1908})]
    if [(mask, voices) for _, mask, voices in events] != expected:
        raise ValueError(f'wrong pattern onsets after clipping the old voice: {events}')
    first, boundary, last = (cycle for cycle, _, _ in events)
    releases = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] == 'D' and int(row['address']) == 0x5C and int(row['value']) & 4:
                cycle = int(row['spc_cycle'])
                if cycle > first:
                    releases.append(cycle)
    if not releases:
        raise ValueError('voice 2 never released, including after the score ended')
    release = releases[0]
    if closed:
        if not 54000 <= release - first <= 81000:
            raise ValueError(f'closed gate changed timing: {release - first}')
    elif absent:
        if not 65000 <= release - last <= 110000:
            raise ValueError(f'absent voice must hold until completion: {release - last}')
    elif not boundary + 64000 <= release < last:
        raise ValueError(f'voice released before the returning event gate: {release - boundary}')
    return {'first_voice2_keyoff': release - first, 'boundary_offset': boundary - first,
            'last_onset_offset': last - first}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--firmware', type=Path, help='compare with other portable binaries')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--solo', action='store_true', help='check both solo channel fixtures')
    selection.add_argument('--call-replacement', action='store_true',
                           help='check replacement of the return record and zero-count calls')
    selection.add_argument('--multi', action='store_true', help='check paired multi-event playback')
    selection.add_argument('--tie', action='store_true', help='check solo note ties and rest controls')
    selection.add_argument('--poly-tie', action='store_true', help='check independent paired note ties')
    selection.add_argument('--directory', action='store_true', help='check high score IDs')
    selection.add_argument('--voices', action='store_true', help='verify all eight isolated DSP voices')
    selection.add_argument('--polyphony', action='store_true', help='verify voices playing together')
    selection.add_argument('--pattern-boundary', action='store_true', help='verify simultaneous note and track end ordering')
    selection.add_argument('--pattern-handoff', action='store_true', help='verify pending notes carried into later patterns')
    selection.add_argument('--pattern-tail-pan', action='store_true',
                           help='check pan assignments, fades and cancellations across a pattern end')
    selection.add_argument('--pattern-tail-gain', action='store_true',
                           help='check voice and song gain at the first track terminator')
    selection.add_argument('--solo-tail-gain', action='store_true',
                           help='check the gain inherited by the next solo pattern')
    selection.add_argument('--pattern-final', action='store_true', help='verify pending notes at score completion')
    selection.add_argument('--boundary-controls', action='store_true',
                           help='verify shared controls before and at the first track terminator')
    selection.add_argument('--boundary-echo-orders', action='store_true',
                           help='verify signed echo returns and command order at the first track terminator')
    selection.add_argument('--boundary-echo-resizes', action='store_true',
                           help='verify ordered echo setups around the first track terminator')
    selection.add_argument('--pitch-controls', action='store_true', help='check transposition and fine tune')
    selection.add_argument('--tempo-fade', action='store_true', help='check score tempo changes over time')
    selection.add_argument('--live-tempo', action='store_true', help='cancel a running tempo fade')
    selection.add_argument('--tempo-order', action='store_true', help='check consecutive tempo commands')
    selection.add_argument('--poly-tempo', action='store_true', help='check shared tempo on the due voice event')
    selection.add_argument('--poly-gain', action='store_true', help='check shared song gain with opposing pan')
    selection.add_argument('--voice-fades', action='store_true', help='check independent voice-volume fades')
    selection.add_argument('--voice-boundaries', action='store_true',
                           help='compare voice gain at canceled events and pattern ends with both original boards')
    selection.add_argument('--song-gain-order', action='store_true', help='check ordered song-volume changes')
    selection.add_argument('--voice-gain-order', action='store_true', help='check ordered voice-volume changes')
    selection.add_argument('--solo-gain', action='store_true', help='check solo volume assignments and cancellation')
    selection.add_argument('--vibrato', action='store_true', help='check modulation without retriggering')
    selection.add_argument('--vibrato-fade', action='store_true', help='check note vibrato fade and zero duration')
    selection.add_argument('--tremolo', action='store_true', help='check in-note volume modulation and disable')
    selection.add_argument('--long-form', action='store_true', help='check finite scores past eight patterns')
    selection.add_argument('--repeat', action='store_true', help='check counted branches and persistent loops')
    selection.add_argument('--pan-phase', action='store_true', help='check independent stereo phase')
    selection.add_argument('--mix-slides', action='store_true', help='check pan and volume fade trajectories')
    selection.add_argument('--pan-cancel', action='store_true', help='check cancellation of live solo and paired pan fades')
    selection.add_argument('--pan-assign', action='store_true', help='check position assignment with live solo and paired fades')
    selection.add_argument('--pattern-leading', action='store_true', help='check leading silent events across a pattern change')
    selection.add_argument('--pattern-carry', action='store_true', help='check sounding gates clipped by an earlier peer end')
    selection.add_argument('--pitch-slide', action='store_true', help='check timed in-note pitch slides')
    selection.add_argument('--envelope-slide', action='store_true',
                           help='check how note slides interact with inherited pitch envelopes')
    selection.add_argument('--echo-slide', action='store_true', help='check stereo echo return fades')
    selection.add_argument('--poly-echo', action='store_true', help='check echo fades across concurrent notes')
    selection.add_argument('--percussion', action='store_true', help='check timed percussion patch selection')
    selection.add_argument('--pitch-envelope', action='store_true', help='check persistent note pitch envelopes')
    selection.add_argument('--inherit', action='store_true', help='check voice settings across patterns')
    selection.add_argument('--asset-redirect', action='store_true', help='check uploaded instrument indirection')
    selection.add_argument('--asset-tuning', action='store_true', help='check fractional and wrapped tuning')
    selection.add_argument('--resident-catalog', action='store_true', help='check built-in pitched and percussion instruments')
    selection.add_argument('--asset-relocation', action='store_true', help='check uploaded sample addresses')
    selection.add_argument('--asset-stream', action='store_true', help='check sample data split across screen uploads')
    selection.add_argument('--sample-overlap', action='store_true',
                           help='check valid sample overwrites and a missing sample tail')
    selection.add_argument('--cache-resume', action='store_true',
                           help='check score playback after a rejected screen interrupts the cache copier')
    selection.add_argument('--sample-catalog', nargs='?', const='all', choices=('all', 'split'),
                           help='check all sample catalogs or only the split start and loop catalogs')
    selection.add_argument('--fast-sample-stream', action='store_true', help='check complete three-field sample uploads')
    selection.add_argument('--score-range', action='store_true', help='check the upper score bank and bounds')
    selection.add_argument('--effect-allocation', action='store_true',
                           help='check effects sharing the DSP with an uploaded score')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    inputs = args.output / 'input.script'
    inputs.write_text('GBB SGB input v1\n0 none\n')
    report, failures = {}, []
    firmware = args.firmware or args.suite
    voice_boundaries = load_voice_boundaries() if args.voice_boundaries else None
    if args.effect_allocation:
        witnesses = [('uploaded-music-effects-allocation.gb', verify_effect_allocation)]
    elif args.asset_redirect:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('asset-redirect', 'asset-redirect-invalid', 'asset-pair',
                                  'asset-pair-invalid', 'asset-packed', 'asset-packed-invalid',
                                  'asset-extended', 'asset-extended-invalid')]
    elif args.resident_catalog:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in RESIDENT_CATALOG_CASES]
    elif args.asset_tuning:
        witnesses = [(f'uploaded-music-{ASSET_TUNING_CASE}.gb', verify_asset_tuning)]
    elif args.asset_relocation:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in ASSET_RELOCATION_CASES]
    elif args.cache_resume:
        witnesses = [(f'uploaded-music-{case}.gb', verify_three_note_score) for case in CACHE_RESUME_CASES]
    elif args.sample_catalog:
        cases = tuple(case for case in ASSET_STREAM_CASES if '-sparse-' in case and '-catalog' in case)
        cases = tuple(SPLIT_SAMPLE_CATALOGS) if args.sample_catalog == 'split' else cases + LOW_SAMPLE_SOURCE_CASES
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in cases]
    elif args.asset_stream or args.fast_sample_stream or args.sample_overlap:
        if args.sample_overlap:
            cases = (SAME_SCREEN_SAMPLE_OVERLAP, STAGED_SAMPLE_OVERLAP,
                     'asset-stream-sparse-separate-overlap-invalid')
        elif args.fast_sample_stream:
            cases = FAST_SAMPLE_STREAM_CASES
        else:
            cases = ASSET_STREAM_CASES + LOW_SAMPLE_SOURCE_CASES
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in cases]
    elif args.pattern_boundary:
        witnesses = [(f'uploaded-music-pattern-{case}.gb', verify_invalid) for case in BOUNDARY_CASES]
    elif args.pattern_tail_pan:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in PATTERN_TAIL_PAN_CASES]
    elif args.pattern_tail_gain:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in PATTERN_TAIL_GAIN_CASES]
    elif args.solo_tail_gain:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in SOLO_TAIL_GAIN_CASES]
    elif args.pattern_handoff:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in PATTERN_HANDOFF_CASES if case not in PATTERN_FINAL_CASES]
    elif args.pattern_final:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in PATTERN_FINAL_CASES]
    elif args.boundary_controls:
        witnesses = [(f'uploaded-music-boundary-{case}.gb', verify_invalid)
                     for case in BOUNDARY_CONTROL_CASES
                     if case.rsplit('-', 1)[0] not in ('echo-off', 'echo-ring')]
    elif args.boundary_echo_orders:
        witnesses = [(f'uploaded-music-boundary-{case}.gb', verify_invalid)
                     for case in (*ECHO_ORDERS, *ECHO_ORDERS_SETTLED)]
    elif args.boundary_echo_resizes:
        witnesses = [(f'uploaded-music-boundary-{case}.gb', verify_invalid) for case in ECHO_RESIZES]
    elif args.score_range:
        witnesses = [(f'uploaded-music-{case}.gb',
                      verify_invalid if case.endswith('-invalid') else verify_three_note_score)
                     for case in SCORE_RANGE_CASES]
    elif args.inherit:
        witnesses = [(f'uploaded-music-inherit-{case}.gb', verify_invalid)
                     for case in ('solo', 'paired')]
    elif args.mix_slides:
        witnesses = [(f'uploaded-music-mix-slide-{case}.gb', verify_invalid)
                     for case in ('pan', 'voice', 'global', 'pan-zero', 'paired')]
    elif args.pitch_slide:
        witnesses = [(f'uploaded-music-pitch-slide-{case}.gb', verify_invalid)
                     for case in ('up', 'down', 'asset', 'invalid')]
        witnesses.extend((f'uploaded-music-{case}.gb', verify_invalid) for case in PAIRED_SLIDE_CASES)
        witnesses.extend((f'uploaded-music-{case}.gb', verify_invalid) for case in ENVELOPE_SLIDE_CASES)
    elif args.envelope_slide:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in ENVELOPE_SLIDE_CASES]
    elif args.echo_slide:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in SOLO_ECHO_WITNESSES]
    elif args.poly_echo:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in PAIRED_ECHO_WITNESSES]
    elif args.percussion:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('percussion', 'percussion-paired', 'percussion-invalid', 'percussion-resident-tail',
                                  'percussion-late-owner', 'percussion-late-peer')]
    elif args.pitch_envelope:
        witnesses = [(f'uploaded-music-pitch-envelope-{direction}.gb', verify_invalid)
                     for direction in ('to', 'from')]
        witnesses.extend((f'uploaded-music-{case}.gb', verify_invalid) for case in PAIRED_ENVELOPE_CASES)
    elif args.pan_phase:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('pan-phase', 'pan-phase-paired')]
    elif args.repeat:
        witnesses = [('uploaded-music-repeat-two.gb',
                      lambda events: verify_phrase_repeat(events, loop=False)),
                     ('uploaded-music-repeat-loop.gb',
                      lambda events: verify_phrase_repeat(events, loop=True)),
                     ('uploaded-music-repeat-invalid.gb', verify_invalid)]
        witnesses.extend((f'uploaded-music-{case}.gb', verify_invalid if case.endswith('-invalid')
                          else lambda events, case=case: verify_phrase_branch(events, case))
                         for case in PHRASE_BRANCH_CASES)
    elif args.long_form:
        witnesses = [('uploaded-music-long-form.gb', verify_long_form),
                     ('uploaded-music-long-form-invalid.gb', verify_invalid)]
    elif args.tremolo:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('tremolo', *PAIRED_TREMOLO_CASES)]
    elif args.vibrato_fade:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('vibrato-fade', 'vibrato-fade-zero', 'vibrato-fade-paired')]
    elif args.vibrato:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('vibrato', 'vibrato-steady',
                                  'vibrato-paired', 'vibrato-paired-steady')]
    elif args.tempo_fade:
        witnesses = [(f'uploaded-music-{case}.gb', lambda events, case=case: verify_tempo_fade(events, case))
                     for case in ('tempo-fade', 'tempo-zero', 'tempo-steady')]
    elif args.live_tempo:
        witnesses = [(f'uploaded-music-{case}.gb', lambda events, case=case: verify_live_tempo(events, case))
                     for case in LIVE_TEMPO_CASES]
    elif args.tempo_order:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in TEMPO_ORDER_CASES]
    elif args.poly_tempo:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('tempo-paired', 'tempo-paired-fade', 'tempo-paired-steady')]
    elif args.poly_gain:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid)
                     for case in ('volume-paired', 'volume-paired-fade', 'volume-paired-steady')]
    elif args.voice_fades:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in VOICE_FADE_CASES]
    elif args.voice_boundaries:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in VOICE_BOUNDARY_CASES]
    elif args.song_gain_order:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in SONG_GAIN_ORDER_CASES]
    elif args.voice_gain_order:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in VOICE_GAIN_ORDER_CASES]
    elif args.solo_gain:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in SOLO_GAIN_CASES]
    elif args.pan_cancel:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in PAN_CANCEL_CASES]
    elif args.pan_assign:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in PAN_ASSIGN_CASES]
    elif args.pattern_leading:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in PATTERN_LEADING_CASES]
    elif args.pattern_carry:
        witnesses = [(f'uploaded-music-{case}.gb', verify_invalid) for case in PATTERN_CARRY_CASES]
    elif args.pitch_controls:
        witnesses = [(f'uploaded-music-{case}.gb',
                      lambda events, case=case: verify_pitch_controls(events, case))
                     for case in ('transpose', 'tune', *TRANSPOSE_OWNER_CASES, *TRANSPOSE_TAIL_CASES)]
    elif args.polyphony:
        witnesses = [(f'uploaded-music-poly-{case}.gb',
                      lambda events, case=case: verify_polyphony(events, case)) for case in VOICES]
        witnesses.append(('uploaded-music-poly-invalid.gb', verify_invalid))
    elif args.voices:
        witnesses = [(f'uploaded-music-voice-{voice}.gb',
                      lambda events, voice=voice: verify_voice(events, voice)) for voice in range(8)]
    elif args.directory:
        witnesses = [('uploaded-music-directory.gb', verify_directory)]
    elif args.poly_tie:
        witnesses = [(f'uploaded-music-{variant}.gb', verify_invalid)
                     for variant in ('poly-tie', 'poly-tie-rest', 'poly-tie-invalid')]
    elif args.tie:
        witnesses = [(f'uploaded-music-{variant}.gb', verify_invalid)
                     for variant in ('tie', 'tie-rest', 'tie-invalid')]
    elif args.multi:
        witnesses = [
            ('uploaded-music-multi.gb', verify_multi),
            ('uploaded-music-multi-async.gb', lambda events: verify_multi(events, asynchronous=True)),
            ('uploaded-music-multi-invalid.gb', verify_invalid),
        ]
    elif args.call_replacement:
        witnesses = [('uploaded-music-call-replaces-return.gb', verify_call_replacement),
                     ('uploaded-music-call-recursive-invalid.gb', verify_invalid)]
        witnesses.extend((f'uploaded-music-{case}.gb', verify_invalid) for case in ZERO_CALL_CASES)
    elif args.solo:
        witnesses = [(f'uploaded-music-solo-{voice}.gb',
                      lambda events, voice=voice: verify_solo(events, voice)) for voice in (2, 3)]
    else:
        witnesses = [
            ('uploaded-music-duet.gb' if mask == 12 else f'uploaded-music-duet-rest-{mask}.gb',
             lambda events, mask=mask: verify_phrase(events, mask)) for mask in NOTE_MASKS]
    # Long upload fixtures need time for the first SPC install and all notes.
    if args.repeat:
        steps = '6200000'
    elif args.resident_catalog:
        steps = '3400000'  # 16 complete 12-tick notes after the upload and startup wait.
    elif (args.directory or args.score_range or args.asset_stream or args.sample_catalog
          or args.fast_sample_stream or args.sample_overlap or args.cache_resume):
        steps = '3300000'
    else:
        steps = '2300000'
    for model in ('sgb1', 'sgb2'):
        program = firmware / f'{model}.program.rom'
        for cartridge, verify in witnesses:
            rom = args.suite / cartridge
            case = rom.stem.removeprefix('uploaded-music-')
            name = f'{model}-{case}'
            settled_echo = model == 'sgb1' and (args.echo_slide or args.poly_echo)
            if settled_echo:
                # The checks below compare absolute echo returns under full gain.
                rom = rom.with_stem(f'{rom.stem}-settled-gain')
            output = args.output / f'{name}.csv'
            full = case.startswith('asset-stream-capacity-full')
            catalog = '-sparse-' in cartridge and '-catalog' in cartridge
            instruction_limit = steps
            if RETAINED_SAMPLE_CASES.get(case) == 'large':
                instruction_limit = '11000000'
            elif '-queue-eight-full' in case:
                # The slow control waits 48 guest frames at each of eight screens.
                instruction_limit = '15500000' if case.endswith('-control') else '8500000'
            elif BRIDGED_SAMPLE_CASES.get(case, '').startswith('gaps-'):
                # The guest leaves 92 frames for relocation before its catalog.
                instruction_limit = '5750000'
            elif BRIDGED_SAMPLE_CASES.get(case, '').startswith(('bridges-', 'scratch-')):
                instruction_limit = '6600000'
            elif BRIDGED_SAMPLE_CASES.get(case, '').startswith(('append-', 'prepend-')):
                instruction_limit = '4000000'
            elif case in RETAINED_OVERLAP_CASES:
                instruction_limit = '4500000'
            elif full:
                instruction_limit = '6100000'
            elif args.pattern_leading and '-loop-' in cartridge:
                instruction_limit = '6200000'
            elif settled_echo:
                instruction_limit = '3250000'
            elif cartridge.endswith(('-settled.gb', f'-{ECHO_DISABLE_CATALOG}.gb')):
                instruction_limit = '3300000'
            ram = args.output / f'{name}.ram'
            data_capture = (case in SPLIT_SAMPLE_CATALOGS and case.endswith('-data') or
                            case == 'asset-stream-sparse-retained-bridges-32-data-after')
            command = [str(args.trace), str(program), str(firmware / 'spc700.rom'),
                       f'--sync-gb-{model}', str(rom), str(firmware / f'{model}.boot.rom'),
                       '--native-gb-input', '--input-script', str(inputs), '--ppu-dma-timing',
                       '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                       instruction_limit,
                       '--sound-event-trace-output', str(output)]
            if args.cache_resume:
                command.append('--sound-notes-only')
            retained = case in RETAINED_SAMPLE_CASES or case in BRIDGED_SAMPLE_CASES
            if (full or catalog or retained or case in RETAINED_OVERLAP_CASES or case == SAMPLE_PREFLIGHT_OVERFLOW or
                    case in FAST_SAMPLE_STREAM_CASES or case in LOW_SAMPLE_SOURCE_CASES or
                    case in (SAME_SCREEN_SAMPLE_OVERLAP, STAGED_SAMPLE_OVERLAP)):
                command.extend(('--apu-ram-output', str(ram)))
            if data_capture:
                wram = args.output / f'{name}.wram'
                command.extend(('--host-wram-output', str(wram)))
            if args.pattern_final:
                command.append('--voice-envelope-trace')
            elif '-queue-eight-full-overlap' in case:
                # The guest can request playback while the last uploads
                # are moving. Keep their port writes out of the note trace.
                command.append('--sound-notes-only')
            result = subprocess.run(command, capture_output=True, timeout=180)
            log = result.stdout + result.stderr
            (args.output / f'{name}.log').write_bytes(log)
            if result.returncode != 4 or b'SNES CPU trace reached instruction bound' not in log:
                failures.append(f'{name}: CPU did not reach the observation bound')
                continue
            # A resident effect may use a pitch byte configured before the
            # trace begins. Only the score voice's pitch is under test here.
            events = observe(output, mask_only=0xBF if args.effect_allocation else 0)
            report[name] = {'keyons': events, 'sha256': {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (rom, program)}}
            try:
                if args.call_replacement and case in ZERO_CALL_CASES:
                    report[name].update(verify_zero_call(events, output, case))
                elif args.pattern_boundary:
                    case = rom.stem.removeprefix('uploaded-music-pattern-')
                    report[name].update(verify_pattern_boundary(events, output, case))
                elif args.pattern_tail_pan:
                    report[name].update(verify_pattern_tail_pan(events, output, case))
                elif args.pattern_tail_gain:
                    report[name].update(verify_pattern_tail_gain(events, output, case))
                elif args.solo_tail_gain:
                    report[name].update(verify_solo_tail_gain(events, output, case))
                elif args.pattern_handoff:
                    report[name].update(verify_pattern_handoff(events, output, case))
                elif args.pattern_final:
                    report[name].update(verify_pattern_final(events, output, note=cartridge.endswith('-note.gb')))
                elif args.boundary_controls or args.boundary_echo_orders or args.boundary_echo_resizes:
                    case = rom.stem.removeprefix('uploaded-music-boundary-')
                    report[name].update(verify_boundary_control(events, output, case))
                elif (args.tie or args.poly_tie) and rom.stem.removeprefix('uploaded-music-') in LEADING_TIE_CASES:
                    verify_leading_tie(events, model, rom)
                elif args.tie:
                    report[name].update(verify_tie(events, output, rest=cartridge.endswith('-rest.gb')))
                elif args.poly_tie:
                    report[name].update(verify_poly_tie(events, output, rest=cartridge.endswith('-rest.gb')))
                elif args.tremolo:
                    if case in PAIRED_TREMOLO_CASES:
                        report[name].update(verify_paired_tremolo(
                            events, output, active=case == PAIRED_TREMOLO_CASES[0]))
                    else:
                        report[name].update(verify_tremolo(events, output))
                elif args.poly_tempo:
                    report[name].update(verify_poly_tempo(events, rom.stem.removeprefix('uploaded-music-')))
                elif args.tempo_order:
                    report[name].update(verify_tempo_order(events, rom.stem.removeprefix('uploaded-music-')))
                elif args.poly_gain:
                    report[name].update(verify_poly_gain(events, output, case=rom.stem.removeprefix('uploaded-music-')))
                elif args.voice_fades:
                    report[name].update(verify_voice_fades(events, output, rom.stem.removeprefix('uploaded-music-')))
                elif args.voice_boundaries:
                    report[name].update(verify_voice_boundary(output, report[name]['sha256'][rom.name],
                                                              voice_boundaries[case]))
                elif args.song_gain_order:
                    report[name].update(verify_song_gain_order(events, output, rom.stem.removeprefix('uploaded-music-')))
                elif args.voice_gain_order:
                    report[name].update(verify_voice_gain_order(events, output, rom.stem.removeprefix('uploaded-music-')))
                elif args.solo_gain:
                    report[name].update(verify_solo_gain(events, output, rom.stem.removeprefix('uploaded-music-')))
                elif args.vibrato_fade:
                    if cartridge.endswith('-paired.gb'):
                        report[name].update(verify_poly_vibrato_fade(events, output))
                    else:
                        report[name].update(verify_vibrato_fade(events, output, zero=cartridge.endswith('-zero.gb')))
                elif args.vibrato:
                    verifier = verify_poly_vibrato if 'paired' in cartridge else verify_vibrato
                    report[name].update(verifier(
                        events, output, active=not cartridge.endswith('-steady.gb')))
                elif args.pan_phase:
                    report[name].update(verify_pan_phase(
                        events, output, paired=cartridge.endswith('-paired.gb')))
                elif args.mix_slides:
                    report[name].update(verify_mix_slide(
                        events, output, case=rom.stem.removeprefix('uploaded-music-mix-slide-')))
                elif args.pan_cancel or args.pan_assign:
                    report[name].update(verify_pan_changes(events, output, rom.stem.removeprefix('uploaded-music-')))
                elif args.pattern_leading:
                    report[name].update(verify_pattern_leading(events, output, rom.stem.removeprefix('uploaded-music-')))
                elif args.pattern_carry:
                    report[name].update(verify_pattern_carry(events, output, rom.stem.removeprefix('uploaded-music-')))
                elif args.pitch_slide or args.envelope_slide:
                    if case in ENVELOPE_SLIDE_CASES:
                        result = verify_envelope_slide(events, output, case, model=model, cartridge=rom)
                    elif case in PAIRED_SLIDE_CASES:
                        result = verify_paired_slide(events, output, case)
                    else:
                        result = verify_pitch_slide(events, output, case=case.removeprefix('pitch-slide-'))
                    if result:
                        report[name].update(result)
                elif args.echo_slide or args.poly_echo:
                    case = case.rsplit('-', 1)[-1]
                    if case == 'send':
                        report[name].update(verify_echo_send(events, output))
                    elif case == 'setup':
                        report[name].update(verify_echo_setup(events, output))
                    else:
                        report[name].update(verify_echo_slide(
                            events, output, case=case, paired=args.poly_echo))
                elif args.resident_catalog:
                    report[name].update(verify_resident_catalog(events, output, case=case))
                elif args.percussion:
                    result = verify_percussion(
                        events, output, case=rom.stem.removeprefix('uploaded-music-'))
                    if result:
                        report[name].update(result)
                elif args.pitch_envelope:
                    if case in PAIRED_ENVELOPE_CASES:
                        report[name].update(verify_paired_envelope(
                            events, output, active=case == PAIRED_ENVELOPE_CASES[0]))
                    else:
                        report[name].update(verify_pitch_envelope(
                            events, output, downward=cartridge.endswith('-from.gb')))
                elif args.inherit:
                    report[name].update(verify_inherit(
                        events, output, paired=cartridge.endswith('-paired.gb')))
                elif case == SAMPLE_PREFLIGHT_OVERFLOW:
                    verify_three_note_score(events)
                    if ram.read_bytes()[0x0524]:
                        raise ValueError('published a sample map beyond the SPC capacity')
                elif case in RETAINED_OVERLAP_CASES:
                    report[name].update(verify_retained_overlap(events, output, ram, case))
                elif case in (SAME_SCREEN_SAMPLE_OVERLAP, STAGED_SAMPLE_OVERLAP):
                    report[name].update(verify_sample_overlap(events, output, ram))
                elif retained:
                    report[name].update(verify_retained_sample(events, output, ram, case))
                    if data_capture:
                        screen = rom.read_bytes()[0x8000:0x9000]
                        if wram.read_bytes()[0x12000:0x13000] != screen:
                            raise ValueError('DATA_TRN following the queued sound screen lost or changed its payload')
                elif case in LOW_SAMPLE_SOURCE_CASES:
                    report[name].update(verify_low_sample_source(events, output, ram, source=int(case[-1])))
                elif args.asset_stream and cartridge.endswith('-only.gb'):
                    verify_three_note_score(events)
                    with output.open() as stream:
                        if any(row['kind'] == 'D' and int(row['address']) == 0x24 and
                               int(row['value']) == 4 for row in csv.DictReader(stream)):
                            raise ValueError('incomplete catalog selected the uploaded sample')
                elif (args.asset_redirect or args.asset_relocation or args.asset_stream or args.sample_catalog or
                      args.fast_sample_stream) and not cartridge.endswith('-invalid.gb'):
                    second_source = {'uploaded-music-asset-pair.gb': 14,
                                     'uploaded-music-asset-packed.gb': 5}.get(cartridge)
                    capacity = '-capacity' in cartridge
                    catalog_sources = None
                    if catalog:
                        if case in SPLIT_SAMPLE_CATALOGS:
                            count, _, staged = SPLIT_SAMPLE_CATALOGS[case]
                            first_source = 0
                        else:
                            count, staged, _ = WIDE_SAMPLE_CATALOGS.get(
                                case, (30, cartridge.endswith('-staged-catalog.gb'), False))
                            first_source = 0 if case in WIDE_SAMPLE_CATALOGS else 2
                        catalog_sources = (0x24 if first_source == 0 else first_source, first_source + count - 1)
                    report[name].update(verify_asset_redirect(
                        events, output, second_source=second_source,
                        extended=cartridge == 'uploaded-music-asset-extended.gb',
                        sparse='-sparse-' in cartridge or capacity, catalog=catalog_sources))
                    if catalog:
                        if case in SPLIT_SAMPLE_CATALOGS:
                            report[name].update(verify_split_catalog_storage(ram, case))
                            if data_capture:
                                captured = wram.read_bytes()[0x12000:0x13000]
                                if captured != rom.read_bytes()[0x5000:0x6000]:
                                    raise ValueError('interleaved DATA_TRN did not copy the full screen')
                                report[name]['data_transfer_sha256'] = hashlib.sha256(captured).hexdigest()
                        else:
                            report[name].update(verify_sparse_catalog_storage(
                                ram, count=count, staged=staged, first_source=first_source))
                    if capacity or (catalog and cartridge.endswith('-echo.gb')):
                        if catalog:
                            expected = (0x87, 15)
                        else:
                            expected = (0x8F, 14) if cartridge.endswith('-echo.gb') else (0xFF, 0)
                        echo_regs = {}
                        with output.open() as stream:
                            for row in csv.DictReader(stream):
                                address = int(row['address'])
                                if row['kind'] == 'D' and address in (0x6D, 0x7D):
                                    echo_regs[address] = int(row['value'])
                        if tuple(echo_regs.get(address) for address in (0x6D, 0x7D)) != expected:
                            raise ValueError(f'wrong echo capacity settings: {echo_regs}')
                    if full or case in FAST_SAMPLE_STREAM_CASES:
                        report[name].update(verify_contiguous_sample_storage(ram, full=full))
                else:
                    verify(events)
            except ValueError as error:
                failures.append(f'{name}: {error}')
    if args.song_gain_order:
        for model in ('sgb1', 'sgb2'):
            set_first = report.get(f'{model}-song-set-fade', {})
            fade_first = report.get(f'{model}-song-fade-set', {})
            if not all('voice_gain_changes' in run for run in (set_first, fade_first)):
                continue  # The per-case checks already reported the failure.
            levels = []
            for run in (set_first, fade_first):
                third, fourth = (run['keyons'][i][0] - run['keyons'][0][0] for i in (2, 3))
                midway = third + (fourth - third) // 3
                levels.append(next((gain for time, gain in reversed(run['voice_gain_changes'][0x21])
                                    if time <= midway), 0))
            if not levels[0] > levels[1]:
                failures.append(f'{model}-song-fade-set: wrong relative fade slopes: {levels}')

    if args.pan_assign:
        for model in ('sgb1', 'sgb2'):
            for channels in ('solo', 'paired'):
                start = f'{model}-pan-assign-{channels}-'
                set_first = report.get(start + 'set-fade', {}).get('matched_clock_volumes')
                fade_first = report.get(start + 'fade-set', {}).get('matched_clock_volumes')
                if set_first and fade_first:
                    for offset, set_gain, fade_gain in zip(
                            PAN_ORDER_OFFSETS, set_first, fade_first, strict=True):
                        if set_gain[0] <= fade_gain[0]:
                            failures.append(f'{start}fade-set: wrong relative left gain at {offset} clocks '
                                            f'after key-on: {set_gain[0]} <= {fade_gain[0]}')
                            break
    if args.pitch_slide or args.envelope_slide:
        for model in ('sgb1', 'sgb2'):
            for tracks in ('solo', 'paired'):
                stem = f'{model}-pitch-envelope-slide-{tracks}-'
                reference = report.get(stem + 'absent', {}).get('envelope_pitch_writes')
                for mode in ('zero', 'active', 'immediate', 'past-note'):
                    envelope = report.get(stem + mode, {}).get('envelope_pitch_writes')
                    if reference is None or envelope is None:
                        continue  # The individual witness already reports its failure.
                    if len(reference) != len(envelope) or any(
                            abs(a[0] - b[0]) > 2048 or a[1] != b[1] for a, b in zip(reference, envelope)):
                        failures.append(f'{stem}{mode}: note slide altered the inherited pitch envelope')
    result = {'runs': report, 'failures': failures}
    if args.voice_fades:
        for model in ('sgb1', 'sgb2'):
            changed = report.get(f'{model}-voice-fade-set-during', {})
            control = report.get(f'{model}-voice-fade-independent', {})
            if not all('gain_registers_at_key_on' in run for run in (changed, control)):
                continue
            actual, baseline = (run['gain_registers_at_key_on'] for run in (changed, control))
            # Compare the live ramp too. A one-step difference in the
            # logical level can quantize to the same DSP byte at key-on.
            levels = []
            for run in (changed, control):
                first, third = (run['keyons'][index][0] for index in (0, 2))
                writes = run['voice_gain_changes'][0x21]
                levels.append([next(gain for time, gain in reversed(writes)
                                    if time <= third - first + offset)
                               for offset in (12000, 18000, 24000, 30000)])
            if not (actual[:2] == baseline[:2] and actual[2][0] <= baseline[2][0]
                    and actual[2][1] == baseline[2][1] and actual[3] == baseline[3]
                    and all(a <= b for a, b in zip(*levels)) and levels[0] != levels[1]):
                failures.append(f'{model}-voice-fade-set-during: ED did not change only the in-flight gain')
    (args.output / 'report.json').write_text(json.dumps(result, indent=2) + '\n')
    for failure in failures:
        print(failure)
    total = len(witnesses) * 2
    print(f'{total - len(failures)}/{total} cases passed')
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
