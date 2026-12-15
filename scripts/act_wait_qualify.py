"""Qualify the six immutable I-sw wait receipts against one pinned ACT/Sail oracle.

This saved-only command adds T07/T08 profile selection without changing the
existing per-case command or running HDL, the compiler, or Sail.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from act_isw_case_oracle import assess as assess_isw
from scripts.qualification.oracles.act_isw_sail_body import compare_body
from scripts.qualification.oracles.act_seeded_compare import compare_seeded
from scripts.qualification.oracles.act_wait_schedule import parse_wait_samples, verify_wait_samples


ROOT = Path(__file__).resolve().parents[1]
TESTS_ROOT = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
MANIFEST = ROOT / 'tests/fixtures/p1c_act_wait_receipts.json'
MANIFEST_SHA256 = 'b2d6c4a28d19a9a8c6ac2c0b3d6a9ba5bfe6ecba849bf225fed46a416c007889'
TRACE_SHA256 = '09ae32255a8d50adcd7d4d12cacc69b91c8327bd78e81a0058b162b1d718f606'
NAMES = ('fixed1-parity-rearm-drain', 'fixed2-parity-rearm-drain-logger',
         'fixed5-parity-rearm-drain', 'seeded-baseline-a',
         'seeded-baseline-b', 'seeded-alternate')
PROFILES = ('fixed1', 'fixed2', 'fixed5', 'seeded', 'seeded', 'seeded_alt')


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    if _sha(data) != expected:
        raise ValueError(f'pin differs: {path.name}')
    return data


def qualify(root: Path = ROOT, tests_root: Path = TESTS_ROOT,
            selected: str | None = None) -> dict:
    """Fail at the first source, schedule, response or architectural mismatch."""
    if selected is not None and selected not in NAMES:
        return {'schema': 'p1c-act-wait-qualification/v1', 'status': 'unsupported',
                'case': 'I-sw-00', 'run': selected,
                'first_mismatch': {'path': 'selection', 'reason': 'no pinned wait receipt'}}
    stage = 'manifest'
    try:
        manifest = json.loads(_read(root / MANIFEST.relative_to(ROOT), MANIFEST_SHA256))
        if manifest.get('schema') != 'p1c-act-wait-receipts/v1' or tuple(manifest.get('runs', {})) != NAMES:
            raise ValueError('selected wait manifest differs')
        expectation = json.loads((root / 'tests/fixtures/p1c_act_isw_per_case_expectation.json').read_bytes())
        base = tests_root / 'build/act4-cv32e40s'
        package = (base / 'packages/I-sw-00.json').read_bytes()
        assembly = (tests_root / 'third_party_repositories/riscv-arch-test/tests/rv32i/I/I-sw-00.S').read_bytes()
        sail = (base / 'upstream_work/processorci-cv32e40s-rv32imc/build/rv32i/I/I-sw-00.sig').read_bytes()
        act_manifest = (root / 'docs/p1c-act-breadth-manifest-2026-12-13.json').read_bytes()
        trace = gzip.decompress(_read(root / 'docs/p1c-act-I-sw-sail-body-trace-2026-12-13.gz', TRACE_SHA256)).decode()
        runs = []
        for name, profile in zip(NAMES, PROFILES):
            stage = name
            pin = manifest['runs'][name]
            if pin['profile'] != profile:
                raise ValueError('wait profile differs')
            prefix = f'p1c-act-I-sw-00-{name}-2026-12-13.json'
            receipt_bytes = _read(root / 'docs' / (prefix + '.gz'), pin['receipt_sha256'])
            stdout_bytes = _read(root / 'docs' / (prefix + '.stdout.gz'), pin['stdout_gz_sha256'])
            receipt = json.loads(gzip.decompress(receipt_bytes))
            stdout = gzip.decompress(stdout_bytes)
            if (_sha(stdout) != receipt['stdout_sha256'] or
                    receipt['wait_profile'] != profile or
                    receipt['private_top_sha256'] != pin['private_top_sha256'] or
                    receipt['terminal_drain'] != {'retired_marker_count': 1,
                                                   'timeout_marker_count': 0}):
                raise ValueError('saved job or terminal identity differs')
            case_expectation = dict(expectation)
            case_expectation['sha256'] = dict(expectation['sha256'], receipt=pin['receipt_sha256'])
            oracle = assess_isw(case_expectation, package, sail, assembly, act_manifest,
                                receipt_bytes, root)
            if oracle['status'] != 'directed_saved':
                raise ValueError(f'case oracle: {oracle["first_mismatch"]}')
            body = compare_body(receipt, trace)
            if body != {'body_instructions': 1087, 'body_stores': 97,
                        'first_mismatch': None}:
                raise ValueError(f'Sail body: {body["first_mismatch"]}')
            samples = parse_wait_samples(stdout.decode())
            wait = verify_wait_samples(samples, profile)
            if wait != receipt['wait_schedule'] or wait['first_mismatch'] is not None:
                raise ValueError(f'wait schedule: {wait["first_mismatch"]}')
            for port, key in (('C', 'core'), ('D', 'data')):
                if wait['ports'][port]['grants'] != len(receipt['response_edges'][key]):
                    raise ValueError(f'{port} grants differ from accepted responses')
            runs.append((name, receipt, stdout.decode(), wait))
        baseline = runs[3][1]
        for name, receipt, _, _ in runs:
            for field in ('retired', 'retired_mem_writes', 'final_written_words',
                          'architectural_gpr_32', 'terminal_bound_snapshot'):
                if receipt[field] != baseline[field]:
                    raise ValueError(f'{name} architectural/final {field} differs')
        if not compare_seeded(runs[3][1], runs[4][1], runs[3][2], runs[4][2],
                              same_seed=True)['passed']:
            raise ValueError('same-seed reproducibility differs')
        if not compare_seeded(runs[3][1], runs[5][1], runs[3][2], runs[5][2],
                              same_seed=False)['passed']:
            raise ValueError('alternate-seed timing or architecture differs')
        selected_runs = [(name, receipt, wait) for name, receipt, _, wait in runs
                         if selected is None or selected == name]
        return {'schema': 'p1c-act-wait-qualification/v1', 'status': 'directed',
                'qualification_mode': 'saved', 'case': 'I-sw-00',
                'runs': [{'name': name, 'gate': 'T07' if name.startswith('fixed') else 'T08',
                          'profile': receipt['wait_profile'],
                          'receipt_sha256': manifest['runs'][name]['receipt_sha256'],
                          'core_responses': len(receipt['response_edges']['core']),
                          'data_responses': len(receipt['response_edges']['data']),
                          'wait_sample_pairs': wait['sample_pairs']}
                         for name, receipt, wait in selected_runs],
                'receipts_checked': len(runs),
                'body_instructions': 1087, 'body_stores': 97,
                'legacy_signature_status': 'smoke_only', 'first_mismatch': None}
    except (OSError, ValueError, TypeError, KeyError, IndexError, UnicodeError) as error:
        return {'schema': 'p1c-act-wait-qualification/v1', 'status': 'failed',
                'case': 'I-sw-00', 'first_mismatch': {'path': stage,
                'reason': f'{type(error).__name__}: {error}'}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tests-root', type=Path, default=TESTS_ROOT)
    parser.add_argument('--run', help='one exact saved run; all six remain cross-checked')
    args = parser.parse_args()
    result = qualify(tests_root=args.tests_root, selected=args.run)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as output:
        json.dump(result, output, sort_keys=True, indent=2)
        output.write('\n')
    return 0 if result['status'] == 'directed' else 2 if result['status'] == 'unsupported' else 1


if __name__ == '__main__':
    raise SystemExit(main())
