"""Selected fresh CV32E40S reset/reassertion candidate using the pinned ACT harness."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_cv32e40s_act_breadth as breadth
import p1c_cv32e40s_t01_reset as reset
import p1c_cv32e40s_t01_replay as replay

BENCH = Path('/tmp/rv-bench-p1c-act-breadth')
BREADTH_SHA256 = '2a87771438f0373d120da50fc11fa8aba4e80408c8a9343d2b171fc8c5efce8a'
_SHA = re.compile(r'[0-9a-f]{64}\Z')


def digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'candidate or receipt is not a regular file: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight(candidate: Path, candidate_sha256: str) -> tuple[tuple, bytes, dict]:
    if not _SHA.fullmatch(candidate_sha256) or digest(candidate) != candidate_sha256:
        raise ValueError('candidate SHA-256 mismatch')
    if digest(Path(breadth.__file__)) != BREADTH_SHA256:
        raise ValueError('ACT runner source changed')
    for path, expected in (replay.PINS | replay.RESET_SOURCE_PINS).items():
        # The old helper name is a compatibility alias after the source move.
        # Pin the real file while candidate and receipt inputs stay regular-only.
        if digest(path.resolve(strict=True)) != expected:
            raise ValueError(f'pinned independent reset oracle changed: {path}')
    snapshot = breadth.preflight(BENCH)
    manifest, cases = snapshot[:2]
    if cases['I-sw-00']['image_sha256'] != manifest['cases']['I-sw-00']['image_sha256']:
        raise ValueError('pinned I-sw image changed')
    pins = {str(candidate.resolve()): candidate_sha256,
            str(Path(breadth.__file__).resolve()): BREADTH_SHA256}
    for path, expected in (replay.PINS | replay.RESET_SOURCE_PINS).items():
        pins[str(path.resolve())] = expected
    for selected in snapshot[5]:
        path = Path(selected)
        pins[str(path.resolve())] = digest(path)
    return snapshot, candidate.read_bytes(), pins


def check_job(report: dict) -> dict | None:
    """Compare effective argv with the pinned prior T01 job after temp-root relocation."""
    reference = json.loads(gzip.decompress(replay.REPORT.read_bytes()))
    if report.get('source_pins') != breadth.passive.prior.PINS:
        return {'stage': 'job', 'field': 'source_pins'}
    current = report.get('commands', [])
    expected = reference['commands']
    if len(current) != len(expected):
        return {'stage': 'job', 'field': 'command_count', 'expected': len(expected),
                'observed': len(current)}
    normalize = lambda value: re.sub(r'/tmp/p1c-act-I-sw-00-[^/]+', '<RUN>', value)
    for index, (actual, prior) in enumerate(zip(current, expected)):
        if (actual.get('returncode') != 0 or actual.get('timeout_seconds') != 120
                or [normalize(arg) for arg in actual.get('argv', [])] !=
                   [normalize(arg) for arg in prior['argv']]
                or normalize(actual.get('cwd', '')) != normalize(prior['cwd'])):
            return {'stage': 'job', 'field': 'argv_or_result', 'index': index,
                    'expected_argv': [normalize(arg) for arg in prior['argv']],
                    'observed_argv': [normalize(arg) for arg in actual.get('argv', [])]}
    return None


def classify(raw: str, report: dict, baseline: dict, item: dict,
             *, runner_exit: int, candidate_sha256: str) -> dict:
    if report.get('private_wrapper_sha256') != candidate_sha256:
        return {'status_level': 'failed', 'first_mismatch': {'stage': 'candidate', 'reason': 'private wrapper SHA mismatch'}}
    job_issue = check_job(report)
    if job_issue is not None:
        return {'status_level': 'failed', 'first_mismatch': job_issue}
    if report.get('validator_status') != 'pass':
        return {'status_level': 'failed', 'first_mismatch': {'stage': 'job',
                 'reason': report.get('validator_reason', report.get('reason', 'missing tool command'))}}
    try:
        oracle = replay.analyze(raw, report, baseline, item['image'],
                                item['signature_start'], item['reference_words'])
    except (ValueError, KeyError, IndexError, TypeError) as error:
        return {'status_level': 'failed', 'first_mismatch': {'stage': 'reset_oracle',
                 'reason': f'{type(error).__name__}: {error}'}}
    if (oracle['terminal_tohost'] != '00000001' or not oracle['terminal_gpr_low32_matches_cold']
            or oracle['wb_epoch_accept_completion']['post_reset']['data']['completed'] == 0):
        return {'status_level': 'failed', 'first_mismatch': {'stage': 'final_state',
                 'reason': 'reset-specific terminal outcome changed'}, 'oracle': oracle}
    # The historical runner returns 1 because its cold-trace parser predates
    # the reset-specific architectural oracle. Preserve that raw status.
    return {'status_level': 'directed', 'first_mismatch': None,
            'raw_runner_exit': runner_exit, 'raw_runner_status': report.get('status'),
            'oracle': oracle}


def reset_top_compat(base: str, tohost: int, *, capture_jalr: bool = False,
                     wait_profile: str | None = None, diagnose_fixed2: bool = False,
                     drain_tohost: bool = False,
                     capture_subword_loads: bool = False) -> str:
    if any((capture_jalr, wait_profile is not None, diagnose_fixed2,
            drain_tohost, capture_subword_loads)):
        raise ValueError('T01 reset candidate permits only zero-delay I-sw monitor')
    return reset.reset_top(base, tohost)


def execute(candidate: Path, candidate_sha256: str, output: Path) -> dict:
    if output.exists() or output.with_suffix('.stdout.gz').exists():
        raise ValueError('refusing to replace a candidate receipt')
    snapshot, candidate_bytes, pins = preflight(candidate, candidate_sha256)
    manifest, cases = snapshot[:2]
    old_git = breadth.passive.prior.git
    selected_key = f'{manifest["rv_bench_revision"]}:{breadth.passive.prior.OLD_PATH}'
    selections = []

    def select_wrapper(bench: Path, *args):
        if args == ('show', selected_key):
            selections.append(selected_key)
            return candidate_bytes
        return old_git(bench, *args)

    with (mock.patch.object(breadth, 'preflight', return_value=snapshot),
          mock.patch.object(breadth, 'observed_top', reset_top_compat),
          mock.patch.object(breadth.passive, 'monitor_cpp_after_tohost', reset.reset_cpp),
          mock.patch.object(breadth.passive.prior, 'git', side_effect=select_wrapper)):
        runner_exit = breadth.run_case(BENCH, 'I-sw-00', output)
    report = json.loads(gzip.decompress(output.read_bytes()))
    raw_path = output.with_suffix('.stdout.gz')
    raw = gzip.decompress(raw_path.read_bytes()).decode()
    baseline = json.loads(gzip.decompress(replay.BASELINE.read_bytes()))
    decision = classify(raw, report, baseline, cases['I-sw-00'],
                        runner_exit=runner_exit, candidate_sha256=candidate_sha256)
    if selections != [selected_key]:
        decision = {'status_level': 'failed', 'first_mismatch': {'stage': 'selection',
                    'expected': [selected_key], 'observed': selections}}
    for path, expected in pins.items():
        if digest(Path(path)) != expected:
            decision = {'status_level': 'failed', 'first_mismatch': {'stage': 'source_recheck', 'path': path}}
            break
    receipt = {'schema': 'p1c-t01-fresh-candidate/v1', 'candidate': str(candidate.resolve()),
               'pins': pins, 'selected_wrapper_key': selected_key,
               'selected_wrapper_count': len(selections),
               'act_image_sha256': cases['I-sw-00']['image_sha256'],
               'raw_report_sha256': digest(output), 'raw_stdout_sha256': digest(raw_path),
               'source_pins': report.get('source_pins'), 'commands': report.get('commands'),
               'decision': decision}
    receipt_path = output.with_suffix('.decision.json')
    with receipt_path.open('x') as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True)
        stream.write('\n')
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--candidate-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args()
    if args.preflight_only:
        print(json.dumps(preflight(args.candidate, args.candidate_sha256)[2], sort_keys=True))
        return 0
    decision = execute(args.candidate, args.candidate_sha256, args.output)['decision']
    print(json.dumps({'status_level': decision['status_level'],
                      'first_mismatch': decision['first_mismatch']}, sort_keys=True))
    return 0 if decision['status_level'] == 'directed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
