#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe delivery and execution of authored SGB sound uploads in Mesen."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from probe_sgb_apu_takeover import fixture, port_ownership_fixture, single_program_fixture


def observe(args, game, script, work):
    model = int(args.model[-1])
    program = args.images / f'{args.model}.program.rom'
    boot = args.images / ('sgb.boot.rom' if args.original and model == 1 else f'{args.model}.boot.rom')
    firmware = work / 'Firmware'
    firmware.mkdir()
    shutil.copyfile(program, firmware / f'SGB{model}.sfc')
    shutil.copyfile(boot, firmware / ('sgb_boot.bin' if model == 1 else 'sgb2_boot.bin'))
    app = work / 'Mesen'
    shutil.copy2(args.mesen, app)
    (work / 'settings.json').write_text('{}\n')
    samples = work / 'observations.txt'
    ipl = None if args.original else args.images / 'spc700.rom'
    env = dict(os.environ, GBB_HANDOFF_REPORT=str(samples), GBB_HANDOFF_CASE=args.case,
               GBB_HANDOFF_PHASES=str(int(args.phases)),
               GBB_HANDOFF_HOOK=args.hook or '',
               GBB_HANDOFF_ENTRY=f'{args.entry:04x}',
               GBB_HANDOFF_ORIGINAL=str(int(args.original)),
               GBB_HANDOFF_IPL=str(ipl) if args.open_ipl else '')
    env.setdefault('SDL_AUDIODRIVER', 'dummy')
    command = [str(app), '--testRunner', '--timeout=360', f'--snes.region={args.region.capitalize()}',
               '--gameBoy.model=SuperGameboy', f'--gameBoy.useSgb2={str(model == 2).lower()}',
               '--snes.ramPowerOnState=AllZeros', '--gameBoy.ramPowerOnState=AllZeros',
               '--debug.scriptWindow.allowIoOsAccess=true', str(game), str(script)]
    result = subprocess.run(command, cwd=work, env=env, capture_output=True, timeout=375)
    if result.returncode:
        message = result.stderr.decode(errors='replace').strip()[-500:]
        raise ValueError(f'Mesen stopped with exit code {result.returncode}: {message}')
    records = [{'kind': kind, 'field': int(field), 'value': int(value, 16)}
               for kind, field, value in (line.split() for line in samples.read_text().splitlines())]
    if not records or records[-1]['kind'] != 'complete':
        raise ValueError('Mesen did not complete the observation')
    end = records[-1]['field']
    if not 1 <= end <= 600 or (args.original and end != 600):
        raise ValueError('Mesen returned a field count outside the observation bounds')
    images = (args.mesen, program, boot, game, script)
    if args.open_ipl:
        if not any(record['kind'] == 'open-ipl-reset' for record in records):
            raise ValueError('Mesen did not start at the supplied open IPL vector')
        images += (ipl,)
    hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in images}
    if args.case == 'port-ownership':
        signatures = [event for event in records if event['kind'] == 'owned-signature']
        writes = [event for event in records if event['kind'] == 'host-after-signature']
        # The guest writes its HRAM marker immediately before sending SOUND.
        markers = [event for event in records if event['kind'] == 'guest-before-sound']
        passed = (len(signatures) == len(markers) == 1 and not writes
                  and signatures[0]['field'] < markers[0]['field'] <= end - 8)
        return {'model': args.model, 'case': args.case, 'region': args.region,
                'ipl': 'open' if args.open_ipl else 'Mesen built-in',
                'passed': passed, 'records': records, 'sha256': hashes}

    memory_bits = {'two-uploads': [0x03, 0x0C], 'single': [0x07]}[args.case]
    observed_flags = [event for event in records if event['kind'] == 'matches']
    deliveries = [next((event['field'] for event in observed_flags if event['value'] & mask == mask), None)
                  for mask in memory_bits]
    port_markers = [event for event in records if event['kind'] == 'port']
    expected_markers = [0xA1, 0xB1] if args.case == 'two-uploads' else [0xA1]
    passed = all(field is not None for field in deliveries) and (
        [event['value'] for event in port_markers] == expected_markers)
    if args.hook:
        passed &= [record['kind'] for record in records if record['kind'].startswith('hook-')] == [
            'hook-entry', 'hook-return']
    if args.phases:
        expected = ['host-start-write', 'program-received', 'host-end-write', 'entry-executed']
        passed &= [record['kind'] for record in records if record['kind'] in expected] == expected
    return {'model': args.model, 'case': args.case, 'original': args.original, 'region': args.region,
            'ipl': 'open' if args.open_ipl else 'Mesen built-in',
            'all_delivered_and_executed': passed,
            'lead_frames': args.lead_frames, 'phase_observation': args.phases, 'hook': args.hook,
            'fields_observed': end,
            'entry': f'{args.entry:04x}' if args.case == 'single' else None,
            'matches_at_fields': deliveries, 'spc_port_3_markers': port_markers,
            'records': records, 'sha256': hashes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mesen', type=lambda path: Path(path).resolve())
    parser.add_argument('images', type=lambda path: Path(path).resolve())
    parser.add_argument('output', type=Path)
    parser.add_argument('--model', choices=('sgb1', 'sgb2'), required=True)
    parser.add_argument('--case', choices=('two-uploads', 'single', 'port-ownership'), required=True)
    parser.add_argument('--lead-frames', type=int, default=0,
                        help='guest frames presenting the data before the single SOU_TRN')
    parser.add_argument('--phases', action='store_true',
                        help='observe the transport and entry boundaries of the single upload')
    parser.add_argument('--hook', choices=('c573', 'c576'),
                        help='install a cartridge hook which calls this sound-transfer ABI entry')
    parser.add_argument('--region', choices=('ntsc', 'pal'), default='ntsc')
    parser.add_argument('--open-ipl', action='store_true', help='install the replacement IPL at reset')
    parser.add_argument('--entry', type=lambda value: int(value, 16), choices=(0x0400, 0x2A00),
                        default=0x2A00, metavar='{0400,2a00}', help='single SPC program address')
    parser.add_argument('--original', action='store_true', help='use local original program and bootstrap images')
    args = parser.parse_args()
    if args.case != 'single' and (args.lead_frames or args.phases or args.hook or args.entry != 0x2A00):
        parser.error('--lead-frames, --phases, --hook and --entry require --case single')
    if args.open_ipl and args.original:
        parser.error('--open-ipl uses the replacement image set')
    if args.case == 'port-ownership' and args.original:
        parser.error('port ownership checks the replacement mailbox')
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('report already exists')
        if args.case == 'two-uploads':
            image = fixture()
        elif args.case == 'port-ownership':
            image = port_ownership_fixture()
        else:
            image = single_program_fixture(lead_frames=args.lead_frames, entry=args.entry,
                                           hook=None if args.hook is None else args.hook == 'c576')
        script = Path(__file__).with_suffix('.lua').resolve()
        with TemporaryDirectory(prefix='gbb-sgb-apu-handoff-') as name:
            work = Path(name)
            game = work / 'handoff.gb'
            game.write_bytes(image)
            report = observe(args, game, script, work)
        with args.output.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        if args.case == 'port-ownership' and not report['passed']:
            raise ValueError('missing guest or SPC marker, or host writes after takeover')
        if args.case != 'port-ownership' and not args.original and not report['all_delivered_and_executed']:
            raise ValueError('replacement did not deliver and start every authored program')
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'SGB SPC handoff probe failed: {error}\n')


if __name__ == '__main__':
    main()
