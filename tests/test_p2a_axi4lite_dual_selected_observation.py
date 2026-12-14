"""Finite AXI4-Lite Dual selected-top admission and source controls."""

import json
from unittest import mock

import pytest

import main
from core.axi4lite_dual_selected_observation import (
    _EXPECTED, admit_axi4lite_dual_observation, observe_selected_axi4lite_dual,
)
from core.interface_plan import InterfaceSpec, PortSpec
from core.verilator_port_evidence import PortEvidence as SvPortEvidence
from test_p4a_axi4lite_generated_sv_dual_smoke import CORE as SV_CORE, CHANNELS
from test_p4a_axi4lite_public_vhdl_dual_optin import CORE_DUAL as VHDL_CORE


PROFILE = 'lite32-serial-okay-cancel-v1'


def test_prepared_source_rejects_before_tool(tmp_path):
    (tmp_path / 'core.sv').write_text(SV_CORE)
    config = {'files': ['core.sv'], 'top_module': 'fixture_core',
              'pre_script': 'prepare.sh'}
    with mock.patch('core.axi4lite_dual_selected_observation.observe_sv_top') as observer:
        result = observe_selected_axi4lite_dual(config, tmp_path, is_vhdl=False)
    assert result.status == 'unsupported'
    assert 'unprepared source' in result.reason
    observer.assert_not_called()


def test_stale_full_record_rejects(tmp_path):
    source = tmp_path / 'core.sv'
    source.write_text(SV_CORE)
    ports = tuple(PortSpec(name, direction, width, 'other')
                  for name, (direction, width) in _EXPECTED.items())
    observed = SvPortEvidence(
        'ok', 'synthetic pure control',
        InterfaceSpec('interface-spec/v1', 'unclassified', ports),
        ('verilator', '--top-module', 'fixture_core', str(source)),
        ((str(source), '0' * 64),),
    )
    result = admit_axi4lite_dual_observation(observed, legacy_two_memory=False)
    assert result.status == 'unsupported'
    assert 'stale' in result.reason


@pytest.mark.parametrize('vhdl', [False, True])
def test_public_named_dual_observes_before_render(tmp_path, vhdl):
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    output = tmp_path / 'output'
    source.mkdir()
    config.mkdir()
    text = VHDL_CORE if vhdl else SV_CORE
    core = source / ('fixture_core.vhd' if vhdl else 'core.sv')
    core.write_text(text)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [core.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True,
                      'axi4lite_capability_profile': PROFILE},
        'connections': {name: name for name in
                        CHANNELS + tuple('DATA_' + name for name in CHANNELS)},
    }))
    processor = 'process_vhdl' if vhdl else 'process_verilog'
    with mock.patch.object(main, processor, return_value=(text, [], [], [str(core)])), \
         mock.patch.object(main, 'simulate_to_check') as validation:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validation.assert_called_once()
    wrapper = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    assert wrapper.is_file()
    assert wrapper.read_text().count('DECOUPLED_WRITE_OPT_IN') >= 2
