#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only comparison of physical transcriptions and exact-V2 boot reports.

Never writes the physical fixture, regenerates ROMs, or supplies expected
values from a reference emulator. C/E labels always name emulated profiles.
"""
import argparse
import hashlib
import json
from pathlib import Path

import cgb_hardware_observations as hardware
import cgb_tima_halt_boundary_probe as probe


def report(path, core, records):
    data = json.loads(path.read_text())['records']
    if len(data) != 24:
        raise ValueError('full twelve-ROM/two-model boot report required')
    result = {}
    for row in data:
        key = (row['variant'] + '.gbc', row['model'])
        if key in result or key[0] not in records or key[1] not in ('cgb-c', 'cgb-e'):
            raise ValueError('duplicate, unknown or missing boot-report identity')
        if row['core'] != core or row['rom_sha256'] != records[key[0]]['sha256']:
            raise ValueError('wrong core or hardware-ROM identity')
        if row['initial_pc'] != 0 or not all(row[k] for k in ('handoff', 'entry', 'measurement', 'presentation', 'full_screen_verified')):
            raise ValueError('incomplete normal-boot/measurement/screen report')
        result[key] = row
    return result


def compare(evidence, suite, before, after, reference):
    data = hardware.load(evidence)
    probe.validate_suite(suite)
    records = {r['filename']: r for r in data['records']}
    for r in records.values():
        hardware.verify_rom(r, (suite / r['filename']).read_bytes())
    reports = dict(gbb_before=report(before, 'gbb', records),
                   gbb_after=report(after, 'gbb', records),
                   sameboy=report(reference, 'sameboy', records))
    rows = []
    for r in records.values():
        code = probe.measurement(r['speed'] == 'double', r['category'] == 'stack', r['phase'], 4, False, False)
        halt_pc = 0x150 + code.index(bytes.fromhex('76 f0 55'))
        configurations = {}
        for model in ('cgb-c', 'cgb-e'):
            cores = {}
            for name, readings in reports.items():
                observation = readings[(r['filename'], model)]
                cores[name] = dict(raw=observation['raw'], agrees=hardware.agrees(r, observation),
                                   boot=observation['boot'], measurement_clock=observation['measurement_clock'])
            configurations[model] = cores
        rows.append(dict(physical=r, rom_halt_pc=halt_pc,
                         physical_return_pc_minus_halt=(r['return_pc'] - halt_pc if r['category'] == 'stack' else None),
                         emulator_profiles=configurations,
                         first_known_divergence=('P2 HALT recognition at emulated +152 normal / +76 double; physical bus timing was not measured'
                                                 if r['phase'] == 2 else 'none in these recorded observations'),
                         confidence='Exact binary identity and reproducible emulator outputs; physical transcription from one unidentified unit; original photographs not independently reviewed'))
    return dict(schema='gbb-physical-halt-comparison-v1',
                evidence_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest(),
                hardware_revision='unknown', physical_source=data['provenance'],
                report_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (before, after, reference)},
                rows=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence', type=Path, default=Path(__file__).resolve().parents[1] /
                   'tests/fixtures/hardware/cgb-halt-tima-v2-unknown-revision.json')
    for name in ('suite', 'gbb-before', 'gbb-after', 'sameboy', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    result = compare(a.evidence, a.suite, a.gbb_before, a.gbb_after, a.sameboy)
    with a.output.open('x') as f:
        f.write(json.dumps(result, indent=2) + '\n')
    for core in ('gbb_before', 'gbb_after', 'sameboy'):
        matches = sum(r['emulator_profiles'][model][core]['agrees'] for r in result['rows'] for model in ('cgb-c', 'cgb-e'))
        print(f'{core}: {matches}/24 match the physical transcription (unknown physical revision)')


if __name__ == '__main__':
    main()
