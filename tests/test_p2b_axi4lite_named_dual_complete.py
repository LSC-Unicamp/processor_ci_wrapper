"""Exact named Dual endpoint and map admission at the render boundary."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance, generate_instance_vhdl
from test_p4a_axi4lite_public_sv_dual_optin import ALL_PORTS, CORE as SV_CORE
from test_p4a_axi4lite_public_vhdl_dual_optin import (
    CORE_DUAL as VHDL_CORE, DATA_PORTS,
)
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS


PROFILE = {
    'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
    'decoupled_write_opt_in': True,
    'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1',
}
EXTRA_SV = SV_CORE.replace('output logic DATA_RREADY\n);',
                           'output logic DATA_RREADY,\n  input logic extra_i\n);', 1)
EXTRA_VHDL = VHDL_CORE.replace('DATA_RREADY : out std_logic\n  );',
                               'DATA_RREADY : out std_logic;\n'
                               '  extra_i : in std_logic\n  );', 1)
assert EXTRA_SV != SV_CORE and EXTRA_VHDL != VHDL_CORE


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_dual_exact_endpoint_and_map_at_direct_render(vhdl):
    source, extra = (VHDL_CORE, EXTRA_VHDL) if vhdl else (SV_CORE, EXTRA_SV)
    mapping = {name: name for name in (PORTS + DATA_PORTS if vhdl else ALL_PORTS)}
    render = generate_instance_vhdl if vhdl else generate_instance
    options = {'use_adapter': True, 'second_memory': True,
               'axi4lite_core_feedback': True}
    render(source, mapping.copy(), axi4lite_dual_complete=True, **options)
    with pytest.raises(ValueError, match='exactly 40 core endpoints'):
        render(extra, mapping.copy(), axi4lite_dual_complete=True, **options)
    with pytest.raises(ValueError, match='exactly 38 mapped adapter ports'):
        render(source, {**mapping, 'extra': 'AWADDR'},
               axi4lite_dual_complete=True, **options)
    # The older true selection is an unprofiled compatibility route.
    render(extra, mapping.copy(), **options)


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_dual_rejects_processed_extra_after_observation(tmp_path: Path, vhdl):
    original, processed = (VHDL_CORE, EXTRA_VHDL) if vhdl else (SV_CORE, EXTRA_SV)
    names = PORTS + DATA_PORTS if vhdl else ALL_PORTS
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    output = tmp_path / 'output'
    source.mkdir()
    config.mkdir()
    output.mkdir()
    filename = 'fixture_core.vhd' if vhdl else 'fixture_core.sv'
    selected = source / filename
    selected.write_text(original)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [filename], 'top_module': 'fixture_core',
        'interface': PROFILE, 'connections': {name: name for name in names},
    }))
    known_good = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    known_good.write_bytes(b'known-good-wrapper\n')
    processing = 'process_vhdl' if vhdl else 'process_verilog'
    with mock.patch('core.axi4lite_dual_selected_observation.observe_selected_axi4lite_dual',
                    return_value=SimpleNamespace(status='admitted')) as observation, \
         mock.patch.object(main, processing, return_value=(
             processed, [], [], [str(selected)])), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        with pytest.raises(ValueError, match='exactly 40 core endpoints'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    observation.assert_called_once()
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'
