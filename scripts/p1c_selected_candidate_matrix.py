"""Opt-in Phase 1 candidate matrix over existing directed case runners.

Each case has an explicit candidate SHA and private output root. This module
normalizes decisions; it does not supply a workload oracle or promote a
signature-only result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import shutil
import sys
import time
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_t09_fresh_candidate as t09
import p1c_pico_alu_raw_qualify as pico
import p1c_pico_fetch_candidate as pico_fetch
import p1c_pico_subword_small_qualify as pico_subword
import p1c_pico_control_small as pico_control
from core.directed_workload import EXPECTED_EVENTS, TOHOST_ADDR, TOHOST_DATA, WORKLOAD_ID
from core.per_test_validation import TestCase, run_per_test_validation
from core.vhdl_response_oracle import VhdlAckEvent
from core import hdl_process

SCHEMA = 'p1c-selected-candidate-matrix/v1'
PROFILES = {'neo_t09_split', 'pico_alu_raw', 'pico_fetch', 'pico_subword',
            'pico_control', 'synthetic_sv_bus', 'synthetic_vhdl_bus'}
FETCH_MODES = {'zero': ('zero', False), 'nonzero_0x80': ('nonzero_0x80', False),
               'reset_reassert': ('zero', True)}
MEMORY = ROOT / 'internal/memory.hex'
MEMORY_SHA256 = '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec'
SOURCE_PINS = {
    'synthetic_sv_bus': {
        ROOT / 'internal/memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
        ROOT / 'internal/verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
        ROOT / 'internal/soc_main.cpp': '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d',
        Path('/usr/bin/verilator'): 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
    },
    'synthetic_vhdl_bus': {
        ROOT / 'internal/memory.vhd': '6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4',
        ROOT / 'internal/verification_top.vhd': '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc',
        ROOT / 'internal/verification_tb.vhd': '953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5',
        Path('/usr/bin/ghdl'): '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d',
    },
}
ARGV_PINS = {
    'synthetic_sv_bus': '8a886f5c7ea5128e577d9107f5441186ad49567b5045b884e3aad5b2c5ce2d1c',
    'synthetic_vhdl_bus': 'c6fd24fac44f32296fd2b3bd95f203e65bc29a62abb0b9d529d6b2581e0fba1d',
}
_ID = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]*\Z', re.ASCII)
_SHA = re.compile(r'[0-9a-f]{64}\Z')


def read_manifest(path: Path) -> list[dict]:
    if path.is_symlink() or not path.is_file():
        raise ValueError('matrix manifest must be a regular file')
    payload = json.loads(path.read_text())
    if (not isinstance(payload, dict) or set(payload) != {'schema', 'cases'}
            or payload['schema'] != SCHEMA or not isinstance(payload['cases'], list)
            or not payload['cases']):
        raise ValueError('invalid selected-candidate matrix schema')
    seen = set()
    cases = []
    for case in payload['cases']:
        if (not isinstance(case, dict)
                or not {'id', 'profile', 'candidate', 'candidate_sha256'} <= case.keys()
                or case.keys() - {'id', 'profile', 'candidate', 'candidate_sha256',
                                  'pico_profile', 'pico_wait_profile', 'pico_fetch_mode'}):
            raise ValueError('invalid matrix case fields')
        key = case['id']
        if not isinstance(key, str) or not _ID.fullmatch(key) or key in seen:
            raise ValueError('unsafe or duplicate matrix case ID')
        seen.add(key)
        if not isinstance(case['profile'], str):
            raise ValueError('profile must be a string')
        if (not isinstance(case['candidate'], str)
                or not Path(case['candidate']).is_absolute()
                or not isinstance(case['candidate_sha256'], str)
                or not _SHA.fullmatch(case['candidate_sha256'])):
            raise ValueError('candidate must have an absolute path and lowercase SHA-256')
        for option in ('pico_profile', 'pico_wait_profile'):
            if option in case and (case['profile'] != 'pico_alu_raw'
                                   or not isinstance(case[option], str)):
                raise ValueError(f'{option} applies only to Pico ALU/RAW')
        if 'pico_fetch_mode' in case and (case['profile'] != 'pico_fetch' or
                                          not isinstance(case['pico_fetch_mode'], str)):
            raise ValueError('pico_fetch_mode applies only to Pico fetch')
        cases.append(case)
    return cases


def candidate_issue(case: dict) -> dict | None:
    path = Path(case['candidate'])
    if path.is_symlink() or not path.is_file():
        return {'stage': 'candidate', 'reason': 'candidate is missing or nonregular'}
    if hashlib.sha256(path.read_bytes()).hexdigest() != case['candidate_sha256']:
        return {'stage': 'candidate', 'reason': 'candidate SHA-256 mismatch'}
    return None


def _failed(case: dict, issue: dict, *, status: str = 'failed') -> dict:
    return {'id': case['id'], 'profile': case['profile'], 'status_level': status,
            'first_mismatch': issue, 'candidate': case['candidate'],
            'candidate_sha256': case['candidate_sha256'],
            'selected_profile': case.get('pico_profile') if case['profile'] == 'pico_alu_raw' else None,
            'selected_wait_profile': case.get('pico_wait_profile') if case['profile'] == 'pico_alu_raw' else None,
            'selected_fetch_mode': case.get('pico_fetch_mode') if case['profile'] == 'pico_fetch' else None,
            'case_receipt': None}


def check_argv(profile: str, calls: list[dict], candidate: Path, root: Path) -> dict | None:
    if len(calls) != (3 if profile == 'synthetic_vhdl_bus' else 2):
        return {'stage': 'argv', 'reason': 'wrong tool call count'}
    if any(call.get('returncode') != 0 or call.get('timeout') != 120 for call in calls):
        return {'stage': 'argv', 'reason': 'tool failed or timeout policy changed'}
    normalized = [[token.replace(str(candidate.resolve()), '<CANDIDATE>')
                   .replace(str(root.resolve()), '<CASE>').replace(str(ROOT), '<ROOT>')
                   for token in call.get('argv', [])] for call in calls]
    actual = hashlib.sha256(json.dumps(normalized, separators=(',', ':')).encode()).hexdigest()
    if actual != ARGV_PINS[profile]:
        return {'stage': 'argv', 'reason': 'effective command differs',
                'expected_sha256': ARGV_PINS[profile], 'observed_sha256': actual}
    return None


def run_synthetic(profile: str, candidate: Path, root: Path) -> dict:
    """Use the public per-case runner and its existing classic response plan."""
    if hashlib.sha256(MEMORY.read_bytes()).hexdigest() != MEMORY_SHA256:
        raise ValueError('selected synthetic memory image changed')
    for path, expected in SOURCE_PINS[profile].items():
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'selected synthetic source or tool changed: {path}')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    if (available is None or int(available.group(1)) < 12 * 1024 * 1024
            or shutil.disk_usage('/tmp').free < 4 * 1024**3):
        raise RuntimeError('Wrapper simulator resource gate failed')
    is_vhdl = profile == 'synthetic_vhdl_bus'
    plan = tuple(VhdlAckEvent(event.we, event.addr, event.wdata, event.rdata, 0)
                 for event in EXPECTED_EVENTS) if is_vhdl else None
    case = TestCase('directed', MEMORY, 40, 120,
                    directed_workload=None if is_vhdl else WORKLOAD_ID,
                    vhdl_expected_ack_events=plan,
                    vhdl_final_write=(TOHOST_ADDR, TOHOST_DATA) if is_vhdl else None)
    calls = []
    original = hdl_process._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        started = time.monotonic()
        outcome = original(argv, cwd, env=env, timeout=timeout)
        calls.append({'argv': [str(token) for token in argv], 'cwd': str(cwd),
                      'timeout': timeout, 'returncode': outcome.returncode,
                      'elapsed_seconds': round(time.monotonic() - started, 3),
                      'stdout_sha256': hashlib.sha256(outcome.stdout.encode()).hexdigest(),
                      'stderr_sha256': hashlib.sha256(outcome.stderr.encode()).hexdigest()})
        return outcome

    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
        result = run_per_test_validation((case,), cpu_name='synthetic', files_list=[],
                                         include_flags=[], wrapper_path=candidate,
                                         build_dir=root / 'builds', is_vhdl=is_vhdl,
                                         vhdl_standard='08' if is_vhdl else None,
                                         report_path=root / 'per_case_report.json')['directed']
    batch = json.loads((root / 'per_case_report.json').read_text())
    argv_issue = check_argv(profile, calls, candidate, root)
    for path, expected in SOURCE_PINS[profile].items():
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            argv_issue = {'stage': 'source_recheck', 'reason': f'selected source changed: {path}'}
            break
    directed = result.get('directed_validation') or {}
    passed = (result.get('status') == 'pass' and result.get('stage') == 'directed'
              and result.get('smoke_only') is False and directed.get('status') == 'passed'
              and directed.get('first_mismatch') is None
              and directed.get('accepted_count') == len(EXPECTED_EVENTS)
              and directed.get('response_count') == len(EXPECTED_EVENTS)
              and batch.get('first_failure') is None and argv_issue is None)
    return {'schema': 'p1c-selected-synthetic-case/v1', 'status_level': 'directed' if passed else 'failed',
            'first_mismatch': None if passed else (argv_issue or batch.get('first_failure') or
                directed.get('first_mismatch') or {'stage': result.get('stage'),
                                                  'reason': result.get('reason')}),
            'result': result, 'per_case_report': batch,
            'memory_sha256': MEMORY_SHA256, 'calls': calls,
            'source_tool_sha256': {str(path): expected for path, expected in SOURCE_PINS[profile].items()},
            'peak_child_rss_kib': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            'scratch_bytes': sum(path.stat().st_size for path in root.rglob('*') if path.is_file())}


def run_case(case: dict, root: Path) -> dict:
    issue = candidate_issue(case)
    if issue is not None:
        return _failed(case, issue)
    profile = case['profile']
    if profile not in PROFILES:
        return _failed(case, {'stage': 'profile', 'reason': 'unselected profile'}, status='unsupported')
    selected_pico = case.get('pico_profile', 'baseline') if profile == 'pico_alu_raw' else None
    selected_wait = case.get('pico_wait_profile', 'immediate') if profile == 'pico_alu_raw' else None
    selected_fetch_mode = case.get('pico_fetch_mode', 'zero') if profile == 'pico_fetch' else None
    if profile == 'pico_alu_raw' and selected_pico not in pico.PROFILES:
        return _failed(case, {'stage': 'profile',
                              'reason': f'Pico qualifier has no selected {selected_pico} profile'},
                       status='unsupported')
    if profile == 'pico_alu_raw' and selected_wait not in pico.WAIT_PROFILES:
        return _failed(case, {'stage': 'wait_profile',
                              'reason': f'Pico qualifier has no selected {selected_wait} wait profile'},
                       status='unsupported')
    if profile == 'pico_fetch' and selected_fetch_mode not in FETCH_MODES:
        return _failed(case, {'stage': 'fetch_mode',
                              'reason': f'Pico qualifier has no selected {selected_fetch_mode} fetch mode'},
                       status='unsupported')
    selected = Path(case['candidate'])
    digest = case['candidate_sha256']
    case_root = root / case['id']
    case_root.mkdir()
    try:
        if profile == 'neo_t09_split':
            receipt = case_root / 'receipt.json'
            result = t09.execute(selected, digest, receipt, build_dir=case_root / 'build')
            decision = result['decision']
            status, mismatch = decision['status_level'], decision['first_mismatch']
        elif profile == 'pico_alu_raw':
            receipt = case_root / 'receipt.json'
            result = pico.qualify(selected, digest, case_root / 'build', selected_pico, selected_wait)
            with receipt.open('x') as output:
                json.dump(result, output, sort_keys=True, indent=2)
                output.write('\n')
            status, mismatch = result['status'], result['first_mismatch']
            if result.get('profile') != selected_pico or result.get('wait_profile') != selected_wait:
                status, mismatch = 'failed', {'stage': 'profile', 'reason': 'delegated Pico profile changed'}
        elif profile in {'pico_fetch', 'pico_subword', 'pico_control'}:
            receipt = case_root / 'receipt.json'
            if profile == 'pico_fetch':
                fetch_profile, reset_reassert = FETCH_MODES[selected_fetch_mode]
                result = pico_fetch.qualify(selected, digest, case_root / 'build',
                                            fetch_profile, reset_reassert)
                if (result.get('profile') != fetch_profile or
                        result.get('reset_reassert') is not reset_reassert):
                    result = {'status': 'failed', 'first_mismatch':
                              {'stage': 'fetch_mode', 'reason': 'delegated fetch mode changed'}}
            elif profile == 'pico_subword':
                result = pico_subword.qualify(selected, digest, case_root / 'build')
            else:
                result = pico_control.qualify(selected, digest, case_root / 'build')
            with receipt.open('x') as output:
                json.dump(result, output, sort_keys=True, indent=2)
                output.write('\n')
            status, mismatch = result['status'], result['first_mismatch']
        else:
            receipt = case_root / 'receipt.json'
            result = run_synthetic(profile, selected, case_root)
            with receipt.open('x') as output:
                json.dump(result, output, sort_keys=True, indent=2)
                output.write('\n')
            status, mismatch = result['status_level'], result['first_mismatch']
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        return _failed(case, {'stage': 'dispatch',
                              'reason': f'{type(error).__name__}: {error}'})
    issue = candidate_issue(case)
    if issue is not None:
        return _failed(case, {'stage': 'candidate_recheck', 'reason': issue['reason']})
    if receipt.is_symlink() or not receipt.is_file():
        return _failed(case, {'stage': 'receipt', 'reason': 'delegated receipt missing or nonregular'})
    if status not in {'directed', 'failed', 'unsupported'} or (status == 'directed') != (mismatch is None):
        return _failed(case, {'stage': 'decision', 'reason': 'invalid delegated outcome'})
    return {'id': case['id'], 'profile': profile, 'status_level': status,
            'first_mismatch': mismatch, 'candidate': case['candidate'],
            'candidate_sha256': digest, 'selected_profile': selected_pico,
            'selected_wait_profile': selected_wait, 'selected_fetch_mode': selected_fetch_mode,
            'case_receipt': str(receipt)}


def run_matrix(manifest: Path, output_root: Path) -> dict:
    cases = read_manifest(manifest)
    if output_root.exists():
        raise ValueError('refusing to reuse selected-candidate output root')
    output_root.mkdir(parents=True)
    rows = [run_case(case, output_root) for case in cases]
    payload = {'schema': SCHEMA, 'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest(),
               'cases': rows, 'first_failure': next((row for row in rows
                                                    if row['status_level'] == 'failed'), None)}
    with (output_root / 'matrix.json').open('x') as output:
        json.dump(payload, output, sort_keys=True, indent=2)
        output.write('\n')
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output-root', type=Path, required=True)
    args = parser.parse_args()
    payload = run_matrix(args.manifest, args.output_root)
    print(json.dumps({'report': str(args.output_root / 'matrix.json'),
                      'statuses': {row['id']: row['status_level'] for row in payload['cases']},
                      'first_failure': payload['first_failure']}, sort_keys=True))
    return 0 if all(row['status_level'] == 'directed' for row in payload['cases']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
