#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Combine separately qualified emulator outcomes; never create a hardware oracle."""
import argparse
import hashlib
import json
from pathlib import Path

import cgb_io_stack_hardware as suite
import cgb_io_stack_result as display


def combine(directory, gbb_report, sameboy_report):
    manifest = suite.validate_suite(directory)
    expected = {(c['name'], m) for c in suite.cases() for m in ('cgb-c', 'cgb-e')}
    reports = {}
    for core, path in (('gbb', gbb_report), ('sameboy', sameboy_report)):
        data = json.loads(path.read_text())
        rows = data['records']
        keyed = {(r['case'], r['model']): r for r in rows}
        if len(rows) != 40 or set(keyed) != expected:
            raise ValueError('incomplete or duplicate emulator records')
        for row in rows:
            if (row['core'] != core or row['initial_pc'] != 0 or row['measurement_only'] or
                    row['boot'] != ('private-full-overlay' if core == 'gbb' else 'private-full')):
                raise ValueError('comparison requires full cold boot')
            for check in ('handoff', 'entry', 'measurement', 'presentation', 'structural_validation',
                          'screen_pixels_verified', 'repeat_identical', 'captured_evidence_unchanged',
                          'measurement_only_equal', 'primary_only_equal'):
                if row[check] is not True:
                    raise ValueError('unqualified emulator outcome')
            if row['observations'] != dict(zip(display.FIELDS, row['raw'])):
                raise ValueError('inconsistent observations')
        reports[core] = keyed
    rows = []
    for rom in manifest['roms']:
        for model in ('cgb-c', 'cgb-e'):
            a, b = (reports[k][rom['name'], model] for k in ('gbb', 'sameboy'))
            if a['rom_sha256'] != rom['sha256'] or b['rom_sha256'] != rom['sha256']:
                raise ValueError('different ROM binaries')
            if not a['firmware_sha256'] or a['firmware_sha256'] != b['firmware_sha256']:
                raise ValueError('different full boot firmware')
            for observed in (a, b):
                values = observed['observations']
                if (bool(values['key1'] & 0x80) != rom['fast'] or values['ie'] != 4 or
                        values['tma'] != 0 or values['tac'] & 7 != 5):
                    raise ValueError('incorrect speed/timer/interrupt setup')
            rows.append(dict(case=rom['name'], id=rom['id'], model=model, rom_sha256=rom['sha256'],
                             firmware_sha256=a['firmware_sha256'],
                             gbb=a['observations'], sameboy=b['observations'],
                             post_recovery=dict(gbb=dict(zip(display.RECOVERY_FIELDS, a['post_recovery'])),
                                                sameboy=dict(zip(display.RECOVERY_FIELDS, b['post_recovery']))),
                             equal_primary=a['raw'][:3] == b['raw'][:3],
                             equal_all_observations=a['raw'] == b['raw'] and a['post_recovery'] == b['post_recovery'],
                             physical_observation=None))
    result = dict(schema='gbb-cgb-io-stack-comparison-v1', physical_hardware_tested=False,
                  physical_cpu_revision='unknown', hardware_expectations=None,
                  reports={k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in
                           (('gbb', gbb_report), ('sameboy', sameboy_report))}, rows=rows)
    (directory / 'emulator-comparison.json').write_text(json.dumps(result, indent=2) + '\n')
    text = ['# Software outcomes only — hardware results pending', '',
            'Triples are hexadecimal FF55 / CPU read VRAM[9000] / LCDC.',
            'Both models use identical ROMs and matching private full boot images across cores.',
            'No physical expected result is assigned. All auxiliary reads are sequential.', '',
            'POST = 9000/90A0/90B0 after recovery cancellation/LCD-off, before graphics clear;',
            'it is not the original interrupt-edge memory state.', '',
            '| ROM | Model | GBB | SameBoy | GBB POST | SameBoy POST | Primary agreement |',
            '| --- | --- | --- | --- | --- | --- | --- |']
    for row in rows:
        def triple(core):
            return ' / '.join(f'{row[core][k]:02X}' for k in display.FIELDS[:3])
        def post(core):
            return ' / '.join(f'{row["post_recovery"][core][k]:02X}' for k in display.RECOVERY_FIELDS)
        text.append(f'| {row["case"]} | {row["model"]} | {triple("gbb")} | {triple("sameboy")} | '
                    f'{post("gbb")} | {post("sameboy")} | {row["equal_primary"]} |')
    (directory / 'emulator-comparison.md').write_text('\n'.join(text) + '\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--suite', type=Path, required=True)
    p.add_argument('--gbb-report', type=Path, required=True)
    p.add_argument('--sameboy-report', type=Path, required=True)
    a = p.parse_args()
    try:
        report = combine(a.suite, a.gbb_report, a.sameboy_report)
        print(f'{sum(row["equal_primary"] for row in report["rows"])}/40 primary triples agree; physical outcomes unknown')
    except (OSError, ValueError, KeyError) as error:
        p.exit(2, f'comparison failed closed: {error}\n')


if __name__ == '__main__':
    main()
