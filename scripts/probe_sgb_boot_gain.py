#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe master gain after SGB bootstrap handoff without exporting audio."""

import argparse
import hashlib
from itertools import groupby
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import bank, payload
from check_sgb_portable_duet import observe
from compare_sgb_boot_timeline import validate


GAIN_STATES = {'active-fade': (24, 0x0C), 'muted': (96, 0x0C), 'unmuted': (96, 0x00)}
IDLE_SCORE_DELAYS = (0, 4)
IDLE_SCORE_WIDTHS = (256, 1024, 2048, 4088)


def build_resident_fade():
    # Keep the built-in player active. The cartridge uploads no image and
    # requests one sustained effect, then changes its master gain twice.
    return build_cartridge((), ((95, bytes.fromhex('41 80 13 00 80'), None),
                                (80, bytes.fromhex('41 80 00 0c 80'), None),
                                (100, bytes.fromhex('41 80 00 00 80'), None),
                                (95, bytes.fromhex('41 80 80 00 80'), None)))


def build_gain_handoff(state):
    delay, attributes = GAIN_STATES[state]
    score = payload(((0x2B00, bank(echo=False)),))
    return build_cartridge((score,), ((100, bytes.fromhex('41 80 13 00 80'), None),
                                     (75, bytes((0x41, 0x80, 0, attributes, 0x80)), None),
                                     (delay, b'\x49', 0),
                                     (100, bytes.fromhex('41 80 80 00 01'), None),
                                     (90, bytes.fromhex('41 80 80 00 80'), None)),
                           initial_upload=False)


def build_preload_gain(state):
    delay, attributes = GAIN_STATES[state]
    # Upload two authored sample blocks in documented sample RAM. No
    # descriptor or score is installed, so the resident player resumes.
    sample_data = payload(((0x7200, bytes.fromhex('a3') + b'\x11' * 8),
                           (0xEE00, bytes.fromhex('a3') + b'\x22' * 8)))
    effect = bytes.fromhex('41 80 13 00 80')
    return build_cartridge((sample_data,), ((100, effect, None),
        (75, bytes((0x41, 0x80, 0, attributes, 0x80)), None), (delay, b'\x49', 0),
        (100, effect, None), (90, bytes.fromhex('41 80 80 00 80'), None)), initial_upload=False)


def build_idle_score(delay, score_bytes=256):
    if delay not in IDLE_SCORE_DELAYS or score_bytes not in IDLE_SCORE_WIDTHS:
        raise ValueError('unsupported idle score delay or transfer size')
    score = payload(((0x2B00, bank(echo=False).ljust(score_bytes, b'\0')),))
    idle = (120, None, None)
    if delay:
        return build_cartridge((score,), ((delay, b'\x49', 0), idle),
                               initial_upload=False, io_writes=((), ((0x80, 0x71),)))
    return build_cartridge((score,), (idle,), io_writes=(((0x80, 0x71),),))


