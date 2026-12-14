"""Generated AXI4-Lite VHDL Single full adapter-map admission."""

import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main
from core.axi4lite_vhdl_single_adapter_receipt import (
    admit_named_axi4lite_vhdl_dual_adapters,
    admit_named_axi4lite_vhdl_single_adapter,
)
from core.make_wrapper import generate_instance_vhdl, generate_wrapper
from core.typed_operation_plan import OperationError
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE, PORTS
from test_p4a_axi4lite_public_vhdl_dual_optin import CORE_DUAL, DATA_PORTS


def _render(tmp_path: Path) -> Path:
    instance = generate_instance_vhdl(
        CORE, {name: name for name in PORTS}, use_adapter=True,
        axi4lite_core_feedback=True, axi4lite_single_complete=True)
    generate_wrapper('fixture', instance, 'AXI-Lite', False, str(tmp_path),
                     instance[1], instance[2], is_vhdl=True,
                     decoupled_write_opt_in=True,
                     axi4lite_single_alignment_guard=True)
    return tmp_path / 'fixture.vhd'


def _render_dual(tmp_path: Path) -> Path:
    instance = generate_instance_vhdl(
        CORE_DUAL, {name: name for name in PORTS + DATA_PORTS},
        use_adapter=True, second_memory=True,
        axi4lite_core_feedback=True, axi4lite_dual_complete=True)
    generate_wrapper('fixture', instance, 'AXI-Lite', True, str(tmp_path),
                     instance[1], instance[2], is_vhdl=True,
                     decoupled_write_opt_in=True)
    return tmp_path / 'fixture.vhd'


def test_exact_full_map_rejects_swaps_missing_duplicate_and_data_adapter(tmp_path):
    wrapper = _render(tmp_path)
    original = wrapper.read_text()
    admit_named_axi4lite_vhdl_single_adapter(wrapper)
    swapped, count = re.subn(r'(?m)^(\s*AWADDR\s*=>\s*)AWADDR\b',
                             r'\1WDATA', original, count=1)
    assert count == 1
    wrapper.write_text(swapped)
    with pytest.raises(OperationError, match='binding differs: awaddr'):
        admit_named_axi4lite_vhdl_single_adapter(wrapper)
    missing, count = re.subn(r'(?m)^\s*AWADDR\s*=>[^\n]*\n', '', original,
                             count=1)
    assert count == 1
    wrapper.write_text(missing)
    with pytest.raises(OperationError, match='adapter port set differs'):
        admit_named_axi4lite_vhdl_single_adapter(wrapper)
    line = re.search(r'(?m)^\s*AWADDR\s*=>[^\n]*\n', original)
    assert line is not None
    wrapper.write_text(original.replace(line[0], line[0] * 2, 1))
    with pytest.raises(OperationError, match='duplicate adapter port'):
        admit_named_axi4lite_vhdl_single_adapter(wrapper)
    wrapper.write_text(original + '\nu_data_AXI4Lite_to_Wishbone : entity '
                       'work.AXI4Lite_to_Wishbone\n  port map (\n  );\n')
    with pytest.raises(OperationError, match='unexpected data adapter'):
        admit_named_axi4lite_vhdl_single_adapter(wrapper)


def test_wishbone_and_scalar_associations_are_in_same_receipt(tmp_path):
    wrapper = _render(tmp_path)
    original = wrapper.read_text()
    for signal, expected, wrong in (
        ('wb_adr_o', 'core_addr', 'data_mem_addr'),
        ('wb_err_i', "'0'", "'1'"),
        ('ARESETN', 'not rst_core', 'rst_core'),
    ):
        pattern = rf'(?m)^(\s*{signal}\s*=>\s*){re.escape(expected)}(?=\s*[\n,])'
        mutated, count = re.subn(pattern, lambda match: match[1] + wrong,
                                 original, count=1)
        assert count == 1
        wrapper.write_text(mutated)
        with pytest.raises(OperationError, match=f'binding differs: {signal.casefold()}'):
            admit_named_axi4lite_vhdl_single_adapter(wrapper)


def test_single_generic_values_are_exact(tmp_path):
    wrapper = _render(tmp_path)
    text = wrapper.read_text()
    changed, count = re.subn(r'(DECOUPLED_WRITE_OPT_IN\s*=>\s*)true',
                             r'\1false', text, count=1)
    assert count == 1
    wrapper.write_text(changed)
    with pytest.raises(OperationError, match='Single generic values differ'):
        admit_named_axi4lite_vhdl_single_adapter(wrapper)


def test_dual_full_maps_reject_cross_role_swaps_and_generic_drift(tmp_path):
    wrapper = _render_dual(tmp_path)
    original = wrapper.read_text()
    admit_named_axi4lite_vhdl_dual_adapters(wrapper)
    for instance, signal, expected, wrong, reason in (
        ('u_AXI4Lite_to_Wishbone', 'AWADDR', 'AWADDR', 'DATA_AWADDR',
         'core binding differs: awaddr'),
        ('u_data_AXI4Lite_to_Wishbone', 'AWADDR', 'DATA_AWADDR', 'AWADDR',
         'data binding differs: awaddr'),
        ('u_data_AXI4Lite_to_Wishbone', 'WDATA', 'DATA_WDATA', 'DATA_AWADDR',
         'data binding differs: wdata'),
        ('u_data_AXI4Lite_to_Wishbone', 'wb_adr_o', 'data_mem_addr', 'core_addr',
         'data binding differs: wb_adr_o'),
    ):
        start = original.index(instance)
        pattern = rf'(?m)^([ \t]*{signal}[ \t]*=>[ \t]*){expected}\b'
        changed, count = re.subn(pattern, lambda match: match[1] + wrong,
                                 original[start:], count=1)
        assert count == 1
        wrapper.write_text(original[:start] + changed)
        with pytest.raises(OperationError, match=reason):
            admit_named_axi4lite_vhdl_dual_adapters(wrapper)
    start = original.index('u_data_AXI4Lite_to_Wishbone')
    changed, count = re.subn(r'(DECOUPLED_WRITE_OPT_IN\s*=>\s*)true',
                             r'\1false', original[start:], count=1)
    assert count == 1
    wrapper.write_text(original[:start] + changed)
    with pytest.raises(OperationError, match='data generic values differ'):
        admit_named_axi4lite_vhdl_dual_adapters(wrapper)


