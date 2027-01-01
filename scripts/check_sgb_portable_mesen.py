#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the standalone portable SGB program and boot images in Linux Mesen 2.1.1."""

import argparse
from collections import Counter
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import (
    CALL_LOOP_PITCHES, COMPACT_REPEAT_COUNT, EXTENDED_REPEAT_COUNT,
    WIDE_COUNTED_THEN_CROSS_LOOP_CASE, WIDE_COUNTED_THEN_LOOP_CASE, WIDE_COUNTED_THEN_OFFSET_LOOP_CASE,
    WIDE_CROSS_COUNTED_CASE,
    WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_EXTENDED_CASE, WIDE_CROSS_FOUR_CASE, WIDE_CROSS_FULL_CASE,
    WIDE_CROSS_OFFSET_CASE,
    WIDE_CROSS_READ_BUDGET_CASE, WIDE_CROSS_THREE_CASE, WIDE_CROSS_TWO_CASE,
    build, compound_echo_score,
)
from check_sgb_portable_duet import VENDOR_DSP_SQUARE
from check_sgb_portable_libretro import (
    HEIGHT, RGB, WIDTH, verify_cartridge_labels, verify_masked_palette, verify_picture,
)
from check_sgb_portable_suite import verify_inventory
from probe_sgb_pan_boundary import build as pan_boundary_cartridge
from check_sgb_portable_video_rate import decode_frame, default_border_spans, verify_viewport_border
from probe_sgb_apu_takeover import fixture as takeover_cartridge, measure_ports
from probe_sgb_four_counted_repeats import HISTORY_CYCLES, PITCHES as FOUR_COMMAND_PITCHES
from probe_sgb_pan_clock import build as pan_cartridge

BOOT_LABELS = ((88, 'GO BIGGER BOY'), (104, 'READING GAME'))
ECHO_MIX_TIMER = 0xE7
ECHO_DELAY_FOUR_AFTER_FIRST_TICK = 22
CHECKPOINTS = ('startup', 'cold', 'pressed', 'released')
EIGHT_FIELD_CLOCKS = {'ntsc': 4 * (357364 + 357368), 'pal': 8 * 425568}
REPEAT_REPLAY_CASES = {'shared-countdown-four': WIDE_CROSS_FOUR_CASE,
                       'full-history': WIDE_CROSS_FULL_CASE, 'compact-history': WIDE_CROSS_COMPACT_CASE,
                       'cross-read-budget': WIDE_CROSS_READ_BUDGET_CASE,
                       'extended-history': WIDE_CROSS_EXTENDED_CASE,
                       'large-history': 'patterns-458-counted-cross-100'}
REPEAT_REPLAY_WINDOWS = {'shared-countdown-four': (64, 0), 'full-history': (168, 18 - 1),
                         'compact-history': (230, COMPACT_REPEAT_COUNT - 1),
                         'cross-read-budget': (230, 27 - 1),
                         'extended-history': (260, EXTENDED_REPEAT_COUNT - 1),
                         'large-history': (880, 100 - 1)}
MAX_REPEAT_REPLAY_WRITES = 16_384
MASK_STEPS = (
    ('initial', 'right', 'yrgb', None),
    ('freeze', 'left', 'yrgb', None),
    ('queued', 'a', 'yrgb', None),
    ('cyan-fill', 'down', 'yrgb', RGB['c']),
    ('save-frozen-fill', 'left', 'yrgb', RGB['c']),
    ('ignore-toggle', 'x', 'yrgb', RGB['c']),
    ('cancel', 'select', 'cmyr', None),
    ('toggle-after-cancel', 'x', 'wygr', None),
)
MASK_SNAPSHOT_STEP = 'save-frozen-fill'


def read_picture(path):
    head, size, maximum, pixels = path.read_bytes().split(b'\n', 3)
    if head != b'P6' or size != b'256 239' or maximum != b'255' or len(pixels) != WIDTH * 239 * 3:
        raise ValueError(f'{path.name}: expected a 256×239 RGB screenshot')
    # Mesen's script capture includes seven lines before and eight after SNES display.
    return pixels[7 * WIDTH * 3:(7 + HEIGHT) * WIDTH * 3]


def verify_viewport(output, model, *, button='a', witness='viewport'):
    results = {}
    for name in CHECKPOINTS:
        try:
            picture = read_picture(output / f'{name}.ppm')
            if name == 'startup':
                verify_cartridge_labels(picture, BOOT_LABELS)
            else:
                verify_picture(picture, model, button if name == 'pressed' else None, witness=witness)
        except (OSError, ValueError) as error:
            results[name] = str(error)
        else:
            results[name] = 'pass'
    return {'checks': results}, all(value == 'pass' for value in results.values())


def verify_mask_replay(output, model):
    checks = {}
    replay = False
    for label, _, shades, fill in MASK_STEPS:
        try:
            original = read_picture(output / f'{label}.ppm')
            verify_masked_palette(original, model, label, shades, fill)
            if replay and original != read_picture(output / f'restored-{label}.ppm'):
                raise ValueError(f'{label}: replayed SNES picture differs')
        except (OSError, ValueError) as error:
            checks[label] = str(error)
        else:
            checks[label] = 'pass'
        replay |= label == MASK_SNAPSHOT_STEP
    return {'checks': checks, 'snapshot_after': MASK_SNAPSHOT_STEP}, all(
        result == 'pass' for result in checks.values())


