"""Pure rendered-edge admission for named simple AXI4 SV Dual."""

from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


def admit_named_simple_axi4_sv_dual_operations(
    instance: str, forward_widths: dict[str, int], feedback_widths: dict[str, int],
) -> None:
    """Compare both 21-edge Processor channel groups with identity operations."""
    if not isinstance(instance, str) or not instance:
        raise OperationError('simple AXI4 named Dual Processor instance is missing')
    primary = {**forward_widths, **feedback_widths}
    if (len(forward_widths) != 11 or len(feedback_widths) != 10 or
            len(primary) != 21 or
            any(type(width) is not int or width < 1 for width in primary.values())):
        raise OperationError('simple AXI4 named Dual channel profile differs')
    selected = {**primary, **{'DATA_' + name: width for name, width in primary.items()}}
    if len(selected) != 42:
        raise OperationError('simple AXI4 named Dual channel names overlap')

    actual: dict[str, str] = {}
    for line in instance.splitlines():
        named = re.match(r'\s*\.([A-Za-z_]\w*)\b', line)
        if named is None or named[1] not in selected:
            continue
        association = re.fullmatch(r'\s*\.([A-Za-z_]\w*)\s*\(([^()\n]*)\),?\s*', line)
        if association is None:
            raise OperationError('simple AXI4 named Dual port association differs')
        name, expression = association.groups()
        if name in actual:
            raise OperationError(f'simple AXI4 named Dual duplicate port: {name}')
        actual[name] = expression

    def role(name: str) -> str:
        group = 'data' if name.startswith('DATA_') else 'primary'
        channel = name.removeprefix('DATA_')
        direction = 'forward' if channel in forward_widths else 'feedback'
        return f'simple_axi4_{group}_{direction}'

    plan = OperationPlan(
        'typed-operation-plan/v1',
        tuple(Target(name, 'core_port', 'out' if name.removeprefix('DATA_') in forward_widths
                     else 'in', width, role(name)) for name, width in selected.items()),
        tuple(Net(name, width) for name, width in selected.items()),
        tuple(Operation(name, 'identity', name) for name in selected),
    )
    admit_typed_operations(plan, actual)
