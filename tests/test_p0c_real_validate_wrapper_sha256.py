"""One pinned model-free existing-wrapper digest checkpoint."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / 'tests/fixtures/known_good/processorci_top.sv'
PINS = {
    'main.py': '65bdd7304600bafa41e1ca9c92de5aab83fd3d546fac4dfb90cbc272cc944c58',
    'core/hdl_process.py': 'b2fb1c8590b8269c84bbe366ccbce6aac965ac29250dd77888937fe9eee10c39',
    'internal/verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
    'internal/memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
    'internal/memory.hex': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
    'internal/soc_main.cpp': '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d',
    'internal/axi4_to_wishbone.sv': '2be27a74afcb64d0a150ff35c9b649f64c1219aa7a92dcbbb233d0516779c5e6',
    'internal/axi4lite_to_wishbone.sv': '0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238',
    'internal/ahblite_to_wishbone.sv': '3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d',
    'tests/fixtures/known_good/processorci_top.sv': '93ca9c121aa704727caa7d74fd4d17a59f424162f76efa31c37afa53f75d7a13',
}
VERILATOR_SHA = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
WRAPPER_SHA = PINS['tests/fixtures/known_good/processorci_top.sv']


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _preflight() -> None:
    for relative, expected in PINS.items():
        assert _sha(ROOT / relative) == expected, relative
    assert _sha(Path('/usr/bin/verilator')) == VERILATOR_SHA


def _argv(digest: str) -> list[str]:
    return [sys.executable, str(ROOT / 'main.py'), '--validate', '-p',
            'synthetic_known_good', '--wrapper-path', str(WRAPPER),
            '--validate-wrapper-sha256', digest, '--timeout', '90']


def _single_record(stdout: str) -> dict:
    rows = [line for line in stdout.splitlines() if line.strip()]
    assert len(rows) == 1, stdout
    return json.loads(rows[0])


def test_wrong_digest_rejects_before_any_hdl_launch(tmp_path: Path) -> None:
    # This negative check exercises the current preflight route. The full
    # historical source pins below belong to the separate opt-in real run.
    assert _sha(WRAPPER) == WRAPPER_SHA
    marker = tmp_path / 'verilator_was_launched'
    binary = tmp_path / 'verilator'
    binary.write_text('#!/bin/sh\ntouch "' + str(marker) + '"\nexit 99\n')
    binary.chmod(0o755)
    before = WRAPPER.read_bytes()
    result = subprocess.run(_argv('0' * 64), cwd=tmp_path,
                            env={**os.environ, 'PATH': str(tmp_path) + ':' + os.environ['PATH'],
                                 'TMPDIR': str(tmp_path)},
                            capture_output=True, text=True, timeout=20)
    record = _single_record(result.stdout)
    assert result.returncode == 1
    assert record['status'] == 'error' and record['stage'] == 'validate'
    assert 'SHA-256 mismatch before validation' in record['reason']
    assert record['command'] == []
    assert not marker.exists()
    assert not list(tmp_path.glob('processorci-validate-*'))
    assert WRAPPER.read_bytes() == before


def _scratch_bytes(root: Path) -> int:
    total = 0
    for path in root.rglob('*'):
        try:
            if path.is_file():
                total += path.stat().st_size
        except FileNotFoundError:
            pass  # The validator deletes its private build directory on exit.
    return total


@pytest.mark.skipif(os.environ.get('RUN_P0C_REAL_WRAPPER_PIN') != '1',
                    reason='one resource-gated Verilator build and run')
def test_matching_digest_passes_one_model_free_run(tmp_path: Path) -> None:
    _preflight()
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    before = WRAPPER.read_bytes()
    argv = _argv(WRAPPER_SHA)
    metric = tmp_path / 'time.txt'
    stdout_file = tmp_path / 'stdout.txt'
    stderr_file = tmp_path / 'stderr.txt'
    env = {**os.environ, 'TMPDIR': str(tmp_path), 'MAKEFLAGS': '-j1'}
    start = time.monotonic()
    with stdout_file.open('w') as output, stderr_file.open('w') as errors:
        process = subprocess.Popen(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                    '-o', str(metric), *argv],
                                   cwd=tmp_path, env=env, stdout=output, stderr=errors,
                                   text=True)
        peak_scratch = 0
        while process.poll() is None:
            peak_scratch = max(peak_scratch, _scratch_bytes(tmp_path))
            time.sleep(0.05)
            if time.monotonic() - start > 120:
                process.kill()
                process.wait(timeout=5)
                raise AssertionError('bounded model-free run exceeded 120 seconds')
    peak_scratch = max(peak_scratch, _scratch_bytes(tmp_path))
    stdout, stderr = stdout_file.read_text(), stderr_file.read_text()
    record = _single_record(stdout)
    receipt = {
        'foundation': '9b5c5bd', 'source_pins': PINS,
        'verilator_sha256': VERILATOR_SHA, 'argv': argv,
        'returncode': process.returncode, 'result': record,
        'stderr': stderr, 'time': metric.read_text(),
        'peak_scratch_bytes': peak_scratch,
        'wrapper_bytes_unchanged': WRAPPER.read_bytes() == before,
    }
    if os.environ.get('P0C_REAL_WRAPPER_PIN_RECEIPT'):
        Path(os.environ['P0C_REAL_WRAPPER_PIN_RECEIPT']).write_text(
            json.dumps(receipt, indent=2) + '\n')
    assert process.returncode == 0, (record, stderr)
    assert record['status'] == 'pass' and record['stage'] == 'runtime'
    assert record['signature_found'] is True and record['smoke_only'] is True
    assert record['directed_validation']['status'] == 'unknown'
    assert receipt['wrapper_bytes_unchanged']
