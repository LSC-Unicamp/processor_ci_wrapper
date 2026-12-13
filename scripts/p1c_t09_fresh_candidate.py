"""Run one hash-pinned fresh NEORV32 T09 split candidate through the public validator.

The directed plan is limited to the three-instruction load/store/signature fixture.
A new candidate wrapper may pass or fail; source pinning never implies correctness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import hdl_process
from core.neorv32_record_binding import SOURCES
from core.per_test_validation import TestCase, run_per_test_validation
from core.vhdl_response_oracle import VhdlAckEvent

SOURCE = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32')
REVISION = '352535060d629fe2d268020e85b7959b83774581'
CONFIG = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/neorv32.json')
PINS = {
    CONFIG: '9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba',
    ROOT / 'internal/memory.vhd': '6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4',
    ROOT / 'internal/verification_top.vhd': '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc',
    ROOT / 'internal/verification_tb.vhd': '953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5',
    Path('/usr/bin/ghdl'): '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d',
}
PROGRAM = (0x00002103, 0x02202E23, 0x0000006F)
ACK_PLAN = (VhdlAckEvent(False, 0, 0, 5, 0), VhdlAckEvent(True, 0x3C, 5, 0, 0))
_SHA = re.compile(r'[0-9a-f]{64}\Z')


def digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'not a regular pinned file: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight(candidate: Path, candidate_sha256: str) -> dict[str, str]:
    if not _SHA.fullmatch(candidate_sha256) or digest(candidate) != candidate_sha256:
        raise ValueError('candidate SHA-256 mismatch')
    pins = {candidate.resolve(): candidate_sha256}
    for path, expected in PINS.items():
        if digest(path) != expected:
            raise ValueError(f'pinned validation input changed: {path}')
        pins[path.resolve()] = expected
    actual_revision = subprocess.run(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'],
                                     capture_output=True, text=True, check=True).stdout.strip()
    if actual_revision != REVISION:
        raise ValueError('NEORV32 source revision changed')
    for relative, expected in SOURCES:
        path = SOURCE / relative
        if digest(path) != expected:
            raise ValueError(f'pinned NEORV32 source changed: {relative}')
        pins[path.resolve()] = expected
    return {str(path): expected for path, expected in pins.items()}


def classify(result: dict, batch: dict) -> dict:
    directed = result.get('directed_validation') or {}
    passed = (result.get('status') == 'pass' and result.get('stage') == 'directed'
              and result.get('smoke_only') is False and directed.get('status') == 'passed'
              and directed.get('observed_count') == 2 and directed.get('first_mismatch') is None
              and batch.get('first_failure') is None)
    mismatch = (batch.get('first_failure') or directed.get('first_mismatch')
                or {'stage': result.get('stage'), 'reason': result.get('reason')})
    return {'status_level': 'directed' if passed else 'failed',
            'first_mismatch': None if passed else mismatch,
            'legacy_status': result.get('status'), 'stage': result.get('stage')}


def check_calls(calls: list[dict], candidate: Path, build_dir: Path) -> dict | None:
    child = (build_dir / 'builds/t09_split').resolve()
    work = ['--workdir=' + str(child), '-P' + str(child)]
    expected = [
        ['ghdl', '-i', '--std=08', '--work=neorv32', *work,
         *(str(SOURCE / relative) for relative, _ in SOURCES)],
        ['ghdl', '-i', '--std=08', '--work=work', *work,
         str(candidate.resolve()), str(ROOT / 'internal/memory.vhd'),
         str(child / 'verification_top.vhd'), str(child / 'verification_tb.vhd')],
        ['ghdl', '-m', '--std=08', '--work=work', *work, 'verification_tb'],
        ['ghdl', '-r', '--std=08', '--work=work', *work, 'verification_tb',
         '--vcd=' + str(child / 'build/top.vcd')],
    ]
    if len(calls) != len(expected):
        return {'stage': 'argv', 'field': 'call_count', 'expected': len(expected),
                'observed': len(calls)}
    for index, (call, argv) in enumerate(zip(calls, expected)):
        if call['argv'] != argv or call['returncode'] != 0:
            return {'stage': 'argv', 'index': index, 'expected': argv,
                    'observed': call['argv'], 'returncode': call['returncode']}
    return None


def execute(candidate: Path, candidate_sha256: str, output: Path, *, build_dir: Path) -> dict:
    if output.exists() or build_dir.exists():
        raise ValueError('refusing to reuse an output or build directory')
    pins = preflight(candidate, candidate_sha256)
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    if not available or int(available.group(1)) * 1024 < 12 * 1024**3 or shutil.disk_usage('/tmp').free < 4 * 1024**3:
        raise RuntimeError('Wrapper simulator resource gate failed')
    build_dir.mkdir(parents=True)
    image = build_dir / 'selected_instruction.hex'
    data = build_dir / 'selected_data.hex'
    image.write_text(''.join(f'{word:08X}\n' for word in PROGRAM))
    data.write_text('00000005\n')
    calls = []
    original = hdl_process._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        outcome = original(argv, cwd, env=env, timeout=timeout)
        calls.append({'argv': [str(token) for token in argv], 'cwd': str(cwd),
                      'returncode': outcome.returncode,
                      'stdout_sha256': hashlib.sha256(outcome.stdout.encode()).hexdigest(),
                      'stderr_sha256': hashlib.sha256(outcome.stderr.encode()).hexdigest()})
        return outcome

    case = TestCase('t09_split', image, 2000, 120, data_memory_file=data,
                    directed_workload='p1c-neorv32-t09-split',
                    vhdl_expected_ack_events=ACK_PLAN, vhdl_final_write=(0x3C, 5),
                    vhdl_completion_on_signature=True)
    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
        result = run_per_test_validation((case,), cpu_name='neorv32',
            files_list=[str(SOURCE / relative) for relative, _ in SOURCES], include_flags=[],
            wrapper_path=candidate, build_dir=build_dir / 'builds', second_memory=True,
            validation_backing='dual_separate', is_vhdl=True, vhdl_standard='08',
            vhdl_work_library='neorv32', report_path=build_dir / 'per_case_report.json')['t09_split']
    batch = json.loads((build_dir / 'per_case_report.json').read_text())
    for path, expected in pins.items():
        if digest(Path(path)) != expected:
            raise ValueError(f'selected source changed during run: {path}')
    decision = classify(result, batch)
    invocation_mismatch = check_calls(calls, candidate, build_dir)
    if invocation_mismatch is not None:
        decision = dict(decision, status_level='failed', first_mismatch=invocation_mismatch)
    receipt = {'schema': 'p1c-t09-fresh-candidate/v1', 'candidate': str(candidate.resolve()),
               'pins': pins, 'instruction_sha256': digest(image), 'data_sha256': digest(data),
               'calls': calls, 'result': result, 'per_case_report': batch, 'decision': decision}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x') as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True)
        stream.write('\n')
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--candidate-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args()
    if args.preflight_only:
        print(json.dumps({'pins': preflight(args.candidate, args.candidate_sha256)}, sort_keys=True))
        return 0
    receipt = execute(args.candidate, args.candidate_sha256, args.output, build_dir=args.build_dir)
    print(json.dumps(receipt['decision'], sort_keys=True))
    return 0 if receipt['decision']['status_level'] == 'directed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
