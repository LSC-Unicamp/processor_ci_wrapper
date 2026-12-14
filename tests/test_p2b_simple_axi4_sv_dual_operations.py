"""Named simple AXI4 SV Dual rendered identity boundary."""

import re

import pytest

from core.make_wrapper import (
    AXI4_CORE_FEEDBACK_WIDTHS, AXI4_SV_FORWARD_WIDTHS, generate_instance,
)
from core.simple_axi4_sv_dual_operations import admit_named_simple_axi4_sv_dual_operations
from core.typed_operation_plan import OperationError
from test_p2b_simple_axi4_named_dual_complete import MAPPING, SV_CORE
from test_p4a_simple_sv_public_accepted import CHANNELS, source_core


def _admit(instance):
    admit_named_simple_axi4_sv_dual_operations(
        instance, AXI4_SV_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)


def test_named_dual_rendered_identity_edges_and_mutants():
    instance, _, _ = generate_instance(
        SV_CORE, MAPPING.copy(), second_memory=True, use_adapter=True,
        axi4_core_feedback=True, simple_axi4_dual_complete=True)
    _admit(instance)
    for signal, replacement in (
        ('AXI_AWADDR', 'AXI_ARADDR'),
        ('DATA_AXI_AWADDR', 'AXI_AWADDR'),
        ('DATA_AXI_WREADY', "1'b0"),
        ('DATA_AXI_RDATA', ''),
    ):
        changed, count = re.subn(
            rf'(\.{signal}\s*\()[^)]*(\))',
            lambda match: match[1] + replacement + match[2],
            instance, count=1,
        )
        assert count == 1
        with pytest.raises(OperationError):
            _admit(changed)


def test_only_named_dual_consumes_operation_admission(monkeypatch):
    import core.simple_axi4_sv_dual_operations as operations

    def reject(*_args):
        raise OperationError('named Dual rendered operation rejected')

    monkeypatch.setattr(operations, 'admit_named_simple_axi4_sv_dual_operations', reject)
    with pytest.raises(OperationError, match='named Dual rendered operation rejected'):
        generate_instance(SV_CORE, MAPPING.copy(), second_memory=True,
                          use_adapter=True, axi4_core_feedback=True,
                          simple_axi4_dual_complete=True)
    # Unprofiled true and omitted compatibility keep their existing render path.
    generate_instance(SV_CORE, MAPPING.copy(), second_memory=True,
                      use_adapter=True, axi4_core_feedback=True)
    generate_instance(SV_CORE, MAPPING.copy(), second_memory=True,
                      use_adapter=True)
    # The selected Single route has its own independent operation admission.
    single_map = {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS}
    generate_instance(source_core(), single_map, use_adapter=True,
                      axi4_core_feedback=True)
