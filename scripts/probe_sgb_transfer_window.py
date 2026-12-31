#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe DATA_TRN frame selection and overlapping DATA_SND writes in Mesen."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from gb_hardware_rom import LOGO, checksums


FIXTURE = Path(__file__).resolve().parents[1] / 'tests/fixtures/sgb/portable/transfer_window.asm'
STAMP_TAG = re.compile(r'stamp-delay-([1-9][0-9]*)(?:-lcd-start-([1-9][0-9]*))?'
                       r'(?:-seed-wait-([1-9][0-9]*))?')


def build_cart(work, follow_up, rgbasm, rgblink, *, delay=None, lcd_start_delay=None,
               seed_wait=None, stable=False, lcd_off=False, show_result=False):
    tag = 'stamp' if follow_up is None else f'follow-up-{follow_up}'
    defines = [] if follow_up is None else ['-D', f'FOLLOW_UP={follow_up}']
    if show_result:
        if follow_up not in (0, 1, 4) or any((delay, lcd_start_delay, seed_wait, stable, lcd_off)):
            raise ValueError('transfer readback requires an unmodified 0, 1 or 4-field follow-up')
        tag = f'transfer-readback-{follow_up}'
        defines += ['-D', 'SHOW_TRANSFER_RESULT=1', '-I', f'{work}/']
    if stable:
        tag = 'stable'
        defines += ['-D', 'STABLE_PAYLOAD=1']
    if lcd_off:
        tag = 'lcd-off'
        defines += ['-D', 'LCD_OFF=1']
    if delay is not None:
        tag = f'{tag}-delay-{delay}'
        defines += ['-D', f'REQUEST_DELAY={delay}']
    if lcd_start_delay is not None:
        tag = f'{tag}-lcd-start-{lcd_start_delay}'
        defines += ['-D', f'LCD_START_DELAY={lcd_start_delay}']
    if seed_wait is not None:
        tag = f'{tag}-seed-wait-{seed_wait}'
        defines += ['-D', f'SEED_WAIT={seed_wait}']
    obj = work / f'{tag}.o'
    linked = work / f'{tag}.raw'
    subprocess.run([rgbasm, '-Wall', '-Wextra', '-I', str(FIXTURE.parent) + '/', *defines,
                    '-o', obj, FIXTURE], check=True, timeout=30)
    subprocess.run([rgblink, '-o', linked, obj], check=True, timeout=30)
    rom = bytearray(linked.read_bytes())
    if len(rom) > 0x8000 or rom[0x100:0x104] != bytes.fromhex('00c35001') or any(rom[0x104:0x150]):
        raise ValueError('invalid linked cartridge layout')
    rom.extend(bytes(0x8000 - len(rom)))
    rom[0x104:0x134] = LOGO
    rom[0x134:0x140] = b'GBB SGB XFER'
    rom[0x146] = 3
    rom[0x14b] = 0x33
    path = work / f'{tag}.gb'
    path.write_bytes(checksums(rom))
    return tag, path


