"""Read-only capture of the legacy Wrapper validation API command shape.

This module does not run HDL tools or the Wrapper generation path. The
comparison against the pinned five-case baseline is a separate step.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from core.hdl_process import validate_wrapper_simulation
from core.order_files import _order_sv_files, _order_vhdl_files
from main import detect_hdl_type


def compare_input_fields(case: str, baseline: dict, raw: dict) -> list[str]:
    """Compare flat legacy inputs before API command capture.

    Return deterministic field-named differences. The baseline's raw field
    state is separate from any effective default such as include_dirs=[].
    """
    differences: list[str] = []

    def check(name: str, actual: object, expected: object) -> None:
        if actual != expected:
            differences.append(f'{case}: {name}: {actual!r} != {expected!r}')

    def raw_value(name: str) -> object:
        return raw[name] if name in raw else '<omitted>'

    for name, expected_state in baseline['raw_field_states'].items():
        state = ('omitted' if name not in raw else
                 'explicit_null' if raw[name] is None else 'present')
        check(f'{name}.state', state, expected_state)

    fields = {
        'normal_rtl': raw.get('files', []),
        'sim_rtl': raw.get('sim_files', []),
        'wrapper_selected_rtl': raw.get('files') or raw.get('sim_files') or [],
        'authored_source_files': raw.get('source_files'),
        'selected_top': raw.get('top_module', case),
        'include_dirs': raw.get('include_dirs'),
        'vhdl_work_library_declared': raw.get('work_library'),
        'vhdl_generic_map': raw.get('generic_map'),
        'parameters': raw_value('parameters'),
        'extra_flags': raw.get('extra_flags'),
        'simulation_extra_flags': raw.get('simulation_extra_flags'),
        'wrapper_simulation_flags': (raw.get('extra_flags') or []) +
                                    (raw.get('simulation_extra_flags') or []),
        'prefer_sim_files': raw.get('prefer_sim_files'),
        'simulation_use_preprocessed': raw.get('simulation_use_preprocessed'),
    }
    for name in ('interface', 'interface_sv', 'connections',
                 'connections_sv', 'two_memory', 'language_version'):
        fields[name] = raw_value(name)
    for name, actual in fields.items():
        check(name, actual, baseline[name])
    return differences


def capture_api_argv(
    case: str,
    source_root: Path,
    wrapper_path: Path,
    ordered_rtl: list[str],
    include_dirs: list[str],
    flags: list[str],
    build_dir: Path,
    *,
    is_vhdl: bool,
) -> list[list[str]]:
    """Capture the commands the existing validation API would invoke.

    Inputs are already selected and ordered by the caller. ``build_dir`` must
    be a disposable directory. An absent selected source is a caller-level
    unavailable condition; this function requires present source/wrapper files.
    """
    files_list = [str(source_root / item) for item in ordered_rtl]
    include_flags = [f'-I{source_root / item}' for item in include_dirs]
    commands: list[list[str]] = []

    def fake_capture(cmd, cwd=None, env=None, timeout=None):
        commands.append(list(map(str, cmd)))
        if cmd[0] == 'verilator':
            marker = build_dir / 'build' / 'Vverification_top'
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        return subprocess.CompletedProcess(cmd, 0, '', '')

    with mock.patch('core.hdl_process._run_capture', side_effect=fake_capture):
        validate_wrapper_simulation(
            case,
            files_list,
            include_flags,
            extra_flags=flags,
            wrapper_path=wrapper_path,
            build_dir=build_dir,
            is_vhdl=is_vhdl,
        )
    return commands


def compare_capture(baseline_path: Path, rv_bench_root: Path) -> list[str]:
    """Reproduce five pinned input and API command projections without HDL tools."""
    baseline = json.loads(baseline_path.read_text(encoding='utf-8'))
    cases = baseline['configs']
    required = {'ibex', 'neorv32', 'vexriscv_minimal', 'F03x', 'T02x'}
    if set(cases) != required:
        return [f'configs: expected {sorted(required)!r}, got {sorted(cases)!r}']
    old_root = Path(cases['ibex']['config_path']).parents[2]
    rv_bench_root = rv_bench_root.resolve()
    differences: list[str] = []
    for case, pinned in cases.items():
        config_path = rv_bench_root / 'config' / 'cores' / f'{case}.json'
        if not config_path.is_file():
            differences.append(f'{case}: config_path missing: {config_path}')
            continue
        raw_bytes = config_path.read_bytes()
        digest = hashlib.sha256(raw_bytes).hexdigest()
        if digest != pinned['config_sha256']:
            differences.append(f'{case}: config_sha256: {digest} != {pinned["config_sha256"]}')
        raw = json.loads(raw_bytes)
        differences.extend(compare_input_fields(case, pinned, raw))
        source_root = rv_bench_root / Path(pinned['source_root']).relative_to(old_root)
        wrapper_path = rv_bench_root / Path(pinned['wrapper_artifact']).relative_to(old_root)
        if not source_root.is_dir():
            differences.append(f'{case}: source_root missing: {source_root}')
            continue
        revision = subprocess.run(
            ['git', '-C', str(source_root), 'rev-parse', 'HEAD'],
            capture_output=True, text=True, check=False,
        )
        if revision.returncode or revision.stdout.strip() != pinned['source_git_revision']:
            differences.append(f'{case}: source_git_revision differs or unavailable')
        selected = raw.get('files') or raw.get('sim_files') or []
        is_vhdl = detect_hdl_type(selected) == 'vhdl'
        orderer = _order_vhdl_files if is_vhdl else _order_sv_files
        ordered = orderer(selected, repo_root=str(source_root))
        if ordered != pinned['ordered_wrapper_rtl_before_discovery']:
            differences.append(f'{case}: ordered_wrapper_rtl_before_discovery differs')
        missing = [item for item in selected if not (source_root / item).is_file()]
        if missing != pinned['missing_source_files']:
            differences.append(f'{case}: missing_source_files: {missing!r} != {pinned["missing_source_files"]!r}')
        if wrapper_path.is_file() != pinned['wrapper_artifact_exists']:
            differences.append(f'{case}: wrapper_artifact_exists differs')
        if missing or not wrapper_path.is_file():
            if pinned['capture_result_status'] != 'unavailable_source_or_wrapper' or pinned['commands_normalized']:
                differences.append(f'{case}: unavailable status or commands differ')
            continue
        if pinned['capture_result_status'] != 'captured_only_not_executed':
            differences.append(f'{case}: capture_result_status differs')
        with TemporaryDirectory(prefix='wrapper-api-capture-') as temp_dir:
            build_dir = Path(temp_dir)
            commands = capture_api_argv(
                case, source_root, wrapper_path, ordered,
                raw.get('include_dirs', []) or [],
                (raw.get('extra_flags') or []) + (raw.get('simulation_extra_flags') or []),
                build_dir, is_vhdl=is_vhdl,
            )
            actual = [[token.replace(str(build_dir), '{BUILD_DIR}')
                       .replace(str(source_root), '{SOURCE_ROOT}')
                       .replace(str(rv_bench_root), '{RV_BENCH_ROOT}')
                       for token in command] for command in commands]
        expected = [[token.replace(str(pinned['source_root']), '{SOURCE_ROOT}')
                     .replace(str(old_root), '{RV_BENCH_ROOT}')
                     for token in command] for command in pinned['commands_normalized']]
        if actual != expected:
            differences.append(f'{case}: commands_normalized differs')
    return differences


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--rv-bench-root', type=Path, required=True)
    args = parser.parse_args()
    mismatches = compare_capture(args.baseline, args.rv_bench_root)
    if mismatches:
        print('\n'.join(mismatches))
        raise SystemExit(1)
    print('5/5 Wrapper validation-API captures match')
