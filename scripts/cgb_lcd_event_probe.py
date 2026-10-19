#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored startup-memory and GDMA clock witnesses; never approve a baseline."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import cgb_frame_anchor_probe as anchor

TARGET = 1200000


def witness(kind, blocks=1, double_speed=False):
    if kind not in ('control', 'gdma', 'hram', 'cart') or not 1 <= blocks <= 128:
        raise ValueError('invalid witness')
    data = bytearray(anchor.probe_rom())
    code = bytearray.fromhex('f3 31 fe ff af e0 40')
    if double_speed:
        code += bytes.fromhex('3e 01 e0 4d 10 00')
    if kind in ('hram', 'cart'):
        # Undefined power-on byte controls execution duration. The owned boot
        # does not initialize this address. Both branches are valid programs.
        if kind == 'cart':
            data[0x147] = 0x1b  # MBC5 + SRAM + battery; no battery file loaded
            data[0x149] = 3     # 32-KiB SRAM
            code += bytes.fromhex('3e 0a ea 00 00 fa 00 a0')
        else:
            code += bytes.fromhex('f0 8b')
        code += bytes.fromhex('e6 80 28 09 01 00 10 0b 78 b1 20 fb 00')
    else:
        code += bytes.fromhex('3e c0 e0 51 af e0 52 e0 53 e0 54')
        code += bytes((0x3e, blocks - 1, 0xe0, 0x55 if kind == 'gdma' else 0x75))
    code += bytes.fromhex('3e 91 e0 40 18 fe')
    data[0x150:0x150 + len(code)] = code
    checksum = 0
    for byte in data[0x134:0x14d]:
        checksum = (checksum - byte - 1) & 255
    data[0x14d] = checksum
    data[0x14e:0x150] = b'\0\0'
    data[0x14e:0x150] = (sum(data) & 65535).to_bytes(2, 'big')
    return bytes(data)