def verify_counters(output, model, minimum, settle=279, *, check_border=False):
    counters = []
    border = tuple(default_border_spans(model)) if check_border else ()
    try:
        for frame in range(settle + 1, settle + 181):
            picture = read_picture(output / f'frame-{frame:03d}.ppm')
            verify_viewport_border(picture, border)
            counters.append(decode_frame(picture, model=model, all_rows=True))
    except (OSError, ValueError) as error:
        return {'frame': frame, 'error': str(error), 'counters': counters}, False
    advances = Counter((after - before) % 256 for before, after in zip(counters, counters[1:]))
    updates = len(counters) - 1 - advances[0]
    return {'new_frames': updates, 'min_updates': minimum, 'settle_frames': settle,
            'default_border': check_border,
            'frame_advances': dict(advances),
            'counters': counters}, updates >= minimum


def verify_row_recovery(output, *, hidden=False):
    rows = (output / 'row-recovery.csv').read_text().splitlines()
    if not 1 <= len(rows) <= 1025 or rows.pop() != 'complete,698':
        raise ValueError('incomplete viewport recovery trace')
    writes = []
    for row in rows:
        kind, field, clock, index, head, bank = row.split(',')
        field, clock, index, bank = map(int, (field, clock, index, bank))
        head = int(head, 16)
        valid = (0 <= bank < 4 if kind == 'row' else
                 hidden and kind == 'alias' and 0 <= bank < 4 and 15 <= head >> 3 <= 17)
        if (not valid or not 650 <= field < 698 or clock < 0 or not 0 <= head <= 255
                or not 0 <= index < 18
                or writes and clock <= writes[-1]['clock']):
            raise ValueError('invalid viewport recovery record')
        writes.append({'event': kind, 'field': field, 'clock': clock, 'row': index, 'head': head, 'bank': bank})
    if hidden:
        for alias, dma in zip(writes, writes[1:]):
            expected_head = (alias['head'] + 18 - (alias['head'] >> 3)) & 3
            expected_bank = (dma['head'] - (18 - dma['row'])) & 3
            if (alias['event'] == 'alias' and dma['event'] == 'row' and 15 <= alias['row'] <= 17
                    and alias['field'] == dma['field'] and alias['row'] == dma['row']
                    and dma['head'] == alias['bank'] == expected_head and dma['bank'] == expected_bank):
                return {'hidden_row_alias': [alias, dma]}, True
        return {'hidden_row_alias': [], 'dma_row_writes': sum(row['event'] == 'row' for row in writes)}, False
    for first, last in zip(writes, writes[1:]):
        if (first['row'] == 16 and first['head'] >> 3 == 18 and last['row'] == 17
                and last['field'] == first['field'] and last['head'] == first['head'] & 3
                and (first['bank'], last['bank']) == ((last['head'] - 2) & 3, (last['head'] - 1) & 3)):
            return {'row_recovery': [first, last]}, True
    return {'row_recovery': [], 'dma_row_writes': len(writes)}, False


def verify_replay(output, model, *, button='a', witness='viewport'):
    evidence, passed = verify_viewport(output, model, button=button, witness=witness)
    checks = {}
    for label, keys in (('pressed', button), ('released', None)):
        try:
            replay = read_picture(output / f'replay-{label}.ppm')
            verify_picture(replay, model, keys, witness=witness)
            if replay != read_picture(output / f'{label}.ppm'):
                raise ValueError(f'{label}: replayed SNES picture differs')
        except (OSError, ValueError) as error:
            checks[label] = str(error)
        else:
            checks[label] = 'pass'
    evidence['replay'] = checks
    return evidence, passed and all(value == 'pass' for value in checks.values())


def verify_reset(output, model):
    evidence, passed = verify_viewport(output, model)
    reset_dir = output / 'reset'
    after, reset_passed = verify_viewport(reset_dir, model)
    evidence['reset'] = after['checks']
    try:
        saw_reset = (output / 'reset-event.txt').read_text() == 'SNES\n'
    except OSError:
        saw_reset = False
    evidence['snes_reset_event'] = saw_reset
    return evidence, passed and reset_passed and saw_reset


def verify_sound_replay(output, model):
    evidence, passed = verify_replay(output, model, button='left', witness='audio')
    traces = {}
    try:
        for label in ('original', 'restored'):
            traces[label] = [tuple(int(field) for field in row.split(','))
                             for row in (output / f'sound-{label}.csv').read_text().splitlines()]
    except (OSError, ValueError):
        return evidence, False
    expected_order = [(address, value) for _, address, value in traces['original'] if address in (0x4C, 0x5C)]
    key_on = next((index for index, (address, value) in enumerate(expected_order)
                   if address == 0x4C and value & 0x20), None)
    key_off = next((index for index, (address, value) in enumerate(expected_order)
                    if address == 0x5C and value & 0x20 and key_on is not None and index > key_on), None)
    evidence['sound_replay'] = {'register_writes': len(traces['original']),
                                'retrigger_then_stop': key_off is not None,
                                'identical_timed_writes': traces['original'] == traces['restored']}
    return evidence, passed and key_off is not None and traces['original'] == traces['restored']


