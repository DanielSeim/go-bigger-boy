#!/usr/bin/env python3
"""Private NAS transaction: one deployment + regression, durable fail-closed ledger."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import urllib.request


def write_json(path, value):
    temporary = path.with_suffix('.tmp')
    with temporary.open('w', encoding='utf-8') as output:
        json.dump(value, output)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def post(url, token, payload, timeout):
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def report_violations(report, baseline):
    """Collect every discrepancy; a malformed report is never validation success."""
    violations = []
    if not isinstance(baseline, dict) or len(baseline) != 100:
        return ['Approved baseline must contain exactly 100 cases']
    if not isinstance(report, dict) or not isinstance(report.get('results'), list):
        return ['Regression report must contain a results list']
    results = report['results']
    cases = {}
    for index, case in enumerate(results):
        if not isinstance(case, dict) or not isinstance(case.get('id'), str):
            violations.append(f'Result {index}: invalid case ID or object')
            continue
        name = case['id']
        if name in cases:
            violations.append(f'{name}: duplicate case ID')
        cases[name] = case
    for field in ('total', 'passed'):
        if type(report.get(field)) is not int or report[field] != 100:
            violations.append(f'{field}: expected 100, got {report.get(field)!r}')
    if len(results) != 100:
        violations.append(f'Result count: expected 100, got {len(results)}')
    for name in sorted(set(baseline) - set(cases)):
        violations.append(f'{name}: missing case')
    for name in sorted(set(cases) - set(baseline)):
        violations.append(f'{name}: unexpected case')
    for name, expected in baseline.items():
        if not isinstance(expected, dict):
            violations.append(f'{name}: invalid approved baseline case')
            continue
        approved = expected.get('frame_sha256_by_interval')
        if not isinstance(approved, dict) or set(approved) != {'300', '600', '900'}:
            violations.append(f'{name}: invalid approved capture intervals')
            continue
        if name not in cases:
            continue
        case = cases[name]
        if case.get('ok') is not True:
            violations.append(f'{name}: execution did not succeed')
        for field in ('model', 'frames'):
            if (field not in expected or type(case.get(field)) is not type(expected[field])
                    or case.get(field) != expected[field]):
                violations.append(f'{name}: {field} differs from approved baseline')
        hashes = case.get('frame_sha256_by_interval')
        if not isinstance(hashes, dict):
            violations.append(f'{name}: missing or invalid capture hashes')
            continue
        for interval in sorted(set(approved) | set(hashes)):
            if interval not in approved:
                violations.append(f'{name} / {interval}: unexpected capture interval')
            elif interval not in hashes:
                violations.append(f'{name} / {interval}: missing capture interval')
            elif hashes[interval] != approved[interval]:
                violations.append(f'{name} / {interval}: hash mismatch '
                                  f'(expected {approved[interval]}, actual {hashes[interval]})')
    return violations


def strict_report(report, baseline):
    violations = report_violations(report, baseline)
    if violations:
        raise RuntimeError(f'Private regression differs from approved baseline: '
                           f'{len(violations)} discrepancies; see regression-summary.md')


def summarize_report(report, baseline, identity):
    """Persist private diagnostics before strict validation can raise.

    This writes neither approved nor candidate baselines. The identity is the
    same immutable source/binary/baseline identity used by the NAS ledger.
    """
    violations = report_violations(report, baseline)
    write_json(Path('regression-mismatches.json'),
               {'identity': identity, 'baseline_matches': not violations, 'violations': violations})
    # JSON-quote arbitrary report text and escape Markdown/HTML metacharacters.
    def safe(text):
        return (json.dumps(text, ensure_ascii=True)[1:-1].replace('&', '&amp;')
                .replace('<', '&lt;').replace('>', '&gt;').replace('`', '&#96;')
                .replace('|', '&#124;'))
    lines = ['# Private ROM regression', '', f"Commit: {identity['commit']}",
             f"Correlation: {identity['correlation']}", '',
             f'Discrepancies: {len(violations)}', '']
    lines.extend('- ' + safe(item) for item in violations)
    if not violations:
        lines.append('All 100 cases and 300 approved capture hashes match.')
    Path('regression-summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def transact(root, commit, correlation, binary, baseline_path, *, http=post, compare=None):
    if not re.fullmatch(r'[a-f0-9]{40}', commit) or not re.fullmatch(r'[0-9]+-[0-9]+', correlation):
        raise RuntimeError('Invalid validation identity')
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True, mode=0o750)
    baseline_path, binary = Path(baseline_path), Path(binary)
    identity = {'commit': commit, 'correlation': correlation,
                'baseline_sha256': hashlib.sha256(baseline_path.read_bytes()).hexdigest(),
                'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}
    with (root / 'transaction.lock').open('a') as lock:
        # Never deploy if another cooperating writer owns the NAS transaction.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active = root / 'active.json'
        record = root / (correlation + '.json')
        report_file = root / (correlation + '-report.json')
        if active.exists():
            raise RuntimeError('NAS transaction quarantined; confirm service idle before operator recovery')
        if record.exists():
            saved = json.loads(record.read_text())
            if saved.get('identity') != identity or saved.get('status') != 'success':
                raise RuntimeError('Request already recorded with different identity or unsuccessful outcome')
            shutil.copyfile(report_file, 'rom-report.json')
            cached = json.loads(report_file.read_text())
            baseline = json.loads(baseline_path.read_text())
            summarize_report(cached, baseline, identity)
            strict_report(cached, baseline)
            if compare:
                compare()
            return
        write_json(active, identity)
        idle = False
        try:
            staging = root.parent / commit
            staging.mkdir(exist_ok=True, mode=0o750)
            shutil.copyfile(binary, staging / 'gbb_test_runner')
            (staging / 'gbb_test_runner').chmod(0o750)
            (staging / 'commit.txt').write_text(commit + '\n')
            (staging / 'gbb_test_runner.sha256').write_text(identity['binary_sha256'] + '  gbb_test_runner\n')
            for name in ('commit.txt', 'gbb_test_runner.sha256'):
                (staging / name).chmod(0o640)
            # Never retry mutating NAS requests: an unanswered POST may still execute.
            http('http://deploy-service:8788/deploy', os.environ['GBB_DEPLOY_TOKEN'], {'commit': commit}, 120)
            report = http('http://rom-service:8787/test', os.environ['GBB_TEST_TOKEN'], {}, 3500)
            # Service contract: returning the report means the worker has stopped.
            idle = True
            write_json(report_file, report)
            shutil.copyfile(report_file, 'rom-report.json')
            baseline = json.loads(baseline_path.read_text())
            summarize_report(report, baseline, identity)
            strict_report(report, baseline)
            if compare:
                compare()
            write_json(record, {'identity': identity, 'status': 'success'})
        except BaseException:
            # If deployment/test outcome is unknown, retain active.json indefinitely.
            # Also catches normal Python interruptions; SIGKILL leaves active.json too.
            if idle:
                write_json(record, {'identity': identity, 'status': 'failed'})
            raise
        finally:
            if idle and record.exists():
                active.unlink()
                directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)


def main():
    os.umask(0o027)
    def compare():
        subprocess.run(['python3', 'tools/compare_regression.py', 'rom-report.json',
                        'baselines/frame-sha256.json', 'regression-summary.md'], check=True)
    transact('/staging/.gbb-validation', os.environ['GBB_COMMIT'].lower(),
             os.environ['CORRELATION_ID'], 'gbb-source/build-nas/gbb_test_runner',
             'baselines/frame-sha256.json', compare=compare)


if __name__ == '__main__':
    main()
