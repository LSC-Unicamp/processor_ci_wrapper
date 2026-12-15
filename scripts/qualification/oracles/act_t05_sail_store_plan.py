"""Independent Sail store plan for the pinned ACT SB/SH final ELFs.

Sail's interrupt schedule differs from the selected CV32E40S run. The plan
therefore admits exact body stores and a separately reported trap-store gap.
"""

from __future__ import annotations

import hashlib
import re
import struct
from pathlib import Path


INSTRUCTION = re.compile(
    r'^\[\d+\] \[M\]: (0x[0-9A-Fa-f]+) \((0x[0-9A-Fa-f]+)\) (s[bhw])\b')
WRITE = re.compile(r'^mem\[W,(0x[0-9A-Fa-f]+)\] <- (0x[0-9A-Fa-f]+)$')
TRAP_LABEL = re.compile(r'^([0-9a-f]+)\s+\w\s+\.text\.rvtest\s+\S+\s+trap_Mhandler$', re.M)
TRAP_OFFSETS = (4, 0x144, 0x14c, 0x158, 0x15c, 0x160, 0x164, 0x1a8)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def elf_load_segments(data: bytes) -> list[tuple[int, bytes]]:
    """Read only little-endian ELF32 PT_LOAD file bytes for package identity."""
    if len(data) < 52 or data[:6] != b'\x7fELF\x01\x01':
        raise ValueError('expected little-endian ELF32')
    _, _, _, _, _, phoff, _, _, _, phsize, phnum, *_ = struct.unpack_from(
        '<16sHHIIIIIHHHHHH', data)
    if phsize != 32 or phoff + phsize * phnum > len(data):
        raise ValueError('invalid ELF program header table')
    out = []
    for index in range(phnum):
        kind, offset, _, physical, size, _, _, _ = struct.unpack_from(
            '<IIIIIIII', data, phoff + phsize * index)
        if kind == 1:
            if offset + size > len(data):
                raise ValueError('truncated ELF load segment')
            out.append((physical, data[offset:offset + size]))
    return out


def parse_trace(trace: str, objdump: str) -> dict:
    match = TRAP_LABEL.search(objdump)
    if not match:
        raise ValueError('pinned trap_Mhandler symbol missing')
    trap_pc = tuple(int(match[1], 16) + offset for offset in TRAP_OFFSETS)
    lines = trace.splitlines()
    stores = []
    for index, line in enumerate(lines):
        insn = INSTRUCTION.match(line)
        if not insn:
            continue
        memory = next((WRITE.match(row) for row in lines[index + 1:index + 6]
                       if WRITE.match(row)), None)
        if memory is None:
            raise ValueError(f'Sail store at line {index + 1} lacks memory write')
        pc, opcode, kind = int(insn[1], 16), int(insn[2], 16), insn[3]
        address, value = int(memory[1], 16), int(memory[2], 16)
        width = {'sb': 1, 'sh': 2, 'sw': 4}[kind]
        lane = address & 3
        if lane + width > 4:
            raise ValueError(f'cross-word Sail store at {pc:#x}')
        mask = ((1 << width) - 1) << lane
        stores.append({'pc': pc, 'insn': opcode, 'address': address,
                       'mask': mask, 'selected_value':
                       (value & ((1 << (8 * width)) - 1)) << (8 * lane)})
    trap = [row for row in stores if row['pc'] in trap_pc]
    if len(trap) % 8 or any(tuple(row['pc'] for row in trap[index:index + 8]) != trap_pc
                           for index in range(0, len(trap), 8)):
        raise ValueError('Sail trap store sequence changed')
    first_trap = trap[:8]
    body = [row for row in stores if row['pc'] not in trap_pc]
    return {'body': body, 'trap_pc': list(trap_pc),
            'trap_addresses': [row['address'] for row in first_trap],
            'sail_trap_repetitions': len(trap) // 8,
            'sail_store_count': len(stores)}


def compare_saved(plan: dict, saved: dict) -> dict:
    """Compare complete bus-store ordering; mark trap payloads unqualified."""
    retired = {row['order']: row for row in saved['retired']}
    writes = saved['retired_mem_writes']
    edges = [row for row in saved['response_edges']['data'] if row['write']]
    if len(writes) != len(edges):
        return {'first_mismatch': {'field': 'count', 'expected': len(writes),
                                   'actual': len(edges)}}
    trap_pc = set(plan['trap_pc'])
    expected_trap = list(zip(plan['trap_pc'], plan['trap_addresses']))
    body_index = trap_index = 0
    for index, (retirement, edge) in enumerate(zip(writes, edges)):
        source = retired.get(retirement['order'])
        if source is None:
            return {'first_mismatch': {'index': index, 'field': 'retirement'}}
        pc = int(source['pc'], 16)
        if pc in trap_pc:
            expected = expected_trap[trap_index] if trap_index < len(expected_trap) else None
            actual = (pc, edge['address'])
            if expected != actual or edge['mask'] != 15:
                return {'first_mismatch': {'index': index, 'field': 'trap_address_mask',
                                           'expected': expected, 'actual': actual}}
            trap_index += 1
            continue
        expected = plan['body'][body_index] if body_index < len(plan['body']) else None
        if expected is None:
            return {'first_mismatch': {'index': index, 'field': 'extra_body_store'}}
        values = {
            'pc': pc, 'insn': int(source['insn'], 16),
            'address': edge['address'], 'mask': edge['mask'],
            'selected_value': edge['wdata'] & sum(
                255 << (8 * lane) for lane in range(4) if edge['mask'] & (1 << lane)),
        }
        for field in values:
            if values[field] != expected[field]:
                return {'first_mismatch': {'index': index, 'body_index': body_index,
                                           'field': field, 'expected': expected[field],
                                           'actual': values[field]}}
        body_index += 1
    if body_index != len(plan['body']) or trap_index != len(expected_trap):
        return {'first_mismatch': {'field': 'missing_stores',
                                   'body': [body_index, len(plan['body'])],
                                   'trap': [trap_index, len(expected_trap)]}}
    return {'first_mismatch': None, 'body_stores': body_index,
            'trap_stores_address_mask_only': trap_index,
            'trap_payload_status': 'unsupported_platform_context'}
