#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the opening Timer 0 batch for independently authored multivoice scores."""

import argparse
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_vendor_music_fixture import assets, bank, build_cartridge, payload
from check_sgb_portable_duet import observe


PEERS = {2: (3,), 3: (3, 4), 4: (3, 4, 5), 5: (0, 3, 4, 5),
         6: (0, 1, 3, 4, 5), 7: (0, 1, 3, 4, 5, 6), 8: (0, 1, 3, 4, 5, 6, 7)}
DEFAULT_VOICES = (2, 3, 5, 8)
TEMPOS = (64, 96, 224)
TIMER0_PERIOD_SPC_CLOCKS = 2048
OPENING_READ_TOLERANCE_SPC_CLOCKS = 64
SERVICE_WINDOW = 16_000
SLIDES = ('up', 'down', 'delayed', 'none')
LATENCY_REFERENCE = (Path(__file__).resolve().parents[1] /
                     'tests/fixtures/sgb/portable/paired-pitch-successor-latency.json')
CATALOG_REFERENCE = (Path(__file__).resolve().parents[1] /
                     'tests/fixtures/sgb/portable/paired-catalog-sustain.json')


def build(voices, tempo, catalog, *, slide='up', peer='held', echo=False):
    score = bytearray(bank(echo=False))
    score[0x60:0xd0] = bytes(0x70)
    setup = (0xe0, 2, 0xe1, 10, 0xe5, 160, 0xed, 127, 0xe7, tempo)
    mixer = (0xf7, 1, 32, 0, 0xf5, 4, 16, 24) if echo else ()
    start, target = (0xa4, 0x98) if slide == 'down' else (0x98, 0xa4)
    ramp = () if slide == 'none' else (0xf9, 2 if slide == 'delayed' else 0, 8, target)
    lead = bytes((*setup, *mixer, 48, 127, start, *ramp, 8, 127, 0x9a, 0))
    held = bytes((*setup, 112, 127, 0xa0, 0))
    score[0x60:0x60 + len(lead)] = lead
    score[0xa0:0xa0 + len(held)] = held
    if voices > 2:
        score.extend(bytes(0x200 - len(score)))
    for voice in PEERS[voices]:
        offset = 0xa0 if voice == 3 else 0x100 + voice * 0x20
        struct.pack_into('<H', score, 0x20 + 2 * voice, 0x2b00 + offset)
        track = held
        if voice != 3 and peer == 'rest':
            track = bytes((*setup, 112, 127, 0xc9, 0))
        if voice != 3 and peer == 'late':
            track = bytes((*setup, 24, 127, 0xc9, 88, 127, 0xa0, 0))
        score[offset:offset + len(track)] = track
    uploads = (payload(((0x2b00, score),)),)
    commands = ()
    if catalog:
        uploads += (payload(assets(descriptor=(2, 255, 224, 184, 4, 0))),)
        commands = ((6, b'\x49', 1),)
    return build_cartridge(uploads, (*commands, (35, b'\x41\0\0\0\1', None)))


