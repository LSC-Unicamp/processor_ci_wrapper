"""The post-tohost fetch is outstanding, not a completed response."""
from __future__ import annotations

import gzip
import hashlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from p1c_cv32e40s_response_edges import parse_edges  # noqa: E402


def _with_totals(lines: list[str]) -> str:
    events = [line for line in lines if line.startswith(('EDGE_ACCEPT:', 'EDGE_RESPONSE:'))]
    totals = [sum(line.startswith(f'EDGE_{kind}:{port},') for line in events)
              for port in ('I', 'D') for kind in ('ACCEPT', 'RESPONSE')]
    return '\n'.join([*events, 'EDGE_TOTAL:' + ','.join(map(str, totals))])


def test_saved_reference_has_only_terminal_instruction_fetch() -> None:
    receipt = ROOT / 'docs/p1c-cv32-edge-C-2026-12-13.stdout.gz'
    assert hashlib.sha256(receipt.read_bytes()).hexdigest() == (
        'dfb4bf1099d6c004034f5e3753f255237287d3b64c4397ac199a808b04acbb95')
    with gzip.open(receipt, 'rt') as stream:
        raw = stream.read()
    result = parse_edges(raw)
    assert result['totals'] == {'instr_accept': 3818, 'instr_response': 3817,
                                'data_accept': 879, 'data_response': 879}
    assert result['first_unmatched'] is None
    assert result['terminal_cutoff_accounted']
    assert result['outstanding'] == {'I': 1, 'D': 0}
    assert result['terminal_pending']['I'] == [result['rows'][-1]]
    assert result['rows'][-1]['address'] == '00041598'

    lines = [line for line in raw.splitlines() if line.startswith(('EDGE_ACCEPT:', 'EDGE_RESPONSE:'))]
    first_i_response = next(i for i, line in enumerate(lines) if line.startswith('EDGE_RESPONSE:I,'))
    first_d_response = next(i for i, line in enumerate(lines) if line.startswith('EDGE_RESPONSE:D,'))
    for mutant in (
        lines[:first_i_response] + lines[first_i_response + 1:],
        ['EDGE_RESPONSE:I,00000000', *lines],
        lines[:first_d_response] + lines[first_d_response + 1:],
        [*lines, 'EDGE_ACCEPT:I,0004159c,0,f,00000000'],
    ):
        parsed = parse_edges(_with_totals(mutant))
        assert not parsed['terminal_cutoff_accounted']
