"""Pure selected adapter binding controls; HDL top observation is mocked."""

from pathlib import Path
import re
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.axi4lite_sv_adapter_receipt import admit_named_axi4lite_sv_single_adapter
from test_p1a_axi4lite_public_single_reset import render as selected_render
from test_p4a_axi4lite_public_sv_core_optin import _run as compatibility_render


def _selected(root: Path) -> Path:
    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single',
                    return_value=SimpleNamespace(status='admitted')):
        return selected_render(root)[2]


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
    with mock.patch('core.axi4lite_sv_adapter_receipt.admit_named_axi4lite_sv_single_adapter',
                    side_effect=AssertionError('named-only adapter receipt called')):
        compatibility_render(tmp_path / 'omitted', base)
        compatibility_render(tmp_path / 'false',
                             {**base, 'decoupled_write_opt_in': False})
        compatibility_render(tmp_path / 'unprofiled',
                             {**base, 'decoupled_write_opt_in': True})
