"""Pure public-route checks for the source-only SV core forwarding slice."""

import hashlib
import json
from pathlib import Path
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_wrapper


CORE = 'module fixture_core(input logic clk_i); endmodule\n'
HISTORICAL_BASELINE_SHA256 = '95176702d610aabf1f0c4ee77990bf8dcfeffedbcff13296862791a25f8e575d'
CURRENT_BASELINE_SHA256 = 'a6bd2b5008c46fc287ac01439e5b27fda480dfe70b07e7873d1138c7f92cee28'


def _run(tmp_path, interface, *, extra=None, files=None, flags=None):
    config = tmp_path / 'config'
    source = tmp_path / 'source'
    config.mkdir(parents=True)
    source.mkdir(parents=True)
    (source / 'core.sv').write_text(CORE)
    data = {
        'files': files or ['core.sv'], 'top_module': 'fixture_core',
        'interface': interface, 'connections': {},
    }
    data.update(extra or {})
    (config / 'fixture.json').write_text(json.dumps(data))
    output = tmp_path / 'new-parent' / 'output'
    with mock.patch.object(main, 'process_verilog', return_value=(
            CORE, [], [], [str(source / 'core.sv')])), \
         mock.patch.object(main, 'generate_instance', return_value=(
            'Processor u_processor ();', '', '')), \
         mock.patch.object(main, 'simulate_to_check') as simulation, \
         mock.patch.object(main, 'extract_interface_and_memory_ports') as extraction:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False, **(flags or {}))
    simulation.assert_called_once()
    extraction.assert_not_called()
    return (output / 'fixture.sv').read_bytes()


def _reject(tmp_path, interface, *, extra=None, files=None, flags=None, match):
    config = tmp_path / 'config'
    source = tmp_path / 'source'
    config.mkdir()
    source.mkdir()
    (source / 'core.sv').write_text(CORE)
    data = {
        'files': files or ['core.sv'], 'top_module': 'fixture_core',
        'interface': interface, 'connections': {},
    }
    data.update(extra or {})
    (config / 'fixture.json').write_text(json.dumps(data))
    output = tmp_path / 'new-parent' / 'output'
    with mock.patch.object(main, 'selected_input_hashes') as hashes, \
         mock.patch.object(main, 'process_verilog') as process, \
         mock.patch.object(main, 'extract_interface_and_memory_ports') as extraction:
        with pytest.raises(ValueError, match=match):
            main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                               str(output), False, False, **(flags or {}))
    assert not output.parent.exists()
    hashes.assert_not_called()
    process.assert_not_called()
    extraction.assert_not_called()


def test_true_forwards_one_sv_core_parameter(tmp_path):
    rendered = _run(tmp_path, {
        'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
        'decoupled_write_opt_in': True,
    }).decode()
    assert rendered.count('.DECOUPLED_WRITE_OPT_IN (1)') == 1
    assert '.DATA_WIDTH           (32),\n    .DECOUPLED_WRITE_OPT_IN (1)\n)' in rendered
    assert rendered.count('u_AXI4Lite_to_Wishbone (') == 1


