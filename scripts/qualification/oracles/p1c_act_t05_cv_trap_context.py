"""Replay source-decoded CV32E40S trap stores from prior RVFI register state."""

from __future__ import annotations


def _failure(field: str, **detail) -> dict:
    return {'first_mismatch': {'field': field, **detail}}


def _insn_at(segments: list[tuple[int, bytes]], pc: int) -> int | None:
    for base, data in segments:
        offset = pc - base
        if 0 <= offset <= len(data) - 4:
            return int.from_bytes(data[offset:offset + 4], 'little')
    return None


def compare_trap_context(saved: dict, plan: dict,
                         segments: list[tuple[int, bytes]]) -> dict:
    """Require one eight-store handler and predict bus data without using it.

    Expected store values come from prior RVFI destination-register updates,
    while store rs1/rs2/offset and instruction bits come from the pinned ELF.
    This is an independent *bus-payload* oracle, not an independent GPR oracle.
    """
    expected_pc = plan['trap_pc']
    if len(expected_pc) != 8 or len(set(expected_pc)) != 8:
        return _failure('trap_plan')
    writes = saved['retired_mem_writes']
    edges = [edge for edge in saved['response_edges']['data'] if edge['write']]
    if len(writes) != len(edges):
        return _failure('write_count', expected=len(writes), actual=len(edges))
    if len({row['order'] for row in saved['retired']}) != len(saved['retired']):
        return _failure('duplicate_retirement_order')
    write_pairs = {row['order']: (row, edge) for row, edge in zip(writes, edges)}
    if len(write_pairs) != len(writes):
        return _failure('duplicate_write_order')
    gpr: dict[int, int] = {0: 0}
    seen = []
    previous_order = 0
    for row in saved['retired']:
        order = row['order']
        if order <= previous_order:
            return _failure('retirement_order', order=order)
        previous_order = order
        pc = int(row['pc'], 16)
        if pc in expected_pc:
            index = len(seen)
            if index >= len(expected_pc) or pc != expected_pc[index]:
                return _failure('trap_sequence', index=index, pc=pc)
            if row['mem_write'] != 1 or order not in write_pairs:
                return _failure('missing_trap_write', index=index)
            insn = _insn_at(segments, pc)
            if insn is None or insn != int(row['insn'], 16):
                return _failure('source_instruction', index=index, pc=pc)
            if (insn & 0x7f) != 0x23 or (insn >> 12) & 7 != 2:
                return _failure('not_word_store', index=index, pc=pc)
            rs1, rs2 = (insn >> 15) & 31, (insn >> 20) & 31
            immediate = ((insn >> 7) & 31) | (((insn >> 25) & 127) << 5)
            if immediate & 0x800:
                immediate -= 0x1000
            if rs1 not in gpr or rs2 not in gpr:
                return _failure('unknown_prior_register', index=index,
                                rs1=rs1, rs2=rs2)
            address = (gpr[rs1] + immediate) & 0xffffffff
            value = gpr[rs2]
            retired_write, edge = write_pairs[order]
            for field, actual, expected in (
                ('address', edge['address'], address),
                ('mask', edge['mask'], 15),
                ('data', edge['wdata'] & 0xffffffff, value),
                ('retired_address', int(retired_write['address'], 16), address),
                ('retired_mask', int(retired_write['mask'], 16), 15),
                ('retired_data', int(retired_write['value'], 16), value),
            ):
                if actual != expected:
                    return _failure(field, index=index, order=order,
                                    expected=expected, actual=actual)
            seen.append({'order': order, 'pc': pc, 'address': address,
                         'value': value, 'rs1': rs1, 'rs2': rs2})
        rd = row['rd']
        if not 0 <= rd <= 31:
            return _failure('register_index', order=order, rd=rd)
        if rd and not row['trap']:
            gpr[rd] = int(row['value'], 16) & 0xffffffff
    if len(seen) != len(expected_pc):
        return _failure('missing_trap_stores', expected=len(expected_pc),
                        actual=len(seen))
    return {'first_mismatch': None, 'trap_stores': seen,
            'bus_payload_oracle': 'source_instruction_plus_prior_rvfi_gpr'}
