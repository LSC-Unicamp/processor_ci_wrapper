"""Fixed, simulation-only rendering for one pinned VexRiscv Dual top."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re

from core import vexriscv_dual_admission as pin
from core.vexriscv_dual_direct_plan import (
    VexRiscvDualDirectPlan, build_pinned_vexriscv_dual_direct_plan,
    portable_vexriscv_dual_plan,
)
from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual


_ENDPOINT = Path(__file__).resolve().parents[1] / 'internal/vexriscv_wb_word30_endpoint.sv'
_ENDPOINT_SHA256 = '345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5'
_POLICIES = ('interrupts-low-v1', 'error-free-sink-v1', 'linear-cti-bte-per-beat-v1')
_BUS_SUFFIXES = ('CYC', 'STB', 'ACK', 'WE', 'ADR', 'DAT_MISO', 'DAT_MOSI',
                 'SEL', 'ERR', 'CTI', 'BTE')
_ENDPOINT_PORTS = ('clk', 'reset', 'sink_quiesced_i', 'cpu_cyc_i', 'cpu_stb_i',
                   'cpu_we_i', 'cpu_sel_i', 'cpu_adr_i', 'cpu_dat_o_i',
                   'cpu_cti_i', 'cpu_bte_i', 'cpu_dat_i_o', 'cpu_ack_o',
                   'cpu_err_o', 'wb_cyc_o', 'wb_stb_o', 'wb_we_o', 'wb_sel_o',
                   'wb_adr_o', 'wb_dat_o', 'wb_dat_i', 'wb_ack_i', 'wb_err_i')


def _current_plan() -> VexRiscvDualDirectPlan:
    top = pin.admit_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT,
        Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json',
        pin.pinned_vexriscv_roles())
    protocol = classify_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT,
        Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json')
    return build_pinned_vexriscv_dual_direct_plan(
        top, protocol, interrupt_policy=_POLICIES[0],
        error_policy=_POLICIES[1], burst_policy=_POLICIES[2])


def _check_inputs(plan: VexRiscvDualDirectPlan, sink_policy: str) -> None:
    if sink_policy != 'error-free-sink-v1':
        raise ValueError('Explicit error-free sink policy is required.')
    if type(plan) is not VexRiscvDualDirectPlan or plan != portable_vexriscv_dual_plan(plan.source_sha256):
        raise ValueError('Pinned VexRiscv direct plan differs or is stale.')
    if _ENDPOINT.is_symlink() or not _ENDPOINT.is_file() or hashlib.sha256(
            _ENDPOINT.read_bytes()).hexdigest() != _ENDPOINT_SHA256:
        raise ValueError('Corrected VexRiscv endpoint contract differs.')


def _processor_map(plan: VexRiscvDualDirectPlan) -> dict[str, str]:
    result: dict[str, str] = {}
    suffix_net = {'CYC': 'cyc', 'STB': 'stb', 'ACK': 'ack', 'WE': 'we',
                  'ADR': 'adr', 'DAT_MISO': 'rdata', 'DAT_MOSI': 'wdata',
                  'SEL': 'sel', 'ERR': 'err', 'CTI': 'cti', 'BTE': 'bte'}
    for row in plan.bindings:
        if row.role == 'other':
            expr = "1'b0"
        elif row.role == 'clock':
            expr = 'clk_core'
        elif row.role == 'reset':
            expr = 'rst_core'
        else:
            bus = 'i' if row.role == 'instruction' else 'd'
            suffix = row.port.split('_', 1)[1]
            if suffix not in _BUS_SUFFIXES:
                raise ValueError('Unexpected VexRiscv bus port.')
            expr = '' if row.operation == 'unused_read_only_x' else f'{bus}_cpu_{suffix_net[suffix]}'
        result[row.port] = expr
    return result


def _endpoint_map(bus: str) -> dict[str, str]:
    outer = 'core' if bus == 'i' else 'data_mem'
    return {
        'clk': 'clk_core', 'reset': 'rst_core',
        'sink_quiesced_i': f'{outer}_sink_quiesced_i',
        'cpu_cyc_i': f'{bus}_cpu_cyc', 'cpu_stb_i': f'{bus}_cpu_stb',
        'cpu_we_i': f'{bus}_cpu_we', 'cpu_sel_i': f'{bus}_cpu_sel',
        'cpu_adr_i': f'{bus}_cpu_adr',
        'cpu_dat_o_i': "32'b0" if bus == 'i' else 'd_cpu_wdata',
        'cpu_cti_i': f'{bus}_cpu_cti', 'cpu_bte_i': f'{bus}_cpu_bte',
        'cpu_dat_i_o': f'{bus}_cpu_rdata', 'cpu_ack_o': f'{bus}_cpu_ack',
        'cpu_err_o': f'{bus}_cpu_err',
        'wb_cyc_o': f'{outer}_cyc', 'wb_stb_o': f'{outer}_stb',
        'wb_we_o': f'{outer}_we', 'wb_sel_o': f'{outer}_sel',
        'wb_adr_o': f'{outer}_addr', 'wb_dat_o': f'{outer}_data_out',
        'wb_dat_i': f'{outer}_data_in', 'wb_ack_i': f'{outer}_ack',
        'wb_err_i': "1'b0",
    }


def _connections(text: str, instance: str) -> dict[str, str]:
    match = re.search(rf'\b(?:VexRiscv|vexriscv_wb_word30_endpoint)\s*'
                      rf'(?:#\s*\([^;]*?\)\s*)?{re.escape(instance)}\s*'
                      r'\((.*?)\);', text, re.S)
    if match is None:
        raise ValueError(f'Missing generated instance {instance}.')
    body = match.group(1)
    pairs = re.findall(r'^\s*\.([A-Za-z][A-Za-z0-9_]*)\s*\(([^()]*)\)\s*,?\s*$',
                       body, re.M)
    if len(pairs) != len(body.strip().splitlines()) or len({key for key, _ in pairs}) != len(pairs):
        raise ValueError(f'Duplicate or malformed {instance} association.')
    return dict(pairs)


def verify_selected_vexriscv_dual_text(
    text: str, plan: VexRiscvDualDirectPlan, *, sink_policy: str,
) -> None:
    """Check all exact Processor and endpoint edges before returning bytes."""
    _check_inputs(plan, sink_policy)
    if _connections(text, 'Processor') != _processor_map(plan):
        raise ValueError('Generated VexRiscv Processor associations differ from plan.')
    for bus, instance, read_only in (('i', 'instruction_endpoint', "1'b1"),
                                     ('d', 'data_endpoint', "1'b0")):
        if _connections(text, instance) != _endpoint_map(bus):
            raise ValueError(f'Generated {instance} associations differ from plan.')
        if text.count(f'vexriscv_wb_word30_endpoint #(.READ_ONLY({read_only})) {instance} (') != 1:
            raise ValueError(f'Generated {instance} READ_ONLY parameter differs.')
    if text.count('VexRiscv Processor (') != 1 or text.count(
            'vexriscv_wb_word30_endpoint #(') != 2:
        raise ValueError('Generated VexRiscv instance inventory differs.')
    if 'assign rst_core = ~rst_n;' not in text or 'PIPELINED_WISHBONE' in text:
        raise ValueError('Generated VexRiscv reset or pipeline boundary differs.')


def render_selected_vexriscv_dual_simulation(
    plan: VexRiscvDualDirectPlan, *, sink_policy: str,
) -> str:
    """Return a fixed candidate; neither public selection nor HDL qualification."""
    _check_inputs(plan, sink_policy)
    ports = ["    input logic clk_core", "    input logic rst_n",
             "    input logic core_sink_quiesced_i",
             "    input logic data_mem_sink_quiesced_i"]
    for outer in ('core', 'data_mem'):
        for name, direction, width in (
                ('cyc', 'output', 1), ('stb', 'output', 1),
                ('we', 'output', 1), ('sel', 'output', 4),
                ('addr', 'output', 32), ('data_out', 'output', 32),
                ('data_in', 'input', 32), ('ack', 'input', 1)):
            vector = '' if width == 1 else f' [{width - 1}:0]'
            ports.append(f'    {direction} logic{vector} {outer}_{name}')
    lines = ['// Fixed pinned VexRiscv simulation-only candidate.',
             'module processorci_top (', ',\n'.join(ports), ');',
             '  logic rst_core;', '  assign rst_core = ~rst_n;']
    for bus in ('i', 'd'):
        for name, width in (('cyc', 1), ('stb', 1), ('ack', 1), ('we', 1),
                            ('adr', 30), ('rdata', 32), ('wdata', 32),
                            ('sel', 4), ('err', 1), ('cti', 3), ('bte', 2)):
            vector = '' if width == 1 else f' [{width - 1}:0]'
            lines.append(f'  logic{vector} {bus}_cpu_{name};')
    def emit(kind: str, instance: str, mapping: dict[str, str], parameter: str = '') -> None:
        lines.append(f'  {kind}{parameter} {instance} (')
        values = list(mapping.items())
        lines.extend(f'    .{key}({value})' + (',' if index < len(values) - 1 else '')
                     for index, (key, value) in enumerate(values))
        lines.append('  );')
    emit('VexRiscv', 'Processor', _processor_map(plan))
    emit('vexriscv_wb_word30_endpoint', 'instruction_endpoint', _endpoint_map('i'),
         " #(.READ_ONLY(1'b1))")
    emit('vexriscv_wb_word30_endpoint', 'data_endpoint', _endpoint_map('d'),
         " #(.READ_ONLY(1'b0))")
    lines.append('endmodule')
    text = '\n'.join(lines) + '\n'
    verify_selected_vexriscv_dual_text(text, plan, sink_policy=sink_policy)
    return text
