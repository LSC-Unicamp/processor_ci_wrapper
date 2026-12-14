"""Selected VHDL AXI Processor clock/reset rendered-operation controls."""

import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main
from core.axi_vhdl_scalar_operations import (
    admit_named_vhdl_axi_adapter_scalars, admit_selected_vhdl_axi_scalars,
)
from core.make_wrapper import generate_instance_vhdl, generate_wrapper
from core.typed_operation_plan import OperationError
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE as LITE_CORE, PORTS
from test_p4a_axi4lite_public_vhdl_dual_optin import CORE_DUAL as LITE_DUAL, DATA_PORTS
from test_p4a_simple_vhdl_public_accepted import CHANNELS, _core as simple_core
from test_p4a_simple_vhdl_dual_public_accepted import _core as simple_dual
from test_p4a_simple_sv_dual_public_accepted import CORE_CHANNELS


@pytest.mark.parametrize('profile', ['lite_single', 'lite_dual',
                                      'simple_single', 'simple_dual'])
def test_exact_scalars_on_four_rendered_named_profiles(profile):
    simple_names = tuple('AXI_' + name for name in CHANNELS)
    cases = {
        'lite_single': (LITE_CORE, PORTS,
                        {'axi4lite_core_feedback': True,
                         'axi4lite_single_complete': True}),
        'lite_dual': (LITE_DUAL, PORTS + DATA_PORTS,
                      {'axi4lite_core_feedback': True,
                       'axi4lite_dual_complete': True, 'second_memory': True}),
        'simple_single': (simple_core(), simple_names,
                          {'axi4_core_feedback': True,
                           'simple_axi4_single_complete': True}),
        'simple_dual': (simple_dual(),
                        tuple('AXI_' + name for name in CORE_CHANNELS) +
                        tuple('DATA_AXI_' + name for name in CORE_CHANNELS),
                        {'axi4_core_feedback': True,
                         'simple_axi4_dual_complete': True,
                         'second_memory': True}),
    }
    source, names, options = cases[profile]
    instance, *_ = generate_instance_vhdl(
        source, {name: name for name in names}, use_adapter=True, **options)
    admit_selected_vhdl_axi_scalars(instance)
    for signal, wrong in (('clk_i', 'rst_core'),
                          ('rst_ni', 'rst_core')):
        mutated, count = re.subn(
            rf'(?m)^(\s*{signal}\s*=>\s*)' +
            ('clk_core' if signal == 'clk_i' else 'not rst_core') + r'\b',
            lambda match: match[1] + wrong, instance, count=1)
        assert count == 1
        with pytest.raises(OperationError, match='operation expression differs'):
            admit_selected_vhdl_axi_scalars(mutated)


def test_missing_duplicate_and_casefolded_scalar_associations():
    instance, *_ = generate_instance_vhdl(
        LITE_CORE, {name: name for name in PORTS}, use_adapter=True,
        axi4lite_core_feedback=True, axi4lite_single_complete=True)
    missing, count = re.subn(r'(?m)^\s*rst_ni\s*=>[^\n]*\n', '', instance,
                             count=1)
    assert count == 1
    with pytest.raises(OperationError, match='actual target set differs'):
        admit_selected_vhdl_axi_scalars(missing)
    line = re.search(r'(?m)^\s*clk_i\s*=>[^\n]*\n', instance)
    assert line is not None
    with pytest.raises(OperationError, match='duplicate scalar port'):
        admit_selected_vhdl_axi_scalars(instance.replace(line[0], line[0] * 2, 1))
    admit_selected_vhdl_axi_scalars(instance.replace('clk_i =>', 'CLK_I =>', 1))