def verify_pan_replay(output, *, boundary=False, moving_solo=False, mixed=False):
    traces = []
    for label in ('original', 'restored'):
        lines = (output / f'pan-{label}.csv').read_text().splitlines()
        if not 3 <= len(lines) <= 256:
            raise ValueError(f'{label}: invalid pan replay write count')
        recorded = tuple(map(int, lines[0].split(',')))
        if len(recorded) != (4 if mixed else 2) or not 0 <= recorded[0] < recorded[1] < 128:
            raise ValueError(f'{label}: snapshot missed the reassigned gain')
        saved, onset = recorded[:2], recorded[2:]
        writes = []
        for line in lines[1:]:
            time, register, value, left = map(int, line.split(','))
            if time < 0 or writes and time < writes[-1][0]:
                raise ValueError(f'{label}: pan writes out of order')
            writes.append((time, register, value, left))
        traces.append((saved, onset, writes))
    saved, onset, writes = traces[0]
    next_note = next((index for index, (_, register, value, _) in enumerate(writes)
                      if register == 0x4C and value & 4), None)
    if next_note is None:
        raise ValueError('pan replay did not reach the next note')
    if boundary:
        keyons = [index for index, (_, register, value, _) in enumerate(writes)
                  if register == 0x4C and value & 4]
        if len(keyons) != 2:
            raise ValueError('pan replay did not reach both returning notes')
        # A returning note may have a different gain from the still-moving
        # voice at save time. Future writes must hold its reached position.
        returns = []
        for index in keyons:
            gain = next(((left, right) for _, register, right, left in reversed(writes[:index])
                         if register == 0x21), None)
            if gain is None:
                raise ValueError('returning note did not publish its gain')
            returns.append(gain)
        first, second = keyons
        reachable = 16 <= returns[0][0] < returns[0][1] < 128
        stable = returns[0] == returns[1] and all(
            (left, right) == returns[0] for _, register, right, left in writes[first + 1:second]
            if register == 0x21)
        identical = traces[0] == traces[1]
        return {'pan_replay': {'clock_domain': 'SNES master clocks', 'gain_at_save': saved,
                               'returning_gains': returns, 'writes': len(writes),
                               'identical_timed_writes': identical}}, reachable and stable and identical
    gain = saved
    transitions = []
    for time, register, right, left in writes[:next_note]:
        if register == 0x21 and (left, right) != gain:
            gain = (left, right)
            transitions.append((time, left, right))
    identical = traces[0] == traces[1]
    if mixed:
        # A fade shifts the balance while tremolo changes gain in both
        # directions. Both effects must survive the restored checkpoint.
        gains = [sum(saved), *(left + right for _, left, right in transitions)]
        # Check the measured onset at KON. The required SNES instruction
        # boundary can follow mixer writes while the two CPUs catch up.
        complete = (onset == (1, 37)
                    and len(transitions) >= 24 and gain == (63, 16)
                    and any(a > b for a, b in zip(gains, gains[1:]))
                    and any(a < b for a, b in zip(gains, gains[1:])))
        return {'pan_replay': {'clock_domain': 'SNES master clocks', 'gain_at_save': saved,
                               'gain_at_key_on': onset,
                               'final_gain': gain, 'gain_changes': len(transitions),
                               'writes': len(writes), 'identical_timed_writes': identical}}, complete and identical
    if moving_solo:
        # A batch can advance the first step before its KON write.
        # The checkpoint must still be early in the pan and reach its endpoint.
        complete = (2 <= saved[0] <= 12 and 60 <= saved[1] <= 68 and gain == (63, 16)
                    and len(transitions) >= 24 and transitions[0][0] > 0)
        return {'pan_replay': {'clock_domain': 'SNES master clocks', 'gain_at_save': saved,
                               'first_gain_change': transitions[0] if transitions else None,
                               'final_gain': gain, 'gain_changes': len(transitions), 'writes': len(writes),
                               'identical_timed_writes': identical}}, complete and identical
    complete = (len(transitions) == 1 and transitions[0][0] > 0
                and saved[0] < gain[0] == gain[1] < saved[1])
    return {'pan_replay': {'clock_domain': 'SNES master clocks', 'gain_at_save': saved,
                           'transitions': transitions, 'writes': len(writes),
                           'identical_timed_writes': identical}}, complete and identical


def verify_echo_replay(output, phase):
    traces = []
    for label in ('original', 'restored'):
        rows = (output / f'echo-{label}.csv').read_text().splitlines()
        if not 1 <= len(rows) <= 256:
            raise ValueError(f'{label}: echo replay has an invalid number of DSP writes')
        writes = []
        for row in rows:
            cycle, register, value = map(int, row.split(','))
            if (cycle < 0 or (writes and cycle < writes[-1][0])
                    or (not 0 <= register <= 0x7F and register != ECHO_MIX_TIMER)
                    or not 0 <= value <= 0xFF):
                raise ValueError(f'{label}: invalid echo replay write {row}')
            writes.append((cycle, register, value))
        traces.append(writes)
    writes = traces[0]
    mixer = ((0x4D, 4), (0x0D, 0x40), (0x3C, 0x28), (0x2C, 0x30))
    # Mesen's SNES master clock can group multiple SPC writes at one
    # timestamp. Use trace order within the group.
    expected = ((ECHO_MIX_TIMER, ECHO_DELAY_FOUR_AFTER_FIRST_TICK), *mixer) if phase == 'guard' else mixer
    observed = tuple((reg, val) for _, reg, val in writes)
    # This capture can also include the score's terminal return clear.
    # When present, it must follow the restored mixer in register order.
    terminal_clear = ((0x2C, 0), (0x3C, 0))
    passed = observed in (expected, expected + terminal_clear) and traces[0] == traces[1]
    return {'echo_replay': {'checkpoint': phase, 'clock_domain': 'SNES master clocks',
                            'writes': writes, 'identical_timed_writes': traces[0] == traces[1],
                            'order_verified': passed}}, passed


