"""The public staged adapter option runs before known-good promotion."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from test_p1a_ahb_public_profile import PORTS as AHB_PORTS, SV_CORE as AHB_CORE
from test_p2b_public_strict_selection import LITE_CHANNELS, LITE_CORE
from test_p4a_simple_sv_public_accepted import CHANNELS, source_core


CASES = {
    'ahb_single': (
        AHB_CORE, AHB_PORTS,
        {'bus_type': 'AHB', 'memory_interface': 'Single',
         'ahb_single_opt_in': True,
         'ahb_capability_profile': 'ahb32-nonseq-single-okay-v1'},
        'core.ahb_selected_observation.observe_selected_ahb_single',
    ),
    'axi4lite_single': (
        LITE_CORE, LITE_CHANNELS,
        {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
         'decoupled_write_opt_in': True,
         'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1'},
        'core.axi4lite_selected_observation.observe_selected_axi4lite_single',
    ),
    'simple_axi4_single': (
        source_core(), tuple(f'AXI_{name}' for name in CHANNELS),
        {'bus_type': 'AXI', 'memory_interface': 'Single',
         'accepted_handshake_opt_in': True,
         'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'},
        'core.simple_axi4_selected_observation.observe_selected_simple_axi4',
    ),
}


@pytest.mark.parametrize('family', CASES)
@pytest.mark.parametrize('reject', [False, True])
def test_selected_adapter_staged_verdict_controls_promotion(tmp_path: Path,
                                                               family: str,
                                                               reject: bool):
    source_text, names, interface, observer = CASES[family]
    source, config, output = (tmp_path / name for name in
                              ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    selected = source / 'core.sv'
    selected.write_text(source_text)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': interface,
        'connections': {name: name for name in names},
    }))
    destination = output / 'fixture.sv'
    destination.write_bytes(b'known-good')
    calls = []

    def staged(candidate, *, family, is_vhdl, source_files):
        calls.append((family, is_vhdl, source_files))
        assert candidate != destination
        assert candidate.is_file()
        if reject:
            raise RuntimeError('bounded validator rejected staged candidate')

    with mock.patch(observer, return_value=SimpleNamespace(status='admitted')), \
         mock.patch.object(main, 'process_verilog', return_value=(
             source_text, [], [], [str(selected)])), \
         mock.patch.object(main, 'simulate_to_check') as legacy_validator, \
         mock.patch.object(main, '_validate_selected_adapter_candidate',
                           side_effect=staged):
        if reject:
            with pytest.raises(RuntimeError, match='bounded validator rejected'):
                main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                                   str(output), False, False,
                                   selected_adapter_validate=True)
        else:
            main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                               str(output), False, False,
                               selected_adapter_validate=True)
    assert calls == [(family, False, (selected,))]
    legacy_validator.assert_not_called()
    if reject:
        assert destination.read_bytes() == b'known-good'
    else:
        assert destination.read_bytes() != b'known-good'
    assert not list(tmp_path.glob('.wrapper-candidate-*'))


def test_selected_adapter_validation_rejects_unprofiled_before_staging(tmp_path: Path):
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    source.mkdir()
    config.mkdir()
    (source / 'core.sv').write_text('module fixture_core; endmodule\n')
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
        'connections': {},
    }))
    output = tmp_path / 'output'
    with pytest.raises(ValueError, match='requires one named'):
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False,
                           selected_adapter_validate=True)
    assert not output.exists()
    assert not list(tmp_path.glob('.wrapper-candidate-*'))
