"""Pure generated simple AXI4 adapter edge admission controls."""

from pathlib import Path
import json
import re
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.simple_axi4_sv_adapter_receipt import admit_named_simple_axi4_sv_adapter
from test_p4a_simple_sv_public_accepted import render as single_render
from test_p4a_simple_sv_public_accepted import source_core as single_core
from test_p4a_simple_sv_dual_public_accepted import render as dual_render
from test_p4a_simple_sv_dual_public_accepted import source_core as dual_core


def _selected(root: Path, *, dual: bool) -> Path:
    observer = ('core.simple_axi4_dual_selected_observation.observe_selected_simple_axi4_dual'
                if dual else 'core.simple_axi4_selected_observation.observe_selected_simple_axi4')
    with mock.patch(observer, return_value=SimpleNamespace(status='admitted')):
        return (dual_render if dual else single_render)(root, True)[1]


@pytest.mark.parametrize('dual', [False, True])
def test_selected_exact_adapter_receipts(tmp_path: Path, dual: bool):
    receipt = admit_named_simple_axi4_sv_adapter(_selected(tmp_path, dual=dual),
                                                 dual=dual)
    assert len(receipt.primary_edges) == 31
    expected_parameters = {
        'ADDR_WIDTH': '32', 'DATA_WIDTH': '32', 'ID_WIDTH': '4',
        'ACCEPTED_HANDSHAKE_OPT_IN': '1',
    }
    if not dual:
        expected_parameters['SINGLE_ALIGNED_ADDR_GUARD'] = '1'
    assert dict(receipt.primary_parameters) == expected_parameters
    assert ('AXI_AWADDR', 'AXI_AWADDR') in receipt.primary_edges
    assert ('WB_ADDR', 'core_addr') in receipt.primary_edges
    assert ('clk', 'clk_core') in receipt.primary_edges
    assert ('rst_n', '~rst_core') in receipt.primary_edges
    if dual:
        assert len(receipt.data_edges) == 31
        assert receipt.data_parameters == receipt.primary_parameters
        assert ('AXI_AWADDR', 'DATA_AXI_AWADDR') in receipt.data_edges
        assert ('WB_ADDR', 'data_mem_addr') in receipt.data_edges
        assert ('clk', 'clk_core') in receipt.data_edges
        assert ('rst_n', '~rst_core') in receipt.data_edges
    else:
        assert receipt.data_edges == receipt.data_parameters == ()


@pytest.mark.parametrize('dual,mutation', [
    (False, 'channel_swap'), (False, 'missing_edge'),
    (True, 'cross_role'), (True, 'data_swap'),
    (True, 'missing_instance'), (True, 'duplicate_instance'),
])
def test_changed_adapter_rejects(tmp_path: Path, dual: bool, mutation: str):
    wrapper = _selected(tmp_path / 'good', dual=dual)
    text = wrapper.read_text()
    name = ('u_data_axi4_to_wishbone_simple' if dual else
            'u_axi4_to_wishbone_simple')
    start = text.index(name + ' (')
    end = text.index(');', start) + 2
    adapter = text[start:end]
    if mutation == 'channel_swap':
        adapter = adapter.replace('(AXI_AWADDR)', '(AXI_TEMP)', 1)
        adapter = adapter.replace('(AXI_WDATA)', '(AXI_AWADDR)', 1)
        adapter = adapter.replace('(AXI_TEMP)', '(AXI_WDATA)', 1)
    elif mutation == 'missing_edge':
        adapter, count = re.subn(r'(?m)^\s*\.WB_ACK\s*\([^\n]*\n', '', adapter)
        assert count == 1
    elif mutation == 'cross_role':
        adapter = adapter.replace('(DATA_AXI_AWADDR)', '(AXI_AWADDR)', 1)
    elif mutation == 'data_swap':
        adapter = adapter.replace('(DATA_AXI_AWADDR)', '(DATA_AXI_TEMP)', 1)
        adapter = adapter.replace('(DATA_AXI_WDATA)', '(DATA_AXI_AWADDR)', 1)
        adapter = adapter.replace('(DATA_AXI_TEMP)', '(DATA_AXI_WDATA)', 1)
    elif mutation == 'missing_instance':
        adapter = ''
    else:
        header = text.rfind('axi4_to_wishbone_simple #(', 0, start)
        adapter += '\n' + text[header:end]
    changed = tmp_path / 'changed.sv'
    changed.write_text(text[:start] + adapter + text[end:])
    with pytest.raises(ValueError, match='edges differ|instance set differs'):
        admit_named_simple_axi4_sv_adapter(changed, dual=dual)


def test_data_role_swap_rejects_before_validator(tmp_path: Path):
    original = main.generate_wrapper

    def swapped(*args, **kwargs):
        original(*args, **kwargs)
        output = Path(args[4]) / 'fixture.sv'
        text = output.read_text()
        start = text.index('u_data_axi4_to_wishbone_simple (')
        end = text.index(');', start) + 2
        adapter = text[start:end].replace('(DATA_AXI_AWADDR)', '(AXI_AWADDR)', 1)
        output.write_text(text[:start] + adapter + text[end:])

    with mock.patch.object(main, 'generate_wrapper', side_effect=swapped), \
         pytest.raises(ValueError, match='data adapter edges differ'):
        _selected(tmp_path, dual=True)


@pytest.mark.parametrize('dual', [False, True])
def test_omitted_and_false_bypass_receipt(tmp_path: Path, dual: bool):
    renderer = dual_render if dual else single_render
    with mock.patch('core.simple_axi4_sv_adapter_receipt.admit_named_simple_axi4_sv_adapter',
                    side_effect=AssertionError('named-only receipt called')):
        omitted = renderer(tmp_path / 'omitted', None)[1]
        explicit_false = renderer(tmp_path / 'false', False)[1]
    assert omitted.read_bytes() == explicit_false.read_bytes()


@pytest.mark.parametrize('dual', [False, True])
def test_unprofiled_true_retains_preflight_rejection(tmp_path: Path, dual: bool):
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    core = (dual_core if dual else single_core)()
    (source / 'core.sv').write_text(core)
    channels = ('AWID', 'AWADDR', 'AWVALID', 'AWREADY', 'WDATA', 'WSTRB',
                'WVALID', 'WREADY', 'BID', 'BRESP', 'BVALID', 'BREADY',
                'ARID', 'ARADDR', 'ARVALID', 'ARREADY', 'RID', 'RDATA',
                'RRESP', 'RVALID', 'RREADY')
    names = [f'AXI_{name}' for name in channels]
    if dual:
        names += [f'DATA_AXI_{name}' for name in channels]
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI',
                      'memory_interface': 'Dual' if dual else 'Single',
                      'accepted_handshake_opt_in': True},
        'connections': {name: name for name in names},
    }))
    observer = ('core.simple_axi4_dual_selected_observation.observe_selected_simple_axi4_dual'
                if dual else 'core.simple_axi4_selected_observation.observe_selected_simple_axi4')
    with mock.patch(observer, return_value=SimpleNamespace(status='admitted')), \
         mock.patch.object(main, 'process_verilog', return_value=(
             core, [], [], [str(source / 'core.sv')])), \
         mock.patch.object(main, 'simulate_to_check') as validator, \
         mock.patch('core.simple_axi4_sv_adapter_receipt.admit_named_simple_axi4_sv_adapter',
                    side_effect=AssertionError('named-only receipt called')):
        with pytest.raises(ValueError, match='axi4_capability_profile requires exact'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                               str(output), False, False)
    validator.assert_not_called()
