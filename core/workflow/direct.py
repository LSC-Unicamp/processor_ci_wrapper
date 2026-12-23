"""Pinned direct Wishbone bindings for the two certified real-core routes."""

from __future__ import annotations

from pathlib import Path

from core.checked_sv_instance import _PICO_PORTS, _PICO_WB_SHA256, render_checked_sv_instance
from core.interface_plan import (
    ConnectionPlan, DirectBinding, EndpointPolicy, InterfaceSpec,
    OptionalInputTieOff, PortSpec, UnusedOptionalOutput,
)
from core.make_wrapper import generate_wrapper
from core.workflow.initial import WorkflowInputError


PICO_PARAMETERS = {
    'ENABLE_COUNTERS': 1, 'ENABLE_COUNTERS64': 1,
    'ENABLE_REGS_16_31': 1, 'ENABLE_REGS_DUALPORT': 1,
    'TWO_STAGE_SHIFT': 1, 'BARREL_SHIFTER': 0,
    'TWO_CYCLE_COMPARE': 0, 'TWO_CYCLE_ALU': 0,
    'COMPRESSED_ISA': 0, 'CATCH_MISALIGN': 1,
    'CATCH_ILLINSN': 1, 'ENABLE_PCPI': 0,
    'ENABLE_MUL': 0, 'ENABLE_FAST_MUL': 0,
    'ENABLE_DIV': 0, 'ENABLE_IRQ': 0,
    'ENABLE_IRQ_QREGS': 1, 'ENABLE_IRQ_TIMER': 1,
    'ENABLE_TRACE': 0, 'REGS_INIT_ZERO': 0,
    'MASKED_IRQ': 0, 'LATCHED_IRQ': 0xffffffff,
    'PROGADDR_RESET': 0, 'PROGADDR_IRQ': 0x10,
    'STACKADDR': 0xffffffff,
}
PICO_MAP = {
    'wb_clk_i': 'clk_core', 'wb_rst_i': 'rst_core',
    'wbm_cyc_o': 'core_cyc', 'wbm_stb_o': 'core_stb',
    'wbm_we_o': 'core_we', 'wbm_sel_o': 'core_sel',
    'wbm_adr_o': 'core_addr', 'wbm_dat_o': 'core_data_out',
    'wbm_ack_i': 'core_ack', 'wbm_dat_i': 'core_data_in',
}
PICO_INPUTS = (('pcpi_wr', 1), ('pcpi_rd', 32), ('pcpi_wait', 1),
               ('pcpi_ready', 1), ('irq', 32))
PICO_OUTPUTS = (('trap', 1), ('pcpi_valid', 1), ('pcpi_insn', 32),
                ('pcpi_rs1', 32), ('pcpi_rs2', 32), ('eoi', 32),
                ('trace_valid', 1), ('trace_data', 36), ('mem_instr', 1))
PICO_POLICY = EndpointPolicy(
    'endpoint-policy/v1',
    tuple(OptionalInputTieOff(name, width, 0) for name, width in PICO_INPUTS),
    tuple(UnusedOptionalOutput(name, width) for name, width in PICO_OUTPUTS),
)
PICO_SPEC = InterfaceSpec('interface-spec/v1', 'wishbone-classic', (
    PortSpec('clk_core', 'input', 1, 'clock'),
    PortSpec('rst_core', 'input', 1, 'reset'),
    PortSpec('core_cyc', 'output', 1, 'unified'),
    PortSpec('core_stb', 'output', 1, 'unified'),
    PortSpec('core_we', 'output', 1, 'unified'),
    PortSpec('core_sel', 'output', 4, 'unified'),
    PortSpec('core_addr', 'output', 32, 'unified'),
    PortSpec('core_data_out', 'output', 32, 'unified'),
    PortSpec('core_ack', 'input', 1, 'unified'),
    PortSpec('core_data_in', 'input', 32, 'unified'),
))
PICO_PLAN = ConnectionPlan('connection-plan/v1', tuple(
    DirectBinding(signal, port) for port, signal in PICO_MAP.items()))