def measure(trace, images, model, voices, tempo, catalog, *, original, slide='up',
            peer='held', echo=False, service_trace=False, service_window=None):
    if service_window is None:
        service_window = SERVICE_WINDOW
    program = images / f'{model}.program.rom'
    boot = images / ('sgb.boot.rom' if original and model == 'sgb1' else f'{model}.boot.rom')
    ipl = images / 'spc700.rom'
    contents = build(voices, tempo, catalog, slide=slide, peer=peer, echo=echo)
    with TemporaryDirectory(prefix='gbb-sgb-paired-timer-') as name:
        work = Path(name)
        cart, inputs, dsp, bus = (work / f for f in ('score.gb', 'input.txt', 'dsp.csv', 'bus.json'))
        cart.write_bytes(contents)
        inputs.write_text('GBB SGB input v1\n0 none\n')
        command = [trace, program, ipl, f'--sync-gb-{model}', cart, boot,
                   '--native-gb-input', '--input-script', inputs, '--ppu-dma-timing',
                   '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                   '10500000' if original else '3500000', '--sound-event-trace-output', dsp,
                   '--timer-poll-trace', '--apu-bus-output', bus]
        if original and model == 'sgb1':
            command.extend(('--apu-clock-hz', '1025280'))
        result = subprocess.run(command, capture_output=True, timeout=420, check=False)
        if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
            raise ValueError(f'{model}/{voices}/{tempo}/{catalog}: incomplete trace: {result.stderr[-500:]!r}')
        notes = observe(dsp)
        start, target = (2140, 1068) if slide == 'down' else (1068, 2140)
        sounding_peers = PEERS[voices] if peer == 'held' else (3,)
        opening = {2: start, **dict.fromkeys(sounding_peers, 1700)}
        lead_notes = [event for event in notes if event[1] & 4]
        peer_notes = [event for event in notes if not event[1] & 4]
        extra_peers = {voice: 1700 for voice in PEERS[voices] if voice != 3}
        expected_late_onsets = [extra_peers] if peer == 'late' and extra_peers else []
        if (len(lead_notes) != 2 or lead_notes[0][2] != opening or lead_notes[1][2] != {2: 1200}
                or [pitches for _, _, pitches in peer_notes] != expected_late_onsets):
            raise ValueError(f'{model}/{voices}/{tempo}/{catalog}: incorrect key-ons: {notes}')
        onset, end = (entry[0] for entry in lead_notes)
        bus_trace = json.loads(bus.read_text())
        if bus_trace['format'] != 'gbb-apu-bus-v2':
            raise ValueError('incompatible APU timer trace')
        timer = [(event['spc_half_clock'] - 2 * onset, event['value']) for event in bus_trace['events']
                 if event['kind'] == 'R' and event['address'] == 0xfd and event['value']
                 and 2 * onset - 32000 <= event['spc_half_clock'] < 2 * end]
        steady_dsp = []
        pitch, setup, low = [], [], 0
        with dsp.open() as stream:
            for row in csv.DictReader(stream):
                if row['kind'] != 'D':
                    continue
                tick, register, value = (int(row[key]) for key in ('spc_cycle', 'address', 'value'))
                if onset - 16000 <= tick <= onset + 330:
                    setup.append((tick - onset, register, value))
                if service_trace and onset < tick <= min(end - 1, onset + service_window):
                    steady_dsp.append((tick - onset, register, value))
                if register == 0x22:
                    low = value
                elif register == 0x23 and onset < tick < end - 3000:
                    position = low | value << 8
                    if not pitch or pitch[-1][1] != position:
                        pitch.append((tick - onset, position))
        case = f'{model}/{voices}/{tempo}/{catalog}/{slide}'
        if not any(tick >= 0 for tick, _ in timer):
            raise ValueError(f'{case}: no timer reads after onset')
        if slide == 'none':
            if any(value != start for _, value in pitch):
                raise ValueError(f'{case}: fixed pitch changed before closing key-on')
        elif not pitch or pitch[-1][1] != target:
            raise ValueError(f'{case}: incomplete measured ramp')
        report = {'model': model, 'voices': voices, 'tempo': tempo, 'catalog': catalog,
                  'cartridge_sha256': hashlib.sha256(contents).hexdigest(),
                  'images_sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                                    for image in (program, boot, ipl)},
                  'keyons': lead_notes, 'timer0_nonzero_reads_half_clocks': timer,
                  'dsp_setup_spc_clocks': setup, 'pitch_writes_spc_clocks': pitch}
        if peer_notes:
            report['peer_keyons'] = peer_notes
        if service_trace:
            window_end = 2 * min(end - 1, onset + service_window)
            report['service_trace'] = {
                'dsp_writes_spc_clocks': steady_dsp,
                'timer_reads_half_clocks': [
                    (event['spc_half_clock'] - 2 * onset, event['address'], event['value'])
                    for event in bus_trace['events'] if event['kind'] == 'R'
                    and 0xfd <= event['address'] <= 0xff and 2 * onset < event['spc_half_clock'] <= window_end
                ],
            }
    return report


