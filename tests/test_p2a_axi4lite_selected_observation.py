"""Finite selected AXI4-Lite Single observation and fail-closed controls."""

import hashlib
import json
from pathlib import Path
from unittest import mock

import pytest

import main
from core.axi4lite_selected_observation import (
    admit_axi4lite_single_observation, observe_selected_axi4lite_single,
)
from core.interface_plan import InterfaceSpec, PortSpec
from core.verilator_port_evidence import PortEvidence as SvPortEvidence
from test_p4a_axi4lite_generated_sv_core_smoke import CORE as SV_CORE
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE as VHDL_CORE, PORTS


PROFILE = 'lite32-serial-okay-cancel-v1'


def test_prepared_selected_source_rejects_before_tool(tmp_path):
    (tmp_path / 'core.sv').write_text(SV_CORE)
    config = {'files': ['core.sv'], 'top_module': 'fixture_core',
              'patch': 'prepare.sh'}
    with mock.patch('core.axi4lite_selected_observation.observe_sv_top') as observer:
        result = observe_selected_axi4lite_single(config, tmp_path, is_vhdl=False)
    assert result.status == 'unsupported'
    assert 'unprepared source' in result.reason
    observer.assert_not_called()


def test_stale_source_pin_rejects_even_with_exact_ports(tmp_path):
    source = tmp_path / 'core.sv'
    source.write_text(SV_CORE)
    from core.axi4lite_selected_observation import _EXPECTED
    ports = tuple(PortSpec(name, direction, width, 'other')
                  for name, (direction, width) in _EXPECTED.items())
    observed = SvPortEvidence(
        'ok', 'synthetic pure control',
        InterfaceSpec('interface-spec/v1', 'unclassified', ports),
        ('verilator', '--top-module', 'fixture_core', str(source)),
        ((str(source), '0' * 64),),
    )
    result = admit_axi4lite_single_observation(observed, legacy_two_memory=False)
    assert result.status == 'unsupported'
    assert 'stale' in result.reason


@pytest.mark.parametrize('vhdl', [False, True])
def test_public_named_single_observes_before_render(tmp_path, vhdl):
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    output = tmp_path / 'output'
    source.mkdir()
    config.mkdir()
    text = VHDL_CORE if vhdl else SV_CORE
    core = source / ('fixture_core.vhd' if vhdl else 'fixture_core.sv')
    core.write_text(text)
    cfg = config / 'fixture.json'
    cfg.write_text(json.dumps({
        'files': [core.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                      'decoupled_write_opt_in': True,
                      'axi4lite_capability_profile': PROFILE},
        'connections': {name: name for name in PORTS},
    }))
    processor = 'process_vhdl' if vhdl else 'process_verilog'
    with mock.patch.object(main, processor, return_value=(text, [], [], [str(core)])), \
         mock.patch.object(main, 'simulate_to_check') as validation:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validation.assert_called_once()
    wrapper = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    assert wrapper.is_file()
    assert wrapper.read_text().count('DECOUPLED_WRITE_OPT_IN') >= 1
    assert hashlib.sha256(core.read_bytes()).hexdigest() == hashlib.sha256(text.encode()).hexdigest()
