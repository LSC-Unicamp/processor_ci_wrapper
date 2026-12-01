"""Execute pinned NOEL-V/ReonV overlay wrappers at the final GHDL boundary.

The wrappers are existing RV-Bench overlay artifacts with explicit GRLIB AHB
bindings. Sources are copied and patched in a disposable directory. This
compares the historical and current validation APIs, not main.py generation.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock


LEGACY_COMMIT = '08a375a'
CASES = ('NOEL-V', 'ReonV')


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_one(wrapper_root: Path, name: str, shared: Path, result_path: Path,
             current: bool) -> None:
    sys.path.insert(0, str(wrapper_root))
    from core import hdl_process

    inputs = json.loads((shared / 'inputs.json').read_text())[name]
    source = shared / name / 'source'
    wrapper = shared / name / 'output' / f'{name}.vhd'
    build = shared / name / ('current_build' if current else 'frozen_build')
    files = [str(source / item['file']) for item in inputs['files']]
    libraries = [item['library'] for item in inputs['files']]
    real_capture = hdl_process._run_capture
    calls = []

    def capture(command, cwd, env=None, timeout=None):
        completed = real_capture(command, cwd, env=env, timeout=20)
        calls.append({
            'argv': list(map(str, command)), 'cwd': str(cwd),
            'returncode': completed.returncode,
            'stdout_tail': completed.stdout or '',
            'stderr_tail': completed.stderr or '',
        })
        return completed

    kwargs = {
        'extra_flags': inputs['extra_flags'],
        'wrapper_path': wrapper,
        'build_dir': build,
        'is_vhdl': True,
        'simulation_cycles': 4000,
        'timeout': 20,
    }
    if current:
        kwargs.update(vhdl_work_library=inputs['work_library'],
                      vhdl_source_libraries=libraries,
                      vhdl_standard=inputs['language_version'])
    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
        result = hdl_process.validate_wrapper_simulation(name, files, [], **kwargs)

    replacements = ((str(source), '{SOURCE_ROOT}'),
                    (str(build), '{BUILD_DIR}'),
                    (str(wrapper.parent), '{OUTPUT_DIR}'),
                    (str(wrapper_root), '{WRAPPER_ROOT}'))
    def normalize(value: str) -> str:
        for old, new in replacements:
            value = value.replace(old, new)
        return value
    for call in calls:
        call['argv'] = [normalize(value) for value in call['argv']]
        call['cwd'] = normalize(call['cwd'])
        call['stdout_tail'] = normalize(call['stdout_tail'])[-500:]
        call['stderr_tail'] = normalize(call['stderr_tail'])[-500:]
    result_path.write_text(json.dumps({
        'status': result['status'], 'stage': result['stage'],
        'signature_found': result['signature_found'],
        'smoke_only': result['smoke_only'],
        'reason_tail': normalize(result['reason'][-500:]),
        'wrapper_sha256': _sha(wrapper),
        'calls': calls,
    }, indent=2) + '\n')


def _prepare(root: Path, shared: Path, frozen_baseline: dict) -> dict:
    rv = root / 'RV-Bench'
    inputs = {}
    for name in CASES:
        config_path = rv / 'config' / 'cores' / f'{name}.json'
        config = json.loads(config_path.read_text())
        frozen = frozen_baseline['cases'][name]
        assert _sha(config_path) == frozen['file_sha256'], name
        assert config['files'] == frozen['present']['files'], name
        original = rv / 'cores' / name
        source = shared / name / 'source'
        source.mkdir(parents=True)
        for item in config['files']:
            relative = Path(item['file'])
            target = source / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original / relative, target)
        patch_path = rv / config['patch']
        subprocess.run(['git', 'apply', str(patch_path)], cwd=source,
                       check=True, capture_output=True, timeout=10)
        output = shared / name / 'output'
        output.mkdir()
        overlay = rv / 'overlay' / name / 'wrappers' / f'{name}.vhd'
        rendered = output / f'{name}.vhd'
        shutil.copy2(overlay, rendered)
        text = rendered.read_text()
        expected_top = 'noelvcpu' if name == 'NOEL-V' else 'leon3x'
        expected_generic = 'busw => 32' if name == 'NOEL-V' else 'clk2x => 0'
        assert f'entity gaisler.{expected_top}' in text
        assert expected_generic in text
        assert 'ahbi  => cpu_ahbi' in text or 'ahbi   => cpu_ahbi' in text
        inputs[name] = {
            'files': config['files'],
            'extra_flags': config.get('extra_flags') or [],
            'work_library': config['work_library'],
            'language_version': config['language_version'],
        }
    (shared / 'inputs.json').write_text(json.dumps(inputs))
    return inputs


def main_cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--processor-ci-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--child-wrapper-root', type=Path)
    parser.add_argument('--child-shared', type=Path)
    parser.add_argument('--child-case', choices=CASES)
    parser.add_argument('--child-result', type=Path)
    parser.add_argument('--child-current', action='store_true')
    args = parser.parse_args()
    if args.child_wrapper_root:
        _run_one(args.child_wrapper_root.resolve(), args.child_case,
                 args.child_shared.resolve(), args.child_result.resolve(),
                 args.child_current)
        return

    current_root = Path(__file__).resolve().parents[1]
    root = args.processor_ci_root.resolve()
    baseline = json.loads((root / 'coordination' /
                           'cfg02-legacy-baseline-v1.json').read_text())
    with TemporaryDirectory(prefix='cfg02-ahb-overlay-') as directory:
        shared = Path(directory)
        _prepare(root, shared, baseline)
        frozen_root = shared / 'frozen_wrapper'
        frozen_root.mkdir()
        archive = subprocess.run(
            ['git', 'archive', '--format=tar', LEGACY_COMMIT], cwd=current_root,
            check=True, capture_output=True, timeout=20,
        ).stdout
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
            tar.extractall(frozen_root, filter='data')

        cases = {}
        for name in CASES:
            jobs = {}
            for label, wrapper_root in (('frozen', frozen_root),
                                        ('current', current_root)):
                result_path = shared / f'{name}-{label}.json'
                command = [
                    sys.executable, '-I', str(Path(__file__).resolve()),
                    '--processor-ci-root', str(root),
                    '--output', str(args.output),
                    '--child-wrapper-root', str(wrapper_root),
                    '--child-shared', str(shared),
                    '--child-case', name,
                    '--child-result', str(result_path),
                ]
                if label == 'current':
                    command.append('--child-current')
                subprocess.run(command, check=True, timeout=180)
                jobs[label] = json.loads(result_path.read_text())
            assert jobs['frozen']['wrapper_sha256'] == jobs['current']['wrapper_sha256']
            cases[name] = {
                'config_sha256': _sha(root / 'RV-Bench' / 'config' / 'cores' /
                                      f'{name}.json'),
                'source_revision': subprocess.run(
                    ['git', 'rev-parse', 'HEAD'], cwd=root / 'RV-Bench' / 'cores' / name,
                    check=True, capture_output=True, text=True, timeout=10,
                ).stdout.strip(),
                'patch_sha256': _sha(root / 'RV-Bench' /
                                     json.loads((root / 'RV-Bench' / 'config' / 'cores' /
                                                 f'{name}.json').read_text())['patch']),
                'overlay_wrapper_sha256': jobs['current']['wrapper_sha256'],
                'selected_generic': ('busw => 32' if name == 'NOEL-V'
                                     else 'clk2x => 0'),
                'frozen': jobs['frozen'], 'current': jobs['current'],
            }

    args.output.write_text(json.dumps({
        'kind': 'cfg02-ahb-overlay-final-ghdl-comparison',
        'legacy_wrapper_commit': LEGACY_COMMIT,
        'current_wrapper_commit': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=current_root, check=True,
            capture_output=True, text=True, timeout=10,
        ).stdout.strip(),
        'boundary': 'validate_wrapper_simulation with unchanged pinned overlay wrapper',
        'path_normalization': {
            '{SOURCE_ROOT}': 'disposable copy of pinned core sources with configured patch',
            '{BUILD_DIR}': 'disposable per-case GHDL build directory',
            '{OUTPUT_DIR}': 'disposable copy of pinned RV-Bench overlay wrapper',
            '{WRAPPER_ROOT}': 'archived frozen or current Wrapper checkout',
        },
        'tool': subprocess.run(['ghdl', '--version'], capture_output=True,
                               text=True, check=True, timeout=10).stdout.splitlines()[0],
        'limitations': ['overlay wrapper is existing RV-Bench artifact, not main.py generated',
                        'signature result does not qualify AHB protocol'],
        'cases': cases,
    }, indent=2) + '\n')
    for name, case in cases.items():
        print(f'{name}: frozen={case["frozen"]["status"]}/'
              f'{case["frozen"]["stage"]}, current={case["current"]["status"]}/'
              f'{case["current"]["stage"]}, '
              f'calls={len(case["frozen"]["calls"])}->{len(case["current"]["calls"])}')


if __name__ == '__main__':
    main_cli()
