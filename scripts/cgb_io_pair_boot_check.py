#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full boot/display qualification of V2 witnesses, never physical predictions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import cgb_io_pair_hardware as suite
import cgb_hardware_boot_check as pixels
import gb_hardware_rom as header


def run(adapter, rom, case, model, output, core='gbb', boot=None, measurement_only=False):
    if not boot:
        raise ValueError('authentic full boot requires an explicit private image')
    ppm = output.with_suffix('.ppm')
    command = ([str(adapter), str(rom), model, str(suite.MARKER), str(ppm), str(boot)]
               if core == 'gbb' else
               [str(adapter), str(rom), str(boot), model, str(suite.MARKER), str(ppm)])
    environment = dict(os.environ, GBB_IO_STACK_MEASUREMENT_ONLY='1' if measurement_only else '0')
    p = subprocess.run(command, capture_output=True, text=True, timeout=60, env=environment)
    output.with_suffix('.stderr').write_text(p.stderr)
    result = json.loads(p.stdout)
    output.with_suffix('.json').write_text(json.dumps(result, indent=2) + '\n')
    if p.returncode or result['initial_pc'] != 0 or not all(result[k] for k in ('handoff', 'entry', 'measurement')):
        raise ValueError(f'incomplete full boot/measurement: {output}')
    if result['core'] != core or result['model'] != model or result['measurement_only'] != measurement_only:
        raise ValueError('observer identity or mode mismatch')
    if result['raw'] != result['raw_after'] or len(result['raw']) != 14:
        raise ValueError('stored observations were changed by presentation')
    if not measurement_only:
        if result['raw'][12:] != [case['expected_capture_path'], 0xa5]:
            raise ValueError('measurement did not complete through its intended capture path')
        if not result['presentation'] or result['frames'] < 2:
            raise ValueError('result screen did not complete')
        rows = suite.rows(case, result['raw'], result['post_recovery'])
        if result['rows'] != rows:
            raise ValueError('display text differs from stored evidence')
        pixels.verify_screen(ppm, rows)
    return result


def qualify(adapter, rom, case, model, output, core, boot):
    result = run(adapter, rom, case, model, output, core, boot)
    repeat_path = output.with_name(output.name + '-repeat')
    repeated = run(adapter, rom, case, model, repeat_path, core, boot)
    if result != repeated or output.with_suffix('.ppm').read_bytes() != repeat_path.with_suffix('.ppm').read_bytes():
        raise ValueError('repeated cold boot/display is not deterministic')
    measured = run(adapter, rom, case, model, output.with_name(output.name + '-measurement-only'), core, boot, True)
    if any(result[k] != measured[k] for k in ('raw', 'measurement_clock')):
        raise ValueError('host observation or rendering changed the measurement')
    # Diagnostic-only derivative, never included in the physical artifact set.
    # Bypass all extensions AFTER the original three readings/stores.
    guarded = rom.read_bytes()
    for address in (suite.IRQ_TAIL, suite.MAIN_TAIL):
        old = suite.v1.PRIMARY + bytes((0xc3, address & 255, address >> 8))
        new = suite.v1.PRIMARY + bytes.fromhex('c3 00 28')
        if guarded.count(old) != 1:
            raise ValueError('primary-only diagnostic layout changed')
        guarded = guarded.replace(old, new)
    guarded = header.checksums(guarded)
    diagnostic = output.with_name(output.name + '-primary-only.gbc')
    diagnostic.write_bytes(guarded)
    primary = run(adapter, diagnostic, case, model, output.with_name(output.name + '-primary-only'), core, boot, True)
    if primary['raw'][:3] != result['raw'][:3]:
        raise ValueError('post-primary diagnostics changed immediate observations')
    return dict(case=case['name'], id=case['id'], rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
                firmware_sha256=hashlib.sha256(boot.read_bytes()).hexdigest(), structural_validation=True,
                screen_pixels_verified=True, repeat_identical=True, captured_evidence_unchanged=True,
                measurement_only_equal=True, primary_only_equal=True,
                primary_only_rom_sha256=hashlib.sha256(guarded).hexdigest(), **result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--adapter', type=Path, required=True)
    p.add_argument('--suite', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--core', choices=('gbb', 'sameboy'), default='gbb')
    p.add_argument('--boot-c', type=Path, required=True)
    p.add_argument('--boot-e', type=Path, required=True)
    a = p.parse_args()
    try:
        suite.validate_suite(a.suite)
        a.output.mkdir(parents=True, exist_ok=False)
        records = []
        for case in suite.cases():
            rom = (a.suite / (case['name'] + '.gbc')).resolve()
            for model, boot in (('cgb-c', a.boot_c), ('cgb-e', a.boot_e)):
                records.append(qualify(a.adapter.resolve(), rom, case, model,
                                       a.output / (case['name'] + '-' + model), a.core, boot.resolve()))
                (a.output / 'report.json').write_text(json.dumps(dict(schema='gbb-cgb-io-pair-software-v2',
                    physical_hardware_tested=False, adapter_sha256=hashlib.sha256(a.adapter.read_bytes()).hexdigest(),
                    records=records), indent=2) + '\n')
        print(f'{len(records)}/{len(records)} {a.core} full boots, repeats, guards and complete result screens qualified; hardware unknown')
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        p.exit(2, f'IO-pair software qualification failed: {error}\n')


if __name__ == '__main__':
    main()