def read_events(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if len(rows) > 262144:
        raise ValueError('unbounded event trace')
    previous = 0
    for row in rows:
        if (row.get('event') not in ('lcdc_write', 'ppu_transition', 'frame_notification')
                or type(row.get('begin_8mhz')) is not int
                or type(row.get('end_8mhz')) is not int
                or not 0 <= row['begin_8mhz'] <= row['end_8mhz'] <= TARGET + 20000
                or row['end_8mhz'] < previous):
            raise ValueError('invalid event interval')
        previous = row['end_8mhz']
    return rows


def lcd_duration(events):
    edges = [row for row in events if row['event'] == 'lcdc_write'
             and (row['old'] ^ row['value']) & 128]
    if len(edges) != 2 or edges[0]['value'] & 128 or not edges[1]['value'] & 128:
        raise ValueError('expected exactly one LCD off/on pair')
    # Use containing instruction boundaries for both cores, never callback
    # microphases as if they were equivalent hardware-edge timestamps.
    return edges[1]['end_8mhz'] - edges[0]['end_8mhz']


def run_probe(gbb, sameboy, output):
    output.mkdir(parents=True, exist_ok=False)
    boot = output / 'owned.bin'
    boot.write_bytes(anchor.owned_boot())
    commands, measurements = [], {}
    variants = [('hram', 1, False), ('cart', 1, False)] + [
        (kind, blocks, speed) for speed in (False, True)
        for blocks in (1, 2, 128) for kind in ('control', 'gdma')]
    for kind, blocks, speed in variants:
        name = f'{kind}-{blocks}-{"double" if speed else "normal"}'
        rom = output / (name + '.gbc')
        rom.write_bytes(witness(kind, blocks, speed))
        for core, controlled in [('gbb', False), ('sameboy', True)] + (
                [('sameboy', False)] if kind in ('hram', 'cart') else []):
            label = f'{name}-{core}-{controlled}'
            takes = []
            # An unobserved take checks that frequent reference synchronization
            # and write callbacks do not change final pixels or CPU/PPU metadata.
            for take in (1, 2, 3):
                prefix = output / f'{label}-{take}'
                command = ([str(gbb), str(rom), 'owned'] if core == 'gbb' else
                           [str(sameboy), str(rom), str(boot), 'cgb-e'])
                command += [str(TARGET), str(prefix)]
                event_path = Path(str(prefix) + '.events.jsonl')
                if take != 3:
                    command += ['--events', str(event_path)]
                if controlled:
                    command.append('--gbb-power-on-memory')
                commands.append(command)
                result = subprocess.run(command, capture_output=True, text=True, timeout=60)
                Path(str(prefix) + '.stderr').write_text(result.stderr)
                if result.returncode:
                    raise ValueError(f'{label}: capture failed ({result.returncode})')
                metadata = [json.loads(line) for line in result.stdout.splitlines()]
                if len(metadata) != 2 or metadata[0]['pc'] != 256:
                    raise ValueError('invalid handoff/capture')
                capture = metadata[-1].copy()
                if (capture.get('target_8mhz') != TARGET or
                        not TARGET <= capture.get('clocks_8mhz', -1) <= TARGET + 20000 or
                        not 0 <= capture.get('ly', -1) <= 153 or
                        type(capture.get('completed_frames')) is not int):
                    raise ValueError('invalid elapsed capture anchor/state')
                capture.pop('pixels_flushed', None)  # host synchronization metric
                image = Path(str(prefix) + f'-{TARGET}.ppm').read_bytes()
                events = read_events(event_path) if take != 3 else None
                takes.append(dict(metadata=metadata[0], capture=capture,
                                  image_sha256=hashlib.sha256(image).hexdigest(), events=events))
            if takes[0] != takes[1]:
                raise ValueError('event trace did not repeat')
            if any(takes[0][key] != takes[2][key] for key in ('metadata', 'capture', 'image_sha256')):
                raise ValueError('observation changed capture state/output')
            measurements[label] = dict(lcd_off_duration_8mhz=lcd_duration(takes[0]['events']),
                                       metadata=takes[0]['metadata'], capture=takes[0]['capture'],
                                       first_visible_ly_zero=next((row for row in takes[0]['events']
                                           if row['event'] == 'ppu_transition' and row['ly'] == 0
                                           and row['old_ly'] != 0), None),
                                       repeatable=True, observer_equivalent=True)
    # Equality of these visible handoff values is a prerequisite, never a
    # claim that independently implemented hidden peripherals are identical.
    for kind, blocks, speed in variants:
        name = f'{kind}-{blocks}-{"double" if speed else "normal"}'
        a = measurements[f'{name}-gbb-False']['metadata']
        b = measurements[f'{name}-sameboy-True']['metadata']
        for key in ('boot_clocks_8mhz', 'pc', 'af', 'bc', 'de', 'hl', 'sp', 'div', 'lcdc', 'ly'):
            if a[key] != b[key]:
                raise ValueError(f'non-equivalent visible handoff: {name} / {key}')
    dma = []
    for speed in (False, True):
        for blocks in (1, 2, 128):
            suffix = f'{blocks}-{"double" if speed else "normal"}'
            delays = {}
            for core, controlled in [('gbb', False), ('sameboy', True)]:
                delays[core] = (measurements[f'gdma-{suffix}-{core}-{controlled}']['lcd_off_duration_8mhz']
                                - measurements[f'control-{suffix}-{core}-{controlled}']['lcd_off_duration_8mhz'])
            dma.append(dict(blocks=blocks, double_speed=speed, delay_8mhz=delays,
                            match=delays['gbb'] == delays['sameboy']))
    memory_controls = {}
    for kind in ('hram', 'cart'):
        memory_controls[kind] = dict(
            native_duration_8mhz=measurements[f'{kind}-1-normal-sameboy-False']['lcd_off_duration_8mhz'],
            controlled_duration_8mhz=measurements[f'{kind}-1-normal-sameboy-True']['lcd_off_duration_8mhz'],
            gbb_duration_8mhz=measurements[f'{kind}-1-normal-gbb-False']['lcd_off_duration_8mhz'])
    report = dict(schema='gbb-cgb-lcd-event-probe-v1', qualification=False, baseline_modified=False,
                  boot_sha256=hashlib.sha256(boot.read_bytes()).hexdigest(),
                  memory_controls=memory_controls, dma=dma, measurements=measurements, commands=commands)
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gbb-capture', type=Path, required=True)
    parser.add_argument('--sameboy-capture', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run_probe(args.gbb_capture.resolve(), args.sameboy_capture.resolve(), args.output.resolve())
        print(json.dumps({key: report[key] for key in ('schema', 'qualification', 'memory_controls', 'dma')}))
        return 0 if all(row['match'] for row in report['dma']) else 1
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.exit(2, f'LCD event probe failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
