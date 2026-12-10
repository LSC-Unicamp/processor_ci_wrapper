"""Wrapper-local evidence gate for the named synthetic directed workloads.

This is distinct from the future shared immutable integration report. It does
not qualify a real core, VHDL, or a different bus timing profile. Exactly
two explicitly named synthetic profiles exist; the caller must select one by
workload ID. The validator never infers or auto-selects a workload from HDL
flags, trace content, or simulation results.
"""

from __future__ import annotations

from dataclasses import asdict

from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events
from core.wishbone_response_monitor import monitor


WORKLOAD_ID = 'synthetic_classic_store_load_tohost_v1'
MASKED_DELAY_WORKLOAD_ID = 'synthetic_masked_store_load_tohost_ack2_v1'
TOHOST_ADDR = 0xFC
TOHOST_DATA = 0xC0DEF00D

# Explicitly named profiles only. Any other ID stays unsupported.
KNOWN_WORKLOAD_IDS = (WORKLOAD_ID, MASKED_DELAY_WORKLOAD_ID)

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

# Profile label per workload ID, used for result reasons only.
_WORKLOAD_PLANS = {
    WORKLOAD_ID: (EXPECTED_EVENTS, 'classic'),
    MASKED_DELAY_WORKLOAD_ID: (MASKED_DELAY_EXPECTED_EVENTS, 'masked-delay'),
}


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
    expected_events, profile = plan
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

    if len(response.completions) != len(expected_events):
        return result('failed', 'response count differs from expected plan',
                      oracle_status=oracle.status, completion_count=1, **base)
    for index, (actual, expected) in enumerate(zip(response.completions, expected_events)):
        for field in ('port', 'we', 'addr', 'sel', 'cycle'):
            if getattr(actual, field) != getattr(expected, field):
                return result('failed', f'response {index} mismatches {field}',
                              oracle_status=oracle.status, completion_count=1, **base)
        data_field = 'wdata' if expected.we else 'rdata'
        if getattr(actual, data_field) != getattr(expected, data_field):
            return result('failed', f'response {index} mismatches {data_field}',
                          oracle_status=oracle.status, completion_count=1, **base)
    return result('passed',
                  f'named synthetic {profile} workload completed with exact responses',
                  oracle_status=oracle.status, completion_count=1, **base)
