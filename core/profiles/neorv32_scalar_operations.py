"""Selected NEORV32 VHDL scalar-edge admission, separate from record bridging."""
from __future__ import annotations

import re

from core.neorv32_record_binding import CONNECTIONS
from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


# The selected CPU/header and all 47 generic values are pinned by the public
# preflight and renderer before this comparison runs. Trace and bus records
# cannot honestly be described by the pure typed-operation-plan/v1.
SCALAR_EDGES = (
    ('clk_i', 'in', 1, 'clock', 'identity', 'clk_core', None),
    ('rstn_i', 'in', 1, 'reset_active_low', 'invert1', 'rst_core', None),
    ('sleep_o', 'out', 1, 'sleep_status', 'open_optional_output', None, None),
    ('msi_i', 'in', 1, 'software_interrupt', 'constant', None, 0),
    ('mei_i', 'in', 1, 'external_interrupt', 'constant', None, 0),
    ('mti_i', 'in', 1, 'timer_interrupt', 'constant', None, 0),
    ('firq_i', 'in', 16, 'fast_interrupts', 'constant', None, 0),
    ('dbi_i', 'in', 1, 'debug_interrupt', 'constant', None, 0),
)


def admit_rendered_scalar_operations(instance: str) -> None:
    """Compare selected scalar edges with actual rendered port expressions."""
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('NEORV32 selected port-map boundary differs')
    associations: dict[str, str] = {}
    for line in map_text.splitlines():
        match = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*=>\s*([^,\n]+?)\s*,?\s*', line)
        if match is None or match[1].casefold() in associations:
            raise OperationError('NEORV32 selected port association differs')
        associations[match[1].casefold()] = match[2].strip()
    if set(associations) != set(CONNECTIONS):
        raise OperationError('NEORV32 selected port coverage differs')
    record_edges = set(CONNECTIONS) - {row[0] for row in SCALAR_EDGES}
    for name in record_edges:
        if associations[name].casefold() != CONNECTIONS[name].casefold():
            raise OperationError(f'NEORV32 selected record edge differs: {name}')
    targets = tuple(Target(name, 'core_port', direction, width, role,
                           required=kind != 'open_optional_output')
                    for name, direction, width, role, kind, _, _ in SCALAR_EDGES)
    operations = tuple(Operation(name, kind, net, value)
                       for name, _, _, _, kind, net, value in SCALAR_EDGES)
    plan = OperationPlan('typed-operation-plan/v1', targets,
                         (Net('clk_core', 1), Net('rst_core', 1)), operations)
    admit_typed_operations(plan, {name: associations[name] for name, *_ in SCALAR_EDGES})
