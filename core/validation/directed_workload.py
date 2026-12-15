"""Wrapper-local evidence gate for the named synthetic directed workloads.

This is distinct from the future shared immutable integration report. It does
not qualify a real core, VHDL, or a different bus timing profile. Exactly
five explicitly named synthetic profiles exist; the caller must select one by
workload ID. The validator never infers or auto-selects a workload from HDL
flags, trace content, or simulation results.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events
from core.wishbone_response_monitor import monitor


WORKLOAD_ID = 'synthetic_classic_store_load_tohost_v1'
MASKED_DELAY_WORKLOAD_ID = 'synthetic_masked_store_load_tohost_ack2_v1'
SPLIT_FINAL_STATE_WORKLOAD_ID = 'synthetic_split_final_state_tohost_v1'
ALU_RESPONSE_WORKLOAD_ID = 'synthetic_response_alu_tohost_v1'
CONTROL_FLOW_WORKLOAD_ID = 'synthetic_response_branch_jump_tohost_v1'
TOHOST_ADDR = 0xFC
TOHOST_DATA = 0xC0DEF00D

# Explicitly named profiles only. Any other ID stays unsupported.
KNOWN_WORKLOAD_IDS = (WORKLOAD_ID, MASKED_DELAY_WORKLOAD_ID,
                      SPLIT_FINAL_STATE_WORKLOAD_ID, ALU_RESPONSE_WORKLOAD_ID,
                      CONTROL_FLOW_WORKLOAD_ID)

EXPECTED_EVENTS = (
    ExpectedEvent('core', True, 0x20, 0xF, 0xA1B2C3D4, 0, 12),
    ExpectedEvent('core', False, 0x20, 0xF, 0, 0xA1B2C3D4, 14),
    ExpectedEvent('core', True, 0x3C, 0xF, 0x5, 0, 16),
    ExpectedEvent('core', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 18),
)

# TEST_MASKED_STORE + WRAPPER_MEMORY_ACK_DELAY_CYCLES=2 profile: full store,
# masked partial overwrite, readback, legacy signature, and the same single
# final tohost write, one delayed transaction every six cycles.
MASKED_DELAY_EXPECTED_EVENTS = (
    ExpectedEvent('core', True, 0x20, 0xF, 0xA1B2C3D4, 0, 16),
    ExpectedEvent('core', True, 0x20, 0xA, 0x11223344, 0, 22),
    ExpectedEvent('core', False, 0x20, 0xF, 0, 0x11B233D4, 28),
    ExpectedEvent('core', True, 0x3C, 0xF, 0x5, 0, 34),
    ExpectedEvent('core', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 40),
)

# The harness selects data_mem for ACCEPTED_EVENT records. Its independent
# core read at cycle 12 still has to complete with the core image's word.
SPLIT_FINAL_STATE_EXPECTED_EVENTS = (
    ExpectedEvent('data_mem', False, 0x20, 0xF, 0, 0x11223344, 12),
    ExpectedEvent('data_mem', True, 0x24, 0xF, 0xDEADBEEF, 0, 14),
    ExpectedEvent('data_mem', False, 0x24, 0xF, 0, 0xDEADBEEF, 16),
    ExpectedEvent('data_mem', True, 0x3C, 0xF, 0x5, 0, 18),
    ExpectedEvent('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 20),
)
SPLIT_FINAL_STATE_RESPONSES = (
    ExpectedEvent('core', False, 0x20, 0xF, 0, 0xA1B2C3D4, 12),
    *SPLIT_FINAL_STATE_EXPECTED_EVENTS,
)

# Response-driven 32-bit addition profile: all six accepted events use the
# selected data_mem port (the core port stays idle). Two reads supply operands
# A=7 (0x20) and B=11 (0x24); the computed write at 0x28 carries their sum 18,
# the cycle-18 readback returns that same computed word, then the real
# signature and the single final tohost write complete the run. The response
# plan requires the same six exact data_mem completions.
ALU_RESPONSE_EXPECTED_EVENTS = (
    ExpectedEvent('data_mem', False, 0x20, 0xF, 0, 0x00000007, 12),
    ExpectedEvent('data_mem', False, 0x24, 0xF, 0, 0x0000000B, 14),
    ExpectedEvent('data_mem', True, 0x28, 0xF, 0x00000012, 0, 16),
    ExpectedEvent('data_mem', False, 0x28, 0xF, 0, 0x00000012, 18),
    ExpectedEvent('data_mem', True, 0x3C, 0xF, 0x5, 0, 20),
    ExpectedEvent('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 22),
)

# The synthetic condition read returns bit 0 set, selecting address 0x40.
# Its response supplies jump target 0x60 for the next read. A fallback-address
# mutant retains the signature and tohost writes but diverges at event 1.
CONTROL_FLOW_EXPECTED_EVENTS = (
    ExpectedEvent('data_mem', False, 0x20, 0xF, 0, 0x00000001, 12),
    ExpectedEvent('data_mem', False, 0x40, 0xF, 0, 0x00000060, 14),
    ExpectedEvent('data_mem', False, 0x60, 0xF, 0, 0xDEADBEEF, 16),
    ExpectedEvent('data_mem', True, 0x3C, 0xF, 0x5, 0, 18),
    ExpectedEvent('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 20),
)

@dataclass(frozen=True)
class WorkloadPlan:
    accepted_events: tuple[ExpectedEvent, ...]
    responses: tuple[ExpectedEvent, ...]
    label: str
    per_port_response_order: bool
    compare_all_response_data: bool


# Each profile explicitly chooses the response ordering and data comparison.
_WORKLOAD_PLANS = {
    WORKLOAD_ID: WorkloadPlan(EXPECTED_EVENTS, EXPECTED_EVENTS, 'classic',
                              per_port_response_order=False,
                              compare_all_response_data=False),
    MASKED_DELAY_WORKLOAD_ID: WorkloadPlan(
        MASKED_DELAY_EXPECTED_EVENTS, MASKED_DELAY_EXPECTED_EVENTS, 'masked-delay',
        per_port_response_order=False, compare_all_response_data=False),
    SPLIT_FINAL_STATE_WORKLOAD_ID: WorkloadPlan(
        SPLIT_FINAL_STATE_EXPECTED_EVENTS, SPLIT_FINAL_STATE_RESPONSES,
        'split-final-state', per_port_response_order=True,
        compare_all_response_data=True),
    ALU_RESPONSE_WORKLOAD_ID: WorkloadPlan(
        ALU_RESPONSE_EXPECTED_EVENTS, ALU_RESPONSE_EXPECTED_EVENTS,
        'response-alu', per_port_response_order=False,
        compare_all_response_data=False),
    CONTROL_FLOW_WORKLOAD_ID: WorkloadPlan(
        CONTROL_FLOW_EXPECTED_EVENTS, CONTROL_FLOW_EXPECTED_EVENTS,
        'response-branch-jump', per_port_response_order=False,
        compare_all_response_data=False),
}


def workload_label(workload_id: str) -> str | None:
    """Return the explicit profile label carried by the selected WorkloadPlan.

    Only IDs present in ``_WORKLOAD_PLANS`` have a label; unknown IDs return
    ``None`` so callers never guess or re-derive a profile name from the
    workload ID, HDL flags, or trace content.
    """
    plan = _WORKLOAD_PLANS.get(workload_id)
    return plan.label if plan is not None else None


def result(status: str, reason: str, *, workload_id: str | None = None,
           monitor_status: str | None = None,
           oracle_status: str | None = None,
           response_count: int = 0,
           accepted_count: int = 0,
           completion_count: int = 0,
           expected_events: list[dict] | None = None,
           observed_events: list[dict] | None = None,
           response_events: list[dict] | None = None) -> dict:
    return {
        'status': status,
        'reason': reason,
        'workload_id': workload_id,
        'monitor_status': monitor_status,
        'oracle_status': oracle_status,
        'response_count': response_count,
        'accepted_count': accepted_count,
        'completion_count': completion_count,
        'expected_events': expected_events or [],
        'observed_events': observed_events or [],
        'response_events': response_events or [],
    }


def assess(stdout: str, *, signature_found: bool,
           workload_id: str = WORKLOAD_ID) -> dict:
    """Require response, exact read/write plan, and one final tohost write.

    ``workload_id`` explicitly names the directed profile; the accepted-event
    plan is selected by that ID and never inferred from the simulation
    output. Unknown IDs remain unsupported.
    """
    plan = _WORKLOAD_PLANS.get(workload_id)
    if plan is None:
        return result('unsupported', 'unknown directed workload',
                      workload_id=workload_id)
    expected_events = plan.accepted_events
    expected_responses = plan.responses
    response = monitor(stdout)
    observed, malformed = parse_accepted_events(stdout)
    base = {
        'workload_id': workload_id,
        'monitor_status': response.status,
        'response_count': len(response.completions),
        'accepted_count': len(observed),
        'expected_events': [asdict(event) for event in expected_events],
        'observed_events': [asdict(event) for event in observed],
        'response_events': [asdict(event) for event in response.completions],
    }
    if response.status == 'unsupported':
        return result('unsupported', response.reason, **base)
    if response.status != 'pass':
        return result('failed', response.reason, **base)
    if malformed is not None:
        return result('failed', f'malformed accepted event: {malformed}', **base)
    if not signature_found:
        return result('failed', 'legacy signature was not observed', **base)

    tohost = [event for event in observed if event.we and
              event.addr == TOHOST_ADDR and event.wdata == TOHOST_DATA]
    if len(tohost) != 1 or observed[-1:] != tohost:
        return result('failed', 'final tohost write must occur exactly once',
                      completion_count=len(tohost), **base)

    oracle = compare(expected_events, stdout)
    if oracle.status != 'pass':
        return result('failed', oracle.reason, oracle_status=oracle.status,
                      completion_count=1, **base)

    if len(response.completions) != len(expected_responses):
        return result('failed', 'response count differs from expected plan',
                      oracle_status=oracle.status, completion_count=1, **base)
    if plan.per_port_response_order:
        # Compare ordered completions independently per port. Simultaneous
        # responses may appear in either cross-port print order.
        actual_by_port = {}
        for event in response.completions:
            actual_by_port.setdefault(event.port, []).append(event)
        expected_by_port = {}
        for event in expected_responses:
            expected_by_port.setdefault(event.port, []).append(event)
        if {port: len(events) for port, events in actual_by_port.items()} != {
                port: len(events) for port, events in expected_by_port.items()}:
            return result('failed', 'response port counts differ from expected plan',
                          oracle_status=oracle.status, completion_count=1, **base)
        response_pairs = (
            (actual, expected)
            for port, planned in expected_by_port.items()
            for actual, expected in zip(actual_by_port[port], planned)
        )
    else:
        # Preserve the existing single-port comparison and failure evidence.
        response_pairs = zip(response.completions, expected_responses)
    for index, (actual, expected) in enumerate(response_pairs):
        for field in ('port', 'we', 'addr', 'sel', 'cycle'):
            if getattr(actual, field) != getattr(expected, field):
                return result('failed', f'response {index} mismatches {field}',
                              oracle_status=oracle.status, completion_count=1, **base)
        data_fields = (('wdata', 'rdata') if plan.compare_all_response_data
                       else ('wdata',) if expected.we else ('rdata',))
        for data_field in data_fields:
            if getattr(actual, data_field) != getattr(expected, data_field):
                return result('failed', f'response {index} mismatches {data_field}',
                              oracle_status=oracle.status, completion_count=1, **base)
    return result('passed',
                  f'named synthetic {plan.label} workload completed with exact responses',
                  oracle_status=oracle.status, completion_count=1, **base)
