"""Run the pinned T02x Wrapper command boundary in current and frozen code.

Both runs use the same immutable RV-Bench config/source checkout and real GHDL.
The archived Wrapper checkout and build outputs exist only in temporary dirs.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock


LEGACY_COMMIT = '08a375a'
CASE = 'T02x'


def _run_one(wrapper_root: Path, rv_root: Path, result_path: Path) -> None:
    sys.path.insert(0, str(wrapper_root))
    import main
    from core import hdl_process

    config_path = rv_root / 'config' / 'cores' / f'{CASE}.json'
    source_root = rv_root / 'cores' / CASE
    config_bytes = config_path.read_bytes()
    config_data = json.loads(config_bytes)
    commands = []
    real_capture = hdl_process._run_capture
    with TemporaryDirectory(prefix='cfg02-t02x-job-') as directory:
        root = Path(directory)
        build = root / 'build'
        output = root / 'output'
        output.mkdir()

        def run(command, cwd, env=None, timeout=None):
            completed = real_capture(command, cwd, env=env, timeout=20)
            commands.append({
                'argv': list(map(str, command)), 'cwd': str(cwd),
                'returncode': completed.returncode,
                'stdout_tail': (completed.stdout or '')[-600:],
                'stderr_tail': (completed.stderr or '')[-600:],
            })
            return completed

        with mock.patch.object(main, 'BUILD_DIR', build), \
                mock.patch.object(hdl_process, 'BUILD_DIR', build), \
                mock.patch.object(hdl_process, '_run_capture', side_effect=run):
            try:
                main._build_wrapper(
                    str(config_path.parent), CASE, 10, 'unused',
                    str(source_root), str(output), False, False,
                )
                outcome = {'status': 'pass'}
            except subprocess.CalledProcessError as error:
                outcome = {'status': 'called_process_error',
                           'stderr_tail': (error.stderr or '')[-600:]}
            except (ValueError, RuntimeError, SystemExit) as error:
                outcome = {'status': 'pre_command_error',
                           'type': type(error).__name__, 'message': str(error)[:600]}

        wrapper_file = output / f'{CASE}.vhd'
        wrapper_sha = (hashlib.sha256(wrapper_file.read_bytes()).hexdigest()
                       if wrapper_file.is_file() else None)
        wrapper_text = wrapper_file.read_text(encoding='utf-8') if wrapper_file.is_file() else None
        replacements = ((str(source_root), '{SOURCE_ROOT}'),
                        (str(build), '{BUILD_DIR}'),
                        (str(output), '{OUTPUT_DIR}'),
                        (str(wrapper_root), '{WRAPPER_ROOT}'))
        def normalize(value: str) -> str:
            for old, new in replacements:
                value = value.replace(old, new)
            return value
        for command in commands:
            command['argv'] = [normalize(token) for token in command['argv']]
            command['cwd'] = normalize(command['cwd'])

    assert config_path.read_bytes() == config_bytes
    result_path.write_text(json.dumps({
        'config_sha256': hashlib.sha256(config_bytes).hexdigest(),
        'authored_inputs': {
            'top_module': config_data.get('top_module'),
            'generic_map_state': ('omitted' if 'generic_map' not in config_data
                                  else 'null' if config_data['generic_map'] is None
                                  else 'present'),
            'selected_generic_map': config_data.get('generic_map'),
            'work_library_state': ('omitted' if 'work_library' not in config_data
                                   else 'null' if config_data['work_library'] is None
                                   else 'present'),
            'extra_flags': config_data.get('extra_flags'),
            'simulation_extra_flags': config_data.get('simulation_extra_flags'),
        },
        'source_revision': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=source_root, check=True,
            capture_output=True, text=True, timeout=10,
        ).stdout.strip(),
        'wrapper_sha256': wrapper_sha,
        'wrapper_text': wrapper_text,
        'outcome': outcome,
        'commands': commands,
    }, indent=2) + '\n', encoding='utf-8')


def main_cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--processor-ci-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--child-wrapper-root', type=Path)
    parser.add_argument('--child-result', type=Path)
    args = parser.parse_args()
    root = args.processor_ci_root.resolve()
    if args.child_wrapper_root:
        _run_one(args.child_wrapper_root.resolve(), root / 'RV-Bench',
                 args.child_result.resolve())
        return

    current_root = Path(__file__).resolve().parents[1]
    script = Path(__file__).resolve()
    with TemporaryDirectory(prefix='cfg02-wrapper-compare-') as directory:
        temp = Path(directory)
        frozen_root = temp / 'frozen'
        frozen_root.mkdir()
        archive = subprocess.run(
            ['git', 'archive', '--format=tar', LEGACY_COMMIT], cwd=current_root,
            capture_output=True, check=True, timeout=20,
        ).stdout
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
            tar.extractall(frozen_root, filter='data')

        reports = {}
        for label, wrapper_root in (('frozen', frozen_root),
                                    ('current', current_root)):
            result_path = temp / f'{label}.json'
            subprocess.run([
                sys.executable, '-I', str(script),
                '--processor-ci-root', str(root),
                '--child-wrapper-root', str(wrapper_root),
                '--child-result', str(result_path),
                '--output', str(args.output),
            ], check=True, timeout=60)
            reports[label] = json.loads(result_path.read_text())

    frozen, current = reports['frozen'], reports['current']
    assert frozen['config_sha256'] == current['config_sha256']
    assert frozen['authored_inputs'] == current['authored_inputs']
    assert frozen['source_revision'] == current['source_revision']
    old_argv = [row['argv'] for row in frozen['commands']]
    new_argv = [row['argv'] for row in current['commands']]
    comparison = {
        'kind': 'cfg02-wrapper-actual-final-job-comparison',
        'case': CASE,
        'legacy_commit': LEGACY_COMMIT,
        'current_commit': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=current_root, check=True,
            capture_output=True, text=True, timeout=10,
        ).stdout.strip(),
        'tool': subprocess.run(
            ['ghdl', '--version'], check=True, capture_output=True,
            text=True, timeout=10,
        ).stdout.splitlines()[0],
        'same_config_and_source': True,
        'same_argv': old_argv == new_argv,
        'same_outcome_status': frozen['outcome']['status'] == current['outcome']['status'],
        'same_wrapper_bytes': frozen['wrapper_sha256'] == current['wrapper_sha256'],
        'wrapper_diff': list(difflib.unified_diff(
            (frozen['wrapper_text'] or '').splitlines(),
            (current['wrapper_text'] or '').splitlines(),
            fromfile='frozen', tofile='current', lineterm='',
        )),
        'frozen': frozen, 'current': current,
    }
    args.output.write_text(json.dumps(comparison, indent=2) + '\n',
                           encoding='utf-8')
    print(f'{CASE}: argv_equal={comparison["same_argv"]}, '
          f'outcome_equal={comparison["same_outcome_status"]}, '
          f'wrapper_bytes_equal={comparison["same_wrapper_bytes"]}')


if __name__ == '__main__':
    main_cli()