def measure_master_refresh(row):
    """Relate observed master-volume writes to reads in either clock domain."""
    service = row['service_trace']
    counters = {
        port: [(clock, count) for clock, address, count in service['timer_reads_half_clocks']
               if port == address and count]
        for port in (0xFD, 0xFE, 0xFF)
    }
    volume = [2 * clock for clock, address, _ in service['dsp_writes_spc_clocks']
              if address == 0x0C]
    candidates = {}
    write_offsets = {}
    for port in (0xFD, 0xFF):
        nonzero = counters[port]
        if len(nonzero) < 3 or not volume:
            continue
        times = [clock for clock, _ in nonzero]
        refreshed = {bisect_right(times, clock) - 1 for clock in volume}
        # Compare closed intervals. The opening read may straddle key-on
        # and the last read has no following boundary in the capture.
        open_phases = []
        for initial in range(256):
            phase = initial
            for index, (_, count) in enumerate(nonzero[:-1]):
                accumulated = phase + 44 * count
                phase = accumulated & 255
                if index and (accumulated >= 256) != (index in refreshed):
                    break
            else:
                open_phases.append(initial)
        candidates[f'{port:02x}'] = open_phases
        offsets = {}
        for clock, address, _ in service['dsp_writes_spc_clocks']:
            if address not in (0x0C, 0x1C):
                continue
            previous = bisect_right(times, 2 * clock) - 1
            if 0 <= previous < len(times) - 1:
                offsets.setdefault(f'{address:02x}', set()).add(2 * clock - times[previous])
        write_offsets[f'{port:02x}'] = {address: sorted(samples) for address, samples in offsets.items()}
    return {'nonzero_reads': {f'{port:02x}': len(reads) for port, reads in counters.items()},
            'master_left_writes': len(volume), 'compatible_opening_phase': candidates,
            'master_write_offsets_half_clocks': write_offsets}


def measure_duration(row):
    """Count committed score ticks with two interpretations of Timer 0 batches."""
    phase = timer_ticks = batch_ticks = 0
    reads = [count for tick, count in row['timer0_nonzero_reads_half_clocks'] if tick >= 0]
    for index, count in enumerate(reads):
        previous = phase
        whole, phase = divmod(phase + count * row['tempo'], 256)
        if index:
            timer_ticks += whole
            batch_ticks += phase < previous
    return {'timer_ticks': timer_ticks, 'wrapped_batches': batch_ticks}


def verify_next_note(row, reference):
    if row['cartridge_sha256'] != reference['cartridge_sha256']:
        raise ValueError('cartridge differs from the original timing witness')
    first, last = (event[0] for event in row['keyons'])
    if abs(last - first - reference['next_note_spc_clocks']) > 2 * TIMER0_PERIOD_SPC_CLOCKS:
        raise ValueError(f'{row["model"]}: closing key-on outside two pulses: {last - first}')


