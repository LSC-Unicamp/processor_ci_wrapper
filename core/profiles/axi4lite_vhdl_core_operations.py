"""Pure rendered-operation admission for selected VHDL AXI4-Lite Single."""
from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


def admit_selected_axi4lite_vhdl_core_operations(
    instance: str, forward_widths: dict[str, int], feedback_widths: dict[str, int],
) -> None:
    """Check the nineteen rendered Processor edges against identity operations.

    Source port type, width, direction and authored alias admission happens in
    the caller. Stateful adapter operations are outside this pure plan.
    """
    if not isinstance(instance, str) or not instance:
        raise OperationError('VHDL AXI-Lite selected Processor instance is missing')
    selected = {**forward_widths, **feedback_widths}
    if (len(forward_widths) != 11 or len(feedback_widths) != 8 or
            len(selected) != 19 or any(type(width) is not int or width < 1
                                    for width in selected.values())):
        raise OperationError('VHDL AXI-Lite selected core profile differs')
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('VHDL AXI-Lite selected port-map boundary differs')
    selected_folded = {name.casefold(): name for name in selected}
    actual: dict[str, str] = {}
    for line in map_text.splitlines():
        named = re.match(r'\s*([A-Za-z_]\w*)\s*=>', line)
        if named is None or named[1].casefold() not in selected_folded:
            continue
        match = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*=>\s*([A-Za-z_]\w*)\s*,?\s*', line)
        if match is None:
            raise OperationError('VHDL AXI-Lite selected port association differs')
        name, expression = match.groups()
        folded = name.casefold()
        if folded in actual:
            raise OperationError(f'VHDL AXI-Lite duplicate selected port: {name}')
        actual[folded] = expression
    plan = OperationPlan(
        'typed-operation-plan/v1',
        tuple(Target(name, 'core_port', 'out' if name in forward_widths else 'in',
                     width, 'axi4lite_core_forward' if name in forward_widths
                     else 'axi4lite_core_feedback') for name, width in selected.items()),
        tuple(Net(name, width) for name, width in selected.items()),
        tuple(Operation(name, 'identity', name) for name in selected),
    )
    admit_typed_operations(plan, actual)
