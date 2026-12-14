"""Named AXI4-Lite Single processed-header admission."""

import json
from pathlib import Path
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance, generate_instance_vhdl
from test_p4a_axi4lite_generated_sv_core_smoke import CORE as SV_CORE
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE as VHDL_CORE, PORTS


PROFILE = {
    'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
    'decoupled_write_opt_in': True,
    'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1',
}
EXTRA_SV = SV_CORE.replace('input logic RVALID, output logic RREADY',
                           'input logic RVALID, output logic RREADY, input logic extra_i', 1)
EXTRA_VHDL = VHDL_CORE.replace('RVALID : in std_logic; RREADY : out std_logic',
                               'RVALID : in std_logic; RREADY : out std_logic; extra_i : in std_logic', 1)
assert EXTRA_SV != SV_CORE and EXTRA_VHDL != VHDL_CORE


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_single_complete_at_direct_render(vhdl):
    source, extra = (VHDL_CORE, EXTRA_VHDL) if vhdl else (SV_CORE, EXTRA_SV)
    render = generate_instance_vhdl if vhdl else generate_instance
    options = {'use_adapter': True, 'axi4lite_core_feedback': True}
    mapping = {name: name for name in PORTS}
    render(source, mapping.copy(), axi4lite_single_complete=True, **options)
    with pytest.raises(ValueError, match='exactly 21 core endpoints'):
        render(extra, mapping.copy(), axi4lite_single_complete=True, **options)
    with pytest.raises(ValueError, match='exactly 19 mapped adapter ports'):
        render(source, {**mapping, 'extra_i': 'AWADDR'},
               axi4lite_single_complete=True, **options)
    # The unprofiled true compatibility route retains its original fallback.
    render(extra, mapping.copy(), **options)


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_single_rejects_later_processed_extra(tmp_path: Path, vhdl):
    original, processed = (VHDL_CORE, EXTRA_VHDL) if vhdl else (SV_CORE, EXTRA_SV)
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    filename = 'fixture_core.vhd' if vhdl else 'fixture_core.sv'
    selected = source / filename
    selected.write_text(original)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [filename], 'top_module': 'fixture_core',
        'interface': PROFILE, 'connections': {name: name for name in PORTS},
    }))
    known_good = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    known_good.write_bytes(b'known-good-wrapper\n')
    processing = 'process_vhdl' if vhdl else 'process_verilog'
    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single') as observe, \
         mock.patch.object(main, processing, return_value=(processed, [], [], [str(selected)])), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        observe.return_value.status = 'admitted'
        with pytest.raises(ValueError, match='exactly 21 core endpoints'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    observe.assert_called_once()
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_single_scalar_and_map_boundaries(vhdl):
    source = VHDL_CORE if vhdl else SV_CORE
    render = generate_instance_vhdl if vhdl else generate_instance
    options = {'use_adapter': True, 'axi4lite_core_feedback': True,
               'axi4lite_single_complete': True}
    mapping = {name: name for name in PORTS}
    if vhdl:
        changed = source.replace('clk_i : in std_logic',
                                 'clk_i : in std_logic_vector(0 downto 0)', 1)
        error = 'clk_i input std_logic'
    else:
        changed = source.replace('input logic clk_i', 'input logic [1:0] clk_i', 1)
        error = 'clk_i input width 1'
    with pytest.raises(ValueError, match=error):
        render(changed, mapping.copy(), **options)
    with pytest.raises(ValueError, match='exactly 19 mapped adapter ports'):
        render(source, {key: value for key, value in mapping.items() if key != 'AWADDR'},
               **options)
