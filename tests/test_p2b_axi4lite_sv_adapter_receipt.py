"""Pure selected adapter binding controls; HDL top observation is mocked."""

from pathlib import Path
import re
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.axi4lite_sv_adapter_receipt import (
    admit_named_axi4lite_sv_adapter, admit_named_axi4lite_sv_single_adapter,
)
from test_p1a_axi4lite_public_single_reset import render as selected_render
from test_p4a_axi4lite_public_sv_core_optin import _run as compatibility_render
from test_p4a_axi4lite_public_sv_dual_optin import _render as dual_render


def _selected(root: Path) -> Path:
    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single',
                    return_value=SimpleNamespace(status='admitted')):
        return selected_render(root)[2]


def _dual(root: Path) -> Path:
    with mock.patch('core.axi4lite_dual_selected_observation.observe_selected_axi4lite_dual',
                    return_value=SimpleNamespace(status='admitted')):
        dual_render(root, {
            'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
            'decoupled_write_opt_in': True,
            'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1',
        })
    return root / 'output' / 'fixture.sv'


def test_selected_adapter_receipt_and_swap_before_validator(tmp_path: Path):
    wrapper = _selected(tmp_path / 'good')
    receipt = admit_named_axi4lite_sv_single_adapter(wrapper)
    assert len(receipt.port_edges) == 30
    assert ('AWADDR', 'AWADDR') in receipt.port_edges
    assert ('WDATA', 'WDATA') in receipt.port_edges
    assert ('wb_err_i', '0') in receipt.port_edges

    original = main.generate_wrapper

    def swapped(*args, **kwargs):
        original(*args, **kwargs)
        output = Path(args[4]) / 'fixture.sv'
        text = output.read_text()
        start = text.index('u_AXI4Lite_to_Wishbone (')
        end = text.index(');', start) + 2
        adapter = text[start:end]
        adapter, addr_count = re.subn(r'(\.AWADDR\s*\()AWADDR(\))',
                                      r'\g<1>WDATA\g<2>', adapter)
        adapter, data_count = re.subn(r'(\.WDATA\s*\()WDATA(\))',
                                      r'\g<1>AWADDR\g<2>', adapter)
        assert addr_count == data_count == 1
        output.write_text(text[:start] + adapter + text[end:])

    with mock.patch.object(main, 'generate_wrapper', side_effect=swapped), \
         pytest.raises(ValueError, match='adapter port edges differ'):
        _selected(tmp_path / 'swapped')


@pytest.mark.parametrize('mutation', ('duplicate', 'missing', 'data_adapter'))
def test_incomplete_adapter_map_rejects(tmp_path: Path, mutation: str):
    wrapper = _selected(tmp_path / 'good')
    text = wrapper.read_text()
    if mutation in ('duplicate', 'missing'):
        adapter_start = text.index('u_AXI4Lite_to_Wishbone (')
        line = re.search(r'(?m)^\s*\.AWADDR\s*\(AWADDR\),[^\n]*$',
                         text[adapter_start:])
        assert line is not None
        replacement = line[0] + '\n' + line[0] if mutation == 'duplicate' else ''
        start = adapter_start + line.start()
        end = adapter_start + line.end()
        text = text[:start] + replacement + text[end:]
    else:
        text += '\nu_data_AXI4Lite_to_Wishbone (\n);\n'
    changed = tmp_path / 'changed.sv'
    changed.write_text(text)
    with pytest.raises(ValueError, match='duplicate|port edges differ|data adapter'):
        admit_named_axi4lite_sv_single_adapter(changed)


def test_compatibility_routes_bypass_receipt(tmp_path: Path):
    base = {'bus_type': 'AXI-Lite', 'memory_interface': 'Single'}
    with mock.patch('core.axi4lite_sv_adapter_receipt.admit_named_axi4lite_sv_adapter',
                    side_effect=AssertionError('named-only adapter receipt called')):
        compatibility_render(tmp_path / 'omitted', base)
        compatibility_render(tmp_path / 'false',
                             {**base, 'decoupled_write_opt_in': False})
        compatibility_render(tmp_path / 'unprofiled',
                             {**base, 'decoupled_write_opt_in': True})
        dual = {**base, 'memory_interface': 'Dual'}
        dual_render(tmp_path / 'dual_omitted', dual)
        dual_render(tmp_path / 'dual_false',
                    {**dual, 'decoupled_write_opt_in': False})
        dual_render(tmp_path / 'dual_unprofiled',
                    {**dual, 'decoupled_write_opt_in': True})


def test_named_dual_receipt_has_distinct_complete_adapters(tmp_path: Path):
    receipt = admit_named_axi4lite_sv_adapter(_dual(tmp_path), dual=True)
    assert len(receipt.port_edges) == len(receipt.data_port_edges) == 30
    assert dict(receipt.parameters) == dict(receipt.data_parameters) == {
        'ADDR_WIDTH': '32', 'DATA_WIDTH': '32', 'DECOUPLED_WRITE_OPT_IN': '1',
    }
    assert ('AWADDR', 'AWADDR') in receipt.port_edges
    assert ('AWADDR', 'DATA_AWADDR') in receipt.data_port_edges
    assert ('wb_err_i', 'core_err') in receipt.port_edges
    assert ('wb_err_i', 'data_mem_err') in receipt.data_port_edges
    for edges in (receipt.port_edges, receipt.data_port_edges):
        assert ('ACLK', 'clk_core') in edges
        assert ('ARESETN', '~rst_core') in edges


@pytest.mark.parametrize('mutation', ('cross_role', 'data_swap', 'missing', 'duplicate'))
def test_named_dual_rejects_changed_data_adapter(tmp_path: Path, mutation: str):
    wrapper = _dual(tmp_path / 'good')
    text = wrapper.read_text()
    start = text.index('u_data_AXI4Lite_to_Wishbone (')
    end = text.index(');', start) + 2
    adapter = text[start:end]
    if mutation == 'cross_role':
        adapter, count = re.subn(r'(\.AWADDR\s*\()DATA_AWADDR(\))',
                                 r'\g<1>AWADDR\g<2>', adapter)
        assert count == 1
    elif mutation == 'data_swap':
        adapter = adapter.replace('(DATA_AWADDR)', '(DATA_TEMP)', 1)
        adapter = adapter.replace('(DATA_WDATA)', '(DATA_AWADDR)', 1)
        adapter = adapter.replace('(DATA_TEMP)', '(DATA_WDATA)', 1)
    elif mutation == 'missing':
        adapter = ''
    else:
        adapter = adapter + '\n' + text[text.rfind('AXI4Lite_to_Wishbone #(', 0, start):end]
    changed = tmp_path / 'changed.sv'
    changed.write_text(text[:start] + adapter + text[end:])
    with pytest.raises(ValueError, match='adapter instance set differs|data adapter port edges differ'):
        admit_named_axi4lite_sv_adapter(changed, dual=True)


def test_named_dual_swap_rejects_before_validator(tmp_path: Path):
    original = main.generate_wrapper

    def swapped(*args, **kwargs):
        original(*args, **kwargs)
        output = Path(args[4]) / 'fixture.sv'
        text = output.read_text()
        start = text.index('u_data_AXI4Lite_to_Wishbone (')
        end = text.index(');', start) + 2
        adapter = text[start:end].replace('(DATA_AWADDR)', '(AWADDR)', 1)
        output.write_text(text[:start] + adapter + text[end:])

    with mock.patch.object(main, 'generate_wrapper', side_effect=swapped), \
         pytest.raises(ValueError, match='data adapter port edges differ'):
        _dual(tmp_path)
