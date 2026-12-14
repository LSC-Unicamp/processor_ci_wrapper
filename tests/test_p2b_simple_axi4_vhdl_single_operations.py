"""Selected simple AXI4 VHDL Single rendered identity boundary."""

import re

import pytest

from core.make_wrapper import (
    AXI4_CORE_FEEDBACK_WIDTHS, AXI4_VHDL_SIMPLE_FORWARD_WIDTHS,
    generate_instance_vhdl,
)
from core.simple_axi4_vhdl_single_operations import (
    admit_selected_simple_axi4_vhdl_single_operations,
)
from core.typed_operation_plan import OperationError
from test_p4a_simple_vhdl_public_accepted import CHANNELS, _core


MAPPING = {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS}


def _admit(instance):
    admit_selected_simple_axi4_vhdl_single_operations(
        instance, AXI4_VHDL_SIMPLE_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)


def test_selected_rendered_identity_edges_and_mutants():
    instance, *_ = generate_instance_vhdl(
        _core(), MAPPING.copy(), use_adapter=True, axi4_core_feedback=True)
    _admit(instance)
    for signal, expression in (
        ('AXI_AWADDR', 'AXI_ARADDR'),
        ('AXI_WREADY', "'0'"),
        ('AXI_RDATA', 'open'),
    ):
        changed, count = re.subn(
            rf'(?m)^(\s*{signal}\s*=>\s*){signal}\b',
            lambda match: match[1] + expression, instance, count=1,
        )
        assert count == 1
        with pytest.raises(OperationError):
            _admit(changed)


def test_casefolded_name_and_selected_hook(monkeypatch):
    source = _core()
    casefolded = source.replace('AXI_AWREADY : in std_logic;',
                                'axi_awready : IN std_logic;', 1)
    assert casefolded != source
    instance, *_ = generate_instance_vhdl(
        casefolded, MAPPING.copy(), use_adapter=True, axi4_core_feedback=True)
    assert 'axi_awready => AXI_AWREADY' in instance
    _admit(instance)

    import core.simple_axi4_vhdl_single_operations as operations

    def reject(*_args):
        raise OperationError('simple AXI4 rendered operation rejected')

    monkeypatch.setattr(operations, 'admit_selected_simple_axi4_vhdl_single_operations', reject)
    with pytest.raises(OperationError, match='simple AXI4 rendered operation rejected'):
        generate_instance_vhdl(source, MAPPING.copy(), use_adapter=True,
                               axi4_core_feedback=True)
    generate_instance_vhdl(source, MAPPING.copy(), use_adapter=True)
