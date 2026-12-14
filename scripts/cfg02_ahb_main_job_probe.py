"""Run pinned AHB wrappers through main.py and compare final GHDL jobs."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg02_ahb_overlay_job_probe import CASES, _prepare


def _child(root: Path, shared: Path, name: str, result_path: Path) -> None:
    logging.disable(logging.CRITICAL)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import main
    from core import hdl_process

    rv = root / 'RV-Bench'
    source = shared / name / 'source'
    build = shared / name / 'main_build'
    output = shared / name / 'main_output'
    output.mkdir()
    overlay = rv / 'overlay' / name / 'wrappers' / f'{name}.vhd'
    calls = []
    captured_result = {}
    real_capture = hdl_process._run_capture
    real_validate = hdl_process.validate_wrapper_simulation

    def run(command, cwd, env=None, timeout=None):
        completed = real_capture(command, cwd, env=env, timeout=20)
        calls.append({
            'argv': list(map(str, command)), 'cwd': str(cwd),
            'returncode': completed.returncode,
        })
        return completed

    def validate(*args, **kwargs):
        candidate = Path(kwargs['output_dir']) / f'{name}.vhd'
        captured_result['candidate_wrapper_sha256'] = hashlib.sha256(
            candidate.read_bytes()).hexdigest()
        result = real_validate(*args, **kwargs)
        captured_result.update(result)
        return result

    with mock.patch.object(main, 'BUILD_DIR', build), \
            mock.patch.object(hdl_process, 'BUILD_DIR', build), \
            mock.patch.object(hdl_process, '_run_capture', side_effect=run), \
            mock.patch.object(hdl_process, 'validate_wrapper_simulation', side_effect=validate):
        try:
            main.build_wrapper(
                config=str(shared / name / 'config'), processor=name,
                context=10, model='unused', processor_path=str(source),
                output=str(output), convert=False, format=False,
                vhdl_overlay=str(overlay),
            )
        except subprocess.CalledProcessError:
            if not captured_result:
                raise

    replacements = ((str(source), '{SOURCE_ROOT}'),
                    (str(build), '{BUILD_DIR}'),
                    (str(output), '{OUTPUT_DIR}'),
                    (str(Path(__file__).resolve().parents[1]), '{WRAPPER_ROOT}'))

    def normalize(value: str) -> str:
        value = re.sub(r'/var/tmp/wrapper-source-[^/]+/source',
                       '{SOURCE_ROOT}', value)
        value = re.sub(re.escape(str(shared / name)) + r'/\.wrapper-candidate-[^/]+',
                       '{OUTPUT_DIR}', value)
        for old, new in replacements:
            value = value.replace(old, new)
        return value

    for call in calls:
        call['argv'] = [normalize(token) for token in call['argv']]
        call['cwd'] = normalize(call['cwd'])
    rendered = output / f'{name}.vhd'
    published = rendered.is_file()
    if published:
        wrapper_sha = hashlib.sha256(rendered.read_bytes()).hexdigest()
    else:
        if captured_result['status'] != 'runtime_error':
            raise AssertionError('Wrapper was not promoted after a non-runtime result')
        wrapper_sha = captured_result['candidate_wrapper_sha256']
    result_path.write_text(json.dumps({
        'status': captured_result['status'],
        'stage': captured_result['stage'],
        'signature_found': captured_result['signature_found'],
        'smoke_only': captured_result['smoke_only'],
        'wrapper_sha256': wrapper_sha,
        'published_wrapper': published,
        'calls': calls,
    }, indent=2) + '\n')


def main_cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--processor-ci-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--child-shared', type=Path)
    parser.add_argument('--child-case', choices=CASES)
    parser.add_argument('--child-result', type=Path)
    args = parser.parse_args()
    root = args.processor_ci_root.resolve()
    if args.child_case:
        _child(root, args.child_shared.resolve(), args.child_case,
               args.child_result.resolve())
        return

    wrapper_root = Path(__file__).resolve().parents[1]
    baseline = json.loads((root / 'coordination' /
                           'cfg02-legacy-baseline-v1.json').read_text())
    direct = json.loads((wrapper_root / 'docs' /
                         'cfg02-wrapper-ahb-overlay-actual-jobs.json').read_text())
    with TemporaryDirectory(prefix='cfg02-ahb-main-') as directory:
        shared = Path(directory)
        _prepare(root, shared, baseline)
        cases = {}
        for name in CASES:
            source = shared / name / 'source'
            subprocess.run(['git', 'init', '-q'], cwd=source, check=True,
                           capture_output=True, timeout=10)
            original = root / 'RV-Bench' / 'config' / 'cores' / f'{name}.json'
            execution_config = json.loads(original.read_text())
            execution_config['patch'] = str(root / 'RV-Bench' / execution_config['patch'])
            config_dir = shared / name / 'config'
            config_dir.mkdir()
            (config_dir / f'{name}.json').write_text(json.dumps(execution_config))
            result_path = shared / f'{name}-main.json'
            subprocess.run([
                sys.executable, '-I', str(Path(__file__).resolve()),
                '--processor-ci-root', str(root), '--output', str(args.output),
                '--child-shared', str(shared), '--child-case', name,
                '--child-result', str(result_path),
            ], check=True, timeout=180)
            main_job = json.loads(result_path.read_text())
            direct_job = direct['cases'][name]['current']
            same_commands = [
                (call['argv'], call['cwd'], call['returncode'])
                for call in main_job['calls']
            ] == [
                (call['argv'], call['cwd'], call['returncode'])
                for call in direct_job['calls']
            ]
            same_result = all(main_job[key] == direct_job[key]
                              for key in ('status', 'stage', 'signature_found',
                                          'smoke_only', 'wrapper_sha256'))
            if not same_commands or not same_result:
                first = next((index for index, (left, right) in enumerate(zip(
                    main_job['calls'], direct_job['calls']))
                    if any(left[key] != right[key] for key in ('argv', 'cwd', 'returncode'))), None)
                raise AssertionError(
                    f'{name} main.py final job differs from direct validator: '
                    f'first_command={first}, main_status={main_job["status"]}, '
                    f'direct_status={direct_job["status"]}, '
                    f'main_calls={len(main_job["calls"])}, '
                    f'direct_calls={len(direct_job["calls"])}, '
                    f'main_sha={main_job["wrapper_sha256"]}, '
                    f'direct_sha={direct_job["wrapper_sha256"]}, '
                    f'main_first={main_job["calls"][first] if first is not None else None}, '
                    f'direct_first={direct_job["calls"][first] if first is not None else None}'
                )
            cases[name] = {
                'same_final_commands_and_returncodes_as_direct': same_commands,
                'same_result_as_direct': same_result,
                'source_revision': direct['cases'][name]['source_revision'],
                'config_sha256': direct['cases'][name]['config_sha256'],
                'overlay_wrapper_sha256': direct['cases'][name]['overlay_wrapper_sha256'],
                'main': main_job,
            }

    tool = subprocess.run(['ghdl', '--version'], check=True, capture_output=True,
                          text=True, timeout=10).stdout.splitlines()[0]
    if tool != direct['tool']:
        raise AssertionError('GHDL version differs from direct validator capture')
    args.output.write_text(json.dumps({
        'kind': 'cfg02-ahb-main-final-ghdl-comparison',
        'boundary': 'main.build_wrapper to validate_wrapper_simulation real GHDL',
        'direct_reference': 'docs/cfg02-wrapper-ahb-overlay-actual-jobs.json',
        'execution_config_change': 'disposable copy changes only patch path to the same pinned absolute artifact',
        'path_normalization': direct['path_normalization'],
        'tool': tool,
        'current_wrapper_base_commit': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=wrapper_root, check=True,
            capture_output=True, text=True, timeout=10,
        ).stdout.strip(),
        'main_py_sha256': hashlib.sha256((wrapper_root / 'main.py').read_bytes()).hexdigest(),
        'cases': cases,
    }, indent=2) + '\n')
    for name, case in cases.items():
        print(f'{name}: commands_equal={case["same_final_commands_and_returncodes_as_direct"]}, '
              f'result_equal={case["same_result_as_direct"]}, '
              f'status={case["main"]["status"]}')


if __name__ == '__main__':
    main_cli()
