"""Run one pinned NEORV32 directed job against good and faulty VHDL wiring."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))

from core import hdl_process  # noqa: E402
from core.neorv32_record_binding import SOURCES  # noqa: E402
from core.vhdl_response_oracle import compare_vhdl_ack, parse_vhdl_ack_events  # noqa: E402
import test_p1d_neorv32_directed_five_word as directed  # noqa: E402
import test_p1d_real_core_load_store_pair as pair  # noqa: E402
import test_p4c_neorv32_selected_response_pair as selected  # noqa: E402


CURRENT_PINS = {
    'core/hdl_process.py': '56d842a568ef4e25c23e14b260d2698366c11535e718d736e08abd5b19177cbc',
    'core/validation/vhdl_response_oracle.py': 'c988390c1f6da9f9c679357f2a96d4fb99c826e0f4779e6eca79f63c51e032cb',
    'tests/test_p1d_neorv32_directed_five_word.py': 'd3863c24494b6f98087464db903cea22711add1f0dde8e8d87b8e704804dc500',
    'tests/test_p1d_real_core_load_store_pair.py': '5d7dad497f5d41ad32af26783a3aa3043dd63197c90a5c46890a6100831be423',
    'tests/test_p4c_neorv32_selected_response_pair.py': 'f62557c3d3cdde55aa5cc2502a916fe15a793f997578e2b00001ef789812edc3',
}
MUTATIONS = {
    'returned_bit': (
        'dbus_rsp_data <= std_ulogic_vector(data_mem_data_in);',
        'dbus_rsp_data <= std_ulogic_vector(data_mem_data_in xor x"00000001");',
    ),
    'write_bit': (
        'data_mem_data_out <= dbus_data_q;',
        'data_mem_data_out <= dbus_data_q xor x"00000001";',
    ),
}


def _sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Pinned input is not a regular file: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _preflight() -> dict:
    pins = selected.preflight()
    for relative, digest in CURRENT_PINS.items():
        if _sha(ROOT / relative) != digest:
            raise ValueError(f'Current qualification input changed: {relative}')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    if available is None or int(available[1]) < 12 * 1024 * 1024:
        raise ValueError('GHDL matrix requires at least 12 GiB MemAvailable')
    if shutil.disk_usage('/tmp').free < 4 * 1024**3:
        raise ValueError('GHDL matrix requires at least 4 GiB free /tmp')
    directed._receipt_plan()
    return pins


def _candidate(text: str, name: str) -> str:
    if name == 'good':
        return text
    old, new = MUTATIONS[name]
    if text.count(old) != 1 or new in text:
        raise ValueError(f'{name}: selected VHDL wiring boundary changed')
    return text.replace(old, new, 1)


def _normalized_calls(result: dict) -> list[dict]:
    replacements = ((result['run_dir'], '{CASE}'), (str(ROOT), '{WRAPPER_ROOT}'),
                    (str(selected.SOURCE), '{CORE_ROOT}'))
    def normalized(value: str) -> str:
        for path, token in replacements:
            value = value.replace(path, token)
        return value
    return [
        {'argv': [normalized(str(token)) for token in call['argv']],
         'cwd': normalized(call['cwd']), 'timeout': call['timeout']}
        for call in result['calls']
    ]


def run_matrix(run_root: Path) -> dict:
    """Build and run all three wrappers serially with one exact source/image set."""
    if run_root.exists():
        raise ValueError('Run root already exists')
    pins = _preflight()
    run_root.mkdir(parents=True)
    instruction = run_root / 'instruction.hex'
    instruction.write_text(''.join(f'{word:08x}\n' for word in pair.PROGRAM))
    data = run_root / 'data.hex'
    data.write_text('00000000\n' * (0x100 // 4) + '00000005\n')
    if (_sha(instruction) != '62fbdddc2cad5d81e4e1d1366038a2dcbf6ea7f9d2d0a891ada8adc1315739f9'
            or _sha(data) != '3c1e6ecae05d258f321f8a2659121e96e1fb87aae216bf7a34c42a4cdcdb06f3'):
        raise ValueError('Selected NEORV32 program or data image changed')
    source_text = selected.WRAPPER.read_text()
    results = {}
    for name in ('good', *MUTATIONS):
        case = run_root / name
        case.mkdir()
        wrapper = case / 'processorci_top.vhd'
        wrapper.write_text(_candidate(source_text, name))
        calls = []
        original = hdl_process._run_capture
        def capture(argv, cwd, env=None, timeout=None):
            started = time.monotonic()
            completed = original(argv, cwd, env=env, timeout=timeout)
            index = len(calls) + 1
            (case / f'call-{index}.stdout').write_text(completed.stdout)
            (case / f'call-{index}.stderr').write_text(completed.stderr)
            calls.append({
                'argv': [str(token) for token in argv], 'cwd': str(cwd),
                'timeout': timeout, 'returncode': completed.returncode,
                'elapsed_seconds': round(time.monotonic() - started, 3),
                'stdout_sha256': _sha(case / f'call-{index}.stdout'),
                'stderr_sha256': _sha(case / f'call-{index}.stderr'),
            })
            return completed
        with mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
            outcome = hdl_process.validate_wrapper_simulation(
                'neorv32', [str(selected.SOURCE / relative) for relative, _ in SOURCES], [],
                wrapper_path=wrapper, build_dir=case / 'build', second_memory=True,
                is_vhdl=True, vhdl_standard='08', vhdl_work_library='neorv32',
                memory_file=instruction, data_memory_file=data, simulation_cycles=2000,
                vhdl_expected_ack_events=directed.PLAN,
                vhdl_final_write=directed.COMPLETION,
                vhdl_completion_on_signature=True,
            )
        report = case / 'build/vhdl_directed_ack_report.txt'
        report_text = report.read_text() if report.is_file() else ''
        comparison = compare_vhdl_ack(directed.PLAN, parse_vhdl_ack_events(report_text))
        results[name] = {
            'run_dir': str(case), 'candidate_sha256': _sha(wrapper),
            'calls': calls, 'result': outcome,
            'trusted_ack_sha256': _sha(report) if report.is_file() else None,
            'trusted_ack': {
                'comparison_status': comparison.status,
                'first_mismatch': comparison.first_mismatch,
                'reason': comparison.reason,
                'accepted_count': comparison.observed_count,
                'signature_count': report_text.splitlines().count('HARNESS_SIGNATURE'),
                'completion_count': report_text.splitlines().count('HARNESS_COMPLETE'),
            },
            'peak_child_rss_kib': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            'scratch_bytes': sum(path.stat().st_size for path in case.rglob('*') if path.is_file()),
        }

    baseline = _normalized_calls(results['good'])
    for name, result in results.items():
        calls = result['calls']
        if ([row['argv'][1] for row in calls] != ['-i', '-i', '-m', '-r'] or
                any(row['returncode'] != 0 for row in calls[:3])):
            raise RuntimeError(f'{name}: GHDL did not finish the four-stage job')
        if _normalized_calls(result) != baseline:
            raise RuntimeError(f'{name}: final job differs from control')
    good = results['good']['result']
    if (good.get('status') != 'pass' or good.get('stage') != 'directed' or
            good.get('smoke_only') is not False or
            good.get('directed_validation', {}).get('status') != 'passed' or
            results['good']['calls'][3]['returncode'] != 0 or
            results['good']['trusted_ack'] != {
                'comparison_status': 'pass', 'first_mismatch': None,
                'reason': 'all VHDL ACK events match the expected plan exactly',
                'accepted_count': 3, 'signature_count': 1, 'completion_count': 1}):
        raise RuntimeError('known-good NEORV32 directed job did not pass')
    for name, first in (('returned_bit', 1), ('write_bit', 0)):
        outcome = results[name]['result']
        observed = results[name]['trusted_ack']
        if (outcome.get('status') != 'runtime_error' or
                results[name]['calls'][3]['returncode'] == 0 or
                outcome.get('directed_validation', {}).get('status') != 'failed' or
                observed['comparison_status'] != 'fail' or
                observed['first_mismatch'] != first or
                observed['accepted_count'] != 3 or
                observed['signature_count'] != 0 or
                observed['completion_count'] != 0):
            raise RuntimeError(f'{name}: directed validator did not reject wiring fault')

    portable_pins = {
        ('core_config:neorv32.json' if path == str(selected.CONFIG) else
         'wrapper_fixture:neorv32.vhd' if path == str(selected.WRAPPER) else
         'tool:ghdl' if path == '/usr/bin/ghdl' else
         'core:' + str(Path(path).relative_to(selected.SOURCE)) if path.startswith(str(selected.SOURCE) + '/') else
         path.replace(str(ROOT) + '/', 'wrapper:')): digest
        for path, digest in pins['input_hashes'].items()
    }
    portable_pins.update(CURRENT_PINS)
    job = {
        'schema': 'wrapper-phase6-neorv32-job/v1',
        'source_revision': pins['source_revision'],
        'matrix_script_sha256': _sha(Path(__file__)),
        'selected_pins': portable_pins,
        'image_sha256': {'instruction': _sha(instruction), 'data': _sha(data)},
        'candidate_sha256': {name: row['candidate_sha256'] for name, row in results.items()},
        'directed_plan': [(event.we, event.addr, event.wdata, event.rdata)
                          for event in directed.PLAN],
        'effective_calls': baseline,
    }
    key = hashlib.sha256(json.dumps(job, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {'schema': 'wrapper-phase6-wiring-matrix/v1', 'job': job, 'cache_key': key,
            'results': results, 'detected_mutations': len(MUTATIONS),
            'total_mutations': len(MUTATIONS)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output already exists')
    report = run_matrix(args.run_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as output:
        json.dump(report, output, indent=2, sort_keys=True)
        output.write('\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
