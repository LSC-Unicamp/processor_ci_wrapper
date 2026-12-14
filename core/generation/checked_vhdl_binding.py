"""Opt-in validation of reviewed VHDL port bindings.

No inference or implicit tie-offs: callers supply the port manifest and every
required binding. This checks structure against caller metadata only; a
separate HDL elaboration must verify expression syntax and signal semantics.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Direction = Literal['in', 'out']
Kind = Literal['signal', 'constant', 'open']


@dataclass(frozen=True)
class Port:
    name: str
    direction: Direction
    width: int
    role: str


@dataclass(frozen=True)
class Binding:
    port: str
    kind: Kind
    expression: str
    width: int
    role: str


class BindingError(ValueError):
    pass


def checked_port_map(ports: list[Port], bindings: list[Binding]) -> dict[str, str]:
    """Validate and return an explicit candidate map, in manifest order.

    Signal expression semantics (including latency) need separate reviewed evidence;
    this checker covers the structural connection contract only.
    """
    names = [p.name.lower() for p in ports]
    if len(names) != len(set(names)):
        raise BindingError('duplicate port declaration')
    if any(p.width < 1 or p.direction not in ('in', 'out') or not p.role for p in ports):
        raise BindingError('invalid port declaration')
    by_name = {p.name.lower(): p for p in ports}
    result: dict[str, str] = {}
    for b in bindings:
        key = b.port.lower()
        if key not in by_name:
            raise BindingError(f'unknown port: {b.port}')
        p = by_name[key]
        if key in result:
            raise BindingError(f'duplicate binding: {b.port}')
        if b.width != p.width or b.role != p.role:
            raise BindingError(f'width/role mismatch: {b.port}')
        if b.kind not in ('signal', 'constant', 'open') or not b.expression.strip():
            raise BindingError(f'unsupported binding: {b.port}')
        if b.kind == 'open' and (p.direction != 'out' or b.expression.lower() != 'open'):
            raise BindingError(f'invalid open: {b.port}')
        if p.role in ('clock', 'reset_active_low', 'instruction_request', 'instruction_address',
                      'data_request', 'data_address', 'data_write_enable', 'data_byte_enable',
                      'data_write_data', 'grant', 'response_valid', 'response_data') and b.kind != 'signal':
            raise BindingError(f'active protocol port requires signal: {b.port}')
        if b.kind == 'constant' and p.direction != 'in':
            raise BindingError(f'constant on output: {b.port}')
        if b.kind == 'constant' and b.expression not in ("'0'", "'1'", "(others => '0')", "(others => '1')"):
            raise BindingError(f'unsupported constant: {b.port}')
        result[key] = b.expression
    missing = [p.name for p in ports if p.name.lower() not in result]
    if missing:
        raise BindingError('missing required binding: ' + ', '.join(missing))
    return {p.name: result[p.name.lower()] for p in ports}
