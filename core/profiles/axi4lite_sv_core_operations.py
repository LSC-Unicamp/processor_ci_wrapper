"""Pure operation admission for the selected 32-bit SV AXI4-Lite core edge."""
from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


def admit_selected_axi4lite_sv_core_operations(
    instance: str, forward_widths: dict[str, int],
    feedback_widths: dict[str, int],
) -> None:
    """Require each selected Processor edge to retain its exact identity net.

    The caller has already checked source port width, direction and aliases.
    This check consumes the rendered instance before candidate promotion.
    """
    if not isinstance(instance, str) or not instance:
        raise OperationError('AXI-Lite selected Processor instance is missing')
    selected = {**forward_widths, **feedback_widths}
    if (len(forward_widths) != 11 or len(feedback_widths) != 8 or
            len(selected) != 19 or any(type(width) is not int or width < 1
                                    for width in selected.values())):
        raise OperationError('AXI-Lite selected core profile differs')
    actual: dict[str, str] = {}
    for line in instance.splitlines():
        named = re.match(r'\s*\.([A-Za-z_]\w*)\b', line)
        if named is None or named[1] not in selected:
            continue
        match = re.fullmatch(r'\s*\.([A-Za-z_]\w*)\s*\(([^()\n]*)\),?\s*', line)
        if match is None:
            raise OperationError('AXI-Lite selected port association differs')
        name, expression = match.groups()
        if name in actual:
            raise OperationError(f'AXI-Lite duplicate selected port: {name}')
        actual[name] = expression
    plan = OperationPlan(
        'typed-operation-plan/v1',
        tuple(Target(name, 'core_port', 'out' if name in forward_widths else 'in',
                     width, 'axi4lite_core_forward' if name in forward_widths
                     else 'axi4lite_core_feedback') for name, width in selected.items()),
        tuple(Net(name, width) for name, width in selected.items()),
        tuple(Operation(name, 'identity', name) for name in selected),
    )
    admit_typed_operations(plan, actual)
