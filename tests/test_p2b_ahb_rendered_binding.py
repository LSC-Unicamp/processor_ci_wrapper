"""Pure selected AHB generated-edge controls; HDL observation is mocked."""

from pathlib import Path
import re
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.ahb_rendered_binding import admit_rendered_ahb_single
from test_p1a_ahb_public_profile import render


@pytest.mark.parametrize('vhdl', [False, True])
def test_selected_receipt_accepts_and_rejects_adapter_swap(tmp_path: Path, vhdl: bool):
    with mock.patch('core.ahb_selected_observation.observe_selected_ahb_single',
                    return_value=SimpleNamespace(status='admitted')):
        _, _, wrapper = render(tmp_path / 'good', vhdl=vhdl)
        receipt = admit_rendered_ahb_single(wrapper, is_vhdl=vhdl)
        assert receipt.hdl == ('vhdl' if vhdl else 'sv')
        assert ('HREADYOUT', 'HREADY') in receipt.adapter_edges
        assert ('HRDATA', 'HRDATA') in receipt.processor_edges

        original = main.generate_wrapper

        def swapped(*args, **kwargs):
            original(*args, **kwargs)
            output = Path(args[4]) / ('fixture.vhd' if vhdl else 'fixture.sv')
            text = output.read_text()
            marker = 'ahb2wb_inst : entity' if vhdl else ') ahb2wb_inst ('
            start = text.index(marker)
            end = text.index(');', start) + 2
            adapter = text[start:end]
            if vhdl:
                first = r'(\bHADDR\s*=>\s*)HADDR(\s*,)'
                second = r'(\bHWDATA\s*=>\s*)HWDATA(\s*,)'
            else:
                first = r'(\.HADDR\s*\()HADDR(\)\s*,)'
                second = r'(\.HWDATA\s*\()HWDATA(\)\s*,)'
            adapter, count_addr = re.subn(first, r'\g<1>HWDATA\g<2>', adapter)
            adapter, count_data = re.subn(second, r'\g<1>HADDR\g<2>', adapter)
            assert count_addr == count_data == 1
            output.write_text(text[:start] + adapter + text[end:])

        with mock.patch.object(main, 'generate_wrapper', side_effect=swapped), \
             pytest.raises(ValueError, match='adapter edges differ'):
            render(tmp_path / 'swapped', vhdl=vhdl)


@pytest.mark.parametrize('vhdl', [False, True])
def test_omitted_route_bypasses_receipt(tmp_path: Path, vhdl: bool):
    with mock.patch('core.ahb_rendered_binding.admit_rendered_ahb_single',
                    side_effect=AssertionError('receipt must be bypassed')):
        render(tmp_path, vhdl=vhdl, selected=False)
