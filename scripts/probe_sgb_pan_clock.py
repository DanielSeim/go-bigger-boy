#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare DSP mixer writes with the note clock on authored solo and paired scores."""

import argparse
from bisect import bisect_right
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import bank, payload


FADE_COMMANDS = {'pan': 0xE2, 'song': 0xE6, 'voice': 0xEE}
ONSET_REFERENCE = (Path(__file__).resolve().parents[1] /
                   'tests/fixtures/sgb/portable/pan-fractional-onset.json')
POLL_REFERENCE = ONSET_REFERENCE.with_name('pan-timer-updates.json')
SOLO_POLL_REFERENCE = ONSET_REFERENCE.with_name('solo-pan-timer-updates.json')
MIXED_POLL_REFERENCE = ONSET_REFERENCE.with_name('paired-pan-tremolo-timer-updates.json')
RETRIGGER_REFERENCE = ONSET_REFERENCE.with_name('pan-retrigger.json')
SUCCESSOR_REFERENCE = ONSET_REFERENCE.with_name('paired-pan-successor-latency.json')


def build(tempo, paired, duration, *, assign_after=None, event='note', origin=0, target=20,
          fade='pan', held_peer=False, tremolo_delay=None, successor_controls=0):
    score = bytearray(bank(echo=False))
    if paired:
        struct.pack_into('<H', score, 0x26, 0x2B90)
    for i in range(2 if paired else 1):
        controls = (FADE_COMMANDS[fade], duration, target) if i == 0 else ()
        if i == 0 and assign_after is not None:
            controls += (0xE1, assign_after)
        if tremolo_delay is not None and i == 0:
            controls += (0xEB, tremolo_delay, 0x30, 0xB0)
        note_length = 40 if tremolo_delay is not None else 64
        after_note = (0xEC,) if tremolo_delay is not None and i == 0 else ()
        if event == 'note' and i != 0 and tremolo_delay is not None:
            events = (0xE0, 2, 0xE1, 10, 0xED, 224, 16, 127, 0xA0,
                      note_length, 127, 0xA1, 16, 127, 0xA2, 0)
        elif event == 'note':
            events = (0xE0, 2, 0xE1, origin if i == 0 else 10, 0xE5, 224,
                      0xED, 224, 0xE7, tempo, 16, 127, 0x98 + i,
                      *controls, note_length, 127, 0x99 + i,
                      *after_note, *((0xEA, 0) * successor_controls),
                      16, 127, 0x9A + i, 0)
        elif i == 0:
            continuation = {'tie': 0xC8, 'rest': 0xC9}[event]
            events = (0xE0, 2, 0xE1, origin, 0xED, 224, 0xE5, 224, 0xE7, tempo,
                      16, 127, 0x98, *controls, continuation,
                      32, 127, 0x99, 16, 127, 0x9A, 0)
        else:
            events = (0xE0, 2, 0xE1, 10, 0xED, 224)
            if held_peer:
                events += (32, 127, 0xA0, 32, 127, 0xA2, 16, 127, 0xA3, 0)
            else:
                events += (16, 127, 0xA0, 16, 127, 0xA1, 32, 127, 0xA2, 16, 127, 0xA3, 0)
        offset = 0x60 + i * 0x30
        score[offset:offset + 0x30] = bytes(events).ljust(0x30, b'\0')
    return build_cartridge((payload(((0x2B00, score),)),),
                           ((35, bytes((0x41, 0, 0, 0, 1)), None),))


