"""Pure post-render clock/reset admission for named VHDL AXI profiles."""

from __future__ import annotations

import re

from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


_SCALARS = frozenset({'clk_i', 'rst_ni'})


def admit_selected_vhdl_axi_scalars(instance: str) -> None:
    """Require the two rendered Processor scalar associations to be typed.

    The selected source/topology and all bus associations are admitted by
    separate guards. This checks only the actual emitted VHDL port map.
    """
    if not isinstance(instance, str) or not instance:
        raise OperationError('named VHDL AXI Processor instance is missing')
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('named VHDL AXI Processor port-map boundary differs')

    actual: dict[str, str] = {}
    for line in map_text.splitlines():
        named = re.match(r'\s*([A-Za-z_]\w*)\s*=>', line)
        if named is None or named[1].casefold() not in _SCALARS:
            continue
        association = re.fullmatch(
            r'\s*([A-Za-z_]\w*)\s*=>\s*(.*?)\s*,?\s*', line)
        if association is None:
            raise OperationError('named VHDL AXI scalar association differs')
        name, expression = association.groups()
        folded = name.casefold()
        if folded in actual:
            raise OperationError(f'named VHDL AXI duplicate scalar port: {name}')
        actual[folded] = expression

    plan = OperationPlan(
        'typed-operation-plan/v1',
        (Target('clk_i', 'core_port', 'in', 1, 'processor_clock'),
         Target('rst_ni', 'core_port', 'in', 1, 'processor_reset')),
        (Net('clk_core', 1), Net('rst_core', 1)),
        (Operation('clk_i', 'identity', 'clk_core'),
         Operation('rst_ni', 'invert1', 'rst_core')),
    )
    admit_typed_operations(plan, actual)