def measure(trace, images, model, cartridge, *, original=False, resident_fade=False, gain_handoff=False,
            preload_gain=False, idle_score=False, score_bytes=256):
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    if resident_fade or gain_handoff or preload_gain or idle_score:
        instructions = 19_000_000 if original else 11_500_000
    else:
        instructions = 11_500_000 if original else 4_500_000
    observe_notes = gain_handoff or (idle_score and not original)
    capture_ram = (preload_gain or idle_score) and not original
    with TemporaryDirectory(prefix='gbb-sgb-boot-gain-') as name:
        scratch = Path(name)
        inputs = scratch / 'idle.input'
        inputs.write_text('GBB SGB input v1\n0 none\n')
        output = scratch / 'boot.json'
        command = [trace, images / f'{model}.program.rom', images / 'spc700.rom',
                   f'--sync-gb-{model}', cartridge, boot, '--native-gb-input',
                   '--input-script', inputs, '--ppu-dma-timing', '--host-bus-timing',
                   '--fractional-apu-sync', '--instruction-limit', str(instructions),
                   '--boot-timeline-output', output, '--boot-master-volume']
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        if observe_notes:
            notes_path = scratch / 'authored-notes.csv'
            command.extend(('--sound-event-trace-output', notes_path, '--sound-notes-only'))
        if capture_ram:
            ram_path = scratch / 'spc.ram'
            command.extend(('--apu-ram-output', ram_path))
        run = subprocess.run(command, capture_output=True, timeout=420)
        if run.returncode != 4 or b'reached instruction bound' not in run.stderr:
            raise ValueError(f'{model}: incomplete startup trace: {run.stderr[-500:]!r}')
        data = json.loads(output.read_text())
        notes = observe(notes_path) if observe_notes else []
        ram = ram_path.read_bytes() if capture_ram else b''
        if preload_gain and not original:
            sample_hashes = [hashlib.sha256(ram[start:start + 9]).hexdigest()
                             for start in (0x5DB0, 0x5DB9)]
    events = validate(data, 'gbb')
    releases = [event for event in events if event['kind'] == 'B']
    if len(releases) != 1:
        raise ValueError(f'{model}: missing or repeated guest bootstrap handoff')
    writes = data['master_volume']
    if not writes or any(write['address'] not in (0x0c, 0x1c) for write in writes):
        raise ValueError(f'{model}: missing or invalid master register capture')
    release = releases[0]['spc_half_clock_snapshot'] // 2
    report = {'model': model, 'original': original,
            'cartridge_sha256': hashlib.sha256(cartridge.read_bytes()).hexdigest(),
            'apu_clock_hz': data['apu_half_hz'] // 2, 'handoff_spc_cycle': release,
            'sound_packets': [{'spc_cycle': event['spc_half_clock_snapshot'] // 2 - release,
                               'parameters': event['value']} for event in events if event['kind'] == 'S'],
            'last_pre_handoff': {f'{register:02x}': next(
                (write['value'] for write in reversed(writes)
                 if write['address'] == register and write['spc_cycle'] < release), None)
                for register in (0x0c, 0x1c)},
            'post_handoff': [{**write, 'spc_cycle': write['spc_cycle'] - release}
                             for write in writes if write['spc_cycle'] >= release]}
    if gain_handoff:
        report['authored_notes'] = [{'spc_cycle': cycle - release, 'pitch': voices[2]}
                                    for cycle, mask, voices in notes if mask & 4 and 2 in voices]
    if preload_gain and not original:
        report['packed_sample_sha256'] = sample_hashes
    if idle_score and not original:
        report['keyons_after_handoff'] = sum(cycle >= release for cycle, _, _ in notes)
        report['idle_score_sha256'] = hashlib.sha256(ram[0x2B00:0x2B00 + score_bytes]).hexdigest()
    return report


def verify_resident_fade(report):
    packets = report['sound_packets']
    expected_packets = [0x80001380, 0x800c0080, 0x80000080, 0x80008080]
    if [packet['parameters'] for packet in packets] != expected_packets:
        raise ValueError('missing or out-of-order SOUND requests')
    start, mute, unmute, stop = (packet['spc_cycle'] for packet in packets)
    writes = report['post_handoff']
    for register in (0x0c, 0x1c):
        muted = [(w['spc_cycle'], w['value']) for w in writes
                 if w['address'] == register and mute <= w['spc_cycle'] < unmute]
        restored = [(w['spc_cycle'], w['value']) for w in writes
                    if w['address'] == register and unmute <= w['spc_cycle'] < stop]
        if [value for _, value in muted] != list(range(95, -1, -1)):
            raise ValueError(f'${register:02X} did not fade to zero in single steps')
        if [value for _, value in restored] != list(range(1, 97)):
            raise ValueError(f'${register:02X} did not restore full gain in single steps')
        for ramp in (muted, restored):
            intervals = [after[0] - before[0] for before, after in zip(ramp, ramp[1:])]
            if any(not (10000 <= interval <= 12600) for interval in intervals):
                raise ValueError(f'${register:02X} master fade has an out-of-range interval')
            phases = list(range(44))
            for interval in intervals:
                count = (interval + 1024) // 2048
                phases = [phase + 44 * count - 256 for phase in phases
                          if 256 <= phase + 44 * count < 300]
            if not phases:
                raise ValueError(f'${register:02X} master fade has the wrong fractional cadence')
    if any(w['spc_cycle'] >= start and not mute <= w['spc_cycle'] < stop for w in writes):
        raise ValueError('unexpected master writes after start or stop of the effect')


