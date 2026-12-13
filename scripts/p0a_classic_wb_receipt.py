"""Run one pinned classic Wishbone directed fixture with real Verilator."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.directed_workload import WORKLOAD_ID  # noqa: E402
from core.hdl_process import validate_wrapper_simulation  # noqa: E402


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resource_gate() -> dict:
    mem = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
               if line.startswith('MemAvailable:'))
    free = shutil.disk_usage('/tmp').free
    if mem < 12 * 1024 * 1024 or free < 4 * 1024**3:
        raise RuntimeError(f'resource gate: MemAvailable={mem} KiB, /tmp free={free}')
    return {'mem_available_kib': mem, 'tmp_free_bytes': free}


def run(output: Path) -> dict:
    tool = Path(shutil.which('verilator') or '')
    if not tool.is_file():
        raise RuntimeError('Verilator unavailable')
    fixture = ROOT / 'tests/fixtures/directed_workload/processorci_top.sv'
    inputs = [fixture, ROOT / 'core/hdl_process.py', ROOT / 'core/directed_workload.py',
              ROOT / 'internal/soc_main.cpp', ROOT / 'internal/memory.sv',
              ROOT / 'internal/memory.hex']
    before = {str(path.relative_to(ROOT)): digest(path) for path in inputs}
    gate = resource_gate()
    with tempfile.TemporaryDirectory(prefix='p0a-classic-wb-') as temp:
        scratch = Path(temp)
        shim_bin = scratch / 'bin'
        shim_bin.mkdir()
        argv_log = scratch / 'verilator-argv.jsonl'
        shim = shim_bin / 'verilator'
        shim.write_text(
            '#!' + sys.executable + '\n'
            'import json, os, sys\n'
            "with open(os.environ['P0A_VERILATOR_ARGV'], 'a') as stream:\n"
            "    stream.write(json.dumps({'argv': sys.argv, 'cwd': os.getcwd()}) + '\\n')\n"
            "os.execv(os.environ['P0A_REAL_VERILATOR'], [os.environ['P0A_REAL_VERILATOR'], *sys.argv[1:]])\n"
        )
        shim.chmod(0o755)
        old_path = os.environ.get('PATH', '')
        os.environ['PATH'] = str(shim_bin) + os.pathsep + old_path
        os.environ['P0A_VERILATOR_ARGV'] = str(argv_log)
        os.environ['P0A_REAL_VERILATOR'] = str(tool)
        start = time.monotonic()
        try:
            result = validate_wrapper_simulation(
                'p0a_classic_directed', [], [],
                wrapper_path=fixture,
                build_dir=scratch / 'build',
                simulation_cycles=40,
                directed_workload=WORKLOAD_ID,
                timeout=110,
            )
        finally:
            os.environ['PATH'] = old_path
            os.environ.pop('P0A_VERILATOR_ARGV', None)
            os.environ.pop('P0A_REAL_VERILATOR', None)
        elapsed = round(time.monotonic() - start, 3)
        argv = [json.loads(line) for line in argv_log.read_text().splitlines()] if argv_log.exists() else []
        outputs = {}
        for path in sorted((scratch / 'build').rglob('*')):
            if path.is_file() and (path.suffix in {'.sv', '.vcd'} or path.name == 'Vverification_top'):
                outputs[str(path.relative_to(scratch))] = {'sha256': digest(path), 'bytes': path.stat().st_size}
        after = {str(path.relative_to(ROOT)): digest(path) for path in inputs}
        report = {
            'schema': 'wrapper-p0a-classic-wb-directed/v1',
            'evidence_class': 'executed_synthetic_directed',
            'selection': 'explicit synthetic fixture; no generated wrapper',
            'profile': 'classic non-pipelined Wishbone; one core bus',
            'source_sha256_before': before,
            'source_sha256_after': after,
            'tool': {'path': str(tool), 'sha256': digest(tool)},
            'resource_gate': gate,
            'effective_verilator_argv': argv,
            'effective_run_argv': result.get('command'),
            'generated_artifact_sha256': outputs,
            'elapsed_s': elapsed,
            'result': result,
            'qualification': 'directed synthetic classic WB fixture only; not real-core ISA or general protocol',
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    report = run(args.report.resolve())
    result = report['result']
    print(json.dumps({'status': result.get('status'),
                      'directed': (result.get('directed_validation') or {}).get('status'),
                      'report': str(args.report.resolve())}))
    return 0 if result.get('status') == 'pass' and result.get('stage') == 'directed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