def test_public_named_hook_rejects_wrong_scalar_before_validation(tmp_path: Path):
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    selected = source / 'fixture_core.vhd'
    selected.write_text(LITE_CORE)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                      'decoupled_write_opt_in': True,
                      'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1'},
        'connections': {name: name for name in PORTS},
    }))
    known_good = output / 'fixture.vhd'
    known_good.write_bytes(b'known-good-wrapper\n')
    original_render = main.generate_instance_vhdl

    def wrong_reset(*args, **kwargs):
        instance, *tail = original_render(*args, **kwargs)
        mutated, count = re.subn(r'(\brst_ni\s*=>\s*)not rst_core\b',
                                 r'\1rst_core', instance, count=1)
        assert count == 1
        return (mutated, *tail)

    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single') as observe, \
         mock.patch.object(main, 'process_vhdl', return_value=(
             LITE_CORE, [], [], [str(selected)])), \
         mock.patch.object(main, 'generate_instance_vhdl', side_effect=wrong_reset), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        observe.return_value.status = 'admitted'
        with pytest.raises(OperationError, match='operation expression differs: rst_ni'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'


def test_unprofiled_and_default_routes_do_not_enter_named_receipt(tmp_path: Path):
    import core.axi_vhdl_scalar_operations as scalar_operations

    def unexpected(_instance):
        raise AssertionError('compatibility route entered named scalar receipt')

    outputs = {}
    with mock.patch.object(scalar_operations, 'admit_selected_vhdl_axi_scalars',
                           side_effect=unexpected), \
         mock.patch.object(scalar_operations, 'admit_named_vhdl_axi_adapter_scalars',
                           side_effect=unexpected):
        for label, selection in (
            ('omitted', {}), ('false', {'decoupled_write_opt_in': False}),
            ('unprofiled_true', {'decoupled_write_opt_in': True}),
        ):
            root = tmp_path / label
            source, config, output = (root / name for name in ('source', 'config', 'output'))
            source.mkdir(parents=True)
            config.mkdir()
            selected = source / 'fixture_core.vhd'
            selected.write_text(LITE_CORE)
            (config / 'fixture.json').write_text(json.dumps({
                'files': [selected.name], 'top_module': 'fixture_core',
                'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                              **selection},
                'connections': {name: name for name in PORTS},
            }))
            with mock.patch.object(main, 'process_vhdl', return_value=(
                    LITE_CORE, [], [], [str(selected)])), \
                 mock.patch.object(main, 'simulate_to_check'):
                main.build_wrapper(str(config), 'fixture', 10, 'unused',
                                   str(source), str(output), False, False)
            outputs[label] = (output / 'fixture.vhd').read_bytes()
    assert outputs['omitted'] == outputs['false']


@pytest.mark.parametrize('profile', ['lite_single', 'lite_dual',
                                      'simple_single', 'simple_dual'])
def test_emitted_adapter_scalar_receipt_and_mutations(tmp_path: Path, profile):
    simple_names = tuple('AXI_' + name for name in CHANNELS)
    cases = {
        'lite_single': (LITE_CORE, PORTS, 'AXI-Lite', False,
                        {'axi4lite_core_feedback': True,
                         'axi4lite_single_complete': True}),
        'lite_dual': (LITE_DUAL, PORTS + DATA_PORTS, 'AXI-Lite', True,
                      {'axi4lite_core_feedback': True,
                       'axi4lite_dual_complete': True}),
        'simple_single': (simple_core(), simple_names, 'AXI', False,
                          {'axi4_core_feedback': True,
                           'simple_axi4_single_complete': True}),
        'simple_dual': (simple_dual(),
                        tuple('AXI_' + name for name in CORE_CHANNELS) +
                        tuple('DATA_AXI_' + name for name in CORE_CHANNELS),
                        'AXI', True,
                        {'axi4_core_feedback': True,
                         'simple_axi4_dual_complete': True}),
    }
    source, names, bus, dual, options = cases[profile]
    rendered = generate_instance_vhdl(
        source, {name: name for name in names}, use_adapter=True,
        second_memory=dual, **options)
    family = 'axi4lite' if bus == 'AXI-Lite' else 'simple_axi4'
    generate_wrapper('fixture', rendered, bus, dual, str(tmp_path),
                     rendered[1], rendered[2], is_vhdl=True,
                     decoupled_write_opt_in=(bus == 'AXI-Lite'),
                     accepted_handshake_opt_in=(bus == 'AXI'))
    wrapper = tmp_path / 'fixture.vhd'
    original = wrapper.read_text()
    admit_named_vhdl_axi_adapter_scalars(wrapper, family=family, dual=dual)
    name = 'ARESETN' if family == 'axi4lite' else 'rst_n'
    wrong, count = re.subn(
        rf'(?m)^(\s*{name}\s*=>\s*)not rst_core\b',
        r'\1rst_core', original, count=1)
    assert count == 1
    wrapper.write_text(wrong)
    with pytest.raises(OperationError, match='adapter scalar binding differs'):
        admit_named_vhdl_axi_adapter_scalars(wrapper, family=family, dual=dual)
    clock_name = 'ACLK' if family == 'axi4lite' else 'clk'
    missing, count = re.subn(rf'(?m)^[ \t]*{clock_name}[ \t]*=>[^\n]*\n',
                             '', original, count=1)
    assert count == 1
    wrapper.write_text(missing)
    with pytest.raises(OperationError, match='adapter scalar binding differs'):
        admit_named_vhdl_axi_adapter_scalars(wrapper, family=family, dual=dual)
    if dual:
        data_name = 'u_data_AXI4Lite_to_Wishbone' if family == 'axi4lite' else 'u_data_axi4_to_wishbone_simple'
        data_reset = 'DATA_ARESETN' if family == 'axi4lite' else 'not rst_core'
        line = re.search(rf'(?m)^[ \t]*{name}[ \t]*=>[ \t]*{data_reset},?[ \t]*$',
                         original[original.index(data_name):])
        assert line is not None
        position = original.index(data_name) + line.start()
        wrapper.write_text(original[:position] + line[0] + '\n' + original[position:])
        with pytest.raises(OperationError, match='adapter scalar binding differs'):
            admit_named_vhdl_axi_adapter_scalars(wrapper, family=family, dual=True)
        if family == 'axi4lite':
            wrapper.write_text(original.replace('DATA_ARESETN <= not rst_core;',
                                                'DATA_ARESETN <= rst_core;', 1))
            with pytest.raises(OperationError, match='scalar driver differs'):
                admit_named_vhdl_axi_adapter_scalars(wrapper, family=family, dual=True)
    else:
        wrapper.write_text(original)
        data_instance = ('u_data_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone'
                         if family == 'axi4lite' else
                         'u_data_axi4_to_wishbone_simple : entity work.axi4_to_wishbone_simple')
        wrapper.write_text(original + '\n' + data_instance + '\n  port map (\n  );\n')
        with pytest.raises(OperationError, match='adapter instance set differs'):
            admit_named_vhdl_axi_adapter_scalars(wrapper, family=family, dual=False)


def test_public_named_adapter_mutation_preserves_known_good(tmp_path: Path):
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    selected = source / 'fixture_core.vhd'
    selected.write_text(LITE_CORE)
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

    def wrong_adapter(*args, **kwargs):
        original_generate(*args, **kwargs)
        path = Path(args[4]) / 'fixture.vhd'
        source_text = path.read_text()
        mutated, count = re.subn(r'(?m)^(\s*ARESETN\s*=>\s*)not rst_core\b',
                                 r'\1rst_core', source_text, count=1)
        assert count == 1
        path.write_text(mutated)

    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single') as observe, \
         mock.patch.object(main, 'process_vhdl', return_value=(
             LITE_CORE, [], [], [str(selected)])), \
         mock.patch.object(main, 'generate_wrapper', side_effect=wrong_adapter), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        observe.return_value.status = 'admitted'
        with pytest.raises(OperationError, match='adapter scalar binding differs: ARESETN'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'