def observe(trace, paired, origin, *, fade='pan', timer_trace=None):
    writes, keyons, peer_writes = [], [], []
    levels = {}
    with trace.open() as stream:
        for row in csv.DictReader(stream):
            if row['kind'] != 'D':
                continue
            cycle, address, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
            if 0x20 <= address <= 0x23 or address == 0x30:
                levels[address] = value
            if address == 0x21:
                writes.append((cycle, levels.get(0x20, 0), value))
            if address == 0x31:
                peer_writes.append((cycle, levels.get(0x30, 0), value))
            if address == 0x4C and value & 4:
                keyons.append((cycle, value, levels.get(0x22, 0) | levels.get(0x23, 0) << 8,
                               levels.get(0x20, 0), levels.get(0x21, 0)))

    mask = 12 if paired else 4
    expected_pitches = (1068, 1132, 1200)
    notes = keyons[-3:]
    if (len(notes) != 3 or any(event[1] != mask or abs(event[2] - pitch) > 5
                               for event, pitch in zip(notes, expected_pitches))):
        raise ValueError(f'wrong final three key-ons for pan clock witness: {notes}')
    first, onset, final = (event[0] for event in notes)
    prefix_left, prefix_right = notes[0][3:]
    if (not (0 <= prefix_left < 128 and 0 <= prefix_right < 128 and (prefix_left or prefix_right))
            or (origin == 0 and prefix_left) or (origin == 20 and prefix_right)):
        raise ValueError(f'pan witness has invalid prefix gains: {notes[0]}')
    left, right = notes[1][3:]
    if not (0 <= left < 128 and 0 <= right < 128) or (fade == 'pan' and not (left or right)):
        raise ValueError(f'pan witness has invalid gains at the second note: {notes[1]}')

    ramp = [(cycle - onset, a, b) for cycle, a, b in writes if onset < cycle < final - 3000]
    changed = []
    previous = left, right
    for cycle, a, b in ramp:
        if (a, b) != previous:
            changed.append((cycle, a, b))
            previous = a, b
    # Short fades may advance, or finish, before the next KON write.
    # Keep gain writes around that boundary separate from the later ramp.
    approaching = [(cycle - onset, a, b) for cycle, a, b in writes if onset - 2048 <= cycle <= onset]
    endpoint = next((cycle for cycle, a, b in approaching + changed if a > 0 and b == 0), None)
    between = [(cycle - first, a, b) for cycle, a, b in writes if first < cycle < onset]
    report = {'note_intervals_spc_clocks': [onset - first, final - onset],
            'prefix_gain': [prefix_left, prefix_right], 'initial_gain': [left, right],
            'writes_at_or_before_onset': approaching,
            'last_write_spc_clocks': ramp[-1][0] if ramp else None,
            'endpoint_spc_clocks': endpoint, 'write_count': len(ramp), 'changed_gain': changed,
            'gain_writes_between_first_and_second_key_on': between,
            'peer_gain_writes_between_owner_key_ons': [
                (cycle - first, a, b) for cycle, a, b in peer_writes if first < cycle < onset - 2048]}
    if timer_trace is not None:
        polls = timer_polls(timer_trace, onset, final)
        if not polls or not any(time >= 0 for time, *_ in polls):
            raise ValueError('timer trace missed the fade interval')
        if ramp and polls[-1][0] <= 2 * ramp[-1][0]:
            raise ValueError('timer trace ends before the final gain write')
        report['timer_polls_after_onset_half_clocks'] = polls
        # Retain repeated writes so a polled mixer update can be distinguished
        # from a change caused by gain quantization.
        report['gain_writes_after_onset'] = ramp
    return report


def timer_polls(path, onset, final):
    """Keep nonzero hardware timer polls around the timed pan event."""
    data = json.loads(path.read_text())
    if data['format'] != 'gbb-apu-bus-v2' or not 1 <= len(data['events']) <= 262144:
        raise ValueError('incompatible APU timer trace')
    return [[row['spc_half_clock'] - 2 * onset, row['address'], row['value'], row['dsp_clock64']]
            for row in data['events'] if row['kind'] == 'R' and row['value']
            and row['address'] in (0xFD, 0xFE, 0xFF)
            and 2 * onset - 15000 <= row['spc_half_clock'] < min(2 * final, 2 * onset + 550000)]


