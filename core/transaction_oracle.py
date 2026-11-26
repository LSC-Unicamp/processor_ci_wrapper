"""Deterministic expected accepted-transaction oracle.

Parses ``ACCEPTED_EVENT`` trace lines emitted by ``internal/soc_main.cpp`` and
compares an observed sequence against an explicit, ordered expected plan with
exact cardinality. Reports the first missing, extra, or mismatched event with
index/field, preserving the raw observed line or cycle.

The accepted-event record (emitted on the active posedge using pre-edge
``cyc && stb && ack`` values) is:

    ACCEPTED_EVENT:<port>,<W|R>,0x<addr>,0x<sel>,0x<wdata>,0x<rdata>,<cycle>

where ``port`` is ``core`` or ``data_mem`` (the ``BUS_PORT`` macro) and
``sel`` is emitted as variable-length hex (``0x%X``). ``wdata`` applies to
writes and ``rdata`` to reads; the non-applicable data field is ignored when
comparing.

This oracle is trace-level evidence only: it does not prove protocol
acceptance, behavioral qualification, or testcase completion, never infers
completion from ``END_OF_SIM``, and never turns a legacy signature result into
full validation. An absent expected plan (``None``) is reported as
``unsupported``, distinct from a failing plan.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Sequence


# ACCEPTED_EVENT:<port>,<W|R>,0x<addr>,0x<sel>,0x<wdata>,0x<rdata>,<cycle>
# ``sel`` is variable-length hex (0x%X); all other numerics are fixed-width.
_ACCEPTED_EVENT_RE = re.compile(
    r'^ACCEPTED_EVENT:(core|data_mem),([WR]),'
    r'(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(\d+)\s*$'
)

_ACCEPTED_EVENT_PREFIX = 'ACCEPTED_EVENT:'

# Status values.
RESULT_PASS = 'pass'
RESULT_FAIL = 'fail'
RESULT_UNSUPPORTED = 'unsupported'
RESULT_MALFORMED = 'malformed'

# Compared fields, in priority order. The data field chosen depends on ``we``.
_COMPARE_FIELDS = ('port', 'we', 'addr', 'sel', 'cycle')


@dataclass(frozen=True)
class ExpectedEvent:
    """One expected accepted-transaction record.

    ``we`` True means write (``wdata`` is compared), False means read
    (``rdata`` is compared). The non-applicable data field is ignored during
    comparison, so callers may supply ``0`` for it.
    """

    port: str
    we: bool
    addr: int
    sel: int
    wdata: int
    rdata: int
    cycle: int


@dataclass(frozen=True)
class ObservedEvent:
    """One parsed observed accepted-transaction record."""

    port: str
    we: bool
    addr: int
    sel: int
    wdata: int
    rdata: int
    cycle: int
    raw_line: str


@dataclass(frozen=True)
class OracleResult:
    """Result of comparing observed accepted events against an expected plan."""

    status: str  # 'pass' | 'fail' | 'unsupported' | 'malformed'
    reason: str
    index: Optional[int] = None          # index of first problem
    field: Optional[str] = None          # field name of first mismatch
    expected: Optional[ExpectedEvent] = None
    observed: Optional[ObservedEvent] = None
    raw_line: Optional[str] = None       # raw observed line (fail/malformed)
    event_count: int = 0                 # number of observed events parsed
    expected_count: int = 0              # number of expected events
    events: tuple = ()                   # parsed observed events


def parse_accepted_events(stdout: str) -> tuple[list[ObservedEvent], Optional[str]]:
    """Parse ``ACCEPTED_EVENT`` lines from simulator stdout.

    Returns ``(events, malformed_line)``. When a line beginning with the
    ``ACCEPTED_EVENT:`` prefix fails to match the record format, parsing stops
    and ``malformed_line`` is the first offending raw line; otherwise
    ``malformed_line`` is ``None``. Non-``ACCEPTED_EVENT`` lines are ignored.
    """
    events: list[ObservedEvent] = []
    for line in (stdout or '').splitlines():
        stripped = line.strip()
        if not stripped.startswith(_ACCEPTED_EVENT_PREFIX):
            continue
        match = _ACCEPTED_EVENT_RE.match(stripped)
        if match is None:
            # A line that claims to be an accepted event but is malformed.
            return events, stripped
        events.append(
            ObservedEvent(
                port=match.group(1),
                we=(match.group(2) == 'W'),
                addr=int(match.group(3), 16),
                sel=int(match.group(4), 16),
                wdata=int(match.group(5), 16),
                rdata=int(match.group(6), 16),
                cycle=int(match.group(7)),
                raw_line=stripped,
            )
        )
    return events, None


def _data_field(we: bool) -> str:
    """The data field that applies for a write (``we=True``) or read."""
    return 'wdata' if we else 'rdata'


def _compare_event(expected: ExpectedEvent, observed: ObservedEvent) -> Optional[str]:
    """Return the first mismatching field name, or ``None`` when equal.

    Only the data field applicable to ``expected.we`` is compared (wdata for
    writes, rdata for reads).
    """
    for field in _COMPARE_FIELDS:
        if getattr(expected, field) != getattr(observed, field):
            return field
    data_field = _data_field(expected.we)
    if getattr(expected, data_field) != getattr(observed, data_field):
        return data_field
    return None


def compare(
    expected_events: Optional[Sequence[ExpectedEvent]],
    stdout: str,
) -> OracleResult:
    """Compare observed accepted events against an explicit expected plan.

    ``expected_events``:
        ``None``  -> no expected plan; status ``unsupported`` (not a pass,
                     not a fail).
        ``[]``    -> expect zero events (a valid plan; exact cardinality 0).
        list      -> ordered expected events compared index-by-index.

    The first missing, extra, or mismatched event is reported with its index
    and field, preserving the raw observed line or cycle. Exact cardinality is
    required: more or fewer observed events than expected is a failure.
    """
    # No expected plan: unsupported/unknown, distinct from a failing plan.
    if expected_events is None:
        return OracleResult(
            status=RESULT_UNSUPPORTED,
            reason=(
                'no expected transaction plan provided (unsupported/unknown); '
                'not a pass and not a fail'
            ),
            event_count=0,
            expected_count=0,
        )

    events, malformed = parse_accepted_events(stdout)
    expected_count = len(expected_events)
    observed_count = len(events)

    # Compare the shared prefix before checking length so an earlier mismatch
    # cannot be hidden by a later missing or extra event.
    for i, (expected, observed) in enumerate(zip(expected_events, events)):
        field = _compare_event(expected, observed)
        if field is not None:
            return OracleResult(
                status=RESULT_FAIL,
                reason=(
                    f'accepted event at index {i} mismatches on field '
                    f'{field}: expected {getattr(expected, field)!r}, '
                    f'observed {getattr(observed, field)!r} '
                    f'({observed.raw_line})'
                ),
                index=i,
                field=field,
                expected=expected,
                observed=observed,
                raw_line=observed.raw_line,
                event_count=observed_count,
                expected_count=expected_count,
                events=tuple(events),
            )

    if observed_count > expected_count:
        extra = events[expected_count]
        return OracleResult(
            status=RESULT_FAIL,
            reason=(
                f'extra accepted event at index {expected_count}: '
                f'{extra.raw_line} (no expected event at this index)'
            ),
            index=expected_count,
            field='<extra>',
            observed=extra,
            raw_line=extra.raw_line,
            event_count=observed_count,
            expected_count=expected_count,
            events=tuple(events),
        )

    if malformed is not None:
        return OracleResult(
            status=RESULT_MALFORMED,
            reason=f'malformed ACCEPTED_EVENT record: {malformed}',
            index=observed_count,
            field='<malformed>',
            raw_line=malformed,
            event_count=observed_count,
            expected_count=expected_count,
            events=tuple(events),
        )

    if observed_count < expected_count:
        missing = expected_events[observed_count]
        return OracleResult(
            status=RESULT_FAIL,
            reason=(
                f'missing accepted event at index {observed_count}: expected '
                f'{missing!r} but no further event observed'
            ),
            index=observed_count,
            field='<missing>',
            expected=missing,
            event_count=observed_count,
            expected_count=expected_count,
            events=tuple(events),
        )

    return OracleResult(
        status=RESULT_PASS,
        reason='all accepted events match the expected plan exactly',
        event_count=observed_count,
        expected_count=expected_count,
        events=tuple(events),
    )
