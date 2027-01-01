#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare DSP-visible echo command order using an authored two-voice score."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import (
    CALL_RESIZE_CHAINS, ECHO_RESIZE_CHAINS, ECHO_RESIZE_FOLLOW, PEER_RESIZE_CHAINS, compound_echo_score,
)
from check_sgb_portable_duet import observe, verify_echo_chords


CASES = ('send', 'fade', 'send-fade', 'fade-send', 'active-fade-send', 'off-fade', 'fade-off',
         'send-fade-off', 'send-off-fade', 'fade-send-off', 'fade-off-send',
         'off-send-fade', 'off-fade-send', 'send-off', 'off-send', 'send-resize', 'resize-send',
         'assign-fade-send', 'send-fade-assign', 'feedback-send', 'send-feedback', 'feedback')
ORDER_GROUPS = {
    'pairs': ('send-fade', 'fade-send', 'active-fade-send', 'off-fade', 'fade-off'),
    'send-first': ('send-fade-off', 'send-off-fade', 'send-off'),
    'fade-first': ('fade-send-off', 'fade-off-send'),
    'inhibit-first': ('off-send-fade', 'off-fade-send', 'off-send'),
    'reassign': ('assign-fade-send', 'send-fade-assign'),
    'feedback': ('feedback-send', 'send-feedback'),
    'filter': ('feedback-send', 'send-feedback', 'resize-send'),
    'resize': ('send-resize', 'resize-send'),
}
RESIZE_CASES = (('resize-send', 3, 0), ('send-resize', 0, 3), ('resize-send', 3, 4))
RESIZE_FOLLOW_GROUPS = {
    'resize-follow': (('resize', 4), ('resize', 7), ('resize', 13), ('send', 7), ('feedback', 7)),
    'resize-inhibit': (('inhibit', 7), ('inhibit', 13)),
    'resize-fade': (('fade', 7), ('fade', 13)),
}
RESIZE_CHAIN_GROUPS = {
    'resize-chains': ('shrink', 'grow', 'return', 'same-delay', 'feedback-only', 'three-setups'),
    'resize-call-chains': ('call-return', 'six-setups'),
    'resize-peer-chains': PEER_RESIZE_CHAINS,
    'resize-timer-controls': ('ordered-holdout', 'permuted-holdout', 'zero-holdout', 'wide-guard'),
    'resize-solo-chains': ('shrink', 'return', 'call-return'),
    'resize-deadlines': ('ordered-holdout', 'permuted-holdout', 'zero-holdout', 'wide-guard'),
}
STEPS = {'send-fade': (0x28, 0x2C), 'fade-send': (0x28, 0x24),
         'active-fade-send': (0x28, 0x24), 'off-fade': (0, 0x06), 'fade-off': (0, 0xFC),
         'send-fade-off': (0, 0x04), 'send-off-fade': (0, 0x06), 'fade-send-off': (0, 0xFC),
         'fade-off-send': (0x28, 0x24), 'off-send-fade': (0x28, 0x2C), 'off-fade-send': (0x28, 0x2E),
         'assign-fade-send': (0x28, 0x29), 'send-fade-assign': (0x68, 0x6C)}
ECHO_REGISTERS = {0x4D, 0x2C, 0x3C, 0x6C, 0x7D, 0x6D, 0x0D}
FILTER_REGISTERS = frozenset(range(0x0F, 0x80, 16))
MIXER_ORDER = (0x4D, 0x0D, 0x3C, 0x2C)


def ordered_mixer(writes):
    return (tuple(register for _, register, _ in writes) == MIXER_ORDER
            and in_time_order(writes))


def in_time_order(writes):
    return all(before[0] < after[0] for before, after in zip(writes, writes[1:]))


def reduce_writes(trace, onset, *, observe_filter=False, end_cycle=155000):
    watched = ECHO_REGISTERS | FILTER_REGISTERS if observe_filter else ECHO_REGISTERS
    last = {}
    changes = []
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            cycle, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
            if address in watched and last.get(address) != value:
                last[address] = value
                if -180000 < cycle - onset < end_cycle:
                    changes.append((cycle - onset, address, value))
    return changes


