"""Pure typed-operation admission for the pinned, selected T02x VHDL map.

The held instruction/data request machines are admitted separately. This
module compares port associations and output tie-offs that
typed-operation-plan/v1 can describe exactly. Identity associations to
bridge nets do not admit the bridge's stateful behavior.
"""
from __future__ import annotations

import re

from core.t02x_held_bridge import T02X_PORTS
from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target,
    admit_typed_operations,
)


# name, direction, width, reviewed role, operation, net, constant value.
# The selected header SHA and public source inventory are checked by the
# renderer and public preflight before this table can be used.
PURE_PORTS = (
    ('clk_i', 'in', 1, 'clock', 'identity', 'clk_core', None),
    ('clock_en_i', 'in', 1, 'clock_enable', 'constant', None, 1),
    ('rst_ni', 'in', 1, 'reset_active_low', 'invert1', 'rst_core', None),
    ('test_en_i', 'in', 1, 'test_enable', 'constant', None, 0),
    ('boot_addr_i', 'in', 32, 'boot_address', 'constant', None, 0),
    ('core_id_i', 'in', 4, 'core_id', 'constant', None, 0),
    ('cluster_id_i', 'in', 6, 'cluster_id', 'constant', None, 0),
    ('data_err_i', 'in', 1, 'data_error', 'constant', None, 0),
    ('irq_i', 'in', 1, 'interrupt', 'constant', None, 0),
    ('irq_id_i', 'in', 5, 'interrupt_id', 'constant', None, 0),
    ('irq_ack_o', 'out', 1, 'interrupt_ack', 'open_optional_output', None, None),
    ('irq_id_o', 'out', 5, 'interrupt_id_output', 'open_optional_output', None, None),
    ('irq_sec_i', 'in', 1, 'interrupt_security', 'constant', None, 0),
    ('sec_lvl_o', 'out', 1, 'security_level', 'open_optional_output', None, None),
    ('debug_req_i', 'in', 1, 'debug_request', 'constant', None, 0),
    ('debug_gnt_o', 'out', 1, 'debug_grant', 'open_optional_output', None, None),
    ('debug_rvalid_o', 'out', 1, 'debug_response_valid', 'open_optional_output', None, None),
    ('debug_addr_i', 'in', 15, 'debug_address', 'constant', None, 0),
    ('debug_we_i', 'in', 1, 'debug_write_enable', 'constant', None, 0),
    ('debug_wdata_i', 'in', 32, 'debug_write_data', 'constant', None, 0),
    ('debug_rdata_o', 'out', 32, 'debug_response_data', 'open_optional_output', None, None),
    ('debug_halted_o', 'out', 1, 'debug_halted', 'open_optional_output', None, None),
    ('debug_halt_i', 'in', 1, 'debug_halt', 'constant', None, 0),
    ('debug_resume_i', 'in', 1, 'debug_resume', 'constant', None, 0),
    ('fetch_enable_i', 'in', 1, 'fetch_enable', 'constant', None, 1),
    ('core_busy_o', 'out', 1, 'core_busy', 'open_optional_output', None, None),
    ('ext_perf_counters_i', 'in', 2, 'external_performance_counters', 'constant', None, 0),
)

# Source-resolved widths and roles for the thirteen ports connected to the
# separately admitted held bridge. Identity describes only the port map.
BRIDGE_ENDPOINTS = (
    ('instr_req_o', 'out', 1, 'instruction_request'),
    ('instr_gnt_i', 'in', 1, 'instruction_grant'),
    ('instr_rvalid_i', 'in', 1, 'instruction_response_valid'),
    ('instr_addr_o', 'out', 32, 'instruction_address'),
    ('instr_rdata_i', 'in', 32, 'instruction_response_data'),
    ('data_req_o', 'out', 1, 'data_request'),
    ('data_gnt_i', 'in', 1, 'data_grant'),
    ('data_rvalid_i', 'in', 1, 'data_response_valid'),
    ('data_we_o', 'out', 1, 'data_write_enable'),
    ('data_be_o', 'out', 4, 'data_byte_enable'),
    ('data_addr_o', 'out', 32, 'data_address'),
    ('data_wdata_o', 'out', 32, 'data_write_data'),
    ('data_rdata_i', 'in', 32, 'data_response_data'),
)

PURE_ASSIGNMENTS = (
    ('core_we', 1, 'instruction_write_enable', 0),
    ('core_sel', 4, 'instruction_byte_enable', 15),
    ('core_data_out', 32, 'instruction_write_data', 0),
)


def admit_selected_t02x_pure_operations(instance: str, assignments: str) -> None:
    """Reject a selected render whose pure expressions differ from its plan."""
    if {name for name, *_ in BRIDGE_ENDPOINTS} != set(T02X_PORTS):
        raise OperationError('selected T02x bridge endpoint inventory differs')
    before, marker, remainder = instance.partition('  port map (\n')
    map_text, ending, after = remainder.partition('\n  );')
    if not before or not marker or not ending or after.strip():
        raise OperationError('selected T02x instance port-map boundary differs')
    associations: dict[str, str] = {}
    for line in map_text.splitlines():
        match = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*=>\s*([^,\n]+?)\s*,?\s*', line)
        if match is None or match[1].casefold() in associations:
            raise OperationError('selected T02x port association differs')
        associations[match[1].casefold()] = match[2].strip()
    expected_ports = {row[0] for row in PURE_PORTS} | set(T02X_PORTS)
    if set(associations) != expected_ports:
        raise OperationError('selected T02x port coverage differs')

    targets = [Target(name, 'core_port', direction, width, role,
                      required=kind != 'open_optional_output')
               for name, direction, width, role, kind, _, _ in PURE_PORTS]
    operations = [Operation(name, kind, net, value)
                  for name, _, _, _, kind, net, value in PURE_PORTS]
    actual = {name: associations[name] for name, *_ in PURE_PORTS}
    nets = [Net('clk_core', 1), Net('rst_core', 1)]
    for name, direction, width, role in BRIDGE_ENDPOINTS:
        net = T02X_PORTS[name]
        targets.append(Target(name, 'core_port', direction, width, role))
        operations.append(Operation(name, 'identity', net))
        nets.append(Net(net, width))
        actual[name] = associations[name]
    for name, width, role, value in PURE_ASSIGNMENTS:
        targets.append(Target(name, 'assignment', 'out', width, role))
        operations.append(Operation(name, 'constant', value=value))
        matches = re.findall(rf'(?m)^\s*{re.escape(name)}\s*<=\s*([^;\n]+);', assignments)
        if len(matches) != 1:
            raise OperationError(f'selected T02x output assignment differs: {name}')
        actual[name] = matches[0]
    plan = OperationPlan('typed-operation-plan/v1', tuple(targets),
                         tuple(nets), tuple(operations))
    admit_typed_operations(plan, actual)
