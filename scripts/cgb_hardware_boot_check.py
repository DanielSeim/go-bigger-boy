#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify cold-boot stages, photographed values and all displayed pixels.

Each observer starts at PC0. Private firmware paths are inputs only. Reports
contain firmware hashes, never firmware bytes. No numeric result is an oracle.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import cgb_hardware_result as display
import cgb_tima_halt_boundary_probe as probe
import gb_hardware_rom as header


def expected_rows(result, options):
    rows = [list(s.ljust(20)) for s in display.layout(options['fast'], options['stack'], options['padding'])]

    def put(y, x, value):
        rows[y][x:x + len(value)] = value

    raw = result['raw']
    if options['stack']:
        put(6, 11, f'{raw[1]:02X}{raw[0]:02X}')
        put(8, 7, f'{raw[1]:02X}')
        put(8, 10, f'{raw[0]:02X}')
    else:
        put(6, 7, f'{raw[0]:02X}')
        put(7, 4, f'{raw[1]:02X}')
        put(7, 13, f'{raw[2]:02X}')
        put(12, 10, 'FF')  # Hardware suite has never armed DMA.
        address = 'FFF0' if raw[0] == 0xa6 else 'FF55' if raw[0] == 255 else 'UNKNOWN'
        put(10, 0, address.ljust(7))
    put(14, 6, 'FE' if options['fast'] else '7E')
    return [''.join(row) for row in rows]


def verify_screen(ppm, rows):
    data = ppm.read_bytes()
    prefix = b'P6\n160 144\n255\n'
    if not data.startswith(prefix) or len(data) != len(prefix) + 160 * 144 * 3:
        raise ValueError('missing or malformed framebuffer')
    font, _ = display.assets(False, False, 1)
    pixels = bytearray()
    for y in range(144):
        for x in range(160):
            char = rows[y // 8][x // 8]
            bits = font[(ord(char) - 32) * 16 + (y % 8) * 2]
            pixels += bytes((0, 0, 0) if bits & (128 >> (x % 8)) else (255, 255, 255))
    if data[len(prefix):] != pixels:
        raise ValueError('displayed pixels do not match complete expected text screen')


def run(adapter, rom, options, model, output, core='gbb', boot=None):
    marker = 0x150 + len(probe.measurement(options['fast'], options['ime'], options['padding'], 4, False, False)) - 1
    ppm = output.with_suffix('.ppm')
    command = [str(adapter), str(rom), model, str(marker), str(ppm)]
    if core == 'sameboy':
        if not boot:
            raise ValueError('SameBoy requires an explicit boot image')
        command = [str(adapter), str(rom), str(boot), model, str(marker), str(ppm)]
    elif boot:
        command.append(str(boot))
    completed = subprocess.run(command, capture_output=True, text=True, timeout=60)
    output.with_suffix('.stderr').write_text(completed.stderr)
    result = json.loads(completed.stdout)
    output.with_suffix('.json').write_text(json.dumps(result, indent=2) + '\n')
    if completed.returncode or result['initial_pc'] != 0 or not all(result[k] for k in ('handoff', 'entry', 'measurement', 'presentation')) or result['frames'] < 2:
        raise ValueError(f'incomplete boot/measurement/presentation: {output}')
    if result['rows'] != expected_rows(result, options):
        raise ValueError('displayed text does not reflect stored measurement')
    verify_screen(ppm, result['rows'])
    if result['model'] != model or result['core'] != core:
        raise ValueError('observer identity mismatch')
    return dict(variant=rom.stem, rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
                firmware_sha256=hashlib.sha256(boot.read_bytes()).hexdigest() if boot else None,
                structural_validation=True, full_screen_verified=True, **result)


def negative_controls(adapter, suite, output, core, boots):
    records = []
    valid = (suite / 'normal-operand-p2.gbc').read_bytes()
    for problem in ('logo', 'header-checksum'):
        image = bytearray(valid)
        if problem == 'logo':
            image[0x104:0x134] = bytes(48)
            image = header.checksums(image)
        else:
            image[0x14d] ^= 1
        rom = output / (problem + '.gbc')
        rom.write_bytes(image)
        for model, boot in boots:
            dest = output / (problem + '-' + model)
            if core == 'gbb':
                command = [str(adapter), str(rom), model, '0x18c', str(dest.with_suffix('.ppm')), str(boot)]
            else:
                command = [str(adapter), str(rom), str(boot), model, '0x18c', str(dest.with_suffix('.ppm'))]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=60)
            result = json.loads(completed.stdout)
            dest.with_suffix('.json').write_text(json.dumps(result, indent=2) + '\n')
            dest.with_suffix('.stderr').write_text(completed.stderr)
            stages = ('handoff', 'entry', 'measurement', 'presentation')
            if completed.returncode != 3 or any(result[k] for k in stages):
                raise ValueError('invalid header was not rejected before cartridge execution')
            records.append(dict(problem=problem, rejected=True, **result))
    return records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--adapter', type=Path, required=True)
    p.add_argument('--suite', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--core', choices=('gbb', 'sameboy'), default='gbb')
    p.add_argument('--boot-c', type=Path)
    p.add_argument('--boot-e', type=Path)
    p.add_argument('--negative-controls', action='store_true', help='require private full boots; also verify logo/header rejection')
    a = p.parse_args()
    if bool(a.boot_c) != bool(a.boot_e) or ((a.core == 'sameboy' or a.negative_controls) and not a.boot_c):
        p.error('provide both --boot-c and --boot-e for full-boot checks')
    probe.validate_suite(a.suite)
    a.output.mkdir(parents=True, exist_ok=False)
    records = []
    boots = (('cgb-c', a.boot_c), ('cgb-e', a.boot_e))
    for name, options in probe.variants():
        for model, boot in boots:
            record = run(a.adapter.resolve(), a.suite.resolve() / (name + '.gbc'), options, model,
                         a.output / (name + '-' + model), a.core, boot)
            records.append(record)
            # Preserve each completed stage even if a later case fails closed.
            (a.output / 'report.json').write_text(json.dumps(dict(physical_hardware_tested=False, records=records), indent=2) + '\n')
    print(f'{len(records)}/24 cold boot, measurement, text and pixel checks passed ({a.core})')
    if a.negative_controls:
        negatives = a.output / 'negative-controls'
        negatives.mkdir()
        result = negative_controls(a.adapter.resolve(), a.suite.resolve(), negatives, a.core, boots)
        (negatives / 'report.json').write_text(json.dumps(result, indent=2) + '\n')
        print(f'{len(result)}/4 invalid-header cold boots rejected ({a.core})')


if __name__ == '__main__':
    main()
