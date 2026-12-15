"""Pure rendered-edge admission for selected simple AXI4 SV Single."""

from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


def admit_selected_simple_axi4_sv_single_operations(
    instance: str, forward_widths: dict[str, int], feedback_widths: dict[str, int],
) -> None:
    """Compare all 21 emitted Processor channel edges with identity operations.

    Source ports and the authored mapping have already passed the selected
    direction, width, and uniqueness guards. This checks the rendered instance.
    """
    if not isinstance(instance, str) or not instance:
        raise OperationError('simple AXI4 selected Processor instance is missing')
    selected = {**forward_widths, **feedback_widths}
    if (len(forward_widths) != 11 or len(feedback_widths) != 10 or
            len(selected) != 21 or
            any(type(width) is not int or width < 1 for width in selected.values())):
        raise OperationError('simple AXI4 selected Single channel profile differs')

    actual: dict[str, str] = {}
    for line in instance.splitlines():
        named = re.match(r'\s*\.([A-Za-z_]\w*)\b', line)
        if named is None or named[1] not in selected:
            continue
        association = re.fullmatch(r'\s*\.([A-Za-z_]\w*)\s*\(([^()\n]*)\),?\s*', line)
        if association is None:
            raise OperationError('simple AXI4 selected port association differs')
        name, expression = association.groups()
        if name in actual:
            raise OperationError(f'simple AXI4 duplicate selected port: {name}')
        actual[name] = expression

    plan = OperationPlan(
        'typed-operation-plan/v1',
        tuple(Target(name, 'core_port', 'out' if name in forward_widths else 'in',
                     width, 'simple_axi4_forward' if name in forward_widths
                     else 'simple_axi4_feedback') for name, width in selected.items()),
        tuple(Net(name, width) for name, width in selected.items()),
        tuple(Operation(name, 'identity', name) for name in selected),
    )
    admit_typed_operations(plan, actual)
