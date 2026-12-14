"""Pure response-edge monitor for the WRAP-01-T3 classic Wishbone profile.

This checks ``WB_EDGE`` trace evidence only. An independent workload plan and
explicit testcase completion are still required before qualification.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from core.transaction_oracle import parse_accepted_events


_EDGE_RE = re.compile(
    r'^WB_EDGE:(core|data_mem),([01]),([01]),([01]),([01]),([01]),'
    r'0x([0-9A-Fa-f]{8}),0x([0-9A-Fa-f]+),'
    r'0x([0-9A-Fa-f]{8}),0x([0-9A-Fa-f]{8}),(\d+)$'
)


@dataclass(frozen=True)
class EdgeRecord:
    port: str
    rst_n: bool
    cyc: bool
    stb: bool
    ack: bool
    we: bool
    addr: int
    sel: int
    wdata: int
    rdata: int
    cycle: int
    raw_line: str


@dataclass(frozen=True)
class Completion:
    port: str
    epoch: int
    cycle: int
    we: bool
    addr: int
    sel: int
    wdata: int
    rdata: int


@dataclass(frozen=True)
class MonitorResult:
    status: str  # pass | fail | malformed | unsupported
    reason: str
    completions: tuple[Completion, ...] = ()
    edge_count: int = 0
    port_counts: tuple[tuple[str, int], ...] = ()
    port: str | None = None
    cycle: int | None = None
    field: str | None = None


@dataclass(frozen=True)
class ReconciliationResult:
    status: str  # pass | fail | malformed | unsupported
    reason: str
    completion_count: int
    accepted_count: int
    index: int | None = None
    field: str | None = None


def _parse_edge(line: str) -> EdgeRecord | None:
    match = _EDGE_RE.fullmatch(line)
    if match is None:
        return None
    return EdgeRecord(
        port=match.group(1),
        rst_n=match.group(2) == '1',
        cyc=match.group(3) == '1',
        stb=match.group(4) == '1',
        ack=match.group(5) == '1',
        we=match.group(6) == '1',
        addr=int(match.group(7), 16),
        sel=int(match.group(8), 16),
        wdata=int(match.group(9), 16),
        rdata=int(match.group(10), 16),
        cycle=int(match.group(11)),
        raw_line=line,
    )


def monitor(stdout: str) -> MonitorResult:
    """Check the first request/response violation independently for each port.

    A reset row cancels its port's pending request. Every active edge with
    ``cyc && stb && ack`` completes one transfer, including consecutive equal
    payloads. An unacknowledged request at trace end is incomplete.
    """
    pending: dict[str, EdgeRecord] = {}
    last_cycle: dict[str, int] = {}
    epoch: dict[str, int] = {}
    in_reset: dict[str, bool] = {}
    counts: dict[str, int] = {}
    completions: list[Completion] = []
    edge_count = 0

    def result(status: str, reason: str, *, port: str | None = None,
               cycle: int | None = None, field: str | None = None) -> MonitorResult:
        return MonitorResult(
            status=status,
            reason=reason,
            completions=tuple(completions),
            edge_count=edge_count,
            port_counts=tuple(sorted(counts.items())),
            port=port,
            cycle=cycle,
            field=field,
        )

    def complete(edge: EdgeRecord) -> None:
        completions.append(Completion(
            port=edge.port,
            epoch=epoch.get(edge.port, 0),
            cycle=edge.cycle,
            we=edge.we,
            addr=edge.addr,
            sel=edge.sel,
            wdata=edge.wdata,
            rdata=edge.rdata,
        ))
        counts[edge.port] += 1

    for raw_line in (stdout or '').splitlines():
        line = raw_line.strip()
        if not line.startswith('WB_EDGE:'):
            continue
        edge = _parse_edge(line)
        if edge is None:
            return result('malformed', f'malformed WB_EDGE record: {line}',
                          field='<malformed>')
        edge_count += 1
        counts.setdefault(edge.port, 0)
        if edge.port in last_cycle and edge.cycle <= last_cycle[edge.port]:
            return result('fail', f'{edge.port} edge cycle {edge.cycle} is not '
                          f'after cycle {last_cycle[edge.port]}',
                          port=edge.port, cycle=edge.cycle, field='cycle')
        last_cycle[edge.port] = edge.cycle

        if not edge.rst_n:
            if not in_reset.get(edge.port, False):
                epoch[edge.port] = epoch.get(edge.port, 0) + 1
            in_reset[edge.port] = True
            pending.pop(edge.port, None)
            continue
        in_reset[edge.port] = False

        request = pending.get(edge.port)
        if request is not None:
            for field in ('cyc', 'stb', 'we', 'addr', 'sel'):
                required = True if field in ('cyc', 'stb') else getattr(request, field)
                if getattr(edge, field) != required:
                    return result('fail', f'{edge.port} stalled request changed '
                                  f'{field} at cycle {edge.cycle}',
                                  port=edge.port, cycle=edge.cycle, field=field)
            if request.we and edge.wdata != request.wdata:
                return result('fail', f'{edge.port} stalled request changed '
                              f'wdata at cycle {edge.cycle}',
                              port=edge.port, cycle=edge.cycle, field='wdata')
            if edge.ack:
                complete(edge)
                del pending[edge.port]
            continue

        if edge.ack and not (edge.cyc and edge.stb):
            return result('fail', f'{edge.port} unsolicited ACK at cycle '
                          f'{edge.cycle}', port=edge.port, cycle=edge.cycle,
                          field='ack')
        if edge.cyc and edge.stb:
            if edge.ack:
                complete(edge)
            else:
                pending[edge.port] = edge

    if edge_count == 0:
        return result('unsupported', 'no WB_EDGE evidence')
    if pending:
        first = min(pending.values(), key=lambda edge: (edge.cycle, edge.port))
        return result('fail', f'{first.port} request at cycle {first.cycle} '
                      'has no response before trace end', port=first.port,
                      cycle=first.cycle, field='ack')
    return result('pass', 'all observed requests have valid response edges')


def reconcile_accepted(stdout: str) -> ReconciliationResult:
    """Match classic 32-bit response edges to emitted accepted-event records.

    Both records come from the same selected trace, but describe distinct
    observations. This check does not establish an independent workload result
    or qualify other bus protocols. Missing accepted-event evidence is
    unsupported, rather than a vacuous pass.
    """
    response = monitor(stdout)
    events, malformed = parse_accepted_events(stdout)
    completions = response.completions
    if response.status != 'pass':
        return ReconciliationResult(response.status, response.reason,
                                    len(completions), len(events), field=response.field)
    if malformed is not None:
        return ReconciliationResult('malformed', f'malformed accepted event: {malformed}',
                                    len(completions), len(events), len(events), '<malformed>')
    if not events:
        return ReconciliationResult('unsupported', 'no ACCEPTED_EVENT evidence',
                                    len(completions), 0)

    for index, (completion, event) in enumerate(zip(completions, events)):
        for field in ('port', 'cycle', 'we', 'addr', 'sel'):
            if getattr(completion, field) != getattr(event, field):
                return ReconciliationResult(
                    'fail', f'completion {index} differs from accepted event on {field}',
                    len(completions), len(events), index, field)
        data_field = 'wdata' if completion.we else 'rdata'
        if getattr(completion, data_field) != getattr(event, data_field):
            return ReconciliationResult(
                'fail', f'completion {index} differs from accepted event on {data_field}',
                len(completions), len(events), index, data_field)
    if len(completions) != len(events):
        index = min(len(completions), len(events))
        return ReconciliationResult('fail', f'completion/accepted count differs at {index}',
                                    len(completions), len(events), index, '<count>')
    return ReconciliationResult('pass', 'each completion matches one ordered accepted event',
                                len(completions), len(events))
