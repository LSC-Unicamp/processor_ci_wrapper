"""New execution of frozen NEORV32 inputs; never relabel the capture as executed."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = BENCH / 'cores/neorv32'
FROZEN = ROOT / 'docs/legacy-wrapper-effective-input-baseline.json'
SELECTED_RECEIPT = ROOT / 'docs/p4c-neorv32-selected-effective-job-2026-12-12.json'
OLD_COMMIT = '08a375a01f5bae55442b28b098823535ec9d739f'
SOURCE_REV = '352535060d629fe2d268020e85b7959b83774581'
FROZEN_SHA = 'b0695f1272aa00d13c94a682bea410d2b6e2cda9dcb62a9af1229e7b3df04567'
SELECTED_SHA = '529f43df55aa0d394a12eefacd483e8874be3dc66c1e2b08a37e51d572d2f011'
OLD_CONFIG_SHA = 'ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87'
OVERLAY_SHA = '6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b'
GHDL_SHA = '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d'
RECONSTRUCTION = ROOT / 'docs/p4c-neorv32-old-job-reconstruction-2026-12-12.json'
RECONSTRUCTION_SHA = '8d5ddc4c609cd5fc91cd32622e4d8fd67b24c3eaa0e9050dd5acae6da797e51a'
OLD_BLOBS = {
    'core/hdl_process.py': '42135552e5facadda0e99bc28ebca72b8125f0b12d7a5ff0a233ca9988bf5c89',
    'core/__init__.py': '209efe7eb2e8b47f91b57ab1e1f8927c34e4e53688f81b6a177443d33b66d055',
    'internal/memory.vhd': 'a476936d633c9620468a414ad440c6e051dfb06aa87578e05e0bc150d60e783d',
    'internal/memory.hex': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
    'internal/verification_top.vhd': '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc',
    'internal/verification_tb.vhd': '953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5',
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _preflight() -> dict:
    assert _sha(FROZEN) == FROZEN_SHA
    assert _sha(SELECTED_RECEIPT) == SELECTED_SHA
    assert _sha(BENCH / 'tests/fixtures/neorv32-pre-selection-known-bad.json') == OLD_CONFIG_SHA
    assert _sha(BENCH / 'overlay/neorv32/wrappers/neorv32.vhd') == OVERLAY_SHA
    assert _sha(Path('/usr/bin/ghdl')) == GHDL_SHA
    old = json.loads(FROZEN.read_text())
    selected = json.loads(SELECTED_RECEIPT.read_text())
    row = old['configs']['neorv32']
    assert old['wrapper_commit'] == OLD_COMMIT
    assert row['commands_executed'] is False
    assert row['capture_result_status'] == 'captured_only_not_executed'
    assert row['config_sha256'] == OLD_CONFIG_SHA
    assert row['source_git_revision'] == SOURCE_REV
    assert row['interface'] == {'bus_type': 'Custom', 'memory_interface': 'Dual'}
    assert row['two_memory'] is False
    assert row['wrapper_artifact'] == str(BENCH / 'overlay/neorv32/wrappers/neorv32.vhd')
    assert len(row['wrapper_selected_rtl']) == 20
    assert len(row['commands_normalized']) == 3
    assert selected['returncode'] == 0
    assert len(selected['stages']) == 4
    assert all(stage['returncode'] == 0 for stage in selected['stages'])
    revision = subprocess.run(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert revision == SOURCE_REV
    assert [str(SOURCE / rel) for rel in row['wrapper_selected_rtl']] == [
        item['path'] for item in selected['source_files']]
    assert all(_sha(Path(item['path'])) == item['sha256'] for item in selected['source_files'])
    for relative, digest in OLD_BLOBS.items():
        data = subprocess.run(['git', '-C', str(ROOT), 'show', f'{OLD_COMMIT}:{relative}'],
                              capture_output=True, check=True).stdout
        assert hashlib.sha256(data).hexdigest() == digest
    return row


def test_frozen_job_is_captured_only_and_reconstructible_from_pins():
    row = _preflight()
    assert row['commands_normalized'][0][3] == '--work=work'
    assert row['vhdl_generic_map'] is None
    assert row['connections'] == '<omitted>'


def test_saved_new_execution_stops_at_exact_library_mismatch():
    assert _sha(RECONSTRUCTION) == RECONSTRUCTION_SHA
    record = json.loads(RECONSTRUCTION.read_text())
    assert record['scope'] == 'new reconstruction, not the frozen executed job'
    assert record['old_wrapper_commit'] == OLD_COMMIT
    assert record['frozen_capture_sha256'] == FROZEN_SHA
    assert record['selected_executed_receipt_sha256'] == SELECTED_SHA
    assert record['outer_returncode'] == 0
    assert [stage['returncode'] for stage in record['stages']] == [0, 1]
    assert record['result']['status'] == 'compile_error'
    assert record['result']['stage'] == 'compile'
    first = record['stages'][1]['stderr']
    assert 'neorv32_cpu_decompressor.vhd:18:9:error: cannot find resource library "neorv32"' in first
    assert record['result']['reason'] == first.strip()


RUNNER = r'''import hashlib
import json
import pathlib
import sys
from core import hdl_process as h

job = json.loads(pathlib.Path(sys.argv[1]).read_text())
path = pathlib.Path(sys.argv[2])
old_run = h._run_capture
stages = []

def capture(argv, cwd, env=None, timeout=None):
    inputs = []
    for token in argv:
        source = pathlib.Path(token)
        if source.suffix.lower() in ('.vhd', '.vhdl') and source.is_file():
            inputs.append({'path': str(source.resolve()),
                           'sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
    result = old_run(argv, cwd, env=env, timeout=timeout)
    stages.append({'argv': argv, 'returncode': result.returncode,
                   'input_files': inputs, 'stdout': result.stdout,
                   'stderr': result.stderr})
    path.write_text(json.dumps({'stages': stages}, indent=2) + '\n')
    return result

h._run_capture = capture
result = h.validate_wrapper_simulation(
    'neorv32', job['sources'], [], extra_flags=[],
    wrapper_path=job['wrapper'], build_dir=job['build'],
    second_memory=True, is_vhdl=True, simulation_cycles=4000,
    vhdl_work_library=None,
)
path.write_text(json.dumps({'stages': stages, 'result': result}, indent=2) + '\n')
'''


def _normalized(argv: list[str], old_root: Path, build: Path) -> list[str]:
    original_memory = '/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation/internal/memory.vhd'
    return [token.replace(str(build), '{BUILD_DIR}')
            .replace(str(old_root / 'internal/memory.vhd'), original_memory)
            for token in argv]


@pytest.mark.skipif(os.environ.get('RUN_P4C_NEORV32_RECONSTRUCTION') != '1',
                    reason='one GHDL reconstruction requires the shared Wrapper slot')
def test_new_execution_of_frozen_job_inputs_once(tmp_path: Path):
    row = _preflight()
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    archive = subprocess.run(['git', '-C', str(ROOT), 'archive', '--format=tar', OLD_COMMIT],
                             capture_output=True, check=True).stdout
    old_root = tmp_path / 'old_wrapper'
    old_root.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(old_root, filter='data')
    for relative, digest in OLD_BLOBS.items():
        assert _sha(old_root / relative) == digest
    build = tmp_path / 'build'
    job = {'sources': [str(SOURCE / rel) for rel in row['wrapper_selected_rtl']],
           'wrapper': row['wrapper_artifact'], 'build': str(build)}
    job_path = tmp_path / 'job.json'
    job_path.write_text(json.dumps(job))
    runner = tmp_path / 'runner.py'
    runner.write_text(RUNNER)
    private = tmp_path / 'reconstruction.json'
    metric = tmp_path / 'time.txt'
    env = dict(os.environ, PYTHONPATH=str(old_root))
    result = subprocess.run(
        ['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M', '-o', str(metric),
         sys.executable, str(runner), str(job_path), str(private)],
        cwd=old_root, env=env, capture_output=True, text=True, timeout=90,
    )
    record = json.loads(private.read_text()) if private.is_file() else {}
    record.update({'scope': 'new reconstruction, not the frozen executed job',
                   'old_wrapper_commit': OLD_COMMIT, 'frozen_capture_sha256': FROZEN_SHA,
                   'selected_executed_receipt_sha256': SELECTED_SHA,
                   'old_config_sha256': OLD_CONFIG_SHA,
                   'overlay_sha256': OVERLAY_SHA,
                   'source_revision': SOURCE_REV, 'old_source_pins': OLD_BLOBS,
                   'outer_returncode': result.returncode,
                   'outer_stdout': result.stdout, 'outer_stderr': result.stderr,
                   'time': metric.read_text(),
                   'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())})
    (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
    assert result.returncode == 0, result.stderr
    assert record['stages'], 'no GHDL command was executed'
    expected = row['commands_normalized']
    for index, stage in enumerate(record['stages']):
        assert _normalized(stage['argv'], old_root, build) == expected[index]
    assert record['result']['status'] != 'pass', record['result']
