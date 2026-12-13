"""Opt-in, real two-job reproducibility check for the pinned Ibex SV overlay.

Run with P2C_IBEX_REAL_REPEAT=1. Each job uses a separate build/output root.
The public overlay route performs real preprocessing and its model-free
Verilator validator before promoting the candidate.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from core import hdl_process  # noqa: E402


BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
CONFIG = BENCH / 'config/cores/ibex.json'
SOURCE = BENCH / 'cores/ibex'
OVERLAY = BENCH / 'overlay/ibex/wrappers/ibex.sv'
CONFIG_SHA256 = '4bd90ca5fcb2b824fa41ce89616d113f8dcf261daa4e0c873edca06c55b12216'
OVERLAY_SHA256 = '7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627'
HISTORICAL_OVERLAY_SHA256 = '795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021'
SOURCE_REVISION = '19592a1fc7ba7e85427906cd4d86b8356b91a45d'
VERILATOR_VERSION = 'Verilator 5.054 2026-11-01 rev v5.054'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pins():
    config = json.loads(CONFIG.read_text())
    selected = config['files']
    if (digest(CONFIG) != CONFIG_SHA256 or digest(OVERLAY) != OVERLAY_SHA256 or
            subprocess.check_output(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'], text=True).strip()
            != SOURCE_REVISION or
            subprocess.check_output(['verilator', '--version'], text=True).strip()
            != VERILATOR_VERSION or len(selected) != 58 or len(set(selected)) != 58):
        raise AssertionError('Pinned Ibex config, overlay, source revision, tool or selection drifted')
    source_hashes = {name: digest(SOURCE / name) for name in selected}
    return {'config': digest(CONFIG), 'overlay': digest(OVERLAY),
            'selected_sources': source_hashes}


def test_saved_repeat_checkpoint_preserves_historical_selected_bytes():
    saved = json.loads((ROOT / 'docs/p2c-ibex-public-repeat-checkpoint.json').read_text())
    current = pins()
    assert digest(ROOT / 'tests/fixtures/p1b_ibex_original_overlay.sv') == HISTORICAL_OVERLAY_SHA256
    assert saved['source_pins']['overlay'] == HISTORICAL_OVERLAY_SHA256
    assert current['config'] == saved['source_pins']['config']
    assert current['selected_sources'] == saved['source_pins']['selected_sources']
    assert len(saved['source_pins']['selected_sources']) == 58
    assert saved['equal'] is True and len(saved['jobs']) == 2
    for job in saved['jobs']:
        assert job['candidate_sha256'] == HISTORICAL_OVERLAY_SHA256
        assert job['validator']['status'] == 'pass'
        assert job['validator']['stage'] == 'runtime'
        assert job['validator']['signature_found'] is True


def normalized_argv(argv, root):
    return [re.sub(r'\.wrapper-candidate-[^/]+', '.wrapper-candidate-{ID}',
                   str(arg).replace(str(root), '{JOB}')) for arg in argv]


def run_once(root):
    build = root / 'build'
    output = root / 'output'
    build.mkdir()
    output.mkdir()
    captured = []
    results = []
    original_capture = hdl_process._run_capture
    original_validate = hdl_process.validate_wrapper_simulation

    def observe_command(cmd, cwd, **kwargs):
        result = original_capture(cmd, cwd, **kwargs)
        captured.append({'argv': list(map(str, cmd)),
                         'normalized_argv': normalized_argv(cmd, root),
                         'returncode': result.returncode,
                         'cwd': str(cwd)})
        return result

    def observe_validation(**kwargs):
        kwargs['timeout'] = 120
        result = original_validate(**kwargs)
        results.append(result)
        return result

    started = time.monotonic()
    with mock.patch.object(main, 'BUILD_DIR', str(build)), \
         mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
         mock.patch.object(hdl_process, '_run_capture', side_effect=observe_command), \
         mock.patch.object(hdl_process, 'validate_wrapper_simulation', side_effect=observe_validation):
        main.build_wrapper(str(CONFIG.parent), 'ibex', 0, 'unused', str(SOURCE),
                           str(output), False, False, sv_overlay=str(OVERLAY))
    if len(results) != 1 or len(captured) != 2:
        raise AssertionError('Expected exactly one model-free validation compile and runtime')
    result = results[0]
    if result['status'] != 'pass' or result['stage'] != 'runtime' or not result['signature_found']:
        raise AssertionError(f"Ibex validator did not pass: {result['status']} {result['stage']}")
    candidate = output / 'ibex.sv'
    if digest(candidate) != OVERLAY_SHA256:
        raise AssertionError('Promoted wrapper bytes differ from pinned known-good Ibex overlay')
    return {'candidate_sha256': digest(candidate),
            'elapsed_seconds': round(time.monotonic() - started, 3),
            'scratch_bytes': sum(path.stat().st_size for path in root.rglob('*') if path.is_file()),
            'validator': {
                'status': result['status'], 'stage': result['stage'],
                'signature_found': result['signature_found'],
                'smoke_only': result['smoke_only'], 'reason': result['reason'],
            }, 'commands': captured}


class IbexPublicRepeat(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('P2C_IBEX_REAL_REPEAT') == '1', 'real Verilator opt-in')
    def test_two_public_jobs(self):
        if int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                    if line.startswith('MemAvailable:'))) < 12 * 1024 * 1024:
            self.fail('Less than 12 GiB MemAvailable before launch')
        if shutil.disk_usage('/tmp').free < 4 * 1024**3:
            self.fail('Less than 4 GiB /tmp free before launch')
        before = pins()
        with tempfile.TemporaryDirectory(prefix='p2c-ibex-repeat-', dir='/tmp') as scratch:
            root = Path(scratch)
            jobs = []
            report = os.environ.get('P2C_IBEX_REPEAT_REPORT')
            result = {'source_pins': before, 'jobs': jobs}
            try:
                for index in range(2):
                    if int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                                if line.startswith('MemAvailable:'))) < 12 * 1024 * 1024:
                        self.fail('Less than 12 GiB MemAvailable before a serial job')
                    if shutil.disk_usage('/tmp').free < 4 * 1024**3:
                        self.fail('Less than 4 GiB /tmp free before a serial job')
                    job_root = root / f'job-{index}'
                    job_root.mkdir()
                    jobs.append(run_once(job_root))
                    self.assertEqual(pins(), before)
                comparable = lambda job: (job['candidate_sha256'], job['validator'],
                    [(entry['normalized_argv'], entry['returncode'],
                      Path(entry['cwd']).name) for entry in job['commands']])
                result['equal'] = comparable(jobs[0]) == comparable(jobs[1])
                self.assertTrue(result['equal'])
            finally:
                if report:
                    Path(report).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    unittest.main()
