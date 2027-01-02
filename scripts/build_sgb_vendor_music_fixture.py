#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored single-channel music banks and separate data-only asset transfers."""
import argparse
import hashlib
import struct
from pathlib import Path
from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_score_boundary_controls_fixture import (
    CASES as BOUNDARY_CONTROL_CASES, build as build_boundary_control,
)
from build_sgb_score_final_fixture import CASES as PATTERN_FINAL_CASES, build as build_final_pattern
from build_sgb_score_follow_rest_fixture import build as build_following_rest
from build_sgb_score_pending_fixture import CASES as PENDING_PATTERN_CASES, build as build_pending_pattern
from build_sgb_score_reverse_fixture import CASES as BOUNDARY_CASES, build as build_boundary


RESIDENT_CATALOG_RANGES = ((0, 16), (16, 32), (32, 48), (48, 63), (63, 64))
RESIDENT_CATALOG_CASES = tuple(
    f'resident-instruments-{kind}-{first:02x}'
    for kind in ('pitched', 'percussion') for first, _ in RESIDENT_CATALOG_RANGES
)


def resident_catalog_case(case):
    kind, start = case.removeprefix('resident-instruments-').split('-')
    first = int(start, 16)
    return kind, range(first, dict(RESIDENT_CATALOG_RANGES)[first])


def resident_catalog_fixture(case):
    kind, instruments = resident_catalog_case(case)
    score = bytearray(bank(echo=False))
    score[0x60:0xd0] = bytes(0x70)
    track = bytearray((0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96, 12, 127))
    for instrument in instruments:
        track.extend((0xFA, instrument, 0xCA) if kind == 'percussion' else (0xE0, instrument, 0x98))
    track.append(0)
    score[0x60:0x60 + len(track)] = track
    return build_cartridge((payload(((0x2B00, score),)),), ((64, b'\x41\0\0\0\1', None),))


LOW_SAMPLE_SOURCE_CASES = tuple(f'asset-low-source-{source}' for source in (0, 1, 2))
LOW_SOURCE_SAMPLE = bytes.fromhex('a3 44 66 77 ff bb 88 44 33')


def low_sample_source_fixture(case):
    source = int(case[-1])
    score = bytearray(bank(echo=False))
    score[0x60:0xd0] = bytes(0x70)
    track = bytes((
        0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96, 16, 127, 0x98,
        0xE0, 2, 0xA0, 0xE0, 10, 0xA0, 0,
    ))
    score[0x60:0x60 + len(track)] = track
    address = 0x4DB0
    uploaded = (
        (0x4B00 + 4 * source, struct.pack('<HH', address, address)),
        (0x4C5A, bytes((source, 0x8E, 0x77, 0x55, 6, 0))),
        (address, LOW_SOURCE_SAMPLE),
    )
    return build_cartridge(
        (payload(((0x2B00, score),)), payload(uploaded)),
        ((20, b'\x49', 1), (64, b'\x41\0\0\0\1', None)),
        io_writes=((), ((0x80, 0x57),)),
    )


def bank(*, fault=None, echo=True):
    data = bytearray(256)
    struct.pack_into('<3H', data, 0, 0x2B10, 0x2B14, 0x2B18)
    for index in range(3):
        table = 0x2B20 + 16*index
        track = 0x2B60 + 48*index
        struct.pack_into('<HH', data, 16+4*index, table, 0)
        struct.pack_into('<8H', data, table-0x2B00, 0, 0, track, 0, 0, 0, 0, 0)
        events = bytes((0xE0, 2 if index != 1 else 10, 0xE1, 10,
                        0xE5, 160, 0xED, 127, 0xE7, 96,
                        0xF7, 1, 32, 0, 0xF5, 4 if echo else 0, 16, 24,
                        16, 127, 0x98+index, 0x99+index, 0xA4+index,
                        1, 0xC9, 0))
        data[track-0x2B00:track-0x2B00+len(events)] = events
    if fault == 'late-opcode':
        data[0x60+22] = 0xFF
    elif fault == 'root-outside':
        struct.pack_into('<H', data, 0, 0x2C00)
    elif fault == 'root-before':
        struct.pack_into('<H', data, 0, 0x2AFF)
    elif fault == 'channel':
        struct.pack_into('<H', data, 0x20+6, 0x2B60)
    elif fault == 'zero-tempo':
        data[0x69] = 0
    elif fault == 'instrument':
        data[0x61] = 9
    elif fault == 'filter':
        data[0x6D] = 4
    elif fault == 'pan':
        data[0x63] = 21
    elif fault == 'truncated':
        data = data[:0x6C]
    elif fault is not None:
        raise ValueError('unknown score fault')
    return bytes(data)


def payload(chunks, entry=0x0400):
    result = b''.join(struct.pack('<HH', len(data), address)+data for address, data in chunks)
    result += struct.pack('<HH', 0, entry)
    if len(result) > 4096:
        raise ValueError('physical transfer bound')
    return result+bytes(4096-len(result))


WIDE_CROSS_FOUR_CASE = 'patterns-326-counted-cross-four'
WIDE_CROSS_FOUR_INVALID_CASE = 'patterns-326-counted-cross-four-operand'
WIDE_CROSS_FULL_CASE = 'patterns-356-counted-cross-full'
WIDE_CROSS_FULL_INVALID_CASE = 'patterns-356-counted-cross-full-operand'
WIDE_CROSS_COMPACT_CASE = 'patterns-314-counted-cross-compact'
WIDE_CROSS_COMPACT_INVALID_CASE = 'patterns-314-counted-cross-compact-operand'
WIDE_CROSS_READ_BUDGET_CASE = 'patterns-374-counted-cross-budget'
WIDE_CROSS_EXTENDED_CASE = 'patterns-322-counted-cross-extended'
WIDE_CROSS_EXTENDED_INVALID_CASE = 'patterns-322-counted-cross-extended-operand'
WIDE_CROSS_FULL_PLANE_CASE = 'patterns-384-counted-cross-full-plane'
WIDE_CROSS_VERBOSE_CASE = 'patterns-384-counted-cross-verbose'
WIDE_CROSS_SHORT_PRELUDE = 128
WIDE_CROSS_SHORT_CASE = 'patterns-202-counted-cross-short'
WIDE_CROSS_SHORT_INVALID_CASE = 'patterns-202-counted-cross-short-operand'
WIDE_CROSS_LIMIT_CASE = 'patterns-2050-counted-cross-limit'
WIDE_CROSS_SHORT_COUNTS = {WIDE_CROSS_SHORT_CASE: 36, WIDE_CROSS_SHORT_INVALID_CASE: 36,
                           WIDE_CROSS_LIMIT_CASE: 960}
WIDE_CROSS_LARGE_COUNTS = {
    'patterns-458-counted-cross-100': 100,
    'patterns-514-counted-cross-128': 128,
    'patterns-658-counted-cross-200': 200,
    'patterns-768-counted-cross-255': 255,
    'patterns-770-counted-cross-256': 256,
    'patterns-898-counted-cross-320': 320,
    'patterns-898-counted-cross-320-upper-odd': 320,
    'patterns-1538-counted-cross-640': 640,
    'patterns-2050-counted-cross-896': 896,
}
WIDE_CROSS_LARGE_INVALID_CASE = 'patterns-768-counted-cross-255-operand'
REPEAT_WIDTH_CASES = {
    'repeat-width-finite-127': (0x7F, 0),
    'repeat-width-finite-128': (0x80, 0),
    'repeat-width-finite-58-late': (58, 140),
    'repeat-width-loop-129': (0x81, 0),
    'repeat-width-loop-130': (0x82, 0),
    'repeat-width-loop-255': (0xFF, 0),
}
COMPACT_REPEAT_PRELUDE = 256
COMPACT_REPEAT_COUNT = 28
EXTENDED_REPEAT_COUNT = 32
FULL_PLANE_REPEAT_COUNT = 63
CROSSING_REPEAT_COUNTS = {WIDE_CROSS_FOUR_CASE: 3, WIDE_CROSS_FOUR_INVALID_CASE: 3,
                          WIDE_CROSS_FULL_CASE: 18, WIDE_CROSS_FULL_INVALID_CASE: 18,
                          WIDE_CROSS_COMPACT_CASE: COMPACT_REPEAT_COUNT,
                          WIDE_CROSS_COMPACT_INVALID_CASE: COMPACT_REPEAT_COUNT,
                          WIDE_CROSS_READ_BUDGET_CASE: 27,
                          WIDE_CROSS_EXTENDED_CASE: EXTENDED_REPEAT_COUNT,
                          WIDE_CROSS_EXTENDED_INVALID_CASE: EXTENDED_REPEAT_COUNT,
                          WIDE_CROSS_FULL_PLANE_CASE: FULL_PLANE_REPEAT_COUNT,
                          WIDE_CROSS_VERBOSE_CASE: FULL_PLANE_REPEAT_COUNT,
                          WIDE_CROSS_LARGE_INVALID_CASE: 255, **WIDE_CROSS_LARGE_COUNTS, **WIDE_CROSS_SHORT_COUNTS}
LONG_SCORE_CASES = {'patterns-64': (64, 1), 'patterns-65': (65, 1), 'patterns-80': (80, 1),
                    'patterns-81': (81, 1), 'patterns-112': (112, 1),
                    'patterns-128': (128, 1), 'patterns-129-limit': (129, 1),
                    'patterns-255': (255, 1), 'patterns-256-limit': (256, 1),
                    'patterns-384': (384, 1), 'patterns-512': (512, 1),
                    'patterns-384-late-loop': (384, 1),
                    'patterns-384-suffix-loop': (384, 1),
                    'patterns-384-odd-loop': (384, 1),
                    'patterns-384-odd-target': (384, 1),
                    'patterns-384-empty-loop': (384, 1),
                    'patterns-384-untimed-loop': (384, 1),
                    'patterns-320-counted': (320, 1),
                    'patterns-320-counted-odd': (320, 1),
                    'patterns-322-counted-twice': (322, 1),
                    'patterns-322-counted-cross-segment': (322, 1),
                    'patterns-322-counted-cross-two': (322, 1),
                    'patterns-322-counted-cross-offset': (322, 1),
                    'patterns-322-counted-cross-command': (322, 1),
                    'patterns-322-counted-cross-operand': (322, 1),
                    'patterns-322-counted-cross-before': (322, 1),
                    'patterns-322-counted-then-loop': (322, 1),
                    'patterns-322-counted-then-cross-loop': (322, 1),
                    'patterns-322-counted-then-offset-loop': (322, 1),
                    'patterns-322-counted-then-odd-loop': (322, 1),
                    'patterns-324-counted-cross-three': (324, 1),
                    WIDE_CROSS_FOUR_CASE: (326, 1), WIDE_CROSS_FOUR_INVALID_CASE: (326, 1),
                    WIDE_CROSS_FULL_CASE: (356, 1), WIDE_CROSS_FULL_INVALID_CASE: (356, 1),
                    WIDE_CROSS_COMPACT_CASE: (314, 1), WIDE_CROSS_COMPACT_INVALID_CASE: (314, 1),
                    WIDE_CROSS_READ_BUDGET_CASE: (374, 1),
                    WIDE_CROSS_EXTENDED_CASE: (322, 1), WIDE_CROSS_EXTENDED_INVALID_CASE: (322, 1),
                    WIDE_CROSS_FULL_PLANE_CASE: (384, 1), WIDE_CROSS_VERBOSE_CASE: (384, 1),
                    **{case: (258 + count * 2, 1) for case, count in WIDE_CROSS_LARGE_COUNTS.items()},
                    WIDE_CROSS_LARGE_INVALID_CASE: (768, 1),
                    'patterns-326-counted-history-reset': (326, 1),
                    'patterns-255-late-loop': (255, 1),
                    'patterns-late-loop': (112, 1),
                    'notes-128': (1, 128), 'notes-129': (1, 129), 'notes-255': (1, 255),
                    'notes-256': (1, 256), 'notes-upper-tie': (1, 147),
                    'notes-page-tie': (1, 270), 'notes-1024': (1, 1024),
                    'notes-1025': (1, 1025), 'notes-1280-tie': (1, 1280),
                    'notes-1281-limit': (1, 1281), 'notes-1408-tie': (1, 1408),
                    'notes-1409-limit': (1, 1409), 'notes-1536-tie': (1, 1536),
                    'notes-1537-limit': (1, 1537), 'notes-1920-tie': (1, 1920),
                    'notes-1921-limit': (1, 1921), 'notes-1921-edge-tie': (1, 1921),
                    'notes-1922-late-tie': (1, 1922), 'notes-page-loop': (2, 256),
                    'notes-4095': (1, 4095), 'notes-4095-tie': (1, 4095),
                    'notes-4096-limit': (1, 4096), 'notes-7800': (1, 7800),
                    'notes-4097-edge-tie': (1, 4097), 'notes-4098-late-tie': (1, 4098),
                    'notes-8200-read-limit': (1, 8200), 'notes-16400-read-limit': (1, 16400),
                    'notes-16656-read-limit': (1, 16656),
                    'notes-call-read-limit': (1, 2082 * 26),
                    'notes-wide-call-tie': (1, 4105), 'notes-call-loop': (1, 66),
                    **{case: (2 + prelude, 1) for case, (_, prelude) in REPEAT_WIDTH_CASES.items()}}
LONG_SCORE_TIES = {'notes-upper-tie': (128, 129, 135, 136),
                   'notes-page-tie': (255, 256, 257, 263, 264),
                   'notes-1280-tie': (1024, 1025, 1031, 1032, 1275, 1276),
                   'notes-1408-tie': (1280, 1281, 1287, 1288, 1406, 1407),
                   'notes-1536-tie': (1408, 1409, 1415, 1416, 1534, 1535),
                   'notes-1920-tie': (1536, 1537, 1543, 1544, 1918, 1919),
                   'notes-1921-edge-tie': (1920,), 'notes-1922-late-tie': (1921,),
                   'notes-4097-edge-tie': (4096,), 'notes-4098-late-tie': (4097,),
                   'notes-wide-call-tie': (4098, 4100, 4102, 4103),
                   # Exercise both sides of each RAM span boundary and more
                   # late ties than a 32-entry sparse overflow could hold.
                   'notes-4095-tie': tuple(sorted({
                       895, 896, 897, 1535, 1536, 1537, 1791, 1792, 1793, 1919, 1920, 1921,
                       2047, 2048, 2049, 3071, 3072, 3073,
                       3711, 3712, 3713, 3839, 3840, 3841, 4094, *range(2100, 2400, 7),
                   }))}
WIDE_SCORE_CASES = ('notes-4096-limit', 'notes-7800', 'notes-4097-edge-tie',
                    'notes-4098-late-tie', 'notes-8200-read-limit', 'notes-wide-call-tie',
                    'notes-16656-read-limit')
MAX_COUNT_SCORE_CASES = ('notes-4095', 'notes-4095-tie', *WIDE_SCORE_CASES)
LONG_SCORE_TEMPOS = {'notes-4095-tie': 128}
FAST_LONG_SCORE_CASES = ('notes-1280-tie', 'notes-1281-limit', 'notes-1408-tie', 'notes-1409-limit',
                         'notes-1536-tie', 'notes-1537-limit', 'notes-1920-tie', 'notes-1921-limit',
                         'notes-1921-edge-tie', 'notes-1922-late-tie', *MAX_COUNT_SCORE_CASES)
# The repeated body consumes 49,349 event reads. The other 59 go to
# selection, the channel table, setup, the call and completed returns.
LONG_SCORE_REJECTIONS = {'notes-call-read-limit': 49349,
                         'patterns-384-odd-target': 384, 'patterns-384-untimed-loop': 384,
                         'patterns-320-counted-odd': 320,
                         'patterns-322-counted-cross-command': 326, 'patterns-322-counted-cross-operand': 326,
                         'patterns-322-counted-cross-before': 326,
                         'patterns-322-counted-then-odd-loop': 326, WIDE_CROSS_FOUR_INVALID_CASE: 334,
                         WIDE_CROSS_FULL_INVALID_CASE: 394, WIDE_CROSS_COMPACT_INVALID_CASE: 372,
                         WIDE_CROSS_EXTENDED_INVALID_CASE: 388, WIDE_CROSS_LARGE_INVALID_CASE: 1280}
LONG_SCORE_CALL_BODY_NOTES = {'notes-8200-read-limit': 2050, 'notes-16400-read-limit': 2050,
                              'notes-16656-read-limit': 2082, 'notes-call-read-limit': 2082}
CALL_LOOP_PITCHES = (1068,) + (1132,) * 64 + (2140,)
WIDE_PHRASE_LOOP_CASES = ('patterns-384-late-loop', 'patterns-384-suffix-loop')
PHRASE_LOOP_CASES = ('patterns-late-loop', 'patterns-255-late-loop', *WIDE_PHRASE_LOOP_CASES)
PHRASE_LOOP_REJECTIONS = ('patterns-384-odd-target', 'patterns-384-untimed-loop')
PHRASE_EMPTY_STOP_CASES = ('patterns-384-empty-loop', 'patterns-384-odd-loop')
WIDE_SEQUENTIAL_COUNTED_CASE = 'patterns-322-counted-twice'
WIDE_CROSS_COUNTED_CASE = 'patterns-322-counted-cross-segment'
WIDE_CROSS_TWO_CASE = 'patterns-322-counted-cross-two'
WIDE_CROSS_OFFSET_CASE = 'patterns-322-counted-cross-offset'
WIDE_CROSS_TARGETS = {WIDE_CROSS_OFFSET_CASE: 2, 'patterns-322-counted-cross-command': 4,
                      'patterns-322-counted-cross-operand': 6, 'patterns-322-counted-cross-before': -2}
WIDE_COUNTED_THEN_LOOP_CASE = 'patterns-322-counted-then-loop'
WIDE_COUNTED_THEN_CROSS_LOOP_CASE = 'patterns-322-counted-then-cross-loop'
WIDE_COUNTED_THEN_OFFSET_LOOP_CASE = 'patterns-322-counted-then-offset-loop'
WIDE_CROSS_THREE_CASE = 'patterns-324-counted-cross-three'
WIDE_HISTORY_RESET_CASE = 'patterns-326-counted-history-reset'
WIDE_COUNTED_CASES = ('patterns-320-counted', 'patterns-320-counted-odd', WIDE_SEQUENTIAL_COUNTED_CASE,
                      WIDE_CROSS_COUNTED_CASE, WIDE_CROSS_TWO_CASE, *WIDE_CROSS_TARGETS,
                      WIDE_COUNTED_THEN_LOOP_CASE,
                      WIDE_COUNTED_THEN_CROSS_LOOP_CASE, WIDE_COUNTED_THEN_OFFSET_LOOP_CASE,
                      'patterns-322-counted-then-odd-loop', WIDE_CROSS_THREE_CASE,
                      WIDE_CROSS_FOUR_CASE, WIDE_CROSS_FOUR_INVALID_CASE,
                      WIDE_CROSS_FULL_CASE, WIDE_CROSS_FULL_INVALID_CASE,
                      WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_COMPACT_INVALID_CASE, WIDE_CROSS_READ_BUDGET_CASE,
                      WIDE_HISTORY_RESET_CASE, WIDE_CROSS_EXTENDED_CASE, WIDE_CROSS_EXTENDED_INVALID_CASE,
                      WIDE_CROSS_FULL_PLANE_CASE, WIDE_CROSS_VERBOSE_CASE,
                      *WIDE_CROSS_LARGE_COUNTS, WIDE_CROSS_LARGE_INVALID_CASE)
