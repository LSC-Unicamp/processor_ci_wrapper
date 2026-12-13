"""Capture one selected synthetic VHDL AHB SINGLE independent-sink run."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / 'tests/test_p4a_ahb_vhdl_stalled_single.py'
ADAPTER = ROOT / 'internal/ahblite_to_wishbone.vhd'
CONFIG = {'WRITE_CASE': False, 'HOLD_CASE': True, 'NO_ACK_CASE': False}
MARKER = 'VHDL_AHB_HELD_SINGLE_READ samples=2 ack=1 completion=1 data=C0FFEE12'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resource_gate() -> dict:
    mem = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
               if line.startswith('MemAvailable:'))
    free = shutil.disk_usage('/tmp').free
    if mem < 12 * 1024 * 1024 or free < 4 * 1024**3:
        raise RuntimeError(f'resource gate: MemAvailable={mem} KiB, /tmp free={free}')
    return {'mem_available_kib': mem, 'tmp_free_bytes': free}


def inputs() -> tuple[dict, str, Path]:
    spec = importlib.util.spec_from_file_location('p0a_ahb_fixture', TEST)
    if spec is None or spec.loader is None:
        raise RuntimeError('AHB fixture source unavailable')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    adapter_sha = digest(ADAPTER.read_bytes())
    if adapter_sha != module.PIN:
        raise RuntimeError('AHB adapter source differs from accepted fixture pin')
    ghdl = Path(shutil.which('ghdl') or '')
    if not ghdl.is_file():
        raise RuntimeError('GHDL unavailable')
    config_bytes = json.dumps(CONFIG, sort_keys=True, separators=(',', ':')).encode()
    pins = {
        'fixture_source_sha256': digest(TEST.read_bytes()),
        'bench_sha256': digest(module.BENCH.encode()),
        'adapter_sha256': adapter_sha,
        'config_sha256': digest(config_bytes),
        'tool_sha256': digest(ghdl.read_bytes()),
        'tool_version': subprocess.check_output([str(ghdl), '--version'], text=True).splitlines()[0],
    }
    return pins, module.BENCH, ghdl


def run(output: Path) -> dict:
    pins, bench_text, ghdl = inputs()
    gate = resource_gate()
    calls = []
    with tempfile.TemporaryDirectory(prefix='p0a-ahb-synthetic-') as directory:
        scratch = Path(directory)
        bench = scratch / 'tb_ahb_stalled_single.vhd'
        bench.write_text(bench_text)
        commands = [
            [str(ghdl), '-a', '--std=08', str(ADAPTER), str(bench)],
            [str(ghdl), '-e', '--std=08', 'tb_ahb_stalled_single'],
            [str(ghdl), '-r', '--std=08', 'tb_ahb_stalled_single',
             '-gWRITE_CASE=false', '-gHOLD_CASE=true', '-gNO_ACK_CASE=false',
             '--assert-level=error', '--stop-time=100ns'],
        ]
        for argv in commands:
            result = subprocess.run(argv, cwd=scratch, capture_output=True, text=True, timeout=30)
            calls.append({'argv': argv, 'returncode': result.returncode,
                          'stdout': result.stdout, 'stderr': result.stderr})
            if result.returncode:
                break
        artifacts = {str(path.relative_to(scratch)): {'sha256': digest(path.read_bytes()),
                                                     'bytes': path.stat().st_size}
                     for path in sorted(scratch.rglob('*')) if path.is_file()}
    report = {
        'schema': 'wrapper-p0a-ahb-synthetic-single/v1',
        'evidence_class': 'executed_synthetic_selected_adapter',
        'protocol': 'AHB-Lite NONSEQ SINGLE to independent Wishbone sink',
        'topology': 'Single', 'language': 'VHDL-2008',
        'pins': pins, 'config': CONFIG, 'resource_gate': gate,
        'calls': calls, 'generated_artifact_sha256': artifacts,
        'expected_marker': MARKER,
        'result': 'pass' if len(calls) == 3 and all(c['returncode'] == 0 for c in calls)
                  and MARKER in calls[-1]['stdout'] else 'fail',
        'limit': 'one selected adapter read; no generated wrapper, real core, or general AHB support claim',
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.preflight:
        print(json.dumps(inputs()[0], sort_keys=True))
        return 0
    if args.report is None:
        parser.error('--report is required for an executable run')
    report = run(args.report.resolve())
    print(json.dumps({'result': report['result'], 'report': str(args.report.resolve())}))
    return 0 if report['result'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
