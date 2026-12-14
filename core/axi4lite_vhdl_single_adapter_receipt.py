"""Exact generated VHDL AXI4-Lite Single adapter port-map receipt."""

from __future__ import annotations

import re
from pathlib import Path

from core.typed_operation_plan import OperationError


_AXI_PORTS = (
    'AWADDR', 'AWPROT', 'AWVALID', 'AWREADY',
    'WDATA', 'WSTRB', 'WVALID', 'WREADY',
    'BRESP', 'BVALID', 'BREADY',
    'ARADDR', 'ARPROT', 'ARVALID', 'ARREADY',
    'RDATA', 'RRESP', 'RVALID', 'RREADY',
)
_WB_PORTS = {
    'wb_adr_o': 'core_addr', 'wb_dat_o': 'core_data_out',
    'wb_we_o': 'core_we', 'wb_stb_o': 'core_stb',
    'wb_cyc_o': 'core_cyc', 'wb_sel_o': 'core_sel',
    'wb_dat_i': 'core_data_in', 'wb_ack_i': 'core_ack',
    'wb_err_i': "'0'",
}
_EXPECTED = {
    **{name.casefold(): name for name in _AXI_PORTS},
    **{name.casefold(): value for name, value in _WB_PORTS.items()},
    'aclk': 'clk_core', 'aresetn': 'not rst_core',
}


def admit_named_axi4lite_vhdl_single_adapter(path: Path) -> None:
    """Compare every emitted selected adapter association with its fixed net."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise OperationError('named AXI4-Lite VHDL Single wrapper must be a regular file')
    wrapper = path.read_text()
    if re.search(r'(?im)^[ \t]*u_data_(?:AXI4Lite|axi4)_\w*[ \t]*:', wrapper):
        raise OperationError('named AXI4-Lite VHDL Single has unexpected data adapter')
    markers = list(re.finditer(
        r'(?im)^[ \t]*u_AXI4Lite_to_Wishbone[ \t]*:[ \t]*entity[ \t]+'
        r'work\.AXI4Lite_to_Wishbone[ \t]*$', wrapper))
    if len(markers) != 1:
        raise OperationError('named AXI4-Lite VHDL Single adapter instance differs')
    body = wrapper[markers[0].end():]
    before, marker, rest = body.partition('\n  port map (\n')
    map_text, ending, _after = rest.partition('\n  );')
    if not marker or not ending or 'generic map' not in before.casefold():
        raise OperationError('named AXI4-Lite VHDL Single adapter map boundary differs')

    actual: dict[str, str] = {}
    for line in map_text.splitlines():
        if not line.strip():
            continue
        association = re.fullmatch(
            r'[ \t]*([A-Za-z_]\w*)[ \t]*=>[ \t]*(.*?)[ \t]*,?[ \t]*', line)
        if association is None:
            raise OperationError('named AXI4-Lite VHDL Single adapter association differs')
        name, expression = association.groups()
        key = name.casefold()
        if key in actual:
            raise OperationError(f'named AXI4-Lite VHDL Single duplicate adapter port: {name}')
        actual[key] = re.sub(r'\s+', ' ', expression.strip()).casefold()
    if set(actual) != set(_EXPECTED):
        raise OperationError('named AXI4-Lite VHDL Single adapter port set differs')
    for name, expected in _EXPECTED.items():
        if actual[name] != expected.casefold():
            raise OperationError(
                f'named AXI4-Lite VHDL Single adapter binding differs: {name}')
