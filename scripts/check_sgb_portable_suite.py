#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the checksum inventory and run the complete portable SGB Libretro suite."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

if sys.platform == 'win32':
    import msvcrt
else:
    import fcntl

from build_sgb_portable import REGION_CODES, ROM_SIZES, validate_program
from check_sgb_portable_libretro import HEADER_CASES, witness_cartridge
from build_sgb_subroutine_fixture import ZERO_CALL_CASES
from build_sgb_slide_context_fixture import OVERLAP_CASES as SLIDE_OVERLAP_CASES
from build_sgb_vendor_music_fixture import (
    LIVE_TEMPO_CASES, TEMPO_ORDER_CASES, SONG_GAIN_ORDER_CASES, VOICE_GAIN_ORDER_CASES,
    SOLO_GAIN_CASES, PAN_CANCEL_CASES, PAN_ASSIGN_CASES, PATTERN_LEADING_CASES, PATTERN_CARRY_CASES, VOICE_FADE_CASES,
    PATTERN_TAIL_PAN_CASES, PATTERN_TAIL_GAIN_CASES, SOLO_TAIL_GAIN_CASES,
    PAIRED_ENVELOPE_CASES,
    PAIRED_SLIDE_CASES, PAIRED_TREMOLO_CASES, ECHO_CHAIN_PLAYBACK_CASES, ECHO_PRELOAD_CASES, ENVELOPE_SLIDE_CASES,
    ACTIVE_CATALOG_ORDERS, APPENDED_SAMPLE_CASES, BOUND_CATALOG_UPDATES, BOUND_SAMPLE_UPDATES,
    BRR_ALTERNATE_LOOP_CASES, BRR_SPLIT_CASES, LEGACY_SCORE_SAMPLE_CASES, RESIDENT_CATALOG_CASES,
    LOW_SAMPLE_SOURCE_CASES,
    ASSET_RELOCATION_CASES, ASSET_STREAM_CASES, ASSET_TUNING_CASE, PHRASE_BRANCH_CASES,
    BOUNDARY_CASES, BOUNDARY_CONTROL_CASES, PATTERN_HANDOFF_CASES, SCORE_RANGE_CASES,
    TRANSPOSE_OWNER_CASES, TRANSPOSE_TAIL_CASES,
    SOUND_UPLOAD_ORDER_CASES, LONG_SCORE_CASES, EMPTY_CHANNEL_CASES)

CHECKER = Path(__file__).with_name('check_sgb_portable_libretro.py')
WITNESSES = ((), ('--startup',), ('--commands',), ('--attributes',), ('--attribute-bounds',),
             ('--attribute-divider',), ('--transfers',), ('--masked-palettes',),
             ('--attribute-files',), ('--attribute-only',), ('--borders',), ('--multiplayer',),
             ('--menu',), ('--menu-commands',), ('--menu-port2',), ('--credits',), ('--palette-editor',), ('--palette-code',),
             ('--palette-code-standard',), ('--palette-chart',), ('--palette-presets',),
             ('--palette-still',), ('--mouse',),
             ('--paint',), ('--paint-brush',), ('--paint-detail',), ('--paint-pixel',), ('--paint-capacity',),
             ('--paint-recovery',), ('--paint-sharing',), ('--paint-collisions',),
             ('--mouse-stroke',),
             ('--paint-eraser',), ('--paint-wram',),
             ('--lcd-lifecycle',), ('--attraction',), ('--border-banks',), ('--default-border',), ('--wram',),
             ('--audio',), ('--all-effects',), ('--resident-music',), ('--sound-transfers',), ('--replay',),
             ('--retail-commands',))
