"""Exact rendered adapter binding for named AXI4-Lite SV Single."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


_CHANNELS = (
    'AWADDR', 'AWPROT', 'AWVALID', 'AWREADY',
    'WDATA', 'WSTRB', 'WVALID', 'WREADY',
    'BRESP', 'BVALID', 'BREADY',
    'ARADDR', 'ARPROT', 'ARVALID', 'ARREADY',
    'RDATA', 'RRESP', 'RVALID', 'RREADY',
)
_WB = {
    'wb_adr_o': 'core_addr', 'wb_dat_o': 'core_data_out',
    'wb_we_o': 'core_we', 'wb_stb_o': 'core_stb',
    'wb_cyc_o': 'core_cyc', 'wb_sel_o': 'core_sel',
    'wb_dat_i': 'core_data_in', 'wb_ack_i': 'core_ack',
    'wb_err_i': '0',
}
_PARAMETERS = {
    'ADDR_WIDTH': '32', 'DATA_WIDTH': '32',
    'DECOUPLED_WRITE_OPT_IN': '1',
}


@dataclass(frozen=True)
class Axi4LiteSvAdapterReceipt:
    wrapper_sha256: str
    parameters: tuple[tuple[str, str], ...]
    port_edges: tuple[tuple[str, str], ...]


def _associations(lines: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in lines.splitlines():
        source = line.split('//', 1)[0].strip()
        if not source:
            continue
        match = re.fullmatch(r'\.([A-Za-z_]\w*)\s*\(([^()\n]*)\)\s*,?', source)
        if match is None:
            raise ValueError('Selected AXI4-Lite SV adapter association is malformed')
        name, value = match.groups()
        if name in result:
            raise ValueError(f'Selected AXI4-Lite SV duplicate adapter port {name}')
        result[name] = value.strip()
    return result


def admit_named_axi4lite_sv_single_adapter(path: Path) -> Axi4LiteSvAdapterReceipt:
    """Compare the complete selected adapter instance before validation."""
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError('Selected AXI4-Lite SV wrapper is not a regular file')
    raw = source.read_bytes()
    text = raw.decode('utf-8')
    if re.search(r'\bu_data_AXI4Lite_to_Wishbone\s*\(', text):
        raise ValueError('Selected AXI4-Lite SV Single has a data adapter')
    headers = list(re.finditer(
        r'\bAXI4Lite_to_Wishbone\s*#\s*\((.*?)\)\s*u_AXI4Lite_to_Wishbone\s*\(',
        text, re.DOTALL))
    if len(headers) != 1:
        raise ValueError('Selected AXI4-Lite SV core adapter is missing or duplicated')
    parameters = _associations(headers[0][1])
    if parameters != _PARAMETERS:
        raise ValueError('Selected AXI4-Lite SV adapter parameters differ')
    tail = text[headers[0].end():]
    ending = re.search(r'(?m)^\s*\);\s*$', tail)
    if ending is None:
        raise ValueError('Selected AXI4-Lite SV adapter port map is unterminated')
    ports = _associations(tail[:ending.start()])
    expected = {
        'ACLK': 'clk_core', 'ARESETN': '~rst_core',
        **{name: name for name in _CHANNELS}, **_WB,
    }
    if ports != expected:
        raise ValueError('Selected AXI4-Lite SV adapter port edges differ')
    return Axi4LiteSvAdapterReceipt(
        hashlib.sha256(raw).hexdigest(), tuple(sorted(parameters.items())),
        tuple(sorted(ports.items())),
    )