def read_ring_state(trace, onset):
    states = []
    snapshot = None
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'G':
                continue
            cycle, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
            if address in (0x6C, 0x6D, 0x7D):
                if snapshot is not None:
                    raise ValueError('incomplete echo ring snapshot')
                snapshot = {'cycle': cycle - onset, 'register': address, 'value': value}
            elif snapshot is not None and snapshot['cycle'] == cycle - onset:
                field = len(snapshot) - 3
                if address != field:
                    raise ValueError('echo ring fields out of order')
                snapshot[('offset', 'length', 'base_page')[field]] = value
                if field == 2:
                    states.append(snapshot)
                    snapshot = None
            else:
                raise ValueError('echo ring snapshot has no matching DSP write')
    if snapshot is not None or not states:
        raise ValueError('missing echo ring snapshot')
    return states


def reduce_timer_polls(path, onset, writes):
    """Count hardware timer ticks between the observed echo writes."""
    data = json.loads(path.read_text())
    if data['format'] != 'gbb-apu-bus-v2' or not 1 <= len(data['events']) <= 262144:
        raise ValueError('incompatible APU timer trace')
    edges = [(2 * tick, reg, value) for tick, reg, value in writes
             if tick >= -12000 and reg in (0x6C, 0x7D, 0x4D)]
    events = data['events']
    if not edges or events[-1]['spc_half_clock'] - 2 * onset < edges[-1][0]:
        raise ValueError('APU bus trace missed the last echo write')
    polls = [(row['spc_half_clock'] - 2 * onset, row['address'], row['value'])
             for row in events if row['kind'] == 'R' and row['value']
             and 0xFD <= row['address'] <= 0xFF]
    summary = []
    for (start, _, _), (end, reg, value) in zip(edges, edges[1:]):
        ticks = [0, 0, 0]
        last = [None, None, None]
        for time, address, count in polls:
            if start < time <= end:
                ticks[address - 0xFD] += count
                last[address - 0xFD] = end - time
        summary.append({'from_half_clock': start, 'to_half_clock': end, 'register': reg,
                        'value': value, 'ticks': ticks, 'last_poll_age_half_clocks': last})
    timer_registers = (0xF1, 0xFA, 0xFB, 0xFC)
    config = [(row['spc_half_clock'] - 2 * onset, row['address'], row['value'])
              for row in events if row['kind'] == 'W' and row['address'] in timer_registers
              and row['spc_half_clock'] <= 2 * onset + edges[-1][0]]
    # Keep only nonzero polls in the echo window. Adjacent reads can be
    # farther apart than one tick and then report several ticks at once.
    return {'intervals': summary, 'configuration': config,
            'polls': [poll for poll in polls if edges[0][0] <= poll[0] <= edges[-1][0]]}


