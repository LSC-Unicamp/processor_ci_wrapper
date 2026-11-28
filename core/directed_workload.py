"""Wrapper-local evidence gate for the named synthetic classic workload.

This is distinct from the future shared immutable integration report. It does
not qualify a real core, VHDL, or a different bus timing profile.
"""

from __future__ import annotations

from dataclasses import asdict

from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events
from core.wishbone_response_monitor import monitor


WORKLOAD_ID = 'synthetic_classic_store_load_tohost_v1'
TOHOST_ADDR = 0xFC
TOHOST_DATA = 0xC0DEF00D

EXPECTED_EVENTS = (
    ExpectedEvent('core', True, 0x20, 0xF, 0xA1B2C3D4, 0, 12),
    ExpectedEvent('core', False, 0x20, 0xF, 0, 0xA1B2C3D4, 14),
    ExpectedEvent('core', True, 0x3C, 0xF, 0x5, 0, 16),
    ExpectedEvent('core', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 18),
)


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


def assess(stdout: str, *, signature_found: bool) -> dict:
    """Require response, exact read/write plan, and one final tohost write."""
    response = monitor(stdout)
    observed, malformed = parse_accepted_events(stdout)
    base = {
        'workload_id': WORKLOAD_ID,
        'monitor_status': response.status,
        'response_count': len(response.completions),
        'accepted_count': len(observed),
        'expected_events': [asdict(event) for event in EXPECTED_EVENTS],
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

    oracle = compare(EXPECTED_EVENTS, stdout)
    if oracle.status != 'pass':
        return result('failed', oracle.reason, oracle_status=oracle.status,
                      completion_count=1, **base)

    if len(response.completions) != len(EXPECTED_EVENTS):
        return result('failed', 'response count differs from expected plan',
                      oracle_status=oracle.status, completion_count=1, **base)
    for index, (actual, expected) in enumerate(zip(response.completions, EXPECTED_EVENTS)):
        for field in ('port', 'we', 'addr', 'sel', 'cycle'):
            if getattr(actual, field) != getattr(expected, field):
                return result('failed', f'response {index} mismatches {field}',
                              oracle_status=oracle.status, completion_count=1, **base)
        data_field = 'wdata' if expected.we else 'rdata'
        if getattr(actual, data_field) != getattr(expected, data_field):
            return result('failed', f'response {index} mismatches {data_field}',
                          oracle_status=oracle.status, completion_count=1, **base)
    return result('passed', 'named synthetic classic workload completed with exact responses',
                  oracle_status=oracle.status, completion_count=1, **base)
