#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold-boot, repeat, observation-immutability and complete-screen checks.

Reported numeric outcomes are emulator measurements, NEVER physical oracles.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import cgb_hardware_boot_check as screen_check
import cgb_io_stack_hardware as suite
import cgb_io_stack_result as display
import gb_hardware_rom as header


def run(adapter, rom, case, model, output, core='gbb', boot=None, measurement_only=False):
    ppm = output.with_suffix('.ppm')
    if core == 'gbb':
        command = [str(adapter), str(rom), model, str(display.MARKER), str(ppm)]
        if boot:
            command.append(str(boot))
    else:
        if boot is None:
            raise ValueError('SameBoy needs a full private boot image')
        command = [str(adapter), str(rom), str(boot), model, str(display.MARKER), str(ppm)]
    environment = dict(os.environ, GBB_IO_STACK_MEASUREMENT_ONLY='1' if measurement_only else '0')
    completed = subprocess.run(command, capture_output=True, text=True, timeout=60, env=environment)
    output.with_suffix('.stderr').write_text(completed.stderr)
    result = json.loads(completed.stdout)
    output.with_suffix('.json').write_text(json.dumps(result, indent=2) + '\n')
    if completed.returncode or result['initial_pc'] != 0 or not all(result[k] for k in ('handoff', 'entry', 'measurement')):
        raise ValueError(f'incomplete cold boot or measurement: {output}')
    if result['model'] != model or result['core'] != core or result['measurement_only'] != measurement_only:
        raise ValueError('observer identity/protocol mismatch')
    if result['raw'] != result['raw_after'] or len(result['raw']) != len(display.FIELDS):
        raise ValueError('presentation overwrote captured observations')
    if not measurement_only:
        if not result['presentation'] or result['frames'] < 2:
            raise ValueError('measurement completed but display incomplete')
        if result['rows'] != display.rows(case, result['raw'], result['post_recovery']):
            raise ValueError('display text differs from stored evidence')
        screen_check.verify_screen(ppm, result['rows'])
    return result


def qualify(adapter, rom, case, model, output, core='gbb', boot=None):
    result = run(adapter, rom, case, model, output, core, boot)
    repeated = run(adapter, rom, case, model, output.with_name(output.name + '-repeat'), core, boot)
    if result != repeated or output.with_suffix('.ppm').read_bytes() != output.with_name(output.name + '-repeat').with_suffix('.ppm').read_bytes():
        raise ValueError('cold boot/result display was not deterministic')
    measured = run(adapter, rom, case, model, output.with_name(output.name + '-measurement-only'), core, boot, True)
    if any(result[key] != measured[key] for key in ('raw', 'measurement_clock')):
        raise ValueError('presentation/observation guard changed measurement')
    # Separate diagnostic image, NEVER a physical suite ROM: bypass only the
    # extension after the original three reads/stores, preserving their bytes.
    early = bytearray(rom.read_bytes())
    old = suite.PRIMARY + bytes.fromhex('c3 00 22')
    new = suite.PRIMARY + bytes.fromhex('c3 00 28')
    if early.count(old) != 2:
        raise ValueError('primary-capture guard layout changed')
    early = header.checksums(early.replace(old, new))
    early_rom = output.with_name(output.name + '-primary-only.gbc')
    early_rom.write_bytes(early)
    primary = run(adapter, early_rom, case, model, output.with_name(output.name + '-primary-only'), core, boot, True)
    if primary['raw'][:3] != result['raw'][:3]:
        raise ValueError('post-measurement extension changed primary evidence')
    return dict(case=case['name'], rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
                firmware_sha256=hashlib.sha256(boot.read_bytes()).hexdigest() if boot else None,
                structural_validation=True, screen_pixels_verified=True, repeat_identical=True,
                captured_evidence_unchanged=True, measurement_only_equal=True,
                primary_only_equal=True, primary_only_rom_sha256=hashlib.sha256(early).hexdigest(),
                observations=dict(zip(display.FIELDS, result['raw'])), **result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--adapter', type=Path, required=True)
    p.add_argument('--suite', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--core', choices=('gbb', 'sameboy'), default='gbb')
    p.add_argument('--boot-c', type=Path)
    p.add_argument('--boot-e', type=Path)
    a = p.parse_args()
    if bool(a.boot_c) != bool(a.boot_e) or (a.core == 'sameboy' and not a.boot_c):
        p.error('provide both private boot images for full boot validation')
    try:
        suite.validate_suite(a.suite)
        a.output.mkdir(parents=True, exist_ok=False)
        adapter_hash = hashlib.sha256(a.adapter.read_bytes()).hexdigest()
        records = []
        for case in suite.cases():
            for model, boot in (('cgb-c', a.boot_c), ('cgb-e', a.boot_e)):
                record = qualify(a.adapter.resolve(), a.suite.resolve() / (case['name'] + '.gbc'), case,
                                 model, a.output / (case['name'] + '-' + model), a.core,
                                 boot.resolve() if boot else None)
                records.append(record)
                (a.output / 'report.json').write_text(json.dumps(dict(
                    schema='gbb-cgb-io-stack-emulator-results-v1', physical_hardware_tested=False,
                    adapter_sha256=adapter_hash, records=records), indent=2) + '\n')
        if hashlib.sha256(a.adapter.read_bytes()).hexdigest() != adapter_hash:
            raise ValueError('observer executable changed during validation')
        suite.validate_suite(a.suite)
        print(f'{len(records)}/40 {a.core} boot, measurement, repeat, guard, text and pixel checks passed')
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        p.exit(2, f'IO-stack boot validation failed: {error}\n')


if __name__ == '__main__':
    main()