def verify_startup_gain(report):
    if report['sound_packets'] or report['last_pre_handoff'] != {'0c': 96, '1c': 96}:
        raise ValueError('expected an idle cartridge at the normal startup gain')
    writes = report['post_handoff']
    if report['model'] == 'sgb2':
        if writes:
            raise ValueError('SGB2 produced a post-handoff ramp')
        return
    for register in (0x0C, 0x1C):
        ramp = [(write['spc_cycle'], write['value']) for write in writes if write['address'] == register]
        if [value for _, value in ramp] != list(range(97)):
            raise ValueError(f'${register:02X} did not ramp from zero to 96')
        if not 44_000 <= ramp[0][0] <= 82_000:
            raise ValueError(f'${register:02X} started outside the qualified handoff window')
        if not 1_130_000 <= ramp[-1][0] - ramp[0][0] <= 1_155_000:
            raise ValueError(f'${register:02X} startup ramp has the wrong duration')


def verify_idle_score(report, score_bytes=256):
    score = bank(echo=False).ljust(score_bytes, b'\0')
    if report['idle_score_sha256'] != hashlib.sha256(score).hexdigest():
        raise ValueError('the idle score transfer did not retain the authored score')
    if report['sound_packets'] or report['keyons_after_handoff']:
        raise ValueError('the idle score must remain silent before a SOUND request')
    for register in (0x0C, 0x1C):
        writes = [(w['spc_cycle'], w['value']) for w in report['post_handoff'] if w['address'] == register]
        unique = [entry for i, entry in enumerate(writes) if i == 0 or entry[1] != writes[i - 1][1]]
        if [value for _, value in unique] != list(range(97)):
            raise ValueError(f'${register:02X} did not complete the fade through idle promotion')
        # The reference's first long hold grows with the physical upload.
        earliest_finish, latest_finish, longest_gap = {
            256: (1_185_000, 1_240_000, 30_000),
            1024: (1_205_000, 1_255_000, 49_000),
            2048: (1_235_000, 1_290_000, 78_000),
            4088: (1_295_000, 1_345_000, 131_000),
        }[score_bytes]
        if not 44_000 <= unique[0][0] <= 82_000 or not earliest_finish <= unique[-1][0] <= latest_finish:
            raise ValueError(f'${register:02X} idle promotion moved the fade outside its window')
        if max(b[0] - a[0] for a, b in zip(unique, unique[1:])) > longest_gap:
            raise ValueError(f'${register:02X} idle promotion interrupted the fade')


def verify_gain_handoff(report, state):
    packets = report['sound_packets']
    control = 0 if state == 'unmuted' else 0x0C
    expected = [0x80001380, 0x80000080 | (control << 16), 0x01008080, 0x80008080]
    if [packet['parameters'] for packet in packets] != expected:
        raise ValueError('missing or out-of-order SOUND requests during promotion')
    _, fade, play, stop = (packet['spc_cycle'] for packet in packets)
    # The active control reaches IPL about 0.5 seconds after mute.
    # The completed-mute control delays it until about 1.7 seconds.
    crossing = fade + (500_000 if state == 'active-fade' else 1_500_000)
    notes = report['authored_notes']
    if [note['pitch'] for note in notes] != [1068, 1132, 2140] or any(
            not play <= note['spc_cycle'] < stop for note in notes):
        raise ValueError('the uploaded score did not play all three authored notes')
    for register in (0x0c, 0x1c):
        changes = [write for write in report['post_handoff'] if write['address'] == register]
        before = [write['value'] for write in changes if fade < write['spc_cycle'] < play]
        last = before[-1] if before else 96
        partial = report['model'] == 'sgb2' and state == 'active-fade'
        expected = 96 if state == 'unmuted' else 0
        if not (0 < last < 96 if partial else last == expected):
            raise ValueError(f'${register:02X} held at unexpected gain {last} after the upload')
        if state != 'unmuted':
            start_level = next((w['value'] for w in reversed(changes) if w['spc_cycle'] <= crossing), 96)
            reached = 0 < start_level < 96 if state == 'active-fade' else start_level == 0
            if not reached:
                raise ValueError(f'${register:02X} did not reach the intended gain around the upload')
            descending = [value for value, _ in groupby(before)]
            if descending != list(range(95, last - 1, -1)):
                raise ValueError(f'${register:02X} skipped a falling gain level during the upload')
        after = [write['value'] for write in changes if play <= write['spc_cycle'] < stop]
        levels = [value for value, _ in groupby([last, *after])]
        if levels != list(range(last, 97)):
            raise ValueError(f'${register:02X} did not resume from gain {last}: {levels}')


