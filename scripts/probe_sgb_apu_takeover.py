#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify two successive cartridge-owned SPC programs through SGB SOU_TRN."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

from build_sgb_prototype import assemble
from build_sgb_score_atomic_fixture import build_cartridge
from build_sgb_vendor_music_fixture import payload


PROGRAM = '''
    mov $f7, #$a1
    mov a, $0600
    mov $f6, a
    mov a, $0700
    mov $f6, a
    mov $f7, #$a2
    mov $f1, #$80
    jmp $ffc0
'''
REPLACEMENT = '''
    mov $f7, #$b1
    mov a, $0600
    mov $f6, a
    mov a, $0700
    mov $f6, a
    mov $f7, #$b2
hold:
    bra hold
'''
PORT_SEQUENCE = ((0xF7, 0xA1), (0xF6, 0x3C), (0xF6, 0xC3), (0xF7, 0xA2),
                 (0xF4, 0xAA), (0xF5, 0xBB),
                 (0xF7, 0xB1), (0xF6, 0x5D), (0xF6, 0xD5), (0xF7, 0xB2))


def fixture():
    # A 257-byte data block exercises rollover of the IPL byte token.
    # Code and data use separate blocks, and the second list revisits
    # both addresses after the first program returns itself to IPL.
    data = bytes((0x3C,)) + bytes(255) + bytes((0xC3,))
    first = payload(((0x0600, data), (0x0400, assemble(PROGRAM, 'spc', 0x0400))))
    data = bytes((0x5D,)) + bytes(255) + bytes((0xD5,))
    second = payload(((0x0500, assemble(REPLACEMENT, 'spc', 0x0500)), (0x0600, data)), entry=0x0500)
    # The shared builder issues the first SOU_TRN immediately after
    # presenting the first payload. Only request the second one here.
    return build_cartridge((first, second), ((20, bytes((0x49,)), 1),))


def sound_hook_packets(alias, *, display=False):
    """Install an authored cartridge caller for one legacy sound-transfer entry."""
    routine = 0xC576 if alias else 0xC573
    hook = assemble(f'''
        lda $02c2
        cmp #$09
        beq sound
        rts
    sound:
        lda #$6d
        sta $182f
        lda #$01
        sta $4200
        jsr ${routine:04x}
        lda #$69
        sta $182f
        .if display
    verify_port:
        lda $2143
        cmp #$a1
        bne verify_port
        lda #$80
        sta $2100
        stz $212c
        stz $212d
        stz $2130
        stz $2131
        stz $2121
        lda #$e0
        sta $2122
        lda #$03
        sta $2122
        lda #$0f
        sta $2100
    finished:
        bra finished
        .endif
        lda #$31
        sta $4200
        .byte $68, $68
        rts
    ''', 'host', 0x900, features=('display',) if display else ())
    packets = []
    for offset in range(0, len(hook), 11):
        data = hook[offset:offset + 11]
        packets.append(struct.pack('<BHBB', 0x79, 0x900 + offset, 0, len(data))
                       + data.ljust(11, b'\0'))
    packets.append(bytes.fromhex('79 00 08 00 03 4c 00 09') + bytes(8))
    return tuple(packets)


def single_program_fixture(*, lead_frames=0, hook=None, entry=0x2A00, display=False):
    # Isolate transport and execution from the second request and the
    # data block. The cartridge marks the end of its wait in GB HRAM.
    if entry not in (0x0400, 0x2A00):
        raise ValueError('unsupported single program observation address')
    if display and hook is None:
        raise ValueError('the host-side display requires a cartridge hook')
    program = assemble('mov $f7, #$a1\nhold:\n    bra hold\n', 'spc', entry)
    first = payload(((entry, program),), entry=entry)
    return build_cartridge((first,), ((35, None, None),), io_writes=(((0x80, 0x57),),),
                           lead_frames=lead_frames,
                           setup_packets=() if hook is None else sound_hook_packets(hook, display=display))


def port_ownership_fixture():
    # This cartridge owns the four ports. An arbitrary payload may expose
    # the same byte values as the replacement's resident driver.
    code = assemble('''
        mov $f6, #$a7
        mov $f5, #$c4
        mov $f7, #$a5
        mov $f4, #$5a
    idle:
        bra idle
    ''', 'spc', 0x0400)
    upload = payload(((0x0400, code),), entry=0x0400)
    return build_cartridge((upload,), ((20, bytes((0x41, 5, 1, 0x20, 1)), None),),
                           lead_frames=4, io_writes=(((0x80, 0x57),),))


def measure_port_ownership(path):
    rows = json.loads(path.read_text())
    if (rows['format'] != 'gbb-apu-bus-v1' or rows.get('port_writes_from_reset') is not True
            or not 1 <= len(rows['events']) <= 262144):
        raise ValueError('incompatible APU bus trace')
    expected = ((0xF6, 0xA7), (0xF5, 0xC4), (0xF7, 0xA5), (0xF4, 0x5A))
    sequence = []
    start = None
    interference = []
    for row in rows['events']:
        if start is not None:
            if row['kind'] == 'H':
                interference.append({'half_clock': row['spc_half_clock'],
                                     'address': row['address'], 'value': row['value']})
            continue
        if row['kind'] != 'W':
            continue
        pair = (row['address'], row['value'])
        if pair == expected[len(sequence)]:
            sequence.append(pair)
            if len(sequence) == len(expected):
                start = row['spc_half_clock']
        else:
            sequence = [pair] if pair == expected[0] else []
    return {'authored_signature_half_clock': start, 'host_writes_after_signature': interference}, (
        start is not None and not interference)


