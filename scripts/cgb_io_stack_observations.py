# SPDX-License-Identifier: GPL-3.0-or-later
"""Immutable external photo transcription; software traces are separate evidence."""
import hashlib
import json
from pathlib import Path

import cgb_io_stack_hardware as suite
import cgb_io_stack_result as display

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'tests/fixtures/hardware/cgb-io-stack-v1-unknown-revision.json'
DIGEST = '53a1de2ab5389f715f2e93127bd5a070aa6354f8845b5d1d9c71ceab1541e27b'


def load(path=EVIDENCE):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError('physical transcription changed; preserve original and document correction separately')
    data = json.loads(raw)
    if (data['provenance']['hardware_revision'] != 'unknown' or
            data['provenance']['original_photographs_available_here'] is not False or
            data['provenance']['repeated_cold_launches_established'] is not False or
            data['post_interpretation']['ordered_addresses'] != [0x9000, 0x90a0, 0x90b0] or
            len(data['records']) != 20):
        raise ValueError('inconsistent provenance or incomplete evidence')
    photos = set()
    for record, case in zip(data['records'], suite.cases()):
        if (record['display_id'] != case['id'] or record['scenario'] != case['name'] or
                record['speed'] != ('double' if case['fast'] else 'normal') or
                record['key1'] != (0xfe if case['fast'] else 0x7e) or
                record['measurement_done'] is not True or record['reported_photographed_runs'] != 1):
            raise ValueError('test identification/speed/completion mismatch')
        intended = record['intended_rom']
        if (intended['filename'] != case['name'] + '.gbc' or
                intended['executed_binary_identity_independently_verified'] is not False):
            raise ValueError('incorrect binary association claim')
        verify_rom(record, suite.image(case))
        photo = record['photograph']
        if (photo['filename'] in photos or photo['sha256'] is not None or
                photo['independently_inspected'] is not False or photo['original_archived_here'] is not False):
            raise ValueError('incorrect photograph provenance')
        photos.add(photo['filename'])
        values = list(record['primary'].values()) + [record['key1']]
        if record['post_raw_sequence'] is not None:
            if len(record['post_raw_sequence']) != 3:
                raise ValueError('incorrect raw POST count')
            values += record['post_raw_sequence']
        if any(type(value) is not int or not 0 <= value <= 255 for value in values):
            raise ValueError('invalid observed byte')
    if [r['display_id'] for r in data['records'] if r['post_raw_sequence'] is not None] != ['04-N', '14-D']:
        raise ValueError('invented or missing secondary observations')
    if tuple(display.RECOVERY_FIELDS) != ('vram9000', 'vram90a0', 'vram90b0'):
        raise ValueError('POST interpretation changed')
    return data


def verify_rom(record, image):
    if hashlib.sha256(image).hexdigest() != record['intended_rom']['sha256']:
        raise ValueError('ROM differs from intended physical suite association')


def agreement(record, observation):
    primary = [record['primary'][k] for k in ('ff55', 'cpu_read_vram_9000', 'lcdc')]
    return dict(primary=observation['raw'][:3] == primary,
                key1=observation['raw'][3] == record['key1'],
                post=(None if record['post_raw_sequence'] is None else
                      observation['post_recovery'] == record['post_raw_sequence']))


def compare_report(report, path):
    data = load()
    software = json.loads(report.read_text())
    expected = {(r['scenario'], model) for r in data['records'] for model in ('cgb-c', 'cgb-e')}
    indexed = {(r['case'], r['model']): r for r in software['records']}
    if len(software['records']) != 40 or set(indexed) != expected:
        raise ValueError('incomplete/duplicate software observations')
    rows = []
    for record in data['records']:
        for model in ('cgb-c', 'cgb-e'):
            observed = indexed[record['scenario'], model]
            if observed['rom_sha256'] != record['intended_rom']['sha256']:
                raise ValueError('software report used another ROM')
            qualified = ('structural_validation', 'screen_pixels_verified', 'repeat_identical',
                         'captured_evidence_unchanged', 'measurement_only_equal',
                         'primary_only_equal', 'handoff', 'entry', 'measurement', 'presentation')
            if (observed['core'] not in ('gbb', 'sameboy') or observed['initial_pc'] != 0 or
                    any(observed.get(key) is not True for key in qualified) or
                    len(observed['raw']) != 14 or len(observed['post_recovery']) != 3 or
                    observed['raw_after'] != observed['raw']):
                raise ValueError('software observation lacks qualified boot, capture or rendering guards')
            rows.append(dict(display_id=record['display_id'], scenario=record['scenario'],
                             model=model, core=observed['core'], photo=record['photograph']['filename'],
                             intended_rom_sha256=observed['rom_sha256'],
                             physical_primary=record['primary'], software_primary=observed['raw'][:3],
                             physical_post_raw=record['post_raw_sequence'], software_post_raw=observed['post_recovery'],
                             agreement=agreement(record, observed)))
    result = dict(schema='gbb-io-stack-physical-comparison-v1', evidence_sha256=DIGEST,
                  software_report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
                  physical_revision='unknown', photographs_independently_inspected=False,
                  executed_binary_identity_independently_verified=False, rows=rows)
    path.write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    options = parser.parse_args()
    result = compare_report(options.report, options.output)
    for model in ('cgb-c', 'cgb-e'):
        rows = [r for r in result['rows'] if r['model'] == model]
        print(f'{model}: {sum(r["agreement"]["primary"] for r in rows)}/20 primary triplets agree with external transcription')
