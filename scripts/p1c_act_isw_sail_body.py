"""Compare the pinned ACT I-sw body with an independent Sail instruction trace.

The body starts at I_sw_cg_cp_rs1_nx0_b1 (0x90) and ends at
rvtest_code_end (0x161c) in the pinned I-sw ELF. Platform setup and trap
handling are outside this comparison.
"""

from __future__ import annotations

import re


START_PC = 0x90
END_PC = 0x161C
_INSTRUCTION = re.compile(r'^\[(\d+)\] \[M\]: 0x([0-9A-F]+) \(')
_WRITE = re.compile(r'^mem\[W,0x([0-9A-F]+)\] <- 0x([0-9A-F]+)')


def _fail(index: int, kind: str, expected=None, actual=None) -> dict:
    return {'body_instructions': 0, 'body_stores': 0,
            'first_mismatch': {'index': index, 'kind': kind,
                               'expected': expected, 'actual': actual}}


def parse_sail(trace: str) -> list[dict]:
    """Collect each Sail instruction PC and writes attributed to that step."""
    records: list[dict] = []
    for line in trace.splitlines():
        instruction = _INSTRUCTION.match(line)
        if instruction:
            records.append({'pc': int(instruction.group(2), 16), 'writes': []})
            continue
        write = _WRITE.match(line)
        if write and records:
            records[-1]['writes'].append((int(write.group(1), 16),
                                          int(write.group(2), 16)))
    return records


def _bounds(records: list[dict], start: int, end: int) -> tuple[int, int]:
    starts = [i for i, row in enumerate(records) if row['pc'] == start]
    ends = [i for i, row in enumerate(records) if row['pc'] == end]
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise ValueError('source-labeled test body is absent or ambiguous')
    return starts[0], ends[0] + 1


def compare_body(receipt: dict, trace: str) -> dict:
    """Check the full labeled test-body PC path and each Sail store.

    The separate saved-case oracle checks all bus responses and ties every
    accepted DATA write to RVFI. This function supplies an independent
    reference for the labeled ACT test body, including store values.
    """
    try:
        sail = parse_sail(trace)
        retired = receipt['retired']
        cv = [{'pc': int(row['pc'], 16), 'raw': row} for row in retired]
        sa, sb = _bounds(sail, START_PC, END_PC)
        ca, cb = _bounds(cv, START_PC, END_PC)
        sail_body, cv_body = sail[sa:sb], cv[ca:cb]
        if len(sail_body) != 1083 or len(cv_body) != len(sail_body):
            return _fail(0, 'body_length', len(sail_body), len(cv_body))
        writes = receipt['retired_mem_writes']
        if len({row['order'] for row in writes}) != len(writes):
            return _fail(0, 'duplicate_rvfi_store_order')
        by_order = {row['order']: row for row in writes}
        store_count = 0
        for index, (reference, observed) in enumerate(zip(sail_body, cv_body)):
            row = observed['raw']
            if row['trap'] or observed['pc'] != reference['pc']:
                return _fail(index, 'body_pc_or_trap', hex(reference['pc']),
                             (hex(observed['pc']), row['trap']))
            if len(reference['writes']) > 1:
                return _fail(index, 'unsupported_multiwrite_step')
            expected_write = reference['writes'][0] if reference['writes'] else None
            if bool(row['mem_write']) != (expected_write is not None):
                return _fail(index, 'body_store_presence', expected_write,
                             row['mem_write'])
            if expected_write is not None:
                store_count += 1
                actual = by_order.get(row['order'])
                actual_write = None if actual is None else (
                    int(actual['address'], 16), int(actual['mask'], 16),
                    int(actual['value'], 16))
                expected = (expected_write[0], 15, expected_write[1])
                if actual_write != expected:
                    return _fail(index, 'body_store', expected, actual_write)
        if store_count != 97:
            return _fail(0, 'body_store_count', 97, store_count)
        return {'body_instructions': len(sail_body), 'body_stores': store_count,
                'first_mismatch': None}
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        return _fail(0, 'malformed_trace_or_receipt', type(exc).__name__)