def run(trace, images, model, tempo, paired, duration, *, original, assign_after=None, event='note',
        origin=0, target=20, fade='pan', held_peer=False, timers=False, tremolo_delay=None,
        successor_controls=0):
    image = build(tempo, paired, duration, assign_after=assign_after, event=event,
                  origin=origin, target=target, fade=fade, held_peer=held_peer,
                  tremolo_delay=tremolo_delay, successor_controls=successor_controls)
    program = images / f'{model}.program.rom'
    boot_name = 'sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom'
    boot, ipl = images / boot_name, images / 'spc700.rom'
    with TemporaryDirectory(prefix='gbb-sgb-pan-clock-') as name:
        work = Path(name)
        game, inputs, events = (work / filename for filename in ('score.gb', 'input.txt', 'dsp.csv'))
        game.write_bytes(image)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', game, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '10500000' if original else '2300000', '--sound-event-trace-output', events]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        bus = work / 'apu.json' if timers else None
        if bus is not None:
            command.extend(('--timer-poll-trace', '--apu-bus-output', bus))
        result = subprocess.run(command, capture_output=True, timeout=360)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr + result.stdout:
            raise ValueError(f'{model}, tempo {tempo}: trace did not reach its instruction bound')
        report = observe(events, paired, origin, fade=fade, timer_trace=bus)
    return {'model': model, 'tempo': tempo, 'duration_score_ticks': duration, 'fade': fade,
            'tracks': 'paired' if paired else 'solo', 'assigned_after_fade': assign_after, 'event': event,
            'origin': origin, 'target': target, 'held_peer': held_peer,
            'successor_controls': successor_controls,
            'cartridge_sha256': hashlib.sha256(image).hexdigest(),
            'images_sha256': {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in (program, boot, ipl)}, **report}


def verify_one_tick(report):
    left, right = report['initial_gain']
    if left <= 0 or right != 0:
        raise ValueError(f'one-tick pan did not reach the left endpoint by the second key-on: {left}/{right}')
    onset = report['endpoint_spc_clocks']
    if report['event'] == 'note':
        if onset is None or onset > 0 or report['write_count']:
            raise ValueError('one-tick note pan did not complete before key-on')
        return
    target_time = report['note_intervals_spc_clocks'][0] // 2
    changes = report['gain_writes_between_first_and_second_key_on']
    boundary = next((cycle for cycle, l, r in changes if l > 0 and not r), None)
    if boundary is None or abs(boundary - target_time) > target_time // 10:
        raise ValueError(f'one-tick {report["event"]} pan missed its event boundary: {changes}')