EMPTY_CHANNEL_CASES = ('empty-channels-none', 'empty-channels-head',
                       'empty-channels-middle', 'empty-channels-tail', 'empty-channels-head-unreachable',
                       'empty-channels-middle-unreachable', 'empty-channels-none-reachable')


def phrase_loop_intro(case):
    # Suffix cases use two rests, empty tables or setup-only patterns.
    # Keep the existing odd target fixture unchanged.
    return LONG_SCORE_CASES[case][0] - (3 if case == 'patterns-384-suffix-loop'
                                       or case in PHRASE_EMPTY_STOP_CASES
                                       or case in PHRASE_LOOP_REJECTIONS else 1)

LEGACY_SCORE_SAMPLE_CASES = {
    'score-only-legacy': ('legacy-assets-and-score', 'score', 'play'),
    'score-only-legacy-overlap': ('legacy-assets-and-score', 'score', 'overlapping-extension', 'play'),
    'score-only-legacy-replaced-brr': ('legacy-assets-and-score', 'score', 'overlapping-valid-brr', 'play'),
}
SCORE_ASSET_ORDERS = {
    'score-only-before-play': ('assets-and-score', 'score', 'play'),
    'score-only-after-play': ('assets-and-score', 'play', 'score', 'play'),
    'score-with-instrument': ('assets-and-score', 'score-and-instrument', 'play'),
    'score-with-sample-patch': ('assets-and-score', 'score-and-sample-patch', 'play'),
    'score-with-live-sample-patch': ('assets-and-score', 'play', 'score-and-sample-patch', 'play'),
    'score-with-patch-and-instrument': ('assets-and-score', 'sample-patch-score-instrument', 'play'),
    **LEGACY_SCORE_SAMPLE_CASES,
}
BRR_FLAG_CASES = {
    'brr-end-loop': ('score-and-looping-sample', 'play'),
    'brr-nonterminal-loop': ('score-and-looping-sample-with-early-loop-bit', 'play'),
    'brr-nonterminal-loop-invalid': ('score-and-truncated-sample-with-early-loop-bit', 'play'),
}
BRR_SPLIT_CASES = {
    'brr-split-loop': ('score-and-disjoint-intro-and-loop', 'play'),
    'brr-split-loop-gap-invalid': ('score-with-loop-pointer-in-gap', 'play'),
    'brr-split-loop-short-invalid': ('score-with-truncated-disjoint-loop', 'play'),
}
BRR_ALTERNATE_LOOP_CASES = {
    'brr-loop-forward': ('score-with-later-loop-block', 'play'),
    'brr-loop-backward': ('score-with-earlier-loop-block', 'play'),
    'brr-loop-tail-once': ('score-with-alternate-one-shot-tail', 'play'),
    'brr-loop-tail-invalid': ('score-with-truncated-alternate-tail', 'play'),
    'brr-loop-legacy-range': ('score-with-alternate-loop-in-legacy-range', 'play'),
}
APPENDED_SAMPLE_CASES = {
    'sample-append-before-play': ('assets-and-score', 'score-and-new-sample', 'play'),
    'sample-append-live': ('assets-and-score', 'play', 'score-and-new-sample', 'play'),
    'sample-append-and-patch': ('assets-and-score', 'play', 'score-new-sample-and-patch', 'play'),
    'sample-append-overlap': ('assets-and-score', 'play', 'score-and-partial-overlap', 'play'),
    'sample-append-malformed': ('assets-and-score', 'play', 'malformed-update', 'play'),
}


def appended_sample_fixture(case):
    first, second = 0x7200, 0x6300
    score = bytearray(bank(echo=False))
    notes = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127,
                   0xE7, 96, 16, 127, 0x98, 0xE0, 10, 0x99, 0xE0, 2, 0xA4, 0))
    score[0x60:0x90] = notes.ljust(48, b'\0')
    prior = ((0x2B00, bank(echo=False)), (0x4B10, struct.pack('<HH', first, first)),
             (0x4C3C, bytes((4, 0x8F, 0x6F, 0x40, 6, 0))), (first, INITIAL_BRR))
    addition = ((0x2B00, score), (0x4B14, struct.pack('<HH', second, second)),
                (0x4C6C, bytes((5, 0x8E, 0xAF, 0x60, 6, 0))), (second, REPLACEMENT_BRR))
    if case == 'sample-append-and-patch':
        addition += ((first + 1, bytes.fromhex('55443322eeddbbaa')),)
    if case == 'sample-append-overlap':
        addition += ((first + 1, REPLACEMENT_BRR),)
    if case == 'sample-append-malformed':
        # A nonempty next block would extend beyond the captured screen.
        update = b''.join(struct.pack('<HH', len(data), address) + data for address, data in addition)
        update = (update + struct.pack('<HH', 4096, first + 1)).ljust(4096, b'\0')
    else:
        update = payload(addition)
    play = (96, bytes((0x41, 0, 0, 0, 1)), None)
    marker = ((0x80, 0x57),)
    commands = () if case == 'sample-append-before-play' else (play,)
    markers = (marker,) * len(commands)
    return build_cartridge((payload(prior), update), commands + ((30, b'\x49', 1), play),
                           lead_frames=4, io_writes=markers + ((), marker))


def brr_split_samples(case):
    intro = bytes((0xA3,)) + bytes(8)
    loop = bytes((0xA0,)) + INITIAL_BRR[1:] + REPLACEMENT_BRR
    if case == 'brr-split-loop-short-invalid':
        loop = loop[:-1]
    return loop, intro


def brr_split_fixture(case):
    source = 0x7200
    loop_address = 0x6300 if case != 'brr-split-loop-gap-invalid' else 0x6312
    catalog = ((0x4B10, struct.pack('<HH', source, loop_address)),
               (0x4C3C, bytes((4, 0x8F, 0x6F, 0x40, 6, 0))))
    loop, intro = brr_split_samples(case)
    screens = (payload(((0x2B00, bank(echo=False)), *catalog, (0x6300, loop), (source, intro))),)
    return build_cartridge(screens, ((85, b'\x41\x00\x00\x00\x01', None),),
                           io_writes=(((0x80, 0x57),),))


def brr_alternate_loop_sample(case):
    base = 0x3B00 if case == 'brr-loop-legacy-range' else 0x7200
    intro = bytes((0xA3,)) + bytes(8)
    loop = bytes((0xA0,)) + INITIAL_BRR[1:] + REPLACEMENT_BRR
    if case == 'brr-loop-backward':
        return base, base + len(loop), base, loop + intro
    if case == 'brr-loop-tail-once':
        # Give the one-shot branch time to rise out of the DSP attack
        # and stay audible even on the highest test note.
        block = bytes.fromhex('b0771199ff771199ff')
        loop = block * 15 + bytes((0xB1,)) + block[1:]
    elif case == 'brr-loop-tail-invalid':
        loop = loop[:-1]
    return base, base, base + 18, intro + bytes(9) + loop


def brr_alternate_loop_fixture(case):
    base, start, loop, sample = brr_alternate_loop_sample(case)
    screens = (payload(((0x2B00, bank(echo=False)),
                        (0x4B10, struct.pack('<HH', start, loop)),
                        (0x4C3C, bytes((4, 0x8F, 0x6F, 0x40, 6, 0))),
                        (base, sample))),)
    return build_cartridge(screens, ((85, b'\x41\x00\x00\x00\x01', None),),
                           io_writes=(((0x80, 0x57),),))


def brr_flags_fixture(case):
    source = 0x7200
    loop = source + 9
    catalog = ((0x4B10, struct.pack('<HH', source, loop)),
               (0x4C3C, bytes((4, 0x8F, 0x6F, 0x40, 6, 0))))
    sample = brr_flags_sample(case)
    screens = (payload(((0x2B00, bank(echo=False)), *catalog, (source, sample))),)
    return build_cartridge(screens, ((85, b'\x41\x00\x00\x00\x01', None),),
                           io_writes=(((0x80, 0x57),),))


def brr_flags_sample(case):
    first = bytes((0xA0 if case == 'brr-end-loop' else 0xA2,)) + INITIAL_BRR[1:]
    return first if case.endswith('-invalid') else first + REPLACEMENT_BRR


def score_asset_fixture(case):
    if case not in SCORE_ASSET_ORDERS:
        raise ValueError('unknown score asset case')
    legacy = case.startswith('score-only-legacy')
    source = 0x3B00 if legacy else 0x7200
    catalog = ((0x4B10, struct.pack('<HH', source, source)),
               (0x4C3C, bytes((4, 0x8F, 0x6F, 0x40, 6, 0))))
    patch_and_instrument = case == 'score-with-patch-and-instrument'
    samples = ((source, INITIAL_BRR),)
    if patch_and_instrument:
        samples = ((0x6300, INITIAL_BRR), *samples)
    opening = payload(((0x2B00, bank(echo=False)), *catalog, *samples))
    score = bytearray(bank(echo=False))
    score[0x60 + 22] = 0x9A
    # Fill the score partition up to the legacy sample, then overwrite it
    # with a contiguous score extension on the following transfer.
    replaced_brr = case == 'score-only-legacy-replaced-brr'
    overlap = case == 'score-only-legacy-overlap' or replaced_brr
    if overlap:
        score.extend(bytes(0xFF8 - len(score)))
    replacement = ((0x2B00, score),)
    if case == 'score-with-instrument' or patch_and_instrument:
        replacement += ((0x4C3C, bytes((4, 0x8E, 0xAF, 0x60, 4, 0))),)
    if case in ('score-with-sample-patch', 'score-with-live-sample-patch'):
        replacement += ((source + 1, REPLACEMENT_BRR[1:]),)
    if patch_and_instrument:
        replacement = ((source + 1, REPLACEMENT_BRR[1:]), *replacement)
    screens = (opening, payload(replacement))
    play = bytes((0x41, 0, 0, 0, 1))
    commands = [(18, b'\x49', 1)]
    if case in ('score-only-after-play', 'score-with-live-sample-patch'):
        commands = [(96, play, None), (32, b'\x49', 1)]
    if overlap:
        tail = bytes(8) + REPLACEMENT_BRR if replaced_brr else bytes(24)
        screens += (payload(((0x3AF8, tail),)),)
        commands.append((18, b'\x49', 2))
    commands.append((96, play, None))
    markers = tuple(((0x80, 0x57),) if packet == play else () for _, packet, _ in commands)
    return build_cartridge(screens, commands, io_writes=markers)


ECHO_RESIZE_FOLLOW = {
    'send': (0xF5, 0x08, 0x18, 0x38),
    'inhibit': (0xF6,),
    'feedback': (0xF7, 4, 16, 0),
    'resize': (0xF7, 1, 16, 0),
    'fade': (0xF8, 24, 0x48, 0x90),
}
ECHO_RESIZE_CHAINS = {
    'shrink': ((4, 32), (1, 64)),
    'grow': ((1, 32), (4, 64)),
    'return': ((4, 32), (3, 64)),
    'same-delay': ((4, 32), (4, 64)),
    'feedback-only': ((3, 16), (3, 64)),
    'three-setups': ((4, 32), (1, 16), (2, 64)),
    'call-return': ((4, 32), (1, 16), (2, 64)),
    'six-setups': ((4, 32), (1, 16), (2, 20), (3, 24), (1, 28), (2, 64)),
    'three-longer-sum': ((4, 32), (3, 16), (1, 64)),
    'three-same-sum': ((1, 32), (3, 16), (1, 64)),
    'six-same-end': ((4, 32), (1, 16), (2, 20), (3, 24), (2, 28), (1, 64)),
    'ordered-holdout': ((4, 32), (2, 16), (3, 24), (1, 64)),
    'permuted-holdout': ((4, 32), (3, 16), (2, 24), (1, 64)),
    'zero-holdout': ((4, 32), (0, 16), (3, 24), (1, 64)),
    'wide-guard': ((7, 32), (8, 16), (7, 20), (8, 24), (7, 28), (1, 64)),
    'shared-voices': ((4, 32), (1, 64)),
    'shared-voices-return': ((4, 32), (1, 16), (3, 64)),
}
CALL_RESIZE_CHAINS = ('call-return', 'six-setups', 'six-same-end',
                      'ordered-holdout', 'permuted-holdout', 'zero-holdout', 'wide-guard')
PEER_RESIZE_CHAINS = ('shared-voices', 'shared-voices-return')
ECHO_CHAIN_PLAYBACK_CASES = ('echo-chain-six-setups', 'echo-chain-shared-voices-return', 'echo-delay-zero')
ECHO_PRELOAD_SIZE = 0x4400
ECHO_HIGH_PRELOAD_SIZE = 0x6E00
ECHO_FALLBACK_PRELOAD_SIZE = 0x7900
ECHO_PRELOAD_MARKER = bytes.fromhex('a3445566778899aabb')
ECHO_PRELOAD_CASES = {
    'echo-preload-replay': (ECHO_PRELOAD_SIZE, 11, 64),
    'echo-preload-fallback': (ECHO_HIGH_PRELOAD_SIZE, 6, 96),
    'echo-preload-fallback-rapid': (ECHO_FALLBACK_PRELOAD_SIZE, 4, 64),
    'echo-preload-fallback-56': (ECHO_FALLBACK_PRELOAD_SIZE, 4, 56),
    'echo-preload-fallback-48': (ECHO_FALLBACK_PRELOAD_SIZE, 4, 48),
    'echo-preload-near-capacity-40': (0x9FB0, 1, 40),
    'echo-preload-full-capacity-40': (0xA150, 1, 40),
}
RAPID_FALLBACK_ECHO_CASES = ('echo-preload-fallback-rapid', 'echo-preload-fallback-56',
                            'echo-preload-fallback-48', 'echo-preload-near-capacity-40',
                            'echo-preload-full-capacity-40')


def compound_echo_score(case, *, old_delay=1, new_delay=2, follow=None, hold=7, filter_id=0,
                        replay_after=None, preload_size=0, reject_before_play=False,
                        preload_catalog=False, setup_chain=(), setup_call=False, setup_peer=False,
                        first_chord=16, solo=False, tail_ticks=None, continuation=None):
    send = (0xF5, 0x04, 0x30, 0x28)
    assign = (0xF5, 0x0C, 0x40, 0x68)
    fade = (0xF8, 24, 0x48, 0x90)
    off = (0xF6,)
    resize = tuple(byte for delay, feedback in (setup_chain or ((new_delay, 64),))
                   for byte in (0xF7, delay, feedback, filter_id))
    peer_setup = ()
    if setup_peer:
        # A change in the higher voice is due on the same chord.
        resize, peer_setup = resize[:-4], resize[-4:]
    score = bytearray(bank(echo=False))
    if setup_call:
        # Enter a finite subroutine containing all but the last setup.
        # Its return must preserve the order of the due F7 commands.
        target = 0x2B00 + len(score)
        score.extend((*resize[:-4], 0))
        resize = (0xEF, target & 0xFF, target >> 8, 1, *resize[-4:])
    initial = fade if case == 'active-fade-send' else ()
    commands = {'send': send, 'assign': assign, 'fade': fade, 'off': off,
                'resize': resize, 'feedback': resize}
    due = tuple(byte for command in case.removeprefix('active-fade-').split('-')
                for byte in commands[command])
    if not solo:
        struct.pack_into('<H', score, 0x26, 0x2B90)
    # Shorten the second chord to make the follow-up due during the resize.
    length = hold if follow is not None else 32
    third = (*ECHO_RESIZE_FOLLOW[follow], 32, 0x9A) if follow is not None else (0x9A,)
    peer_third = (32, 0xA2) if follow is not None else (0xA2,)
    if tail_ticks is not None:
        length, last = tail_ticks
        third, peer_third = (last, 0x9A), (last, 0xA2)
    owner = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                   0xF7, old_delay, 32, 0, 0xF5, 0x0C, 0x20, 0xE8, *initial,
                   first_chord, 127, 0x98, *due, length, 127,
                   {None: 0x99, 'tie': 0xC8, 'rest': 0xC9}[continuation], *third, 0))
    peer = bytes((0xE0, 2, 0xE1, 20, 0xED, 127, first_chord, 127, 0xA0, *peer_setup,
                  length, 127, 0xA1, *peer_third, 0))
    if len(owner) > 48:
        raise ValueError('compound echo fixture overlaps the second track')
    score[0x60:0x90] = owner.ljust(48, b'\0')
    if not solo:
        score[0x90:0xC0] = peer.ljust(48, b'\0')
    play = bytes((0x41, 0, 0, 0, 1))
    score_blocks = ((0x2B00, bytes(score)),)
    if preload_catalog:
        source = 0x4DB0 + preload_size - len(ECHO_PRELOAD_MARKER)
        score_blocks += ((0x4B10, struct.pack('<HH', source, source)),
                         (0x4C3C, bytes((4, 0x8F, 0x6F, 0x40, 6, 0))))
    chunks = [payload(score_blocks)]
    commands = []
    if preload_size:
        # A nonzero marker at an unaligned sample end makes writes into
        # the occupied part of a cache page observable.
        samples = bytes(preload_size - len(ECHO_PRELOAD_MARKER)) + ECHO_PRELOAD_MARKER
        sample_blocks = [(0x4DB0 + offset, samples[offset:offset + 0xFF8])
                         for offset in range(0, len(samples), 0xFF8)]
        if len(sample_blocks) + 1 + (replay_after is not None) + reject_before_play > 12:
            # Share the final transfer with the score when an extra
            # screen would exceed the cartridge author's command limit.
            chunks = [payload((sample_blocks.pop(), *score_blocks))]
        chunks[:0] = [payload((block,)) for block in sample_blocks]
        commands.extend((16, bytes((0x49,)), index) for index in range(1, len(chunks)))
    if reject_before_play:
        # Valid transport framing, but too short to admit as a score.
        rejected = ((0x2B00, b'\x01'),)
        if preload_catalog:
            # Stage an extra directory slot before the truncated score.
            rejected = ((0x4B14, struct.pack('<HH', 0x8888, 0x8888)), *rejected)
        commands.append((6, b'\x49', len(chunks)))
        chunks.append(payload(rejected))
    commands.append((96, play, None))
    if replay_after is not None:
        commands.append((replay_after, play, None))
    return build_cartridge(chunks, commands)


def wide_counted_layout(patterns, *, odd=False, sequential=False, cross_segment=False,
                        second_count=1, cross_offset=0, terminal=False, odd_terminal=False,
                        three=False, base=0x2B00, tempo=96, duration=3):
    # Each call to the two-pattern repeat should end before the final note.
    # Keep the original one-repeat fixture layout. The sequential fixture
    # needs six extra words for two branches, a final note and termination.
    endings = 16 if three else 8 if terminal else 12 if sequential else 10
    score = bytearray(0x20 + patterns * 2 + endings)
    struct.pack_into('<H', score, 0, base + 0x20)
    tables = []
    pitches = (0x98, 0x9C, 0xA1, 0xA2, 0xA3, 0xA4) if sequential else (0x98, 0x9C, 0xA1, 0xA2)
    if terminal:
        pitches = pitches[:-1]
    if three:
        pitches += (0xA5, 0xA6)
    for pitch in pitches:
        table = len(score)
        score.extend(bytes(16))
        struct.pack_into('<H', score, table + 4, base + len(score))
        score.extend((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, tempo, duration, 127, pitch, 0))
        tables.append(base + table)
    prelude = patterns - (6 if three else 4 if sequential else 2)
    for index in range(prelude):
        struct.pack_into('<H', score, 0x20 + 2 * index, tables[0])
    target = 0x20 + 2 * prelude
    words = (*tables[1:3], 2, base + target + int(odd), tables[3], 0)
    if sequential:
        second_target = base + target + (int(odd_terminal) + cross_offset if cross_segment else 8)
        if terminal:
            words = (*words[:4], *tables[3:5], 0xFF, second_target)
        else:
            words = (*words[:4], *tables[3:5], second_count, second_target, tables[5], 0)
    if three:
        words = (*words[:8], *tables[5:7], 3, base + target + 2, tables[7], 0)
    struct.pack_into('<' + 'H' * len(words), score, target, *words)
    return score


