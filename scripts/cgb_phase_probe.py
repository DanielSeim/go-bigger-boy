#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded CGB revision/STOP research, with observed/plain state checks.

Executes an unchanged public hardware-test ROM under the same owned boot.
CPU-read values and clocks are witnesses. Reference PPU counters are raw lazy
state, not physical dot timestamps. Agreement is never hardware qualification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import cgb_frame_anchor_probe as anchor

MAX_EVENTS = 2048
CLOCK_LIMIT = 150000000


def capture(adapter, rom, boot, model, plain=False, stat_window=False):
    command = ([str(adapter), str(rom), str(boot), model] + (['--plain'] if plain else []) +
               (['--stat-window'] if stat_window else []))
    result = subprocess.run(command, capture_output=True, text=True, timeout=180)
    if result.returncode:
        raise ValueError(f'adapter failed ({result.returncode}): {result.stderr[-1000:]}')
    data = json.loads(result.stdout)
    byte = lambda v: type(v) is int and 0 <= v <= 255
    if (data.get('schema') != 'gbb-cgb-phase-v1' or data.get('model') != model or
            data.get('core') not in ('gbb', 'sameboy') or
            type(data.get('clock_8mhz')) is not int or not 0 < data['clock_8mhz'] < CLOCK_LIMIT or
            type(data.get('state_hash')) is not int or not 0 <= data['state_hash'] < 2**64 or
            not isinstance(data.get('values'), list) or len(data['values']) != 1024 or
            not all(byte(v) for v in data['values']) or
            not isinstance(data.get('registers'), list) or len(data['registers']) != 6 or
            not all(byte(v) for v in data['registers'])):
        raise ValueError('incomplete or invalid CPU observation')
    events = [json.loads(line) for line in result.stderr.splitlines() if line.startswith('{')]
    if len(events) > MAX_EVENTS or (plain and events):
        raise ValueError('unbounded trace or unexpected plain-take events')
    for event in events:
        if (type(event.get('clock_8mhz')) is not int or not 0 <= event['clock_8mhz'] <= data['clock_8mhz'] or
                event.get('event') not in ('lcd_on_accept', 'stop_entry', 'stop_step_end',
                                          'settling_end', 'resume_step_begin', 'resume_instruction_end', 'cpu_read',
                                          'stat_window_start', 'if_step_begin', 'if_step_end',
                                          'vector_step_begin', 'cpu_write')):
            raise ValueError('invalid trace event')
    return data, events, result.stderr


def compare(adapter, rom, boot, model, output, core, stat_window=False):
    takes = []
    for label, plain in (('observed', False), ('repeat', False), ('plain', True)):
        data, events, stderr = capture(adapter, rom, boot, model, plain, stat_window)
        if data['core'] != core:
            raise ValueError('wrong adapter identity')
        (output / f'{core}-{label}.json').write_text(json.dumps(data, indent=2) + '\n')
        (output / f'{core}-{label}.jsonl').write_text(stderr)
        takes.append((data, events))
    if takes[0] != takes[1] or takes[0][0] != takes[2][0]:
        raise ValueError(f'{core}: repetition or observer changed CPU/state evidence')
    return dict(observation_neutral=True, result=takes[0][0], events=takes[0][1])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--gbb', type=Path, required=True)
    p.add_argument('--sameboy', type=Path, required=True)
    p.add_argument('--rom', type=Path, required=True)
    p.add_argument('--model', choices=('cgb-c', 'cgb-e'), required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--stat-window', action='store_true', help='IF/STAT writes and step intervals after first PC=1000')
    a = p.parse_args()
    try:
        adapters = dict(gbb=a.gbb.resolve(strict=True), sameboy=a.sameboy.resolve(strict=True))
        a.rom = a.rom.resolve(strict=True)
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        hashes = {str(path): digest(path) for path in (*adapters.values(), a.rom)}
        a.output.mkdir(parents=True, exist_ok=False)
        boot = a.output / 'owned.bin'; boot.write_bytes(anchor.owned_boot())
        captures = {core: compare(adapter, a.rom, boot, a.model, a.output, core, a.stat_window)
                    for core, adapter in adapters.items()}
        if any(digest(Path(path)) != value for path, value in hashes.items()):
            raise ValueError('input or adapter changed during research')
        report = dict(schema='gbb-cgb-phase-research-v1', qualification=False,
                      baseline_modified=False, model=a.model, input_sha256=hashes,
                      boot_sha256=digest(boot), captures=captures,
                      reference_ppu_coordinates='raw_deferred_internal; not comparable physical dots',
                      cpu_observations_equal=(captures['gbb']['result']['values'] ==
                                              captures['sameboy']['result']['values']))
        (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print('Research complete; observer/state checks pass. Hardware qualification: false.')
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        p.exit(2, f'phase research failed: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
