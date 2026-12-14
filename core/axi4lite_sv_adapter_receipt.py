"""Exact rendered adapter bindings for named AXI4-Lite SV profiles."""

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
_SINGLE_PARAMETERS = {**_PARAMETERS, 'SINGLE_ALIGNED_ADDR_GUARD': '1'}


@dataclass(frozen=True)
class Axi4LiteSvAdapterReceipt:
    wrapper_sha256: str
    parameters: tuple[tuple[str, str], ...]
    port_edges: tuple[tuple[str, str], ...]
    data_parameters: tuple[tuple[str, str], ...] = ()
    data_port_edges: tuple[tuple[str, str], ...] = ()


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


def _instance(text: str, name: str, *, single: bool = False) -> tuple[dict[str, str], dict[str, str]]:
    headers = list(re.finditer(
        rf'\bAXI4Lite_to_Wishbone\s*#\s*\(([^;]*?)\)\s*{name}\s*\(',
        text, re.DOTALL))
    if len(headers) != 1:
        raise ValueError(f'Selected AXI4-Lite SV {name} is missing or duplicated')
    parameters = _associations(headers[0][1])
    if parameters != (_SINGLE_PARAMETERS if single else _PARAMETERS):
        raise ValueError('Selected AXI4-Lite SV adapter parameters differ')
    tail = text[headers[0].end():]
    ending = re.search(r'(?m)^\s*\);\s*$', tail)
    if ending is None:
        raise ValueError('Selected AXI4-Lite SV adapter port map is unterminated')
    return parameters, _associations(tail[:ending.start()])


def admit_named_axi4lite_sv_adapter(
    path: Path, *, dual: bool = False,
) -> Axi4LiteSvAdapterReceipt:
    """Compare complete selected adapter instances before validation."""
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError('Selected AXI4-Lite SV wrapper is not a regular file')
    raw = source.read_bytes()
    text = raw.decode('utf-8')
    instances = re.findall(
        r'\bAXI4Lite_to_Wishbone\s*#\s*\([^;]*?\)\s*(\w+)\s*\(',
        text, re.DOTALL)
    expected_names = ['u_AXI4Lite_to_Wishbone']
    if dual:
        expected_names.append('u_data_AXI4Lite_to_Wishbone')
    if sorted(instances) != sorted(expected_names):
        raise ValueError('Selected AXI4-Lite SV adapter instance set differs')
    for name in expected_names:
        if len(re.findall(rf'\b{name}\s*\(', text)) != 1:
            raise ValueError('Selected AXI4-Lite SV adapter instance set differs')
    if not dual and re.search(r'\bu_data_AXI4Lite_to_Wishbone\s*\(', text):
        raise ValueError('Selected AXI4-Lite SV Single has a data adapter')
    parameters, ports = _instance(text, expected_names[0], single=not dual)
    expected_core = {
        'ACLK': 'clk_core', 'ARESETN': '~rst_core',
        **{name: name for name in _CHANNELS},
        **{**_WB, 'wb_err_i': 'core_err' if dual else '0'},
    }
    if ports != expected_core:
        raise ValueError('Selected AXI4-Lite SV adapter port edges differ')
    data_parameters: dict[str, str] = {}
    data_ports: dict[str, str] = {}
    if dual:
        data_parameters, data_ports = _instance(text, expected_names[1])
        expected_data = {
            'ACLK': 'clk_core', 'ARESETN': '~rst_core',
            **{name: f'DATA_{name}' for name in _CHANNELS},
            **{name: value.replace('core_', 'data_mem_')
               for name, value in _WB.items() if name != 'wb_err_i'},
            'wb_err_i': 'data_mem_err',
        }
        if data_ports != expected_data:
            raise ValueError('Selected AXI4-Lite SV data adapter port edges differ')
    return Axi4LiteSvAdapterReceipt(
        hashlib.sha256(raw).hexdigest(), tuple(sorted(parameters.items())),
        tuple(sorted(ports.items())),
        tuple(sorted(data_parameters.items())), tuple(sorted(data_ports.items())),
    )


def admit_named_axi4lite_sv_single_adapter(path: Path) -> Axi4LiteSvAdapterReceipt:
    """Preserve the selected Single receipt API."""
    return admit_named_axi4lite_sv_adapter(path)