def wide_counted_score(patterns, *, terminal=False, **options):
    score = wide_counted_layout(patterns, terminal=terminal, **options)
    chunks = (payload(((0x2B00, score),)),)
    request = (35, b'\x41\0\0\0\1', None)
    if not terminal:
        return build_cartridge(chunks, (request,))
    waits = ((128, None, None),) * 5
    stop = (128, b'\x41\0\0\0\x80', None)
    writes = ((), *(((0x80, index),) for index in range(1, len(waits) + 1)), ())
    return build_cartridge(chunks, (request, *waits, stop), io_writes=writes)


def wide_counted_history_reset():
    # One upload and two selections leave the old parser RAM in place. The
    # second selection rejects a target preceding its first admitted repeat.
    score = wide_counted_layout(322, sequential=True, tempo=192, duration=1)
    probe_base = 0x2B00 + len(score)
    score.extend(wide_counted_layout(326, sequential=True, cross_segment=True,
                                    second_count=2, cross_offset=-6, base=probe_base))
    struct.pack_into('<H', score, 2, probe_base + 0x20)
    commands = ((35, b'\x41\0\0\0\1', None), (128, None, None), (128, None, None),
                (128, b'\x41\0\0\0\2', None))
    return build_cartridge((payload(((0x2B00, score),)),), commands,
                           io_writes=((), ((0x80, 1),), ((0x80, 2),), ()))


def empty_channel_score(case):
    # The first score can terminate early. The second request checks
    # that the driver and its samples remain usable after termination.
    score = bytearray(0xB0)
    struct.pack_into('<2H', score, 0, 0x2B10, 0x2B1A)
    tables = [0x2B20, 0x2B30, 0x2B40]
    position = {'empty-channels-head': 0, 'empty-channels-middle': 1,
                'empty-channels-tail': 3}.get(case.removesuffix('-unreachable'))
    if position is not None:
        tables.insert(position, 0x2B50)
    struct.pack_into('<' + 'H' * (len(tables) + 1), score, 0x10, *tables, 0)
    struct.pack_into('<2H', score, 0x1A, 0x2B60, 0)
    for table, track, pitch in ((0x20, 0x70, 0x98), (0x30, 0x80, 0x9C),
                                (0x40, 0x90, 0xA1), (0x60, 0xA0, 0xA2)):
        struct.pack_into('<H', score, table + 4, 0x2B00 + track)
        score[track:track + 14] = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, 96,
                                          12, 127, pitch, 0))
    if case.endswith(('-unreachable', '-reachable')):
        score[0x81] = 0x40    # Outside the built-in catalog, with no uploaded descriptor.
    return build_cartridge((payload(((0x2B00, score),)),),
                           ((35, b'\x41\0\0\0\1', None), (105, b'\x41\0\0\0\2', None)))


def cross_four_counted_score(case, *, pitch_control=False):
    base = 0x2B00
    upper = case.endswith('-upper-odd')
    phrase_start = 0x1001 if upper else 0x20
    compact_cases = (WIDE_CROSS_COMPACT_CASE, WIDE_CROSS_COMPACT_INVALID_CASE,
                     WIDE_CROSS_EXTENDED_CASE, WIDE_CROSS_EXTENDED_INVALID_CASE, WIDE_CROSS_FULL_PLANE_CASE,
                     WIDE_CROSS_VERBOSE_CASE, *WIDE_CROSS_LARGE_COUNTS, WIDE_CROSS_LARGE_INVALID_CASE)
    short_prelude = case in WIDE_CROSS_SHORT_COUNTS
    prelude = COMPACT_REPEAT_PRELUDE if case in compact_cases else 318
    if short_prelude:
        prelude = WIDE_CROSS_SHORT_PRELUDE
    repeat_count = CROSSING_REPEAT_COUNTS[case]
    phrases = [0] * prelude + [
        1, 2, (2, prelude), 3, 4, (1, prelude + 3),
        5, 6, (1, prelude + 6),
    ]
    for repeat in range(3, repeat_count):
        low, high = (3, 4) if repeat % 2 else (5, 6)
        phrases.extend((low, high, (1, len(phrases))))
    phrases.extend((7, 8, (3, prelude + 1), 9, None))
    if pitch_control:
        phrases = [7, 8, None]
    score = bytearray(phrase_start + 2 * sum(2 if isinstance(word, tuple) else 1 for word in phrases))
    struct.pack_into('<H', score, 0, base + phrase_start)
    tables = []
    for index, pitch in enumerate((0x98, 0x9C, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0xA8)):
        address = base + len(score)
        tables.append(address)
        score.extend(struct.pack('<8H', 0, 0, address + 16, 0, 0, 0, 0, 0))
        note = bytes((3, 127, pitch, 0))
        # Keep the instrument and tempo established by the introduction.
        # Re-emitting those controls on every pattern uses the read bound
        # before this case can test the oldest retained history slot.
        if index and short_prelude:
            score.extend(note)
        elif index and (case == WIDE_CROSS_FULL_PLANE_CASE or case in WIDE_CROSS_LARGE_COUNTS
                      or case == WIDE_CROSS_LARGE_INVALID_CASE):
            score.extend(note + bytes(10))
        else:
            score.extend(bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, 96)) + note)

    addresses = []
    cursor = phrase_start
    for word in phrases:
        addresses.append(base + cursor)
        cursor += 4 if isinstance(word, tuple) else 2
    cursor = phrase_start
    for index, word in enumerate(phrases):
        if isinstance(word, tuple):
            count, target = word
            address = addresses[target]
            if case.endswith('-operand') and index == len(phrases) - 3:
                # The oldest repeat's operand is aligned but cannot be a pattern.
                address = addresses[prelude + 2] + 2
            struct.pack_into('<HH', score, cursor, count, address)
            cursor += 4
        else:
            struct.pack_into('<H', score, cursor, 0 if word is None else tables[word])
            cursor += 2
    if len(score) > 0xFF8:
        # Extend large scores contiguously across transfer screens.
        chunks = tuple(payload(((base + offset, score[offset:offset + 0xFF8]),))
                       for offset in range(0, len(score), 0xFF8))
        uploads = tuple((30, b'\x49', index) for index in range(1, len(chunks)))
        return build_cartridge(chunks, uploads + ((35, b'\x41\0\0\0\1', None),))
    return build_cartridge((payload(((base, score),)),), ((35, b'\x41\0\0\0\1', None),))


def long_score(case):
    patterns, notes = LONG_SCORE_CASES[case]
    if case in REPEAT_WIDTH_CASES:
        count, prelude = REPEAT_WIDTH_CASES[case]
        score = wide_counted_layout(patterns, tempo=250, duration=1)
        struct.pack_into('<H', score, 0x24 + 2 * prelude, count)
        return build_cartridge((payload(((0x2B00, score),)),), ((35, b'\x41\0\0\0\1', None),))
    if case in CROSSING_REPEAT_COUNTS:
        return cross_four_counted_score(case)
    if case == WIDE_HISTORY_RESET_CASE:
        return wide_counted_history_reset()
    if case in WIDE_COUNTED_CASES:
        counted_cross = case in (WIDE_CROSS_COUNTED_CASE, WIDE_CROSS_TWO_CASE, *WIDE_CROSS_TARGETS)
        return wide_counted_score(patterns, odd=case.endswith('-odd'), sequential=patterns >= 322,
                                  cross_segment=counted_cross or case.endswith(('-cross-loop', '-offset-loop',
                                                                               '-odd-loop')),
                                  second_count=2 if counted_cross and case != WIDE_CROSS_COUNTED_CASE else 1,
                                  cross_offset=(2 if case == WIDE_COUNTED_THEN_OFFSET_LOOP_CASE
                                                else WIDE_CROSS_TARGETS.get(case, 0)),
                                  terminal=case.endswith('-loop'), odd_terminal=case.endswith('-odd-loop'),
                                  three=case == WIDE_CROSS_THREE_CASE)
    if case == 'notes-call-loop':
        # A short audible loop with over 16,640 reads per iteration. The
        # repeated assignments keep pan fixed and make the live read
        # budget, rather than the number of notes, distinguish the passes.
        score = bytearray(0x160)
        struct.pack_into('<H', score, 0, 0x2B20)
        struct.pack_into('<3H', score, 0x20, 0x2B40, 0x00FF, 0x2B20)
        struct.pack_into('<H', score, 0x44, 0x2B60)
        track = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, 192,
                       1, 0x7F, 0x98, 0xEF, 0x60, 0x2C, notes - 2, 0xA4, 0))
        score[0x60:0x60 + len(track)] = track
        score.extend(bytes((0xE1, 10)) * 140 + bytes((0x99, 0)))
        return build_cartridge((payload(((0x2B00, score),)),), ((35, b'\x41\0\0\0\1', None),))
    if case in LONG_SCORE_CALL_BODY_NOTES:
        # Re-read one compact body through a finite call. Vary the count
        # while keeping the upload extent, pitches and setup unchanged.
        body_size = LONG_SCORE_CALL_BODY_NOTES[case]
        score = bytearray(0x160 + body_size + 1)
        struct.pack_into('<H', score, 0, 0x2B20)
        struct.pack_into('<H', score, 0x20, 0x2C40)
        struct.pack_into('<H', score, 0x144, 0x2B60)
        score[0x60:0x71] = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, 192,
                                  1, 0x7F, 0xEF, 0x60, 0x2C, notes // body_size, 0))
        score[0x160:0x160 + body_size] = bytes(0x98 + index % 12 for index in range(body_size))
        return build_cartridge((payload(((0x2B00, score),)),), ((35, b'\x41\0\0\0\1', None),))
    # Keep the original 80-pattern probe's upload extent.
    padding = 0x280 if patterns == 80 else 0x220
    score = bytearray(max(padding, 0x160 + 13 + notes))
    struct.pack_into('<H', score, 0, 0x2B20)
    if patterns > 80:
        # Leave space for the longer list while preserving the original
        # layout and hashes of the existing short-list cartridges.
        table = 0x160 + 2 * patterns
        event = table + 16
        score.extend(bytes(event + 13 + notes - len(score)))
    else:
        table, event = 0x140, 0x160
    for index in range(patterns):
        struct.pack_into('<H', score, 0x20 + index * 2, 0x2B00 + table)
    struct.pack_into('<H', score, table + 4, 0x2B00 + event)
    tempo, duration = (192, 1) if case in FAST_LONG_SCORE_CASES else (96, 3)
    # Two timer pulses per event make the dense tie boundaries independent
    # of the three-step fractional sequence in the other fast fixtures.
    tempo = LONG_SCORE_TEMPOS.get(case, tempo)
    events = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 0xE5, 160, 0xE7, tempo, duration, 0x7F))
    timed = bytearray(0x98 + index % 12 for index in range(notes))
    if case == 'notes-upper-tie':
        timed[127] = 0x98          # Tie into the first packed flag.
    for index in LONG_SCORE_TIES.get(case, ()):
        timed[index] = 0xC8
    if case == 'notes-wide-call-tie':
        # The first call starts with a tie. Its repeat runs into a new tie,
        # and two more ties follow the return. The literal C8 in the ED
        # command is a gain operand, followed by a real C8 tie.
        call_target = 0x2BC0
        repeat_body = bytes((0xED, 0xC8, 0xC8, 0x98 + 4099 % 12, 0))
        score[0xC0:0xC0 + len(repeat_body)] = repeat_body
        events += timed[:4097] + bytes((timed[4097], 0xF9, 0, 0, 0x98,
                                       0xEF, call_target & 255, call_target >> 8, 2,
                                       0xEB, 0, 0, 0, 0xEC, 0xC8, 0xC8, timed[-1], 0))
        score.extend(bytes(max(0, event + len(events) - len(score))))
    else:
        events += timed + b'\0'
    score[event:event + len(events)] = events
    requests = ((35, bytes((0x41, 0, 0, 0, 1)), None),)
    if case in ('notes-page-loop', *PHRASE_LOOP_CASES, *PHRASE_LOOP_REJECTIONS, *PHRASE_EMPTY_STOP_CASES):
        # The player must renew its read budget without dropping the loop's tie.
        # In the late-phrase variant the history lookup also crosses slot 80.
        if case == 'notes-page-loop':
            struct.pack_into('<4H', score, 0x20, 0x2C40, 0x2B40, 0xFF, 0x2B22)
            struct.pack_into('<H', score, 0x44, 0x2B60)
            loop_track = 0x60
        else:
            loop_pointer = 0x20 + phrase_loop_intro(case) * 2
            loop_table = len(score)
            loop_track = loop_table + 16
            score.extend(bytes(23))
            target = loop_pointer + {'patterns-384-odd-loop': 1,
                                     'patterns-384-odd-target': 1,
                                     'patterns-384-empty-loop': 2,
                                     'patterns-384-untimed-loop': 2}.get(case, 0)
            struct.pack_into('<H', score, loop_pointer, 0x2B00 + loop_table)
            if loop_pointer < 0x20 + (patterns - 1) * 2:
                tail_table = len(score)
                score.extend(bytes(16))
                struct.pack_into('<2H', score, loop_pointer + 2, *([0x2B00 + tail_table] * 2))
                if case == 'patterns-384-suffix-loop':
                    struct.pack_into('<H', score, tail_table + 4, 0x2B00 + len(score))
                    score.extend((3, 0x7F, 0xC9, 0))
                elif case in ('patterns-384-untimed-loop', 'patterns-384-odd-target'):
                    struct.pack_into('<H', score, tail_table + 4, 0x2B00 + len(score))
                    score.extend((0xE0, 2, 0))
            struct.pack_into('<2H', score, 0x20 + patterns * 2, 0xFF, 0x2B00 + target)
            struct.pack_into('<H', score, loop_table + 4, 0x2B00 + loop_track)
        score[loop_track:loop_track+7] = bytes((12, 0x7F, 0xA1, 0xC8, 0xA2, 0xC9, 0))
        stop = (128, bytes((0x41, 0, 0, 0, 0x80)), None)
        # HRAM writes give the cartridge an instruction to run between the
        # bounded waits. They do not interact with the SNES or its sound.
        wait_packets = 5 if case in WIDE_PHRASE_LOOP_CASES else 3
        requests += ((128, None, None),) * wait_packets + (stop,)
        return build_cartridge((payload(((0x2B00, bytes(score)),)),), requests,
                               io_writes=((), *(((0x80, index),) for index in range(1, wait_packets + 1)), ()))
    if len(score) > 0xFF8:
        chunks = tuple(payload(((0x2B00 + offset, bytes(score[offset:offset + 0xFF8])),))
                       for offset in range(0, len(score), 0xFF8))
        uploads = tuple((16, b'\x49', index) for index in range(1, len(chunks)))
        return build_cartridge(chunks, uploads + requests)
    return build_cartridge((payload(((0x2B00, bytes(score)),)),), requests)


def modulation_peer_score(mode, peer):
    """Keep the score fixed while moving one voice across the register file."""
    vibrato = (0xE3, 0, 1, 0x70)
    tracks = {
        'envelope': ((0xF2, 0, 16, 0xF4, 0x98, 0x9A), (*vibrato, 0xA8, 0xAA)),
        'vibrato-fade': ((*vibrato, 0xF0, 28, 0x98, 0x9A), (0xA8, 0xAA)),
        'mixer': ((0xE6, 8, 201, 0xE8, 8, 109, 0x98, 0x9A), (*vibrato, 0xA8, 0xAA)),
    }
    if mode not in tracks or peer not in (1, 4):
        raise ValueError('unknown modulation case or peer voice')
    score = bytearray(256)
    struct.pack_into('<H', score, 0, 0x2B20)
    struct.pack_into('<2H', score, 0x20, 0x2B40, 0)
    for index, (voice, notes) in enumerate(zip((0, peer), tracks[mode])):
        offset = 0x60 + 0x30 * index
        struct.pack_into('<H', score, 0x40 + voice * 2, 0x2B00 + offset)
        setup = (0xE0, 2, 0xE1, 10, 0xED, 127)
        if not index:
            setup += (0xE7, 96, 0xE5, 160)
        track = bytes((*setup, 43, 0x7F, *notes, 12, 0xC9, 0))
        score[offset:offset + len(track)] = track
    return build_cartridge((payload(((0x2B00, score),)),), ((35, bytes((0x41, 0, 0, 0, 1)), None),))


def assets(*, descriptor=(2,0x8E,0xAF,0,0x10,0), sample=bytes((0xA3,))+bytes((0x22,))*8,
           start=0x3B00, loop=0x3B00):
    return ((0x4B08, struct.pack('<HH',start,loop)), (0x4C3C,bytes(descriptor)), (0x3B00,sample))


LIVE_TEMPO_CASES = tuple(
    f'tempo-live-{voices}-{action}'
    for voices in ('solo', 'paired')
    for action in ('none', 'zero', 'set')
)
TEMPO_ORDER_CASES = ('tempo-order-set-fade', 'tempo-order-fade-set',
                     'tempo-order-sets-around-fade', 'tempo-order-cancel-set',
                     'tempo-order-set-cancel', 'tempo-order-peer')
VOICE_FADE_CASES = tuple(f'voice-fade-{case}' for case in (
    'independent', 'song-fade', 'set-during', 'zero-during', 'set-before', 'steady'))
VOICE_BOUNDARY_CASES = tuple(f'voice-boundary-{event}-{owner}-{action}'
                             for event, owner in (('note', 0), ('tie', 0), ('rest', 0),
                                                  ('ending', 0), ('ending', 1), ('clipped', 1),
                                                  ('prefix', 0), ('not-due', 0))
                             for action in ('keep', 'cancel'))
SONG_GAIN_ORDER_CASES = tuple(f'song-{case}' for case in (
    'running', 'set', 'zero', 'set-fade', 'fade-set'))
VOICE_GAIN_ORDER_CASES = ('voice-set-fade', 'voice-fade-set')
SOLO_GAIN_CASES = tuple(f'solo-{control}-{action}' for control in ('song', 'voice')
                        for action in ('running', 'set', 'zero'))
PAN_CANCEL_CASES = tuple(f'pan-cancel-{tracks}-{action}' for tracks in ('solo', 'paired')
                         for action in ('running', 'zero'))
PAN_ASSIGN_CASES = tuple(f'pan-assign-{tracks}-{action}' for tracks in ('solo', 'paired')
                         for action in ('set', 'set-fade', 'fade-set', 'fade-same', 'reverse-edge',
                                        'set-zero', 'zero-set'))
