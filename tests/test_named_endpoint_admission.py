"""Exact selected endpoint sets for the four named AXI routes."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance, generate_instance_vhdl
from test_p4a_axi4lite_generated_sv_core_smoke import CORE as LITE_SINGLE_SV
from test_p4a_axi4lite_generated_vhdl_core_smoke import (
    CORE as LITE_SINGLE_VHDL, PORTS as LITE_PORTS,
)
from test_p4a_axi4lite_public_sv_dual_optin import (
    ALL_PORTS as LITE_DUAL_PORTS, CORE as LITE_DUAL_SV,
)
from test_p4a_axi4lite_public_vhdl_dual_optin import (
    CORE_DUAL as LITE_DUAL_VHDL, DATA_PORTS as LITE_DATA_PORTS,
)
from test_p4a_simple_sv_public_accepted import (
    CHANNELS as SIMPLE_CHANNELS, source_core as simple_single_sv,
)
from test_p4a_simple_sv_dual_public_accepted import (
    CORE_CHANNELS as SIMPLE_DUAL_CHANNELS, source_core as simple_dual_sv,
)
from test_p4a_simple_vhdl_public_accepted import _core as simple_single_vhdl
from test_p4a_simple_vhdl_dual_public_accepted import (
    ADAPTER as SIMPLE_DUAL_ADAPTER, _core as simple_dual_vhdl,
)


SIMPLE_DUAL_SV_CORE = simple_dual_sv()
SIMPLE_DUAL_MAP = {
    name: name for name in (
        tuple('AXI_' + channel for channel in SIMPLE_DUAL_CHANNELS) +
        tuple('DATA_AXI_' + channel for channel in SIMPLE_DUAL_CHANNELS)
    )
}


def _profiles():
    simple_single_map = {f'AXI_{name}': f'AXI_{name}' for name in SIMPLE_CHANNELS}
    return {
        'lite_single': {
            'sv': LITE_SINGLE_SV, 'vhdl': LITE_SINGLE_VHDL,
            'mapping': {name: name for name in LITE_PORTS},
            'extra_sv': ('input logic RVALID, output logic RREADY',
                         'input logic RVALID, output logic RREADY, input logic extra_i'),
            'extra_vhdl': ('RVALID : in std_logic; RREADY : out std_logic',
                           'RVALID : in std_logic; RREADY : out std_logic; extra_i : in std_logic'),
            'select': 'axi4lite_single_complete', 'feedback': 'axi4lite_core_feedback',
            'endpoints': 21, 'adapter_ports': 19,
            'observe': 'core.axi4lite_selected_observation.observe_selected_axi4lite_single',
            'bus': 'AXI-Lite', 'opt_in': 'decoupled_write_opt_in',
            'capability': 'axi4lite_capability_profile',
            'profile': 'lite32-serial-okay-cancel-v1',
        },
        'lite_dual': {
            'sv': LITE_DUAL_SV, 'vhdl': LITE_DUAL_VHDL,
            'mapping': {name: name for name in LITE_DUAL_PORTS},
            'vhdl_mapping': {name: name for name in LITE_PORTS + LITE_DATA_PORTS},
            'extra_sv': ('output logic DATA_RREADY\n);',
                         'output logic DATA_RREADY,\n  input logic extra_i\n);'),
            'extra_vhdl': ('DATA_RREADY : out std_logic\n  );',
                           'DATA_RREADY : out std_logic;\n  extra_i : in std_logic\n  );'),
            'select': 'axi4lite_dual_complete', 'feedback': 'axi4lite_core_feedback',
            'endpoints': 40, 'adapter_ports': 38,
            'observe': 'core.axi4lite_dual_selected_observation.observe_selected_axi4lite_dual',
            'bus': 'AXI-Lite', 'opt_in': 'decoupled_write_opt_in',
            'capability': 'axi4lite_capability_profile',
            'profile': 'lite32-serial-okay-cancel-v1',
        },
        'simple_single': {
            'sv': simple_single_sv(), 'vhdl': simple_single_vhdl(),
            'mapping': simple_single_map,
            'extra_sv': ('output logic AXI_RREADY\n);',
                         'output logic AXI_RREADY, input logic extra_i\n);'),
            'extra_vhdl': ('AXI_RREADY : out std_logic\n  );',
                           'AXI_RREADY : out std_logic; extra_i : in std_logic\n  );'),
            'select': 'simple_axi4_single_complete', 'feedback': 'axi4_core_feedback',
            'endpoints': 23, 'adapter_ports': 21,
            'observe': 'core.simple_axi4_selected_observation.observe_selected_simple_axi4',
            'bus': 'AXI', 'opt_in': 'accepted_handshake_opt_in',
            'capability': 'axi4_capability_profile',
            'profile': 'simple32-id4-onebeat-okay-v1',
        },
        'simple_dual': {
            'sv': SIMPLE_DUAL_SV_CORE, 'vhdl': simple_dual_vhdl(),
            'mapping': SIMPLE_DUAL_MAP,
            'extra_sv': ('output logic DATA_AXI_RREADY\n);',
                         'output logic DATA_AXI_RREADY, input logic extra_i\n);'),
            'extra_vhdl': ('DATA_AXI_RREADY : out std_logic\n  );',
                           'DATA_AXI_RREADY : out std_logic; extra_i : in std_logic\n  );'),
            'select': 'simple_axi4_dual_complete', 'feedback': 'axi4_core_feedback',
            'endpoints': 44, 'adapter_ports': 42,
            'observe': 'core.simple_axi4_dual_selected_observation.observe_selected_simple_axi4_dual',
            'bus': 'AXI', 'opt_in': 'accepted_handshake_opt_in',
            'capability': 'axi4_capability_profile',
            'profile': 'simple32-id4-onebeat-okay-v1',
        },
    }


def _case(profile, vhdl):
    case = _profiles()[profile]
    source = case['vhdl' if vhdl else 'sv']
    before, after = case['extra_vhdl' if vhdl else 'extra_sv']
    assert source.count(before) == 1
    extra = source.replace(before, after, 1)
    return case, source, extra


@pytest.mark.parametrize('profile', _profiles())
@pytest.mark.parametrize('vhdl', [False, True])
def test_selected_endpoint_admission(profile, vhdl, tmp_path: Path):
    case, core_text, extra = _case(profile, vhdl)
    render = generate_instance_vhdl if vhdl else generate_instance
    mapping = case.get('vhdl_mapping', case['mapping']) if vhdl else case['mapping']
    options = {'use_adapter': True, case['feedback']: True}
    if profile.endswith('dual'):
        options['second_memory'] = True
    render(core_text, mapping.copy(), **options, **{case['select']: True})
    with pytest.raises(ValueError, match=f"exactly {case['endpoints']} core endpoints"):
        render(extra, mapping.copy(), **options, **{case['select']: True})
    with pytest.raises(ValueError, match=f"exactly {case['adapter_ports']} mapped adapter ports"):
        render(core_text, {**mapping, 'extra': next(iter(mapping.values()))},
               **options, **{case['select']: True})
    # The unprofiled direct route keeps its compatibility behavior.
    render(extra, mapping.copy(), **options)
    source_dir, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    for directory in (source_dir, config, output):
        directory.mkdir()
    filename = ('fixture_core.vhd' if vhdl else
                'fixture_core.sv' if profile.startswith('lite') else 'core.sv')
    selected = source_dir / filename
    selected.write_text(core_text)
    files = [filename]
    if profile == 'simple_dual' and vhdl:
        files.append(str(SIMPLE_DUAL_ADAPTER))
    mapping = case.get('vhdl_mapping', case['mapping']) if vhdl else case['mapping']
    (config / 'fixture.json').write_text(json.dumps({
        'files': files, 'top_module': 'fixture_core',
        'interface': {
            'bus_type': case['bus'],
            'memory_interface': 'Dual' if profile.endswith('dual') else 'Single',
            case['opt_in']: True, case['capability']: case['profile'],
        },
        'connections': mapping,
    }))
    known_good = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    known_good.write_bytes(b'known-good-wrapper\n')
    processor = 'process_vhdl' if vhdl else 'process_verilog'
    resolved = [str(selected)] + ([str(SIMPLE_DUAL_ADAPTER)]
                                  if profile == 'simple_dual' and vhdl else [])
    with mock.patch(case['observe'], return_value=SimpleNamespace(status='admitted')) as observer, \
         mock.patch.object(main, processor, return_value=(extra, [], [], resolved)), \
         mock.patch.object(main, 'simulate_to_check') as validation:
        with pytest.raises(ValueError, match=f"exactly {case['endpoints']} core endpoints"):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source_dir), str(output), False, False)
    observer.assert_called_once()
    validation.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'


@pytest.mark.parametrize('profile', ['lite_single', 'simple_single'])
@pytest.mark.parametrize('vhdl', [False, True])
def test_selected_single_requires_scalar_clock(profile, vhdl):
    case, source, _ = _case(profile, vhdl)
    if vhdl:
        old = 'clk_i : in std_logic'
        new = 'clk_i : in std_logic_vector(0 downto 0)'
        render = generate_instance_vhdl
    else:
        old = 'input logic clk_i'
        new = 'input logic [1:0] clk_i'
        render = generate_instance
    assert old in source
    changed = source.replace(old, new, 1)
    with pytest.raises(ValueError, match='clk_i'):
        render(changed, case['mapping'].copy(), use_adapter=True,
               **{case['feedback']: True, case['select']: True})
