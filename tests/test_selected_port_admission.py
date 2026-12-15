"""Shared public admission controls for the four selected AXI profiles."""

import json
from unittest import mock

import pytest

import main
from core.axi4lite_dual_selected_observation import (
    _EXPECTED as LITE_DUAL_PORTS,
    admit_axi4lite_dual_observation,
    observe_selected_axi4lite_dual,
)
from core.axi4lite_selected_observation import (
    _EXPECTED as LITE_SINGLE_PORTS,
    admit_axi4lite_single_observation,
    observe_selected_axi4lite_single,
)
from core.interface_plan import InterfaceSpec, PortSpec
from core.simple_axi4_dual_selected_observation import (
    _EXPECTED as SIMPLE_DUAL_PORTS,
    detect_selected_simple_axi4_dual,
    observe_selected_simple_axi4_dual,
)
from core.simple_axi4_selected_observation import (
    _EXPECTED as SIMPLE_SINGLE_PORTS,
    detect_selected_simple_axi4,
    observe_selected_simple_axi4,
)
from core.verilator_port_evidence import PortEvidence
from test_p4a_axi4lite_generated_sv_core_smoke import CORE as LITE_SINGLE_SV
from test_p4a_axi4lite_generated_sv_dual_smoke import (
    CORE as LITE_DUAL_SV, CHANNELS as LITE_DUAL_CHANNELS,
)
from test_p4a_axi4lite_generated_vhdl_core_smoke import (
    CORE as LITE_SINGLE_VHDL, PORTS as LITE_SINGLE_CHANNELS,
)
from test_p4a_axi4lite_public_vhdl_dual_optin import CORE_DUAL as LITE_DUAL_VHDL
from test_p4a_simple_sv_public_accepted import (
    source_core as simple_single_sv, CHANNELS as SIMPLE_SINGLE_CHANNELS,
)
from test_p4a_simple_sv_dual_public_accepted import (
    source_core as simple_dual_sv, CORE_CHANNELS as SIMPLE_DUAL_CHANNELS,
)
from test_p4a_simple_vhdl_public_accepted import _core as simple_single_vhdl
from test_p4a_simple_vhdl_dual_public_accepted import (
    _core as simple_dual_vhdl, ADAPTER as SIMPLE_DUAL_ADAPTER,
)


PROFILES = {
    'lite_single': ('core.axi4lite_selected_observation', observe_selected_axi4lite_single,
                    admit_axi4lite_single_observation, LITE_SINGLE_PORTS,
                    LITE_SINGLE_SV, LITE_SINGLE_VHDL, LITE_SINGLE_CHANNELS),
    'lite_dual': ('core.axi4lite_dual_selected_observation', observe_selected_axi4lite_dual,
                  admit_axi4lite_dual_observation, LITE_DUAL_PORTS,
                  LITE_DUAL_SV, LITE_DUAL_VHDL, LITE_DUAL_CHANNELS),
    'simple_single': ('core.simple_axi4_selected_observation', observe_selected_simple_axi4,
                      detect_selected_simple_axi4, SIMPLE_SINGLE_PORTS,
                      simple_single_sv(), simple_single_vhdl(), SIMPLE_SINGLE_CHANNELS),
    'simple_dual': ('core.simple_axi4_dual_selected_observation', observe_selected_simple_axi4_dual,
                    detect_selected_simple_axi4_dual, SIMPLE_DUAL_PORTS,
                    simple_dual_sv(), simple_dual_vhdl(), SIMPLE_DUAL_CHANNELS),
}


@pytest.mark.parametrize('profile', PROFILES)
def test_prepared_source_rejects_before_observation(tmp_path, profile):
    module, observe, _, _, sv, _, _ = PROFILES[profile]
    (tmp_path / 'core.sv').write_text(sv)
    config = {'files': ['core.sv'], 'top_module': 'fixture_core',
              'pre_script': 'prepare.sh'}
    with mock.patch(f'{module}.observe_sv_top') as observer:
        result = observe(config, tmp_path, is_vhdl=False)
    assert result.status == 'unsupported'
    assert 'unprepared source' in result.reason
    observer.assert_not_called()


@pytest.mark.parametrize('profile', PROFILES)
def test_stale_source_record_rejects_exact_ports(tmp_path, profile):
    _, _, admit, expected, sv, _, _ = PROFILES[profile]
    source = tmp_path / 'core.sv'
    source.write_text(sv)
    observed = PortEvidence(
        'ok', 'synthetic pure control',
        InterfaceSpec('interface-spec/v1', 'unclassified', tuple(
            PortSpec(name, direction, width, 'other')
            for name, (direction, width) in expected.items())),
        ('verilator', '--top-module', 'fixture_core', str(source)),
        ((str(source), '0' * 64),),
    )
    result = (admit(observed, legacy_two_memory=False)
              if profile.startswith('lite') else admit(observed))
    assert result.status == 'unsupported'
    assert 'stale' in result.reason


@pytest.mark.parametrize('profile', PROFILES)
@pytest.mark.parametrize('vhdl', [False, True])
def test_public_selected_observes_before_render(tmp_path, profile, vhdl):
    _, _, _, _, sv, vhdl_source, channels = PROFILES[profile]
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    output = tmp_path / 'output'
    source.mkdir()
    config.mkdir()
    text = vhdl_source if vhdl else sv
    core = source / ('fixture_core.vhd' if vhdl else 'core.sv')
    core.write_text(text)
    lite = profile.startswith('lite')
    dual = profile.endswith('dual')
    names = (channels + tuple('DATA_' + name for name in channels)
             if lite and dual else channels)
    if not lite:
        names = tuple('AXI_' + name for name in channels)
        if dual:
            names += tuple('DATA_' + name for name in names)
    files = [core.name]
    if profile == 'simple_dual' and vhdl:
        files.append(str(SIMPLE_DUAL_ADAPTER))
    (config / 'fixture.json').write_text(json.dumps({
        'files': files, 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI-Lite' if lite else 'AXI',
            'memory_interface': 'Dual' if dual else 'Single',
            'decoupled_write_opt_in' if lite else 'accepted_handshake_opt_in': True,
            'axi4lite_capability_profile' if lite else 'axi4_capability_profile':
                'lite32-serial-okay-cancel-v1' if lite else 'simple32-id4-onebeat-okay-v1',
        },
        'connections': {name: name for name in names},
    }))
    processor = 'process_vhdl' if vhdl else 'process_verilog'
    with mock.patch.object(main, processor, return_value=(
            text, [], [], [str(core)] + ([str(SIMPLE_DUAL_ADAPTER)]
                                   if profile == 'simple_dual' and vhdl else []))), \
         mock.patch.object(main, 'simulate_to_check') as validation:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validation.assert_called_once()
    wrapper = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    assert wrapper.is_file()
    assert wrapper.read_text().count('DECOUPLED_WRITE_OPT_IN' if lite else
                                     'ACCEPTED_HANDSHAKE_OPT_IN') >= (2 if dual else 1)


def test_simple_dual_vhdl_adapter_shape_rejects_before_tool(tmp_path):
    (tmp_path / 'fixture_core.vhd').write_text(PROFILES['simple_dual'][5])
    config = {'files': ['fixture_core.vhd', str(tmp_path / 'wrong_adapter.vhd')],
              'top_module': 'fixture_core'}
    with mock.patch('core.simple_axi4_dual_selected_observation.observe_vhdl_top') as observer:
        result = observe_selected_simple_axi4_dual(config, tmp_path, is_vhdl=True)
    assert result.status == 'unsupported'
    assert 'adapter path or pin changed' in result.reason
    observer.assert_not_called()