PATTERN_LEADING_CASES = tuple(f'pattern-leading-{tracks}-{event}' for tracks in ('solo', 'paired')
                              for event in ('rest', 'tie', 'loop-rest', 'loop-tie'))
PATTERN_CARRY_CASES = tuple(f'pattern-carry-{event}' for event in ('rest', 'tie', 'note', 'absent', 'closed'))
PATTERN_TAIL_PAN_CASES = tuple(f'tail-pan-{order}-{event}'
                               for order in ('ends-first', 'peer-ends-first')
                               for event in ('none', 'set', 'fade', 'cancel',
                                             'set-fade', 'fade-set', 'set-zero', 'zero-set'))
PATTERN_TAIL_GAIN_CASES = (
    'tail-gain-voice-first-fade',
    'tail-gain-voice-first-set-fade',
    'tail-gain-voice-first-fade-set',
    'tail-gain-voice-last-fade',
    'tail-gain-voice-first-cancel',
    'tail-gain-voice-first-live',
    'tail-gain-voice-first-replace',
    'tail-gain-voice-last-live',
    'tail-gain-voice-last-staggered',
    'tail-gain-song-first-fade',
)
SOLO_TAIL_GAIN_CASES = (
    'tail-gain-solo-voice-fade',
    'tail-gain-solo-voice-set-fade',
    'tail-gain-solo-voice-fade-set',
    'tail-gain-solo-voice-cancel',
    'tail-gain-solo-voice-live',
    'tail-gain-solo-voice-replace',
    'tail-gain-solo-song-fade',
)
PAIRED_ENVELOPE_CASES = ('pitch-envelope-paired', 'pitch-envelope-paired-steady')
PAIRED_SLIDE_CASES = ('pitch-slide-paired', 'pitch-slide-paired-one',
                      'pitch-slide-paired-steady', 'pitch-slide-paired-invalid')
ENVELOPE_SLIDE_CASES = tuple(f'pitch-envelope-slide-{tracks}-{mode}'
                             for tracks in ('solo', 'paired')
                             for mode in ('absent', 'zero', 'active', 'immediate', 'past-note',
                                          'from', 'retrigger', 'tie'))
PAIRED_TREMOLO_CASES = ('tremolo-paired', 'tremolo-paired-steady')
SOUND_UPLOAD_ORDER_CASES = ('upload-active', 'upload-lcd-off')
ASSET_TUNING_CASE = 'asset-tuning'
ASSET_TUNING_WORDS = (0x0001, 0x02B0, 0x0481, 0x1CE5, 0x1CE6, 0xFFFF)
ASSET_RELOCATION_CASES = ('asset-relocated', 'asset-relocated-upper', 'asset-relocated-invalid')
ACTIVE_CATALOG_ORDERS = {
    'active-catalog-combined': ('sample', 'catalog'),
    'active-catalog-directory-first': ('sample', 'directory', 'instrument'),
    'active-catalog-instrument-first': ('sample', 'instrument', 'directory'),
}
BOUND_CATALOG_UPDATES = {'catalog-update-instrument': 'instrument',
                         'catalog-update-directory': 'directory',
                         'catalog-update-directory-invalid': 'directory-invalid'}
BOUND_SAMPLE_UPDATES = {'sample-update-complete': 0, 'sample-update-data-only': 1}
INITIAL_BRR = bytes.fromhex('a311335577eeccaaff')
REPLACEMENT_BRR = bytes.fromhex('a35533ccff11ee77aa')
FAST_SAMPLE_STREAM_CASES = ('asset-stream-capacity-three-field', 'asset-stream-capacity-full-three-field')
SAMPLE_PREFLIGHT_OVERFLOW = 'asset-stream-sparse-preflight-overflow'
WIDE_SAMPLE_CATALOGS = {
    'asset-stream-sparse-catalog-31': (31, False, False),
    'asset-stream-sparse-catalog-32': (32, False, False),
    'asset-stream-sparse-staged-catalog-32': (32, True, False),
    'asset-stream-sparse-catalog-32-echo': (32, False, True),
}
SPLIT_SAMPLE_CATALOGS = {
    'asset-stream-sparse-catalog-one-split': (32, 1, False),
    'asset-stream-sparse-catalog-22-split': (22, 22, False),
    'asset-stream-sparse-catalog-32-split': (32, 32, False),
    'asset-stream-sparse-staged-catalog-32-split': (32, 32, True),
    'asset-stream-sparse-catalog-32-split-data': (32, 32, False),
    'asset-stream-sparse-catalog-32-split-reverse': (32, 32, False),
    'asset-stream-sparse-catalog-32-split-interleaved': (32, 32, False),
    'asset-stream-sparse-catalog-32-split-bridge': (32, 32, False),
    'asset-stream-sparse-catalog-32-split-preflight-96': (32, 32, False),
    'asset-stream-sparse-catalog-32-split-preflight-128': (32, 32, False),
}
FRAGMENTED_SAMPLE_CATALOGS = {
    'asset-stream-sparse-catalog-32-split-reverse': 'reverse',
    'asset-stream-sparse-catalog-32-split-interleaved': 'interleaved',
    'asset-stream-sparse-catalog-32-split-bridge': 'bridge',
    'asset-stream-sparse-catalog-32-split-preflight-96': 'preflight-96',
    'asset-stream-sparse-catalog-32-split-preflight-128': 'preflight-128',
}
RETAINED_SAMPLE_CASES = {
    'asset-stream-sparse-retained-forward': 'forward-separated',
    'asset-stream-sparse-retained-reverse': 'reverse',
    'asset-stream-sparse-retained-reverse-separated': 'reverse-separated',
    'asset-stream-sparse-retained-large': 'large',
}
RETAINED_OVERLAP_CASES = tuple(f'asset-stream-retained-overlap-{edge}'
                               for edge in ('prepend', 'append', 'bridge', 'overwrite'))
BRIDGED_SAMPLE_CASES = {
    'asset-stream-sparse-retained-two-gaps': 'two',
    'asset-stream-sparse-retained-two-prepends': 'reverse-two',
    'asset-stream-sparse-retained-bridge': 'bridge',
    'asset-stream-sparse-retained-bridge-reverse': 'bridge-reverse',
    'asset-stream-sparse-retained-gaps-16': 'gaps-16',
    'asset-stream-sparse-retained-gaps-17': 'gaps-17',
    'asset-stream-sparse-retained-gaps-32': 'gaps-32',
    'asset-stream-sparse-retained-bridges-16': 'bridges-16',
    'asset-stream-sparse-retained-bridges-17': 'bridges-17',
    'asset-stream-sparse-retained-bridges-32': 'bridges-32',
    'asset-stream-sparse-retained-bridges-32-reverse': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-rapid': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-early-sound': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-data-after': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-split-rapid': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-split-control': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-third-rapid': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-third-control': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-eight': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-full': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-two-full': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-three-full': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-three-full-control': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-four-full': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-four-full-control': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-five-full': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-five-full-control': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-five-full-overlap': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-five-full-overlap-control': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-eight-full': 'bridges-32-compact',
    'asset-stream-sparse-retained-bridges-32-queue-eight-full-control': 'bridges-32-compact',
    'asset-stream-sparse-retained-bridges-32-queue-eight-full-overlap': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-eight-full-overlap-control': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-spanning': 'bridges-32-reverse',
    'asset-stream-sparse-retained-bridges-32-queue-malformed': 'bridges-32-reverse',
    'asset-stream-sparse-retained-append-ordered': 'append-ordered',
    'asset-stream-sparse-retained-append-detached': 'append-detached',
    'asset-stream-sparse-retained-prepend-ordered': 'prepend-ordered',
    'asset-stream-sparse-retained-prepend-detached': 'prepend-detached',
    'asset-stream-sparse-retained-scratch-moves-first': 'scratch-moves-first',
    'asset-stream-sparse-retained-scratch-moves-between': 'scratch-moves-between',
    'asset-stream-sparse-retained-scratch-joins-first': 'scratch-joins-first',
}
SAME_SCREEN_SAMPLE_OVERLAP = 'asset-stream-sparse-overlap'
STAGED_SAMPLE_OVERLAP = 'asset-stream-sparse-separate-overlap'
CACHE_RESUME_CASES = ('cache-resume-control', 'cache-resume-rejected-4', 'cache-resume-rejected-8')
ASSET_STREAM_CASES = ('asset-streamed', 'asset-streamed-invalid', 'asset-stream-gap-invalid',
                      'asset-stream-rapid', 'asset-stream-rapid-invalid',
                      'asset-stream-directory-first', 'asset-stream-instrument-first',
                      'asset-stream-directory-only', 'asset-stream-instrument-only',
                      'asset-stream-sparse-close', 'asset-stream-sparse-wide',
                      'asset-stream-sparse-missing-invalid', SAME_SCREEN_SAMPLE_OVERLAP,
                      'asset-stream-sparse-reverse', 'asset-stream-sparse-separate',
                      'asset-stream-sparse-separate-reverse', STAGED_SAMPLE_OVERLAP,
                      'asset-stream-sparse-separate-overlap-invalid',
                      'asset-stream-sparse-catalog', 'asset-stream-sparse-staged-catalog',
                      'asset-stream-sparse-catalog-echo',
                      *WIDE_SAMPLE_CATALOGS, *SPLIT_SAMPLE_CATALOGS, *RETAINED_SAMPLE_CASES,
                      *RETAINED_OVERLAP_CASES, *BRIDGED_SAMPLE_CASES,
                      SAMPLE_PREFLIGHT_OVERFLOW,
                      'asset-stream-capacity', 'asset-stream-capacity-rapid', 'asset-stream-capacity-echo',
                      'asset-stream-capacity-full', 'asset-stream-capacity-full-rapid',
                      *FAST_SAMPLE_STREAM_CASES)


def retained_sample_layout(case):
    if case in BRIDGED_SAMPLE_CASES:
        return bridged_sample_layout(BRIDGED_SAMPLE_CASES[case])
    large = RETAINED_SAMPLE_CASES[case] == 'large'
    start, loop, other = 0x4DB0, 0x4E30, 0x4E39 if large else 0x6CB0
    head = (start, bytes.fromhex('a0 11 11 33 33 55 77 ee aa'))
    tail = (start + 9, bytes.fromhex('a3 11 66 44 22 11 dd cc 99'))
    repeat = (loop, tail[1])
    sentinel = (other, bytes.fromhex('a3 22 55 77 99 bb dd ff 11'))
    if large:
        # Nine full SOU_TRN screens. Most bytes are never decoded, but
        # use a pattern so the checker detects any damaged page of the move.
        data = sentinel[1] + bytes((i * 19 + 3) & 255 for i in range(9 * 0xFF8 - 9))
        chunks = tuple(((other + offset, data[offset:offset + 0xFF8]),)
                       for offset in range(0, len(data), 0xFF8))
        uploads = ((head,), *chunks, (tail, repeat))
        return ((start, loop), (other, other)), uploads
    uploads = {
        'forward-separated': ((head, sentinel), (tail, repeat)),
        'reverse': ((tail,), (head, sentinel, repeat)),
        'reverse-separated': ((tail, sentinel), (head, repeat)),
    }[RETAINED_SAMPLE_CASES[case]]
    return ((start, loop), (other, other)), uploads


def retained_overlap_layout(case):
    start = 0x9000
    head = bytes.fromhex('a0 33 33 55 77 99 bb dd ff')
    middle = bytes.fromhex('a0 55 33 11 ee cc aa 88 66')
    old_loop = bytes.fromhex('a3 11 22 33 44 55 66 77 88')
    new_loop = bytes.fromhex('a3 22 55 77 99 bb dd ff 11')
    edge = case.rsplit('-', 1)[1]
    return {
        'prepend': (((start + 18, old_loop),), (start, head + middle + new_loop[:4])),
        'append': (((start, head + old_loop),), (start + 9, middle + new_loop)),
        'bridge': (((start, head), (start + 18, old_loop)), (start + 4, head[4:] + middle + new_loop[:4])),
        'overwrite': (((start, head + middle + old_loop),), (start + 18, new_loop)),
    }[edge]


def retained_overlap_fixture(case):
    resident, update = retained_overlap_layout(case)
    anchor, sample = 0x6000, bytes.fromhex('a3 11 22 33 44 55 66 77 88')
    instrument = (0x4C3C, bytes((4, 0x8F, 0x6F, 0x40, 6, 0)))
    directory = (0x4B10, struct.pack('<HH', anchor, anchor))
    revised_directory = (0x4B10, struct.pack('<HH', 0x9000, 0x9012))
    score = bytearray(bank(echo=False))
    notes = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127,
                   0xE7, 96, 16, 127, 0x98, 0x99, 0x9A, 0))
    score[0x60:0x90] = notes.ljust(48, b'\0')
    screens = (payload(((0x2B00, score), directory, instrument, (anchor, sample), *resident)),
               payload((update, revised_directory, instrument)))
    return build_cartridge(screens, ((64, b'\x49', 1), (60, b'\x41\0\0\0\x01', None)),
                           io_writes=((), ((0x80, 0x57),)))


def bridged_sample_layout(order):
    if order.startswith(('gaps-', 'bridges-', 'scratch-')):
        scratch = order.startswith('scratch-')
        count = 32 if scratch else int(order.split('-')[1])
        stride = 0x28 if order.endswith('-compact') else 0x200
        starts = [0x4DB0 + stride * index for index in range(count)]
        head = bytes.fromhex('a0 11 11 33 33 55 77 ee aa')
        tail = bytes.fromhex('a3 11 66 44 22 11 dd cc 99')
        heads = tuple((start, head) for start in starts)
        if order.startswith('gaps-'):
            loops = [start + 0x80 for start in starts]
            repeats = tuple((loop, tail) for loop in loops)
            return tuple(zip(starts, loops)), (heads + repeats, tuple((start + 9, tail) for start in starts))
        middle = bytes.fromhex('a0 33 55 77 99 bb dd ff 11')
        loops = [start + 18 for start in starts]
        ends = tuple((address, tail) for address in loops)
        retained = ends + heads if order.endswith(('-reverse', '-compact')) else heads + ends
        bridges = tuple((start + 9, middle) for start in starts)
        if not scratch:
            return tuple(zip(starts, loops)), (retained, bridges)
        aux_starts = [start + 0x40 for start in starts]
        detached = tuple((start + offset, middle if offset else tail)
                         for offset in (0x12, 0x24, 0) for start in aux_starts)
        joins = tuple((start + offset, head) for offset in (9, 0x1B) for start in aux_starts)
        incoming = {'scratch-moves-first': bridges + detached + joins,
                    'scratch-moves-between': detached + bridges + joins,
                    'scratch-joins-first': detached + joins + bridges}[order]
        return tuple(zip(starts, loops)), (retained, incoming)
    first, first_loop, second, second_loop = 0x4DB0, 0x4E30, 0x6CB0, 0x6D30
    if order.startswith(('append-', 'prepend-')):
        head = (first, bytes.fromhex('a0 11 11 33 33 55 77 ee aa'))
        center = (first + 9, bytes.fromhex('a0 33 55 77 99 bb dd ff 11'))
        tail = (first + 18, bytes.fromhex('a3 11 66 44 22 11 dd cc 99'))
        repeats = (first_loop, tail[1]), (second, bytes.fromhex('a3 22 55 77 99 bb dd ff 11'))
        resident, incoming = (head, tail) if order.startswith('append-') else (tail, head)
        new = (incoming, center) if order.endswith('-detached') else (center, incoming)
        return ((first, first_loop), (second, second)), ((resident, *repeats), new)
    heads = ((first, bytes.fromhex('a0 11 11 33 33 55 77 ee aa')),
             (second, bytes.fromhex('a0 22 22 55 55 33 88 dd ff')))
    tails = ((first + 9, bytes.fromhex('a3 11 66 44 22 11 dd cc 99')),
             (second + 9, bytes.fromhex('a3 22 55 77 99 bb dd ff 11')))
    loops = ((first_loop, tails[0][1]), (second_loop, tails[1][1]))
    uploads = {
        'two': (heads + loops, tails),
        'reverse-two': (tails + loops, heads[::-1]),
        'bridge': (heads + ((first + 18, tails[0][1]),) + loops,
                   ((first + 9, heads[0][1]), tails[1])),
        'bridge-reverse': (((first + 18, tails[0][1]),) + heads[::-1] + loops,
                           ((first + 9, heads[0][1]), tails[1])),
    }[order]
    return ((first, first_loop), (second, second_loop)), uploads


def retained_queue_blocks(case, pointers):
    """Original sample data sent after the split catalog."""
    if '-third-' in case:
        return (((pointers[-1][0], bytes.fromhex('a0 33 33 22 22 55 77 ee aa')),),)
    if case.endswith('-queue-eight'):
        return tuple(((start, bytes((0xA0, 0x33, 0x33, 0x22, 0x22, 0x55, 0x77, 0xEE, index))),)
                     for index, (start, _) in enumerate(pointers[-6:], 0xA1))
    if case.endswith(('-queue-full', '-queue-spanning')):
        length = 0xFF8 if case.endswith('-queue-full') else 0xBF0
        return (((0xA000, bytes((index * 19 + 3) & 255 for index in range(length))),),)
    if '-queue-eight-full' in case:
        seeds = (3, 17, 39, 61, 83, 101, 127, 149)
        addresses = tuple(0x6000 + index * 0x1000 for index in range(len(seeds)))
        if '-overlap' in case:
            # Fill gaps between retained sources after the sample band
            # has grown, keeping the bound BRR chains and their loops.
            addresses = (0xA000, 0xB000, 0xC000, 0xD000, 0x9000, 0x7DB0, 0x6DB0, 0x5DB0)
            _, uploads = retained_sample_layout(case)
            retained_bytes = {start + offset: value for group in uploads for start, data in group
                              for offset, value in enumerate(data)}
        else:
            retained_bytes = {}
        return tuple(((address, bytes(retained_bytes.get(address + offset, (offset * 19 + seed) & 255)
                                      for offset in range(0xFF8))),)
                     for address, seed in zip(addresses, seeds, strict=True))
    for name, count in (('-queue-two-full', 2), ('-queue-three-full', 3),
                        ('-queue-four-full', 4), ('-queue-five-full', 5)):
        if name in case:
            addresses = (0xA000, 0xB000, 0xC000, 0xD000, 0x9FD0 if '-overlap' in case else 0x9000)
            return tuple(((address, bytes((index * 19 + seed) & 255 for index in range(0xFF8))),)
                         for address, seed in zip(addresses[:count], (3, 17, 39, 61, 83)))
    return ()


