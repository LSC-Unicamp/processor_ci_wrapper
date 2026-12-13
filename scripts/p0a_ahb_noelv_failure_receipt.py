"""Replay one pinned NOEL-V selected AHB overlay through real GHDL."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
PROCESSOR_CI = Path('/home/gabcro/Code/Processor_CI')
sys.path.insert(0, str(ROOT))
from core import hdl_process  # noqa: E402
sys.path.insert(0, str(ROOT / 'scripts'))
from cfg02_ahb_overlay_job_probe import _prepare  # noqa: E402


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(path: Path) -> str:
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()


def resource_gate() -> dict:
    mem = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
               if line.startswith('MemAvailable:'))
    free = shutil.disk_usage('/tmp').free
    if mem < 12 * 1024 * 1024 or free < 4 * 1024**3:
        raise RuntimeError(f'resource gate: MemAvailable={mem} KiB, /tmp free={free}')
    return {'mem_available_kib': mem, 'tmp_free_bytes': free}


def run(output: Path) -> dict:
    rv = PROCESSOR_CI / 'RV-Bench'
    name = 'NOEL-V'
    source = rv / 'cores' / name
    config_path = rv / 'config/cores/NOEL-V.json'
    config = json.loads(config_path.read_text())
    patch = rv / config['patch']
    overlay = rv / 'overlay/NOEL-V/wrappers/NOEL-V.vhd'
    prior = json.loads((ROOT / 'docs/cfg02-wrapper-ahb-overlay-actual-jobs.json').read_text())
    pinned = prior['cases'][name]
    if git(source) != pinned['source_revision']:
        raise RuntimeError('NOEL-V source revision drift')
    for path, key in ((config_path, 'config_sha256'), (patch, 'patch_sha256'),
                      (overlay, 'overlay_wrapper_sha256')):
        if digest(path) != pinned[key]:
            raise RuntimeError(f'NOEL-V {key} drift')
    if subprocess.check_output(['ghdl', '--version'], text=True).splitlines()[0] != prior['tool']:
        raise RuntimeError('GHDL version drift')
    tool = Path(shutil.which('ghdl') or '')
    if not tool.is_file():
        raise RuntimeError('GHDL unavailable')
    baseline = json.loads((PROCESSOR_CI / 'coordination/cfg02-legacy-baseline-v1.json').read_text())
    gate = resource_gate()
    with tempfile.TemporaryDirectory(prefix='p0a-ahb-noelv-') as directory:
        scratch = Path(directory)
        inputs = _prepare(PROCESSOR_CI, scratch, baseline)[name]
        copied = scratch / name / 'source'
        selected = [copied / item['file'] for item in inputs['files']]
        selected_sha256 = {item['file']: digest(path) for item, path in zip(inputs['files'], selected)}
        wrapper = scratch / name / 'output/NOEL-V.vhd'
        build = scratch / name / 'build'
        calls = []
        real_capture = hdl_process._run_capture

        def execute(argv, cwd, env=None, timeout=None):
            completed = real_capture(argv, cwd, env=env, timeout=timeout)
            calls.append({'argv': list(map(str, argv)), 'cwd': str(cwd),
                          'returncode': completed.returncode,
                          'stdout': completed.stdout or '', 'stderr': completed.stderr or ''})
            return completed

        start = time.monotonic()
        with mock.patch.object(hdl_process, '_run_capture', side_effect=execute):
            result = hdl_process.validate_wrapper_simulation(
                name, [str(path) for path in selected], [],
                extra_flags=inputs['extra_flags'], wrapper_path=wrapper,
                build_dir=build, is_vhdl=True, simulation_cycles=4000,
                timeout=20, vhdl_work_library=inputs['work_library'],
                vhdl_source_libraries=[item['library'] for item in inputs['files']],
                vhdl_standard=inputs['language_version'],
            )
        elapsed = round(time.monotonic() - start, 3)
        artifacts = {str(path.relative_to(scratch)): {'sha256': digest(path), 'bytes': path.stat().st_size}
                     for path in sorted(build.rglob('*')) if path.is_file()
                     and (path.suffix in {'.vhd', '.vcd', '.cf'} or path.name == 'verification_tb')}
        report = {
            'schema': 'wrapper-p0a-ahb-noelv-replay/v1',
            'evidence_class': 'executed_real_selected_overlay',
            'source_revision': git(source),
            'config_sha256': digest(config_path),
            'patch_sha256': digest(patch),
            'wrapper_sha256': digest(wrapper),
            'selected_source_sha256_after_patch': selected_sha256,
            'tool': {'path': str(tool), 'sha256': digest(tool), 'version': prior['tool']},
            'resource_gate': gate,
            'elapsed_s': elapsed,
            'calls': calls,
            'result': result,
            'generated_artifact_sha256': artifacts,
            'qualification': 'first error and bus evidence only; no AHB support claim',
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'status': result.get('status'), 'stage': result.get('stage'),
                      'calls': len(calls), 'report': str(output)}))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    run(args.report.resolve())


if __name__ == '__main__':
    main()
