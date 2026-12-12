"""Pinned metadata comparison; no reconstructed historical job is treated as executed."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from core.neorv32_record_binding import CONNECTIONS, GENERIC_VALUES, SOURCES


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = BENCH / 'cores/neorv32'
REPORTS = {
    'legacy-wrapper-effective-input-baseline.json':
        'b0695f1272aa00d13c94a682bea410d2b6e2cda9dcb62a9af1229e7b3df04567',
    'cfg02-wrapper-final-command-projection.json':
        '740b40cd551fb0a94760f1266e49a7a836246ca0df6e2a014d4bb79828aea0df',
    'cfg02-wrapper-neorv32-final-drift.json':
        '4d01e906e958c10e19e57df6016ca794b516d1155886784adaf6b72e412f4882',
}
OLD_CONFIG_SHA = 'ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87'
NEW_CONFIG_SHA = '9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba'
SOURCE_REV = '352535060d629fe2d268020e85b7959b83774581'
OLD_OVERLAY_SHA = '6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b'
SELECTED_WRAPPER_SHA = '64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c'


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _classify(old: dict, projected: dict, selected: dict) -> dict:
    frozen = old['configs']['neorv32']
    current = projected['cases']['neorv32']
    if frozen['commands_executed'] is not False or frozen['capture_result_status'] != 'captured_only_not_executed':
        raise ValueError('frozen job execution state changed')
    if frozen['raw_field_states']['generic_map'] != 'omitted' or frozen['raw_field_states']['connections'] != 'omitted':
        raise ValueError('frozen generic or connection state changed')
    if frozen['config_sha256'] != OLD_CONFIG_SHA or current['config_sha256'] != OLD_CONFIG_SHA:
        raise ValueError('frozen projection config changed')
    if selected['generic_map'] != GENERIC_VALUES or selected['connections'] != CONNECTIONS:
        raise ValueError('selected typed inputs changed')
    if selected['files'] != [path for path, _ in SOURCES]:
        raise ValueError('selected source order changed')
    if frozen['wrapper_selected_rtl'] != selected['files'] or len(SOURCES) != 20:
        raise ValueError('frozen source order differs from selected')
    if selected['work_library'] != 'neorv32' or selected['language_version'] != '08':
        raise ValueError('selected VHDL library or standard changed')
    if frozen['extra_flags'] != [] or frozen['wrapper_simulation_flags'] != [] or selected['extra_flags'] != []:
        raise ValueError('selected or frozen flags changed')
    old_argv, new_argv = frozen['commands_normalized'], current['commands']
    if len(old_argv) != 3 or len(new_argv) != 4:
        raise ValueError('frozen or projected command count changed')
    if old_argv[0][3] != '--work=work' or new_argv[0][3] != '--work=neorv32' or new_argv[1][3] != '--work=work':
        raise ValueError('classified source/harness library split changed')
    if old_argv[0][2] != '--std=08' or any(command[2] != '--std=08' for command in new_argv):
        raise ValueError('VHDL standard flags changed')
    if old_argv[1:] != new_argv[2:]:
        raise ValueError('projected elaborate/run argv changed')
    if frozen['wrapper_artifact'] != str(BENCH / 'overlay/neorv32/wrappers/neorv32.vhd'):
        raise ValueError('frozen wrapper path changed')
    return {
        'ordered_sources_equal': True,
        'source_count': 20,
        'vhdl_standard_equal': True,
        'extra_flags_equal': True,
        'historical_command_count': 3,
        'projected_command_count': 4,
        'library_drift': 'frozen combined work to projected neorv32 source plus work harness',
        'config_drift': '47 authored generic actuals, 13 authored connections, and explicit bridge policy',
        'wrapper_drift': 'frozen overlay versus selected generated wrapper',
        'historical_executed': False,
        'executable_equality': 'unavailable',
    }


def test_pinned_frozen_and_selected_metadata():
    for name, digest in REPORTS.items():
        assert _sha(ROOT / 'docs' / name) == digest
    old = json.loads((ROOT / 'docs/legacy-wrapper-effective-input-baseline.json').read_text())
    projected = json.loads((ROOT / 'docs/cfg02-wrapper-final-command-projection.json').read_text())
    drift = json.loads((ROOT / 'docs/cfg02-wrapper-neorv32-final-drift.json').read_text())
    assert drift['executable_equality'] == 'unavailable'
    assert drift['final_command_drift']['classification'] == 'known_intentional_library_import_split'
    preselection = BENCH / 'tests/fixtures/neorv32-pre-selection-known-bad.json'
    selected_path = BENCH / 'config/cores/neorv32.json'
    assert _sha(preselection) == OLD_CONFIG_SHA
    assert _sha(selected_path) == NEW_CONFIG_SHA
    selected = json.loads(selected_path.read_text())
    assert subprocess.run(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'],
                          check=True, capture_output=True, text=True).stdout.strip() == SOURCE_REV
    for relative, digest in SOURCES:
        assert _sha(SOURCE / relative) == digest
    assert _sha(BENCH / 'overlay/neorv32/wrappers/neorv32.vhd') == OLD_OVERLAY_SHA
    assert SELECTED_WRAPPER_SHA in (
        ROOT / 'docs/p2a-neorv32-selected-config-migration-checkpoint-2026-12-12.md'
    ).read_text()
    assert _classify(old, projected, selected) == {
        'ordered_sources_equal': True,
        'source_count': 20,
        'vhdl_standard_equal': True,
        'extra_flags_equal': True,
        'historical_command_count': 3,
        'projected_command_count': 4,
        'library_drift': 'frozen combined work to projected neorv32 source plus work harness',
        'config_drift': '47 authored generic actuals, 13 authored connections, and explicit bridge policy',
        'wrapper_drift': 'frozen overlay versus selected generated wrapper',
        'historical_executed': False,
        'executable_equality': 'unavailable',
    }


@pytest.mark.parametrize('mutation, reason', [
    (lambda old, new, selected: old['configs']['neorv32'].__setitem__('commands_executed', True),
     'frozen job execution state changed'),
    (lambda old, new, selected: selected['generic_map'].pop('HART_ID'),
     'selected typed inputs changed'),
    (lambda old, new, selected: selected['files'].reverse(),
     'selected source order changed'),
    (lambda old, new, selected: new['cases']['neorv32']['commands'][0].__setitem__(3, '--work=work'),
     'classified source/harness library split changed'),
    (lambda old, new, selected: selected['extra_flags'].append('--latches'),
     'selected or frozen flags changed'),
])
def test_metadata_mutations_fail_closed(mutation, reason):
    old = json.loads((ROOT / 'docs/legacy-wrapper-effective-input-baseline.json').read_text())
    new = json.loads((ROOT / 'docs/cfg02-wrapper-final-command-projection.json').read_text())
    selected = json.loads((BENCH / 'config/cores/neorv32.json').read_text())
    mutation(old, new, selected)
    with pytest.raises(ValueError, match=reason):
        _classify(old, new, selected)
