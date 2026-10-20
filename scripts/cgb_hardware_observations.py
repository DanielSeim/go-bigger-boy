# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate user-transcribed physical evidence without deriving it from a core."""
import hashlib
import json
from pathlib import Path


def load(path):
    data = json.loads(Path(path).read_text())
    if data.get('schema') != 'gbb-physical-cgb-halt-tima-v2-observations-v1':
        raise ValueError('unknown physical-observation schema')
    records = data.get('records')
    if not isinstance(records, list) or len(records) != 12:
        raise ValueError('exactly twelve physical records required')
    expected = {f'{speed}-{kind}-p{phase}.gbc'
                for speed in ('normal', 'double') for kind in ('operand', 'stack')
                for phase in (1, 2, 3)}
    if {r['filename'] for r in records} != expected:
        raise ValueError('missing or duplicate physical variant')
    if data['provenance']['hardware_revision'] != 'unknown':
        raise ValueError('original physical unit has not been revision-qualified')
    for r in records:
        if r['filename'] != f'{r["speed"]}-{r["category"]}-p{r["phase"]}.gbc':
            raise ValueError('inconsistent variant identity')
        if len(r['sha256']) != 64 or any(c not in '0123456789abcdef' for c in r['sha256']):
            raise ValueError('invalid measured-ROM hash')
        if r['measurement_completed'] is not True or r['completion_label'] != 'MEASUREMENT DONE':
            raise ValueError('incomplete physical measurement')
        if r['hardware_revision'] != 'unknown' or r['key1'] != (0x7e if r['speed'] == 'normal' else 0xfe):
            raise ValueError('revision or observed speed is inconsistent')
        if r['category'] == 'operand':
            if r['value'] not in (0xa6, 0xff) or r['inferred_read_address'] != (0xfff0 if r['value'] == 0xa6 else 0xff55):
                raise ValueError('value/address inference is inconsistent')
            if any(type(r[k]) is not int or not 0 <= r[k] <= 255 for k in ('value', 'interrupt_flags', 'tima')):
                raise ValueError('invalid physical byte')
            if any(r[k] is not None for k in ('return_pc', 'stack_high', 'stack_low', 'stack_label')):
                raise ValueError('operand record invents unobserved stack data')
        else:
            if (any(type(r[k]) is not int or not 0 <= r[k] <= 255 for k in ('stack_high', 'stack_low')) or
                    type(r['return_pc']) is not int or not 0 <= r['return_pc'] <= 65535):
                raise ValueError('invalid physical stack bytes')
            if r['return_pc'] != r['stack_high'] * 256 + r['stack_low'] or r['stack_label'] != 'CAPTURED FIRST IRQ':
                raise ValueError('return PC disagrees with observed stack bytes')
            if any(r[k] is not None for k in ('value', 'inferred_read_address', 'interrupt_flags', 'tima')):
                raise ValueError('stack record invents unobserved operand data')
    return data


def verify_rom(record, image):
    if len(image) != 32768 or hashlib.sha256(image).hexdigest() != record['sha256']:
        raise ValueError('binary differs from the hardware-tested V2 ROM')


def agrees(record, observation):
    raw = observation['raw']
    if record['category'] == 'operand':
        return raw == [record['value'], record['interrupt_flags'], record['tima']]
    return raw[:2] == [record['stack_low'], record['stack_high']]
