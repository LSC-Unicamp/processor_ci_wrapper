"""Named simple AXI4 Single complete processed-top render boundary."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance, generate_instance_vhdl
from test_p4a_simple_sv_public_accepted import CHANNELS, source_core
from test_p4a_simple_vhdl_public_accepted import _core


SV_CORE = source_core()
VHDL_CORE = _core()
SV_EXTRA = SV_CORE.replace(
    'output logic AXI_RREADY\n);',
    'output logic AXI_RREADY, input logic extra_i\n);', 1)
VHDL_EXTRA = VHDL_CORE.replace(
    'AXI_RREADY : out std_logic\n  );',
    'AXI_RREADY : out std_logic; extra_i : in std_logic\n  );', 1)
assert SV_EXTRA != SV_CORE and VHDL_EXTRA != VHDL_CORE
MAPPING = {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS}
PROFILE = {'bus_type': 'AXI', 'memory_interface': 'Single',
           'accepted_handshake_opt_in': True,
           'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'}


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_single_direct_render_exact_set_and_mapping(vhdl):
    source, extra = (VHDL_CORE, VHDL_EXTRA) if vhdl else (SV_CORE, SV_EXTRA)
    render = generate_instance_vhdl if vhdl else generate_instance
    options = {'use_adapter': True, 'axi4_core_feedback': True}
    selected = render(source, MAPPING.copy(), simple_axi4_single_complete=True, **options)
    assert selected == render(source, MAPPING.copy(), **options)
    with pytest.raises(ValueError, match='exactly 23 core endpoints'):
        render(extra, MAPPING.copy(), simple_axi4_single_complete=True, **options)
    with pytest.raises(ValueError, match='exactly 21 mapped adapter ports'):
        render(source, {**MAPPING, 'extra': 'AXI_AWADDR'},
               simple_axi4_single_complete=True, **options)
    render(extra, MAPPING.copy(), **options)


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_single_requires_scalar_clock(vhdl):
    if vhdl:
        source = VHDL_CORE.replace('clk_i : in std_logic;',
                                   'clk_i : in std_logic_vector(0 downto 0);', 1)
        render = generate_instance_vhdl
    else:
        source = SV_CORE.replace('input logic clk_i,', 'input logic [1:0] clk_i,', 1)
        render = generate_instance
    assert source != (VHDL_CORE if vhdl else SV_CORE)
    with pytest.raises(ValueError, match='clk_i'):
        render(source, MAPPING.copy(), use_adapter=True,
               axi4_core_feedback=True, simple_axi4_single_complete=True)


@pytest.mark.parametrize('vhdl', [False, True])
def test_public_named_single_rejects_processed_extra_after_observation(tmp_path: Path, vhdl):
    original, processed = ((VHDL_CORE, VHDL_EXTRA) if vhdl
                           else (SV_CORE, SV_EXTRA))
    source, config, output = (tmp_path / part for part in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    filename = 'fixture_core.vhd' if vhdl else 'core.sv'
    selected = source / filename
    selected.write_text(original)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [filename], 'top_module': 'fixture_core',
        'interface': PROFILE, 'connections': MAPPING,
    }))
    known_good = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    known_good.write_bytes(b'known-good-wrapper\n')
    processing = 'process_vhdl' if vhdl else 'process_verilog'
    observing = ('core.simple_axi4_selected_observation.'
                 'observe_selected_simple_axi4')
    with mock.patch(observing, return_value=SimpleNamespace(status='admitted')) as observer, \
         mock.patch.object(main, processing, return_value=(
             processed, [], [], [str(selected)])), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        with pytest.raises(ValueError, match='exactly 23 core endpoints'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    observer.assert_called_once()
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'