def verify_two_tick_center(report):
    """A cross-center two-tick fade writes equal gains at its owning event."""
    at_note = report['event'] == 'note'
    if at_note:
        onset = report['initial_gain']
        changes = report['changed_gain']
    else:
        middle = report['note_intervals_spc_clocks'][0] // 2
        at_boundary = [(cycle, left, right) for cycle, left, right in
                       report['gain_writes_between_first_and_second_key_on']
                       if abs(cycle - middle) <= middle // 10]
        if not at_boundary:
            raise ValueError('no DSP gain write at the continuation boundary')
        _, *onset = at_boundary[0]
        changes = at_boundary[1:]
    left, right = onset
    if left <= 0 or left != right:
        raise ValueError(f'two-tick pan did not reach center at its event: {left}/{right}')
    target_channel = int(report['target'] < 10)
    if not any((l, r)[target_channel] > 0 and not (r, l)[target_channel]
               for _, l, r in changes):
        raise ValueError('two-tick pan did not reach the endpoint after its first step')


def verify_score_clock(reports):
    """Keep 24-tick fade writes close to the observed 23 remaining score ticks."""
    for report in reports:
        tempo = report['tempo']
        remaining_clocks = 23 * 256 * 2048 / tempo
        last_write = report['last_write_spc_clocks']
        if (last_write is None or (report['fade'] == 'pan' and report['endpoint_spc_clocks'] is None)
                or not 0.92 * remaining_clocks <= last_write <= 1.05 * remaining_clocks):
            raise ValueError(f'24-tick fade at tempo {tempo} ended at {last_write}, '
                             f'expected near {remaining_clocks:.0f} SPC clocks')


def observe_fractional_onset(trace, images, model, tracks):
    observations = json.loads(ONSET_REFERENCE.read_text())
    if observations['format'] != 'gbb-sgb-pan-fractional-onset-v1':
        raise ValueError('incompatible fractional onset observations')
    expected_cases = observations['boards'][model] if tracks == 'paired' else observations['solo'][model]
    if len(expected_cases) != (4 if tracks == 'paired' else 5):
        raise ValueError('missing fractional onset reference cases')
    reports = []
    for expected in expected_cases:
        tempo, duration, origin, target = expected['input']
        report = run(trace, images, model, tempo, tracks == 'paired', duration,
                     original=False, origin=origin, target=target)
        if report['cartridge_sha256'] != expected['cartridge_sha256']:
            raise ValueError('fractional onset verifier generated a different cartridge')
        last_gain = report['changed_gain'][-1][1:] if report['changed_gain'] else report['initial_gain']
        actual = [list(report['prefix_gain']), list(report['initial_gain']), list(last_gain)]
        report['expected_gains'] = expected['gains']
        report['matches_gains'] = actual == expected['gains']
        reports.append(report)
    return reports


def gain_error(report, reference):
    """Mean absolute error per channel on the reference's fade interval."""
    def held_gains(initial, updates, samples):
        frames = [write[0] for write in updates]
        gains = [initial, *(write[1:] for write in updates)]
        return (gains[bisect_right(frames, tick)] for tick in samples)

    samples = range(0, reference['last_write_spc_clocks'] + 2048, 512)
    actual = held_gains(report['initial_gain'], report['gain_writes_after_onset'], samples)
    expected = held_gains(reference['gains'][1], reference['writes'], samples)
    error = sum(abs(a - b) for pair, target in zip(actual, expected) for a, b in zip(pair, target))
    return Fraction(error, len(samples) * 2)


def verify_timer_cadence(report):
    writes = report['gain_writes_after_onset']
    if not writes:
        raise ValueError('the ramp must write at least one stereo gain pair')
    timer_reads = [(time, count) for time, register, count, _ in
                   report['timer_polls_after_onset_half_clocks'] if register == 0xFD]
    polls = [time for time, _ in timer_reads]
    owning_polls = [bisect_right(polls, tick * 2) - 1 for tick, *_ in writes]
    if (owning_polls[0] < 0 or polls[owning_polls[0]] < 0 or
            owning_polls != list(range(owning_polls[0], owning_polls[0] + len(writes)))):
        raise ValueError('the ramp must emit one stereo gain pair per serviced timer read')
    return sum(timer_reads[index][1] > 1 for index in owning_polls)


def verify_successor_latency(report, reference):
    if report['cartridge_sha256'] != reference['cartridge_sha256']:
        raise ValueError('successor latency verifier generated a different cartridge')
    writes = report['gain_writes_after_onset']
    if not writes:
        raise ValueError('the successor witness did not publish its pan ramp')
    for boundary, write in (('first', writes[0]), ('final', writes[-1])):
        clock, *gain = write
        reference_clock, *reference_gain = reference[f'{boundary}_write']
        if abs(clock - reference_clock) > 2048:
            raise ValueError(f'{boundary} pan update at +{clock}, reference at +{reference_clock} SPC clocks')
        if gain != reference_gain:
            raise ValueError(f'the successor witness has the wrong {boundary} gain')
    if any(abs(actual - expected) > 4096 for actual, expected in zip(
            report['note_intervals_spc_clocks'], reference['note_intervals_spc_clocks'], strict=True)):
        raise ValueError('the successor witness moved a note onset by more than two timer pulses')
    verify_timer_cadence(report)


def verify_timer_updates(report, reference):
    if report['cartridge_sha256'] != reference['cartridge_sha256']:
        raise ValueError('pan timer verifier generated a different cartridge')
    writes = report['gain_writes_after_onset']
    if 'gains' in reference:
        if not writes or [report['prefix_gain'], report['initial_gain'], list(writes[-1][1:])] != reference['gains']:
            raise ValueError('a pan timer witness has the wrong starting or ending gain')
        expected_count = len(reference['writes'])
    else:
        expected_count = reference['write_count']
    if abs(len(writes) - expected_count) > 3:
        raise ValueError(f'wrong number of pan timer updates: {len(writes)}')
    verify_timer_cadence(report)
    if 'gains' not in reference:
        return None  # The combined witness qualifies write cadence only.
    error = gain_error(report, reference)
    if error > Fraction(reference['max_mean_error_per_channel']):
        raise ValueError(f'pan timer gain error {float(error):.3f} exceeds the reference window')
    return float(error)


def observe_timer_updates(trace, images, model, tracks):
    paired = tracks == 'paired'
    fixture = POLL_REFERENCE if paired else SOLO_POLL_REFERENCE
    observations = json.loads(fixture.read_text())
    if observations['format'] != 'gbb-sgb-pan-timer-updates-v1':
        raise ValueError('incompatible pan timer observations')
    expected_cases = observations['boards'][model]['cases']
    if len(expected_cases) != (5 if paired else 6):
        raise ValueError('missing pan timer reference cases')
    reports = []
    for expected in expected_cases:
        tempo, duration, origin, target = expected['input']
        report = run(trace, images, model, tempo, paired, duration, original=False,
                     origin=origin, target=target, timers=True,
                     tremolo_delay=4 if expected['id'] == 'tremolo' else None)
        report['comparison'] = expected['id']
        reports.append((report, expected))
    return reports


def observe_mixed_updates(trace, images, model):
    observations = json.loads(MIXED_POLL_REFERENCE.read_text())
    if observations['format'] != 'gbb-sgb-paired-pan-tremolo-v1':
        raise ValueError('incompatible paired pan and tremolo observations')
    expected_cases = observations['boards'][model]['cases']
    if {(case['tempo'], case['delay']) for case in expected_cases} != {
            (96, 0), (96, 4), (192, 0), (192, 4)} or len(expected_cases) != 4:
        raise ValueError('missing paired pan and tremolo reference cases')
    reports, failures = [], []
    for expected in expected_cases:
        tempo, delay = expected['tempo'], expected['delay']
        report = run(trace, images, model, tempo, True, 24, original=False,
                     origin=2, target=14, timers=True, tremolo_delay=delay)
        report['tremolo_delay'] = delay
        report['reference_write_count'] = expected['write_count']
        try:
            if report['cartridge_sha256'] != expected['cartridge_sha256']:
                raise ValueError('the verifier generated a different cartridge')
            report['batched_reads_with_writes'] = verify_timer_cadence(report)
            if not (expected['batched_reads_with_writes'] and report['batched_reads_with_writes']):
                raise ValueError('the witness did not service a multi-count timer read')
            if [report['prefix_gain'], report['initial_gain']] != expected['onset_gains']:
                raise ValueError('the prefix or modulation onset gain changed')
            if any(abs(actual - reference) > 4096 for actual, reference in
                   zip(report['note_intervals_spc_clocks'], expected['note_intervals_spc_clocks'],
                       strict=True)):
                raise ValueError('a note boundary differs by more than two timer pulses')
        except ValueError as error:
            failures.append(f'tempo {tempo}, delay {delay}: {error}')
        reports.append(report)
    return reports, failures


def observe_retriggers(trace, images, model, tracks):
    observations = json.loads(RETRIGGER_REFERENCE.read_text())
    if observations['format'] != 'gbb-sgb-pan-retrigger-v1':
        raise ValueError('incompatible pan retrigger observations')
    expected_cases = observations['boards'][model]['cases' if tracks == 'paired' else 'solo_cases']
    if len(expected_cases) != 8:
        raise ValueError('missing pan retrigger reference cases')
    reports = []
    for expected in expected_cases:
        tempo, duration, origin, target = expected['input']
        report = run(trace, images, model, tempo, tracks == 'paired', duration, original=False,
                     event=expected['event'], origin=origin, target=target)
        if report['cartridge_sha256'] != expected['cartridge_sha256']:
            raise ValueError('pan retrigger verifier generated a different cartridge')
        report['expected_gains'] = expected['gains']
        report['matches_gains'] = [report['prefix_gain'], report['initial_gain']] == expected['gains']
        reports.append(report)
    return reports


def verify_stationary_assignment(report):
    """E2 keeps a deadline even when its initial slope is zero."""
    center = report['prefix_gain']
    if report['event'] != 'note':
        midpoint = report['note_intervals_spc_clocks'][0] // 2
        gain = center
        changes = []
        for time, left, right in report['gain_writes_between_first_and_second_key_on']:
            if [left, right] != gain:
                gain = [left, right]
                changes.append((time, left, right))
        if len(changes) != 2 or report['initial_gain'] != center:
            raise ValueError(f'zero-slope E2 must publish and restore the continuation gain: {changes}')
        (start, left, right), (end, *restored) = changes
        if (not 0 <= left < center[0] == center[1] < right or restored != center
                or abs(start - midpoint) > midpoint // 10 or not 30_000 <= end - start <= 44_000):
            raise ValueError(f'zero-slope E2 changed the gain outside its continuation window: {changes}')
        return
    left, right = report['initial_gain']
    if not 0 <= left < center[0] == center[1] < right:
        raise ValueError(f'E1 did not move the balance at its note: {report["initial_gain"]}')
    changes = report['changed_gain']
    if len(changes) != 1 or list(changes[0][1:]) != center:
        raise ValueError(f'zero-slope E2 must hold the assignment and then restore center: {changes}')
    # A matched-cartridge check on both originals gives 1,361–5,157
    # clocks for two ticks and 34,342–37,469 for eight ticks. Allow for
    # the host starting phase within about one raw SPC timer pulse.
    interval = {2: (1_000, 6_000), 8: (32_000, 40_000)}
    earliest, latest = interval[report['duration_score_ticks']]
    if not earliest <= changes[0][0] <= latest:
        raise ValueError(f'zero-slope E2 finished outside its deadline window: {changes}')


def verify_short_gain_onset(report):
    """Distinguish a gain fade's onset from its later score ticks."""
    at_note = report['event'] == 'note'
    if at_note:
        onset = report['initial_gain']
        changes = report['changed_gain']
    else:
        middle = report['note_intervals_spc_clocks'][0] // 2
        boundary = [(cycle, left, right) for cycle, left, right in
                    report['gain_writes_between_first_and_second_key_on']
                    if abs(cycle - middle) <= middle // 10]
        if not boundary:
            raise ValueError('no DSP gain write at the continuation boundary')
        _, *onset = boundary[0]
        changes = [pair for pair in boundary[1:] if pair[1:] != onset]
    duration = report['duration_score_ticks']
    if sum(onset) >= sum(report['prefix_gain']):
        raise ValueError(f'{report["fade"]} fade kept its prefix gain at onset: {onset}')
    if duration == 1 and changes:
        raise ValueError(f'one-tick {report["fade"]} fade continued after its event: {changes}')
    if duration == 2 and (not changes or sum(changes[-1][1:]) >= sum(onset)):
        raise ValueError(f'two-tick {report["fade"]} fade missed its second step: {changes}')
    if report['held_peer']:
        peer = report['peer_gain_writes_between_owner_key_ons']
        if report['fade'] == 'voice' and peer:
            raise ValueError(f'voice fade touched the held peer: {peer}')
        if report['fade'] == 'song':
            middle = report['note_intervals_spc_clocks'][0] // 2
            if len(peer) != duration or abs(peer[0][0] - middle) > middle // 10:
                raise ValueError(f'song fade missed a gain step on the held peer: {peer}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--tempo', choices=range(1, 256), metavar='1..255', type=int, action='append')
    parser.add_argument('--duration', choices=range(1, 49), metavar='1..48', type=int,
                        action='append', help='fade durations in score ticks, default 24')
    parser.add_argument('--tracks', choices=('solo', 'paired'), required=True)
    parser.add_argument('--fade', choices=FADE_COMMANDS, default='pan',
                        help='fade panning, song gain or one voice gain')
    parser.add_argument('--assign-after', type=int, choices=range(21), metavar='0..20',
                        help='assign a new pan position after E2 and before the next note')
    parser.add_argument('--origin', type=int, choices=range(21), metavar='0..20', default=0,
                        help='pan position of the first note')
    parser.add_argument('--target', type=int, metavar='VALUE',
                        help='destination of the fade, pan 0..20 or gain 0..255')
    parser.add_argument('--event', choices=('note', 'tie', 'rest'), default='note',
                        help='timed event that owns the fade')
    parser.add_argument('--held-peer', action='store_true',
                        help='keep the second voice on one note across the first voice’s tie or rest')
    parser.add_argument('--timers', action='store_true', help='record nonzero timer polls during the fade')
    parser.add_argument('--tremolo-delay', type=int, choices=range(256), metavar='0..255',
                        help='apply tremolo to the pan voice with the given onset delay')
    parser.add_argument('--successor-controls', type=int, choices=range(8), default=0, metavar='0..7',
                        help='insert redundant zero transposes before each third note')
    assertions = parser.add_mutually_exclusive_group()
    assertions.add_argument('--verify-one-tick', action='store_true',
                            help='require that the one-tick endpoint is visible at its timed event')
    assertions.add_argument('--verify-two-tick-center', action='store_true',
                            help='require equal gains at the event and the endpoint soon afterward')
    assertions.add_argument('--verify-score-clock', action='store_true',
                            help='require a 24-tick fade to follow the selected tempos')
    assertions.add_argument('--verify-fractional-onset', action='store_true',
                            help='compare authored pan fade onsets and endpoints with saved observations')
    assertions.add_argument('--verify-timer-updates', action='store_true',
                            help='compare pan gains and timer reads with saved observations')
    assertions.add_argument('--verify-mixed-updates', action='store_true',
                            help='verify one paired pan and tremolo mix per timer read')
    assertions.add_argument('--verify-retrigger', action='store_true',
                            help='compare note retriggers that follow a tie or rest during a fade')
    assertions.add_argument('--verify-successor-latency', action='store_true',
                            help='verify pan response while a later paired note needs parsing')
    assertions.add_argument('--verify-stationary-assignment', action='store_true',
                            help='require a zero-slope fade to restore its target after an E1 assignment')
    assertions.add_argument('--verify-short-gain-onset', action='store_true',
                            help='require gain to change at a one- or two-tick fade event')
    parser.add_argument('--original', action='store_true', help='use local original firmware images')
    args = parser.parse_args()
    if args.target is None:
        args.target = 20 if args.fade == 'pan' else 16
    max_target = 20 if args.fade == 'pan' else 255
    if not 0 <= args.target <= max_target:
        parser.error(f'--target must be between 0 and {max_target} for a {args.fade} fade')
    if (args.verify_one_tick or args.verify_two_tick_center) and args.fade != 'pan':
        parser.error('the pan timing assertions require --fade pan')
    if args.verify_one_tick and (args.duration, args.origin, args.target) != ([1], 0, 20):
        parser.error('--verify-one-tick requires --duration 1 with the default endpoints')
    if args.verify_two_tick_center and (args.duration != [2] or {args.origin, args.target} != {0, 20}
                                       or args.assign_after is not None):
        parser.error('--verify-two-tick-center requires --duration 2 between opposite endpoints')
    if args.verify_score_clock and (args.duration not in (None, [24]) or args.event != 'note'
                                    or args.origin or args.target != (20 if args.fade == 'pan' else 16)
                                    or args.assign_after is not None):
        parser.error('--verify-score-clock requires the default 24-tick note fade')
    if args.verify_stationary_assignment and (
            args.fade != 'pan' or args.tempo != [96] or not args.duration
            or not set(args.duration) <= ({2, 8} if args.event == 'note' else {8})
            or args.origin != 10 or args.target != 10 or args.assign_after != 4 or args.held_peer):
        parser.error('--verify-stationary-assignment needs --tempo 96, --duration 2 or 8, '
                     '--origin 10 --target 10 --assign-after 4 and no --held-peer. '
                     'Use --duration 8 for a tie or rest.')
    if args.verify_short_gain_onset and (
            args.fade == 'pan' or not args.duration or not set(args.duration) <= {1, 2}
            or args.target != 16 or args.origin or args.assign_after is not None):
        parser.error('--verify-short-gain-onset requires a song or voice fade of one or two ticks to 16')
    if args.held_peer and (args.tracks != 'paired' or args.event == 'note'):
        parser.error('--held-peer requires paired tracks and a tie or rest')
    if args.successor_controls and (
            args.tracks != 'paired' or args.fade != 'pan' or args.event != 'note'
            or args.assign_after is not None or args.tremolo_delay is not None
            or any(value and name.startswith('verify_') for name, value in vars(args).items())):
        parser.error('--successor-controls requires an unmodified paired note pan witness')
    if args.tremolo_delay is not None and (
            args.fade != 'pan' or args.event != 'note' or args.assign_after is not None
            or any(value and name.startswith('verify_') for name, value in vars(args).items())):
        parser.error('--tremolo-delay requires a note pan fade without a separate assertion')
    if args.verify_fractional_onset and (
            args.original or args.fade != 'pan' or args.event != 'note'
            or args.tempo or args.duration or args.origin or args.target != 20
            or args.assign_after is not None or args.timers):
        parser.error('--verify-fractional-onset uses its own note fade cartridges')
    if (args.verify_timer_updates or args.verify_mixed_updates or args.verify_retrigger
            or args.verify_successor_latency) and (
            args.original or args.fade != 'pan' or args.event != 'note'
            or args.tempo or args.duration or args.origin or args.target != 20
            or args.assign_after is not None or args.timers):
        parser.error('the timer, retrigger and successor verifiers use their own fade cartridges')
    if (args.verify_mixed_updates or args.verify_successor_latency) and args.tracks != 'paired':
        parser.error('mixed update and successor latency checks require paired tracks')
    try:
        trace, images = args.trace.resolve(), args.images.resolve()
        if args.verify_fractional_onset:
            reports = observe_fractional_onset(trace, images, args.model, args.tracks)
        elif args.verify_retrigger:
            reports = observe_retriggers(trace, images, args.model, args.tracks)
        elif args.verify_mixed_updates:
            reports, failures = observe_mixed_updates(trace, images, args.model)
        elif args.verify_successor_latency:
            fixture = json.loads(SUCCESSOR_REFERENCE.read_text())
            if fixture['format'] != 'gbb-sgb-paired-pan-successor-latency-v2':
                raise ValueError('incompatible paired pan successor observations')
            reference = fixture['boards'][args.model]['cases']
            if [case['tempo'] for case in reference] != [96, 192]:
                raise ValueError('missing paired pan successor cases')
            reports = [run(trace, images, args.model, case['tempo'], True, 24, original=False,
                           origin=2, target=14, timers=True, successor_controls=7) for case in reference]
        elif args.verify_timer_updates:
            comparisons = observe_timer_updates(trace, images, args.model, args.tracks)
            failures = []
            for report, reference in comparisons:
                try:
                    report['mean_error_per_channel'] = verify_timer_updates(report, reference)
                except ValueError as error:
                    failures.append(f'{reference["id"]}: {error}')
            reports = [report for report, _ in comparisons]
        else:
            reports = [run(trace, images, args.model, tempo,
                           args.tracks == 'paired', duration, original=args.original,
                           assign_after=args.assign_after, event=args.event,
                           origin=args.origin, target=args.target, fade=args.fade, held_peer=args.held_peer,
                           timers=args.timers, tremolo_delay=args.tremolo_delay,
                           successor_controls=args.successor_controls)
                       for duration in args.duration or (24,) for tempo in args.tempo or (48, 96, 192)]
        with args.output.open('x') as output:
            json.dump({'schema': 'gbb-sgb-pan-clock-v1', 'original': args.original, 'cases': reports},
                      output, indent=2)
            output.write('\n')
        if args.verify_one_tick:
            for report in reports:
                verify_one_tick(report)
        if args.verify_two_tick_center:
            for report in reports:
                verify_two_tick_center(report)
        if args.verify_score_clock:
            verify_score_clock(reports)
        if args.verify_fractional_onset:
            matched = sum(report['matches_gains'] for report in reports)
            print(f'{matched}/{len(reports)} {args.tracks} fractional pan onsets matched')
            if matched != len(reports):
                raise ValueError('fractional pan onset or endpoint differs from the saved observation')
        if args.verify_timer_updates:
            print(f'{len(reports) - len(failures)}/{len(reports)} {args.tracks} pan timer cases matched')
            if failures:
                raise ValueError('\n'.join(failures))
        if args.verify_successor_latency:
            failures = []
            for report, expected in zip(reports, reference, strict=True):
                try:
                    verify_successor_latency(report, expected)
                except ValueError as error:
                    failures.append(f'tempo {report["tempo"]}: {error}')
            print(f'{len(reports) - len(failures)}/{len(reports)} paired pan successor cases matched')
            if failures:
                raise ValueError('\n'.join(failures))
        if args.verify_mixed_updates:
            print(f'{len(reports) - len(failures)}/{len(reports)} paired pan and tremolo cases matched')
            if failures:
                raise ValueError('\n'.join(failures))
        if args.verify_retrigger:
            matched = sum(report['matches_gains'] for report in reports)
            print(f'{matched}/{len(reports)} {args.tracks} pan retriggers matched')
            if matched != len(reports):
                raise ValueError('a retrigger gain differs from the saved observation')
        if args.verify_stationary_assignment:
            for report in reports:
                verify_stationary_assignment(report)
        if args.verify_short_gain_onset:
            for report in reports:
                verify_short_gain_onset(report)
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB pan-clock observation failed: {error}\n')


if __name__ == '__main__':
    main()
