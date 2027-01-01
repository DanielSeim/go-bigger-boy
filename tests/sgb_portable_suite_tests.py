#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify standalone SGB qualification reports and scanout checks."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_sgb_vendor_music import build_payload
from build_sgb_portable import settled_gain_cartridge
import check_sgb_portable_suite as suite
from check_sgb_portable_suite import CAPTURE_MARKER, clear_interrupted_captures, saved_pass, write_complete
from check_sgb_portable_libretro import (
    HEIGHT, LEFT, TOP, WIDTH, verify_echo_restart_pcm, with_default_border, witness_cartridge,
)
from check_sgb_portable_video_rate import decode_frame, default_border_spans, verify_viewport_border
from check_sgb_portable_vblank_path import verify_trace
from check_sgb_portable_mesen import (
    MASK_STEPS, verify_counted_loop_replay, verify_counters, verify_echo_replay, verify_mask_replay,
    verify_row_recovery,
)
from probe_sgb_echo_order import read_ring_state
from probe_sgb_four_counted_repeats import build as build_four_repeats, verify as verify_four_repeats
from probe_sgb_paired_timer_start import (
    CATALOG_REFERENCE, LATENCY_REFERENCE, TIMER0_PERIOD_SPC_CLOCKS, build as build_paired_timer,
    measure_duration, measure_master_refresh, verify_next_note, verify_resident_latency,
)
from probe_sgb_transfer_window import reference_cases, reference_phases, verify_reference
import prepare_sgb_portable_ares as ares


class AresIplResourceTests(unittest.TestCase):
    def test_only_the_verified_ipl_slot_changes(self):
        prefix, suffix = b'ELF header', b'executable tail'
        original = bytes(range(64))
        replacement = bytes(62) + b'\xC0\xFF'
        image = prefix + original + suffix
        with patch.dict(ares.IPL_SLOTS, {hashlib.sha256(image).hexdigest(): len(prefix)}, clear=True):
            with patch.object(ares, 'BUILTIN_IPL_SHA256', hashlib.sha256(original).hexdigest()):
                self.assertEqual(ares.patch_ipl(image, replacement), prefix + replacement + suffix)
                with self.assertRaisesRegex(ValueError, 'unsupported ares'):
                    ares.patch_ipl(image + b'!', replacement)
                with self.assertRaisesRegex(ValueError, '64-byte'):
                    ares.patch_ipl(image, bytes(64))
            with self.assertRaisesRegex(ValueError, 'original IPL'):
                ares.patch_ipl(image, replacement)


class ScreenTransferReferenceTests(unittest.TestCase):
    def test_pinned_phases_cover_both_boards_and_regions(self):
        fixtures = Path(__file__).parent / 'fixtures' / 'sgb' / 'portable'
        for region, count in (('ntsc', 28), ('pal', 40)):
            path = fixtures / f'data-transfer-{region}.json'
            for model in ('sgb1', 'sgb2'):
                with self.subTest(region=region, model=model):
                    cases = reference_cases(path, region, model)
                    phases = list(reference_phases(cases))
                    self.assertEqual(len(phases), count)
                    self.assertEqual(len(set(phases)), count)
                    self.assertIn((None, 1725, 557, None), phases)
                    self.assertEqual((None, 1725, None, 100) in phases, region == 'pal')
                    for tag, expected in cases.items():
                        self.assertRegex(expected['cartridge_sha256'], r'^[0-9a-f]{64}$')
                        self.assertIn(expected['stamp'], range(8), tag)

    def test_reference_rejects_bad_phases_and_changed_rows(self):
        for tag in ('stamp-delay-01', 'stamp-delay-2401', 'stamp-delay-1-seed-wait-256'):
            with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, 'reference phase'):
                list(reference_phases([tag]))
        path = Path(__file__).parent / 'fixtures' / 'sgb' / 'portable' / 'data-transfer-pal.json'
        tag = 'stamp-delay-1'
        expected = reference_cases(path, 'pal', 'sgb1')[tag]
        rows = {index: {0: size, expected['stamp'] * 0x11: size}
                for index, size in enumerate((160,) * 12 + (128,))}
        case = {'cartridge_sha256': expected['cartridge_sha256'],
                'rows': rows, 'bus': [('packet', 1, 0x57, 123, 0x81)]}
        report = {'model': 'sgb1', 'region': 'pal', 'cases': {tag: case}}
        verify_reference(report, path)
        rows[12] = {0: 256}
        with self.assertRaisesRegex(ValueError, 'coherent stamp'):
            verify_reference(report, path)


