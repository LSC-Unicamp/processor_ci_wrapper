"""Finite public selected simple AXI4 Dual observation controls."""

import json
from unittest import mock

import pytest

import main
from core.interface_plan import InterfaceSpec, PortSpec
from core.simple_axi4_dual_selected_observation import (
    _EXPECTED, detect_selected_simple_axi4_dual, observe_selected_simple_axi4_dual,
)
from core.verilator_port_evidence import PortEvidence as SvPortEvidence
from test_p4a_simple_sv_dual_public_accepted import source_core as sv_core, CORE_CHANNELS
from test_p4a_simple_vhdl_dual_public_accepted import _core as vhdl_core, ADAPTER


PROFILE = 'simple32-id4-onebeat-okay-v1'


def test_prepared_source_rejects_before_tool(tmp_path):
    (tmp_path / 'core.sv').write_text(sv_core())
    config = {'files': ['core.sv'], 'top_module': 'fixture_core',
              'pre_script': 'prepare.sh'}
    with mock.patch('core.simple_axi4_dual_selected_observation.observe_sv_top') as observer:
        result = observe_selected_simple_axi4_dual(config, tmp_path, is_vhdl=False)
    assert result.status == 'unsupported'
    assert 'unprepared source' in result.reason
    observer.assert_not_called()


def test_vhdl_adapter_shape_rejects_before_tool(tmp_path):
    (tmp_path / 'fixture_core.vhd').write_text(vhdl_core())
    config = {'files': ['fixture_core.vhd', str(tmp_path / 'wrong_adapter.vhd')],
              'top_module': 'fixture_core'}
    with mock.patch('core.simple_axi4_dual_selected_observation.observe_vhdl_top') as observer:
        result = observe_selected_simple_axi4_dual(config, tmp_path, is_vhdl=True)
    assert result.status == 'unsupported'
    assert 'adapter path or pin changed' in result.reason
    observer.assert_not_called()


def test_stale_full_record_rejects(tmp_path):
    source = tmp_path / 'core.sv'
    source.write_text(sv_core())
    ports = tuple(PortSpec(name, direction, width, 'other')
                  for name, (direction, width) in _EXPECTED.items())
    observed = SvPortEvidence(
        'ok', 'synthetic pure control',
        InterfaceSpec('interface-spec/v1', 'unclassified', ports),
        ('verilator', '--top-module', 'fixture_core', str(source)),
        ((str(source), '0' * 64),),
    )
    result = detect_selected_simple_axi4_dual(observed)
    assert result.status == 'unsupported'
    assert 'stale' in result.reason


@pytest.mark.parametrize('vhdl', [False, True])
def test_public_selected_dual_observes_before_render(tmp_path, vhdl):
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    output = tmp_path / 'output'
    source.mkdir()
    config.mkdir()
    text = vhdl_core() if vhdl else sv_core()
    core = source / ('fixture_core.vhd' if vhdl else 'core.sv')
    core.write_text(text)
    ports = tuple('AXI_' + name for name in CORE_CHANNELS)
    data_ports = tuple('DATA_AXI_' + name for name in CORE_CHANNELS)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [core.name] + ([str(ADAPTER)] if vhdl else []),
        'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI', 'memory_interface': 'Dual',
                      'accepted_handshake_opt_in': True,
                      'axi4_capability_profile': PROFILE},
        'connections': {name: name for name in ports + data_ports},
    }))
    processor = 'process_vhdl' if vhdl else 'process_verilog'
    with mock.patch.object(main, processor, return_value=(
            text, [], [], [str(core)] + ([str(ADAPTER)] if vhdl else []))), \
         mock.patch.object(main, 'simulate_to_check') as validation:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validation.assert_called_once()
    wrapper = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    assert wrapper.is_file()
    assert wrapper.read_text().count('ACCEPTED_HANDSHAKE_OPT_IN') >= 2
