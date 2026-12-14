"""Named simple AXI4 Dual complete render boundary after original-top admission."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance, generate_instance_vhdl
from test_p4a_simple_sv_dual_public_accepted import CORE_CHANNELS, source_core
from test_p4a_simple_vhdl_dual_public_accepted import ADAPTER, _core


SV_CORE = source_core()
VHDL_CORE = _core()
SV_EXTRA = SV_CORE.replace(
    'output logic DATA_AXI_RREADY\n);',
    'output logic DATA_AXI_RREADY, input logic extra_i\n);', 1)
VHDL_EXTRA = VHDL_CORE.replace(
    'DATA_AXI_RREADY : out std_logic\n  );',
    'DATA_AXI_RREADY : out std_logic; extra_i : in std_logic\n  );', 1)
assert SV_EXTRA != SV_CORE and VHDL_EXTRA != VHDL_CORE
NAMES = (tuple('AXI_' + name for name in CORE_CHANNELS) +
         tuple('DATA_AXI_' + name for name in CORE_CHANNELS))
MAPPING = {name: name for name in NAMES}
PROFILE = {'bus_type': 'AXI', 'memory_interface': 'Dual',
           'accepted_handshake_opt_in': True,
           'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'}


@pytest.mark.parametrize('vhdl', [False, True])
def test_named_dual_direct_render_exact_set_and_mapping(vhdl):
    source, extra = (VHDL_CORE, VHDL_EXTRA) if vhdl else (SV_CORE, SV_EXTRA)
    render = generate_instance_vhdl if vhdl else generate_instance
    options = {'second_memory': True, 'use_adapter': True,
               'axi4_core_feedback': True}
    render(source, MAPPING.copy(), simple_axi4_dual_complete=True, **options)
    with pytest.raises(ValueError, match='exactly 44 core endpoints'):
        render(extra, MAPPING.copy(), simple_axi4_dual_complete=True, **options)
    with pytest.raises(ValueError, match='exactly 42 mapped adapter ports'):
        render(source, {**MAPPING, 'extra': 'AXI_AWADDR'},
               simple_axi4_dual_complete=True, **options)
    # Direct pre-profile rendering retains its existing compatibility behavior.
    render(extra, MAPPING.copy(), **options)


@pytest.mark.parametrize('vhdl', [False, True])
def test_public_named_dual_rejects_processed_extra_after_observation(
        tmp_path: Path, vhdl):
    original, processed = ((VHDL_CORE, VHDL_EXTRA) if vhdl
                           else (SV_CORE, SV_EXTRA))
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    output = tmp_path / 'output'
    source.mkdir()
    config.mkdir()
    output.mkdir()
    filename = 'fixture_core.vhd' if vhdl else 'core.sv'
    selected = source / filename
    selected.write_text(original)
    files = [filename] + ([str(ADAPTER)] if vhdl else [])
    (config / 'fixture.json').write_text(json.dumps({
        'files': files, 'top_module': 'fixture_core',
        'interface': PROFILE, 'connections': MAPPING,
    }))
    known_good = output / ('fixture.vhd' if vhdl else 'fixture.sv')
    known_good.write_bytes(b'known-good-wrapper\n')
    processing = 'process_vhdl' if vhdl else 'process_verilog'
    source_list = [str(selected)] + ([str(ADAPTER)] if vhdl else [])
    with mock.patch(
            'core.simple_axi4_dual_selected_observation.observe_selected_simple_axi4_dual',
            return_value=SimpleNamespace(status='admitted')) as observation, \
         mock.patch.object(main, processing, return_value=(
             processed, [], [], source_list)), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        with pytest.raises(ValueError, match='exactly 44 core endpoints'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    observation.assert_called_once()
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'
