"""Exact generated VHDL simple AXI4 adapter port-map receipts."""

from __future__ import annotations

import re
from pathlib import Path

from core.axi_vhdl_scalar_operations import admit_named_vhdl_axi_adapter_scalars
from core.typed_operation_plan import OperationError


_CHANNELS = (
    'AXI_AWID', 'AXI_AWADDR', 'AXI_AWVALID', 'AXI_AWREADY',
    'AXI_WDATA', 'AXI_WSTRB', 'AXI_WVALID', 'AXI_WREADY',
    'AXI_BID', 'AXI_BRESP', 'AXI_BVALID', 'AXI_BREADY',
    'AXI_ARID', 'AXI_ARADDR', 'AXI_ARVALID', 'AXI_ARREADY',
    'AXI_RID', 'AXI_RDATA', 'AXI_RRESP', 'AXI_RVALID', 'AXI_RREADY',
)
_CORE_WB = {
    'WB_CYC': 'core_cyc', 'WB_STB': 'core_stb',
    'WB_WE': 'core_we', 'WB_ADDR': 'core_addr',
    'WB_WDATA': 'core_data_out', 'WB_SEL': 'core_sel',
    'WB_RDATA': 'core_data_in', 'WB_ACK': 'core_ack',
}
_DATA_WB = {
    'WB_CYC': 'data_mem_cyc', 'WB_STB': 'data_mem_stb',
    'WB_WE': 'data_mem_we', 'WB_ADDR': 'data_mem_addr',
    'WB_WDATA': 'data_mem_data_out', 'WB_SEL': 'data_mem_sel',
    'WB_RDATA': 'data_mem_data_in', 'WB_ACK': 'data_mem_ack',
}
_GENERICS = {
    'addr_width': '32', 'data_width': '32', 'id_width': '4',
    'accepted_handshake_opt_in': 'true',
}


def _associations(text: str, *, role: str, surface: str) -> dict[str, str]:
    actual: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(
            r'[ \t]*([A-Za-z_]\w*)[ \t]*=>[ \t]*(.*?)[ \t]*,?[ \t]*', line)
        if match is None:
            raise OperationError(f'named simple AXI4 VHDL {role} {surface} syntax differs')
        name, expression = match.groups()
        key = name.casefold()
        if key in actual:
            raise OperationError(f'named simple AXI4 VHDL duplicate {role} {surface}: {name}')
        actual[key] = re.sub(r'\s+', ' ', expression.strip()).casefold()
    return actual


def _section(wrapper: str, *, role: str, name: str) -> tuple[str, str]:
    markers = list(re.finditer(
        rf'(?im)^[ \t]*{re.escape(name)}[ \t]*:[ \t]*entity[ \t]+'
        r'work\.axi4_to_wishbone_simple[ \t]*$', wrapper))
    if len(markers) != 1:
        raise OperationError(f'named simple AXI4 VHDL {role} adapter instance differs')
    body = wrapper[markers[0].end():]
    before, marker, rest = body.partition('\n  port map (\n')
    port_text, ending, _after = rest.partition('\n  );')
    generic = re.fullmatch(
        r'\s*generic map \(\n(.*?)\n[ \t]*\)[ \t]*', before,
        re.IGNORECASE | re.DOTALL)
    if not marker or not ending or generic is None:
        raise OperationError(f'named simple AXI4 VHDL {role} adapter map boundary differs')
    return generic[1], port_text


def admit_named_simple_axi4_vhdl_adapters(path: Path, *, dual: bool) -> None:
    """Check selected Single or Dual adapter maps after wrapper rendering."""
    if type(dual) is not bool:
        raise OperationError('named simple AXI4 VHDL topology differs')
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise OperationError('named simple AXI4 VHDL wrapper must be a regular file')
    admit_named_vhdl_axi_adapter_scalars(path, family='simple_axi4', dual=dual)
    wrapper = path.read_text()
    roles = [('core', 'u_axi4_to_wishbone_simple', '', _CORE_WB)]
    if dual:
        roles.append(('data', 'u_data_axi4_to_wishbone_simple', 'DATA_', _DATA_WB))
    for role, name, prefix, wb in roles:
        generic_text, port_text = _section(wrapper, role=role, name=name)
        expected_generics = {**_GENERICS,
                             **({'single_aligned_addr_guard': 'true'} if not dual else {})}
        if _associations(generic_text, role=role, surface='generic') != expected_generics:
            raise OperationError(f'named simple AXI4 VHDL {role} generic values differ')
        expected = {
            **{name.casefold(): prefix + name for name in _CHANNELS},
            **{name.casefold(): value for name, value in wb.items()},
            'clk': 'clk_core', 'rst_n': 'not rst_core',
        }
        actual = _associations(port_text, role=role, surface='port')
        if set(actual) != set(expected):
            raise OperationError(f'named simple AXI4 VHDL {role} port set differs')
        for port, expression in expected.items():
            if actual[port] != expression.casefold():
                raise OperationError(
                    f'named simple AXI4 VHDL {role} binding differs: {port}')
