"""Source-pinned Sail test-body loads against saved CV DATA/RVFI records."""

from __future__ import annotations

import re


INSTRUCTION = re.compile(
    r'^\[\d+\] \[M\]: (0x[0-9A-Fa-f]+) \((0x[0-9A-Fa-f]+)\) (l[bhw]u?)\b')
ANY_INSTRUCTION = re.compile(r'^\[\d+\] \[M\]:')
READ = re.compile(r'^mem\[R,(0x[0-9A-Fa-f]+)\] -> (0x[0-9A-Fa-f]+)$')
SYMBOL = r'^([0-9a-f]+)\s+\w\s+\.text\.rvtest\s+\S+\s+{}$'
WIDTH = {0: (1, True), 1: (2, True), 2: (4, True),
         4: (1, False), 5: (2, False)}


def parse_body_loads(trace: str, objdump: str) -> dict:
    """Read Sail load address/result only between pinned ACT body symbols."""
    bounds = []
    for name in ('rvtest_code_begin', 'rvtest_Mend'):
        match = re.search(SYMBOL.format(name), objdump, re.M)
        if match is None:
            raise ValueError(f'ACT source symbol missing: {name}')
        bounds.append(int(match[1], 16))
    begin, end = bounds
    if begin >= end:
        raise ValueError('invalid ACT body range')
    lines = trace.splitlines()
    loads = []
    for index, line in enumerate(lines):
        match = INSTRUCTION.match(line)
        if match is None:
            continue
        pc, insn = int(match[1], 16), int(match[2], 16)
        if not begin <= pc < end:
            continue
        if (insn & 0x7f) != 0x03 or (insn >> 12) & 7 not in WIDTH:
            raise ValueError(f'Sail body load encoding changed at {pc:#x}')
        chunk = []
        for row in lines[index + 1:]:
            if ANY_INSTRUCTION.match(row):
                break
            chunk.append(row)
        memory = [READ.match(row) for row in chunk if READ.match(row)]
        rd = (insn >> 7) & 31
        reg = [re.match(rf'^x{rd} <- (0x[0-9A-Fa-f]+)$', row) for row in chunk
               if re.match(rf'^x{rd} <- ', row)] if rd else []
        if len(memory) != 1 or len(reg) != (1 if rd else 0):
            raise ValueError(f'Sail load record incomplete at {pc:#x}')
        address, raw = int(memory[0][1], 16), int(memory[0][2], 16)
        width, signed = WIDTH[(insn >> 12) & 7]
        value = raw & ((1 << (width * 8)) - 1)
        if signed and value & (1 << (width * 8 - 1)):
            value |= (0xffffffff << (width * 8)) & 0xffffffff
        if rd == 0:
            value = 0
        elif value != int(reg[0][1], 16):
            raise ValueError(f'Sail load value disagrees with register at {pc:#x}')
        loads.append({'pc': pc, 'insn': insn, 'address': address,
                      'result': value, 'width': width,
                      'signed': signed})
    return {'body_range': [begin, end], 'loads': loads}


def compare_body_loads(plan: dict, saved: dict) -> dict:
    """First mismatch for PC, encoding, accepted address/data and RVFI result."""
    begin, end = plan['body_range']
    retired = [row for row in saved['retired'] if not row['trap'] and
               int(row['insn'], 16) & 0x7f == 0x03]
    reads = [edge for edge in saved['response_edges']['data'] if not edge['write']]
    if len(retired) != len(reads):
        return {'first_mismatch': {'field': 'load_response_count',
                                   'retired': len(retired), 'accepted': len(reads)}}
    body = [(row, edge) for row, edge in zip(retired, reads)
            if begin <= int(row['pc'], 16) < end]
    if len(body) != len(plan['loads']):
        return {'first_mismatch': {'field': 'body_load_count',
                                   'expected': len(plan['loads']), 'actual': len(body)}}
    for index, (expected, (row, edge)) in enumerate(zip(plan['loads'], body)):
        values = {'pc': int(row['pc'], 16), 'insn': int(row['insn'], 16),
                  'address': edge['address'], 'result': int(row['value'], 16)}
        for field, actual in values.items():
            if actual != expected[field]:
                return {'first_mismatch': {'index': index, 'field': field,
                                           'expected': expected[field], 'actual': actual}}
        offset, width = edge['address'] & 3, expected['width']
        mask = ((1 << width) - 1) << offset
        if offset + width > 4 or edge['mask'] != mask:
            return {'first_mismatch': {'index': index, 'field': 'mask',
                                       'expected': mask, 'actual': edge['mask']}}
        result = (edge['rdata'] >> (8 * offset)) & ((1 << (8 * width)) - 1)
        if expected['signed'] and result & (1 << (8 * width - 1)):
            result |= (0xffffffff << (8 * width)) & 0xffffffff
        if ((expected['insn'] >> 7) & 31) == 0:
            result = 0
        if result != expected['result']:
            return {'first_mismatch': {'index': index, 'field': 'response_result',
                                       'expected': expected['result'], 'actual': result}}
    return {'first_mismatch': None, 'body_loads': len(body),
            'all_retired_reads': len(retired)}


def compare_all_load_results(retired: list[dict], data_edges: list[dict]) -> dict:
    """Use accepted DATA words when older receipts lack memory-side rows."""
    loads = [row for row in retired if not row['trap'] and
             int(row['insn'], 16) & 0x7f == 0x03]
    reads = [edge for edge in data_edges if not edge['write']]
    if len(loads) != len(reads):
        return {'first_mismatch': {'field': 'load_response_count'}}
    for index, (row, edge) in enumerate(zip(loads, reads)):
        insn = int(row['insn'], 16)
        kind = (insn >> 12) & 7
        if kind not in WIDTH:
            return {'first_mismatch': {'index': index, 'field': 'load_profile'}}
        width, signed = WIDTH[kind]
        offset = edge['address'] & 3
        mask = ((1 << width) - 1) << offset
        if offset + width > 4 or edge['mask'] != mask:
            return {'first_mismatch': {'index': index, 'field': 'load_mask',
                                       'expected': mask, 'actual': edge['mask']}}
        expected = (edge['rdata'] >> (8 * offset)) & ((1 << (8 * width)) - 1)
        if signed and expected & (1 << (8 * width - 1)):
            expected |= (0xffffffff << (8 * width)) & 0xffffffff
        if row['rd'] == 0:
            expected = 0
        if int(row['value'], 16) != expected:
            return {'first_mismatch': {'index': index, 'field': 'load_result',
                                       'expected': expected}}
    return {'first_mismatch': None, 'loads': len(loads)}


def compare_final_gpr(saved: dict) -> dict:
    """Reconcile the last retired write with both terminal GPR records."""
    gpr = {str(index): 0 for index in range(32)}
    for row in saved['retired']:
        if row['rd'] and not row['trap']:
            gpr[str(row['rd'])] = int(row['value'], 16) & 0xffffffff
    architectural = saved['architectural_gpr_32']
    terminal = saved['terminal_bound_snapshot']['gpr']
    if set(architectural) != set(gpr) or set(terminal) != set(gpr):
        return {'first_mismatch': {'field': 'gpr_set'}}
    for reg, expected in gpr.items():
        if int(architectural[reg], 16) != expected:
            return {'first_mismatch': {'field': 'architectural_gpr', 'reg': reg}}
        if int(terminal[reg], 16) & 0xffffffff != expected:
            return {'first_mismatch': {'field': 'terminal_gpr', 'reg': reg}}
    return {'first_mismatch': None, 'registers': len(gpr)}