def read_observation(lines, ipl, *, stable=False, lcd_off=False, replay=False):
    events = []
    registers = []
    restored_events = []
    phase_events = []
    poll_history = []
    poll_history_counts = {}
    host_timing = []
    host_irq_config = []
    saved = restored_edges = None
    markers = {}
    rows = {index: {} for index in range(13)}
    edges = None
    deadline = None
    request_end = None
    for line in lines:
        kind, *data = line.split(',')
        if kind == 'deadline':
            if deadline is not None or not stable or len(data) != 1:
                raise ValueError('unexpected transfer deadline snapshot')
            deadline = bytes.fromhex(data[0])
            if len(deadline) != 4096:
                raise ValueError('incorrect transfer deadline snapshot size')
            continue
        values = tuple(map(int, data))
        if kind == 'marker':
            field, phase, clock = values
            markers[phase] = (field, clock)
        elif kind == 'row':
            row, value, count = values
            rows[row][value] = count
        elif kind == 'edges':
            edges = values
        elif kind == 'request_end':
            if request_end is not None or len(values) != 2:
                raise ValueError('unexpected request completion marker')
            request_end = values
        elif kind in ('packet', 'write'):
            events.append((kind, *values))
        elif kind in ('register_read', 'register_write', 'register_poll'):
            if len(values) != (6 if kind == 'register_poll' else 5):
                raise ValueError('incomplete ICD register observation')
            registers.append((kind.removeprefix('register_'), *values))
        elif kind in ('guest_control', 'guest_lcd'):
            if len(values) != 4:
                raise ValueError('incomplete guest phase observation')
            phase_events.append((kind, *values))
        elif kind == 'poll_history':
            field, clock, line, ready = values
            poll_history.append((field, clock, line, ready))
        elif kind == 'poll_history_count':
            field, count = values
            poll_history_counts[field] = count
        elif kind == 'host_timing':
            field, clock, line, address, value = values
            host_timing.append((field, clock, line, address, value))
        elif kind == 'host_irq_config':
            field, clock, line, address, value = values
            host_irq_config.append((field, clock, line, address, value))
        elif kind == 'saved':
            saved = values
        elif kind == 'restored_edges':
            restored_edges = values
        elif kind in ('restored_packet', 'restored_write'):
            restored_events.append((kind.removeprefix('restored_'), *values))
    if ipl is not None:
        reset = int.from_bytes(ipl.read_bytes()[-2:], 'little')
        if f'ipl,{reset}' not in lines:
            raise ValueError('replacement IPL reset vector did not execute')
    expected_markers = {0x57, 0xA5} if stable or lcd_off else {0x57, 0xA5, *range(1, 8)}
    if set(markers) != expected_markers or edges is None or request_end is None:
        raise ValueError('incomplete guest execution or WRAM readback')
    if not markers[0x57][1] < request_end[1] < markers[0xA5][1]:
        raise ValueError('request completion outside observation window')
    if any(sum(row.values()) != min(320, 4096 - index * 320) for index, row in rows.items()):
        raise ValueError('incomplete per-row WRAM records')
    observation = {'markers': markers, 'request_end': request_end, 'bus': events, 'rows': rows, 'edges': edges}
    if registers:
        observation['registers'] = registers
    if phase_events:
        observation['guest_phase'] = phase_events
    if poll_history_counts:
        observation['poll_history'] = poll_history
        observation['poll_history_counts'] = poll_history_counts
    if host_timing:
        observation['host_timing'] = host_timing
    if host_irq_config:
        observation['host_irq_config'] = host_irq_config
    if replay:
        if saved is None or restored_edges is None:
            raise ValueError('missing transfer replay checkpoint or readback')
        continuation = [event for event in events if event[3] >= saved[1]]
        if not continuation or restored_events != continuation or restored_edges != edges:
            raise ValueError('replayed transfer timing or work RAM differs')
        observation['replay'] = {'saved': saved, 'edges': restored_edges, 'bus': restored_events}
    if stable:
        if deadline is None:
            raise ValueError('missing transfer deadline snapshot')
        expected = bytes(value for tile in range(256) for line in range(8)
                         for value in (tile ^ (line * 17), (tile * 3 + line * 37) & 0xFF))
        observation['deadline'] = {
            'bytes': len(deadline), 'sha256': sha256(deadline).hexdigest(),
            'expected_sha256': sha256(expected).hexdigest(),
            'mismatched_bytes': sum(a != b for a, b in zip(deadline, expected, strict=True))}
    return observation


def verify_stamp(rows, stamp):
    if set(rows) != set(range(13)):
        return False
    value = stamp * 0x11
    for index, row in rows.items():
        half_row = min(320, 4096 - index * 320) // 2
        expected = {0: half_row, value: half_row} if stamp else {0: 2 * half_row}
        if row != expected:
            return False
    return True


def reference_cases(path, region, model):
    reference = json.loads(path.read_bytes())
    if not isinstance(reference, dict) or reference.get('format') != 'gbb-sgb-data-transfer-v1' \
            or reference.get('region') != region:
        raise ValueError('incompatible DATA_TRN reference')
    try:
        expected_cases = reference['boards'][model]['cases']
    except (KeyError, TypeError) as error:
        raise ValueError('DATA_TRN reference has no case table for this board') from error
    if not isinstance(expected_cases, dict) or not expected_cases:
        raise ValueError('invalid DATA_TRN reference case table')
    return expected_cases


def reference_phases(cases):
    for tag in cases:
        match = STAMP_TAG.fullmatch(tag)
        if not match:
            raise ValueError(f'{tag}: invalid DATA_TRN reference phase')
        delay, lcd, seed = (int(value) if value else None for value in match.groups())
        if delay > 2400 or (lcd is not None and lcd > 2400) or (seed is not None and seed > 255):
            raise ValueError(f'{tag}: DATA_TRN reference phase out of range')
        yield None, delay, lcd, seed