def verify_promotion_replay(output, *, cache_suffix=False, expected_statuses=(1, 1, 0)):
    original, restored = (
        [tuple(map(int, row.split(','))) for row in (output / f'promotion-{label}.csv').read_text().splitlines()]
        for label in ('original', 'restored')
    )
    if not original or original[0][:2] != (0, 0x4F3F) or not 0 < original[0][2] < 255:
        raise ValueError('missing partial page-copy checkpoint')
    ports = [value for _, address, value in original[1:] if address == 0xF6]
    registers = {}
    notes = []
    for _, address, value in original[1:]:
        if address in (0x22, 0x23, 0x24):
            registers[address] = value
        if address == 0x4C and value & 4:
            notes.append((registers[0x22] | registers[0x23] << 8, registers[0x24]))
    identical = original == restored
    if cache_suffix:
        passed = identical and original[0][2] == 2 and ports == [0] and notes == [
            (pitch, VENDOR_DSP_SQUARE) for pitch in (1068, 1132, 1200)] * 2
    else:
        passed = identical and ports == list(expected_statuses) and notes == [(1602, 4), (1698, 5), (1800, 5)]
    return {'promotion_replay': {'page_cursor': original[0][2], 'writes': len(original) - 1,
                                 'remaining_statuses': ports, 'voice_2_notes': notes,
                                 'identical_timed_writes': identical}}, passed


def read_score_replay(output):
    traces = []
    for label in ('original', 'restored'):
        rows = (output / f'counted-loop-{label}.csv').read_text().splitlines()
        if not 1 <= len(rows) <= MAX_REPEAT_REPLAY_WRITES:
            raise ValueError(f'{label}: invalid counted-loop replay write count')
        writes = []
        for row in rows:
            cycle, register, value = map(int, row.split(','))
            if cycle < 0 or writes and cycle < writes[-1][0] or not 0 <= register <= 0x7F or not 0 <= value <= 0xFF:
                raise ValueError(f'{label}: invalid counted-loop replay write {row}')
            writes.append((cycle, register, value))
        traces.append(writes)
    return traces


def verify_pitch_slide_replay(output, *, after_tie=False, overlap=False):
    remaining = int((output / 'counted-loop-phase.txt').read_text())
    if remaining != 6:
        raise ValueError(f'queued slide duration at save was {remaining}')
    original, restored = read_score_replay(output)
    trajectory = []
    low = None
    for _, register, value in original:
        if register == 0x22:
            low = value
        if register == 0x23 and low is not None:
            trajectory.append(low | value << 8)
    if overlap:
        peak = next((index for index, value in enumerate(trajectory) if value == 1348), len(trajectory))
        ordered = 0 < peak < len(trajectory) and 1700 in trajectory[peak + 1:]
    elif after_tie:
        # The checkpoint is already in the slide delay. Inspect the
        # ensuing descent before the next trigger reaches its envelope.
        pitch_window = next((index for index, value in enumerate(trajectory) if abs(value - 1604) <= 5),
                            len(trajectory))
        ordered = (2 <= pitch_window < len(trajectory) and 1604 < trajectory[0] < 1900
                   and all(a >= b for a, b in zip(trajectory[:pitch_window],
                                                  trajectory[1:pitch_window + 1])))
    else:
        peak = next((index for index, value in enumerate(trajectory) if abs(value - 2140) <= 5),
                    len(trajectory))
        ordered = peak < len(trajectory) and any(abs(value - 1604) <= 5 for value in trajectory[peak + 1:])
    identical = original == restored
    return {'pitch_slide_replay': {'queued_duration_at_save': remaining, 'writes': len(original),
                                   'trajectory': trajectory, 'ordered': ordered,
                                   'identical_timed_writes': identical}}, ordered and identical


