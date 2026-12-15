"""Capture the pinned ibex main.py final Verilator job on disposable sources."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock


CASE = 'ibex'
OVERLAY_SHA = '795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021'


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_probe(processor_ci_root: Path) -> dict:
    wrapper_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(wrapper_root))
    import main
    from core import hdl_process

    rv = processor_ci_root / 'RV-Bench'
    config = rv / 'config' / 'cores' / f'{CASE}.json'
    source_checkout = rv / 'cores' / CASE
    overlay = rv / 'overlay' / CASE / 'wrappers' / f'{CASE}.sv'
    baseline = json.loads((wrapper_root / 'docs' /
                           'legacy-wrapper-effective-input-baseline.json').read_text())['configs'][CASE]
    raw = json.loads(config.read_text())
    assert _sha(config) == baseline['config_sha256']
    assert _sha(overlay) == OVERLAY_SHA
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=source_checkout,
                              check=True, capture_output=True, text=True,
                              timeout=10).stdout.strip()
    assert revision == baseline['source_git_revision']
    assert raw['files'] == baseline['wrapper_selected_rtl']
    assert raw['sim_files'] == baseline['sim_rtl']
    assert raw['top_module'] == 'ibex_top'
    discover_path = (processor_ci_root / 'processor_ci_discover' / 'hippocamp' /
                     'docs' / 'evidence' / 'cfg02-ibex' / 'profile-comparison.json')
    if not discover_path.is_file():
        discover_path = (Path('/home/gabcro/orca/workspaces/processor_ci_discover/hippocamp') /
                         'docs' / 'evidence' / 'cfg02-ibex' / 'profile-comparison.json')
    discover = json.loads(discover_path.read_text())
    assert discover['config_sha256'] == _sha(config)
    assert discover['source_revision'] == revision
    assert discover['native_all_files'] == raw['sim_files']
    assert discover['argv_equal'] and discover['cwd_equal']

    with TemporaryDirectory(prefix='cfg02-ibex-main-') as directory:
        root = Path(directory)
        source = root / 'source'
        source.mkdir()
        archive = subprocess.run(['git', 'archive', '--format=tar', revision],
                                 cwd=source_checkout, check=True,
                                 capture_output=True, timeout=30).stdout
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
            tar.extractall(source, filter='data')
        for relative in raw['files']:
            assert (source / relative).is_file(), relative
        build = root / 'build'
        output = root / 'output'
        output.mkdir()
        preprocess = []
        calls = []
        captured_result = {}
        real_run = subprocess.run
        real_capture = hdl_process._run_capture
        real_validate = hdl_process.validate_wrapper_simulation

        def run(command, *args, **kwargs):
            completed = real_run(command, *args, **kwargs)
            if command[:2] == ['verilator', '-E']:
                preprocess.append({
                    'argv': list(map(str, command)),
                    'cwd': str(kwargs.get('cwd') or Path.cwd()),
                    'returncode': completed.returncode,
                    'stderr_tail': (completed.stderr or '')[-500:],
                })
            return completed

        def capture(command, cwd, env=None, timeout=None):
            completed = real_capture(command, cwd, env=env, timeout=120)
            calls.append({
                'argv': list(map(str, command)), 'cwd': str(cwd),
                'returncode': completed.returncode,
                'stdout_tail': (completed.stdout or '')[-500:],
                'stderr_tail': (completed.stderr or '')[-500:],
            })
            return completed

        def validate(*args, **kwargs):
            result = real_validate(*args, **kwargs)
            captured_result.update(result)
            return result

        logging.disable(logging.CRITICAL)
        exception = None
        with mock.patch.object(main, 'BUILD_DIR', build), \
                mock.patch.object(hdl_process, 'BUILD_DIR', build), \
                mock.patch.object(hdl_process.subprocess, 'run', side_effect=run), \
                mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
                mock.patch.object(hdl_process, 'validate_wrapper_simulation', side_effect=validate):
            try:
                main.build_wrapper(
                    config=str(config.parent), processor=CASE, context=10,
                    model='unused', processor_path=str(source),
                    output=str(output), convert=False, format=False,
                    sv_overlay=str(overlay),
                )
            except (subprocess.CalledProcessError, ValueError, RuntimeError) as error:
                exception = {'type': type(error).__name__, 'message': str(error)[-500:]}

        rendered = output / 'ibex.sv'
        selected_file_paths = [str(source / item) for item in raw['files']]
        replacements = ((str(source), '{SOURCE_ROOT}'),
                        (str(build), '{BUILD_DIR}'),
                        (str(output), '{OUTPUT_DIR}'),
                        (str(rv), '{RV_BENCH_ROOT}'),
                        (str(wrapper_root), '{WRAPPER_ROOT}'))

        def normalize(value: str) -> str:
            for old, new in replacements:
                value = value.replace(old, new)
            return value

        for call in preprocess + calls:
            call['argv'] = [normalize(token) for token in call['argv']]
            call['cwd'] = normalize(call['cwd'])
            if 'stderr_tail' in call:
                call['stderr_tail'] = normalize(call['stderr_tail'])
            if 'stdout_tail' in call:
                call['stdout_tail'] = normalize(call['stdout_tail'])

        compile_argv = calls[0]['argv'] if calls else []
        selected = [token.removeprefix('{SOURCE_ROOT}/') for token in compile_argv
                    if token.startswith('{SOURCE_ROOT}/') and
                    token.endswith(('.sv', '.v'))]
        preselected = [token.removeprefix('{SOURCE_ROOT}/') for token in
                       (preprocess[0]['argv'] if preprocess else [])
                       if token.startswith('{SOURCE_ROOT}/') and
                       token.endswith(('.sv', '.v'))]
        base_positions = [item for item in selected if item in raw['files']]
        discovered = [item for item in selected if item not in raw['files']]
        frozen_order = baseline['ordered_wrapper_rtl_before_discovery']
        first_difference = next((index for index, (left, right) in
                                 enumerate(zip(base_positions, frozen_order))
                                 if left != right), None)
        return {
            'kind': 'cfg02-ibex-main-final-job',
            'boundary': 'main.build_wrapper through real Verilator validation',
            'config_sha256': _sha(config),
            'source_revision': revision,
            'overlay_sha256': _sha(overlay),
            'rendered_wrapper_sha256': _sha(rendered) if rendered.exists() else None,
            'selected_top': raw['top_module'],
            'declared_language_version': raw['language_version'],
            'base_files_count': len(raw['files']),
            'simulation_files_count': len(raw['sim_files']),
            'base_files': raw['files'],
            'simulation_files': raw['sim_files'],
            'preprocess_selected_sources': preselected,
            'selected_compile_sources': selected,
            'discovered_compile_sources': discovered,
            'preprocess': preprocess,
            'final_calls': calls,
            'result': ({key: captured_result.get(key) for key in
                        ('status', 'stage', 'signature_found', 'smoke_only')}
                       if captured_result else None),
            'exception': exception,
            'all_authored_base_files_present': all(Path(path).is_file() for path in selected_file_paths),
            'frozen_api_comparison': {
                'reference': 'docs/legacy-wrapper-effective-input-baseline.json',
                'scope': baseline['command_capture_scope'],
                'commands_executed': baseline['commands_executed'],
                'selected_stage': 'base files (58), not sim_files (8)',
                'preprocess_order_equal_to_authored_base': preselected == raw['files'],
                'final_source_count_delta': len(selected) - len(frozen_order),
                'discovered_sources': discovered,
                'first_base_order_difference_index': first_difference,
                'final_argv_inequality_proven_by_source_count':
                    len(selected) != len(frozen_order),
                'simulation_extra_flag_shared': '-DPIPELINED_WISHBONE' in compile_argv and
                    '-DPIPELINED_WISHBONE' in baseline['commands_normalized'][0],
                'dual_memory_flag_added_at_main_path': '-DENABLE_SECOND_MEMORY' in compile_argv and
                    '-DENABLE_SECOND_MEMORY' not in baseline['commands_normalized'][0],
                'reason': 'frozen API capture omitted main.py preprocessing/discovery and used its direct validator call shape',
            },
            'discover_comparison': {
                'reference': str(discover_path),
                'config_sha256_equal': True,
                'source_revision_equal': True,
                'tool_version_equal': discover['verilator_version'] ==
                    subprocess.run(['verilator', '--version'], check=True,
                                   capture_output=True, text=True,
                                   timeout=10).stdout.strip(),
                'discover_stage': discover['source_stage'],
                'discover_ordered_files': discover['native_all_files'],
                'wrapper_has_explicit_language_flag': '--language' in compile_argv,
                'discover_has_explicit_language_flag': '--language' in discover['discover']['argv'],
                'wrapper_has_simulation_extra_flag': '-DPIPELINED_WISHBONE' in compile_argv,
                'discover_has_simulation_extra_flag': '-DPIPELINED_WISHBONE' in discover['discover']['argv'],
                'wrapper_preprocess_stage': 'base',
                'wrapper_preprocess_order_equal_to_discover': preselected == discover['native_all_files'],
                'profile_disposition': 'different consumer stage and tool operation: Wrapper builds harness; Discover lints eight simulation files',
            },
            'tool': subprocess.run(['verilator', '--version'], check=True,
                                   capture_output=True, text=True,
                                   timeout=10).stdout.strip(),
            'path_normalization': {
                '{SOURCE_ROOT}': 'disposable git archive of pinned ibex revision',
                '{BUILD_DIR}': 'disposable Wrapper build directory',
                '{OUTPUT_DIR}': 'disposable selected wrapper output directory',
                '{RV_BENCH_ROOT}': 'pinned RV-Bench root',
                '{WRAPPER_ROOT}': 'current Wrapper checkout',
            },
        }


def main_cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--processor-ci-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = run_probe(args.processor_ci_root.resolve())
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f'ibex: preprocess={len(report["preprocess"])}, '
          f'final={len(report["final_calls"])}, '
          f'status={report["result"] or report["exception"]}')


if __name__ == '__main__':
    main_cli()