def verify_reference(report, path):
    expected_cases = reference_cases(path, report['region'], report['model'])
    for tag, actual in report['cases'].items():
        expected = expected_cases.get(tag)
        if not isinstance(expected, dict) or type(expected.get('stamp')) is not int \
                or not 0 <= expected['stamp'] <= 7:
            raise ValueError(f'{tag}: no valid pinned DATA_TRN observation')
        if actual['cartridge_sha256'] != expected.get('cartridge_sha256'):
            raise ValueError(f'{tag}: cartridge differs from the pinned observation')
        packets = [event[4] for event in actual['bus'] if event[0] == 'packet']
        if packets != [0x81] or not verify_stamp(actual['rows'], expected['stamp']):
            raise ValueError(f"{tag}: expected one DATA_TRN and a coherent stamp {expected['stamp']}")


def order_error(case, lcd_off):
    destination, last, outside = 0x7F2000, 0x7F2FFF, 0x7F3000
    packets = [event for event in case['bus'] if event[0] == 'packet']
    writes = [tuple(event[3:]) for event in case['bus'] if event[0] == 'write']
    if [event[4] for event in packets] != [0x81, 0x79]:
        return 'did not receive both commands in order'
    if lcd_off:
        if tuple(case['edges']) != (0x76, 0xA6, 0x3C) or [item[1:] for item in writes] != [(last, 0xA6), (outside, 0x3C)]:
            return 'disabled LCD modified the transfer destination or blocked the next packet'
        if not 6 <= packets[1][1] - packets[0][1] <= 9:
            return 'receiver did not wait for the capture timeout'
        return None
    if tuple(case['edges']) != (0, 0xA6, 0x3C) or [item[1:] for item in writes] != [
        (destination, 0), (last, 0), (last, 0xA6), (outside, 0x3C)
    ]:
        return 'the screen copy and direct write did not commit in order'
    if not packets[0][3] < writes[0][0] < writes[1][0] < packets[1][3] < writes[2][0]:
        return 'packet receiver consumed the later command before the screen copy finished'
    return None


def build_readbacks(work, tools):
    source = FIXTURE.with_name('transfer_readback.asm')
    obj = work / 'transfer_readback.o'
    binary = work / 'transfer_readback.bin'
    subprocess.run([tools.ca65, '-o', obj, source], check=True, timeout=30)
    subprocess.run([tools.ld65, '-C', source.with_suffix('.cfg'), '-o', binary, obj], check=True, timeout=30)
    if binary.stat().st_size != 88:
        raise ValueError('the transfer readback requires eight complete DATA_SND payloads')
    return {f'{tag}.gb': path.read_bytes() for tag, path in (
        build_cart(work, follow_up, tools.rgbasm, tools.rgblink, show_result=True)
        for follow_up in (0, 1, 4))}