def test_dual_missing_or_duplicate_data_adapter_and_scalar_driver(tmp_path):
    wrapper = _render_dual(tmp_path)
    original = wrapper.read_text()
    marker = 'u_data_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone'
    assert original.count(marker) == 1
    wrapper.write_text(original.replace(marker, 'u_missing_adapter : entity work.AXI4Lite_to_Wishbone', 1))
    with pytest.raises(OperationError, match='adapter instance set differs'):
        admit_named_axi4lite_vhdl_dual_adapters(wrapper)
    wrapper.write_text(original + '\n' + original[original.index(marker):])
    with pytest.raises(OperationError, match='adapter instance differs'):
        admit_named_axi4lite_vhdl_dual_adapters(wrapper)
    wrapper.write_text(original.replace('DATA_ARESETN <= not rst_core;',
                                        'DATA_ARESETN <= rst_core;', 1))
    with pytest.raises(OperationError, match='scalar driver differs'):
        admit_named_axi4lite_vhdl_dual_adapters(wrapper)


def test_public_named_swap_rejects_before_validation_preserving_known_good(tmp_path):
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    selected = source / 'fixture_core.vhd'
    selected.write_text(CORE)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                      'decoupled_write_opt_in': True,
                      'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1'},
        'connections': {name: name for name in PORTS},
    }))
    known_good = output / 'fixture.vhd'
    known_good.write_bytes(b'known-good-wrapper\n')
    original_generate = main.generate_wrapper

    def swap(*args, **kwargs):
        original_generate(*args, **kwargs)
        candidate = Path(args[4]) / 'fixture.vhd'
        text = candidate.read_text()
        mutated, count = re.subn(r'(?m)^(\s*AWADDR\s*=>\s*)AWADDR\b',
                                 r'\1WDATA', text, count=1)
        assert count == 1
        candidate.write_text(mutated)

    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single') as observe, \
         mock.patch.object(main, 'process_vhdl', return_value=(
             CORE, [], [], [str(selected)])), \
         mock.patch.object(main, 'generate_wrapper', side_effect=swap), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        observe.return_value.status = 'admitted'
        with pytest.raises(OperationError, match='binding differs: awaddr'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'


def test_public_named_dual_data_swap_preserves_known_good(tmp_path):
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    selected = source / 'fixture_core.vhd'
    selected.write_text(CORE_DUAL)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True,
                      'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1'},
        'connections': {name: name for name in PORTS + DATA_PORTS},
    }))
    known_good = output / 'fixture.vhd'
    known_good.write_bytes(b'known-good-wrapper\n')
    original_generate = main.generate_wrapper

    def cross_role(*args, **kwargs):
        original_generate(*args, **kwargs)
        candidate = Path(args[4]) / 'fixture.vhd'
        text = candidate.read_text()
        start = text.index('u_data_AXI4Lite_to_Wishbone')
        changed, count = re.subn(r'(?m)^([ \t]*AWADDR[ \t]*=>[ \t]*)DATA_AWADDR\b',
                                 r'\1AWADDR', text[start:], count=1)
        assert count == 1
        candidate.write_text(text[:start] + changed)

    with mock.patch('core.axi4lite_dual_selected_observation.observe_selected_axi4lite_dual') as observe, \
         mock.patch.object(main, 'process_vhdl', return_value=(
             CORE_DUAL, [], [], [str(selected)])), \
         mock.patch.object(main, 'generate_wrapper', side_effect=cross_role), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        observe.return_value.status = 'admitted'
        with pytest.raises(OperationError, match='data binding differs: awaddr'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'


def test_unprofiled_omitted_and_false_routes_bypass_full_map(tmp_path):
    import core.axi4lite_vhdl_single_adapter_receipt as receipt

    outputs = {}
    with mock.patch.object(receipt, 'admit_named_axi4lite_vhdl_single_adapter',
                           side_effect=AssertionError('compatibility route entered receipt')):
        for label, selection in (
            ('omitted', {}), ('false', {'decoupled_write_opt_in': False}),
            ('unprofiled_true', {'decoupled_write_opt_in': True}),
        ):
            root = tmp_path / label
            source, config, output = (root / name for name in ('source', 'config', 'output'))
            source.mkdir(parents=True)
            config.mkdir()
            selected = source / 'fixture_core.vhd'
            selected.write_text(CORE)
            (config / 'fixture.json').write_text(json.dumps({
                'files': [selected.name], 'top_module': 'fixture_core',
                'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                              **selection},
                'connections': {name: name for name in PORTS},
            }))
            with mock.patch.object(main, 'process_vhdl', return_value=(
                    CORE, [], [], [str(selected)])), \
                 mock.patch.object(main, 'simulate_to_check'):
                main.build_wrapper(str(config), 'fixture', 10, 'unused',
                                   str(source), str(output), False, False)
            outputs[label] = (output / 'fixture.vhd').read_bytes()
    assert outputs['omitted'] == outputs['false']