def retained_sample_fixture(case):
    pointers, uploads = retained_sample_layout(case)
    catalog = ((0x4B00, b''.join(struct.pack('<HH', *entry) for entry in pointers)),
               (0x4C5A, bytes((0, 0x8F, 0x6F, 0x40, 6, 0, len(pointers) - 1, 0x8E, 0xAF, 0x60, 6, 0))))
    score = bytearray(bank(echo=False))
    events = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                    16, 127, 0x98, 0xE0, 8, 0x99, 0xE0, 7, 0x9A, 0))
    score[0x60:0x90] = events.ljust(48, b'\0')
    large = RETAINED_SAMPLE_CASES.get(case) == 'large'
    if large:
        uploads = (*uploads[:-1], catalog + uploads[-1])
    else:
        uploads += (catalog,)
    order = BRIDGED_SAMPLE_CASES.get(case, '')
    rapid = case.endswith(('-rapid', '-early-sound', '-data-after'))
    if rapid:
        delay = 6
    elif order.startswith(('bridges-', 'scratch-')):
        delay = 114
    elif order.startswith('gaps-'):
        delay = 92
    elif order.startswith(('append-', 'prepend-')):
        delay = 36
    else:
        delay = 16
    screens = (payload(((0x2B00, score),)), *(payload(group) for group in uploads))
    commands = [(delay if index == len(uploads) else 16, b'\x49', index)
                for index in range(1, len(uploads) + 1)]
    observations = [()] * len(commands)
    if '-split-' in case or '-third-' in case or '-queue-' in case:
        spacing = 48 if case.endswith('-control') else 6
        waiting = tuple(payload((entry,)) for entry in catalog)
        if any(name in case for name in ('-queue-two-full', '-queue-three-full',
                                         '-queue-four-full', '-queue-five-full', '-queue-eight-full')):
            # Install the directory and instruments with the bridge so
            # the full-size follow-ups test the queue without a catalog.
            screens = (*screens[:-2], payload(uploads[-2] + catalog), screens[-1])
            waiting = ()
        waiting += tuple(payload(group) for group in retained_queue_blocks(case, pointers))
        if case.endswith('-queue-malformed'):
            waiting += (bytes.fromhex('ffffb04d').ljust(4096, b'\0'),)
        first = len(screens) - 1
        screens = (*screens[:-1], *waiting)
        commands[-1:] = [(spacing, b'\x49', index) for index in range(first, len(screens))]
        observations.extend([()] * (len(waiting) - 1))
    if case.endswith('-data-after'):
        # The follow-up catalog must commit before this command. Hold its
        # separate screen steady until the delayed consumer can capture it.
        screens += (bytes((i * 13 + 19) & 0xFF for i in range(4096)),)
        commands.append((6, bytes((0x81, 0x00, 0x20, 0x7F)), len(screens) - 1))
        observations.append(())
    play_delay = 6 if case.endswith('-early-sound') else 112 if large or case.endswith('-data-after') else 52
    commands.append((play_delay, b'\x41\0\0\0\1', None))
    observations.append(((0x80, 0x57),))
    return build_cartridge(screens, commands, io_writes=observations)


def split_catalog_layout(case):
    count, split, staged = SPLIT_SAMPLE_CATALOGS[case]
    starts = [0x4DB0 + index * 0x200 for index in range(count)]
    loops = [start + (0x80 if index >= count - split else 0)
             for index, start in enumerate(starts)]
    intro = bytes((0xA3,)) + b'\x11' * 8
    loop = bytes((0xA3, 0x22)) + b'\x55' * 7
    order = FRAGMENTED_SAMPLE_CATALOGS.get(case)
    if order:
        head = bytes.fromhex('a0 11 11 33 33 55 77 ee aa')
        tail = bytes.fromhex('a3 11 66 44 22 11 dd cc 99')
        # A three-block bridge reaches both neighbors in the same upload.
        middle = bytes.fromhex('a0 33 55 77 99 bb dd ff 11')
        if order.startswith('preflight-'):
            samples = [(start, head) for start in starts]
            if order == 'preflight-128':
                samples.extend((start + 18, middle) for start in starts)
                samples.extend((start + 36, tail) for start in starts)
            else:
                samples.extend((start + 18, tail) for start in starts)
            samples.extend((repeat, tail) for repeat in loops)
            connector = head if order == 'preflight-128' else middle
            samples.extend((start + 9, connector) for start in starts)
            if order == 'preflight-128':
                samples.extend((start + 27, middle) for start in starts)
            return tuple(zip(starts, loops)), (tuple(samples),)
        samples = []
        for start, repeat in zip(starts, loops):
            if order == 'reverse':
                samples.extend(((start + 9, tail), (start, head), (repeat, tail)))
            elif order == 'interleaved':
                samples.extend(((start, head), (repeat, tail), (start + 9, tail)))
            else:
                # Alternate which neighbor appears first in the map.
                ends = ((start, head), (start + 18, tail))
                if (start - starts[0]) & 0x200:
                    ends = ends[::-1]
                samples.extend((*ends, (start + 9, middle), (repeat, tail)))
        return tuple(zip(starts, loops)), (tuple(samples),)
    starts_data = tuple((start, intro) for start in starts)
    loops_data = tuple((end, loop) for start, end in zip(starts, loops) if start != end)
    blocks = (loops_data, starts_data) if staged else (starts_data + loops_data,)
    return tuple(zip(starts, loops)), blocks


def split_sample_catalog_fixture(case):
    pointers, blocks = split_catalog_layout(case)
    directory = b''.join(struct.pack('<HH', *entry) for entry in pointers)
    catalog = ((0x4B00, directory),
               (0x4C5A, bytes((0, 0x8F, 0x6F, 0x40, 6, 0,
                               len(pointers) - 1, 0x8E, 0xAF, 0x60, 6, 0))))
    if len(blocks) == 1:
        blocks = (catalog + blocks[0],)
    else:
        blocks += (catalog,)
    score = bytearray(bank(echo=False))
    events = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127,
                    0xE7, 96, 16, 127, 0x98, 0xE0, 8, 0x99, 0x9A, 0))
    score[0x60:0x90] = events.ljust(48, b'\0')
    commands = tuple((16, b'\x49', index) for index in range(1, len(blocks) + 1))
    if case.endswith('-data'):
        # Capture the same screen in cartridge WRAM while the player waits
        # for SOUND. The temporary host relocation map lies in its tail.
        commands += ((16, b'\x81\0\x20\x7f', None),)
    return build_cartridge(
        (payload(((0x2B00, score),)), *(payload(group) for group in blocks)),
        (*commands, (52, b'\x41\0\0\0\1', None)),
        io_writes=(*(() for _ in commands), ((0x80, 0x57),)),
    )


TRANSPOSE_OWNER_CASES = tuple(f'transpose-owner-{voice}-{phase}'
                              for voice in (2, 3) for phase in ('initial', 'later'))
TRANSPOSE_TAIL_CASES = tuple(f'transpose-tail-{case}' for case in ('control', 'clipped', 'end', 'first'))
SCORE_RANGE_CASES = ('score-upper-bank', 'score-upper-bank-invalid',
                     'score-rapid-bank', 'score-rapid-bank-invalid',
                     'score-six-frame-bank', 'score-six-frame-bank-invalid',
                     'score-word-page', 'score-word-page-invalid', 'score-word-wrap-invalid')
PHRASE_BRANCH_CASES = ('branch-non-root', 'branch-forward', 'branch-target-invalid',
                       'branch-odd-invalid', 'branch-command-loop-invalid',
                       'loop-offset', 'loop-offset-tie', 'loop-offset-empty-invalid',
                       'repeat-shared-11', 'repeat-shared-12', 'repeat-shared-21',
                       'repeat-disjoint')
PATTERN_HANDOFF_CASES = {
    **{f'pending-{case}': (build_pending_pattern, case) for case in PENDING_PATTERN_CASES},
    'pending-follow-note': (build_following_rest, 'boundary-note'),
    'pending-follow-rest': (build_following_rest, 'boundary-rest'),
    **{case: (build_final_pattern, case) for case in PATTERN_FINAL_CASES},
}
VOICE_OPCODE_PROBES = ('fb-solo', 'fb-paired', 'steady-solo', 'steady-paired')
LATE_VOICE_OPCODES = {'control': (), 'fb': (0xFB, 0, 0xFF), 'fc': (0xFC,),
                      'fd-fe': (0xFD, 0x9C, 0xFE)}


def voice_opcode_probe(case):
    """Isolate a generic N-SPC opcode on the caller-owned SGB drivers."""
    if case not in VOICE_OPCODE_PROBES:
        raise ValueError(f'unknown voice opcode probe: {case}')
    owned = bytearray(bank(echo=False))
    paired = case.endswith('-paired')
    if paired:
        struct.pack_into('<H', owned, 0x26, 0x2B90)
    for voice, pitch in enumerate((0x98, 0xA4) if paired else (0x98,)):
        control = ((0xFB, 0xEF, 0xC8) if voice else (0xFB, 0x00, 0xFF)) if case.startswith('fb-') else ()
        events = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 16, 127, pitch,
                        *control, pitch + 1, pitch + 2, 0))
        start = 0x60 + voice * 48
        owned[start:start + 48] = events.ljust(48, b'\0')
    return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                           ((35, bytes((0x41, 0, 0, 0, 1)), None),))


def late_voice_opcode_probe(case):
    """Keep a peer track, another pattern and an independent score request."""
    data = bytearray(256)
    struct.pack_into('<2H', data, 0, 0x2B10, 0x2B18)
    struct.pack_into('<3H', data, 0x10, 0x2B20, 0x2B30, 0)
    struct.pack_into('<2H', data, 0x18, 0x2B40, 0)
    struct.pack_into('<8H', data, 0x20, 0, 0, 0x2B50, 0x2B70, 0, 0, 0, 0)
    struct.pack_into('<8H', data, 0x30, 0, 0, 0x2B90, 0, 0, 0, 0, 0)
    struct.pack_into('<8H', data, 0x40, 0, 0, 0, 0x2BB0, 0, 0, 0, 0)
    setup = (0xE0, 2, 0xE1, 10, 0xED, 127, 0xE7, 96, 16, 127)
    tracks = {
        0x50: (0x98, *LATE_VOICE_OPCODES[case], 0x99, 0x9A, 0x9B, 0),
        0x70: (0xA4, 0xA5, 0xA6, 0xA7, 0),
        0x90: (0xB0, 0xB1, 0),
        0xB0: (0xA8, 0xA9, 0),
    }
    for offset, notes in tracks.items():
        events = bytes((*setup, *notes))
        data[offset:offset+len(events)] = events
    requests = ((35, bytes((0x41, 0, 0, 0, 1)), None),
                (105, bytes((0x41, 0, 0, 0, 2)), None))
    return build_cartridge((payload(((0x2B00, data),)),), requests)


def active_catalog_fixture(order):
    score = bytearray(bank(echo=False))
    setup = (0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96, 16, 127)
    score[0x60:0x90] = bytes((0xE0, 2, *setup, 0x98, 0)).ljust(48, b'\0')
    score[0x90:0xC0] = bytes((0xE0, 7, *setup, 0x98, 0x99, 0x9A, 0)).ljust(48, b'\0')
    sample_address = 0x7200
    directory = (0x4B10, struct.pack('<HH', sample_address, sample_address))
    instrument = (0x4C5A, bytes((4, 0x8F, 0x6F, 0x40, 6, 0)))
    lists = {'directory': (directory,), 'instrument': (instrument,),
             'catalog': (directory, instrument),
             'sample': ((sample_address, bytes.fromhex('a311335577eeccaaff')),)}
    chunks = (payload(((0x2B00, score),)), *(payload(lists[name]) for name in order))
    commands = [(96, b'\x41\x00\x00\x00\x01', None)]
    commands += [(18, b'\x49', index) for index in range(1, len(chunks))]
    commands.append((35, b'\x41\x00\x00\x00\x02', None))
    markers = [((0x80, 0x57),) if packet[0] == 0x41 else () for _, packet, _ in commands]
    return build_cartridge(chunks, commands, lead_frames=4, io_writes=markers)


def bound_asset_fixture(case):
    score = bytearray(bank(echo=False))
    notes = (0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96, 16, 127, 0x98, 0)
    score[0x60:0x90] = bytes(notes).ljust(48, b'\0')
    source, other = 0x7200, 0x7209
    directory = (0x4B10, struct.pack('<4H', source, source, other, other))
    instrument = (0x4C5A, bytes((4, 0x8F, 0x6F, 0x40, 6, 0)))
    if case in BOUND_SAMPLE_UPDATES:
        offset = BOUND_SAMPLE_UPDATES[case]
        directory = (0x4B10, struct.pack('<2H', source, source))
        waveforms = INITIAL_BRR
        update = (source + offset, REPLACEMENT_BRR[offset:])
    else:
        waveforms = INITIAL_BRR + REPLACEMENT_BRR
        updates = {'instrument': (0x4C5A, bytes((5, 0x8E, 0xAF, 0x60, 6, 0))),
                   'directory': (0x4B10, struct.pack('<HH', other, other)),
                   'directory-invalid': (0x4B10, struct.pack('<HH', source + len(waveforms), other))}
        update = updates[BOUND_CATALOG_UPDATES[case]]
    chunks = (payload(((0x2B00, score), directory, instrument, (source, waveforms))),
              payload((update,)))
    play = b'\x41\x00\x00\x00\x01'
    return build_cartridge(chunks, ((96, play, None), (42, b'\x49', 1), (35, play, None)),
                           lead_frames=4, io_writes=[((0x80, 0x57),), (), ((0x80, 0x57),)])


def cache_resume_fixture(case):
    score = bytearray(bank(echo=False))
    events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127,
                    0xE7, 96, 16, 127, 0x98, 0x99, 0x9A, 0))
    score[0x60:0x90] = events.ljust(48, b'\0')
    seed = payload(((0x2B00, score),))
    play = (35, b'\x41\0\0\0\1', None)
    if case == CACHE_RESUME_CASES[0]:
        return build_cartridge((seed,), (play,))
    delay = int(case.rsplit('-', 1)[-1])
    # 4096 bytes cannot fit behind this header. Reject the captured list
    # after the copier has yielded, then play the previous score.
    malformed = struct.pack('<HH', 4096, 0x4DB0) + bytes(4092)
    return build_cartridge((seed, malformed), ((delay, b'\x49', 1), play))


def voice_boundary_fixture(case):
    event, owner, action = case.removeprefix('voice-boundary-').rsplit('-', 2)
    data = bytearray(bank(echo=False))
    data[0x60:0x100] = bytes(0xA0)
    struct.pack_into('<3H', data, 0x10, 0x2B20, 0x2B30, 0)
    for slot in (0, 1):
        chosen = int(owner) == slot
        start, follow = 0x60 + slot * 48, 0xC0 + slot * 32
        struct.pack_into('<H', data, 0x24 + slot * 2, 0x2B00 + start)
        struct.pack_into('<H', data, 0x34 + slot * 2, 0x2B00 + follow)
        pitch = 0x98 + 8 * slot
        settings = (0xE0, 2, 0xE1, 20 * slot, 0xED, 127 if chosen else 45)
        if slot == 0:
            settings += (0xE5, 224, 0xE7, 96)
        # Both voices fade from their second note, in opposite directions.
        # In the staggered control the peer ends one tick before this event.
        length = 9 if chosen and event == 'not-due' else 8
        track = (*settings, 16, 127, pitch, 0xEE, 24, 32 if chosen else 127,
                 length, 127, pitch + 1)
        if chosen and action == 'cancel':
            track += (0xEE, 0, 50)
        ends = (chosen and event == 'ending') or (
            not chosen and event in ('clipped', 'prefix', 'not-due'))
        if not ends:
            successor = {'tie': 0xC8, 'rest': 0xC9}.get(event, pitch + 2) if chosen else pitch + 2
            track += (24, 127, successor, 16, 127, pitch + 3)
        data[start:start + len(track) + 1] = bytes((*track, 0))
        next_track = bytes((8, 127, pitch + 4, pitch + 5, 24, 127, pitch + 6, 0))
        data[follow:follow + len(next_track)] = next_track
    return build_cartridge((payload(((0x2B00, data),)),), ((35, b'\x41\x00\x00\x00\x01', None),))