def run(args, work):
    executable = work / 'Mesen'
    shutil.copy2(args.mesen, executable)
    script = work / 'probe_sgb_transfer_window.lua'
    shutil.copyfile(Path(__file__).with_suffix('.lua'), script)
    firmware = work / 'Firmware'
    firmware.mkdir()
    model = int(args.model[-1])
    program = args.images / f'{args.model}.program.rom'
    boot_name = 'sgb.boot.rom' if args.original and model == 1 else f'{args.model}.boot.rom'
    boot = args.images / boot_name
    ipl = None if args.original else (args.images / 'spc700.rom').resolve()
    shutil.copyfile(program, firmware / f'SGB{model}.sfc')
    shutil.copyfile(boot, firmware / ('sgb_boot.bin' if model == 1 else 'sgb2_boot.bin'))
    (work / 'settings.json').write_text('{}\n')
    trace = work / 'transfer.csv'
    env = dict(os.environ, GBB_TRANSFER_TRACE=str(trace), GBB_TRANSFER_IPL=str(ipl) if ipl else '',
               GBB_TRANSFER_STABLE=str(int(args.stable)), GBB_TRANSFER_BUS=str(int(args.capture_bus)),
               GBB_TRANSFER_POLLS=str(int(args.capture_polls)),
               GBB_TRANSFER_POLL_FIELDS=str(args.poll_fields),
               GBB_TRANSFER_POLL_HISTORY=str(args.poll_history),
               GBB_TRANSFER_PHASE=str(int(args.capture_phase)),
               GBB_TRANSFER_REPLAY=str(int(args.replay)))
    env.setdefault('SDL_AUDIODRIVER', 'dummy')
    command = [executable, '--testRunner', f'--timeout={args.timeout}',
               f'--snes.region={args.region.capitalize()}', '--gameBoy.model=SuperGameboy',
               f'--gameBoy.useSgb2={str(model == 2).lower()}',
               '--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros',
               '--debug.scriptWindow.allowIoOsAccess=true']
    cases = {}
    phases = ((None, delay) for delay in dict.fromkeys(args.delay)) if args.delay else (
        (follow_up, None) for follow_up in dict.fromkeys(args.follow_up or (None,)))
    if args.lcd_off:
        phases = ((0, None),)
    phases = [(follow_up, delay, args.lcd_start_delay, args.seed_wait) for follow_up, delay in phases]
    if args.all_reference_cases:
        phases = list(reference_phases(reference_cases(args.reference, args.region, args.model)))
    for follow_up, delay, lcd_start_delay, seed_wait in phases:
        if args.readback_suite:
            tag = f'transfer-readback-{follow_up}'
            cartridge = args.readback_suite / f'{tag}.gb'
        else:
            tag, cartridge = build_cart(work, follow_up, args.rgbasm, args.rgblink,
                                        delay=delay, lcd_start_delay=lcd_start_delay,
                                        seed_wait=seed_wait, stable=args.stable, lcd_off=args.lcd_off)
        trace.unlink(missing_ok=True)
        result = subprocess.run([*command, cartridge, script], cwd=work, env=env,
                                capture_output=True, timeout=args.timeout + 15)
        lines = trace.read_text().splitlines() if trace.is_file() else []
        if result.returncode or not lines or not lines[-1].startswith('complete,'):
            detail = (result.stdout + result.stderr).decode(errors='replace')[-350:]
            raise ValueError(f'{tag}: Mesen exited {result.returncode} before readback ({detail})')
        cases[tag] = {'cartridge_sha256': sha256(cartridge.read_bytes()).hexdigest(),
                      **read_observation(lines, ipl, stable=args.stable, lcd_off=args.lcd_off, replay=args.replay)}
        if args.verify_order:
            cases[tag]['order_error'] = order_error(cases[tag], args.lcd_off)
        if args.capture_phase:
            phase_events = cases[tag].get('guest_phase', ())
            if {kind for kind, _, _, _, value in phase_events if value & 0x80} != {
                'guest_control', 'guest_lcd'
            }:
                raise ValueError(f'{tag}: missing guest release or LCD-enable observation')
    inputs = (args.mesen, script, program, boot) + ((ipl,) if ipl else ())
    return {'model': args.model, 'region': args.region, 'original': args.original, 'cases': cases,
            'image_sha256': {path.name: sha256(path.read_bytes()).hexdigest() for path in inputs}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mesen', type=Path)
    parser.add_argument('images', type=Path)
    parser.add_argument('model', choices=('sgb1', 'sgb2'))
    parser.add_argument('region', choices=('ntsc', 'pal'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--original', action='store_true', help='use caller-owned reference firmware')
    experiment = parser.add_mutually_exclusive_group()
    experiment.add_argument('--follow-up', action='append', type=int, choices=(0, 1, 4),
                            help='send overlapping DATA_SND after this many guest frames')
    experiment.add_argument('--delay', action='append', type=int,
                            help='shift DATA_TRN from VBlank by 1–2400 iterations of 28 guest clocks')
    experiment.add_argument('--lcd-off', action='store_true',
                            help='send both commands with the LCD disabled and observe capture timeout')
    parser.add_argument('--stable', action='store_true',
                        help='check all 4096 bytes of a stable transfer at the fifth subsequent guest VBlank')
    parser.add_argument('--lcd-start-delay', type=int,
                        help='shift guest LCD startup by 1–2400 iterations of 28 guest clocks')
    parser.add_argument('--seed-wait', type=int, choices=range(1, 256), metavar='1..255',
                        help='guest frames before the first seed packet (default 48)')
    parser.add_argument('--expect-stamp', type=int, choices=range(8),
                        help='require the specified authored frame, with 0 for the preceding blank frame')
    parser.add_argument('--reference', type=Path,
                        help='check the cartridge hash and frame against pinned original observations')
    experiment.add_argument('--all-reference-cases', action='store_true',
                            help='run every phase for this board in --reference')
    parser.add_argument('--capture-bus', action='store_true',
                        help='record ICD status transitions, complete packet reads and row selection')
    parser.add_argument('--capture-polls', action='store_true',
                        help='also retain packet-ready polls and SNES scanlines around the request')
    parser.add_argument('--poll-fields', type=int, choices=range(2, 9), default=2,
                        help='fields to observe from the request marker, with a fixed 8192-sample limit')
    parser.add_argument('--poll-history', type=int, choices=range(1, 25), default=0,
                        metavar='1..24',
                        help='retain preceding fields before the request, at most 256 polls and 32 IRQ timer accesses per field')
    parser.add_argument('--capture-phase', action='store_true',
                        help='record guest LCD writes and ICD control writes with SNES scanlines')
    parser.add_argument('--verify-order', action='store_true',
                        help='check that capture finishes or expires before the later direct write')
    parser.add_argument('--replay', action='store_true',
                        help='restore an in-flight transfer and compare packet and WRAM write timing')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--rgbasm', default='rgbasm')
    parser.add_argument('--rgblink', default='rgblink')
    parser.add_argument('--readback-suite', type=Path,
                        help='use the built result-display ROMs for the selected follow-ups')
    args = parser.parse_args()
    if args.readback_suite:
        args.readback_suite = args.readback_suite.resolve()
    if args.output.exists() or args.output.is_symlink() or args.timeout < 1:
        parser.error('expected a fresh output path and a positive timeout')
    if args.delay and any(not 1 <= delay <= 2400 for delay in args.delay):
        parser.error('--delay must be between 1 and 2400 iterations')
    if args.lcd_start_delay is not None and not 1 <= args.lcd_start_delay <= 2400:
        parser.error('--lcd-start-delay must be between 1 and 2400 iterations')
    if args.capture_polls and not args.capture_bus:
        parser.error('--capture-polls requires --capture-bus')
    if args.poll_fields != 2 and not args.capture_polls:
        parser.error('--poll-fields requires --capture-polls')
    if args.poll_history and not args.capture_polls:
        parser.error('--poll-history requires --capture-polls')
    if args.stable and (args.follow_up or args.lcd_off):
        parser.error('--stable requires an active LCD and no overlapping DATA_SND')
    if args.verify_order and (args.original or not (args.follow_up or args.lcd_off)):
        parser.error('--verify-order requires replacement firmware and a follow-up scenario')
    if args.expect_stamp is not None and (args.stable or args.follow_up or args.lcd_off):
        parser.error('--expect-stamp requires the changing stamped screen alone')
    if args.reference and (args.stable or args.follow_up or args.lcd_off or args.expect_stamp is not None):
        parser.error('--reference requires the changing stamped screen without an explicit stamp')
    if args.all_reference_cases and (not args.reference or args.lcd_start_delay is not None
                                     or args.seed_wait is not None):
        parser.error('--all-reference-cases takes its phase settings from --reference')
    if args.replay and not args.verify_order:
        parser.error('--replay requires --verify-order')
    if args.readback_suite and (not args.follow_up or any((args.delay, args.stable, args.lcd_off,
            args.lcd_start_delay, args.seed_wait, args.reference, args.replay, args.verify_order))):
        parser.error('--readback-suite requires explicit, unmodified follow-up cases')
    try:
        with TemporaryDirectory(prefix='gbb-sgb-transfer-window-') as name:
            report = run(args, Path(name))
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        if args.reference:
            verify_reference(report, args.reference)
        if args.stable and any(case['deadline']['mismatched_bytes'] for case in report['cases'].values()):
            parser.exit(1, 'stable transfer differed at the deadline, see report\n')
        if args.expect_stamp is not None and any(
            not verify_stamp(case['rows'], args.expect_stamp) for case in report['cases'].values()
        ):
            parser.exit(1, 'screen transfer used an unexpected frame or mixed rows, see report\n')
        if args.verify_order and any(case['order_error'] for case in report['cases'].values()):
            parser.exit(1, 'commands did not finish in order, see report\n')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'SGB transfer observation failed: {error}\n')


if __name__ == '__main__':
    main()
