"""Selected rendered AXI4-Lite Processor identity-edge admission."""

import pytest

from core.axi4lite_sv_core_operations import admit_selected_axi4lite_sv_core_operations
from core.make_wrapper import (
    AXI4LITE_CORE_FEEDBACK_WIDTHS, AXI4LITE_FORWARD_WIDTHS, generate_instance,
)
from core.typed_operation_plan import OperationError
from test_p4a_axi4lite_generated_sv_core_smoke import CORE


NAMES = (*AXI4LITE_FORWARD_WIDTHS, *AXI4LITE_CORE_FEEDBACK_WIDTHS)
MAPPING = {name: name for name in NAMES}


def _admit(instance):
    admit_selected_axi4lite_sv_core_operations(
        instance, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)


def test_selected_rendered_identity_edges_and_mutants():
    instance, _, _ = generate_instance(
        CORE, MAPPING.copy(), use_adapter=True, axi4lite_core_feedback=True)
    _admit(instance)
    for before, after in (
        ('.AWADDR  (AWADDR)', '.AWADDR  (ARADDR)'),
        ('.AWREADY (AWREADY)', '.AWREADY (1\'b0)'),
        ('.RDATA   (RDATA)', '.RDATA   ()'),
    ):
        # The formatter pads names according to the longest source port.
        import re
        signal = before.split()[0][1:]
        changed, count = re.subn(
            rf'\.{signal}\s+\([^)]*\)', after, instance, count=1)
        assert count == 1
        with pytest.raises(OperationError):
            _admit(changed)


def test_selected_generator_consumes_operation_admission(monkeypatch):
    import core.axi4lite_sv_core_operations as operations

    def reject(*_args):
        raise OperationError('selected rendered operation rejected')

    monkeypatch.setattr(operations, 'admit_selected_axi4lite_sv_core_operations', reject)
    with pytest.raises(OperationError, match='selected rendered operation rejected'):
        generate_instance(CORE, MAPPING.copy(), use_adapter=True,
                          axi4lite_core_feedback=True)
    # Omitted compatibility has no selected operation plan.
    generate_instance(CORE, MAPPING.copy(), use_adapter=True)
