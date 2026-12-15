"""Generated simple AXI4 VHDL Single/Dual adapter-map admission."""

import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance_vhdl, generate_wrapper
from core.simple_axi4_vhdl_adapter_receipt import (
    admit_named_simple_axi4_vhdl_adapters,
)
from core.typed_operation_plan import OperationError
from test_p4a_simple_vhdl_public_accepted import (
    CHANNELS, _core as single_core, _render as legacy_single_render,
)
from test_p4a_simple_vhdl_dual_public_accepted import (
    _core as dual_core, _render as legacy_dual_render,
)


def _render(tmp_path: Path, dual: bool) -> Path:
    source = dual_core() if dual else single_core()
    names = tuple('AXI_' + name for name in CHANNELS)
    if dual:
        names += tuple('DATA_AXI_' + name for name in CHANNELS)
    instance = generate_instance_vhdl(
        source, {name: name for name in names}, use_adapter=True,
        second_memory=dual, axi4_core_feedback=True,
        **({'simple_axi4_dual_complete': True} if dual else
           {'simple_axi4_single_complete': True}))
    generate_wrapper('fixture', instance, 'AXI', dual, str(tmp_path),
                     instance[1], instance[2], is_vhdl=True,
                     accepted_handshake_opt_in=True,
                     simple_axi4_single_alignment_guard=not dual)
    return tmp_path / 'fixture.vhd'


@pytest.mark.parametrize('dual', [False, True])
def test_selected_full_maps_reject_channel_and_wishbone_mutations(tmp_path, dual):
    wrapper = _render(tmp_path, dual)
    original = wrapper.read_text()
    admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)
    for role, marker, signal, expected, wrong, reason in (
        ('core', 'u_axi4_to_wishbone_simple', 'AXI_AWADDR', 'AXI_AWADDR',
         'AXI_WDATA', 'core binding differs: axi_awaddr'),
        ('core', 'u_axi4_to_wishbone_simple', 'WB_ADDR', 'core_addr',
         'data_mem_addr', 'core binding differs: wb_addr'),
        *((('data', 'u_data_axi4_to_wishbone_simple', 'AXI_AWADDR',
            'DATA_AXI_AWADDR', 'AXI_AWADDR', 'data binding differs: axi_awaddr'),)
          if dual else ()),
    ):
        start = original.index(marker)
        pattern = rf'(?m)^([ \t]*{signal}[ \t]*=>[ \t]*){expected}\b'
        mutated, count = re.subn(pattern, lambda match: match[1] + wrong,
                                 original[start:], count=1)
        assert count == 1
        wrapper.write_text(original[:start] + mutated)
        with pytest.raises(OperationError, match=reason):
            admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)
    missing, count = re.subn(r'(?m)^[ \t]*AXI_AWADDR[ \t]*=>[^\n]*\n',
                             '', original, count=1)
    assert count == 1
    wrapper.write_text(missing)
    with pytest.raises(OperationError, match='core port set differs'):
        admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)
    line = re.search(r'(?m)^[ \t]*AXI_AWADDR[ \t]*=>[^\n]*\n', original)
    assert line is not None
    wrapper.write_text(original.replace(line[0], line[0] * 2, 1))
    with pytest.raises(OperationError, match='duplicate core port'):
        admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)


@pytest.mark.parametrize('dual', [False, True])
def test_generics_and_instance_set_are_exact(tmp_path, dual):
    wrapper = _render(tmp_path, dual)
    original = wrapper.read_text()
    changed, count = re.subn(r'(ACCEPTED_HANDSHAKE_OPT_IN[ \t]*=>[ \t]*)true',
                             r'\1false', original, count=1)
    assert count == 1
    wrapper.write_text(changed)
    with pytest.raises(OperationError, match='core generic values differ'):
        admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)
    marker = 'u_data_axi4_to_wishbone_simple : entity work.axi4_to_wishbone_simple'
    if dual:
        assert original.count(marker) == 1
        wrapper.write_text(original.replace(marker, 'u_missing_adapter : entity work.axi4_to_wishbone_simple', 1))
        with pytest.raises(OperationError, match='adapter instance set differs'):
            admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)
        wrapper.write_text(original + '\n' + original[original.index(marker):])
        with pytest.raises(OperationError, match='adapter instance differs'):
            admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)
    else:
        wrapper.write_text(original + '\n' + marker + '\n  port map (\n  );\n')
        with pytest.raises(OperationError, match='adapter instance set differs'):
            admit_named_simple_axi4_vhdl_adapters(wrapper, dual=dual)


def test_public_named_single_swap_preserves_known_good(tmp_path: Path):
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    output.mkdir()
    selected = source / 'fixture_core.vhd'
    selected.write_text(single_core())
    names = tuple('AXI_' + name for name in CHANNELS)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI', 'memory_interface': 'Single',
                      'accepted_handshake_opt_in': True,
                      'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'},
        'connections': {name: name for name in names},
    }))
    known_good = output / 'fixture.vhd'
    known_good.write_bytes(b'known-good-wrapper\n')
    original_generate = main.generate_wrapper

    def swap(*args, **kwargs):
        original_generate(*args, **kwargs)
        candidate = Path(args[4]) / 'fixture.vhd'
        original = candidate.read_text()
        marker = original.index('u_axi4_to_wishbone_simple')
        changed, count = re.subn(
            r'(?m)^([ \t]*AXI_AWADDR[ \t]*=>[ \t]*)AXI_AWADDR\b',
            r'\1AXI_WDATA', original[marker:], count=1)
        assert count == 1
        candidate.write_text(original[:marker] + changed)

    with mock.patch('core.simple_axi4_selected_observation.observe_selected_simple_axi4') as observe, \
         mock.patch.object(main, 'process_vhdl', return_value=(
             single_core(), [], [], [str(selected)])), \
         mock.patch.object(main, 'generate_wrapper', side_effect=swap), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        observe.return_value.status = 'admitted'
        with pytest.raises(OperationError, match='core binding differs: axi_awaddr'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    validator.assert_not_called()
    assert known_good.read_bytes() == b'known-good-wrapper\n'


def test_omitted_and_false_compatibility_bypass_receipt(tmp_path: Path):
    import core.simple_axi4_vhdl_adapter_receipt as receipt

    with mock.patch.object(receipt, 'admit_named_simple_axi4_vhdl_adapters',
                           side_effect=AssertionError('unselected route entered receipt')):
        single_omitted, _ = legacy_single_render(tmp_path / 'single_omitted', None)
        single_false, _ = legacy_single_render(tmp_path / 'single_false', False)
        dual_omitted, _ = legacy_dual_render(tmp_path / 'dual_omitted', None)
        dual_false, _ = legacy_dual_render(tmp_path / 'dual_false', False)
    assert single_omitted.read_bytes() == single_false.read_bytes()
    assert dual_omitted.read_bytes() == dual_false.read_bytes()