def run(args):
    model = args.model
    images = args.images.resolve()
    program = images / f'{model}.program.rom'
    boot = images / ('sgb.boot.rom' if args.original and model == 'sgb1' else f'{model}.boot.rom')
    ipl = images / 'spc700.rom'
    with TemporaryDirectory(prefix='gbb-sgb-echo-order-') as name:
        work = Path(name)
        game, inputs, trace = work / 'echo.gb', work / 'input.txt', work / 'events.csv'
        old_delay, new_delay = ((3, 3) if 'feedback' in args.case else (args.old_delay, args.new_delay))
        setup_chain = ECHO_RESIZE_CHAINS[args.resize_chain] if args.resize_chain else ()
        new_delay = setup_chain[-1][0] if setup_chain else new_delay
        game.write_bytes(compound_echo_score(args.case, old_delay=old_delay, new_delay=new_delay,
                                             follow=args.follow_resize, hold=args.hold,
                                             filter_id=args.filter_id, replay_after=args.replay_after,
                                             setup_chain=setup_chain,
                                             setup_call=args.resize_chain in CALL_RESIZE_CHAINS,
                                             setup_peer=args.resize_chain in PEER_RESIZE_CHAINS,
                                             first_chord=args.first_chord, solo=args.solo,
                                             tail_ticks=args.tail_ticks, continuation=args.continuation))
        inputs.write_text('GBB SGB input v1\n0 none\n')
        steps = '5200000'
        if args.original:
            steps = '14500000' if args.resize_chain == 'wide-guard' else '12500000'
        command = [args.trace.resolve(), program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   steps, '--sound-event-trace-output', trace]
        if args.original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        if args.ring_state:
            command.append('--echo-ring-trace')
        if args.timer_polls:
            bus = work / 'apu-bus.json'
            command.extend(('--apu-bus-output', bus, '--timer-poll-trace'))
        result = subprocess.run(command, capture_output=True, timeout=420)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            detail = result.stderr.decode(errors='replace').splitlines()
            message = '\n'.join(detail[-16:])
            raise ValueError(f'GBB trace exited with {result.returncode} before the observation bound'
                             + (f'\n{message}' if message else ''))
        keyons = observe(trace)
        if args.solo:
            pitches = (1068, 1200) if args.continuation else (1068, 1132, 1200)
            expected = [(4, {2: pitch}) for pitch in pitches]
            if [(mask, voices) for _, mask, voices in keyons] != expected:
                raise ValueError(f'wrong solo pitches during the echo command: {keyons}')
            onset = keyons[0 if args.continuation else 1][0]
        elif args.replay_after is None:
            _, onset, _ = verify_echo_chords(keyons)
        else:
            verify_echo_chords(keyons[:3])
            onset, _, _ = verify_echo_chords(keyons[3:])
        if args.resize_chain == 'wide-guard':
            end_cycle = 700000
        elif args.resize_chain or args.timer_polls or args.continuation:
            end_cycle = 300000
        else:
            end_cycle = 155000
        report = {'model': model, 'original': args.original, 'case': args.case,
                  'old_delay': old_delay, 'new_delay': new_delay, 'keyons': keyons,
                  'follow_resize': args.follow_resize, 'hold': args.hold, 'filter_id': args.filter_id,
                  'echo_writes': reduce_writes(trace, onset, observe_filter=args.filter_id != 0,
                                               end_cycle=end_cycle),
                  'sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                             for image in (game, program, boot, ipl)}}
        if args.ring_state:
            report['echo_ring'] = read_ring_state(trace, onset)
        if args.timer_polls:
            report['echo_timer_polls'] = reduce_timer_polls(bus, onset, report['echo_writes'])
        if args.replay_after is not None:
            report['replay_after'] = args.replay_after
        if setup_chain:
            report.update(resize_chain=args.resize_chain, setup_chain=setup_chain)
        if args.first_chord != 16:
            report['first_chord'] = args.first_chord
        if args.solo:
            report['solo'] = True
        if args.tail_ticks is not None:
            report['tail_ticks'] = args.tail_ticks
        if args.continuation:
            report['continuation'] = args.continuation
        return report


def verify_resize(report):
    old_delay, new_delay = report['old_delay'], report['new_delay']
    if old_delay == new_delay:
        raise ValueError('the resize witness must change the delay')
    writes = report['echo_writes']
    mixer = {0x4D: 4, 0x0D: 0x40, 0x2C: 0x30, 0x3C: 0x28}
    flags = [(time, value) for time, register, value in writes if time > -5000 and register == 0x6C]
    if (len(flags) != 2 or not flags[0][0] < 0 < flags[1][0]
            or not flags[0][1] & 0x20 or flags[1][1] & 0x20):
        raise ValueError(f'expected one write inhibit before KON and one later release: {flags}')
    inhibited, enabled = flags[0][0], flags[1][0]
    guard = enabled - inhibited
    if not 12288 * old_delay <= guard <= 16384 * old_delay + 14000:
        raise ValueError(f'write-inhibit guard {guard} outside the old-delay envelope')
    muted = {register: value for time, register, value in writes if time < inhibited}
    if any(muted.get(register) != 0 for register in mixer):
        raise ValueError(f'mixer still live when writes were inhibited: {writes}')
    before_chord = {register: value for time, register, value in writes if inhibited <= time < 0}
    if before_chord.get(0x7D) != new_delay or before_chord.get(0x6D) != 0xFF - (new_delay << 3):
        raise ValueError(f'new echo delay or address was not published before KON: {before_chord}')
    restored = [(time, register, value) for time, register, value in writes
                if time >= inhibited and register in mixer]
    if len(restored) != len(mixer) or {reg: value for _, reg, value in restored} != mixer:
        raise ValueError(f'mixer was not restored once with the due levels: {restored}')
    if not ordered_mixer(restored) or not enabled < restored[0][0]:
        raise ValueError(f'expected write enable, send, feedback, then returns: {restored}')
    wait = restored[0][0] - enabled
    # Clock phase varies across the two reference boards. The paired
    # sweep bounds the nonzero delay separately from the old-ring guard.
    target = 12288 * new_delay
    if not max(1, target - 4096) <= wait <= (target + 4096 if new_delay else 512):
        raise ValueError(f'mixer wait {wait} after write enable outside the new-delay envelope')


def verify(report):
    case = report['case']
    if report.get('continuation'):
        # A tie or rest does not issue KON. Anchor its feedback write to
        # the previous note and observe through the following keyed note.
        writes = [write for write in report['echo_writes'] if write[0] > 75000]
        if (len(writes) != 1 or writes[0][0] >= 95000
                or tuple(writes[0][1:]) != (0x0D, 0x40)):
            raise ValueError(f'feedback changed outside the solo {report["continuation"]}: {writes}')
        return
    if report.get('tail_ticks'):
        verify_resize_tail(report)
        return
    if report.get('resize_chain'):
        verify_resize_chain(report)
        return
    if report.get('filter_id'):
        verify_filter(report)
        report = {**report, 'echo_writes': [write for write in report['echo_writes']
                                           if write[1] not in FILTER_REGISTERS]}
    if 'resize' in case:
        if report.get('follow_resize'):
            verify_resize_follow(report)
            return
        verify_resize(report)
        return
    writes = report['echo_writes']
    if 'feedback' in case:
        if case == 'feedback':
            recent = [(time, register, value) for time, register, value in writes if time > -12000]
            if (len(recent) != 1 or not 0 < recent[0][0] < 2048
                    or tuple(recent[0][1:]) != (0x0D, 0x40)):
                raise ValueError(f'feedback-only setup did not publish once after the note: {recent}')
            return
        recent = [(time, register, value) for time, register, value in writes if time > -24000]
        if any(register in (0x6C, 0x7D, 0x6D) for _, register, _ in recent):
            raise ValueError(f'feedback changed the ring or write inhibit: {recent}')
        expected = {0x4D: 4, 0x0D: 0x40, 0x2C: 0x30, 0x3C: 0x28}
        actual = {register: (time, value) for time, register, value in recent if register in expected}
        if (len(recent) != len(expected) or actual.keys() != expected.keys()
                or any(not 0 < time < 2048 or value != expected[register]
                       for register, (time, value) in actual.items())):
            raise ValueError(f'feedback or sends were not published once after the due chord: {recent}')
        if not ordered_mixer(recent):
            raise ValueError(f'feedback was published out of order: {recent}')
        return
    early = {register: value for cycle, register, value in writes if cycle < 0}
    if early.get(0x4D) != 0x0C or early.get(0x7D) != 1 or early.get(0x6C, 0x20) & 0x20:
        raise ValueError('the control ring was inactive before the due chord')
    due = [(cycle, register, value) for cycle, register, value in writes if cycle >= 0]
    sends = [(cycle, value) for cycle, register, value in due if register == 0x4D]
    commands = case.split('-')
    off = 'off' in commands and ('send' not in commands or commands.index('off') > commands.index('send'))
    last_assignment = next((command for command in reversed(commands)
                            if command in ('send', 'off', 'assign')), None)
    if 'send' not in commands or last_assignment == 'assign':
        if sends:
            raise ValueError('a fade or write inhibit changed the channel send mask')
    elif len(sends) != 1 or sends[0][1] != 4 or not 0 < sends[0][0] < 2048:
        raise ValueError(f'the send mask was not published once after the due chord: {sends}')
    flags = [(cycle, value) for cycle, register, value in due if register == 0x6C]
    if off:
        if len(flags) != 1 or not flags[0][1] & 0x20 or not 0 < flags[0][0] < 2048:
            raise ValueError(f'echo writes were not inhibited once after the due chord: {flags}')
        if sends and flags[0][0] >= sends[0][0]:
            raise ValueError('the send mask was updated before the due write inhibit')
    elif flags:
        raise ValueError('the send or fade changed the echo write inhibit')
    if any(register == 0x7D for _, register, _ in due):
        raise ValueError('the return change unexpectedly resized the echo buffer')
    left = [value for _, register, value in due if register == 0x2C]
    right = [value for _, register, value in due if register == 0x3C]
    if case in ('send', 'off-send'):
        if (left, right) != ([0x30], [0x28]):
            raise ValueError(f'a send alone changed the returns more than once: {left}, {right}')
        return
    if case == 'send-off':
        if (left, right) != ([0, 0x30], [0, 0x28]):
            raise ValueError(f'an inhibited send failed to restore its assigned levels: {left}, {right}')
        return
    if len(left) < 7 or len(right) < 7 or (left[-1], right[-1]) != (0x48, 0x90):
        raise ValueError('the fade failed to reach both return targets after the due chord')
    # The originals publish the first interpolated value at the event.
    # The replacement can first publish the assignment itself.
    if case in STEPS:
        assigned, expected = STEPS[case]
        first_step = next((value for value in right if value != assigned), None)
        if first_step != expected:
            raise ValueError(f'{case} first right fade step expected {expected:02X}, observed {first_step}')


def verify_filter(report):
    writes = report['echo_writes']
    changed = [(time, reg) for time, reg, _ in writes if time > -5000 and reg in FILTER_REGISTERS]
    registers = [reg for _, reg in changed]
    if len(registers) < 2 or registers != sorted(set(registers)) or any(time >= 0 for time, _ in changed):
        raise ValueError(f'filter was not applied once before the due chord: {changed}')
    if 'resize' in report['case']:
        address = next((time for time, reg, _ in writes if reg == 0x6D and -5000 < time < 0), None)
        if address is None or address >= changed[0][0]:
            raise ValueError(f'filter changed before the new ring address: {changed}')


def verify_resize_follow(report):
    follow = report['follow_resize']
    writes = report['echo_writes']
    chord = report['keyons'][-1][0] - report['keyons'][1][0]
    if follow == 'fade':
        verify_resize_fade(writes, chord, report['hold'])
        return
    expected = {0x4D: 4, 0x0D: 0x40, 0x2C: 0x30, 0x3C: 0x28}
    if follow == 'send':
        expected.update({0x4D: 8, 0x2C: 0x18, 0x3C: 0x38})
    if follow in ('feedback', 'resize'):
        expected[0x0D] = 0x10
    restored = [(time, reg, value) for time, reg, value in writes
                if time > 0 and reg in (0x4D, 0x0D, 0x2C, 0x3C)]
    if len(restored) != len(expected) or {reg: value for _, reg, value in restored} != expected:
        raise ValueError(f'{follow} restored wrong mixer registers: {restored}')
    send = restored[0]
    if not ordered_mixer(restored) or not chord < send[0]:
        raise ValueError(f'{follow} restored the mixer early or out of order: {restored}')
    flags = [(time, value) for time, reg, value in writes if time > 0 and reg == 0x6C]
    delays = [(time, value) for time, reg, value in writes if time > -5000 and reg == 0x7D]
    if follow == 'inhibit' and report['hold'] == 7:
        if flags or [value for _, value in delays] != [4]:
            raise ValueError(f'inhibit reopened or resized the guarded ring: {writes}')
        return
    if follow == 'inhibit':
        if (len(flags) != 2 or flags[0][1] & 0x20 or not flags[1][1] & 0x20
                or not flags[0][0] < chord < flags[1][0] < send[0]):
            raise ValueError(f'inhibit did not stop writes during the mixer wait: {flags}')
    elif follow == 'resize' and report['hold'] == 13:
        if (len(flags) != 3 or flags[0][1] & 0x20 or not flags[1][1] & 0x20 or flags[2][1] & 0x20
                or not flags[0][0] < flags[1][0] < chord < flags[2][0] < send[0]):
            raise ValueError(f'resize did not guard the newly active ring: {flags}')
    elif len(flags) != 1 or flags[0][1] & 0x20 or not chord < flags[0][0] < send[0]:
        raise ValueError(f'{follow} restored writes out of order: {flags}')
    if [value for _, value in delays] != ([4, 1] if follow == 'resize' else [4]):
        raise ValueError(f'{follow} emitted unexpected DSP delay changes: {delays}')
    enabled = flags[0][0] if follow == 'inhibit' else flags[-1][0]
    wait = send[0] - enabled
    target = 12288 if follow == 'resize' else 49152
    if abs(wait - target) > 4096:
        raise ValueError(f'{follow} released the mixer outside the final delay envelope: {wait}')


def verify_resize_fade(writes, chord, hold):
    observed = [(time, reg, value) for time, reg, value in writes if time > 0 and reg in MIXER_ORDER]
    # Both original boards resume the already-advanced F8 ramp at
    # these values. The unequal returns distinguish routing and order.
    right, left = {7: (0x57, 0x3B), 13: (0x3D, 0x35)}[hold]
    expected = ((0x4D, 4), (0x0D, 0x40), (0x3C, right), (0x2C, left))
    if (len(observed) < 6 or not ordered_mixer(observed[:4])
            or tuple((reg, value) for _, reg, value in observed[:4]) != expected):
        raise ValueError(f'fade resumed at the wrong stereo step or write order: {observed[:6]}')
    flags = [(time, value) for time, reg, value in writes if time > -5000 and reg == 0x6C]
    if (len(flags) != 2 or not flags[0][1] & 0x20 or flags[1][1] & 0x20
            or not flags[0][0] < 0 < flags[1][0] < observed[0][0] or observed[0][0] <= chord):
        raise ValueError(f'fade interrupted the guarded resize: {flags}')
    for register, initial, target in ((0x3C, right, 0x90), (0x2C, left, 0x48)):
        values = [value for _, reg, value in observed if reg == register]
        if (len(values) < 2 or not initial < values[-1] <= target
                or values != sorted(set(values))):
            raise ValueError(f'fade did not continue from the restored level for {register:02X}: {values}')


def verify_resize_chain(report):
    writes = report['echo_writes']
    near_chord = [(tick, reg, value) for tick, reg, value in writes if tick > -12000]
    key_changes = [(reg, value) for tick, reg, value in near_chord if tick < 0 and reg in (0x6D, 0x7D)]
    last_delay = report['old_delay']
    expected = []
    for delay, _ in report['setup_chain']:
        if delay != last_delay:
            expected.extend(((0x7D, delay), (0x6D, 0xFF - (delay << 3))))
            last_delay = delay
    flags = [(tick, value & 0x20) for tick, reg, value in near_chord if reg == 0x6C]
    if key_changes != expected:
        raise ValueError(f'echo setup order {key_changes}, expected {expected}')
    if expected and (len(flags) != 2 or not flags[0][0] < 0 < flags[1][0]
                     or flags[0][1] != 0x20 or flags[1][1] != 0):
        raise ValueError(f'expected one continuous write inhibit during the chain: {flags}')
    if not expected and flags:
        raise ValueError(f'same-delay feedback updates changed write inhibit: {flags}')
    if any(tick >= 0 and reg in (0x6D, 0x7D) for tick, reg, _ in near_chord):
        raise ValueError(f'echo setup changed the ring after key-on: {near_chord}')
    if expected and report.get('echo_ring') and not report['original']:
        enabled = [state for state in report['echo_ring'] if state['register'] == 0x6C
                   and not state['value'] & 0x20 and state['cycle'] == flags[-1][0]]
        if (len(enabled) != 1 or enabled[0]['length'] != last_delay * 0x800
                or enabled[0]['base_page'] != expected[-1][1]):
            raise ValueError(f'writeback resumed with an inconsistent echo ring: {enabled}')
    restored = [(tick, reg, value) for tick, reg, value in near_chord if tick > 0 and reg in MIXER_ORDER]
    expected_mixer = ((0x4D, 4), (0x0D, report['setup_chain'][-1][1]), (0x3C, 0x28), (0x2C, 0x30))
    # The wide witness completes its score before the original's mixer
    # update. Keep the same assertion when checking the portable deadline.
    if report.get('resize_chain') == 'wide-guard':
        expected_mixer = expected_mixer[:2]
    if (not in_time_order(restored) or tuple((reg, value) for _, reg, value in restored) != expected_mixer
            or (expected and restored[0][0] <= flags[-1][0])):
        raise ValueError(f'expected one final mixer update after the chain: {restored}')
    if report.get('solo') and expected:
        wait = restored[0][0] - flags[-1][0]
        if abs(wait - 12288 * last_delay) > 4096:
            raise ValueError(f'solo echo mixer returned {wait} SPC clocks after write enable')


def verify_resize_tail(report):
    writes = report['echo_writes']
    delay = report['new_delay']
    ring = [(time, reg, value) for time, reg, value in writes
            if time > -12000 and reg in (0x6C, 0x7D, 0x6D)]
    if ([(reg, value) for _, reg, value in ring] != [(0x6C, 0x20), (0x7D, delay),
                                                      (0x6D, 0xFF - (delay << 3)), (0x6C, 0)]
            or not ring[-2][0] < 0 < ring[-1][0]):
        raise ValueError(f'wrong ring writes in the score-tail witness: {ring}')
    mixer = [(time, reg, value) for time, reg, value in writes if time > 0 and reg in MIXER_ORDER]
    expected = ((0x4D, 4), (0x0D, 0x40))
    if report['tail_ticks'] == [32, 32]:
        expected += ((0x3C, 0x28), (0x2C, 0x30))
    if (tuple((reg, value) for _, reg, value in mixer) != expected or not in_time_order(mixer)
            or not 12288 * delay - 4096 <= mixer[0][0] - ring[-1][0] <= 12288 * delay + 4096):
        raise ValueError(f'wrong delayed mixer writes in the score-tail witness: {mixer}')


def verify_timer_controls(reports):
    ordered, permuted, zero, wide = (reports[name] for name in RESIZE_CHAIN_GROUPS['resize-timer-controls'])

    def timer_zero_ticks(report):
        guard = [part for part in report['echo_timer_polls']['intervals'] if part['register'] == 0x6C]
        enabled = guard[-1]['to_half_clock']
        inhibited = guard[-2]['to_half_clock']
        return sum(part['ticks'][0] for part in report['echo_timer_polls']['intervals']
                   if inhibited < part['to_half_clock'] <= enabled)

    same = timer_zero_ticks(ordered)
    if (timer_zero_ticks(permuted) != same or abs(same - timer_zero_ticks(zero) - 12) > 1
            or timer_zero_ticks(wide) <= 255):
        raise ValueError('reference timer counts differ from the ordered, zero-delay, or wide guard controls')


def verify_resize_deadlines(reports):
    # These are observed budgets for the authored controls, in the
    # shared 2,048-clock timer period. Include both original boards and
    # the effect loop's service latency in the portable bounds.
    bounds = {
        'ordered-holdout': (88, 98),
        'permuted-holdout': (88, 98),
        'zero-holdout': (76, 86),
        'wide-guard': (262, 274),
    }
    for name, report in reports.items():
        inhibited, enabled = [time for time, register, _ in report['echo_writes']
                              if time > -12000 and register == 0x6C]
        low, high = bounds[name]
        actual = enabled - inhibited
        if not low * 2048 <= actual <= high * 2048:
            raise ValueError(f'{name} write inhibit lasted {actual} SPC clocks, expected {low}–{high} timer periods')


def verify_score_restart(report):
    states = report['echo_ring']
    last_note_before_restart = report['keyons'][2][0] - report['keyons'][3][0]
    delay, page = None, None
    guarded_restart, resumed = False, False
    for state in states:
        register, value, cycle = (state[field] for field in ('register', 'value', 'cycle'))
        if register == 0x7D:
            delay = value & 0x0F
            if (last_note_before_restart < cycle < 0 and delay == report['old_delay'] and
                    state['length'] == report['new_delay'] * 0x800):
                guarded_restart = True
        elif register == 0x6D:
            page = value
        elif cycle > last_note_before_restart and guarded_restart and not value & 0x20:
            length = delay * 0x800
            if (state['length'] != length or state['base_page'] != page or
                    not 0 <= state['offset'] <= max(0, length - 4)):
                raise ValueError(f'restarted score re-enabled an inconsistent echo ring: {state}')
            resumed = True
    if not (guarded_restart and resumed):
        raise ValueError('expected a restart with the long ring still latched and subsequent writeback')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--case', choices=CASES)
    selection.add_argument('--group', choices=(*ORDER_GROUPS, 'resize-delays', *RESIZE_FOLLOW_GROUPS,
                                               *RESIZE_CHAIN_GROUPS, 'feedback-continuations'))
    parser.add_argument('--old-delay', type=int, default=1)
    parser.add_argument('--new-delay', type=int, default=2)
    parser.add_argument('--filter-id', type=int, choices=range(4), default=0)
    parser.add_argument('--follow-resize', choices=ECHO_RESIZE_FOLLOW,
                        help='issue a second command during the measured 3 to 4 resize')
    parser.add_argument('--resize-chain', choices=ECHO_RESIZE_CHAINS,
                        help='issue several F7 setups on one due chord')
    parser.add_argument('--hold', type=int, choices=(4, 7, 13), default=7,
                        help='length of the short chord preceding the follow-up')
    parser.add_argument('--first-chord', type=int, choices=range(5, 33), metavar='TICKS', default=16,
                        help='vary the length before the first live resize')
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--ring-state', action='store_true',
                        help='record the GBB echo latches at FLG, ESA and EDL writes')
    parser.add_argument('--timer-polls', action='store_true',
                        help='count nonzero reads of each SPC timer between echo writes')
    parser.add_argument('--solo', action='store_true', help='run a single-voice resize observation')
    parser.add_argument('--continuation', choices=('tie', 'rest'), help='apply a solo feedback change during a tie or rest')
    parser.add_argument('--tail-ticks', nargs=2, type=int, choices=range(1, 33),
                        metavar=('SECOND', 'THIRD'), help='set the lengths of the two chords after a resize')
    parser.add_argument('--replay-after', type=int, choices=range(16, 97), metavar='FIELDS',
                        help='request the same score again without another upload')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.continuation and (args.case != 'feedback' or not args.solo or args.filter_id):
        parser.error('continuation requires --case feedback --solo without a filter change')
    if args.tail_ticks and (args.case != 'resize-send' or (args.old_delay, args.new_delay) != (3, 4)
                            or args.follow_resize or args.replay_after or args.solo or args.resize_chain
                            or args.filter_id or args.first_chord != 16):
        parser.error('tail timing requires the paired 3-to-4 resize without other score changes')
    if args.tail_ticks and args.verify and args.tail_ticks not in ([1, 1], [3, 3], [7, 7], [32, 32]):
        parser.error('verified tail controls use matching lengths of 1, 3, 7, or 32 ticks')
    if args.solo and (args.case not in ('resize-send', 'send-resize', 'feedback') or args.replay_after
                      or args.follow_resize or args.resize_chain in PEER_RESIZE_CHAINS):
        parser.error('solo observation requires one resize or feedback case without a peer or follow-up')
    if args.first_chord != 16 and (args.case not in ('resize-send', 'send-resize') or args.replay_after):
        parser.error('changing the first chord requires a single resize case')
    if any(not 0 <= delay <= 15 for delay in (args.old_delay, args.new_delay)):
        parser.error('echo delays must be within 0..15')
    if args.follow_resize and (args.case, args.old_delay, args.new_delay) != ('resize-send', 3, 4):
        parser.error('follow-up requires --case resize-send --old-delay 3 --new-delay 4')
    if args.resize_chain and (args.case not in ('resize-send', 'send-resize') or args.old_delay != 3
                              or args.follow_resize or args.replay_after or args.filter_id):
        parser.error('resize chain requires a single resize-send or send-resize case starting at delay 3')
    if args.follow_resize == 'fade' and args.verify and args.hold not in (7, 13):
        parser.error('verified resize fades use hold 7 or 13')
    if args.filter_id and ('resize' not in (args.case or '') and 'feedback' not in (args.case or '')):
        parser.error('filter changes require a single resize or feedback case')
    if args.replay_after is not None and (not args.ring_state or args.case != 'resize-send'):
        parser.error('score replay requires a single resize-send ring trace')
    if args.verify and not (('resize' in (args.case or args.group))
                            or (args.old_delay, args.new_delay) == (1, 2)):
        parser.error('reference assertions use the default echo delays')
    if args.group == 'resize-timer-controls' and not (args.original and args.timer_polls):
        parser.error('timer controls require --original and --timer-polls')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        if args.group:
            reports = {}
            failures = []
            if args.group == 'filter':
                args.filter_id = 1
            if args.group == 'feedback-continuations':
                args.case, args.solo = 'feedback', True
                for args.continuation in ('tie', 'rest'):
                    reports[args.continuation] = run(args)
                    if args.verify:
                        try:
                            verify(reports[args.continuation])
                        except ValueError as error:
                            failures.append(f'{args.continuation}: {error}')
            elif args.group in RESIZE_CHAIN_GROUPS:
                args.case, args.old_delay = 'resize-send', 3
                args.ring_state = True
                args.solo = args.group == 'resize-solo-chains'
                for args.resize_chain in RESIZE_CHAIN_GROUPS[args.group]:
                    reports[args.resize_chain] = run(args)
                    if args.verify:
                        try:
                            verify(reports[args.resize_chain])
                        except ValueError as error:
                            failures.append(f'{args.resize_chain}: {error}')
                    print(f'{args.model} {args.resize_chain}', flush=True)
            elif args.group in RESIZE_FOLLOW_GROUPS:
                args.case, args.old_delay, args.new_delay = 'resize-send', 3, 4
                for args.follow_resize, args.hold in RESIZE_FOLLOW_GROUPS[args.group]:
                    key = f'{args.follow_resize}-{args.hold}'
                    reports[key] = run(args)
                    if args.verify:
                        verify(reports[key])
                    print(f'{args.model} {key}', flush=True)
            else:
                cases = (RESIZE_CASES if args.group == 'resize-delays' else
                         [(case, args.old_delay, args.new_delay) for case in ORDER_GROUPS[args.group]])
                for args.case, args.old_delay, args.new_delay in cases:
                    key = (f'{args.case}-{args.old_delay}-{args.new_delay}' if args.group == 'resize-delays'
                           else args.case)
                    reports[key] = run(args)
                    if args.verify:
                        verify(reports[key])
                    print(f'{args.model} {key}', flush=True)
            report = reports
        else:
            report = run(args)
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if args.group and failures:
            raise ValueError('\n'.join(failures))
        if args.verify and args.group == 'resize-timer-controls':
            verify_timer_controls(report)
        if args.verify and args.group == 'resize-deadlines':
            verify_resize_deadlines(report)
        if args.verify and not args.group:
            if args.replay_after is None:
                verify(report)
            else:
                verify_score_restart(report)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB echo-order probe failed: {error}\n')


if __name__ == '__main__':
    main()
