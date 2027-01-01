#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare long authored SGB scores without storing licensed images or raw traces."""

import argparse
from bisect import bisect_right
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import (
    CALL_LOOP_PITCHES, COMPACT_REPEAT_PRELUDE, EMPTY_CHANNEL_CASES, FAST_LONG_SCORE_CASES, LONG_SCORE_CALL_BODY_NOTES,
    LONG_SCORE_CASES, LONG_SCORE_REJECTIONS, LONG_SCORE_TIES,
    MAX_COUNT_SCORE_CASES, PHRASE_EMPTY_STOP_CASES, PHRASE_LOOP_CASES, REPEAT_WIDTH_CASES,
    WIDE_COUNTED_CASES, WIDE_PHRASE_LOOP_CASES,
    WIDE_COUNTED_THEN_CROSS_LOOP_CASE, WIDE_COUNTED_THEN_LOOP_CASE, WIDE_COUNTED_THEN_OFFSET_LOOP_CASE,
    WIDE_SEQUENTIAL_COUNTED_CASE,
    WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_COUNTED_CASE, WIDE_CROSS_EXTENDED_CASE, WIDE_CROSS_FULL_PLANE_CASE,
    WIDE_CROSS_LARGE_COUNTS, WIDE_CROSS_LARGE_INVALID_CASE, WIDE_CROSS_OFFSET_CASE, WIDE_CROSS_VERBOSE_CASE,
    WIDE_CROSS_LIMIT_CASE, WIDE_CROSS_SHORT_COUNTS, WIDE_CROSS_SHORT_INVALID_CASE, WIDE_CROSS_SHORT_PRELUDE,
    cross_four_counted_score,
    WIDE_CROSS_THREE_CASE, WIDE_CROSS_TWO_CASE, WIDE_HISTORY_RESET_CASE,
    build as build_vendor_fixture, empty_channel_score, long_score, phrase_loop_intro,
)
from check_sgb_portable_duet import observe
from probe_sgb_four_counted_repeats import HISTORY_CYCLES, INTRO, crossing_cycle, verify as verify_crossing_repeats


FINAL_TIE_CASES = ('notes-1921-edge-tie', 'notes-1922-late-tie', 'notes-4095-tie',
                   'notes-4097-edge-tie', 'notes-4098-late-tie')
LOOP_CASES = ('notes-page-loop', *PHRASE_LOOP_CASES)
HOLD_CHECK_CASES = (*LOOP_CASES, *FINAL_TIE_CASES, 'notes-wide-call-tie')
WRAPPED_WORD_CASE = 'score-word-wrap-invalid'


PITCHES = (1068, 1132, 1200, 1272, 1348, 1428, 1512, 1604, 1700, 1800, 1908, 2020)