def measure_ports(events, *, ipl_pair_limit):
    observed = []
    for clock, port, value in events:
        pair = (port, value)
        if pair not in PORT_SEQUENCE:
            continue
        if not observed and pair != PORT_SEQUENCE[0]:
            continue
        # A protocol token can also have the value AA. The real IPL
        # entry has an adjacent BB write. Keep that pair only.
        if pair == (0xF4, 0xAA) and len(observed) != 4:
            continue
        observed.append((clock, port, value))
    if not observed:
        raise ValueError('first uploaded SPC program did not run')
    start = observed[0][0]
    result = [{'clock_after_first_marker': clock - start, 'port': port, 'value': value}
              for clock, port, value in observed]
    signature = tuple((port, value) for _, port, value in observed)
    # Mesen's SNES clock is sampled at synchronization points. Multiple
    # writes from one SPC run can carry the same master-clock value.
    passed = (signature == PORT_SEQUENCE and 0 <= observed[5][0] - observed[4][0] < ipl_pair_limit
              and observed[6][0] > observed[5][0] > start
              and all(before[0] <= after[0] for before, after in zip(observed, observed[1:])))
    return result, passed


def apu_events(path):
    trace = json.loads(path.read_text())
    if (trace['format'] != 'gbb-apu-bus-v1' or trace.get('port_writes_from_reset') is not True
            or not 1 <= len(trace['events']) <= 262144):
        raise ValueError('incompatible APU bus trace')
    return ((row['spc_half_clock'], row['address'], row['value']) for row in trace['events']
            if row['kind'] == 'W')


def measure_hook(path, memory):
    wram = memory.read_bytes()
    if len(wram) != 0x20000:
        raise ValueError('incorrect SNES WRAM dump size')
    markers = [clock for clock, port, value in apu_events(path) if (port, value) == (0xF7, 0xA1)]
    stage = wram[0x182F]
    return {'wram_hook_stage': stage, 'execution_marker_clocks': markers}, stage == 0x69 and len(markers) == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--original', action='store_true', help='use the caller-owned input names and clock profile')
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument('--hook', choices=('c573', 'c576'),
                          help='check a cartridge call to this synchronous sound-transfer entry')
    scenario.add_argument('--port-ownership', action='store_true',
                          help='check that an external executable keeps exclusive access to the ports')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        images = args.images.resolve()
        program, ipl = images / f'{args.model}.program.rom', images / 'spc700.rom'
        boot = images / ('sgb.boot.rom' if args.original and args.model == 'sgb1' else f'{args.model}.boot.rom')
        if args.port_ownership:
            witness = port_ownership_fixture()
        elif args.hook:
            witness = single_program_fixture(lead_frames=4, hook=args.hook == 'c576')
        else:
            witness = fixture()
        with TemporaryDirectory(prefix='gbb-sgb-apu-takeover-') as name:
            work = Path(name)
            game, schedule, bus = work / 'takeover.gb', work / 'input.txt', work / 'bus.json'
            memory = work / 'host.wram'
            game.write_bytes(witness)
            schedule.write_text('GBB SGB input v1\n0 none\n')
            command = [args.trace.resolve(), program, ipl, f'--sync-gb-{args.model}', game, boot,
                       '--native-gb-input', '--input-script', schedule, '--ppu-dma-timing',
                       '--fractional-apu-sync', '--host-bus-timing', '--instruction-limit',
                       '10500000' if args.original else '2300000', '--apu-upload-trace', '--apu-bus-output', bus]
            if args.original and args.model == 'sgb1':
                command.extend(('--apu-clock-hz', '1025280'))
            if args.hook:
                command.extend(('--host-wram-output', memory))
            result = subprocess.run(command, capture_output=True, timeout=600)
            if result.returncode != 4 or b'reached instruction bound' not in result.stderr:
                diagnostic = result.stderr.decode(errors='replace').strip()[-300:]
                raise ValueError(f'{args.model}: trace stopped with {result.returncode}: {diagnostic}')
            if args.hook:
                observations, passed = measure_hook(bus, memory)
            elif args.port_ownership:
                observations, passed = measure_port_ownership(bus)
                sound = re.findall(rb'\bSOUND_delivered=(\d+)\b', result.stderr)
                delivered = int(sound[-1]) if sound else 0
                observations['sound_packets_delivered'] = delivered
                passed &= delivered == 1
            else:
                observations, passed = measure_ports(apu_events(bus), ipl_pair_limit=32)
        report = {'format': 'gbb-sgb-apu-takeover-v1', 'model': args.model, 'original': args.original,
                  'clock_domain': 'SPC700 half clocks',
                  'hook': args.hook,
                  'port_ownership': args.port_ownership,
                  'cartridge_sha256': hashlib.sha256(witness).hexdigest(),
                  'images_sha256': {image.name: hashlib.sha256(image.read_bytes()).hexdigest()
                                    for image in (program, boot, ipl)},
                  'observations': observations, 'passed': passed}
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if not passed:
            if args.port_ownership:
                raise ValueError('incorrect SOUND delivery or SPC port ownership after takeover')
            raise ValueError('missing hook return or unexpected authored program marker' if args.hook
                             else 'unexpected port writes or missing second program')
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SPC takeover probe failed: {error}\n')


if __name__ == '__main__':
    main()