def verify_resident_latency(row, reference):
    verify_next_note(row, reference)
    reads = [tick for tick, _ in row['timer0_nonzero_reads_half_clocks'] if tick >= 0]
    opening = reference['first_three_timer_reads_half_clocks'][0][0]
    if not reads or abs(reads[0] - opening) > 2 * OPENING_READ_TOLERANCE_SPC_CLOCKS:
        raise ValueError(f'{row["model"]}: opening timer read too far from {opening}: {reads[:1]}')
    expected = reference['first_three_timer_reads_half_clocks'][2][0]
    # Keep the third read within one Timer 0 period. Startup occupancy
    # and projection still differ and are recorded separately.
    if len(reads) < 3 or abs(reads[2] - expected) > 2 * TIMER0_PERIOD_SPC_CLOCKS:
        raise ValueError(f'{row["model"]}: third timer read outside one pulse of {expected}: {reads[:3]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=lambda path: Path(path).resolve())
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--original', action='store_true', help='use local original program and boot images')
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), action='append')
    parser.add_argument('--voices', choices=tuple(PEERS), type=int, action='append')
    parser.add_argument('--tempo', choices=range(1, 256), metavar='1–255', type=int, action='append')
    parser.add_argument('--slide', choices=SLIDES, default='up')
    parser.add_argument('--peer', choices=('held', 'rest', 'late'), default='held',
                        help='set what every voice except 2 and 3 plays')
    parser.add_argument('--echo', action='store_true', help='add an echo setup and send to the lead track')
    parser.add_argument('--duration-analysis', action='store_true',
                        help='count duration advances predicted by the recorded timer reads')
    parser.add_argument('--service-trace', action='store_true',
                        help='record timer reads and DSP writes after KON')
    parser.add_argument('--service-window', type=int, default=SERVICE_WINDOW, metavar='SPC_CLOCKS')
    parser.add_argument('--master-refresh', action='store_true',
                        help='compare master-volume steps against observed timer counts')
    parser.add_argument('--jobs', type=int, default=2)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument('--verify-resident-latency', action='store_true',
                        help='check the first and third timer reads and closing eight-voice key-on')
    checks.add_argument('--verify-catalog-sustain', action='store_true',
                        help='check the closing key-on of the eight-voice catalog score at tempo 96')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('specify at least one job')
    if not 1 <= args.service_window <= 190_000:
        parser.error('service window must be between 1 and 190000 SPC clocks')
    if args.master_refresh and not args.service_trace:
        parser.error('--master-refresh requires --service-trace')
    if args.output.exists():
        parser.error('output must be a new file')
    models = args.model or ('sgb1', 'sgb2')
    verifying = args.verify_resident_latency or args.verify_catalog_sustain
    slide = args.slide
    if verifying:
        if args.original or args.voices or args.tempo or slide != 'up' or args.peer != 'held' or args.echo:
            parser.error('verification selects its own replacement cartridge')
        cases = [(model, 8, 96, args.verify_catalog_sustain) for model in models]
        if args.verify_catalog_sustain:
            slide = 'none'
            reference = json.loads(CATALOG_REFERENCE.read_text())
            expected_format = 'gbb-sgb-paired-catalog-sustain-v1'
            verify = verify_next_note
        else:
            reference = json.loads(LATENCY_REFERENCE.read_text())
            expected_format = 'gbb-sgb-paired-pitch-successor-latency-v1'
            verify = verify_resident_latency
        if reference['format'] != expected_format:
            parser.error('incompatible paired timer reference')
    else:
        cases = [(model, voices, tempo, catalog) for model in models
                 for voices in args.voices or DEFAULT_VOICES for tempo in args.tempo or TEMPOS
                 for catalog in (False, True)]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(lambda case: measure(args.trace, args.images, *case,
                                                 original=args.original, slide=slide,
                                                 peer=args.peer, echo=args.echo,
                                                 service_trace=args.service_trace,
                                                 service_window=args.service_window), cases))
    if args.duration_analysis:
        for row in rows:
            row['duration_analysis'] = measure_duration(row)
    if args.master_refresh:
        for row in rows:
            row['master_refresh'] = measure_master_refresh(row)
    failures = []
    if verifying:
        for row in rows:
            try:
                verify(row, reference['models'][row['model']])
            except ValueError as error:
                failures.append(str(error))
    report = {'format': 'gbb-sgb-paired-timer-start-v1', 'original': args.original, 'cases': rows}
    if slide != 'up':
        report['slide'] = slide
    if args.peer != 'held':
        report['peer'] = args.peer
    if args.echo:
        report['echo'] = True
    with args.output.open('x') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    for row in rows:
        first = next(event for event in row['timer0_nonzero_reads_half_clocks'] if event[0] >= 0)
        print(row['model'], row['voices'], row['tempo'], row['catalog'], *first)
    if failures:
        raise SystemExit('\n'.join(failures))


if __name__ == '__main__':
    main()
