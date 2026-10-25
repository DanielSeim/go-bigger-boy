#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate bootable physical IO-stack witnesses, with NO hardware expectations."""
import argparse
import hashlib
import json
from pathlib import Path

import cgb_hardware_result as font
import cgb_hdma_eligibility_probe as research
import cgb_io_stack_result as display
import gb_hardware_rom as header

ROOT = Path(__file__).resolve().parents[1]
STARTUP, CAPTURE = 0x2600, 0x2200
PRIMARY = bytes.fromhex('f0 55 22 fa 00 90 22 f0 40 22')


def scenarios():
    for fast in (False, True):
        speed = 'double' if fast else 'normal'
        for family in ('wram', 'ff55', 'lcdc'):
            for active in (True, False):
                yield dict(name=f'{speed}-{family}-irq-{"active" if active else "inactive"}',
                           fast=fast, family=family, active=active, irq=True, lcd=True, software=False)
        yield dict(name=f'{speed}-wram-noirq-active', fast=fast, family='wram', active=True,
                   irq=False, lcd=True, software=False)
        yield dict(name=f'{speed}-ff55-irq-lcdoff', fast=fast, family='ff55', active=True,
                   irq=True, lcd=False, software=False)
        for family in ('ff55', 'lcdc'):
            yield dict(name=f'{speed}-{family}-software', fast=fast, family=family, active=True,
                       irq=False, lcd=True, software=True)


def describe(options, index):
    target = dict(wram=0xdffd, ff55=0xff55, lcdc=0xff40)[options['family']]
    sp = 0xdffe if options['software'] else target + 1
    # Keep the original main-program addresses, including the successor of HALT.
    original = research.program(research.stack_write(options['fast'], options['family'] == 'lcdc'))
    halt = 0x150 + original.index(bytes.fromhex('3e 05 e0 07 76')) + 4
    return dict(**options, id=f'{index:02d}-{"D" if options["fast"] else "N"}', target=target,
                sp=sp, return_pc=halt + 1,
                screen_category=f'{options["family"].upper()} ' +
                ('SOFTWARE' if options['software'] else 'IRQ' if options['irq'] else 'NO IRQ') +
                (' OFF' if not options['lcd'] else ''),
                hardware_requirements='Native CGB, normal-speed cold boot; CPU revision may remain unknown',
                stack_writes_inferred=options['irq'],
                expected_hardware_values=None)


def startup():
    # Entered from 0154, before deterministic main setup and before the epoch.
    # Wait for VBlank before the initial LCD disable; do not render any text.
    return bytes.fromhex(
        'f0 40 cb 7f 28 06 f0 44 fe 90 38 fa af e0 40 '
        'e0 07 ea ff ff e0 0f e0 42 e0 43 e0 4a 3e 07 e0 4b '
        '3e 30 e0 00 3e 01 e0 70 af e0 4f '
        '21 00 90 06 00 af 22 05 20 fc '
        '21 00 c0 06 40 af 22 05 20 fc '
        '3e cc ea fc df ea fd df af c3 57 01')


def parts(case):
    original = research.program(research.stack_write(case['fast'], case['family'] == 'lcdc'))
    code = bytearray(original)
    code[:4] = bytes.fromhex('f3 31 fe ff')  # Canonical physical entry.
    if code[4:10] != bytes.fromhex('af e0 40 ea ff ff'):
        raise ValueError('upstream setup changed; review required')
    code[4:7] = bytes((0xc3, STARTUP & 255, STARTUP >> 8))
    # Same length as early IE clear, but 12 rather than 16 CPU T-cycles. This
    # precedes LCD enable and the DIV epoch. DI is active; IE=04 and IF=00 are
    # explicitly established later, before EI/HALT and the measured epoch.
    code[7:10] = bytes((0x31, case['sp'] & 255, case['sp'] >> 8))
    if not case['active']:
        code = code.replace(bytes.fromhex('3e 81 e0 55'), bytes.fromhex('3e 81 e0 75'))
    if not case['lcd']:
        code = code.replace(bytes.fromhex('3e 91 e0 40 f0 44 fe 01 20 fa'),
                            bytes.fromhex('3e 01 e0 40 00 00 00 00 00 00'))
    if not case['irq']:
        code = code.replace(bytes.fromhex('fb 00 af e0 04'), bytes.fromhex('f3 00 af e0 04'))
    end = case['return_pc'] - 0x150
    code = code[:end]
    capture = PRIMARY + bytes((0xc3, CAPTURE & 255, CAPTURE >> 8))
    software = b''
    if case['software']:
        # Explicit ordinary writes, high then low. This is not cycle-equivalent
        # to interrupt entry and is reported as a separate control.
        software = bytes((0x3e, 1, 0xe0, case['target'] & 255,
                          0x3e, case['return_pc'] & 255, 0xe0, (case['target'] - 1) & 255))
    code += software + capture
    tail = bytearray()
    # Sequential reads, NOT a simultaneous snapshot. Primary reads above keep
    # their original order and timing; all diagnostic reads follow them.
    for register in (0x4d, 0x44, 0x41, 0x0f, 0xff, 0x05, 0x04, 0x06, 0x07):
        tail += bytes((0xf0, register, 0x22))
    for address in (0xdffc, 0xdffd):
        tail += bytes((0xfa, address & 255, address >> 8, 0x22))
    tail += bytes((0xc3, display.MARKER & 255, display.MARKER >> 8))
    return {0x150: bytes(code), 0x50: capture, CAPTURE: bytes(tail), STARTUP: startup(),
            display.MARKER: bytes.fromhex('40 c3 00 30'), font.START: display.program(case),
            font.FONT: display.assets(case)[0], font.MAP: display.assets(case)[1],
            0x2000: bytes([0x5a]) * 32, 0x48: bytes([0xd9])}


