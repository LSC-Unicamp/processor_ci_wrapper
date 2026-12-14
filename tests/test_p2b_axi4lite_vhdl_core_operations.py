"""Selected VHDL AXI4-Lite Processor rendered identity edges."""

import re

import pytest

from core.axi4lite_vhdl_core_operations import admit_selected_axi4lite_vhdl_core_operations
from core.make_wrapper import (
    AXI4LITE_CORE_FEEDBACK_WIDTHS, AXI4LITE_FORWARD_WIDTHS,
    generate_instance_vhdl,
)
from core.typed_operation_plan import OperationError
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE, PORTS


MAPPING = {name: name for name in PORTS}


def _admit(instance):
    admit_selected_axi4lite_vhdl_core_operations(
        instance, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)


def test_selected_rendered_edges_and_mutations():
    instance, *_ = generate_instance_vhdl(
        CORE, MAPPING.copy(), use_adapter=True, axi4lite_core_feedback=True)
    _admit(instance)
    for signal, expression in (
        ('AWADDR', 'ARADDR'), ('AWREADY', "'0'"), ('RDATA', 'open'),
    ):
        changed, count = re.subn(
            rf'(?m)^(\s*{signal}\s*=>\s*){signal}\b',
            lambda match: match[1] + expression, instance, count=1)
        assert count == 1
        with pytest.raises(OperationError):
            _admit(changed)


def test_casefolded_vhdl_name_and_selected_hook(monkeypatch):
    casefolded = CORE.replace('AWREADY : in std_logic;',
                              'awready : IN std_logic;')
    assert casefolded != CORE
    instance, *_ = generate_instance_vhdl(
        casefolded, MAPPING.copy(), use_adapter=True,
        axi4lite_core_feedback=True)
    assert 'awready => AWREADY' in instance
    _admit(instance)

    import core.axi4lite_vhdl_core_operations as operations

    def reject(*_args):
        raise OperationError('selected rendered operation rejected')

    monkeypatch.setattr(operations, 'admit_selected_axi4lite_vhdl_core_operations', reject)
    with pytest.raises(OperationError, match='selected rendered operation rejected'):
        generate_instance_vhdl(CORE, MAPPING.copy(), use_adapter=True,
                               axi4lite_core_feedback=True)
    generate_instance_vhdl(CORE, MAPPING.copy(), use_adapter=True)
