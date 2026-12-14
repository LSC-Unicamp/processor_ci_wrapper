"""Pure rendered-identity admission for both named AXI4-Lite Dual roles."""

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