def build(case='complete', fault=None):
    if case in VOICE_BOUNDARY_CASES:
        return voice_boundary_fixture(case)
    if case in CACHE_RESUME_CASES:
        return cache_resume_fixture(case)
    if case in RESIDENT_CATALOG_CASES:
        return resident_catalog_fixture(case)
    if case in LOW_SAMPLE_SOURCE_CASES:
        return low_sample_source_fixture(case)
    if case in APPENDED_SAMPLE_CASES:
        return appended_sample_fixture(case)
    if case in BRR_SPLIT_CASES:
        return brr_split_fixture(case)
    if case in BRR_ALTERNATE_LOOP_CASES:
        return brr_alternate_loop_fixture(case)
    if case in BRR_FLAG_CASES:
        return brr_flags_fixture(case)
    if case in SCORE_ASSET_ORDERS:
        return score_asset_fixture(case)
    if case in ACTIVE_CATALOG_ORDERS:
        return active_catalog_fixture(ACTIVE_CATALOG_ORDERS[case])
    if case in BOUND_CATALOG_UPDATES or case in BOUND_SAMPLE_UPDATES:
        return bound_asset_fixture(case)
    if case in TRANSPOSE_OWNER_CASES:
        _, _, owner, phase = case.split('-')
        owner_voice = int(owner)
        changed_note = 0 if phase == 'initial' else 1
        score = bytearray(bank(echo=False))
        score[0x60:0xc0] = bytes(96)
        struct.pack_into('<H', score, 0x26, 0x2b90)
        for voice in (2, 3):
            events = bytearray((0xe0, 2, 0xe1, 10, 0xed, 127, 0xe7, 96, 16, 127))
            for note in range(4):
                if voice == owner_voice and note == changed_note:
                    events.extend((0xe9, 5))
                if voice == owner_voice and note == 2:
                    events.extend((0xe9, 0))
                events.append(0x98)
            events.append(0)
            start = 0x60 + 48 * (voice - 2)
            score[start:start + len(events)] = events
        return build_cartridge((payload(((0x2b00, score),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in TRANSPOSE_TAIL_CASES:
        scenario = case.removeprefix('transpose-tail-')
        score = bytearray(256)
        struct.pack_into('<H', score, 0, 0x2b10)
        struct.pack_into('<3H', score, 0x10, 0x2b20, 0x2b30, 0)
        struct.pack_into('<8H', score, 0x20, 0, 0, 0x2b50, 0x2b70, 0, 0, 0, 0)
        struct.pack_into('<8H', score, 0x30, 0, 0, 0x2b90, 0x2bb0, 0, 0, 0, 0)
        for voice in (2, 3):
            duration = 8 if scenario == 'clipped' and voice == 2 else 16
            events = bytearray((0xe0, 2, 0xe1, 10, 0xed, 127, 0xe7, 96, duration, 127, 0x98))
            if (scenario == 'first' and voice == 2) or (scenario in ('clipped', 'end') and voice == 3):
                events.extend((0xe9, 5))
            if scenario == 'end' and voice == 2:
                events.append(0x99)
            events.append(0)
            start = 0x50 + 32 * (voice - 2)
            score[start:start + len(events)] = events
            start = 0x90 + 32 * (voice - 2)
            score[start:start + 5] = bytes((16, 127, 0x98, 0x98, 0))
        return build_cartridge((payload(((0x2b00, score),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case.startswith('boundary-') and case[9:] in BOUNDARY_CONTROL_CASES:
        return build_boundary_control(case[9:])
    if case.startswith('pattern-') and case[8:] in BOUNDARY_CASES:
        return build_boundary(127, case[8:])
    if case in PATTERN_HANDOFF_CASES:
        builder, scenario = PATTERN_HANDOFF_CASES[case]
        return builder(case=scenario)
    if case in PHRASE_BRANCH_CASES:
        words = {
            'branch-non-root': (0x2B40, 0x2B50, 2, 0x2B12, 0x2B60, 0),
            'branch-forward': (0x2B40, 1, 0x2B18, 0x2B50, 0x2B60, 0),
            'branch-target-invalid': (0x2B40, 2, 0x2B82, 0x2B50, 0),
            'branch-odd-invalid': (0x2B40, 2, 0x2B13, 0x2B50, 0),
            # Branch to its target word interpreted as a second command.
            'branch-command-loop-invalid': (0x2B40, 2, 0x2B16, 1, 0x2B12, 0),
            'loop-offset': (0x2B40, 0x2B50, 0xFF, 0x2B12, 0x2B60, 0),
            'loop-offset-tie': (0x2B40, 0x2B50, 0xFF, 0x2B12, 0),
            'loop-offset-empty-invalid': (0x2B40, 0x2B50, 0xFF, 0x2B12, 0),
            'repeat-shared-11': (0x2B40, 0x2B50, 1, 0x2B12, 0x2B60, 1, 0x2B10, 0x2B70, 0),
            'repeat-shared-12': (0x2B40, 0x2B50, 1, 0x2B12, 0x2B60, 2, 0x2B10, 0x2B70, 0),
            'repeat-shared-21': (0x2B40, 0x2B50, 2, 0x2B12, 0x2B60, 1, 0x2B10, 0x2B70, 0),
            'repeat-disjoint': (0x2B40, 0x2B50, 1, 0x2B12, 0x2B60, 1, 0x2B18, 0x2B70, 0),
        }[case]
        score = bytearray(256)
        struct.pack_into('<H', score, 0, 0x2B10)
        struct.pack_into(f'<{len(words)}H', score, 0x10, *words)
        notes_by_pattern = (0x98, 0x9C, 0xA0)
        if case in ('branch-non-root', 'loop-offset-tie') or case.startswith('repeat-'):
            notes_by_pattern += (0xA4,)
        for index, note in enumerate(notes_by_pattern):
            track = 0x80 + index * 0x20
            struct.pack_into('<H', score, 0x44 + index * 0x10, 0x2B00 + track)
            if case == 'loop-offset-empty-invalid' and index == 1:
                continue
            tie = (0xC8,) if case == 'loop-offset-tie' and index == 1 else ()
            notes = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127,
                           0xE7, 96, 8, 127, note, *tie, 0))
            score[track:track + len(notes)] = notes
        requests = ((35, bytes((0x41, 0, 0, 0, 1)), None),)
        if (case in ('branch-forward', 'branch-target-invalid') or
                case.startswith(('loop-offset', 'repeat-'))):
            requests += ((100, bytes((0x41, 0, 0, 0, 0x80)), None),)
        return build_cartridge((payload(((0x2B00, bytes(score)),)),), requests)
    if case in ('score-word-page', 'score-word-page-invalid', 'score-word-wrap-invalid'):
        # A channel directory starts at $2BFB. Voice 2's pointer crosses
        # $2BFF into $2C00. The invalid variant truncates the last word.
        score = bytearray(0x10B)
        struct.pack_into('<H', score, 0, 0x2B20)
        # A table starting at FFFF would otherwise wrap its second byte to
        # zero. Control variants cross an ordinary page or end one byte early.
        struct.pack_into('<HH', score, 0x20, 0xFFFF if case == 'score-word-wrap-invalid' else 0x2BFB, 0)
        notes = bytes((0xE0, 2, 0xE1, 10, 0xE7, 96, 16, 127,
                       0x98, 0x99, 0x9A, 0))
        score[0x60:0x60 + len(notes)] = notes
        struct.pack_into('<H', score, 0xFF, 0x2B60)
        if case.endswith('-invalid'):
            score = score[:-1]
        return build_cartridge((payload(((0x2B00, bytes(score)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in SCORE_RANGE_CASES:
        # A near-end pattern reaches the last byte of the documented
        # 8 KiB score range. The first screen only contains its pointer.
        score = bytearray(0x2000)
        struct.pack_into('<H', score, 0, 0x2B20)
        struct.pack_into('<HH', score, 0x20, 0x2B30, 0)
        notes = bytes((0xE0, 2, 0xE1, 10, 0xE7, 96, 16, 127,
                       0x98, 0x99, 0x9A, 0))
        struct.pack_into('<H', score, 0x34, 0x4B00 - len(notes))
        score[-len(notes):] = notes
        if case.endswith('-invalid'):
            score = score[:-1]  # The final terminator is outside the supplied extent.
        chunks = tuple(payload(((0x2B00 + offset, bytes(score[offset:offset + 0xFF8])),))
                       for offset in range(0, len(score), 0xFF8))
        gap = {'upper': 30, 'rapid': 12, 'six': 6}[case.split('-')[1]]
        uploads = tuple((gap, bytes((0x49,)), index) for index in range(1, len(chunks)))
        return build_cartridge(chunks, uploads + ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ASSET_RELOCATION_CASES + ASSET_STREAM_CASES:
        owned = bytearray(bank(echo=False))
        instrument = 2 if case.endswith('-only') else 7
        events = bytes((0xE0, instrument, 0xE1, 10, 0xE5, 160, 0xED, 127,
                        0xE7, 96, 16, 127, 0x98, 0x99, 0x9A, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        # Two complete BRR blocks, with a loop beginning at the second.
        # Split the upload inside the first block to exercise span assembly.
        start = 0xEE00 if case.endswith('-upper') else 0x4DB0
        loop = start + (10 if case.endswith('-invalid') else 9)
        patch = bytes((4, 0x8F, 0x6F, 0x40, 6, 0))
        sample = (bytes((0xA0,)) + b'\x11' * 8 +
                  bytes((0xA3, 0x33, 0x33, 0x33, 0x33, 0xDD, 0xDD, 0xDD, 0xDD)))
        if case in ASSET_STREAM_CASES:
            if case == 'asset-stream-sparse-preflight-overflow':
                # Omit the connector records so all 96 runs remain
                # separate. Complete one-shot starts distinguish map
                # rejection from a decoder rejecting a broken chain.
                rejected = 'asset-stream-sparse-catalog-32-split-preflight-96'
                pointers, (blocks,) = split_catalog_layout(rejected)
                directory = b''.join(struct.pack('<HH', *entry) for entry in pointers)
                instruments = bytes((0, 0x8F, 0x6F, 0x40, 6, 0, 31, 0x8E, 0xAF, 0x60, 6, 0))
                chunks = tuple((address, bytes((0xA3,)) + data[1:]) if index < 32 else (address, data)
                               for index, (address, data) in enumerate(blocks[:96]))
                score = bytearray(bank(echo=False))
                events = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                                16, 127, 0x98, 0xE0, 8, 0x99, 0x9A, 0))
                score[0x60:0x90] = events.ljust(48, b'\0')
                return build_cartridge((payload(((0x2B00, score),)),
                                        payload(((0x4B00, directory), (0x4C5A, instruments), *chunks))),
                                       ((16, b'\x49', 1), (52, b'\x41\0\0\0\1', None)),
                                       io_writes=((), ((0x80, 0x57),)))
            if case in RETAINED_SAMPLE_CASES or case in BRIDGED_SAMPLE_CASES:
                return retained_sample_fixture(case)
            if case in RETAINED_OVERLAP_CASES:
                return retained_overlap_fixture(case)
            if case.startswith('asset-stream-capacity'):
                full = case.startswith('asset-stream-capacity-full')
                # Cover the full documented band in the banked witness.
                # The other variants keep their established three-screen form.
                length = 0xEF00 - 0x4DB0 if full else 0x2C00
                first, second = 0x4DB0, 0x4DB0 + length - 9
                sample_a = sample[9:]
                sample_b = bytes((0xA3,)) + bytes((0x55, 0xFF)) * 4
                data = sample_a + bytes(length - len(sample_a) - len(sample_b)) + sample_b
                echo = 15 if case.endswith('-echo') else 0
                track = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                               0xF7, echo, 32, 0, 0xF5, 4 if echo else 0, 16, 24,
                               16, 127, 0x98, 0xE0, 8, 0x99, 0x9A, 0))
                owned[0x60:0x90] = track.ljust(48, b'\0')
                catalog = ((0x4B10, struct.pack('<4H', first, first, second, second)),
                           (0x4C5A, patch + bytes((5, 0x8E, 0xAF, 0x60, 6, 0))))
                chunks = tuple((first + offset, data[offset:offset + 0xFF8])
                               for offset in range(0, len(data), 0xFF8))
                if full:
                    delay = 3 if case in FAST_SAMPLE_STREAM_CASES else 6 if case.endswith('-rapid') else 16
                    return build_cartridge((payload(((0x2B00, bytes(owned)),)),
                                            *(payload((chunk,)) for chunk in chunks[:-1]),
                                            payload(catalog + (chunks[-1],))),
                                           (*((delay, bytes((0x49,)), index) for index in range(1, len(chunks) + 1)),
                                            (35, bytes((0x41, 0, 0, 0, 1)), None)))
                delay = 3 if case in FAST_SAMPLE_STREAM_CASES else 6 if case.endswith('-rapid') else 20
                return build_cartridge((payload(((0x2B00, bytes(owned)),)),
                                        payload((chunks[0],)), payload((chunks[1],)),
                                        payload(catalog + (chunks[2],))),
                                       (*((delay, bytes((0x49,)), index) for index in range(1, 4)),
                                        (35, bytes((0x41, 0, 0, 0, 1)), None)))
            if case.startswith('asset-stream-sparse-'):
                start = 0x4DB0
                if '-catalog' in case:
                    if case in SPLIT_SAMPLE_CATALOGS:
                        return split_sample_catalog_fixture(case)
                    wide = case in WIDE_SAMPLE_CATALOGS
                    count, staged, enable_echo = WIDE_SAMPLE_CATALOGS.get(
                        case, (30, case == 'asset-stream-sparse-staged-catalog', case.endswith('-echo')))
                    first = 0 if wide else 2
                    # Every sample occupies a disjoint range, even when the
                    # catalog arrives separately and in reverse order.
                    samples = tuple((start + index * 0x100, bytes((0xA3, index + 1)) + b'\x11' * 7)
                                    for index in range(count))
                    echo = (0xF7, 15, 32, 0, 0xF5, 4, 16, 24) if enable_echo else ()
                    events = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127,
                                    0xE7, 96, *echo, 16, 127, 0x98, 0xE0, 8, 0x99, 0x9A, 0))
                    owned[0x60:0x90] = events.ljust(48, b'\0')
                    directory = b''.join(struct.pack('<HH', address, address) for address, _ in samples)
                    catalog = ((0x4B00 + first * 4, directory),
                               (0x4C5A, bytes((first, 0x8F, 0x6F, 0x40, 6, 0,
                                               first + count - 1, 0x8E, 0xAF, 0x60, 6, 0))))
                    blocks = (catalog + samples,)
                    if staged:
                        # The second transfer extends the saved region table
                        # out of address order. Bind its catalog on a third screen.
                        middle = count // 2
                        blocks = (samples[middle:], samples[:middle], catalog)
                    wait = 52 if wide else 35
                    io_writes = (*(() for _ in blocks), ((0x80, 0x57),)) if wide else None
                    return build_cartridge((payload(((0x2B00, bytes(owned)),)),
                                            *(payload(group) for group in blocks)),
                                           (*((16, bytes((0x49,)), index) for index in range(1, len(blocks) + 1)),
                                            (wait, bytes((0x41, 0, 0, 0, 1)), None)),
                                           io_writes=io_writes)
                second = 0x4DD0 if case.endswith('-close') else 0xEE00
                if case in (SAME_SCREEN_SAMPLE_OVERLAP, STAGED_SAMPLE_OVERLAP) or case.endswith('-overlap-invalid'):
                    second = start + 8
                events = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127,
                                0xE7, 96, 16, 127, 0x98, 0xE0, 8, 0x99, 0x9A, 0))
                owned[0x60:0x90] = events.ljust(48, b'\0')
                catalog = ((0x4B10, struct.pack('<4H', start, start, second, second)),
                           (0x4C5A, patch + bytes((5, 0x8E, 0xAF, 0x60, 6, 0))))
                parts = ((start, sample[9:]),)
                if not case.endswith('-missing-invalid'):
                    parts += ((second, bytes((0xA3,)) + bytes((0x55, 0xFF)) * 4),)
                score = payload(((0x2B00, bytes(owned)),))
                play = (35, bytes((0x41, 0, 0, 0, 1)), None)
                if '-separate' in case:
                    if case.endswith('-overlap-invalid'):
                        parts = (parts[0], (start + 1, parts[1][1]))
                    if case.endswith('-reverse'):
                        parts = parts[::-1]
                    return build_cartridge((score, *(payload((part,)) for part in parts), payload(catalog)),
                                           (*((16, bytes((0x49,)), index) for index in range(1, 4)), play))
                if case.endswith('-reverse'):
                    return build_cartridge((score, payload(catalog + parts[::-1])), ((16, bytes((0x49,)), 1), play))
                return build_cartridge((score, payload(catalog + parts)), ((8, bytes((0x49,)), 1), play))
            start = 0x7200
            if case.endswith(('-first', '-only')):
                catalog = ((0x4B10, struct.pack('<HH', start, start + 9)),
                           (0x4C30 + 6 * instrument, patch))
                if '-instrument-' in case:
                    catalog = catalog[::-1]
                if case.endswith('-only'):
                    catalog = catalog[:1]
                payloads = (payload(((0x2B00, bytes(owned)),)), payload(((start, sample),)),
                            *(payload((record,)) for record in catalog))
                commands = tuple((6, bytes((0x49,)), index) for index in range(1, len(payloads)))
                return build_cartridge(payloads, commands + ((35, bytes((0x41, 0, 0, 0, 1)), None),))
            sample_address = start + 0xFF4
            loop = sample_address + (10 if case in ('asset-streamed-invalid', 'asset-stream-rapid-invalid') else 9)
            gap = int(case == 'asset-stream-gap-invalid')
            stream = bytes(sample_address - start) + sample
            catalog = ((0x4B10, struct.pack('<HH', sample_address, loop)), (0x4C5A, patch))
            payloads = (payload(((0x2B00, bytes(owned)),)),
                        payload(((start, stream[:0xFF8]),)),
                        payload(((start + 0xFF8 + gap, stream[0xFF8:]),)),
                        payload(catalog))
            delay = 6 if case.startswith('asset-stream-rapid') else 30
            commands = tuple((delay, bytes((0x49,)), index) for index in range(1, len(payloads)))
            return build_cartridge(payloads, commands + ((35, bytes((0x41, 0, 0, 0, 1)), None),))
        asset_chunks = ((0x4B10, struct.pack('<HH', start, loop)),
                        (0x4C5A, patch), (start, sample[:7]), (start + 7, sample[7:]))
        return build_cartridge((payload(((0x2B00, bytes(owned)),)), payload(asset_chunks)),
                               ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))
    if case == ASSET_TUNING_CASE:
        owned = bytearray(bank(echo=False))
        events = bytes((0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96, 16, 127))
        events += b''.join(bytes((0xE0, 7 + index, 0xA5))
                           for index in range(len(ASSET_TUNING_WORDS)))
        owned[0x60:0x90] = (events + b'\0').ljust(48, b'\0')
        directory = struct.pack('<HH', 0x3B00, 0x3B00)
        instruments = b''.join(bytes((4, 0x8F, 0x6F, 0x40)) + word.to_bytes(2, 'big')
                               for word in ASSET_TUNING_WORDS)
        sample = bytes((0xA3, 0x33, 0x33, 0x33, 0x33, 0xDD, 0xDD, 0xDD, 0xDD))
        asset_chunks = ((0x4B10, directory), (0x4C30 + 7 * 6, instruments), (0x3B00, sample))
        return build_cartridge((payload(((0x2B00, bytes(owned)),)), payload(asset_chunks)),
                               ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))
    if case in PAIRED_TREMOLO_CASES:
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        tremolos = ((0xEB, 4, 0x30, 0xB0), (0xEB, 8, 0x50, 0x70))
        for voice, pitch in enumerate((0x98, 0xA4)):
            settings = (0xE0, 2, 0xE1, 20 * voice, 0xED, 127)
            if not voice:
                settings += (0xE5, 160, 0xE7, 96)
            tremolo = tremolos[voice] if case == 'tremolo-paired' else ()
            events = bytes((*settings, *tremolo, 40, 127, pitch,
                            16, 127, pitch + 1, 0xEC, 16, 127, pitch + 2, 0))
            start = 0x60 + 48 * voice
            owned[start:start + 48] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in PAIRED_SLIDE_CASES:
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        slides = ((0xF9, 4, 12, 0xA4), (0xF9, 8, 12, 0x98))
        for voice, pitch in enumerate((0x98, 0xA4)):
            settings = (0xE0, 2, 0xE1, 20 * voice, 0xED, 127)
            if not voice:
                settings += (0xE5, 160, 0xE7, 96)
            slide = slides[voice]
            if case.endswith('-steady') or (case.endswith('-one') and voice):
                slide = ()
            later = (0xF9, 4, 12, 0xC8) if case.endswith('-invalid') and voice else ()
            events = bytes((*settings, 32, 127, pitch, *slide,
                            16, 127, pitch + 1, *later, 16, 127, pitch + 2, 0))
            start = 0x60 + 48 * voice
            owned[start:start + 48] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ENVELOPE_SLIDE_CASES:
        owned = bytearray(bank(echo=False))
        mode = case.split('-', 4)[-1]
        from_pitch = mode == 'from'
        duration = 12 if mode in ('tie', 'retrigger') else 48
        track = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       0xF2 if from_pitch else 0xF1, 1, 16, 0xF4 if from_pitch else 12,
                       duration, 127, 0x98))
        if mode != 'absent':
            delay = {'immediate': 0, 'past-note': 31}.get(mode, 6)
            track += bytes((0xF9, delay, 0 if mode == 'zero' else 6, 0x9F))
        if mode == 'tie':
            track += bytes((36, 127, 0xC8))
        if mode == 'retrigger':
            track += bytes((0xF3,))
        track += bytes((16, 127, 0x9A, 0))
        owned[0x60:0x90] = track.ljust(48, b'\0')
        if '-paired-' in case:
            struct.pack_into('<H', owned, 0x26, 0x2BF0)
            peer = bytes((0xE0, 2, 0xE1, 10, 0xED, 127, 0x70, 0x7F, 0xA0, 0))
            owned[0xF0:0xF0 + len(peer)] = peer
        return build_cartridge((payload(((0x2B00, owned),)),), ((35, b'\x41\0\0\0\1', None),))
    if case in PAIRED_ENVELOPE_CASES:
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        envelopes = ((0xF1, 4, 12, 12), (0xF2, 8, 12, 0xF4))
        for voice, pitch in enumerate((0x98, 0xA4)):
            settings = (0xE0, 2, 0xE1, 20 * voice, 0xED, 127)
            if not voice:
                settings += (0xE5, 160, 0xE7, 96)
            envelope = envelopes[voice] if case == 'pitch-envelope-paired' else ()
            events = bytes((*settings, *envelope, 32, 127, pitch,
                            16, 127, pitch + 1, 0xF3, 16, 127, pitch + 2, 0))
            start = 0x60 + 48 * voice
            owned[start:start + 48] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in PATTERN_LEADING_CASES + PATTERN_CARRY_CASES:
        owned = bytearray(bank(echo=False))
        owned[0x60:0x100] = bytes(0xA0)
        struct.pack_into('<3H', owned, 0x10, 0x2B20, 0x2B30, 0)
        loop = '-loop-' in case
        if loop:
            struct.pack_into('<2H', owned, 0x14, 0xFF, 0x2B12)
        struct.pack_into('<H', owned, 0x34, 0x2BC0)
        carry = case in PATTERN_CARRY_CASES and not case.endswith('-closed')
        leading = {'tie': 0xC8, 'note': 0x9A}.get(case.rsplit('-', 1)[1], 0xC9)
        duration, gate = (32, 0x7F) if carry else (16, 0x5F)
        tracks = [(0x60, (0xE0, 2, 0xE5, 224, 0xE7, 96, duration, gate, 0x98, 0)),
                  (0xC0, (16, 0x7F, leading, 0x99, 0))]
        if '-paired-' in case or case in PATTERN_CARRY_CASES:
            struct.pack_into('<H', owned, 0x26, 0x2B90)
            struct.pack_into('<H', owned, 0x36, 0x2BE0)
            tracks += [(0x90, (0xE0, 2, 16, 0x7F, 0xA0, 0)),
                       (0xE0, (16, 0x7F, 0xA1, 0xA2, 0))]
        if case == 'pattern-carry-absent':
            struct.pack_into('<H', owned, 0x34, 0)
        for offset, events in tracks:
            owned[offset:offset + len(events)] = bytes(events)
        requests = ((35, bytes((0x41, 0, 0, 0, 1)), None),)
        if loop:
            requests += ((100, bytes((0x41, 0, 0, 0, 0x80)), None),)
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),), requests)
    if case in PATTERN_TAIL_PAN_CASES:
        order, control = case.removeprefix('tail-pan-').split('-first-', 1)
        owner = 2 if order == 'ends' else 3
        tail = {'none': (), 'set': (0xE1, 20), 'fade': (0xE2, 12, 20),
                'cancel': (0xE2, 0, 20),
                'set-fade': (0xE1, 4, 0xE2, 12, 20), 'fade-set': (0xE2, 12, 20, 0xE1, 4),
                'set-zero': (0xE1, 4, 0xE2, 0, 20), 'zero-set': (0xE2, 0, 20, 0xE1, 4)}[control]
        owned = bytearray(bank(echo=False))
        owned[0x60:0x100] = bytes(0xA0)
        struct.pack_into('<3H', owned, 0x10, 0x2B20, 0x2B30, 0)
        for voice in (2, 3):
            first = 0x60 + (voice - 2) * 48
            second = 0xC0 + (voice - 2) * 32
            struct.pack_into('<H', owned, 0x20 + 2 * voice, 0x2B00 + first)
            struct.pack_into('<H', owned, 0x30 + 2 * voice, 0x2B00 + second)
            settings = (0xE0, 2, 0xE1, 0 if voice == owner else 10, 0xED, 127)
            if voice == 2:
                settings += (0xE5, 224, 0xE7, 96)
            pitch = 4 * (voice - 2)
            live_fade = (0xE2, 24, 20) if voice == owner and control in (
                'cancel', 'set-zero', 'zero-set') else ()
            track = bytes((*settings, 16, 0x7F, 0x98 + pitch, *live_fade,
                           16, 0x7F, 0x99 + pitch, *(tail if voice == owner else ()), 0))
            next_track = bytes((8, 0x7F, 0xA0 + pitch, 0xA1 + pitch, 16, 0x7F, 0xA2 + pitch, 0))
            owned[first:first + len(track)] = track
            owned[second:second + len(next_track)] = next_track
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in PATTERN_TAIL_GAIN_CASES + SOLO_TAIL_GAIN_CASES:
        solo = case in SOLO_TAIL_GAIN_CASES
        _, _, third, fourth, event = case.split('-', 4)
        control, order = (fourth, 'first') if solo else (third, fourth)
        owner = 2 if order == 'first' else 3
        assignment, ramp = (0xE5, 0xE6) if control == 'song' else (0xED, 0xEE)
        tail = {'fade': (ramp, 12, 64),
                'set-fade': (assignment, 128, ramp, 12, 64),
                'fade-set': (ramp, 12, 64, assignment, 128),
                'cancel': (ramp, 0, 64),
                'live': (), 'replace': (ramp, 12, 32), 'staggered': ()}[event]
        owned = bytearray(bank(echo=False))
        owned[0x60:0x100] = bytes(0xA0)
        struct.pack_into('<3H', owned, 0x10, 0x2B20, 0x2B30, 0)
        for voice in ((2,) if solo else (2, 3)):
            slot = voice - 2
            first, second = 0x60 + slot * 48, 0xC0 + slot * 32
            struct.pack_into('<H', owned, 0x20 + 2 * voice, 0x2B00 + first)
            struct.pack_into('<H', owned, 0x30 + 2 * voice, 0x2B00 + second)
            settings = (0xE0, 2, 0xE1, 20 * slot, 0xED, 224)
            if not slot:
                settings += (0xE5, 224, 0xE7, 96)
            owns_live_fade = voice == owner and event in ('cancel', 'live', 'replace', 'staggered')
            live_fade = (ramp, 24, 64) if owns_live_fade else ()
            # Voice 3 would still be sounding when the shorter peer ends.
            second_length = (24, 127) if voice == owner and event == 'staggered' else ()
            pitch = 4 * slot
            track = bytes((*settings, 16, 127, 0x98 + pitch, *live_fade,
                           *second_length, 0x99 + pitch, *(tail if voice == owner else ()), 0))
            next_track = bytes((8, 127, 0xA0 + pitch, 0xA1 + pitch, 0xA2 + pitch,
                                16, 127, 0xA3 + pitch, 0))
            owned[first:first + len(track)] = track
            owned[second:second + len(next_track)] = next_track
        return build_cartridge((payload(((0x2B00, owned),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in PAN_CANCEL_CASES + PAN_ASSIGN_CASES:
        owned = bytearray(bank(echo=False))
        control = case.split('-', 3)[-1]
        third_length = 4 if control == 'reverse-edge' else 24
        if '-paired-' in case:
            struct.pack_into('<H', owned, 0x26, 0x2B90)
            peer = bytes((0xE0, 2, 0xE1, 10, 0xED, 127,
                          16, 127, 0xA0, 8, 127, 0xA1, third_length, 127, 0xA2, 16, 127, 0xA3, 0))
            owned[0x90:0xC0] = peer.ljust(48, b'\0')
        controls = {'running': (), 'zero': (0xE2, 0, 0), 'set': (0xE1, 0),
                    'set-fade': (0xE1, 4, 0xE2, 16, 20), 'fade-set': (0xE2, 16, 20, 0xE1, 4),
                    'fade-same': (0xE2, 16, 20, 0xE1, 20), 'reverse-edge': (0xE2, 16, 20, 0xE1, 20),
                    'set-zero': (0xE1, 4, 0xE2, 0, 0),
                    'zero-set': (0xE2, 0, 0, 0xE1, 4)}[control]
        after = (0xE2, 4, 0) if control == 'reverse-edge' else ()
        track = bytes((0xE0, 2, 0xE1, 0, 0xED, 127, 0xE5, 224, 0xE7, 96,
                       16, 127, 0x98, 0xE2, 24, 20, 8, 127, 0x99,
                       *controls, third_length, 127, 0x9A, *after, 16, 127, 0x9B, 0))
        owned[0x60:0x90] = track.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in SOLO_GAIN_CASES:
        owned = bytearray(bank(echo=False))
        ramp, change = {
            'solo-song-running': ((0xE6, 24, 96), ()),
            'solo-song-set': ((0xE6, 24, 96), (0xE5, 144)),
            'solo-song-zero': ((0xE6, 24, 96), (0xE6, 0, 180)),
            'solo-voice-running': ((0xEE, 24, 32), ()),
            'solo-voice-set': ((0xEE, 24, 32), (0xED, 90)),
            'solo-voice-zero': ((0xEE, 24, 32), (0xEE, 0, 50)),
        }[case]
        track = bytes((0xE0, 2, 0xE1, 0, 0xED, 127, 0xE5, 224, 0xE7, 96,
                       16, 127, 0x98, *ramp, 8, 127, 0x99,
                       *change, 24, 127, 0x9A, 16, 127, 0x9B, 0))
        owned[0x60:0x90] = track.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in SONG_GAIN_ORDER_CASES + VOICE_GAIN_ORDER_CASES:
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        change = {
            'song-running': (),
            'song-set': (0xE5, 144),
            'song-zero': (0xE6, 0, 180),
            'song-set-fade': (0xE5, 144, 0xE6, 16, 224),
            'song-fade-set': (0xE6, 16, 224, 0xE5, 144),
            'voice-set-fade': (0xED, 64, 0xEE, 24, 32),
            'voice-fade-set': (0xEE, 24, 32, 0xED, 64),
        }[case]
        for voice in range(2):
            settings = (0xE0, 2, 0xE1, 20 * voice, 0xED, 127)
            if not voice:
                settings += (0xE5, 224, 0xE7, 96)
            first, later = (), ()
            if not voice:
                if case in SONG_GAIN_ORDER_CASES:
                    first, later = (0xE6, 24, 96), change
                else:
                    first = change
            pitch = 0x98 + 8 * voice
            track = bytes((*settings, 16, 127, pitch, *first, 8, 127, pitch + 1,
                           *later, 24, 127, pitch + 2, 16, 127, pitch + 3, 0))
            start = 0x60 + 48 * voice
            owned[start:start + 48] = track.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in VOICE_FADE_CASES:
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        action = case.removeprefix('voice-fade-')
        for voice in range(2):
            change = () if action == 'steady' else (0xEE, 24, 127 if voice else 32)
            settings = (0xE0, 2, 0xE1, 20 * voice, 0xED, 45 if voice else 127)
            later = ()
            if not voice:
                settings += (0xE5, 224, 0xE7, 96)
                if action == 'song-fade':
                    change += (0xE6, 24, 64)
                elif action == 'set-before':
                    change = (0xED, 64, *change)
                later = {'set-during': (0xED, 90), 'zero-during': (0xEE, 0, 50)}.get(action, ())
            pitch = 0x98 + 8 * voice
            track = bytes((*settings, 16, 127, pitch, *change, 8, 127, pitch + 1,
                           *later, 24, 127, pitch + 2, 16, 127, pitch + 3, 0))
            start = 0x60 + 48 * voice
            owned[start:start + 48] = track.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in TEMPO_ORDER_CASES:
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        fade = (0xE8, 24, 192)
        cancel = (0xE8, 0, 144)
        set_tempo = (0xE7, 128)
        commands = {
            'tempo-order-set-fade': (*set_tempo, *fade),
            'tempo-order-fade-set': (*fade, *set_tempo),
            'tempo-order-sets-around-fade': (*set_tempo, *fade, 0xE7, 144),
            'tempo-order-cancel-set': (*cancel, *set_tempo),
            'tempo-order-set-cancel': (*set_tempo, *cancel),
            'tempo-order-peer': (*set_tempo, *fade),
        }[case]
        peer = (0xE7, 144) if case == 'tempo-order-peer' else ()
        # An earlier fade makes cancellation visible even if a tempo is
        # assigned immediately before or after cancelling it.
        first = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       16, 127, 0x98, 0xE8, 64, 160, 0x99, *commands,
                       0x9A, 0x9B, 0x9C, 0x9D, 0x9E, 0x9F, 0))
        second = bytes((0xE0, 2, 0xE1, 20, 0xED, 127,
                        16, 127, 0xA0, 0xA1, *peer, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0))
        owned[0x60:0x90] = first.ljust(48, b'\0')
        owned[0x90:0xC0] = second.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in LIVE_TEMPO_CASES:
        owned = bytearray(bank(echo=False))
        paired = '-paired-' in case
        change = {'none': (), 'zero': (0xE8, 0, 144), 'set': (0xE7, 128)}
        first = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       16, 127, 0x98, 0xE8, 64, 192, 0x99, *change[case.rsplit('-', 1)[1]],
                       0x9A, 0x9B, 0x9C, 0x9D, 0x9E, 0x9F, 0))
        owned[0x60:0x90] = first.ljust(48, b'\0')
        if paired:
            struct.pack_into('<H', owned, 0x26, 0x2B90)
            second = bytes((0xE0, 2, 0xE1, 20, 0xED, 127,
                            16, 127, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0))
            owned[0x90:0xC0] = second.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('volume-paired', 'volume-paired-fade', 'volume-paired-steady'):
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        volume = {'volume-paired': (0xE5, 48), 'volume-paired-fade': (0xE6, 24, 48),
                  'volume-paired-steady': ()}[case]
        first = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       16, 127, 0x98, *volume, 48, 127, 0x98, 16, 127, 0x99, 0))
        second = bytes((0xE0, 2, 0xE1, 20, 0xED, 127,
                        16, 127, 0xA0, 48, 127, 0xA0, 16, 127, 0xA1, 0))
        owned[0x60:0x90] = first.ljust(48, b'\0')
        owned[0x90:0xC0] = second.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('tempo-paired', 'tempo-paired-fade', 'tempo-paired-steady'):
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        tempo = {'tempo-paired': (0xE7, 192), 'tempo-paired-fade': (0xE8, 24, 192),
                 'tempo-paired-steady': ()}[case]
        first = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       16, 127, 0x98, *tempo, 0x99, 0x9A, 0x9B, 0x9C, 0x9D, 0))
        second = bytes((0xE0, 2, 0xE1, 20, 0xED, 127,
                        16, 127, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0))
        owned[0x60:0x90] = first.ljust(48, b'\0')
        owned[0x90:0xC0] = second.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case == 'tremolo':
        owned = bytearray(bank(echo=False))
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                        0xEB, 4, 0x30, 0xB0, 56, 127, 0x98, 0x98, 0xEC, 16, 127, 0x99, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case == 'vibrato-fade-paired':
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        for voice in range(2):
            settings = (0xE0, 2, 0xE1, 20 * voice, 0xED, 127)
            if not voice:
                settings += (0xE5, 160, 0xE7, 96)
            duration = 24 * (1 - voice)
            events = bytes((*settings, 0xE3, 4, 0x30, 0xB0, 0xF0, duration,
                            56, 127, 0x98 + voice, 0x98 + voice,
                            0xE4, 16, 127, 0x99 + voice, 0))
            start = 0x60 + voice * 48
            owned[start:start+48] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('vibrato-fade', 'vibrato-fade-zero'):
        owned = bytearray(bank(echo=False))
        settings = (0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96)
        duration = 24 if case == 'vibrato-fade' else 0
        events = bytes((*settings, 0xE3, 4, 0x30, 0xB0, 0xF0, duration,
                        56, 127, 0x98, 0x98, 0xE4, 16, 127, 0x99, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('pitch-envelope-to', 'pitch-envelope-from'):
        owned = bytearray(bank(echo=False))
        opcode = 0xF1 if case.endswith('-to') else 0xF2
        offset = 12 if case.endswith('-to') else 0xF4
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                        opcode, 3, 12, offset, 40, 127, 0x98, 0x9A,
                        0xF3, 16, 127, 0x9C, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('percussion', 'percussion-paired', 'percussion-invalid', 'percussion-resident-tail',
                'percussion-late-owner', 'percussion-late-peer'):
        owned = bytearray(bank(echo=False))
        shared = (0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96)
        first = (0xFA, 7, 16, 127, 0xCA, 0xCB, 0x98, 0xFA, 6, 0xCB, 0x99, 0)
        if case == 'percussion-resident-tail':
            first = (*first[:-2], 0xCD, 0)
        if case == 'percussion-invalid':
            # The first out-of-range percussion index is still rejected.
            first = (*first[:-2], 0xFA, 0x3F, 0xCB, 0)
        if case == 'percussion-paired':
            struct.pack_into('<H', owned, 0x20 + 6, 0x2B90)
            shared = (0xFA, 7, *shared)
            first = (16, 127, 0xCA, 0xCB, 0x98, 0)
            second = bytes((0xE0, 8, 0xE1, 10, 0xED, 127, 16, 127, 0xCB, 0xCA, 0x99, 0))
            owned[0x90:0xC0] = second.ljust(48, b'\0')
        if case.startswith('percussion-late-'):
            struct.pack_into('<H', owned, 0x26, 0x2B90)
            shared = (0xE0, 7, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96, 0xFA, 7)
            owner = (0xFA, 8) if case.endswith('-owner') else ()
            peer = (0xFA, 8) if case.endswith('-peer') else ()
            first = (16, 127, 0xCA, *owner, 16, 127, 0xCA, 0xCA, 0)
            second = bytes((0xE0, 8, 0xE1, 20, 0xED, 127, 8, 127, 0xCB,
                            *peer, 8, 127, 0xCA, 16, 127, 0xCA, 0xCA, 0))
            owned[0x90:0xC0] = second.ljust(48, b'\0')
        owned[0x60:0x90] = bytes((*shared, *first)).ljust(48, b'\0')
        directory = struct.pack('<4H', 0x3B00, 0x3B00, 0x3B09, 0x3B09)
        patch = bytes((4, 0x8F, 0x6F, 0x40, 4, 0, 5, 0x8E, 0xAF, 0x60, 6, 0))
        sample = bytes((0xA3, 0x33, 0x33, 0x33, 0x33, 0xDD, 0xDD, 0xDD, 0xDD,
                        0xA3, 0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF))
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),
                                payload(((0x4B10, directory), (0x4C5A, patch), (0x3B00, sample)))),
                               ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))
    if case == 'echo-restart':
        return compound_echo_score('resize-send', old_delay=1, new_delay=8, replay_after=64)
    if case == 'echo-delay-zero':
        return compound_echo_score('resize-send', old_delay=3, new_delay=0)
    if case in ECHO_CHAIN_PLAYBACK_CASES:
        chain = case.removeprefix('echo-chain-')
        return compound_echo_score('resize-send', old_delay=3, setup_chain=ECHO_RESIZE_CHAINS[chain],
                                   setup_call=chain in CALL_RESIZE_CHAINS, setup_peer=chain in PEER_RESIZE_CHAINS)
    if case in ECHO_PRELOAD_CASES:
        preload_size, delay, replay = ECHO_PRELOAD_CASES[case]
        return compound_echo_score('resize-send', new_delay=delay, replay_after=replay, preload_size=preload_size)
    if case in ('echo-paired-send', 'echo-paired-setup'):
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        change = (0xF5, 8, 24, 0xE0) if case.endswith('-send') else (0xF7, 2, 64, 0)
        first = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       0xF7, 1, 32, 0, 0xF5, 0x0C, 16, 24,
                       16, 127, 0x98, *change, 16, 127, 0x99, 0x9A, 0))
        second = bytes((0xE0, 2, 0xE1, 20, 0xED, 127, 16, 127, 0xA0, 0xA1, 0xA2, 0))
        owned[0x60:0x90] = first.ljust(48, b'\0')
        owned[0x90:0xC0] = second.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('echo-paired', 'echo-paired-zero', 'echo-paired-off'):
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        duration = 0 if case.endswith('-zero') else 24
        end_echo = (0xF6,) if case.endswith('-off') else ()
        first = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       0xF7, 1, 32, 0, 0xF5, 0x0C, 0x20, 0xE8,
                       16, 127, 0x98, 0xF8, duration, 0xE0, 0x30, 8, 127, 0x99,
                       *end_echo, 32, 127, 0x9A, 0))
        second = bytes((0xE0, 2, 0xE1, 20, 0xED, 127, 16, 127, 0xA0,
                        8, 127, 0xA1, 32, 127, 0xA2, 0))
        owned[0x60:0x90] = first.ljust(48, b'\0')
        owned[0x90:0xC0] = second.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('echo-slide', 'echo-slide-zero', 'echo-slide-off'):
        owned = bytearray(bank(echo=False))
        fade = (0xF8, 0 if case.endswith('-zero') else 24, 0xE0, 0x30)
        end_echo = (0xF6,) if case.endswith('-off') else ()
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                        0xF7, 1, 32, 0, 0xF5, 4, 0x20, 0xE8,
                        16, 127, 0x98, *fade, 8, 127, 0x99, *end_echo,
                        32, 127, 0x9A, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('pitch-slide-up', 'pitch-slide-down', 'pitch-slide-asset', 'pitch-slide-invalid'):
        owned = bytearray(bank(echo=False))
        notes = (0xA4, 0x98) if case.endswith('-down') else (0x98, 0xA4)
        destination = 0xC8 if case.endswith('-invalid') else notes[1]
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                        48, 127, notes[0], 0xF9, 6, 16, destination, 16, 127, 0x9A, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        transfers = [payload(((0x2B00, bytes(owned)),))]
        commands = []
        if case.endswith('-asset'):
            transfers.append(payload(assets(descriptor=(2, 0x8E, 0xAF, 0, 0x06, 0))))
            commands.append((4, bytes((0x49,)), 1))
        commands.append((35, bytes((0x41, 0, 0, 0, 1)), None))
        return build_cartridge(transfers, commands)
    if case in ('asset-extended', 'asset-extended-invalid'):
        invalid = case.endswith('-invalid')
        owned = bytearray(bank(echo=False))
        events = bytes((0xE0, 40, 0xE1, 10, 0xE5, 160, 0xED, 127,
                        0xE7, 96, 16, 127, 0x98, 0xE0, 63, 0x99, 0x9A, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        directory = struct.pack('<HH', 0x3B00, 0x3B00)
        last_directory = struct.pack('<HH', 0x3B09, 0x3B0A if invalid else 0x3B09)
        instrument = bytes((17, 0x8F, 0x6F, 0x40, 0x06, 0))
        last_instrument = bytes((31, 0x8E, 0xAF, 0x60, 0x06, 0))
        sample = bytes((0xA3, 0x33, 0x33, 0x33, 0x33, 0xDD, 0xDD, 0xDD, 0xDD,
                        0xA3, 0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF))
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),
                                payload(((0x4B44, directory), (0x4D20, instrument),
                                         (0x4B7C, last_directory), (0x4DAA, last_instrument),
                                         (0x3B00, sample)))),
                               ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))
    if case == 'effects-allocation':
        owned = bytearray(bank(echo=False))
        struct.pack_into('<8H', owned, 0x20, 0, 0, 0, 0, 0, 0, 0x2B60, 0)
        sound = bytes((0x41, 0x80, 0x80, 0, 1))
        effect_a = bytes((0x41, 0x19, 0x80, 0, 0))
        effect_b = bytes((0x41, 0x80, 3, 0, 0))
        stop = bytes((0x41, 0x80, 0x80, 0, 0x80))
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127,
                       0xE7, 96, 48, 127, 0x98, 0x99, 0x9A, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, sound, None), (6, effect_a, None), (13, effect_b, None),
                                (90, stop, None)))
    if case in ('asset-pair', 'asset-pair-invalid', 'asset-packed', 'asset-packed-invalid'):
        packed = case.startswith('asset-packed')
        second_instrument = 8 if packed else 29
        second_source = 5 if packed else 14
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        notes = ((0x60, (0xE0, 7, 0xE1, 0x00, 0xE5, 160, 0xED, 127,
                         0xE7, 96, 16, 127, 0x98, 0xE0, second_instrument, 0x99, 0x9A, 0)),
                 (0x90, (0xE0, second_instrument, 0xE1, 20, 0xED, 127,
                         16, 127, 0x98, 0xE0, 7, 0x99, 0x9A, 0)))
        for offset, events in notes:
            owned[offset:offset+48] = bytes(events).ljust(48, b'\0')
        # The second source uses a different sample. The malformed control points to
        # a non-header address on a looping sample.
        second_loop = 0x3B0A if case.endswith('-invalid') else 0x3B09
        samples = bytes((0xA3, 0x33, 0x33, 0x33, 0x33, 0xDD, 0xDD, 0xDD, 0xDD,
                         0xA3, 0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF, 0x55, 0xFF))
        first_directory = struct.pack('<HH', 0x3B00, 0x3B00)
        second_directory = struct.pack('<HH', 0x3B09, second_loop)
        first_descriptor = bytes((4, 0x8F, 0x6F, 0x40, 0x06, 0))
        second_descriptor = bytes((second_source, 0x8E, 0xAF, 0x60, 0x02, 0))
        if packed:
            asset_chunks = ((0x4B10, first_directory + second_directory),
                            (0x4C5A, first_descriptor + second_descriptor), (0x3B00, samples))
        else:
            asset_chunks = ((0x4B10, first_directory), (0x4B38, second_directory),
                            (0x4C5A, first_descriptor), (0x4CDE, second_descriptor),
                            (0x3B00, samples))
        return build_cartridge((payload(((0x2B00, bytes(owned)),)), payload(asset_chunks)),
                               ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))
    if case in ('asset-redirect', 'asset-redirect-invalid'):
        owned = bytearray(bank(echo=False))
        events = bytes((0xE0, 7, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       16, 127, 0x98, 0x99, 0x9A, 0))
        owned[0x60:0x90] = events.ljust(48, b'\0')
        directory = struct.pack('<HH', 0x3B00, 0x3B00)
        instrument = bytes((4, 0x8F, 0x6F, 0x40, 0x06, 0))
        sample = bytes((0xA3, 0x33, 0x33, 0x33, 0x33, 0xDD, 0xDD, 0xDD, 0xDD))
        source = 5 if case.endswith('-invalid') else 4
        assets_frame = payload(((0x4B00 + source * 4, directory),
                                (0x4C30 + 7 * 6, instrument), (0x3B00, sample)))
        return build_cartridge((payload(((0x2B00, bytes(owned)),)), assets_frame),
                               ((4, bytes((0x49,)), 1), (35, bytes((0x41, 0, 0, 0, 1)), None)))
    if case in ('inherit-solo', 'inherit-paired'):
        owned = bytearray(bank(echo=False))
        owned[0x60:0xF0] = bytes(144)
        struct.pack_into('<3H', owned, 0x10, 0x2B20, 0x2B30, 0)
        struct.pack_into('<H', owned, 0x34, 0x2BC0)
        if case == 'inherit-paired':
            struct.pack_into('<H', owned, 0x26, 0x2B90)
            struct.pack_into('<H', owned, 0x36, 0x2BE0)
        for offset, events in (
                (0x60, (0xE0, 2, 0xE1, 0x80, 0xE5, 160, 0xED, 127,
                        0xE7, 96, 16, 0x7F, 0x98, 0)),
                (0x90, (0xE0, 2, 0xE1, 0x54, 0xED, 100, 24, 0x6F, 0x99, 0)),
                (0xC0, (0xA0, 0x9F, 0)), (0xE0, (0x9E, 0x9F, 0))):
            owned[offset:offset + len(events)] = bytes(events)
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case == 'mix-slide-paired':
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        first = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       16, 127, 0x98, 0xE2, 16, 20, 64, 127, 0x99, 16, 127, 0x9A, 0))
        second = bytes((0xE0, 2, 0xE1, 20, 0xED, 127,
                        24, 127, 0x99, 0xE2, 24, 0, 56, 127, 0x9A, 16, 127, 0x9B, 0))
        owned[0x60:0x90] = first.ljust(48, b'\0')
        owned[0x90:0xC0] = second.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case.startswith('mix-slide-'):
        owned = bytearray(bank(echo=False))
        owned[0x60:0x90] = bytes(48)
        command = {'mix-slide-pan': (0xE2, 24, 20),
                   'mix-slide-voice': (0xEE, 24, 16),
                   'mix-slide-global': (0xE6, 24, 16),
                   'mix-slide-pan-zero': (0xE2, 0, 20)}[case]
        events = bytes((0xE0, 2, 0xE1, 0, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       0xE3, 0, 0, 0, 16, 127, 0x98, *command,
                       48, 127, 0x99, 16, 127, 0x9A, 0))
        owned[0x60:0x60 + len(events)] = events
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('pan-phase', 'pan-phase-paired'):
        owned = bytearray(bank(echo=False))
        palettes = ((0x0A, 0x8A, 0x4A, 0xCA, 0x80, 0x54, 0x2A),)
        if case == 'pan-phase-paired':
            palettes += ((0xCA, 0x4A, 0x8A, 0x0A, 0x54, 0x80, 0x0A),)
            struct.pack_into('<H', owned, 0x26, 0x2B90)
        for voice, pans in enumerate(palettes):
            events = bytes((0xE0, 2, 0xED, 127))
            if not voice:
                # This setting precedes the first timed event on both tracks.
                events = bytes((0xE0, 2, 0xE5, 160, 0xED, 127, 0xE7, 96))
            events += bytes((16, 127))
            for index, pan in enumerate(pans):
                events += bytes((0xE1, pan, 0x98 + index))
            events += bytes(1)
            start = 0x60 + voice * 0x30
            owned[start:start + 0x30] = events.ljust(0x30, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('repeat-two', 'repeat-loop', 'repeat-invalid'):
        owned = bytearray(bank(echo=False))
        struct.pack_into('<5H', owned, 0x10, 0x2B20, 2 if case != 'repeat-loop' else 255,
                         0x2B10 if case != 'repeat-invalid' else 0x2B22, 0x2B40, 0)
        sound = bytes((0x41, 0, 0, 0, 1))
        requests = ((35, sound, None),)
        if case == 'repeat-loop':
            # Request stop late enough to test multiple iterations and
            # early enough to observe silence after the release.
            stop = bytes((0x41, 0, 0, 0, 0x80))
            requests += ((120, sound[:1], None), (120, stop, None))
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),), requests)
    if case in ('poly-tie', 'poly-tie-rest', 'poly-tie-invalid'):
        owned = bytearray(bank(echo=False))
        owned[0x60:0xC0] = bytes(96)
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        for index in range(2):
            events = bytes((0xE0, 2, 0xE1, 10, 0xED, 127))
            if not index:
                events += bytes((0xE5, 160, 0xE7, 96))
                notes = {'poly-tie': (0x98, 0xC8, 0xA0),
                         'poly-tie-rest': (0x98, 0xC9, 0xA0),
                         'poly-tie-invalid': (0xC8, 0xC9, 0xA0)}[case]
            else:
                notes = (0x99, 0x9B, 0x9D)
            events += bytes((16, 0x7F, *notes, 0))
            start = 0x60 + index * 0x30
            owned[start:start + len(events)] = events
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('long-form', 'long-form-invalid'):
        owned = bytearray(0x1C0)
        struct.pack_into('<H', owned, 0, 0x2B20)
        for index in range(12):
            pattern = 0x40 + 16 * index
            track = 0x100 + 16 * index
            struct.pack_into('<H', owned, 0x20 + index * 2, 0x2B00 + pattern)
            struct.pack_into('<H', owned, pattern + 4, 0x2B00 + track)
            events = bytes((0xE0, 2, 0xE1, 10, 0xED, 127))
            if not index:
                events += bytes((0xE5, 160, 0xE7, 96))
            note = 0xFF if index == 11 and case == 'long-form-invalid' else 0x98 + index
            events += bytes((8, 0x7F, note, 0))
            owned[track:track + len(events)] = events
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('vibrato-paired', 'vibrato-paired-steady'):
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        for voice in range(2):
            events = bytes((0xE0, 2, 0xE1, 20 * voice, 0xED, 127))
            if not voice:
                events += bytes((0xE5, 160, 0xE7, 96))
            active = case == 'vibrato-paired'
            if active:
                events += bytes((0xE3, 4 + 4 * voice, 0x24 - 8 * voice, 0x38 + 0x20 * voice))
            events += bytes((48, 0x7F, 0x98 + voice))
            if active:
                events += bytes((0xE4,))
            events += bytes((16, 0x7F, 0x9A + voice, 0))
            start = 0x60 + voice * 48
            owned[start:start+48] = events.ljust(48, b'\0')
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('vibrato', 'vibrato-steady'):
        owned = bytearray(bank(echo=False))
        owned[0x60:0x90] = bytes(48)
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96))
        if case == 'vibrato':
            events += bytes((0xE3, 4, 0x24, 0x38))
        events += bytes((48, 0x7F, 0x98))
        if case == 'vibrato':
            events += bytes((0xE4,))
        events += bytes((16, 0x7F, 0x99, 0))
        owned[0x60:0x60 + len(events)] = events
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('tempo-fade', 'tempo-zero', 'tempo-steady'):
        owned = bytearray(bank(echo=False))
        owned[0x60:0x90] = bytes(48)
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127,
                        0xE7, 96, 16, 0x7F, 0x98, 0x99))
        if case != 'tempo-steady':
            events += bytes((0xE8, 32 if case == 'tempo-fade' else 0, 192))
        events += bytes((0x9A, 0x9B, 0x9C, 0x9D, 0x9E, 0))
        owned[0x60:0x60 + len(events)] = events
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case in ('transpose', 'tune'):
        owned = bytearray(bank(echo=False))
        owned[0x60:0xC0] = bytes(96)
        struct.pack_into('<H', owned, 0x26, 0x2B90)
        for index in range(2):
            events = bytes((0xE0, 2, 0xE1, 10, 0xED, 127))
            if index == 0:
                events += bytes((0xE5, 160, 0xE7, 96))
            events += bytes((16, 0x7F, 0x98))
            if case == 'tune':
                events += bytes((0xF4, 0xFF if index else 0x80, 0x98, 0x98, 0xF4, 0, 0x98, 0))
            elif index == 0:
                events += bytes((0xEA, 3, 0x98, 0xE9, 5, 0x98, 0xEA, 0, 0x98, 0xE9, 0, 0x98, 0))
            else:
                events += bytes((0xEA, 0xFE, 0x98, 0x98, 0xEA, 0, 0x98, 0x98, 0))
            at = 0x60 + 0x30 * index
            owned[at:at + len(events)] = events
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    if case == 'directory':
        songs = (4, 8, 15, 16)
        directory = bytearray(0xB0)
        for index, song in enumerate(songs):
            root = 0x20 + index * 4
            pattern = 0x30 + index * 16
            track = 0x70 + index * 16
            struct.pack_into('<H', directory, 2 * (song - 1), 0x2B00 + root)
            struct.pack_into('<H', directory, root, 0x2B00 + pattern)
            struct.pack_into('<H', directory, pattern + 4, 0x2B00 + track)
            events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127,
                           0xE7, 96, 16, 0x7F, 0x98 + index, 0))
            directory[track:track + len(events)] = events
        requests = tuple((32, bytes((0x41, 0, 0, 0, song)), None) for song in songs)
        return build_cartridge((payload(((0x2B00, bytes(directory)),)),), requests)
    if case.startswith('voice-'):
        voice = int(case.removeprefix('voice-'))
        if not 0 <= voice < 8:
            raise ValueError('voice index must be 0..7')
        owned = bytearray(bank(echo=False))
        struct.pack_into('<H', owned, 0x24, 0)
        struct.pack_into('<H', owned, 0x20 + 2 * voice, 0x2B60)
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    score = bank(fault=fault, echo=case != 'dry')
    if case in ('tie', 'tie-rest', 'tie-invalid'):
        owned = bytearray(bank(echo=False))
        owned[0x60:0x90] = bytes(48)
        first = 0xC8 if case == 'tie-invalid' else 0x9A
        continuation = 0xC9 if case == 'tie-rest' else 0xC8
        events = bytes((0xE0, 2, 0xE1, 10, 0xE5, 160, 0xED, 127, 0xE7, 96,
                       16, 0x2F, first, 16, 0x2F, continuation, 16, 0x7F, 0xA0, 0))
        owned[0x60:0x60 + len(events)] = events
        return build_cartridge((payload(((0x2B00, bytes(owned)),)),),
                               ((35, bytes((0x41, 0, 0, 0, 1)), None),))
    score_frame = payload(((0x2B00, score),))
    # Authored instrument-2 binding and looping BRR, different from residents.
    asset_frame = payload(assets())
    sound = lambda song, attr=0: bytes((0x41,0,0,attr,song))
    if case in ('complete', 'dry'):
        return build_cartridge((score_frame,), ((16,sound(1),None),))
    if case == 'split-assets':
        return build_cartridge((score_frame,asset_frame), ((4,bytes((0x49,)),1),(16,sound(1),None)))
    if case == 'upload-lcd-off':
        # Stop the LCD at the first VBlank after SOU_TRN. No complete
        # transfer frame can follow, but the original resident SOUND
        # request must eventually play with the LCD still off.
        return build_cartridge((score_frame,), ((1, bytes((0x41, 1)), None),),
                               io_writes=(((0x40, 0),),))
    if case == 'switch':
        return build_cartridge((score_frame,), ((16,sound(1),None),(4,sound(2),None),(4,sound(3),None)))
    if case == 'stop':
        # Allow upload completion and one audible onset on either host
        # clock before asking the driver to stop the active score.
        return build_cartridge((score_frame,), ((16,sound(1),None),(12,sound(128),None)))
    if case in ('effects', 'effects-after-startup'):
        begin_effect = bytes((0x41, 0x80, 0x19, 0, 0))
        stop_effect = bytes((0x41, 0x80, 0x80, 0, 0))
        return build_cartridge((score_frame,), ((16,sound(1),None), (10,begin_effect,None),
            (8,sound(128),None), (12,stop_effect,None)), lead_frames=90 if case.endswith('startup') else 0)
    if case == 'fade':
        start = bytes((0x41, 0, 0x19, 0, 0))
        mute = bytes((0x41, 0, 0, 0x0C, 0))
        unmute = bytes((0x41, 0, 0, 0, 0))
        stop = bytes((0x41, 0, 0x80, 0, 0))
        return build_cartridge((score_frame,), ((16,start,None), (115,mute,None),
            (108,unmute,None), (112,stop,None)))
    if case == 'mute':
        return build_cartridge((score_frame,), ((16,sound(1,0x8C),None),))
    if case == 'unmute':
        return build_cartridge((score_frame,), ((16,sound(1,0x8C),None),(4,sound(0),None)))
    if case == 'upload-active':
        return build_cartridge((score_frame,asset_frame), ((16,sound(1),None),(4,bytes((0x49,)),1),(16,sound(2),None)))
    if case == 'code-write':
        return build_cartridge((payload(((0x0800,bytes(8)),)),), ((16,sound(1),None),))
    if case == 'asset-only-cold':
        return build_cartridge((asset_frame,), ((16,sound(1),None),))
    if case in ('asset-wrap', 'asset-overflow'):
        address = 0xFFF8 if case == 'asset-wrap' else 0x4CF8
        return build_cartridge((payload(((address,bytes(8 if case == 'asset-wrap' else 9)),)),), ((16,sound(1),None),))
    if case == 'bad-entry':
        return build_cartridge((payload(((0x2B00,score),),0x0800),), ((16,sound(1),None),))
    raise ValueError('unknown fixture case')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', default='complete')
    parser.add_argument('--fault')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        image = build(args.case, args.fault)
        with args.output.open('xb') as output:
            output.write(image)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(hashlib.sha256(image).hexdigest())