def _ports(interface: dict) -> dict[str, tuple[str, int]]:
    spec = interface.get('interface')
    if interface.get('status') != 'ok' or not isinstance(spec, dict):
        raise WorkflowInputError('direct route requires selected-top port evidence')
    ports = spec['ports']
    result = {row['name']: (row['direction'], row['width']) for row in ports}
    if len(result) != len(ports):
        raise WorkflowInputError('direct route has duplicate selected ports')
    return result


def pico_bindings(project: dict, interface: dict) -> list[dict]:
    if (project['frontend'] != 'verilator' or project['top'] != 'picorv32_wb'
            or len(project['source_hashes']) != 1
            or project['source_hashes'][0][1] != _PICO_WB_SHA256
            or project['verilog_params'] or project['vhdl_generics']
            or _ports(interface) != {name: (direction, width)
                                     for name, direction, width in _PICO_PORTS}):
        raise WorkflowInputError('PicoRV32 direct route differs from its pinned 24-port profile')
    return [
        {'core_port': name,
         'wrapper_signal': PICO_MAP.get(name, "0" if direction == 'input' else ''),
         'operation': ('identity' if name in PICO_MAP else
                       'constant_zero' if direction == 'input' else 'unused_output')}
        for name, direction, _ in _PICO_PORTS
    ]


def render_pico(source: Path, output_dir: Path) -> Path:
    wrapper_roles = {port.name: port.role for port in PICO_SPEC.ports}
    roles = {name: wrapper_roles[PICO_MAP[name]] if name in PICO_MAP else 'other'
             for name, _, _ in _PICO_PORTS}
    checked = render_checked_sv_instance(
        source, 'picorv32_wb', roles=roles, wrapper_spec=PICO_SPEC,
        plan=PICO_PLAN, expected_source_sha256=_PICO_WB_SHA256,
        parameter_overrides=PICO_PARAMETERS, endpoint_policy=PICO_POLICY)
    if checked.assignments or checked.declarations:
        raise WorkflowInputError('PicoRV32 direct renderer emitted extra expressions')
    generate_wrapper('pico', checked.instance, 'Wishbone', False, str(output_dir),
                     '', '', is_vhdl=False)
    return output_dir / 'pico.sv'


def vex_bindings(project: dict, interface: dict) -> list[dict]:
    from core import vexriscv_dual_admission as pin
    from core.vexriscv_dual_selected_renderer import _current_plan
    from core.vexriscv_dual_direct_plan import portable_vexriscv_dual_plan
    from core.workflow.vex_publication import VARIANTS

    if (project['frontend'] != 'verilator' or project['top'] != 'VexRiscv'
            or (Path(project['source_root']) != pin._CHECKOUT
                and not project.get('discovery_report_path'))
            or project['source_revision'] not in VARIANTS
            or project['source_hashes'] != [['VexRiscv.v', VARIANTS[project['source_revision']][0]]]
            or project['verilog_params'] or project['vhdl_generics']
            or _ports(interface) != {name: (direction, width)
                                     for name, direction, width, *_ in pin._PORTS}):
        raise WorkflowInputError('VexRiscv direct route differs from its pinned 27-port profile')
    plan = (portable_vexriscv_dual_plan(project['source_hashes'][0][1])
            if project.get('discovery_report_path')
            else _current_plan())
    return [{'core_port': row.port, 'wrapper_signal': row.target or '',
             'operation': row.operation} for row in plan.bindings]


def render_vex(output_dir: Path, *, source_sha256: str | None = None) -> Path:
    from core.vexriscv_dual_selected_renderer import (
        _current_plan, render_selected_vexriscv_dual_simulation,
    )
    from core.vexriscv_dual_direct_plan import portable_vexriscv_dual_plan

    path = output_dir / 'VexRiscv.sv'
    path.write_text(render_selected_vexriscv_dual_simulation(
        portable_vexriscv_dual_plan(source_sha256) if source_sha256 else _current_plan(),
        sink_policy='error-free-sink-v1'))
    return path