def test_interface_sv_precedence_selects_true(tmp_path):
    rendered = _run(tmp_path, {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                    extra={'interface_sv': {
                        'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                        'decoupled_write_opt_in': True,
                    }})
    assert rendered.count(b'.DECOUPLED_WRITE_OPT_IN (1)') == 1


def test_omitted_and_false_match_foundation_bytes(tmp_path):
    interface = {'bus_type': 'AXI-Lite', 'memory_interface': 'Single'}
    omitted = _run(tmp_path / 'omitted', interface)
    explicit_false = _run(tmp_path / 'false', {
        **interface, 'decoupled_write_opt_in': False,
    })
    assert omitted == explicit_false
    assert hashlib.sha256(omitted).hexdigest() == CURRENT_BASELINE_SHA256
    # The accepted dual Controller select connection is the sole byte change
    # from the saved core-only baseline at dd2a763.
    selected_line = b'    .data_mem_sel_i     (data_mem_sel),\n'
    assert omitted.count(selected_line) == 1
    assert hashlib.sha256(omitted.replace(selected_line, b'', 1)).hexdigest() == HISTORICAL_BASELINE_SHA256
    assert b'DECOUPLED_WRITE_OPT_IN' not in omitted


@pytest.mark.parametrize('value', ['true', 1, 0, None, [], {}])
def test_wrong_type_rejected_before_staging(tmp_path, value):
    _reject(tmp_path, {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                       'decoupled_write_opt_in': value}, match='JSON Boolean')


@pytest.mark.parametrize('bus,memory', [
    ('AXI', 'Single'), ('Wishbone', 'Single'), ('AXI-lite', 'Single'),
])
@pytest.mark.parametrize('value', [False, True])
def test_wrong_bus_or_topology_rejected_before_staging(tmp_path, bus, memory, value):
    _reject(tmp_path, {'bus_type': bus, 'memory_interface': memory,
                       'decoupled_write_opt_in': value}, match='AXI-Lite Single or Dual')


@pytest.mark.parametrize('selected,other', [
    ({'bus_type': 'AXI-Lite', 'memory_interface': 'Single'},
     {'bus_type': 'AXI-Lite', 'memory_interface': 'Single', 'decoupled_write_opt_in': True}),
    ({'bus_type': 'AXI-Lite', 'memory_interface': 'Single', 'decoupled_write_opt_in': False},
     {'bus_type': 'AXI-Lite', 'memory_interface': 'Single', 'decoupled_write_opt_in': False}),
])
def test_unselected_interface_rejected_before_staging(tmp_path, selected, other):
    _reject(tmp_path, other, extra={'interface_sv': selected}, match='unselected')


@pytest.mark.parametrize('interface', [
    {'decoupled_write_opt_in': True},
    {'bus_type': 'AXI-Lite', 'decoupled_write_opt_in': False},
    {'memory_interface': 'Single', 'decoupled_write_opt_in': True},
])
def test_partial_authored_interface_rejected_before_staging(tmp_path, interface):
    _reject(tmp_path, interface, match='complete authored')


def test_top_level_field_rejected_before_staging(tmp_path):
    _reject(tmp_path, {'bus_type': 'AXI-Lite', 'memory_interface': 'Single'},
            extra={'decoupled_write_opt_in': True}, match='selected interface')


def test_model_metadata_cannot_select_opt_in(tmp_path):
    config = tmp_path / 'config'
    source = tmp_path / 'source'
    config.mkdir()
    source.mkdir()
    (source / 'core.sv').write_text(CORE)
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core', 'connections': {},
    }))
    output = tmp_path / 'output'
    with mock.patch.object(main, 'process_verilog', return_value=(
            CORE, [], [], [str(source / 'core.sv')])), \
         mock.patch.object(main, 'extract_interface_and_memory_ports', return_value=(
            True, {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                   'decoupled_write_opt_in': True})) as extraction, \
         mock.patch.object(main, 'generate_instance', return_value=(
            'Processor u_processor ();', '', '')), \
         mock.patch.object(main, 'simulate_to_check'):
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    extraction.assert_called_once()
    assert b'DECOUPLED_WRITE_OPT_IN' not in (output / 'fixture.sv').read_bytes()


def test_strict_bus_rule_remains_closed_before_staging(tmp_path):
    _reject(tmp_path, {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                       'decoupled_write_opt_in': True},
            flags={'strict_bus_type': True}, match='AXI-Lite')


@pytest.mark.parametrize('flags', [
    {'sv_overlay': 'unused'},
    {'vhdl_overlay': 'unused'},
    {'typed_vhdl_binding': 'unused', 'neutral_core_config': 'unused',
     'vhdl_overlay': 'unused'},
])
def test_overlay_and_typed_routes_rejected_before_staging(tmp_path, flags):
    _reject(tmp_path, {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                       'decoupled_write_opt_in': True}, flags=flags,
            match='overlay or typed')


def test_direct_generate_wrapper_fails_closed(tmp_path):
    for bus, second, vhdl in [('AXI', False, False),
                              ('AXI', False, True)]:
        with pytest.raises(ValueError, match='requires AXI-Lite'):
            generate_wrapper('fixture', '', bus, second, str(tmp_path / 'output'),
                             is_vhdl=vhdl, decoupled_write_opt_in=True)
    assert not (tmp_path / 'output').exists()
