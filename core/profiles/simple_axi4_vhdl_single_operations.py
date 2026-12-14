"""Pure rendered-edge admission for selected simple AXI4 VHDL Single."""

from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


def admit_selected_simple_axi4_vhdl_single_operations(
    instance: str, forward_widths: dict[str, int], feedback_widths: dict[str, int],
) -> None:
    """Compare all 21 rendered Processor channel edges with identity operations.

    The caller has already checked selected source types, widths, directions,
    and authored aliases. VHDL port names and identities are case-insensitive.
    """
    if not isinstance(instance, str) or not instance:
        raise OperationError('VHDL simple AXI4 selected Processor instance is missing')
    selected = {**forward_widths, **feedback_widths}
    if (len(forward_widths) != 11 or len(feedback_widths) != 10 or
            len(selected) != 21 or
            any(type(width) is not int or width < 1 for width in selected.values())):
        raise OperationError('VHDL simple AXI4 selected Single channel profile differs')
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('VHDL simple AXI4 selected port-map boundary differs')

    selected_folded = {name.casefold(): name for name in selected}
    actual: dict[str, str] = {}
    for line in map_text.splitlines():
        named = re.match(r'\s*([A-Za-z_]\w*)\s*=>', line)
        if named is None or named[1].casefold() not in selected_folded:
            continue
        association = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*=>\s*([A-Za-z_]\w*)\s*,?\s*', line)
        if association is None:
            raise OperationError('VHDL simple AXI4 selected port association differs')
        name, expression = association.groups()
        folded = name.casefold()
        if folded in actual:
            raise OperationError(f'VHDL simple AXI4 duplicate selected port: {name}')
        actual[folded] = expression

    plan = OperationPlan(
        'typed-operation-plan/v1',
        tuple(Target(name, 'core_port', 'out' if name in forward_widths else 'in',
                     width, 'simple_axi4_forward' if name in forward_widths
                     else 'simple_axi4_feedback') for name, width in selected.items()),
        tuple(Net(name, width) for name, width in selected.items()),
        tuple(Operation(name, 'identity', name) for name in selected),
    )
    admit_typed_operations(plan, actual)