def verify_preload_gain(report, state):
    expected_samples = [hashlib.sha256(b'\xa3' + byte * 8).hexdigest() for byte in (b'\x11', b'\x22')]
    if report['packed_sample_sha256'] != expected_samples:
        raise ValueError('the asset-only transfer did not retain both samples')
    packets = report['sound_packets']
    attributes = GAIN_STATES[state][1]
    if [p['parameters'] for p in packets] != [0x80001380, 0x80000080 | (attributes << 16),
                                             0x80001380, 0x80008080]:
        raise ValueError('missing or out-of-order SOUND requests')
    _, control, unmute, stop = (p['spc_cycle'] for p in packets)
    for register in (0x0C, 0x1C):
        writes = [w for w in report['post_handoff'] if w['address'] == register]
        before = [w['value'] for w in writes if control <= w['spc_cycle'] < unmute]
        after = [w['value'] for w in writes if unmute <= w['spc_cycle'] < stop]
        levels = [value for index, value in enumerate(before) if index == 0 or value != before[index - 1]]
        if state == 'unmuted':
            if any(value != 96 for value in before + after):
                raise ValueError(f'${register:02X} dropped from steady gain')
        elif levels != list(range(95, -1, -1)) or after != list(range(1, 97)):
            edge = next(((a, b) for a, b in zip(levels, levels[1:]) if b != a - 1), None)
            raise ValueError(f'${register:02X} changed the preload fade: first bad step {edge}, '
                             f'{len(levels)} falling and {len(after)} rising levels')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('cartridge', help='authored path, resident-fade, handoff-/preload- plus gain state, or idle-score-{0,4}')
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--original', action='store_true', help='use caller-owned original images')
    parser.add_argument('--verify-startup', action='store_true', help='check the idle cartridge startup envelope')
    parser.add_argument('--idle-score-bytes', type=int, choices=IDLE_SCORE_WIDTHS, default=256,
                        help='pad an authored idle score to this upload size (default: 256)')
    args = parser.parse_args()
    with TemporaryDirectory(prefix='gbb-sgb-boot-gain-cartridge-') as name:
        resident_fade = args.cartridge == 'resident-fade'
        kind, _, state = args.cartridge.partition('-')
        gain_handoff = kind == 'handoff' and state in GAIN_STATES
        preload_gain = kind == 'preload' and state in GAIN_STATES
        idle_score = args.cartridge in tuple(f'idle-score-{delay}' for delay in IDLE_SCORE_DELAYS)
        if args.idle_score_bytes != 256 and not idle_score:
            parser.error('--idle-score-bytes requires an idle-score witness')
        cartridge = Path(args.cartridge)
        if resident_fade:
            cartridge = Path(name) / 'resident-fade.gb'
            cartridge.write_bytes(build_resident_fade())
        if gain_handoff:
            cartridge = Path(name) / f'{args.cartridge}.gb'
            cartridge.write_bytes(build_gain_handoff(state))
        if preload_gain:
            cartridge = Path(name) / f'{args.cartridge}.gb'
            cartridge.write_bytes(build_preload_gain(state))
        if idle_score:
            if args.model != 'sgb1':
                parser.error('the idle score startup ramp applies to SGB1')
            cartridge = Path(name) / f'{args.cartridge}.gb'
            cartridge.write_bytes(build_idle_score(int(args.cartridge.rsplit('-', 1)[1]),
                                                  args.idle_score_bytes))
        result = measure(args.trace, args.images, args.model, cartridge,
                         original=args.original, resident_fade=resident_fade, gain_handoff=gain_handoff,
                         preload_gain=preload_gain, idle_score=idle_score, score_bytes=args.idle_score_bytes)
    with args.output.open('x') as output:
        json.dump(result, output, indent=2)
        output.write('\n')
    try:
        if args.verify_startup:
            verify_startup_gain(result)
        if resident_fade:
            verify_resident_fade(result)
        if gain_handoff and not args.original:
            verify_gain_handoff(result, state)
        if preload_gain and not args.original:
            verify_preload_gain(result, state)
        if idle_score and not args.original:
            verify_idle_score(result, args.idle_score_bytes)
    except ValueError as error:
        parser.exit(1, f'{args.model}: {error}\n')


if __name__ == '__main__':
    main()
