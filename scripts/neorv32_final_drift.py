"""Classify the pinned neorv32 final-command drift from saved captures only."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / 'docs/legacy-wrapper-effective-input-baseline.json'
CURRENT = ROOT / 'docs/cfg02-wrapper-final-command-projection.json'
OUTPUT = ROOT / 'docs/cfg02-wrapper-neorv32-final-drift.json'
SOURCE_COUNT = 20


def _expect(actual, expected, label: str) -> None:
    if actual != expected:
        raise ValueError(f'{label}: expected {expected!r}, got {actual!r}')


def _sequence(actual, expected, label: str) -> None:
    _expect(len(actual), len(expected), f'{label} count')
    for index, (found, wanted) in enumerate(zip(actual, expected)):
        _expect(found, wanted, f'{label}[{index}]')


def _source_path(token: str, root: str, label: str) -> str:
    prefix = root.rstrip('/') + '/'
    if not isinstance(token, str) or not token.startswith(prefix):
        raise ValueError(f'{label}: source token is outside source_root: {token!r}')
    return token[len(prefix):]


def classify(legacy: dict, current: dict) -> dict:
    """Return a strict evidence classification; raise at the first divergence."""
    old = legacy['configs']['neorv32']
    new = current['cases']['neorv32']
    _expect(new['config_sha256'], old['config_sha256'], 'config_sha256')
    _expect(new['source_revision'], old['source_git_revision'], 'source_revision')
    _expect(old['raw_field_states']['generic_map'], 'omitted', 'legacy generic_map')
    _expect(old['raw_field_states']['connections'], 'omitted', 'legacy connections')
    _expect(new['raw_states']['generic_map'], 'omitted', 'current generic_map')
    _expect(old['vhdl_generic_map'], None, 'legacy vhdl_generic_map')
    _expect(old['connections'], '<omitted>', 'legacy connections value')
    _expect(old['vhdl_work_library_declared'], 'neorv32', 'declared work library')
    _expect(old['commands_executed'], False, 'legacy commands_executed')
    _expect(old['capture_result_status'], 'captured_only_not_executed',
            'legacy capture status')
    for limitation in ('core instance mapping stubbed', 'GHDL subprocesses intercepted'):
        if limitation not in current['limitations']:
            raise ValueError(f'current limitations: missing {limitation!r}')

    old_paths = old['wrapper_selected_rtl']
    _expect(len(old_paths), SOURCE_COUNT, 'legacy selected source count')
    _expect(len(new['selected_sources']), SOURCE_COUNT, 'current selected source count')
    for index, (wanted, found) in enumerate(zip(old_paths, new['selected_sources'])):
        _expect(found['file'], wanted, f'selected_sources[{index}].file')
        _expect(found['library'], 'neorv32', f'selected_sources[{index}].library')

    before = old['commands_normalized']
    after = new['commands']
    _expect(len(before), 3, 'historical command count')
    _expect(len(after), 4, 'current command count')
    old_import, new_import, harness = before[0], after[0], after[1]
    _sequence(old_import[:6],
              ['ghdl', '-i', '--std=08', '--work=work',
               '--workdir={BUILD_DIR}', '-P{BUILD_DIR}'], 'historical import prefix')
    _sequence(new_import[:6],
              ['ghdl', '-i', '--std=08', '--work=neorv32',
               '--workdir={BUILD_DIR}', '-P{BUILD_DIR}'], 'current source import prefix')
    _sequence(harness[:6],
              ['ghdl', '-i', '--std=08', '--work=work',
               '--workdir={BUILD_DIR}', '-P{BUILD_DIR}'], 'current harness import prefix')
    _expect(len(old_import), 6 + SOURCE_COUNT + 4, 'historical import token count')
    _expect(len(new_import), 6 + SOURCE_COUNT, 'current source import token count')
    _expect(len(harness), 10, 'current harness import token count')
    historical_tokens = [
        _source_path(token, old['source_root'], f'historical import source[{i}]')
        for i, token in enumerate(old_import[6:6 + SOURCE_COUNT])
    ]
    _sequence(historical_tokens, old_paths, 'historical import source')
    _sequence(new_import[6:], [f'{{SOURCE_ROOT}}/{path}' for path in old_paths],
              'current import source')
    old_harness, new_harness = old_import[6 + SOURCE_COUNT:], harness[6:]
    _expect(old_harness[0], old['wrapper_artifact'], 'historical wrapper token')
    _expect(new_harness[0], '{OUTPUT_DIR}/neorv32.vhd', 'current wrapper token')
    _sequence(new_harness[1:], old_harness[1:], 'harness suffix')
    _sequence(after[2], before[1], 'elaboration command')
    _sequence(after[3], before[2], 'run command')

    return {
        'case': 'neorv32',
        'config_sha256': old['config_sha256'],
        'source_revision': old['source_git_revision'],
        'source_count': SOURCE_COUNT,
        'source_order_equal': True,
        'source_libraries': {'expected': 'neorv32', 'all_equal': True},
        'final_command_drift': {
            'classification': 'known_intentional_library_import_split',
            'historical_command_count': 3,
            'current_command_count': 4,
            'historical_import': 'combined_sources_and_harness_in_work',
            'current_source_import_library': 'neorv32',
            'current_harness_import_library': 'work',
            'elaboration_and_run_equal': True,
        },
        'executable_equality': 'unavailable',
        'executable_equality_reasons': [
            'authored_generic_map_omitted',
            'authored_connections_omitted',
            'current_core_instance_mapping_stubbed',
            'current_ghdl_subprocesses_intercepted',
        ],
        'overall_cfg02_equal': False,
    }


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_artifact() -> dict:
    legacy_bytes, current_bytes = LEGACY.read_bytes(), CURRENT.read_bytes()
    legacy, current = json.loads(legacy_bytes), json.loads(current_bytes)
    result = classify(legacy, current)
    old = legacy['configs']['neorv32']
    config_path, source_root = Path(old['config_path']), Path(old['source_root'])
    _expect(_sha256(config_path.read_bytes()), result['config_sha256'],
            'pinned config sha256')
    revision = subprocess.run(['git', '-C', str(source_root), 'rev-parse', 'HEAD'],
                              check=True, capture_output=True, text=True).stdout.strip()
    _expect(revision, result['source_revision'], 'pinned source revision')
    result['evidence'] = {
        'legacy_report': {'path': str(LEGACY.relative_to(ROOT)),
                          'sha256': _sha256(legacy_bytes), 'case_ref': 'configs.neorv32'},
        'current_report': {'path': str(CURRENT.relative_to(ROOT)),
                           'sha256': _sha256(current_bytes), 'case_ref': 'cases.neorv32'},
        'pinned_config': {'path': str(config_path), 'sha256': result['config_sha256']},
        'pinned_source': {'path': str(source_root), 'revision': revision},
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.write_text(json.dumps(build_artifact(), indent=2) + '\n')


if __name__ == '__main__':
    main()
