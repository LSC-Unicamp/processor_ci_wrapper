"""One source-pinned strict CV32E40S compile, then runtime if supported."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

from core import hdl_process

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import cv32e40s_arch_differential as prior
import test_p1d_real_core_load_store_pair as pair
from scripts.qualification.support.cv32_strict_overlay_candidate import strict_overlay_candidate


BENCH = pair.BENCH
SELECTED_BENCH_HEAD = '218473a77b9b0baeadc6166145465ab6386afa2c'
SELECTED_IMAGE_SHA = 'c5769a92f0ef6ae77dfc1ea1ab242c761fb3e1d9dbbacb72842ba64205b10de3'
SELECTED_TOP_SHA = '4eac913eb71c95f40e12a9d8bada610b9a523c3d01d9a8242c8d5f8d268097e1'
SELECTED_CPP_SHA = '6d323260e55732058ce928935561a08a9bd044259331e36c21551c0521200af6'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.skipif(os.environ.get('RUN_P1D_STRICT_CV') != '1',
                    reason='one bounded selected real-core Verilator job')
def test_selected_cv_strict_compile_then_three_events(tmp_path: Path):
    candidate_mode = os.environ.get('P1D_STRICT_CV_CANDIDATE') == '1'
    root = Path(os.environ.get('P1D_STRICT_CV_ROOT', tmp_path))
    root.mkdir(parents=True, exist_ok=True)
    gate = pair.resource_gate()
    head = prior.git(BENCH, 'rev-parse', 'HEAD').decode().strip()
    if not candidate_mode:
        assert head == SELECTED_BENCH_HEAD
    original_verify = prior.verify_pins

    def verify_selected(actual: dict, expected: dict = prior.PINS) -> None:
        original_verify(actual, dict(expected, rv_bench_revision=head))

    with mock.patch.object(prior, 'verify_pins', side_effect=verify_selected):
        pins, wrappers, _, top, _, _, _ = prior.preflight()
    wrapper_bytes = wrappers['C']
    assert prior.sha(wrapper_bytes) == prior.PINS['reference_wrapper_sha256']
    if candidate_mode:
        snapshot = Path('/tmp/p1d-cv-selected-input-snapshot-1213')
        assert sha(snapshot / 'cv32e40s.sv') == prior.PINS['reference_wrapper_sha256']
        assert sha(snapshot / 'cv32e40s.json') == prior.PINS['config_sha256']
        wrapper_bytes = strict_overlay_candidate(wrapper_bytes, ['-DENABLE_SECOND_MEMORY'])
    else:
        assert sha(BENCH / prior.OLD_PATH) == prior.PINS['reference_wrapper_sha256']
    assert hashlib.sha256(top.encode()).hexdigest() == SELECTED_TOP_SHA
    assert hashlib.sha256(pair.CV_CPP.encode()).hexdigest() == SELECTED_CPP_SHA

    config = json.loads(prior.CONFIG.read_text())
    assert config.get('extra_flags') == []
    assert not config.get('simulation_extra_flags')
    relative_sources = config.get('sim_files') or config['files']
    sources = [prior.CORE / name for name in relative_sources]
    source_hashes = {str(path.relative_to(prior.CORE)): sha(path) for path in sources}
    includes = [f'-I{prior.CORE}'] + [f'-I{prior.CORE / name}' for name in config['include_dirs']]
    internal = root / 'internal'
    shutil.copytree(prior.INTERNAL, internal)
    image = [0] * 131072
    image[:len(pair.PROGRAM)] = pair.PROGRAM
    image[0x100 // 4] = pair.VALUE
    memory_file = internal / 'memory.hex'
    memory_file.write_text(''.join(f'{word:08x}\n' for word in image))
    assert sha(memory_file) == SELECTED_IMAGE_SHA
    (internal / 'verification_top.sv').write_text(top)
    (internal / 'soc_main.cpp').write_text(pair.CV_CPP)
    wrapper = root / 'cv32e40s.sv'
    wrapper.write_bytes(wrapper_bytes)
    record = {
        'schema': 'p1d-selected-cv-strict/v1', 'foundation': 'c0852ea',
        'status': 'unsupported', 'resource_gate': gate,
        'pins': dict(pins, rv_bench_revision=head),
        'selected_source_hashes': source_hashes,
        'wrapper_sha256': sha(wrapper), 'image_sha256': sha(memory_file),
        'candidate_mode': candidate_mode,
        'selected_outer_revision': SELECTED_BENCH_HEAD,
        'observed_outer_revision': head,
        'outer_revision_drift': head != SELECTED_BENCH_HEAD,
        'top_sha256': sha(internal / 'verification_top.sv'),
        'cpp_sha256': sha(internal / 'soc_main.cpp'), 'calls': [],
    }
    (root / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')

    def capture(argv, cwd, env=None, timeout=None):
        index = len(record['calls']) + 1
        metric = root / f'call-{index}.time'
        command = [str(part) for part in argv]
        result = subprocess.run(
            ['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M', '-o', str(metric),
             *command], cwd=cwd, env=env, timeout=timeout,
            text=True, capture_output=True,
        )
        (root / f'call-{index}.stdout').write_text(result.stdout)
        (root / f'call-{index}.stderr').write_text(result.stderr)
        record['calls'].append({
            'argv': command, 'cwd': str(cwd), 'timeout': timeout,
            'returncode': result.returncode,
            'stdout_sha256': hashlib.sha256(result.stdout.encode()).hexdigest(),
            'stderr_sha256': hashlib.sha256(result.stderr.encode()).hexdigest(),
            'time': metric.read_text().strip(),
        })
        return subprocess.CompletedProcess(argv, result.returncode, result.stdout, result.stderr)

    with mock.patch.object(hdl_process, 'INTERNAL_DIR', str(internal)), \
            mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
        outcome = hdl_process.validate_wrapper_simulation(
            'cv32e40s', [str(path) for path in sources], includes,
            wrapper_path=wrapper, config_path=prior.CONFIG, build_dir=root / 'build',
            second_memory=True, memory_file=memory_file, simulation_cycles=4000,
            timeout=120, simulation_mode='strict', extra_flags=[],
        )
    assert {str(path.relative_to(prior.CORE)): sha(path) for path in sources} == source_hashes
    assert sha(wrapper) == record['wrapper_sha256']
    assert sha(memory_file) == SELECTED_IMAGE_SHA
    first_stderr = (root / 'call-1.stderr').read_text()
    record.update(status=outcome['status'], stage=outcome['stage'],
                  reason=outcome['reason'],
                  first_compiler_diagnostic=next((line for line in first_stderr.splitlines()
                                                  if line.strip()), None),
                  scratch_bytes=sum(path.stat().st_size for path in root.rglob('*') if path.is_file()))
    compile_argv = record['calls'][0]['argv']
    assert compile_argv.count('-DENABLE_SECOND_MEMORY') == 1
    assert '--no-assert' not in compile_argv
    assert '--bbox-unsup' not in compile_argv
    assert not any(flag.startswith('-Wno-') for flag in compile_argv)
    assert not any(flag in compile_argv for flag in
                   ('-DSYNTHESIS', '-DSYNTH', '-DEN_EXCEPT', '-DEN_RVZICSR'))
    if outcome['status'] == 'compile_error':
        record['classification'] = 'strict compile blocked before runtime'
    else:
        stdout = (root / 'call-2.stdout').read_text() if len(record['calls']) == 2 else ''
        events = []
        for line in stdout.splitlines():
            if line.startswith('P1D_EVENT:'):
                kind, addr, value, cycle = line.split(':', 1)[1].split(',')
                events.append({'kind': 'write' if kind == '1' else 'read',
                               'address': int(addr, 16), 'value': int(value, 16),
                               'cycle': int(cycle)})
        record.update(events=events, first_mismatch=pair.mismatch(events),
                      completion='P1D_COMPLETE:00000005' in stdout)
    (root / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
    if outcome['status'] == 'compile_error':
        assert len(record['calls']) == 1
    else:
        assert outcome['status'] == 'pass'
        assert record['first_mismatch'] is None and record['completion']
