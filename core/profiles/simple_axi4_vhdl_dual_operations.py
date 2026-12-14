"""Pure rendered identity operations for named simple AXI4 VHDL Dual."""
from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


def admit_selected_simple_axi4_vhdl_dual_operations(
    instance: str, forward_widths: dict[str, int], feedback_widths: dict[str, int],
) -> None:
    """Compare both 21-edge Processor roles with exact identity operations."""
    if not isinstance(instance, str) or not instance:
        raise OperationError('VHDL simple AXI4 named Dual instance is missing')
    if (len(forward_widths) != 11 or len(feedback_widths) != 10 or
            len(set(forward_widths) | set(feedback_widths)) != 21):
        raise OperationError('VHDL simple AXI4 named Dual channel inventory differs')
    forward = {prefix + name: width for prefix in ('', 'DATA_')
               for name, width in forward_widths.items()}
    feedback = {prefix + name: width for prefix in ('', 'DATA_')
                for name, width in feedback_widths.items()}
    selected = {**forward, **feedback}
    if len(selected) != 42:
        raise OperationError('VHDL simple AXI4 named Dual endpoint inventory differs')
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('VHDL simple AXI4 named Dual port-map boundary differs')
    selected_folded = {name.casefold() for name in selected}
    actual: dict[str, str] = {}
    for line in map_text.splitlines():
        named = re.match(r'\s*([A-Za-z_]\w*)\s*=>', line)
        if named is None or named[1].casefold() not in selected_folded:
            continue
        association = re.fullmatch(
            r'\s*([A-Za-z_]\w*)\s*=>\s*([A-Za-z_]\w*)\s*,?\s*', line)
        if association is None:
            raise OperationError('VHDL simple AXI4 named Dual association differs')
        name, expression = association.groups()
        folded = name.casefold()
        if folded in actual:
            raise OperationError(f'VHDL simple AXI4 named Dual duplicate port: {name}')
        actual[folded] = expression
    targets = []
    for name, width in selected.items():
        channel = 'data' if name.startswith('DATA_') else 'primary'
        operation = 'forward' if name in forward else 'feedback'
        targets.append(Target(name, 'core_port',
                              'out' if name in forward else 'in', width,
                              f'simple_axi4_{channel}_{operation}'))
    plan = OperationPlan(
        'typed-operation-plan/v1', tuple(targets),
        tuple(Net(name, width) for name, width in selected.items()),
        tuple(Operation(name, 'identity', name) for name in selected),
    )
    admit_typed_operations(plan, actual)