class PairedTimerTests(unittest.TestCase):
    def test_existing_latency_fixture_keeps_its_cartridge(self):
        fixture = json.loads(LATENCY_REFERENCE.read_text())
        digest = hashlib.sha256(build_paired_timer(8, 96, False)).hexdigest()
        self.assertEqual({row['cartridge_sha256'] for row in fixture['models'].values()}, {digest})

    def test_catalog_duration_fixture_checks_hash_and_both_tolerance_boundaries(self):
        fixture = json.loads(CATALOG_REFERENCE.read_text())
        digest = hashlib.sha256(build_paired_timer(8, 96, True, slide='none')).hexdigest()
        limit = 2 * TIMER0_PERIOD_SPC_CLOCKS
        self.assertEqual(set(fixture['models']), {'sgb1', 'sgb2'})
        for model, reference in fixture['models'].items():
            first = 1000
            last = first + reference['next_note_spc_clocks']
            row = {'model': model, 'cartridge_sha256': digest,
                   'keyons': [(first, 0xff, {}), (last, 4, {})]}
            with self.subTest(model=model):
                for offset in (-limit, limit):
                    row['keyons'][-1] = (last + offset, 4, {})
                    verify_next_note(row, reference)
                for offset in (-limit - 1, limit + 1):
                    row['keyons'][-1] = (last + offset, 4, {})
                    with self.assertRaisesRegex(ValueError, 'closing key-on'):
                        verify_next_note(row, reference)
                row['cartridge_sha256'] = '0' * 64
                with self.assertRaisesRegex(ValueError, 'cartridge differs'):
                    verify_next_note(row, reference)

    def test_duration_advances_on_fraction_wrap_after_the_opening_batch(self):
        report = {'tempo': 128, 'timer0_nonzero_reads_half_clocks': [
            [-8192, 1], [558, 3], [4790, 2], [12622, 1], [20900, 3],
        ]}
        # Opening leaves phase 128. Two counts preserve it, one wraps
        # it to zero, then three counts leave 128 again.
        self.assertEqual(measure_duration(report), {'timer_ticks': 3, 'wrapped_batches': 1})

    def test_master_refresh_uses_startup_count_and_observed_write_interval(self):
        report = {'service_trace': {
            'timer_reads_half_clocks': [(558, 0xFD, 10), (3742, 0xFD, 0), (4542, 0xFD, 1),
                                        (11506, 0xFD, 1), (17546, 0xFD, 2), (20922, 0xFD, 1)],
            'dsp_writes_spc_clocks': [(2354, 0x0C, 59), (2379, 0x1C, 59)],
        }}
        refresh = measure_master_refresh(report)
        self.assertEqual(refresh['master_left_writes'], 1)
        self.assertEqual(refresh['nonzero_reads'], {'fd': 5, 'fe': 0, 'ff': 0})
        self.assertIn(32, refresh['compatible_opening_phase']['fd'])
        self.assertNotIn(0, refresh['compatible_opening_phase']['fd'])
        self.assertEqual(refresh['master_write_offsets_half_clocks'], {'fd': {'0c': [166], '1c': [216]}})

    def test_latency_checks_the_opening_read_independently_of_the_third(self):
        reference = json.loads(LATENCY_REFERENCE.read_text())['models']['sgb1']
        row = {'model': 'sgb1', 'cartridge_sha256': reference['cartridge_sha256'],
               'timer0_nonzero_reads_half_clocks': [[448, 1], [4172, 1], [10440, 1]],
               'keyons': [[1000, 0xff, {}], [261678, 4, {}]]}
        verify_resident_latency(row, reference)
        row['timer0_nonzero_reads_half_clocks'][0][0] = 764
        with self.assertRaisesRegex(ValueError, 'opening timer read'):
            verify_resident_latency(row, reference)