CAPTURE_MARKER = '.sgb-qualification-capture'
MUSIC = ('split-assets', 'stop', 'invalid', 'effects', 'effects-allocation', 'calls',
         'call-replaces-return', 'call-recursive-invalid', *ZERO_CALL_CASES, 'duet',
         'duet-rest-0', 'duet-rest-4', 'duet-rest-8', 'solo-2', 'solo-3',
         'multi', 'multi-async', 'multi-invalid', 'fade', 'tie', 'tie-rest', 'tie-invalid',
         'directory', 'poly-outer', 'poly-middle', 'poly-all', 'poly-invalid',
         'transpose', 'tune', 'pitch-slide-up', 'pitch-slide-down', 'pitch-slide-asset', 'pitch-slide-invalid',
         'echo-slide', 'echo-slide-zero', 'echo-slide-off',
         'echo-paired', 'echo-paired-zero', 'echo-paired-off', 'echo-paired-send', 'echo-paired-setup',
         'echo-restart', *ECHO_CHAIN_PLAYBACK_CASES, *ECHO_PRELOAD_CASES,
         'percussion', 'percussion-paired', 'percussion-invalid', 'percussion-resident-tail',
         *RESIDENT_CATALOG_CASES, *LOW_SAMPLE_SOURCE_CASES,
         'percussion-late-owner', 'percussion-late-peer',
         'pitch-envelope-to', 'pitch-envelope-from',
         'tempo-fade', 'tempo-zero', 'tempo-steady',
         'tempo-paired', 'tempo-paired-fade', 'tempo-paired-steady',
         'volume-paired', 'volume-paired-fade', 'volume-paired-steady',
         'vibrato', 'vibrato-steady', 'vibrato-paired', 'vibrato-paired-steady',
         'vibrato-fade', 'vibrato-fade-zero', 'vibrato-fade-paired', 'tremolo',
         'long-form', 'long-form-invalid',
         'poly-tie', 'poly-tie-rest', 'poly-tie-invalid',
         'repeat-two', 'repeat-loop', 'repeat-invalid', 'pan-phase', 'pan-phase-paired',
         'mix-slide-pan', 'mix-slide-voice', 'mix-slide-global', 'mix-slide-pan-zero',
         'mix-slide-paired',
         'inherit-solo', 'inherit-paired', 'asset-redirect', 'asset-redirect-invalid',
         'asset-pair', 'asset-pair-invalid', 'asset-packed', 'asset-packed-invalid',
         'asset-extended', 'asset-extended-invalid')
MUSIC += (LIVE_TEMPO_CASES + TEMPO_ORDER_CASES + SONG_GAIN_ORDER_CASES + VOICE_GAIN_ORDER_CASES + VOICE_FADE_CASES
          + SOLO_GAIN_CASES + PAN_CANCEL_CASES + PAN_ASSIGN_CASES + PATTERN_LEADING_CASES + PATTERN_CARRY_CASES
          + PATTERN_TAIL_PAN_CASES + PATTERN_TAIL_GAIN_CASES + SOLO_TAIL_GAIN_CASES
          + PAIRED_ENVELOPE_CASES + PAIRED_SLIDE_CASES + PAIRED_TREMOLO_CASES + ENVELOPE_SLIDE_CASES)
MUSIC += (SOUND_UPLOAD_ORDER_CASES + ASSET_RELOCATION_CASES + ASSET_STREAM_CASES
          + tuple(ACTIVE_CATALOG_ORDERS) + tuple(BOUND_CATALOG_UPDATES) + tuple(BOUND_SAMPLE_UPDATES)
          + tuple(BRR_SPLIT_CASES) + tuple(BRR_ALTERNATE_LOOP_CASES) + tuple(APPENDED_SAMPLE_CASES)
          + tuple(LEGACY_SCORE_SAMPLE_CASES)
          + SCORE_RANGE_CASES + PHRASE_BRANCH_CASES + (ASSET_TUNING_CASE,))
MUSIC += tuple(f'slide-context-{tracks}-{case}' for tracks in ('solo', 'paired')
               for case in SLIDE_OVERLAP_CASES)
MUSIC += tuple(f'voice-{voice}' for voice in range(8))
MUSIC += tuple(f'pattern-{case}' for case in BOUNDARY_CASES)
MUSIC += tuple(f'boundary-{case}' for case in BOUNDARY_CONTROL_CASES
               if case.rsplit('-', 1)[0] not in ('echo-off', 'echo-ring'))
