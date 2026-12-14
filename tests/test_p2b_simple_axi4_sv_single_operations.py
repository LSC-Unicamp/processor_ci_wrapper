"""Selected simple AXI4 SV Single rendered identity boundary."""

import re

import pytest

from core.make_wrapper import generate_instance
from core.simple_axi4_sv_single_operations import (
    admit_selected_simple_axi4_sv_single_operations,
)
from core.typed_operation_plan import OperationError
from test_p4a_simple_sv_public_accepted import CHANNELS, source_core
from core.make_wrapper import AXI4_CORE_FEEDBACK_WIDTHS, AXI4_SV_FORWARD_WIDTHS


MAPPING = {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS}


def _admit(instance):
    admit_selected_simple_axi4_sv_single_operations(
        instance, AXI4_SV_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)


def test_selected_rendered_identity_edges_and_mutants():
    instance, _, _ = generate_instance(
        source_core(), MAPPING.copy(), use_adapter=True, axi4_core_feedback=True)
    _admit(instance)
    for signal, replacement in (
        ('AXI_AWADDR', 'AXI_ARADDR'),
        ('AXI_WREADY', "1'b0"),
        ('AXI_RDATA', ''),
    ):
        changed, count = re.subn(
            rf'(\.{signal}\s*\()[^)]*(\))',
            lambda match: match[1] + replacement + match[2],
            instance, count=1,
        )
        assert count == 1
        with pytest.raises(OperationError):
            _admit(changed)


def test_only_selected_single_consumes_operation_admission(monkeypatch):
    import core.simple_axi4_sv_single_operations as operations

    def reject(*_args):
        raise OperationError('simple AXI4 rendered operation rejected')

    monkeypatch.setattr(operations, 'admit_selected_simple_axi4_sv_single_operations', reject)
    with pytest.raises(OperationError, match='simple AXI4 rendered operation rejected'):
        generate_instance(source_core(), MAPPING.copy(), use_adapter=True,
                          axi4_core_feedback=True)
    # Omitted compatibility does not select a typed operation plan.
    generate_instance(source_core(), MAPPING.copy(), use_adapter=True)