class VendorPlayerMemoryTests(unittest.TestCase):
    def test_uploaded_code_leaves_voice_records_clear(self):
        resident, _ = build_payload(portable=True)
        for start, end in ((0x0480, 0x0500), (0x0540, 0x05C0), (0x05F8, 0x0600),
                           (0x2680, 0x2780)):
            with self.subTest(address=hex(start)):
                # The player overwrites these live records during playback.
                self.assertEqual(resident[start - 0x0200:end - 0x0200], bytes(end - start))

    def test_extension_leaves_phrase_and_voice_records_clear(self):
        _, extension = build_payload(portable=True)
        self.assertEqual(len(extension), 0x0B5F)
        self.assertLessEqual(0x5000 + len(extension), 0x5B80)
        self.assertLessEqual(0x5B80 + 2 * 256, 0x5DB0)
        self.assertLessEqual(0x0100 + 8 * 16, 0x01A0)


class CountedLoopReplayTests(unittest.TestCase):
    def test_four_command_witness_requires_the_complete_shared_countdown_cycle(self):
        digest = hashlib.sha256(build_four_repeats()).hexdigest()
        self.assertEqual(digest, '57995713668491d8c8d139f6ce4bce6a3713dd28ba3592e3010c452b302db032')
        cycle = (1348, 1800, 1348, 1800, 1908, 2020, 1908, 2020,
                 2140, 2268, 2140, 2268, 2404, 2548, 1800)
        pitches = (1068,) * 318 + (1348, 1800) + cycle * 2
        keyons = [(index, 4, {2: pitch}) for index, pitch in enumerate(pitches)]
        verify_four_repeats(keyons)
        with self.assertRaisesRegex(ValueError, 'at least two complete repeat cycles'):
            verify_four_repeats(keyons[:-1])
        keyons[332] = (332, 4, {2: 2403})
        with self.assertRaisesRegex(ValueError, 'key-on 333'):
            verify_four_repeats(keyons)
        keyons[332] = (332, 4, {2: 2548})
        with self.assertRaisesRegex(ValueError, 'key-on 333'):
            verify_four_repeats(keyons)

    def test_four_command_replay_preserves_the_cycle_and_timed_writes(self):
        body = (1348, 1800, 1348, 1800, 1908, 2020, 1908, 2020,
                2140, 2268, 2140, 2268, 2404, 2548, 1800)
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            (output / 'counted-loop-phase.txt').write_text('3\n')
            original = output / 'counted-loop-original.csv'
            restored = output / 'counted-loop-restored.csv'

            def trace(pitches):
                return ''.join(f'{tick},{register},{value}\n'
                               for tick, pitch in enumerate(pitches)
                               for register, value in ((0x22, pitch & 255), (0x23, pitch >> 8), (0x4C, 4)))

            for pitches in (body * 2, (1800,) + body * 2):
                with self.subTest(first=pitches[0]):
                    original.write_text(trace(pitches))
                    restored.write_text(trace(pitches))
                    self.assertTrue(verify_counted_loop_replay(output, loop='shared-countdown-four')[1])
                    restored.write_text(trace(pitches[:-1]))
                    self.assertFalse(verify_counted_loop_replay(output, loop='shared-countdown-four')[1])

    def test_requires_finite_repeat_on_each_terminal_pass(self):
        finite = (1348, 1800) * 3
        suffix = (1908, 2020)
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            (output / 'counted-loop-phase.txt').write_text('2\n')
            tail = (1348, 1800) * 2
            for loop, pitches, expected in (
                    ('cross-segment', tail + suffix + finite + suffix, True),
                    ('cross-segment', tail + suffix * 5, False),
                    ('cross-segment-offset', tail + suffix + (1800, 1348, 1800, 1348, 1800) + suffix, True),
                    ('cross-segment-offset', tail + suffix + finite + suffix, False),
                    ('shared-countdown', tail + suffix + (1348, 1800) + suffix, True),
                    ('shared-countdown', tail + suffix + finite + suffix, False),
                    ('shared-countdown-two', tail + suffix + (1348, 1800) * 2 + suffix, True),
                    ('shared-countdown-two', tail + suffix + finite + suffix, False),
                    ('shared-countdown-offset', tail + suffix + (1800, 1348, 1800) + suffix, True),
                    ('shared-countdown-offset', tail + suffix + (1348, 1800) * 2 + suffix, False),
                    ('shared-countdown-three', tail + suffix * 2 + (2140, 2268, 1800, 1348, 1800, 1348, 1800)
                     + suffix * 2, True),
                    ('shared-countdown-three', tail + suffix * 2 + (2140, 2268, 1348, 1800, 1348, 1800)
                     + suffix * 2, False)):
                rows = ''.join(f'{tick},{register},{value}\n'
                               for tick, pitch in enumerate(pitches, start=1)
                               for register, value in ((0x22, pitch & 255), (0x23, pitch >> 8), (0x4C, 4)))
                for label in ('original', 'restored'):
                    (output / f'counted-loop-{label}.csv').write_text(rows)
                self.assertEqual(verify_counted_loop_replay(output, loop=loop)[1], expected)

    def test_requires_the_finite_tail_and_timed_terminal_replay(self):
        pitches = (1348, 1800, 1348, 1800, 1908, 2020, 1908, 2020)
        rows = [f'{tick},{register},{value}\n'
                for tick, pitch in enumerate(pitches, start=1)
                for register, value in ((0x22, pitch & 255), (0x23, pitch >> 8), (0x4C, 4))]
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            (output / 'counted-loop-phase.txt').write_text('2\n')
            original = output / 'counted-loop-original.csv'
            restored = output / 'counted-loop-restored.csv'
            original.write_text(''.join(rows))
            restored.write_text(''.join(rows))
            self.assertTrue(verify_counted_loop_replay(output)[1])

            original.write_text(''.join(rows[3:]))
            restored.write_text(''.join(rows[3:]))
            self.assertTrue(verify_counted_loop_replay(output)[1])
            original.write_text(''.join(rows))

            restored.write_text(''.join(rows[:-1]) + '9,76,4\n')
            self.assertFalse(verify_counted_loop_replay(output)[1])

            # The save boundary can fall between the first pitch and KON.
            for path in (original, restored):
                path.write_text(''.join(rows[2:]))
            with self.assertRaisesRegex(ValueError, 'missing voice 2 pitch'):
                verify_counted_loop_replay(output)
            saved_pitch = output / 'counted-loop-pitch.txt'
            saved_pitch.write_text('68,5\n')
            self.assertTrue(verify_counted_loop_replay(output)[1])
            saved_pitch.write_text('68,6\n')
            self.assertFalse(verify_counted_loop_replay(output)[1])

            incomplete = ''.join(rows[:12])
            original.write_text(incomplete)
            restored.write_text(incomplete)
            self.assertFalse(verify_counted_loop_replay(output)[1])