def run(args):
    firmware = args.images / f'{args.model}.program.rom'
    boot = args.images / ('sgb.boot.rom' if args.original and args.model == 'sgb1'
                          else f'{args.model}.boot.rom')
    ipl = args.images / 'spc700.rom'
    with TemporaryDirectory(prefix='gbb-sgb-score-limits-') as name:
        work = Path(name)
        game, inputs, trace = work / 'score.gb', work / 'input.txt', work / 'events.csv'
        if args.case == WRAPPED_WORD_CASE:
            game.write_bytes(build_vendor_fixture(args.case))
        elif args.case in EMPTY_CHANNEL_CASES:
            game.write_bytes(empty_channel_score(args.case))
        elif args.case in WIDE_CROSS_SHORT_COUNTS:
            game.write_bytes(cross_four_counted_score(args.case))
        else:
            game.write_bytes(long_score(args.case))
        inputs.write_text('GBB SGB input v1\n0 none\n')
        instruction_limit = (12_500_000 if args.original else 7_100_000)
        if args.case == WIDE_CROSS_LIMIT_CASE:
            instruction_limit = 94_000_000 if args.original else 125_000_000
        elif args.case in WIDE_CROSS_SHORT_COUNTS:
            instruction_limit = 16_000_000 if args.original else 12_500_000
        elif args.case in WIDE_CROSS_LARGE_COUNTS:
            # At the highest count the observation must include the 256-note
            # prelude and two complete cycles of more than 1,000 key-ons.
            intervals = WIDE_CROSS_LARGE_COUNTS[args.case]
            if intervals == 896:
                # The 896-command witness needs more than 7,400 notes.
                instruction_limit = 94_000_000 if args.original else 125_000_000
            elif intervals == 640:
                # Observe two passes back across the oldest repeat.
                instruction_limit = 68_000_000 if args.original else 94_000_000
            else:
                instruction_limit = (38_000_000 if args.original else 26_000_000 if intervals <= 128
                                     else 40_000_000 if intervals <= 256 else 51_000_000)
        elif args.case == WIDE_CROSS_LARGE_INVALID_CASE:
            # The silent validator must reach the oldest command after
            # all 255 preceding intervals before it can reject its operand.
            instruction_limit = 10_000_000
        elif args.case in REPEAT_WIDTH_CASES:
            instruction_limit = 16_000_000 if args.original else 14_000_000
        elif args.case in ('notes-1024', 'notes-1025'):
            instruction_limit = 104_000_000 if args.original else 26_000_000
        elif not args.original and args.case == 'notes-call-read-limit':
            instruction_limit = 18_000_000
        elif not args.original and args.case in LONG_SCORE_REJECTIONS:
            instruction_limit = 4_500_000
        elif args.case in ('patterns-384', 'patterns-512', *PHRASE_EMPTY_STOP_CASES,
                           *WIDE_PHRASE_LOOP_CASES, *WIDE_COUNTED_CASES):
            instruction_limit = 38_000_000 if args.original else 20_000_000
        elif args.case.startswith('patterns-'):
            instruction_limit = 18_000_000 if args.original else 9_000_000
        elif args.case in ('notes-7800', 'notes-8200-read-limit'):
            instruction_limit = 80_000_000 if args.original else 49_000_000
        elif args.case in LONG_SCORE_CALL_BODY_NOTES:
            instruction_limit = 130_000_000 if args.original else 98_000_000
        elif args.case in MAX_COUNT_SCORE_CASES:
            instruction_limit = 54_000_000 if args.original else 26_000_000
        elif args.case in FAST_LONG_SCORE_CASES:
            # The fast 1,920-note passage is fully observed at 10.4 million
            # host instructions. Leave margin for the slower PAL profile.
            instruction_limit = 34_000_000 if args.original else 12_000_000
        elif args.case == 'notes-page-loop':
            instruction_limit = 18_000_000 if args.original else 12_500_000
        elif args.case == 'notes-call-loop':
            instruction_limit = 15_500_000
        command = [args.trace, firmware, ipl, f'--sync-gb-{args.model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   str(instruction_limit),
                   '--sound-event-trace-output', trace, '--sound-notes-only']
        if args.original and args.model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        if not args.original:
            ram = work / 'spc.ram'
            command.extend(('--apu-ram-output', ram))
        result = subprocess.run(command, capture_output=True, timeout=args.timeout)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            detail = '\n'.join(result.stderr.decode(errors='replace').strip().splitlines()[-3:])
            raise ValueError(f'GBB trace exited with {result.returncode} before the observation bound\n{detail}')
        events = observe(trace)
        report = {'case': args.case, 'model': args.model, 'original': args.original,
                  'instruction_limit': instruction_limit, 'timeout_seconds': args.timeout,
                  'keyons': events, 'sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                                             for image in (game, firmware, boot, ipl)}}
        if args.case in HOLD_CHECK_CASES and not args.original:
            with trace.open() as stream:
                report['voice2_keyoffs'] = [int(row['spc_cycle']) for row in csv.DictReader(stream)
                                           if row['kind'] == 'D' and int(row['address']) == 0x5C
                                           and int(row['value']) & 4]
        if not args.original:
            memory = ram.read_bytes()
            if len(memory) != 0x10000:
                raise ValueError('incomplete SPC RAM observation')
            report['player_state'] = {'read_budget': int.from_bytes(memory[0x28:0x2A], 'little'),
                                      'patterns': memory[0x45] | memory[0xAE] << 8,
                                      'events_low': memory[0x46],
                                      'events_high_at_71': memory[0x71],
                                      'status': memory[0xD6]}
            if args.case == WRAPPED_WORD_CASE:
                report['player_state']['read_cursor'] = int.from_bytes(memory[0x20:0x22], 'little')
            if args.case == WIDE_HISTORY_RESET_CASE:
                def word(address):
                    return int.from_bytes(memory[address:address + 2], 'little')

                # Narrow validation reuses the map bytes before the first wide repeat.
                # This witness reaches a new wide repeat before the invalid target.
                report['repeat_history'] = {'root': word(0xB5),
                                            'size': sum(byte.bit_count() for byte in memory[0x5B80:0x5D80])}
    return report


def verify(report, *, check_timing=True):
    case = report['case']
    keyons = report['keyons']
    if case == WRAPPED_WORD_CASE:
        state = report['player_state']
        if keyons or state['status'] != 0xE2 or state['read_cursor'] != 0xFFFF:
            raise ValueError(f'{case}: expected rejection before advancing the cursor, observed {state}')
        return
    if case == WIDE_CROSS_SHORT_INVALID_CASE:
        if report['original']:
            raise ValueError(f'{case}: operand rejection checks require the replacement player')
        state = report['player_state']
        if keyons or state['status'] != 0xE2 or state['patterns'] != 532 or not state['read_budget']:
            raise ValueError(f'{case}: expected silent rejection at the oldest operand, observed {state}')
        return
    if case in REPEAT_WIDTH_CASES:
        count, prelude = REPEAT_WIDTH_CASES[case]
        if not report['original'] and report['player_state']['status'] != 0:
            raise ValueError(f'{case}: score rejected before the measured continuation')
        if count <= 0x80:
            expected = [1068] * prelude + [1348, 1800] * (count + 1) + [1908]
        else:
            # Cover more notes than a single 8-bit finite count could play.
            if len(keyons) < 520:
                raise ValueError(f'{case}: only {len(keyons)} terminal-loop notes')
            expected = [1348 if index % 2 == 0 else 1800 for index in range(len(keyons))]
        actual = [pitches.get(2, pitches.get('2')) if mask == 4 and len(pitches) == 1 else None
                  for _, mask, pitches in keyons]
        if actual != expected:
            raise ValueError(f'{case}: expected {len(expected)} ordered voice-2 notes, got {len(actual)}')
        return
    if case == 'notes-call-loop':
        if not report['original'] and report['player_state']['status'] != 0:
            raise ValueError(f'{case}: playback stopped with status {report["player_state"]["status"]:#04x}')
        if len(keyons) < 3 * len(CALL_LOOP_PITCHES):
            raise ValueError(f'{case}: expected at least three complete loop passes, observed {len(keyons)} key-ons')
        for index, (_, mask, pitches) in enumerate(keyons):
            pitch = pitches.get(2, pitches.get('2'))
            if mask != 4 or pitch is None or abs(pitch - CALL_LOOP_PITCHES[index % len(CALL_LOOP_PITCHES)]) > 5:
                raise ValueError(f'{case}: wrong voice or pitch at key-on {index + 1}: {pitches}')
        return
    if case in HISTORY_CYCLES or case in WIDE_CROSS_SHORT_COUNTS:
        if not report['original'] and report['player_state']['status'] != 0:
            raise ValueError(f'{case}: parser rejected the crossing counted command')
        compact_cases = (WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_EXTENDED_CASE, WIDE_CROSS_FULL_PLANE_CASE,
                         WIDE_CROSS_VERBOSE_CASE, *WIDE_CROSS_LARGE_COUNTS)
        if case in WIDE_CROSS_SHORT_COUNTS:
            intro = (0,) * WIDE_CROSS_SHORT_PRELUDE + (1, 2)
            cycle = crossing_cycle(WIDE_CROSS_SHORT_COUNTS[case])
        else:
            intro = (0,) * COMPACT_REPEAT_PRELUDE + (1, 2) if case in compact_cases else INTRO
            cycle = HISTORY_CYCLES[case]
        verify_crossing_repeats(keyons, intro=intro, cycle=cycle)
        return
    if case == WIDE_HISTORY_RESET_CASE:
        if report['original']:
            raise ValueError('repeat history verification requires the replacement player')
        history = report['repeat_history']
        if history['root'] <= 0x2B20 or history['size']:
            raise ValueError(f'new score must have no admitted predecessor records, observed {history}')
    if case in EMPTY_CHANNEL_CASES:
        rejected = case == 'empty-channels-none-reachable'
        prefixes = {'empty-channels-none': (0, 4, 9), 'empty-channels-head': (),
                    'empty-channels-middle': (0,), 'empty-channels-tail': (0, 4, 9)}
        prefix = () if rejected else prefixes[case.removesuffix('-unreachable')]
        expected = [PITCHES[pitch] for pitch in (*prefix, 10)]
        if not report['original'] and report['player_state']['status'] != (0xE2 if rejected else 0):
            raise ValueError(f'{case}: unexpected final status {report["player_state"]["status"]:#04x}')
        if len(keyons) != len(expected):
            raise ValueError(f'{case}: expected {len(expected)} key-ons, observed {len(keyons)}')
        for (_, mask, pitches), pitch in zip(keyons, expected):
            note = pitches.get(2, pitches.get('2'))
            if mask != 4 or len(pitches) != 1 or note is None or abs(note - pitch) > 5:
                raise ValueError(f'{case}: expected voice 2 at {pitch}, observed {pitches}')
        return
    patterns, notes = LONG_SCORE_CASES[case]
    body = LONG_SCORE_CALL_BODY_NOTES.get(report['case'], notes)
    expected = [PITCHES[(index % body) % len(PITCHES)] for index in range(notes)] * patterns
    if case in PHRASE_EMPTY_STOP_CASES:
        intro = phrase_loop_intro(case)
        expected = expected[:intro] + [PITCHES[9], PITCHES[10]]
    if report['case'] == 'patterns-320-counted':
        expected = [PITCHES[0]] * (patterns - 2) + [PITCHES[4], PITCHES[9]] * 3 + [PITCHES[10]]
    if case in (WIDE_SEQUENTIAL_COUNTED_CASE, WIDE_HISTORY_RESET_CASE):
        seed_patterns = 322 if case == WIDE_HISTORY_RESET_CASE else patterns
        expected = [PITCHES[0]] * (seed_patterns - 4) + [PITCHES[4], PITCHES[9]] * 3
        expected += [PITCHES[10], PITCHES[11]] * 2 + [PITCHES[0] * 2]
    if case in (WIDE_CROSS_COUNTED_CASE, WIDE_CROSS_TWO_CASE, WIDE_CROSS_OFFSET_CASE):
        # The second command reloads the shared countdown. Each arrival at
        # the first command consumes a count, with zero falling through.
        pair = [PITCHES[4], PITCHES[9]]
        expected = [PITCHES[0]] * (patterns - 4) + pair * 3 + list(PITCHES[10:12])
        repeat = 1 if case == WIDE_CROSS_COUNTED_CASE else 2
        prefix = pair[1:] + pair if case == WIDE_CROSS_OFFSET_CASE else pair * repeat
        cycle = prefix + list(PITCHES[10:12])
        loop_notes = len(keyons) - len(expected)
        if loop_notes < 2 * len(cycle):
            raise ValueError(f'expected at least two passes through the overlapping repeat, got {loop_notes} notes')
        expected += [cycle[index % len(cycle)] for index in range(loop_notes)]
    if case == WIDE_COUNTED_THEN_LOOP_CASE:
        expected = [PITCHES[0]] * (patterns - 4) + [PITCHES[4], PITCHES[9]] * 3
        loop_notes = len(keyons) - len(expected)
        if loop_notes < 4:
            raise ValueError(f'expected at least two terminal loop passes, observed {loop_notes} loop notes')
        expected += [PITCHES[10 + index % 2] for index in range(loop_notes)]
    if case == WIDE_COUNTED_THEN_CROSS_LOOP_CASE:
        expected = [PITCHES[0]] * (patterns - 4)
        cycle = [PITCHES[4], PITCHES[9]] * 3 + list(PITCHES[10:12])
        loop_notes = len(keyons) - len(expected)
        if loop_notes < 2 * len(cycle):
            raise ValueError(f'expected at least two passes through the counted and terminal loop, got {loop_notes} notes')
        expected += [cycle[index % len(cycle)] for index in range(loop_notes)]
    if case == WIDE_COUNTED_THEN_OFFSET_LOOP_CASE:
        pair = [PITCHES[4], PITCHES[9]]
        expected = [PITCHES[0]] * (patterns - 4) + pair * 3 + list(PITCHES[10:12])
        cycle = pair[1:] + pair * 2 + list(PITCHES[10:12])
        loop_notes = len(keyons) - len(expected)
        if loop_notes < 2 * len(cycle):
            raise ValueError(f'expected at least two passes from the interior loop target, got {loop_notes} notes')
        expected += [cycle[index % len(cycle)] for index in range(loop_notes)]
    if case == WIDE_CROSS_THREE_CASE:
        first = [PITCHES[4], PITCHES[9]]
        second = list(PITCHES[10:12])
        third = [2140, 2268]
        expected = [PITCHES[0]] * (patterns - 6) + first * 3 + second * 2 + third
        cycle = first[1:] + first * 2 + second * 2 + third
        loop_notes = len(keyons) - len(expected)
        if loop_notes < 2 * len(cycle):
            raise ValueError(f'expected at least two passes across three commands, got {loop_notes} notes')
        expected += [cycle[index % len(cycle)] for index in range(loop_notes)]
    if report['case'] in LOOP_CASES:
        intro = notes if report['case'] == 'notes-page-loop' else phrase_loop_intro(report['case'])
        if len(keyons) < intro + 4:
            raise ValueError(f'expected the {intro}-note introduction and at least two loops, got {len(keyons)} notes')
        suffix = (PITCHES[9], PITCHES[10])
        expected = expected[:intro] + [suffix[index % 2] for index in range(len(keyons) - intro)]
        for tied, following in zip(keyons[intro::2], keyons[intro+1::2]):
            # A spurious key-off inside the first half breaks the tie even
            # when the next KON occurs on the correct event.
            length = following[0] - tied[0]
            if check_timing and (not 127_000 <= length <= 135_000 or any(
                    tied[0] < off < tied[0] + length // 2 for off in report['voice2_keyoffs'])):
                raise ValueError(f'loop cut a tied note short after its key-on at SPC clock {tied[0]}')
    if not report['original']:
        state = report['player_state']
        if case in (WIDE_CROSS_COUNTED_CASE, WIDE_CROSS_OFFSET_CASE, WIDE_CROSS_TWO_CASE) and state['patterns'] < 256:
            raise ValueError(f'expected the wide counted path to remain active, observed {state}')
        if report['case'] in LONG_SCORE_REJECTIONS:
            expected = []
            counted = (state['patterns'] if report['case'].startswith('patterns-')
                       else state['events_low'] + (state['events_high_at_71'] << 8))
            exhausted = report['case'] == 'notes-call-read-limit'
            if (counted != LONG_SCORE_REJECTIONS[report['case']] or state['status'] != 0xE2
                    or (state['read_budget'] == 0) != exhausted):
                raise ValueError(f'expected rejection at the score boundary, observed {state}')
        elif case == WIDE_HISTORY_RESET_CASE:
            if state['patterns'] != 330 or state['status'] != 0xE2 or not state['read_budget']:
                raise ValueError(f'expected rejection at the second repeat, observed {state}')
        elif state['status'] != 0:
            raise ValueError(f'the score stopped with parser status {state["status"]:#04x}')
    ties = LONG_SCORE_TIES.get(report['case'], ())
    if report['case'] == 'notes-wide-call-tie':
        expected[4101] = expected[4099]
    if report['case'] == 'notes-upper-tie':
        expected[127] = PITCHES[0]
    expected = [(index, pitch) for index, pitch in enumerate(expected) if index not in ties]
    if len(keyons) != len(expected):
        raise ValueError(f'expected {len(expected)} key-ons, observed {len(keyons)}')
    for index, ((_, mask, pitches), (_, pitch)) in enumerate(zip(keyons, expected)):
        # JSON report keys are strings. Admit the saved report as well as
        # the in-memory result without changing the voice or pitch contract.
        voice_pitch = pitches.get(2, pitches.get('2'))
        if mask != 4 or len(pitches) != 1 or voice_pitch is None or abs(voice_pitch - pitch) > 5:
            raise ValueError(f'key-on {index + 1} has voice mask {mask:#x} and pitches {pitches}')
    for index, ((before, _), (after, _)) in enumerate(zip(expected, expected[1:])):
        if check_timing and after - before > 1:
            interval = keyons[index + 1][0] - keyons[index][0]
            steps = after - before
            if report['case'] == 'notes-4095-tie':
                low, high = 4000, 4200
            elif report['case'] == 'notes-wide-call-tie':
                low, high = 1940, 3100
            elif report['case'] in FAST_LONG_SCORE_CASES:
                low, high = 2450, 2900
            else:
                low, high = 16_225, 16_500
            if not low * steps <= interval <= high * steps:
                raise ValueError(f'{after - before - 1} ties after key-on {index + 1} lasted {interval} clocks')
            if not report['original'] and report['case'] in HOLD_CHECK_CASES:
                onset = keyons[index][0]
                keyoffs = report['voice2_keyoffs']
                first = bisect_right(keyoffs, onset)
                # The gate can expire in the final continuation. A release
                # in an earlier event cuts a held note even when KON agrees.
                if first < len(keyoffs) and keyoffs[first] < onset + low * (steps - 1):
                    raise ValueError(f'key-on {index + 1} released during its held gate')
    if report['case'] in FINAL_TIE_CASES and not report['original']:
        last_key_on = keyons[-1][0]
        release = next((off - last_key_on for off in report['voice2_keyoffs'] if off > last_key_on), None)
        # The single-tick scores enter the last tied event at different
        # fractional phases. At tempo 192 it can require one or two pulses.
        low, high = {'notes-4095-tie': (6900, 9100), 'notes-4098-late-tie': (2800, 3600)}.get(
            report['case'], (4900, 5800))
        if release is None or not low <= release <= high:
            raise ValueError(f'final tie released after {release} SPC clocks instead of two score ticks')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=lambda path: Path(path).resolve())
    parser.add_argument('images', type=lambda path: Path(path).resolve())
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--case', choices=(*LONG_SCORE_CASES, *EMPTY_CHANNEL_CASES, *WIDE_CROSS_SHORT_COUNTS,
                                          WRAPPED_WORD_CASE), required=True)
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--verify', action='store_true', help='require all notes, in pitch order')
    parser.add_argument('--timeout', type=int, default=420, help='trace wall-clock limit (seconds)')
    args = parser.parse_args()
    if not 1 <= args.timeout <= 1800:
        parser.error('--timeout must be between 1 and 1800 seconds')
    if args.original and args.verify and args.case in (WIDE_HISTORY_RESET_CASE, WRAPPED_WORD_CASE,
                                                       WIDE_CROSS_SHORT_INVALID_CASE):
        parser.error('parser state verification requires the replacement player')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        report = run(args)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if args.verify:
            verify(report)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB score limit probe failed: {error}\n')


if __name__ == '__main__':
    main()
