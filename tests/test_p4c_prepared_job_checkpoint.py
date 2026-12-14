"""Check the executed F03x final job against the captured frozen API shape."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from scripts.cfg02_klessydra_main_job_probe import _run_case


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
FIXTURE = ROOT / 'tests/fixtures/p4c_f03x_prepared_job_20261214.json'
BASELINE = ROOT / 'docs/legacy-wrapper-effective-input-baseline.json'
IBEX_EXECUTED = ROOT / 'docs/cfg02-wrapper-ibex-main-actual-job.json'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized_frozen_argv(argv: list[str]) -> list[str]:
    substitutions = (
        (str(BENCH / 'cores/F03x'), '{PREPARED_SOURCE_ROOT}'),
        (str(BENCH / 'overlay/F03x/wrappers/F03x.vhd'), '{CANDIDATE_DIR}/F03x.vhd'),
        ('/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation',
         '{WRAPPER_ROOT}'),
    )
    normalized = []
    for token in argv:
        for before, after in substitutions:
            token = token.replace(before, after)
        if token not in ('--latches', '-DPIPELINED_WISHBONE'):
            normalized.append(token)
    return normalized


def test_executed_prepared_argv_has_only_two_reviewed_token_changes():
    receipt = json.loads(FIXTURE.read_text())
    baseline = json.loads(BASELINE.read_text())['configs']['F03x']
    assert receipt['foundation'] == 'e58a690ffedb97bb5a788ffbf6f10368ed9dded5'
    assert receipt['frozen_baseline_sha256'] == sha(BASELINE)
    assert baseline['commands_executed'] is False
    assert baseline['capture_result_status'] == 'captured_only_not_executed'
    assert receipt['config_sha256'] == baseline['config_sha256']
    assert receipt['source_revision'] == baseline['source_git_revision']
    assert receipt['ordered_source_paths'] == baseline['wrapper_selected_rtl']
    assert len(receipt['calls']) == len(baseline['commands_normalized']) == 3
    for old, executed in zip(baseline['commands_normalized'], receipt['calls']):
        assert old.count('--latches') == old.count('-DPIPELINED_WISHBONE') == 1
        assert executed['argv'] == normalized_frozen_argv(old)
        assert executed['cwd'] == '{BUILD_DIR}'
        assert executed['returncode'] == 0
    assert receipt['effective_vhdl_generic_map'] == {'PIPELINED_WISHBONE': True}
    assert receipt['harness_forwards_pipelined_true'] is True
    assert receipt['harness_has_dual_memory_ports'] is True
    assert receipt['status'] == 'pass' and receipt['stage'] == 'signature'
    assert receipt['signature_found'] is True and receipt['smoke_only'] is True


def test_prepared_source_bytes_are_a_pinned_patch_reconstruction(tmp_path: Path):
    receipt = json.loads(FIXTURE.read_text())
    source = BENCH / 'cores/F03x'
    config = BENCH / 'config/cores/F03x.json'
    assert sha(config) == receipt['config_sha256']
    historical_main = subprocess.run(
        ['git', 'show', f'{receipt["foundation"]}:main.py'], cwd=ROOT,
        capture_output=True, check=True,
    ).stdout
    assert hashlib.sha256(historical_main).hexdigest() == receipt['main_py_sha256']
    assert sha(ROOT / 'internal/memory.hex') == receipt['memory_image_sha256']
    assert sha(BENCH / 'overlay/F03x/wrappers/F03x.vhd') == receipt['wrapper_sha256']
    authored = json.loads(config.read_text())
    patch = BENCH / authored['patch']
    assert sha(patch) == receipt['patch_sha256']
    assert subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=source,
                          capture_output=True, text=True, check=True).stdout.strip() == receipt['source_revision']
    archive = subprocess.run(['git', 'archive', '--format=tar', receipt['source_revision']],
                             cwd=source, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(tmp_path, filter='data')
    assert {name: sha(tmp_path / name) for name in receipt['ordered_source_paths']} == (
        receipt['reconstructed_unpatched_source_sha256'])
    subprocess.run(['git', 'apply', str(patch)], cwd=tmp_path,
                   capture_output=True, check=True)
    assert {name: sha(tmp_path / name) for name in receipt['ordered_source_paths']} == (
        receipt['reconstructed_prepared_source_sha256'])


def test_saved_executed_sv_job_difference_classification():
    baseline = json.loads(BASELINE.read_text())['configs']['ibex']
    executed = json.loads(IBEX_EXECUTED.read_text())
    assert sha(IBEX_EXECUTED) == '0ca9bbd2779c4f5856c30bb1e8c1292ff49be1ebabb33e9e3a0e2978569226b4'
    assert baseline['commands_executed'] is False
    assert executed['config_sha256'] == baseline['config_sha256']
    assert executed['source_revision'] == baseline['source_git_revision']
    assert executed['preprocess_selected_sources'] == baseline['wrapper_selected_rtl']
    assert len(executed['selected_compile_sources']) == 65
    assert len(executed['discovered_compile_sources']) == 7
    assert executed['frozen_api_comparison']['first_base_order_difference_index'] == 30
    compile_argv = executed['final_calls'][0]['argv']
    frozen_argv = baseline['commands_normalized'][0]
    assert '-DPIPELINED_WISHBONE' in compile_argv and '-DPIPELINED_WISHBONE' in frozen_argv
    assert '-DENABLE_SECOND_MEMORY' in compile_argv and '-DENABLE_SECOND_MEMORY' not in frozen_argv
    assert '-DRVBENCH_DATA_MEM_WIDTH=32' in compile_argv
    assert '-I{SOURCE_ROOT}' in compile_argv
    assert '-I{OUTPUT_DIR}' in compile_argv
    assert [call['returncode'] for call in executed['final_calls']] == [0, 0]
    assert executed['result']['status'] == 'pass' and executed['result']['smoke_only'] is True


@pytest.mark.skipif(os.environ.get('RUN_P4C_F03X_PREPARED') != '1',
                    reason='one real GHDL job requires the shared Wrapper HDL slot')
def test_one_live_prepared_f03x_job_matches_checkpoint(tmp_path: Path):
    receipt = json.loads(FIXTURE.read_text())
    config_path = BENCH / 'config/cores/F03x.json'
    authored = json.loads(config_path.read_text())
    source_checkout = BENCH / 'cores/F03x'
    assert sha(config_path) == receipt['config_sha256']
    assert sha(BENCH / 'overlay/F03x/wrappers/F03x.vhd') == receipt['wrapper_sha256']
    assert sha(BENCH / authored['patch']) == receipt['patch_sha256']
    assert sha(ROOT / 'main.py') == receipt['main_py_sha256']
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert subprocess.run(['ghdl', '--version'], capture_output=True,
                          text=True, check=True).stdout.splitlines()[0] == receipt['tool']
    assert sha(Path('/usr/bin/ghdl')) == receipt['ghdl_binary_sha256']
    source = tmp_path / 'F03x/source'
    source.mkdir(parents=True)
    archive = subprocess.run(['git', 'archive', '--format=tar', receipt['source_revision']],
                             cwd=source_checkout, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(source, filter='data')
    subprocess.run(['git', 'init', '-q'], cwd=source, capture_output=True, check=True)
    execution_config = dict(authored, patch=str(BENCH / authored['patch']))
    config_dir = tmp_path / 'F03x/config'
    config_dir.mkdir()
    (config_dir / 'F03x.json').write_text(json.dumps(execution_config))
    actual = _run_case(BENCH.parent, 'F03x', tmp_path)
    assert sha(config_path) == receipt['config_sha256']
    assert actual['rendered_wrapper_sha256'] == receipt['wrapper_sha256']
    assert actual['harness_sha256'] == receipt['harness_sha256']
    assert (actual['status'], actual['stage'], actual['signature_found'], actual['smoke_only']) == (
        receipt['status'], receipt['stage'], receipt['signature_found'], receipt['smoke_only'])
    for saved, live in zip(receipt['calls'], actual['calls'], strict=True):
        tokens = [re.sub(r'.*/source/(?=klessydra-f0-3th/)',
                         '{PREPARED_SOURCE_ROOT}/', token) for token in live['argv']]
        tokens = [re.sub(r'.*/\.wrapper-candidate-[^/]+/F03x\.vhd$',
                         '{CANDIDATE_DIR}/F03x.vhd', token) for token in tokens]
        assert tokens == saved['argv']
        assert live['cwd'] == saved['cwd']
        assert live['returncode'] == saved['returncode']
