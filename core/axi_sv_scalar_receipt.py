"""Finite rendered clock/reset receipt for named SV AXI adapter profiles."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


_ADAPTERS = {
    'axi4lite': ('u_AXI4Lite_to_Wishbone', 'u_data_AXI4Lite_to_Wishbone',
                 'ACLK', 'ARESETN'),
    'simple_axi4': ('u_axi4_to_wishbone_simple',
                    'u_data_axi4_to_wishbone_simple', 'clk', 'rst_n'),
}


@dataclass(frozen=True)
class SvScalarReceipt:
    wrapper_sha256: str
    family: str
    dual: bool
    edges: tuple[tuple[str, str, str], ...]


def _instance(text: str, name: str) -> str:
    matches = list(re.finditer(rf'\b{re.escape(name)}\s*\(', text))
    if len(matches) != 1:
        raise ValueError(f'Selected SV {name} instance is missing or duplicated')
    tail = text[matches[0].end():]
    end = re.search(r'(?m)^\s*\);\s*$', tail)
    if end is None:
        raise ValueError(f'Selected SV {name} instance has no terminator')
    return tail[:end.start()]


def _edge(block: str, port: str, expected: str) -> str:
    found = []
    for line in block.splitlines():
        source = line.split('//', 1)[0]
        if re.match(rf'\s*\.{re.escape(port)}\b', source):
            match = re.fullmatch(
                rf'\s*\.{re.escape(port)}\s*\(([^()\n]*(?:\([^()\n]*\))?)\)\s*,?\s*',
                source)
            if match is None:
                raise ValueError(f'Selected SV {port} association is malformed')
            found.append(match[1].strip())
    if found != [expected]:
        raise ValueError(f'Selected SV {port} clock/reset edge differs')
    return found[0]


def admit_named_sv_scalar(path: Path, *, family: str, dual: bool) -> SvScalarReceipt:
    """Check exact Processor and adapter scalar edges before validation."""
    if family not in _ADAPTERS or type(dual) is not bool:
        raise ValueError('Selected SV scalar profile is unsupported')
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError('Selected SV scalar wrapper is not a regular file')
    raw = source.read_bytes()
    text = raw.decode('utf-8')
    core_name, data_name, clock_port, reset_port = _ADAPTERS[family]
    expected = [
        ('Processor', 'clk_i', 'clk_core'),
        ('Processor', 'rst_ni', '~rst_core'),
        (core_name, clock_port, 'clk_core'),
        (core_name, reset_port, '~rst_core'),
    ]
    if dual:
        expected.extend((
            (data_name, clock_port, 'clk_core'),
            (data_name, reset_port, '~rst_core'),
        ))
    elif re.search(rf'\b{re.escape(data_name)}\s*\(', text):
        raise ValueError('Selected SV Single has an unexpected data adapter')
    instances = {name: _instance(text, name) for name, _, _ in expected}
    for name, port, expression in expected:
        _edge(instances[name], port, expression)
    return SvScalarReceipt(hashlib.sha256(raw).hexdigest(), family, dual,
                           tuple(expected))