MUSIC += tuple(PATTERN_HANDOFF_CASES)
MUSIC += TRANSPOSE_OWNER_CASES + TRANSPOSE_TAIL_CASES
MUSIC += tuple(LONG_SCORE_CASES) + EMPTY_CHANNEL_CASES


def verify_inventory(suite):
    inventory = json.loads((suite / 'manifest.json').read_text())
    manifest = inventory['files']
    region = inventory.get('region', 'ntsc')
    if region not in REGION_CODES:
        raise ValueError(f'unknown video region {region}')
    if not manifest or set(manifest) != {p.name for p in suite.iterdir() if p.is_file()} - {
            'manifest.json', 'SHA256SUMS'}:
        raise ValueError('suite files differ from the manifest inventory')
    expected_checksums = []
    for name, record in sorted(manifest.items()):
        if Path(name).name != name or Path(name).is_absolute():
            raise ValueError(f'invalid manifest filename {name}')
        data = (suite / name).read_bytes()
        if record != {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}:
            raise ValueError(f'{name} differs from its manifest record')
        expected_checksums.append(f'{record["sha256"]}  {name}\n')
    if (suite / 'SHA256SUMS').read_text() != ''.join(expected_checksums):
        raise ValueError('SHA256SUMS differs from the checked manifest')
    for model in ROM_SIZES:
        program = (suite / f'{model}.program.rom').read_bytes()
        boot = (suite / f'{model}.boot.rom').read_bytes()
        validate_program(program, model, region)
        if len(boot) != 256 or (suite / f'{model}.sfc').read_bytes() != program + boot:
            raise ValueError(f'{model}: SFC does not contain its matching program and boot images')


def case_name(model, options):
    witness = '-'.join(part.removeprefix('--') for part in options) or 'viewport'
    return f'{model}-{witness}'


def parse_shard(value):
    try:
        index, count = map(int, value.split('/'))
    except ValueError as error:
        raise argparse.ArgumentTypeError('shard must be INDEX/COUNT') from error
    if not 1 <= index <= count:
        raise argparse.ArgumentTypeError('shard index must be between 1 and its count')
    return index, count


def run_case(core, suite, output, model, options, keep_captures, case_timeout):
    name = case_name(model, options)

    def run(case):
        process = subprocess.run([sys.executable, str(CHECKER), str(core), str(suite),
                                  model, str(case), *options], capture_output=True, timeout=case_timeout)
        if process.returncode:
            (output / f'{name}.log').write_bytes(process.stdout + process.stderr)
            return name, False
        report = (case / 'report.json').read_text()
        if not keep_captures:
            write_complete(output / f'{name}.json', report)
        passed = json.loads(report)['cold_boot'] == 'pass'
        if passed:
            (output / f'{name}.log').unlink(missing_ok=True)
        return name, passed

    if keep_captures:
        return run(output / name)
    with TemporaryDirectory(prefix='gbb-sgb-suite-', dir=output) as scratch:
        (Path(scratch) / CAPTURE_MARKER).touch()
        return run(Path(scratch) / name)


def write_complete(path, contents):
    pending = path.with_suffix('.tmp')
    pending.write_text(contents)
    pending.replace(path)


def saved_pass(output, name, model, core_hash, manifest):
    try:
        result = json.loads((output / f'{name}.json').read_text())
        hashes = result['sha256']
        case = name.removeprefix(f'{model}-')
        # The CLI's --lcd-lifecycle selector records its internal name
        # in the witness report. Keep the public case name in the inventory.
        witness = {'lcd-lifecycle': 'lcd'}.get(case, case)
        expected = {f'{model}.sfc', core_hash[0], witness_cartridge(witness, model)}
        return (result['model'] == model
                and result['region'] == manifest['region']
                and result['witness'] == witness
                and result['cold_boot'] == 'pass'
                and len(expected) == 3 and expected == hashes.keys()
                and hashes[core_hash[0]] == core_hash[1]
                and all(manifest['files'][filename]['sha256'] == digest
                        for filename, digest in hashes.items() if filename != core_hash[0]))
    except (OSError, KeyError, AttributeError, TypeError, ValueError):
        return False