def verify_counted_loop_replay(output, *, loop='suffix'):
    remaining = int((output / 'counted-loop-phase.txt').read_text())
    call_loop = loop == 'call-budget'
    history_cycle = HISTORY_CYCLES.get(REPEAT_REPLAY_CASES.get(loop))
    oldest_target = history_cycle is not None
    before_lookup = oldest_target and loop != 'shared-countdown-four'
    expected_counts = (0, 3) if before_lookup else (3,) if oldest_target else (1, 2)
    if call_loop:
        expected_counts = (63,)
    if remaining not in expected_counts:
        raise ValueError(f'wrong saved repeat phase: {remaining}')
    original, restored = read_score_replay(output)
    identical = original == restored
    pitches = []
    regs = {}
    saved_pitch = output / 'counted-loop-pitch.txt'
    if saved_pitch.exists():
        low, high = map(int, saved_pitch.read_text().split(','))
        if not 0 <= low <= 0xFF or not 0 <= high <= 0xFF:
            raise ValueError('invalid voice 2 pitch at checkpoint')
        regs.update({0x22: low, 0x23: high})
    for _, register, value in original:
        if register in (0x22, 0x23):
            regs[register] = value
        if register == 0x4C and value & 4:
            if value != 4 or len(regs) != 2:
                raise ValueError('missing voice 2 pitch or an unexpected voice retrigger')
            pitches.append(regs[0x22] | regs[0x23] << 8)
    if call_loop:
        # A SNES instruction checkpoint can land just after the new call
        # iteration begins. Require two complete passes after the saved tail.
        cycle = CALL_LOOP_PITCHES
        complete_transition = any(
            len(pitches) + start >= 3 * len(cycle) and all(
                abs(pitch - cycle[(start + index) % len(cycle)]) <= 5
                for index, pitch in enumerate(pitches))
            for start in range(2, 5))
        return {'counted_loop_replay': {'repeat_count_at_save': remaining, 'writes': len(original),
                                        'voice_2_pitches': pitches, 'complete_transition': complete_transition,
                                        'identical_timed_writes': identical}}, complete_transition and identical
    terminal = next((index for index, pitch in enumerate(pitches) if abs(pitch - 1908) <= 5), len(pitches))
    # Mesen can run several SPC writes before the SNES snapshot callback.
    # Require the tail of the saved repeat and at least two terminal passes.
    counted_tail = [1348, 1800] * remaining
    # The first pair follows the saved repeat in both cases. On the cross-
    # segment path each subsequent pair follows a fresh finite repeat.
    terminal_cycle = [1908, 2020]
    if loop == 'cross-segment':
        terminal_cycle += [1348, 1800] * 3
    elif loop == 'cross-segment-offset':
        terminal_cycle += [1800, 1348, 1800, 1348, 1800]
    elif loop == 'shared-countdown':
        terminal_cycle += [1348, 1800]
    elif loop == 'shared-countdown-two':
        terminal_cycle += [1348, 1800] * 2
    elif loop == 'shared-countdown-offset':
        terminal_cycle += [1800, 1348, 1800]
    elif loop == 'shared-countdown-three':
        terminal_cycle = [1908, 2020] * 2 + [2140, 2268, 1800, 1348, 1800, 1348, 1800]
    expected = counted_tail[-terminal:] + [
        terminal_cycle[i % len(terminal_cycle)] for i in range(len(pitches) - terminal)
    ]
    complete_transition = (2 * remaining - 1 <= terminal <= 2 * remaining
                           and len(pitches) - terminal >= len(terminal_cycle) + 2
                           and all(abs(x - y) <= 5 for x, y in zip(expected, pitches)))
    if oldest_target:
        # The last command jumps to the second note of the oldest repeat.
        # A restore armed at the next SNES field can land in the first
        # two repeat intervals. Check the subsequent crossings as well.
        cycle = [FOUR_COMMAND_PITCHES[note] for note in history_cycle]
        starts = range(-2, 6) if before_lookup else (-1, 0)
        complete_transition = len(pitches) >= 2 * len(cycle) and any(
            all(abs(pitch - cycle[(start + index) % len(cycle)]) <= 5
                for index, pitch in enumerate(pitches))
            for start in starts)
    return {'counted_loop_replay': {'repeat_count_at_save': remaining, 'writes': len(original),
                                    'voice_2_pitches': pitches,
                                    'complete_transition': complete_transition,
                                    'identical_timed_writes': identical}}, complete_transition and identical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mesen', type=Path, help='Linux single-file Mesen executable')
    parser.add_argument('suite', type=Path, help='NTSC or PAL build_sgb_portable.py suite')
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path, help='fresh directory for captures and the report')
    witness = parser.add_mutually_exclusive_group()
    witness.add_argument('--all-rows', action='store_true', help='measure 180 complete counter frames')
    witness.add_argument('--row-recovery', action='store_true',
                         help='observe the NTSC SGB1 row 18 to zero viewport recovery')
    witness.add_argument('--hidden-row-alias', action='store_true',
                         help='observe NTSC SGB1 retained-row DMA when row 18 was not seen')
    witness.add_argument('--replay', action='store_true', help='restore the cold viewport before replaying input')
    witness.add_argument('--mask-replay', action='store_true',
                         help='restore a frozen color-zero fill and replay mask cancel')
    witness.add_argument('--reset', action='store_true', help='repeat cold viewport and input after a console reset')
    witness.add_argument('--sound-replay', action='store_true', help='restore a live effect and replay its DSP writes')
    witness.add_argument('--pitch-slide-replay', nargs='?', const='queued', choices=('queued', 'after-tie', 'overlap'),
                         help='restore a queued slide, an early-tie handoff or overlapping slides')
    witness.add_argument('--pan-replay', action='store_true',
                         help='restore a zero-slope pan fade after an E1 assignment')
    witness.add_argument('--pan-boundary-replay', action='store_true',
                         help='restore a running fade before its pattern ends')
    witness.add_argument('--solo-pan-replay', action='store_true',
                         help='restore a moving solo pan fade after the owning key-on')
    witness.add_argument('--mixed-pan-replay', action='store_true',
                         help='restore a paired note with active pan and tremolo')
    witness.add_argument('--echo-replay', choices=('guard', 'mixer'),
                         help='restore the old-buffer guard or the new-buffer mixer wait')
    witness.add_argument('--promotion-replay', action='store_true',
                         help='restore between a page-copy yield and the next sound upload')
    parser.add_argument('--promotion-yields', type=int, choices=(1, 2), default=2,
                        help='exact number of further yields before promotion completes')
    witness.add_argument('--cache-suffix-replay', action='store_true',
                         help='restore during a retained cache copy after a large sample preload')
    witness.add_argument('--counted-loop-replay', nargs='?', const='suffix',
                         choices=('suffix', 'cross-segment', 'cross-segment-offset', 'shared-countdown',
                                  'shared-countdown-two', 'shared-countdown-offset', 'shared-countdown-three',
                                  'shared-countdown-four', 'full-history', 'compact-history', 'cross-read-budget',
                                  'extended-history', 'large-history', 'call-budget'),
                         help='restore inside a finite repeat and verify the following loop')
    witness.add_argument('--apu-takeover', action='store_true', help='check two cartridge-owned SPC uploads')
    parser.add_argument('--open-ipl', action='store_true',
                        help='load the open SPC700 IPL and its reset vector before execution')
    parser.add_argument('--zero-ram', action='store_true',
                        help='request zero-filled SNES and Game Boy RAM at power-on')
    parser.add_argument('--keep-captures', action='store_true',
                        help='retain the sampled images when measuring all rows')
    parser.add_argument('--check-border', action='store_true',
                        help='check the replacement default border on every all-row sample')
    parser.add_argument('--min-updates', type=int, default=80,
                        help='minimum distinct updates with --all-rows')
    parser.add_argument('--settle-frames', type=int,
                        help='fields before the 180 all-row samples (default: 279)')
    parser.add_argument('--timeout', type=int, default=120,
                        help='Mesen runner wall-clock limit in seconds (default: 120)')
    args = parser.parse_args()
    if args.promotion_yields != 2 and not args.promotion_replay:
        parser.error('--promotion-yields requires --promotion-replay')
    if not 1 <= args.min_updates <= 179:
        parser.error('--min-updates must be between 1 and 179')
    if args.settle_frames is not None and (not args.all_rows or not 1 <= args.settle_frames <= 3000):
        parser.error('--settle-frames must be between 1 and 3000 and requires --all-rows')
    if args.check_border and not args.all_rows:
        parser.error('--check-border requires --all-rows')
    settle = args.settle_frames if args.settle_frames is not None else 279
    if not 1 <= args.timeout <= 600:
        parser.error('--timeout must be between 1 and 600 seconds')
    mesen, suite, output = (path.resolve() for path in (args.mesen, args.suite, args.output))
    verify_inventory(suite)
    region = json.loads((suite / 'manifest.json').read_text()).get('region', 'ntsc')
    row_recovery = args.row_recovery or args.hidden_row_alias
    if row_recovery and (region != 'ntsc' or args.model != 'sgb1' or not args.open_ipl):
        parser.error('row recovery checks require NTSC SGB1 with --open-ipl')

    model = int(args.model[-1])
    program = suite / f'{args.model}.program.rom'
    boot = suite / f'{args.model}.boot.rom'
    ipl = suite / 'spc700.rom'
    if args.open_ipl:
        image = ipl.read_bytes()
        if len(image) != 64 or image[-2:] != b'\xc0\xff':
            parser.error('expected a 64-byte SPC700 IPL with reset vector $FFC0')
    counted_loop_case = {'suffix': WIDE_COUNTED_THEN_LOOP_CASE,
                         'cross-segment': WIDE_COUNTED_THEN_CROSS_LOOP_CASE,
                         'cross-segment-offset': WIDE_COUNTED_THEN_OFFSET_LOOP_CASE,
                         'shared-countdown': WIDE_CROSS_COUNTED_CASE,
                         'shared-countdown-two': WIDE_CROSS_TWO_CASE,
                         'shared-countdown-three': WIDE_CROSS_THREE_CASE,
                         'call-budget': 'notes-call-loop',
                         **REPEAT_REPLAY_CASES,
                         'shared-countdown-offset': WIDE_CROSS_OFFSET_CASE}.get(args.counted_loop_replay)
    tie_slide = args.pitch_slide_replay == 'after-tie'
    overlap_slide = args.pitch_slide_replay == 'overlap'
    pitch_card = 'tie' if tie_slide else 'active'
    pitch_fixture = ('uploaded-music-slide-context-paired-overlap-slide-tie.gb' if overlap_slide
                     else f'uploaded-music-pitch-envelope-slide-paired-{pitch_card}.gb')
    cart = suite / ('video-rate-all-rows.gb' if args.all_rows or row_recovery else
                    'audio-commands.gb' if args.sound_replay else
                    pitch_fixture if args.pitch_slide_replay else
                    f'uploaded-music-{counted_loop_case}.gb' if args.counted_loop_replay else
                    'masked-palettes.gb' if args.mask_replay else 'viewport.gb')
    output.mkdir(parents=True, exist_ok=False)
    if args.reset:
        (output / 'reset').mkdir()
    script = Path(__file__).with_suffix('.lua').resolve()
    witness_mode = ('all-rows' if args.all_rows else 'hidden-row-alias' if args.hidden_row_alias else
                    'row-recovery' if args.row_recovery else
                    'mask-replay' if args.mask_replay else
                    'replay' if args.replay else
                    'reset' if args.reset else 'sound-replay' if args.sound_replay else
                    'pitch-slide-replay' if args.pitch_slide_replay else
                    'pan-replay' if args.pan_replay else
                    'pan-boundary-replay' if args.pan_boundary_replay else
                    'solo-pan-replay' if args.solo_pan_replay else
                    'mixed-pan-replay' if args.mixed_pan_replay else
                    'echo-replay' if args.echo_replay else
                    'promotion-replay' if args.promotion_replay else
                    'cache-suffix-replay' if args.cache_suffix_replay else
                    'counted-loop-replay' if args.counted_loop_replay else
                    'apu-takeover' if args.apu_takeover else 'viewport')
    env = dict(os.environ, GBB_MESEN_WITNESS=witness_mode)
    env.pop('GBB_MESEN_REPEAT_FIELDS', None)
    env.pop('GBB_MESEN_REPEAT_HISTORY_ENTRIES', None)
    env.pop('GBB_MESEN_CALL_BUDGET', None)
    env.pop('GBB_MESEN_TIE_SLIDE', None)
    if tie_slide:
        env['GBB_MESEN_TIE_SLIDE'] = '1'
    if args.counted_loop_replay in REPEAT_REPLAY_CASES:
        fields, history_entries = REPEAT_REPLAY_WINDOWS[args.counted_loop_replay]
        env['GBB_MESEN_REPEAT_FIELDS'] = str(fields)
        if history_entries:
            env['GBB_MESEN_REPEAT_HISTORY_ENTRIES'] = str(history_entries)
    if args.counted_loop_replay == 'call-budget':
        env['GBB_MESEN_CALL_BUDGET'] = '1'
    if args.mask_replay:
        env['GBB_MESEN_MASK_STEPS'] = ','.join(f'{label}:{button}' for label, button, _, _ in MASK_STEPS)
        env['GBB_MESEN_MASK_SNAPSHOT'] = MASK_SNAPSHOT_STEP
    if args.all_rows:
        env['GBB_MESEN_SETTLE_FIELDS'] = str(settle)
    if args.echo_replay:
        env['GBB_MESEN_ECHO_PHASE'] = args.echo_replay
    if args.open_ipl:
        env['GBB_MESEN_OPEN_IPL'] = str(ipl)
    else:
        env.pop('GBB_MESEN_OPEN_IPL', None)
    env.setdefault('SDL_AUDIODRIVER', 'dummy')
    pan_replay = args.pan_replay or args.pan_boundary_replay or args.solo_pan_replay or args.mixed_pan_replay
    capture_directory = (TemporaryDirectory(prefix='gbb-sgb-mesen-frames-', dir=output)
                         if (args.all_rows or args.apu_takeover or row_recovery or args.echo_replay
                             or args.promotion_replay or args.cache_suffix_replay or args.mask_replay
                             or args.counted_loop_replay or args.pitch_slide_replay or pan_replay)
                         and not args.keep_captures else nullcontext(output))
    cartridge_hash = None
    with capture_directory as captures, TemporaryDirectory(prefix='gbb-sgb-mesen-') as name:
        env['GBB_MESEN_CAPTURE'] = str(captures)
        portable = Path(name)
        firmware = portable / 'Firmware'
        firmware.mkdir()
        # An executable-local settings file selects the portable home directory.
        (portable / 'settings.json').write_text('{}\n')
        app = portable / 'Mesen'
        shutil.copy2(mesen, app)
        if args.apu_takeover:
            cart = portable / 'takeover.gb'
            image_data = takeover_cartridge()
            cart.write_bytes(image_data)
            cartridge_hash = hashlib.sha256(image_data).hexdigest()
        elif args.echo_replay:
            cart = portable / 'echo-resize.gb'
            image_data = compound_echo_score('resize-send', old_delay=3, new_delay=4)
            cart.write_bytes(image_data)
            cartridge_hash = hashlib.sha256(image_data).hexdigest()
        elif args.promotion_replay:
            cart = portable / 'asset-stream-capacity-rapid.gb'
            image_data = build('asset-stream-capacity-rapid')
            cart.write_bytes(image_data)
            cartridge_hash = hashlib.sha256(image_data).hexdigest()
        elif args.cache_suffix_replay:
            cart = portable / 'echo-preload-fallback-40.gb'
            image_data = compound_echo_score('resize-send', new_delay=4, replay_after=40, preload_size=0x7900)
            cart.write_bytes(image_data)
            cartridge_hash = hashlib.sha256(image_data).hexdigest()
        elif pan_replay:
            cart = portable / 'pan-score.gb'
            if args.pan_boundary_replay:
                image_data = pan_boundary_cartridge(True, True, 'hold')
            elif args.solo_pan_replay:
                image_data = pan_cartridge(96, False, 24, origin=2, target=14)
            elif args.mixed_pan_replay:
                image_data = pan_cartridge(96, True, 24, origin=2, target=14, tremolo_delay=0)
            else:
                image_data = pan_cartridge(96, True, 24, origin=10, target=10, assign_after=4)
            cart.write_bytes(image_data)
            cartridge_hash = hashlib.sha256(image_data).hexdigest()
        shutil.copyfile(program, firmware / f'SGB{model}.sfc')
        shutil.copyfile(boot, firmware / ('sgb_boot.bin' if model == 1 else 'sgb2_boot.bin'))
        command = [str(app), '--testRunner', f'--timeout={args.timeout}', f'--snes.region={region.capitalize()}',
                   '--gameBoy.model=SuperGameboy',
                   f'--gameBoy.useSgb2={str(model == 2).lower()}', '--snes.port1.type=SnesController',
                   '--debug.scriptWindow.allowIoOsAccess=true']
        if args.all_rows:
            command.append('--snes.disableFrameSkipping=true')
        if args.zero_ram:
            command.extend(('--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros'))
        command.extend((str(cart), str(script)))
        with (output / 'mesen.log').open('wb') as log:
            result = subprocess.run(command, cwd=portable, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=args.timeout + 15, check=False)
        if args.all_rows:
            evidence, passed = verify_counters(Path(captures), model, args.min_updates, settle,
                                               check_border=args.check_border)
        elif row_recovery:
            try:
                evidence, passed = verify_row_recovery(Path(captures), hidden=args.hidden_row_alias)
            except (OSError, ValueError) as error:
                evidence, passed = {'row_recovery_error': str(error)}, False
        elif args.replay:
            evidence, passed = verify_replay(Path(captures), model)
        elif args.mask_replay:
            evidence, passed = verify_mask_replay(Path(captures), model)
        elif args.reset:
            evidence, passed = verify_reset(Path(captures), model)
        elif args.sound_replay:
            evidence, passed = verify_sound_replay(Path(captures), model)
        elif pan_replay:
            try:
                evidence, passed = verify_pan_replay(Path(captures), boundary=args.pan_boundary_replay,
                                                     moving_solo=args.solo_pan_replay, mixed=args.mixed_pan_replay)
            except (OSError, ValueError) as error:
                evidence, passed = {'pan_replay_error': str(error)}, False
        elif args.echo_replay:
            try:
                evidence, passed = verify_echo_replay(Path(captures), args.echo_replay)
            except (OSError, ValueError) as error:
                evidence, passed = {'echo_replay_error': str(error)}, False
        elif args.promotion_replay or args.cache_suffix_replay:
            try:
                expected_statuses = (1,) * args.promotion_yields + (0,)
                evidence, passed = verify_promotion_replay(
                    Path(captures), cache_suffix=args.cache_suffix_replay, expected_statuses=expected_statuses)
            except (OSError, ValueError, KeyError) as error:
                evidence, passed = {'promotion_replay_error': str(error)}, False
        elif args.pitch_slide_replay:
            try:
                evidence, passed = verify_pitch_slide_replay(Path(captures), after_tie=tie_slide, overlap=overlap_slide)
            except (OSError, ValueError) as error:
                evidence, passed = {'pitch_slide_replay_error': str(error)}, False
        elif args.counted_loop_replay:
            try:
                evidence, passed = verify_counted_loop_replay(Path(captures), loop=args.counted_loop_replay)
            except (OSError, ValueError) as error:
                evidence, passed = {'counted_loop_replay_error': str(error)}, False
        elif args.apu_takeover:
            try:
                lines = (Path(captures) / 'apu-ports.csv').read_text().splitlines()
                if not 1 <= len(lines) <= 512:
                    raise ValueError('invalid APU port marker count')
                events = (tuple(map(int, line.split(','))) for line in lines)
                ports, passed = measure_ports(events, ipl_pair_limit=336)
                evidence = {'apu_takeover': {'clock_domain': 'SNES master clocks', 'writes': ports}}
            except (OSError, ValueError) as error:
                evidence, passed = {'apu_takeover': {'error': str(error)}}, False
        else:
            evidence, passed = verify_viewport(Path(captures), model)
        clock_path = Path(captures) / 'frame-clocks.txt'
        field_clocks = int(clock_path.read_text()) if clock_path.is_file() else None
        # A Lua end-of-frame callback can land a few master clocks apart
        # relative to the PPU edge. The two regions differ by over 500,000.
        passed = (passed and field_clocks is not None
                  and abs(field_clocks - EIGHT_FIELD_CLOCKS[region]) <= 64)
        if args.open_ipl:
            proof = Path(captures) / 'ipl-execution.txt'
            operations = proof.read_text().splitlines() if proof.is_file() else []
            expected = [f'{pc:04X} {image[pc - 0xFFC0]:02X}' for pc in (0xFFC0, 0xFFC2, 0xFFC4)]
            evidence['ipl_execution'] = operations
            passed = passed and operations == expected
    images = (mesen, program, boot, script) + ((ipl,) if args.open_ipl else ())
    hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in images}
    hashes[cart.name] = cartridge_hash if cartridge_hash is not None else hashlib.sha256(cart.read_bytes()).hexdigest()
    report = {'model': args.model, 'region': region, 'zero_ram_requested': args.zero_ram,
              'master_clocks_over_eight_fields': field_clocks,
              'timeout_seconds': args.timeout, 'exit': result.returncode, **evidence,
              'sha256': hashes}
    if args.all_rows:
        report['frame_skipping_disabled'] = True
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    if result.returncode or not passed:
        raise SystemExit(f'{args.model}: witness failed, see {output / "report.json"}')
    if args.all_rows:
        print(f'{args.model}: {evidence["new_frames"]}/179 complete display updates')
    elif args.hidden_row_alias:
        print(f'{args.model}: retained viewport row transferred after an unobserved row-18 status')
    elif args.row_recovery:
        print(f'{args.model}: both retained viewport rows transferred across the VBlank alias')
    elif args.replay:
        print(f'{args.model}: identical viewport and input after state restore')
    elif args.mask_replay:
        print(f'{args.model}: identical frozen fill, cancel and palette toggle after state restore')
    elif args.reset:
        print(f'{args.model}: all viewport checkpoints passed before and after reset')
    elif args.sound_replay:
        print(f'{args.model}: identical viewport and timed DSP writes after state restore')
    elif args.pitch_slide_replay:
        print(f'{args.model}: identical timed pitch-slide DSP writes after restore')
    elif pan_replay:
        print(f'{args.model}: identical timed gain writes after restoring the pan fade')
    elif args.echo_replay:
        print(f'{args.model}: identical DSP writes after restoring the echo {args.echo_replay} wait')
    elif args.promotion_replay or args.cache_suffix_replay:
        print(f'{args.model}: identical promotion status and DSP writes after restoring the copier')
    elif args.counted_loop_replay:
        print(f'{args.model}: identical timed DSP writes after restoring the counted repeat')
    elif args.apu_takeover:
        print(f'{args.model}: both uploaded SPC programs and the intervening IPL ran')
    else:
        print(f'{args.model}: all viewport checkpoints passed')


if __name__ == '__main__':
    main()
