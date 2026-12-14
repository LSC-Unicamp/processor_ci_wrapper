"""Exact rendered adapter binding for named simple AXI4 SV profiles."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


_CHANNELS = (
    'AWID', 'AWADDR', 'AWVALID', 'AWREADY', 'WDATA', 'WSTRB',
    'WVALID', 'WREADY', 'BID', 'BRESP', 'BVALID', 'BREADY',
    'ARID', 'ARADDR', 'ARVALID', 'ARREADY', 'RID', 'RDATA',
    'RRESP', 'RVALID', 'RREADY',
)
_WB = {
    'WB_CYC': 'core_cyc', 'WB_STB': 'core_stb', 'WB_WE': 'core_we',
    'WB_ADDR': 'core_addr', 'WB_WDATA': 'core_data_out',
    'WB_SEL': 'core_sel', 'WB_RDATA': 'core_data_in',
    'WB_ACK': 'core_ack',
}
_PARAMETERS = {
    'ADDR_WIDTH': '32', 'DATA_WIDTH': '32', 'ID_WIDTH': '4',
    'ACCEPTED_HANDSHAKE_OPT_IN': '1',
}


@dataclass(frozen=True)
class SimpleAxi4SvAdapterReceipt:
    wrapper_sha256: str
    primary_parameters: tuple[tuple[str, str], ...]
    primary_edges: tuple[tuple[str, str], ...]
    data_parameters: tuple[tuple[str, str], ...] = ()
    data_edges: tuple[tuple[str, str], ...] = ()


def _associations(lines: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in lines.splitlines():
        source = line.split('//', 1)[0].strip()
        if not source:
            continue
        match = re.fullmatch(r'\.([A-Za-z_]\w*)\s*\(([^()\n]*)\)\s*,?', source)
        if match is None:
            raise ValueError('Selected simple AXI4 SV adapter association is malformed')
        name, value = match.groups()
        if name in result:
            raise ValueError(f'Selected simple AXI4 SV duplicate adapter port {name}')
        result[name] = value.strip()
    return result


def _instance(text: str, name: str, *, aligned_single: bool) -> tuple[dict[str, str], dict[str, str]]:
    headers = list(re.finditer(
        rf'\baxi4_to_wishbone_simple\s*#\s*\(([^;]*?)\)\s*{name}\s*\(',
        text, re.DOTALL))
    if len(headers) != 1:
        raise ValueError(f'Selected simple AXI4 SV {name} is missing or duplicated')
    parameters = _associations(headers[0][1])
    expected_parameters = {**_PARAMETERS,
                           **({'SINGLE_ALIGNED_ADDR_GUARD': '1'} if aligned_single else {})}
    if parameters != expected_parameters:
        raise ValueError('Selected simple AXI4 SV adapter parameters differ')
    tail = text[headers[0].end():]
    ending = re.search(r'(?m)^\s*\);\s*$', tail)
    if ending is None:
        raise ValueError('Selected simple AXI4 SV adapter port map is unterminated')
    return parameters, _associations(tail[:ending.start()])


def admit_named_simple_axi4_sv_adapter(
    path: Path, *, dual: bool = False,
) -> SimpleAxi4SvAdapterReceipt:
    """Require the complete selected adapter maps before validation."""
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError('Selected simple AXI4 SV wrapper is not a regular file')
    raw = source.read_bytes()
    text = raw.decode('utf-8')
    instances = re.findall(
        r'\baxi4_to_wishbone_simple\s*#\s*\([^;]*?\)\s*(\w+)\s*\(',
        text, re.DOTALL)
    names = ['u_axi4_to_wishbone_simple']
    if dual:
        names.append('u_data_axi4_to_wishbone_simple')
    if sorted(instances) != sorted(names) or any(
        len(re.findall(rf'\b{name}\s*\(', text)) != 1 for name in names
    ):
        raise ValueError('Selected simple AXI4 SV adapter instance set differs')
    if not dual and re.search(r'\bu_data_axi4_to_wishbone_simple\s*\(', text):
        raise ValueError('Selected simple AXI4 SV Single has a data adapter')
    primary_parameters, primary = _instance(text, names[0], aligned_single=not dual)
    expected_primary = {
        'clk': 'clk_core', 'rst_n': '~rst_core',
        **{f'AXI_{name}': f'AXI_{name}' for name in _CHANNELS}, **_WB,
    }
    if primary != expected_primary:
        raise ValueError('Selected simple AXI4 SV primary adapter edges differ')
    data_parameters: dict[str, str] = {}
    data: dict[str, str] = {}
    if dual:
        data_parameters, data = _instance(text, names[1], aligned_single=False)
        expected_data = {
            'clk': 'clk_core', 'rst_n': '~rst_core',
            **{f'AXI_{name}': f'DATA_AXI_{name}' for name in _CHANNELS},
            **{name: value.replace('core_', 'data_mem_')
               for name, value in _WB.items()},
        }
        if data != expected_data:
            raise ValueError('Selected simple AXI4 SV data adapter edges differ')
    return SimpleAxi4SvAdapterReceipt(
        hashlib.sha256(raw).hexdigest(),
        tuple(sorted(primary_parameters.items())), tuple(sorted(primary.items())),
        tuple(sorted(data_parameters.items())), tuple(sorted(data.items())),
    )
