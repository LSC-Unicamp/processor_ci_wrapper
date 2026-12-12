"""Bounded selected-Ibex public failure after rendering, before promotion."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from core import hdl_process  # noqa: E402

BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
CONFIG = BENCH / 'config/cores/ibex.json'
SOURCE = BENCH / 'cores/ibex'
OVERLAY = BENCH / 'overlay/ibex/wrappers/ibex.sv'
CONFIG_SHA = '4bd90ca5fcb2b824fa41ce89616d113f8dcf261daa4e0c873edca06c55b12216'
OVERLAY_SHA = '795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021'
SOURCE_REV = '19592a1fc7ba7e85427906cd4d86b8356b91a45d'
VERILATOR_SHA = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
INJECTED_FAILURE = 'injected final validation failure after Ibex render'


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pinned_inputs() -> tuple[list[str], dict]:
    assert digest(CONFIG) == CONFIG_SHA
    assert digest(OVERLAY) == OVERLAY_SHA
    assert digest(Path('/usr/bin/verilator')) == VERILATOR_SHA
    revision = subprocess.check_output(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'], text=True).strip()
    assert revision == SOURCE_REV
    config = json.loads(CONFIG.read_text())
    prior = json.loads((ROOT / 'docs/cfg02-wrapper-ibex-main-actual-job.json').read_text())
    repeated = json.loads((ROOT / 'docs/p2c-ibex-public-repeat-checkpoint.json').read_text())
    selected = config['files']
    assert selected == prior['base_files'] and len(selected) == 58
    assert set(selected).issubset(prior['selected_compile_sources'])
    assert len(prior['selected_compile_sources']) == 65
    assert {name: digest(SOURCE / name) for name in selected} == repeated['source_pins']['selected_sources']
    closure = prior['selected_compile_sources']
    hashes = {name: digest(SOURCE / name) for name in closure}
    return closure, {'config': digest(CONFIG), 'overlay': digest(OVERLAY),
                     'source_revision': revision, 'ordered_source_hashes': hashes}


@pytest.mark.skipif(os.environ.get('RUN_P0C_IBEX_FAILURE') != '1',
                    reason='one resource-gated real Verilator preprocess pass')
def test_public_ibex_failure_preserves_canonical_inputs_and_known_good(tmp_path: Path) -> None:
    closure, before = pinned_inputs()
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3

    build, output, intercept = (tmp_path / name for name in ('build', 'output', 'intercept'))
    for directory in (build, output, intercept):
        directory.mkdir()
    destination = output / 'ibex.sv'
    destination.write_bytes(OVERLAY.read_bytes() + b'\n// preserved prior accepted output\n')
    destination_before = digest(destination)
    log_path = tmp_path / 'preprocess_argv.jsonl'
    shim = intercept / 'verilator'
    shim.write_text('#!/usr/bin/python3\nimport json, os, sys\n'
                    'with open(os.environ["P0C_IBEX_PREPROCESS_LOG"], "a") as log:\n'
                    '    log.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                    'os.execv("/usr/bin/verilator", ["/usr/bin/verilator", *sys.argv[1:]])\n')
    shim.chmod(0o755)
    captured = []

    def fail_final_validation(processor, files, flags, candidate_dir, **kwargs):
        candidate = Path(candidate_dir) / 'ibex.sv'
        captured.append({'processor': processor, 'files': list(files),
                         'include_flags': list(flags), 'extra_flags': kwargs['extra_flags'],
                         'candidate_sha256': digest(candidate),
                         'candidate_path': str(candidate),
                         'candidate_is_private': candidate.parent != output})
        raise RuntimeError(INJECTED_FAILURE)

    outcome = {'foundation': 'afe73be', 'before': before,
               'destination_before': destination_before, 'validator_calls': captured}
    try:
        with mock.patch.object(main, 'BUILD_DIR', str(build)), \
                mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
                mock.patch.object(main, 'simulate_to_check', side_effect=fail_final_validation), \
                mock.patch.dict(os.environ, {
                    'PATH': str(intercept) + os.pathsep + os.environ['PATH'],
                    'P0C_IBEX_PREPROCESS_LOG': str(log_path),
                }):
            with pytest.raises(RuntimeError, match=INJECTED_FAILURE):
                main.build_wrapper(str(CONFIG.parent), 'ibex', 0, 'unused', str(SOURCE),
                                   str(output), False, False, sv_overlay=str(OVERLAY))
    finally:
        outcome['after'] = {'config': digest(CONFIG), 'overlay': digest(OVERLAY),
                            'ordered_source_hashes': {name: digest(SOURCE / name) for name in closure}}
        outcome['destination_after'] = digest(destination)
        outcome['preprocess_argv'] = [json.loads(row) for row in log_path.read_text().splitlines()] if log_path.exists() else []
        outcome['staging_remaining'] = [str(path) for path in output.parent.glob('.wrapper-candidate-*')]
        report = os.environ.get('P0C_IBEX_FAILURE_REPORT')
        if report:
            Path(report).write_text(json.dumps(outcome, indent=2) + '\n')

    assert len(captured) == 1
    assert captured[0]['processor'] == 'ibex'
    assert captured[0]['candidate_sha256'] == OVERLAY_SHA
    assert captured[0]['candidate_is_private']
    assert [str(SOURCE / name) for name in closure] == captured[0]['files']
    assert outcome['after']['config'] == before['config']
    assert outcome['after']['overlay'] == before['overlay']
    assert outcome['after']['ordered_source_hashes'] == before['ordered_source_hashes']
    assert outcome['destination_after'] == destination_before
    assert len(outcome['preprocess_argv']) == 1
    assert outcome['preprocess_argv'][0][0] == '-E'
    assert not outcome['staging_remaining']