class CadenceScanoutTests(unittest.TestCase):
    def test_detects_border_corruption_outside_the_viewport(self):
        for model in (1, 2):
            screen = bytearray(with_default_border(bytes(HEIGHT * WIDTH * 3), model))
            border = tuple(default_border_spans(model))
            offset = 3 * (TOP * WIDTH + LEFT)
            screen[offset:offset + 3] = bytes([255] * 3)
            verify_viewport_border(screen, border)
            for x, y in ((22, 0), (121, HEIGHT - 1), (LEFT - 1, TOP), (LEFT + 160, TOP)):
                with self.subTest(model=model, x=x, y=y):
                    offset = 3 * (y * WIDTH + x)
                    original = screen[offset:offset + 3]
                    screen[offset:offset + 3] = bytes(255 if value < 128 else 0 for value in original)
                    with self.assertRaisesRegex(ValueError, rf'default border: pixel \({x},{y}\)'):
                        verify_viewport_border(screen, border)
                    screen[offset:offset + 3] = original

    def test_early_dma_requires_complete_image_and_post_transfer_tile_commit(self):
        def row(event, clock, address, value, ready='1'):
            return dict(event=event, clock=str(clock), field='650', address=address,
                        value=value, frame_ready=ready)

        marker = row('early', 0, '8200', '8D')
        request = row('write', 30, '420B', 'C0')
        commit = row('write', 46_200, '210C', '01')
        self.assertEqual(verify_trace([marker, request, commit]),
                         {'early_fields': [650], 'full_upload_requests': 1})
        for records in ([request, commit], [marker, request],
                        [marker | {'frame_ready': '2'}, request, commit],
                        [marker, request, commit | {'clock': '46'}],
                        [marker, request, request, commit]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                verify_trace(records)

    def test_mesen_samples_exactly_180_fields_after_settling(self):
        samples = []

        def capture(path):
            samples.append(path.name)
            return (int(path.stem.split('-')[1]) // 2) % 256

        with (patch('check_sgb_portable_mesen.read_picture', side_effect=capture),
              patch('check_sgb_portable_mesen.decode_frame', side_effect=lambda counter, **_: counter)):
            report, passed = verify_counters(Path('unused'), model=2, minimum=90, settle=650)
        self.assertEqual(samples, [f'frame-{field:03d}.ppm' for field in range(651, 831)])
        self.assertEqual(report['settle_frames'], 650)
        self.assertEqual(report['new_frames'], 90)
        self.assertTrue(passed)

    def test_detects_partial_overwrite_away_from_tile_center(self):
        shades = [bytes((value,) * 3) for value in (255, 176, 88, 0)]
        counter, model = 0xA6, 2
        for all_rows in (False, True):
            with self.subTest(all_rows=all_rows):
                screen = bytearray(WIDTH * HEIGHT * 3)
                for y in range(144):
                    for x in range(160):
                        row, column = y // 8, x // 8
                        shade = (row + column * 3) & 3
                        if all_rows and 8 <= column <= 11:
                            shade = (counter >> (2 * (column - 8))) & 3
                        elif not all_rows and row in (1, 16) and column < 8:
                            shade = 3 * ((counter >> column) & 1)
                        elif row == column == 0:
                            shade = model
                        offset = 3 * ((TOP + y) * WIDTH + LEFT + x)
                        screen[offset:offset + 3] = shades[shade]
                self.assertEqual(decode_frame(screen, model=model, all_rows=all_rows), counter)
                self.assertEqual(decode_frame(screen, model=model, all_rows=all_rows, tile_centers=True),
                                 counter)
                x, y = (72, 143) if all_rows else (0, 8)
                offset = 3 * ((TOP + y) * WIDTH + LEFT + x)
                screen[offset:offset + 3] = bytes(value ^ 255 for value in screen[offset:offset + 3])
                with self.assertRaisesRegex(ValueError, rf'pixel \({x}, {y}\)'):
                    decode_frame(screen, model=model, all_rows=all_rows)
                self.assertEqual(decode_frame(screen, model=model, all_rows=all_rows, tile_centers=True),
                                 counter)
                offset = 3 * ((TOP + 20) * WIDTH + LEFT + 20)
                screen[offset:offset + 3] = bytes(value ^ 255 for value in screen[offset:offset + 3])
                with self.assertRaisesRegex(ValueError, r'tile center \(2, 2\)'):
                    decode_frame(screen, model=model, all_rows=all_rows, tile_centers=True)


class EchoRingTraceTests(unittest.TestCase):
    def test_requires_two_sustained_passages_without_a_loud_transient(self):
        first = [(frame, 259) for frame in range(0, 10240, 1024)]
        second = [(frame, 235) for frame in range(44032, 54272, 1024)]
        self.assertEqual([passage['peak'] for passage in verify_echo_restart_pcm(first + second)],
                         [259, 235])
        with self.assertRaisesRegex(ValueError, 'inconsistent peak levels'):
            verify_echo_restart_pcm(first + [(10240, 14085)] + second)
        with self.assertRaisesRegex(ValueError, 'two sustained audible passages'):
            verify_echo_restart_pcm(first + second[:1])

    def test_requires_complete_latches_in_write_order(self):
        rows = ['G,0,66,2,108,32', 'G,0,66,2,0,4', 'G,0,66,2,1,16384', 'G,0,66,2,2,191']
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'ring.csv'

            def read(records):
                header = 'kind,master_clock,spc_cycle,pcm_sample,address,value'
                path.write_text('\n'.join([header, *records]) + '\n')
                return read_ring_state(path, 64)

            self.assertEqual(read(['D,0,66,2,108,32', *rows]), [
                {'cycle': 2, 'register': 108, 'value': 32, 'offset': 4, 'length': 16384, 'base_page': 191}])
            for records in (rows[:-1], rows[1:], [rows[0], rows[2], rows[1], rows[3]],
                            [*rows[:3], 'G,0,67,2,2,191']):
                with self.subTest(records=records), self.assertRaises(ValueError):
                    read(records)


class ViewportRowRecoveryTests(unittest.TestCase):
    def test_requires_both_retained_rows_without_a_write_bank_advance(self):
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            trace = output / 'row-recovery.csv'
            row16 = 'row,678,242306198,16,92,0\n'
            row17 = 'row,678,242310908,17,02,1\n'
            for second, expected in ((row17, True), ('', False), (row17.replace(',02,1', ',03,1'), False),
                                     (row17.replace(',02,1', ',02,2'), False)):
                with self.subTest(second=second):
                    trace.write_text(row16 + second + 'complete,698\n')
                    self.assertEqual(verify_row_recovery(output)[1], expected)
            trace.write_text(row16 + row17)
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                verify_row_recovery(output)

    def test_requires_an_unobserved_row_eighteen_and_matching_dma_bank(self):
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            trace = output / 'row-recovery.csv'
            start = 'alias,650,232246326,17,8B,0\n'
            dma = 'row,650,232247578,17,00,3\n'
            for record, expected in ((start + dma, True), (dma, False),
                                     (start + dma.replace(',00,3', ',00,0'), False),
                                     (start.replace(',8B,0', ',8A,0') + dma, False),
                                     (start + dma.replace(',17,00', ',0,00'), False)):
                with self.subTest(record=record):
                    trace.write_text(record + 'complete,698\n')
                    self.assertEqual(verify_row_recovery(output, hidden=True)[1], expected)


class EchoReplayTests(unittest.TestCase):
    def test_requires_mixer_order_and_identical_restore(self):
        first_tick = '100,231,22\n'
        mixer = '200,77,4\n200,13,64\n200,60,40\n200,44,48\n'
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            before, after = (output / f'echo-{label}.csv' for label in ('original', 'restored'))
            for phase, trace in (('guard', first_tick + mixer), ('mixer', mixer)):
                before.write_text(trace)
                after.write_text(trace)
                self.assertTrue(verify_echo_replay(output, phase)[1])
                after.write_text(trace.replace('200,44,48', '201,44,48'))
                self.assertFalse(verify_echo_replay(output, phase)[1])
                terminal_clear = '300,44,0\n300,60,0\n'
                before.write_text(trace + terminal_clear)
                after.write_text(trace + terminal_clear)
                self.assertTrue(verify_echo_replay(output, phase)[1])
                after.write_text(trace + '301,44,0\n301,60,0\n')
                self.assertFalse(verify_echo_replay(output, phase)[1])
                wrong_clear = trace + '300,60,0\n300,44,0\n'
                before.write_text(wrong_clear)
                after.write_text(wrong_clear)
                self.assertFalse(verify_echo_replay(output, phase)[1])
            before.write_text(first_tick + mixer)
            after.write_text(first_tick + mixer)
            self.assertFalse(verify_echo_replay(output, 'mixer')[1])
            before.write_text('100,231,23\n' + mixer)
            after.write_text(before.read_text())
            self.assertFalse(verify_echo_replay(output, 'guard')[1])
            before.write_text(first_tick + '\n'.join(reversed(mixer.splitlines())) + '\n')
            after.write_text(before.read_text())
            self.assertFalse(verify_echo_replay(output, 'guard')[1])
            before.write_text(first_tick + mixer.replace('200,60,40\n200,44,48', '200,44,48\n200,60,40'))
            after.write_text(before.read_text())
            self.assertFalse(verify_echo_replay(output, 'guard')[1])


class MaskReplayTests(unittest.TestCase):
    def test_requires_matching_captures_after_the_frozen_fill_snapshot(self):
        labels = {label: label.encode() for label, _, _, _ in MASK_STEPS}
        labels.update({f'restored-{label}': labels[label]
                       for label in ('ignore-toggle', 'cancel', 'toggle-after-cancel')})
        with patch('check_sgb_portable_mesen.read_picture', side_effect=lambda path: labels[path.stem]):
            with patch('check_sgb_portable_mesen.verify_masked_palette') as check:
                report, passed = verify_mask_replay(Path('unused'), model=2)
                self.assertTrue(passed)
                self.assertEqual(report['snapshot_after'], 'save-frozen-fill')
                self.assertEqual(check.call_count, len(MASK_STEPS))
                labels['restored-cancel'] = b'different'
                changed, passed = verify_mask_replay(Path('unused'), model=2)
                self.assertFalse(passed)
                self.assertIn('replayed SNES picture differs', changed['checks']['cancel'])


class QualificationResumeTests(unittest.TestCase):
    def test_case_timeout_reaches_emulator_and_cleans_partial_captures(self):
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)

            def timeout(command, *, capture_output, timeout):
                self.assertEqual(timeout, 900)
                self.assertTrue(capture_output)
                capture = Path(command[5])
                capture.mkdir()
                (capture / 'partial.ppm').touch()
                raise subprocess.TimeoutExpired(command, timeout)

            with patch.object(suite.subprocess, 'run', side_effect=timeout), self.assertRaises(
                    subprocess.TimeoutExpired):
                suite.run_case(Path('core.so'), Path('rom-suite'), output, 'sgb1', (),
                               keep_captures=False, case_timeout=900)
            self.assertEqual(list(output.iterdir()), [])

    def test_hashes_transitive_checker_imports(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            runner = root / 'runner.py'
            checker = root / 'checker.py'
            fixture = root / 'fixture.py'
            helper = root / 'helper.py'
            unrelated = root / 'unrelated.py'
            runner.write_text('import sys\n')
            checker.write_text('from fixture import rom\n')
            fixture.write_text('from helper import rom\n')
            helper.write_text('rom = b"old"\n')
            unrelated.touch()
            with patch.object(suite, '__file__', str(runner)), patch.object(suite, 'CHECKER', checker):
                initial = suite.checker_sources()
                self.assertEqual(set(initial), {'runner.py', 'checker.py', 'fixture.py', 'helper.py'})
                unrelated.write_text('x = 2\n')
                self.assertEqual(suite.checker_sources(), initial)
                helper.write_text('rom = b"new"\n')
                self.assertNotEqual(suite.checker_sources(), initial)

    def test_requires_matching_witness_and_rom_hashes(self):
        delayed = 'uploaded-music-split-assets-settled-gain.gb'
        manifest = {'region': 'ntsc', 'files': {
            'sgb1.sfc': {'sha256': 'program'},
            'uploaded-music.gb': {'sha256': 'split-assets'},
            delayed: {'sha256': 'split-assets-after-startup'},
            'viewport.gb': {'sha256': 'viewport'},
        }}
        case = 'sgb1-uploaded-music-split-assets'
        core = ('core.so', 'core')
        report = {'model': 'sgb1', 'region': 'ntsc', 'cold_boot': 'pass',
                  'witness': 'uploaded-music-split-assets',
                  'sha256': {'sgb1.sfc': 'program', 'core.so': 'core', delayed: 'split-assets-after-startup'}}
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            path = output / f'{case}.json'
            write_complete(path, json.dumps(report))
            self.assertTrue(saved_pass(output, case, 'sgb1', core, manifest))
            for field, value in (('model', 'sgb2'), ('region', 'pal'), ('cold_boot', 'fail'),
                                 ('witness', 'viewport'), ('sha256', None),
                                 ('sha256', {'sgb1.sfc': 'program', 'core.so': 'core',
                                             'uploaded-music.gb': 'split-assets'}),
                                 ('sha256', {'sgb1.sfc': 'program', 'core.so': 'core', 'viewport.gb': 'viewport'}),
                                 ('sha256', dict(report['sha256'], **{'sgb1.sfc': 'different'}))):
                with self.subTest(field=field, value=value):
                    write_complete(path, json.dumps(dict(report, **{field: value})))
                    self.assertFalse(saved_pass(output, case, 'sgb1', core, manifest))
            path.write_text('{')
            self.assertFalse(saved_pass(output, case, 'sgb1', core, manifest))
            self.assertEqual(list(output.iterdir()), [path])

    def test_settled_gain_variant_preserves_original_score_code(self):
        original = bytearray(32768)
        original[0x100:0x104] = bytes.fromhex('c3500100')
        original[0x150:0x400] = b'\xf3' * (0x400 - 0x150)
        delayed = settled_gain_cartridge(original)
        self.assertEqual(delayed[0x100:0x104], bytes.fromhex('c3c03f00'))
        self.assertEqual(delayed[0x150:0x3FC0], original[0x150:0x3FC0])
        self.assertEqual(delayed[0x4000:], original[0x4000:])
        self.assertEqual(delayed[0x14e:0x150],
                         ((sum(delayed) - sum(delayed[0x14e:0x150])) & 0xFFFF).to_bytes(2, 'big'))
        self.assertEqual(witness_cartridge('uploaded-music-split-assets', 'sgb2'), 'uploaded-music.gb')
        original[0x3FC0] = 1
        with self.assertRaisesRegex(ValueError, 'unused ROM space'):
            settled_gain_cartridge(original)

    def test_lcd_lifecycle_report_uses_the_canonical_lcd_witness(self):
        case = 'sgb2-lcd-lifecycle'
        core = ('core.so', 'core')
        manifest = {'region': 'pal', 'files': {
            'sgb2.sfc': {'sha256': 'program'}, 'lcd-lifecycle.gb': {'sha256': 'lcd'},
        }}
        report = {'model': 'sgb2', 'region': 'pal', 'cold_boot': 'pass', 'witness': 'lcd',
                  'sha256': {'sgb2.sfc': 'program', 'core.so': 'core', 'lcd-lifecycle.gb': 'lcd'}}
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            path = output / f'{case}.json'
            write_complete(path, json.dumps(report))
            self.assertTrue(saved_pass(output, case, 'sgb2', core, manifest))
            report['sha256']['lcd-lifecycle.gb'] = 'different'
            write_complete(path, json.dumps(report))
            self.assertFalse(saved_pass(output, case, 'sgb2', core, manifest))

    def test_removes_only_interrupted_capture_directories(self):
        with tempfile.TemporaryDirectory() as name:
            output = Path(name)
            with tempfile.TemporaryDirectory(prefix='gbb-sgb-suite-', dir=output) as capture:
                path = Path(capture)
                (path / CAPTURE_MARKER).touch()
                (path / 'frame.ppm').write_text('temporary capture')
                evidence = output / 'gbb-sgb-suite-evidence'
                evidence.mkdir()
                clear_interrupted_captures(output)
                self.assertFalse(path.exists())
                self.assertTrue(evidence.exists())

    def test_merge_requires_every_shard_and_report_identity(self):
        inventory = [('sgb1', ()), ('sgb2', ())]
        core = ('core.so', 'core')
        manifest = {'region': 'ntsc', 'files': {
            'sgb1.sfc': {'sha256': 'program-one'},
            'sgb2.sfc': {'sha256': 'program-two'},
            'viewport.gb': {'sha256': 'viewport'},
        }}
        sources = {'checker.py': '0' * 64}
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            shards = []
            for index, (model, _) in enumerate(inventory, 1):
                path = root / str(index)
                path.mkdir()
                shards.append(path)
                shard = {'index': index, 'count': 2, 'inventory_cases': 2}
                case = f'{model}-viewport'
                write_complete(path / 'qualification.json', json.dumps({
                    'core_sha256': core[1], 'core_filename': core[0],
                    'manifest_sha256': 'manifest', 'scripts': sources, 'shard': shard,
                    'cases': [case], 'keep_captures': False,
                }))
                write_complete(path / 'report.json', json.dumps({
                    'shard': shard, 'manifest_sha256': 'manifest', 'core_sha256': core[1],
                    'cases': {case: True}, 'passed': 1, 'total': 1,
                }))
                write_complete(path / f'{case}.json', json.dumps({
                    'model': model, 'region': 'ntsc', 'cold_boot': 'pass', 'witness': 'viewport',
                    'sha256': {core[0]: core[1], 'viewport.gb': 'viewport',
                               f'{model}.sfc': manifest['files'][f'{model}.sfc']['sha256']},
                }))

            def merge(paths):
                return suite.merge_shards(paths, inventory, core, manifest, 'manifest')

            self.assertEqual(merge(list(reversed(shards)))['passed'], 2)
            with self.assertRaisesRegex(ValueError, 'shard inputs differ'):
                merge(shards[:1])
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                merge([shards[0], shards[0]])
            checkpoint_path = shards[1] / 'qualification.json'
            checkpoint = json.loads(checkpoint_path.read_text())
            write_complete(checkpoint_path, json.dumps(dict(checkpoint, scripts={'checker.py': '1' * 64})))
            with self.assertRaisesRegex(ValueError, 'shard inputs differ'):
                merge(shards)
            write_complete(checkpoint_path, json.dumps(checkpoint))
            (shards[1] / 'sgb2-viewport.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'mismatched evidence'):
                merge(shards)
            report_path = shards[1] / 'report.json'
            report = json.loads(report_path.read_text())
            report.update(passed=0, cases={'sgb2-viewport': False})
            write_complete(report_path, json.dumps(report))
            result = merge(shards)
            self.assertEqual(result['passed'], 1)
            self.assertFalse(result['cases']['sgb2-viewport'])


if __name__ == '__main__':
    unittest.main()