def image(case):
    result = bytearray(header.ROM_SIZE)
    used = set()
    for start, data in parts(case).items():
        region = set(range(start, start + len(data)))
        if region & (used | set(range(0x100, 0x150))) or start + len(data) > header.ROM_SIZE:
            raise ValueError('ROM sections overlap')
        result[start:start + len(data)] = data
        used |= region
    return header.finalize(result, 'GBBIOSTACK')


def validate_rom(rom, case):
    checks = header.validate(rom, 'GBBIOSTACK')
    for start, data in parts(case).items():
        if rom[start:start + len(data)] != data:
            raise ValueError(f'changed executable/data section {start:04x}')
    if rom != image(case):
        raise ValueError('unaccounted ROM bytes or header overwrite')
    return dict(**checks, executable_sections=True, nonoverlap=True, exact_owned_image=True)


def cases():
    return [describe(options, i) for i, options in enumerate(scenarios(), 1)]


def physical_template(records):
    return dict(schema='gbb-cgb-io-stack-observations-v1', source='physical CGB - not yet collected',
                cpu_revision='unknown', revision_evidence=None, flashcart=None, firmware=None,
                measurements=[dict(filename=r['filename'], sha256=r['sha256'], repeat=None,
                                   logo_seen=None, measurement_done=None, photo=None,
                                   observed={k: None for k in display.FIELDS},
                                   post_recovery={k: None for k in display.RECOVERY_FIELDS}, notes=None) for r in records])


def suite(path):
    path.mkdir(parents=True, exist_ok=False)
    records = []
    for case in cases():
        rom = image(case)
        checks = validate_rom(rom, case)
        filename = case['name'] + '.gbc'
        (path / filename).write_bytes(rom)
        records.append(dict(**case, filename=filename, size=len(rom), sha256=hashlib.sha256(rom).hexdigest(),
                            header_validation=checks, expected_display_fields=list(display.FIELDS),
                            post_recovery_fields=list(display.RECOVERY_FIELDS),
                            completion='MEASUREMENT DONE, fourteen stored bytes, two complete display frames',
                            limitations=['CPU reads are sequential, not simultaneous',
                                         'IO stack addresses/data are inferred from code, not an external bus trace',
                                         'Software-write controls have different instruction timing',
                                         'Physical outcomes unknown; no emulator is a hardware oracle']))
    manifest = dict(schema='gbb-cgb-io-stack-hardware-v1', physical_hardware_tested=False,
                    save_state_version_unchanged=49, roms=records)
    (path / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (path / 'SHA256SUMS').write_text(''.join(f'{r["sha256"]}  {r["filename"]}\n' for r in records))
    template = physical_template(records)
    (path / 'physical-results-template.json').write_text(json.dumps(template, indent=2) + '\n')
    (path / 'hardware-testing.md').write_bytes((ROOT / 'docs/cgb-io-stack-hardware.md').read_bytes())
    validate_suite(path)
    return manifest


def validate_suite(path):
    manifest = json.loads((path / 'manifest.json').read_text())
    expected = cases()
    if (manifest['schema'] != 'gbb-cgb-io-stack-hardware-v1' or len(manifest['roms']) != len(expected) or
            manifest['physical_hardware_tested'] is not False or manifest['save_state_version_unchanged'] != 49):
        raise ValueError('incomplete or incorrect manifest')
    if {p.name for p in path.glob('*.gbc')} != {r['name'] + '.gbc' for r in expected}:
        raise ValueError('incorrect ROM inventory')
    for record, case in zip(manifest['roms'], expected):
        if (any(record.get(k) != v for k, v in case.items()) or
                record['filename'] != case['name'] + '.gbc' or record['expected_display_fields'] != list(display.FIELDS) or
                record['post_recovery_fields'] != list(display.RECOVERY_FIELDS)):
            raise ValueError('variant metadata mismatch')
        rom = (path / record['filename']).read_bytes()
        if record['size'] != len(rom) or record['sha256'] != hashlib.sha256(rom).hexdigest():
            raise ValueError('ROM hash/size mismatch')
        if record['header_validation'] != validate_rom(rom, case):
            raise ValueError('validation receipt mismatch')
    sums = ''.join(f'{r["sha256"]}  {r["filename"]}\n' for r in manifest['roms'])
    if (path / 'SHA256SUMS').read_text() != sums:
        raise ValueError('checksum list mismatch')
    if json.loads((path / 'physical-results-template.json').read_text()) != physical_template(manifest['roms']):
        raise ValueError('physical template changed; store collected observations separately')
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--suite-output', type=Path)
    group.add_argument('--validate-suite', type=Path)
    a = p.parse_args()
    try:
        result = suite(a.suite_output) if a.suite_output else validate_suite(a.validate_suite)
        print(f'{len(result["roms"])}/20 ROMs structurally validated; physical outcomes unknown')
    except (OSError, ValueError, KeyError) as error:
        p.exit(2, f'IO-stack suite invalid: {error}\n')


if __name__ == '__main__':
    main()
