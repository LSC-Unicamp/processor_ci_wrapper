"""Pure rendered identity operations for the named AXI4-Lite Dual core."""
from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


def _selected_plan(forward_widths: dict[str, int],
                   feedback_widths: dict[str, int]) -> OperationPlan:
    if (len(forward_widths) != 11 or len(feedback_widths) != 8 or
            len(set(forward_widths) | set(feedback_widths)) != 19):
        raise OperationError('AXI-Lite named Dual channel inventory differs')
    forward = {prefix + name: width for prefix in ('', 'DATA_')
               for name, width in forward_widths.items()}
    feedback = {prefix + name: width for prefix in ('', 'DATA_')
                for name, width in feedback_widths.items()}
    selected = {**forward, **feedback}
    if len(selected) != 38:
        raise OperationError('AXI-Lite named Dual endpoint inventory differs')
    targets = []
    for name, width in selected.items():
        channel = 'data' if name.startswith('DATA_') else 'core'
        operation = 'forward' if name in forward else 'feedback'
        targets.append(Target(name, 'core_port',
                              'out' if name in forward else 'in', width,
                              f'axi4lite_{channel}_{operation}'))
    return OperationPlan(
        'typed-operation-plan/v1',
        tuple(targets),
        tuple(Net(name, width) for name, width in selected.items()),
        tuple(Operation(name, 'identity', name) for name in selected),
    )


def admit_selected_sv_dual_operations(
    instance: str, forward_widths: dict[str, int],
    feedback_widths: dict[str, int],
) -> None:
    """Compare all 38 SV Processor connections with pure identity nets."""
    if not isinstance(instance, str) or not instance:
        raise OperationError('AXI-Lite named Dual SV instance is missing')
    plan = _selected_plan(forward_widths, feedback_widths)
    selected = {target.name for target in plan.targets}
    actual: dict[str, str] = {}
    for line in instance.splitlines():
        named = re.match(r'\s*\.([A-Za-z_]\w*)\b', line)
        if named is None or named[1] not in selected:
            continue
        match = re.fullmatch(r'\s*\.([A-Za-z_]\w*)\s*\(([^()\n]*)\),?\s*', line)
        if match is None:
            raise OperationError('AXI-Lite named Dual SV port association differs')
        name, expression = match.groups()
        if name in actual:
            raise OperationError(f'AXI-Lite named Dual duplicate SV port: {name}')
        actual[name] = expression
    admit_typed_operations(plan, actual)


def admit_selected_vhdl_dual_operations(
    instance: str, forward_widths: dict[str, int],
    feedback_widths: dict[str, int],
) -> None:
    """Compare all 38 case-insensitive VHDL associations with identity nets."""
    if not isinstance(instance, str) or not instance:
        raise OperationError('AXI-Lite named Dual VHDL instance is missing')
    plan = _selected_plan(forward_widths, feedback_widths)
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('AXI-Lite named Dual VHDL port-map boundary differs')
    selected = {target.name.casefold() for target in plan.targets}
    actual: dict[str, str] = {}
    for line in map_text.splitlines():
        named = re.match(r'\s*([A-Za-z_]\w*)\s*=>', line)
        if named is None or named[1].casefold() not in selected:
            continue
        match = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*=>\s*([A-Za-z_]\w*)\s*,?\s*', line)
        if match is None:
            raise OperationError('AXI-Lite named Dual VHDL port association differs')
        name, expression = match.groups()
        folded = name.casefold()
        if folded in actual:
            raise OperationError(f'AXI-Lite named Dual duplicate VHDL port: {name}')
        actual[folded] = expression
    admit_typed_operations(plan, actual)
