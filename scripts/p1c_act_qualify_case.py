"""Opt-in public saved ACT per-case qualification; existing commands are unchanged."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from p1c_act_isw_case_oracle import assess as assess_isw
from p1c_act_isw_sail_body import compare_body as compare_isw_body
from p1c_t06_sail_body_oracle import assess as assess_t06


ROOT = Path(__file__).resolve().parents[1]
SELECTED = ('I-sw-00', 'I-beq-00', 'I-jal-00', 'I-jalr-00')
DEFAULT_TESTS_ROOT = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _outcome(name: str, status: str, reason: str, *, receipt_sha256: str | None = None,
             oracle: dict | None = None, stages: list[dict] | None = None) -> dict:
    return {'schema': 'p1c-act-per-case-qualification/v1', 'case': name,
            'status_level': status, 'legacy_signature_status': 'smoke_only',
            'reason': reason, 'receipt_sha256': receipt_sha256,
            'stages': stages or [], 'oracle': oracle,
            'first_failure': (None if status == 'directed' else
                              (oracle.get('first_mismatch') if oracle is not None else None)
                              or {'path': 'qualification', 'reason': reason})}


def _stages(receipt: dict) -> list[dict]:
    commands = receipt.get('commands')
    if (not isinstance(commands, list) or len(commands) != 2
            or any(not isinstance(row, dict) or type(row.get('returncode')) is not int
                   or not isinstance(row.get('argv'), list)
                   or not all(isinstance(token, str) for token in row['argv'])
                   for row in commands)):
        raise ValueError('expected one compiler and one run command in the same receipt')
    return [{'stage': stage, 'returncode': row['returncode'],
             'argv': row['argv'], 'stdout_sha256': row.get('stdout_sha256'),
             'stderr_sha256': row.get('stderr_sha256')}
            for stage, row in zip(('compile', 'run'), commands)]


def qualify(name: str, receipt_path: Path, tests_root: Path = DEFAULT_TESTS_ROOT,
            source_root: Path = ROOT) -> dict:
    """Bind one receipt to one independently pinned case oracle and stage pair."""
    if name not in SELECTED:
        return _outcome(name, 'unsupported', 'no accepted public per-case oracle for this ACT case')
    try:
        receipt_bytes = receipt_path.read_bytes()
        receipt = json.loads(gzip.decompress(receipt_bytes))
        stages = _stages(receipt)
        if receipt.get('case') != name:
            return _outcome(name, 'failed', 'receipt case differs from selection',
                            receipt_sha256=_sha(receipt_bytes), stages=stages)
        manifest_bytes = (source_root / 'docs/p1c-act-breadth-manifest-2026-12-13.json').read_bytes()
        manifest = json.loads(manifest_bytes)
        package = (tests_root / f'build/act4-cv32e40s/packages/{name}.json').read_bytes()
        assembly = (tests_root / f'third_party_repositories/riscv-arch-test/tests/rv32i/I/{name}.S').read_bytes()
        reference = tests_root / 'build/act4-cv32e40s/upstream_work/processorci-cv32e40s-rv32imc'
        sail = (reference / f'build/rv32i/I/{name}.sig').read_bytes()
        if name == 'I-sw-00':
            expectation = json.loads((source_root /
                'tests/fixtures/p1c_act_isw_per_case_expectation.json').read_bytes())
            oracle = assess_isw(expectation, package, sail, assembly,
                                manifest_bytes, receipt_bytes, source_root)
            if oracle['status'] == 'directed_saved':
                compressed = (source_root /
                    'docs/p1c-act-I-sw-sail-body-trace-2026-12-13.gz').read_bytes()
                if _sha(compressed) != '09ae32255a8d50adcd7d4d12cacc69b91c8327bd78e81a0058b162b1d718f606':
                    return _outcome(name, 'failed', 'pinned independent Sail trace changed',
                                    receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
                trace = gzip.decompress(compressed)
                if _sha(trace) != 'ecd07488a26457aaa77509394c2613906ddd1be5073e120de22f7789a72bf752':
                    return _outcome(name, 'failed', 'raw independent Sail trace changed',
                                    receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
                body = compare_isw_body(receipt, trace.decode())
                oracle['independent_sail_body'] = body
                if body['first_mismatch'] is not None:
                    oracle['status'] = 'failed'
                    oracle['first_mismatch'] = {
                        'path': 'independent_sail_body',
                        'reason': body['first_mismatch']}
                    return _outcome(name, 'failed', 'independent Sail I-sw body differs',
                                    receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
        else:
            fixture = json.loads(gzip.decompress((source_root /
                'tests/fixtures/p1c_t06_sail_body_pcs.json.gz').read_bytes()))
            objdump = (reference / f'elfs/rv32i/I/{name}.elf.objdump').read_bytes()
            elf = (reference / f'elfs/rv32i/I/{name}.elf').read_bytes()
            oracle = assess_t06(name, fixture, manifest, package, assembly,
                                objdump, elf, sail, receipt_bytes)
        if oracle['status'] != 'directed_saved':
            return _outcome(name, 'failed', 'case oracle rejected the saved run',
                            receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
        if any(stage['returncode'] != 0 for stage in stages):
            return _outcome(name, 'failed', 'compiler or run did not complete',
                            receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
        return _outcome(name, 'directed', 'pinned same-run ACT receipt and independent case oracle passed',
                        receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
    except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
        return _outcome(name, 'failed', f'missing or malformed pinned evidence: {type(error).__name__}: {error}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--tests-root', type=Path, default=DEFAULT_TESTS_ROOT)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = qualify(args.case, args.receipt, args.tests_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as output:
        output.write(json.dumps(result, sort_keys=True, indent=2) + '\n')
    return 0 if result['status_level'] == 'directed' else 2 if result['status_level'] == 'unsupported' else 1


if __name__ == '__main__':
    raise SystemExit(main())
