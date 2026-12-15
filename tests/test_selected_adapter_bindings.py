"""Selected AHB and AXI4-Lite adapter binding checks."""

from __future__ import annotations

# test_p2b_ahb_rendered_binding.py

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

# test_p2b_axi4lite_dual_operations.py

import re

import pytest

import core.axi4lite_dual_operations as operations

from core.make_wrapper import (
    AXI4LITE_CORE_FEEDBACK_WIDTHS, AXI4LITE_FORWARD_WIDTHS,
    generate_instance, generate_instance_vhdl,
)

from core.typed_operation_plan import OperationError

from test_p4a_axi4lite_generated_sv_dual_smoke import CHANNELS, CORE as SV_CORE

from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS

from test_p4a_axi4lite_public_vhdl_dual_optin import CORE_DUAL as VHDL_CORE, DATA_PORTS

@pytest.mark.parametrize('vhdl', [False, True])
def test_named_dual_rendered_identity_edges_and_mutants(vhdl):
    source = VHDL_CORE if vhdl else SV_CORE
    names = PORTS + DATA_PORTS if vhdl else (
        CHANNELS + tuple('DATA_' + name for name in CHANNELS))
    render = generate_instance_vhdl if vhdl else generate_instance
    admit = (operations.admit_selected_vhdl_dual_operations if vhdl
             else operations.admit_selected_sv_dual_operations)
    instance, *_ = render(
        source, {name: name for name in names}, use_adapter=True,
        second_memory=True, axi4lite_core_feedback=True,
        axi4lite_dual_complete=True)
    admit(instance, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)
    for signal, substitute in (
        ('AWADDR', 'DATA_AWADDR'),
        ('DATA_AWREADY', 'AWREADY'),
        ('DATA_RDATA', 'open'),
    ):
        if vhdl:
            pattern = rf'(?m)^(\s*{signal}\s*=>\s*){signal}\b'
        else:
            pattern = rf'(?m)^(\s*\.{signal}\s*\(\s*){signal}(\s*\))'
        changed, count = re.subn(
            pattern,
            lambda match: match[1] + substitute + (match[2] if not vhdl else ''),
            instance, count=1)
        assert count == 1
        with pytest.raises(OperationError):
            admit(changed, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)
    if vhdl:
        mixed = source.replace('DATA_AWREADY : in std_logic;',
                               'data_awready : IN std_logic;')
        assert mixed != source
        casefolded, *_ = render(
            mixed, {name: name for name in names}, use_adapter=True,
            second_memory=True, axi4lite_core_feedback=True,
            axi4lite_dual_complete=True)
        assert 'data_awready => DATA_AWREADY' in casefolded
        admit(casefolded, AXI4LITE_FORWARD_WIDTHS,
              AXI4LITE_CORE_FEEDBACK_WIDTHS)

@pytest.mark.parametrize('vhdl', [False, True])
def test_only_named_dual_calls_rendered_operation_hook(monkeypatch, vhdl):
    source = VHDL_CORE if vhdl else SV_CORE
    names = PORTS + DATA_PORTS if vhdl else (
        CHANNELS + tuple('DATA_' + name for name in CHANNELS))
    render = generate_instance_vhdl if vhdl else generate_instance
    hook = ('admit_selected_vhdl_dual_operations' if vhdl
            else 'admit_selected_sv_dual_operations')

    def reject(*_args):
        raise OperationError('selected Dual expression rejected')

    monkeypatch.setattr(operations, hook, reject)
    options = {'use_adapter': True, 'second_memory': True,
               'axi4lite_core_feedback': True}
    with pytest.raises(OperationError, match='selected Dual expression rejected'):
        render(source, {name: name for name in names},
               axi4lite_dual_complete=True, **options)
    render(source, {name: name for name in names}, **options)

# test_p2b_axi4lite_feedback_width.py

import re

import pytest

from core.make_wrapper import generate_instance

from test_p4a_axi4lite_generated_sv_core_smoke import CORE

from test_p4a_axi4lite_generated_sv_dual_smoke import CORE as DUAL_CORE, CHANNELS

FEEDBACK = ("AWREADY", "WREADY", "BRESP", "BVALID", "ARREADY",
            "RDATA", "RRESP", "RVALID")

FORWARD = ("AWADDR", "AWPROT", "AWVALID", "WDATA", "WSTRB", "WVALID",
           "BREADY", "ARADDR", "ARPROT", "ARVALID", "RREADY")

MAP = {name: name for name in (*FEEDBACK, *FORWARD)}

OPTIONS = {"use_adapter": True, "instance_name": "Processor"}

def test_exact_feedback_widths_bind_all_eight_inputs():
    instance, _, _ = generate_instance(
        CORE, MAP.copy(), axi4lite_core_feedback=True, **OPTIONS)
    for name in FEEDBACK:
        assert re.search(rf"\.{name}\s+\({name}\)", instance)

@pytest.mark.parametrize("before,after,signal,expected", [
    ("logic AWREADY", "logic [1:0] AWREADY", "AWREADY", 1),
    ("logic [1:0] BRESP", "logic [2:0] BRESP", "BRESP", 2),
    ("logic [31:0] RDATA", "logic [15:0] RDATA", "RDATA", 32),
    ("logic AWREADY", "logic [READY_WIDTH-1:0] AWREADY", "AWREADY", 1),
    ("logic [1:0] BRESP", "logic [RESP_WIDTH-1:0] BRESP", "BRESP", 2),
    ("logic AWREADY", "logic AWREADY [0:0]", "AWREADY", 1),
    ("logic [31:0] RDATA", "logic RDATA [31:0]", "RDATA", 32),
])
def test_wrong_or_unresolved_feedback_width_fails_only_selected_path(
        before, after, signal, expected):
    changed = CORE.replace(before, after, 1)
    assert changed != CORE
    with pytest.raises(ValueError, match=rf"{signal} width {expected}"):
        generate_instance(changed, MAP.copy(), axi4lite_core_feedback=True,
                          **OPTIONS)
    # Legacy generation has no feedback contract and retains its old route.
    generate_instance(changed, MAP.copy(), **OPTIONS)

def test_selected_forward_width_and_alias_are_checked_for_core_and_dual():
    selections = ((CORE, MAP, False),
                  (DUAL_CORE, {name: name for name in (
                      *CHANNELS, *("DATA_" + name for name in CHANNELS))}, True))
    for source, mapping, dual in selections:
        narrowed = source.replace("output logic [31:0] AWADDR",
                                  "output logic [15:0] AWADDR", 1)
        assert narrowed != source
        with pytest.raises(ValueError, match=r"AXI-Lite forward requires AWADDR width 32"):
            generate_instance(narrowed, mapping.copy(), second_memory=dual,
                              axi4lite_core_feedback=True, **OPTIONS)
        generate_instance(narrowed, mapping.copy(), second_memory=dual, **OPTIONS)
        with pytest.raises(ValueError, match=r"AXI-Lite forward has ambiguous mapping for AWADDR"):
            generate_instance(source, {**mapping, "extra": "AWADDR"},
                              second_memory=dual, axi4lite_core_feedback=True,
                              **OPTIONS)
        if dual:
            narrowed_data = source.replace("output logic [31:0] DATA_AWADDR",
                                           "output logic [15:0] DATA_AWADDR", 1)
            assert narrowed_data != source
            with pytest.raises(ValueError, match=r"AXI-Lite forward requires DATA_AWADDR width 32"):
                generate_instance(narrowed_data, mapping.copy(), second_memory=True,
                                  axi4lite_core_feedback=True, **OPTIONS)
