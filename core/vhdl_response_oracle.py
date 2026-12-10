"""Reusable response-aware validation of the test-only VHDL ACK report format.

Parses the ACK note lines emitted by the test-only GHDL fixture bench
(``tests/fixtures/vhdl_response_parity``) and compares the observed sequence
against an independently supplied, ordered expected sequence:

    VHDL_ACCEPT:<W|R>,0x<8 hex>,0x<8 hex>,<decimal cycle>
    VHDL_RESPONSE:<W|R>,0x<8 hex>,<decimal cycle>

``VHDL_ACCEPT`` carries the master-side request (kind, address, driven data)
and the ACK cycle; ``VHDL_RESPONSE`` carries the memory data port sampled with
ACK (kind, sampled data, same cycle). One complete ACK event is the pair of a
matching accept and its response. Unrelated GHDL stdout lines are ignored; any
line claiming to be one of the two markers must match the exact format or the
whole validation fails closed.

Fail-closed stream rules (each yields a non-pass result):

* malformed marker line (prefix present, format not exact);
* response with no pending accept (extra/unpaired response, also a duplicate
  response after an already paired accept);
* accept while another accept is still pending (duplicate/ambiguous order);
* accept left without a response at end of stream (missing response);
* response kind or cycle differing from its pending accept (pair mismatch);
* accepted cycles not strictly increasing (non-increasing accepted cycle).

The comparison requires exact cardinality and exact ``we``/``addr``/``wdata``/
``rdata`` fields. Cycle checks stay separate from expected operations because
SV and VHDL ACK timing differs: ``cycle`` is validated for strict increase on
the observed stream but is never compared against the expected plan.

This module is pure test-only evidence for the accepted test-only VHDL report
protocol. It has no production ``hdl_process`` call site, never infers
signature/tohost semantics, never lets a signature line count as a behavioral
pass, never constructs a production directed-validation result, and never
mutates its inputs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Sequence


# GHDL prefixes note lines with a location/time context, so the marker is
# searched for inside each line; from the marker on, the record must be exact.
_ACCEPT_RE = re.compile(
    r'VHDL_ACCEPT:([WR]),(0x[0-9A-Fa-f]{8}),(0x[0-9A-Fa-f]{8}),(\d+)\s*$'
)
_RESPONSE_RE = re.compile(
    r'VHDL_RESPONSE:([WR]),(0x[0-9A-Fa-f]{8}),(\d+)\s*$'
)

_ACCEPT_PREFIX = 'VHDL_ACCEPT:'
_RESPONSE_PREFIX = 'VHDL_RESPONSE:'

# Status values, following core.transaction_oracle conventions.
RESULT_PASS = 'pass'
RESULT_FAIL = 'fail'
RESULT_UNSUPPORTED = 'unsupported'
RESULT_MALFORMED = 'malformed'

# Compared fields, in priority order. ``cycle`` is deliberately absent:
# observed cycles are validated separately for strict increase, and expected
# cycles are never compared because SV and VHDL ACK timing differs.
_COMPARE_FIELDS = ('we', 'addr', 'wdata', 'rdata')

# Parse issue kinds.
ISSUE_MALFORMED = 'malformed'
ISSUE_UNPAIRED_RESPONSE = 'unpaired_response'
ISSUE_AMBIGUOUS_ACCEPT = 'ambiguous_accept'
ISSUE_MISSING_RESPONSE = 'missing_response'
ISSUE_PAIR_MISMATCH = 'pair_mismatch'
ISSUE_NON_INCREASING_CYCLE = 'non_increasing_cycle'


@dataclass(frozen=True)
class VhdlAckEvent:
    """One accepted VHDL ACK event: an accept and its matching response.

    ``we`` True means write (``wdata`` is the driven data), False means read
    (``rdata`` is the data sampled from the memory port on ACK). ``cycle`` is
    the ACK cycle reported by both marker lines. The record is immutable and
    carries no signature/tohost semantics.
    """

    we: bool
    addr: int
    wdata: int
    rdata: int
    cycle: int


@dataclass(frozen=True)
class VhdlAckIssue:
    """One fail-closed stream problem found while parsing the ACK report."""

    kind: str        # e.g. 'malformed', 'unpaired_response', ...
    raw_line: str    # offending raw stdout line, or '' for end-of-stream cases
    detail: str      # human-readable description


@dataclass(frozen=True)
class VhdlAckParse:
    """Result of parsing the ACK report from GHDL stdout.

    ``events`` holds the complete ACK events paired before ``issue`` was hit;
    ``issue`` is ``None`` only when the stream is fully well-formed.
    """

    events: tuple
    issue: Optional[VhdlAckIssue] = None


@dataclass(frozen=True)
class VhdlAckComparisonResult:
    """Comparison of an expected ACK plan against the observed stream.

    ``first_mismatch`` is the index of the first expected/observed field
    mismatch or missing event, ``len(expected)`` when observations exceed the
    plan, and ``None`` when there is no expected/observed mismatch (which is
    not by itself a pass: see ``status``/``reason`` for stream issues).
    """

    status: str  # 'pass' | 'fail' | 'unsupported' | 'malformed'
    reason: str
    observed_count: int
    expected_count: int
    first_mismatch: Optional[int] = None


def parse_vhdl_ack_events(stdout: str) -> VhdlAckParse:
    """Parse GHDL stdout into paired VHDL ACK events, failing closed.

    Only lines containing the ``VHDL_ACCEPT:`` / ``VHDL_RESPONSE:`` markers are
    considered; unrelated GHDL messages are ignored. A marker line whose record
    is not exact is a malformed issue and parsing stops there. Each accept must
    be answered by the immediately following response with the same kind and
    cycle; extra, duplicate, unpaired, ambiguously ordered, or non-increasing
    cases produce an issue and stop parsing. The input is never mutated.
    """
    events: list = []
    pending = None  # (kind, addr, wdata, cycle) of an accept awaiting response
    for line in (stdout or '').splitlines():
        stripped = line.strip()
        if _ACCEPT_PREFIX in stripped and _RESPONSE_PREFIX in stripped:
            # Two markers on one line are ambiguous; never regex-match one.
            return VhdlAckParse(
                events=tuple(events),
                issue=VhdlAckIssue(
                    kind=ISSUE_MALFORMED,
                    raw_line=stripped,
                    detail='line carries both ACK markers; ambiguous record',
                ),
            )
        accept = _ACCEPT_RE.search(stripped)
        response = _RESPONSE_RE.search(stripped)
        if accept is not None:
            if pending is not None:
                return VhdlAckParse(
                    events=tuple(events),
                    issue=VhdlAckIssue(
                        kind=ISSUE_AMBIGUOUS_ACCEPT,
                        raw_line=stripped,
                        detail=(
                            f'accept {stripped!r} before the pending accept '
                            f'{pending!r} received its response: duplicate or '
                            f'ambiguous order'
                        ),
                    ),
                )
            kind, addr, wdata, cycle = accept.groups()
            cycle = int(cycle)
            pending = (kind, int(addr, 16), int(wdata, 16), cycle)
            if events and cycle <= events[-1].cycle:
                return VhdlAckParse(
                    events=tuple(events),
                    issue=VhdlAckIssue(
                        kind=ISSUE_NON_INCREASING_CYCLE,
                        raw_line=stripped,
                        detail=(
                            f'accepted cycle {cycle} does not increase over the '
                            f'previous accepted cycle {events[-1].cycle}'
                        ),
                    ),
                )
        elif response is not None:
            if pending is None:
                return VhdlAckParse(
                    events=tuple(events),
                    issue=VhdlAckIssue(
                        kind=ISSUE_UNPAIRED_RESPONSE,
                        raw_line=stripped,
                        detail=f'response {stripped!r} has no pending accept',
                    ),
                )
            kind, rdata, cycle = response.groups()
            p_kind, p_addr, p_wdata, p_cycle = pending
            if kind != p_kind or int(cycle) != p_cycle:
                return VhdlAckParse(
                    events=tuple(events),
                    issue=VhdlAckIssue(
                        kind=ISSUE_PAIR_MISMATCH,
                        raw_line=stripped,
                        detail=(
                            f'response ({kind}, cycle {cycle}) differs from its '
                            f'pending accept ({p_kind}, cycle {p_cycle})'
                        ),
                    ),
                )
            events.append(
                VhdlAckEvent(
                    we=(p_kind == 'W'),
                    addr=p_addr,
                    wdata=p_wdata,
                    rdata=int(rdata, 16),
                    cycle=p_cycle,
                )
            )
            pending = None
        elif _ACCEPT_PREFIX in stripped or _RESPONSE_PREFIX in stripped:
            # A line claims to be an ACK marker but the record is not exact.
            return VhdlAckParse(
                events=tuple(events),
                issue=VhdlAckIssue(
                    kind=ISSUE_MALFORMED,
                    raw_line=stripped,
                    detail='ACK marker line does not match the exact format',
                ),
            )
    if pending is not None:
        kind, addr, wdata, cycle = pending
        return VhdlAckParse(
            events=tuple(events),
            issue=VhdlAckIssue(
                kind=ISSUE_MISSING_RESPONSE,
                raw_line='',
                detail=(
                    f'accept ({kind}, addr 0x{addr:08X}, wdata 0x{wdata:08X}, '
                    f'cycle {cycle}) was never answered by a response'
                ),
            ),
        )
    return VhdlAckParse(events=tuple(events), issue=None)


def _compare_event(expected: VhdlAckEvent, observed: VhdlAckEvent) -> Optional[str]:
    """Return the first mismatching field name, or ``None`` when equal.

    Only ``we``/``addr``/``wdata``/``rdata`` are compared; ``cycle`` is
    intentionally excluded because SV and VHDL ACK timing differs.
    """
    for field in _COMPARE_FIELDS:
        if getattr(expected, field) != getattr(observed, field):
            return field
    return None


def compare_vhdl_ack(
    expected: Optional[Sequence],
    parsed: VhdlAckParse,
) -> VhdlAckComparisonResult:
    """Compare an independently supplied ordered expected ACK plan.

    ``expected``:
        ``None``  -> no expected plan; status ``unsupported`` (not a pass,
                     not a fail).
        ``[]``    -> expect zero events (a valid plan; exact cardinality 0).
        sequence  -> ordered ``VhdlAckEvent`` records compared index-by-index
                     on ``we``/``addr``/``wdata``/``rdata`` with exact
                     cardinality; expected ``cycle`` values are ignored.

    A parse issue fails closed before any comparison: ``malformed`` yields
    status ``malformed``, every other issue yields status ``fail``. Neither a
    signature line nor an unrelated GHDL message can produce a pass; only an
    exact match of the full expected plan on a well-formed stream can.
    """
    observed = parsed.events
    observed_count = len(observed)
    if expected is None:
        return VhdlAckComparisonResult(
            status=RESULT_UNSUPPORTED,
            reason=(
                'no expected VHDL ACK plan provided (unsupported/unknown); '
                'not a pass and not a fail'
            ),
            observed_count=0,
            expected_count=0,
        )

    expected_count = len(expected)

    if parsed.issue is not None:
        issue = parsed.issue
        status = RESULT_MALFORMED if issue.kind == ISSUE_MALFORMED else RESULT_FAIL
        return VhdlAckComparisonResult(
            status=status,
            reason=f'VHDL ACK stream {issue.kind}: {issue.detail}',
            observed_count=observed_count,
            expected_count=expected_count,
        )

    # Compare the shared prefix before checking length so an earlier mismatch
    # cannot be hidden by a later missing or extra event.
    for i, (want, got) in enumerate(zip(expected, observed)):
        field = _compare_event(want, got)
        if field is not None:
            return VhdlAckComparisonResult(
                status=RESULT_FAIL,
                reason=(
                    f'VHDL ACK event at index {i} mismatches on field {field}: '
                    f'expected {getattr(want, field)!r}, observed '
                    f'{getattr(got, field)!r}'
                ),
                observed_count=observed_count,
                expected_count=expected_count,
                first_mismatch=i,
            )

    if observed_count > expected_count:
        extra = observed[expected_count]
        return VhdlAckComparisonResult(
            status=RESULT_FAIL,
            reason=(
                f'extra VHDL ACK event at index {expected_count}: '
                f'{extra!r} (no expected event at this index)'
            ),
            observed_count=observed_count,
            expected_count=expected_count,
            first_mismatch=expected_count,
        )

    if observed_count < expected_count:
        missing = expected[observed_count]
        return VhdlAckComparisonResult(
            status=RESULT_FAIL,
            reason=(
                f'missing VHDL ACK event at index {observed_count}: expected '
                f'{missing!r} but no further event observed'
            ),
            observed_count=observed_count,
            expected_count=expected_count,
            first_mismatch=observed_count,
        )

    return VhdlAckComparisonResult(
        status=RESULT_PASS,
        reason='all VHDL ACK events match the expected plan exactly',
        observed_count=observed_count,
        expected_count=expected_count,
    )