def clear_interrupted_captures(output):
    scratch = [path for path in output.glob('gbb-sgb-suite-*')
               if path.is_dir() and not path.is_symlink()
               and re.fullmatch(r'gbb-sgb-suite-[a-z0-9_]{8}', path.name)
               and (path / CAPTURE_MARKER).is_file()]
    for path in scratch:
        shutil.rmtree(path)


def checker_sources():
    # Hash the local dependency closure. Editing a separate diagnostic
    # script should not invalidate completed qualification cases.
    directory = CHECKER.resolve().parent
    pending = [Path(__file__).resolve(), CHECKER.resolve()]
    sources = {}
    while pending:
        path = pending.pop()
        if path.name in sources:
            continue
        data = path.read_bytes()
        sources[path.name] = hashlib.sha256(data).hexdigest()
        for node in ast.walk(ast.parse(data, filename=str(path))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                modules = [node.module]
            else:
                continue
            for name in modules:
                dependency = directory / f'{name.split(".", 1)[0]}.py'
                if dependency.is_file():
                    pending.append(dependency)
    return dict(sorted(sources.items()))


def qualified_cases():
    options = WITNESSES + tuple(('--header', case) for case in HEADER_CASES)
    options += tuple(('--uploaded-music', case) for case in MUSIC)
    return sorted(((model, case) for model in ROM_SIZES for case in options),
                  key=lambda pair: case_name(*pair))


def merge_shards(shards, inventory, core_hash, manifest, manifest_hash):
    """Verify one complete reports-only run across independently executed shards."""
    by_index = {}
    count = len(shards)
    sources = None
    for path in shards:
        checkpoint = json.loads((path / 'qualification.json').read_text())
        if sources is None:
            sources = checkpoint['scripts']
            if not isinstance(sources, dict) or not sources or any(
                    not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                    for digest in sources.values()):
                raise ValueError(f'{path}: invalid checker source hashes')
        index = checkpoint['shard']['index']
        if type(index) is not int or not 1 <= index <= count or index in by_index:
            raise ValueError(f'{path}: duplicate or out-of-range shard index')
        cases = inventory[index - 1::count]
        case_models = {case_name(model, case): model for model, case in cases}
        shard = {'index': index, 'count': count, 'inventory_cases': len(inventory)}
        if not case_models or checkpoint != {
                'core_sha256': core_hash[1], 'core_filename': core_hash[0],
                'manifest_sha256': manifest_hash, 'scripts': sources, 'shard': shard,
                'cases': list(case_models), 'keep_captures': False}:
            raise ValueError(f'{path}: shard inputs differ from the requested qualification')
        report = json.loads((path / 'report.json').read_text())
        results = report['cases']
        if (report['shard'] != shard or report['core_sha256'] != core_hash[1]
                or report['manifest_sha256'] != manifest_hash or results.keys() != case_models.keys()
                or any(type(result) is not bool for result in results.values())
                or report['total'] != len(results) or report['passed'] != sum(results.values())):
            raise ValueError(f'{path}: invalid or incomplete shard report')
        for case, model in case_models.items():
            if results[case] and not saved_pass(path, case, model, core_hash, manifest):
                raise ValueError(f'{path}: missing or mismatched evidence for {case}')
        by_index[index] = results
    cases = {case: outcome for outcomes in by_index.values() for case, outcome in outcomes.items()}
    if len(cases) != len(inventory):
        raise ValueError('shards do not cover the complete qualification inventory')
    return {'core_sha256': core_hash[1], 'manifest_sha256': manifest_hash,
            'scripts': sources, 'shards': count, 'total': len(cases),
            'passed': sum(cases.values()), 'cases': cases}


def lock_checkpoint(session):
    if sys.platform != 'win32':
        fcntl.flock(session, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    try:
        msvcrt.locking(session.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        raise BlockingIOError('could not lock qualification checkpoint') from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    parser.add_argument('suite', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--jobs', type=int, default=2)
    parser.add_argument('--case-timeout', type=int, default=600, metavar='SECONDS',
                        help='wall-clock limit for each emulator run (default: 600)')
    parser.add_argument('--keep-captures', action='store_true',
                        help='retain the per-case screen and PCM captures alongside the reports')
    parser.add_argument('--resume', action='store_true',
                        help='reuse completed reports only for the same core, suite, checker and shard')
    parser.add_argument('--shard', type=parse_shard, default=(1, 1),
                        help='run one numbered share of the inventory, such as 1/8')
    parser.add_argument('--merge', type=Path, nargs='+', metavar='SHARD_DIRECTORY',
                        help='verify complete reports-only shards and write a combined report to output')
    args = parser.parse_args()
    if not 1 <= args.jobs <= 16:
        parser.error('--jobs must be between 1 and 16')
    if args.case_timeout < 1:
        parser.error('--case-timeout must be positive')
    if args.resume and args.keep_captures:
        parser.error('--resume requires a reports-only run')
    suite, core, output = (path.resolve() for path in (args.suite, args.core, args.output))
    inventory = qualified_cases()
    index, count = args.shard
    if count > len(inventory):
        parser.error('shard count exceeds the number of cases')
    cases = inventory[index - 1::count]
    verify_inventory(suite)
    manifest_path = suite / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    manifest.setdefault('region', 'ntsc')
    core_hash = (core.name, hashlib.sha256(core.read_bytes()).hexdigest())
    manifest_hash = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if args.merge:
        if args.resume or args.keep_captures or args.shard != (1, 1):
            parser.error('--merge requires complete reports-only shards')
        try:
            report = merge_shards(args.merge, inventory, core_hash, manifest, manifest_hash)
            with output.open('x') as stream:
                json.dump(report, stream, indent=2, sort_keys=True)
                stream.write('\n')
        except (OSError, KeyError, TypeError, AttributeError, ValueError) as error:
            parser.error(str(error))
        print(f'{report["passed"]}/{report["total"]} passing across {report["shards"]} shards')
        return 0 if all(report['cases'].values()) else 1
    identity = {'core_sha256': core_hash[1], 'core_filename': core_hash[0],
                'manifest_sha256': manifest_hash, 'scripts': checker_sources(),
                'shard': {'index': index, 'count': count, 'inventory_cases': len(inventory)},
                'cases': [case_name(model, case) for model, case in cases],
                'keep_captures': args.keep_captures}
    checkpoint = output / 'qualification.json'
    results = {}
    if args.resume:
        try:
            session = checkpoint.open()
            lock_checkpoint(session)
            previous = json.load(session)
        except BlockingIOError:
            parser.error('qualification is already running in this output directory')
        except (OSError, ValueError):
            parser.error('saved qualification inputs are missing or unreadable')
        if previous != identity:
            parser.error('saved qualification inputs differ from this run')
        clear_interrupted_captures(output)
        (output / 'report.json').unlink(missing_ok=True)
        for model, case in cases:
            name = case_name(model, case)
            if saved_pass(output, name, model, core_hash, manifest):
                results[name] = True
        print(f'Resuming with {len(results)} of {len(cases)} previously passed cases', flush=True)
    else:
        output.mkdir(parents=True, exist_ok=False)
        session = checkpoint.open('x+')
        lock_checkpoint(session)
        json.dump(identity, session, indent=2)
        session.write('\n')
        session.flush()
    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        jobs = {executor.submit(run_case, core, suite, output, model, case,
                                args.keep_captures, args.case_timeout): (model, case) for model, case in cases
                if case_name(model, case) not in results}
        for job in as_completed(jobs):
            try:
                name, passed = job.result()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                model, case = jobs[job]
                name = case_name(model, case)
                (output / f'{name}.log').write_text(f'{error}\n')
                passed = False
            results[name] = passed
            print(f'{"PASS" if passed else "FAIL"} {name}', flush=True)
    report = {'core_sha256': identity['core_sha256'], 'manifest_sha256': identity['manifest_sha256'],
              'shard': identity['shard'],
              'passed': sum(results.values()), 'total': len(results), 'cases': results}
    write_complete(output / 'report.json', json.dumps(report, indent=2, sort_keys=True) + '\n')
    session.close()
    return 0 if all(results.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
