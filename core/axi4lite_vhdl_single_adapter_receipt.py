"""Exact generated VHDL AXI4-Lite adapter port-map receipts."""

from __future__ import annotations

import re
from pathlib import Path

from core.typed_operation_plan import OperationError
from core.axi_vhdl_scalar_operations import admit_named_vhdl_axi_adapter_scalars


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
    generic = re.fullmatch(
        r'\s*generic map \(\n(.*?)\n[ \t]*\)[ \t]*', before,
        re.IGNORECASE | re.DOTALL)
    if generic is None or _dual_associations(
            generic[1], role='Single', kind='generic') != _SINGLE_GENERICS:
        raise OperationError('named AXI4-Lite VHDL Single generic values differ')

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


_DUAL_GENERICS = {
    'addr_width': '32', 'data_width': '32',
    'decoupled_write_opt_in': 'true',
}
_SINGLE_GENERICS = {**_DUAL_GENERICS, 'single_aligned_addr_guard': 'true'}
_DATA_WB_PORTS = {
    'wb_adr_o': 'data_mem_addr', 'wb_dat_o': 'data_mem_data_out',
    'wb_we_o': 'data_mem_we', 'wb_stb_o': 'data_mem_stb',
    'wb_cyc_o': 'data_mem_cyc', 'wb_sel_o': 'data_mem_sel',
    'wb_dat_i': 'data_mem_data_in', 'wb_ack_i': 'data_mem_ack',
    'wb_err_i': 'data_mem_err',
}


def _dual_associations(text: str, *, role: str, kind: str) -> dict[str, str]:
    """Parse the selected template's one-association-per-line VHDL map."""
    actual: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(
            r'[ \t]*([A-Za-z_]\w*)[ \t]*=>[ \t]*(.*?)[ \t]*,?[ \t]*', line)
        if match is None:
            raise OperationError(f'named AXI4-Lite VHDL Dual {role} {kind} syntax differs')
        name, expression = match.groups()
        key = name.casefold()
        if key in actual:
            raise OperationError(f'named AXI4-Lite VHDL Dual duplicate {role} {kind}: {name}')
        actual[key] = re.sub(r'\s+', ' ', expression.strip()).casefold()
    return actual


def _dual_section(wrapper: str, *, role: str, instance: str) -> tuple[str, str]:
    markers = list(re.finditer(
        rf'(?im)^[ \t]*{re.escape(instance)}[ \t]*:[ \t]*entity[ \t]+'
        r'work\.AXI4Lite_to_Wishbone[ \t]*$', wrapper))
    if len(markers) != 1:
        raise OperationError(f'named AXI4-Lite VHDL Dual {role} adapter instance differs')
    body = wrapper[markers[0].end():]
    before, marker, rest = body.partition('\n  port map (\n')
    port_text, ending, _after = rest.partition('\n  );')
    generic = re.fullmatch(
        r'\s*generic map \(\n(.*?)\n[ \t]*\)[ \t]*', before,
        re.IGNORECASE | re.DOTALL)
    if not marker or not ending or generic is None:
        raise OperationError(f'named AXI4-Lite VHDL Dual {role} adapter map boundary differs')
    return generic[1], port_text


def admit_named_axi4lite_vhdl_dual_adapters(path: Path) -> None:
    """Check both selected adapter maps, generics and data scalar drivers."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise OperationError('named AXI4-Lite VHDL Dual wrapper must be a regular file')
    # This verifies both instance roles and the intermediate DATA_ACLK and
    # DATA_ARESETN drivers before checking every remaining association.
    admit_named_vhdl_axi_adapter_scalars(path, family='axi4lite', dual=True)
    wrapper = path.read_text()
    for role, instance, prefix, wishbone, scalars in (
        ('core', 'u_AXI4Lite_to_Wishbone', '',
         {**_WB_PORTS, 'wb_err_i': 'core_err'},
         {'aclk': 'clk_core', 'aresetn': 'not rst_core'}),
        ('data', 'u_data_AXI4Lite_to_Wishbone', 'DATA_',
         _DATA_WB_PORTS,
         {'aclk': 'DATA_ACLK', 'aresetn': 'DATA_ARESETN'}),
    ):
        generic_text, port_text = _dual_section(wrapper, role=role, instance=instance)
        generics = _dual_associations(generic_text, role=role, kind='generic')
        if generics != _DUAL_GENERICS:
            raise OperationError(f'named AXI4-Lite VHDL Dual {role} generic values differ')
        expected = {
            **{name.casefold(): prefix + name for name in _AXI_PORTS},
            **{name.casefold(): value for name, value in wishbone.items()},
            **scalars,
        }
        actual = _dual_associations(port_text, role=role, kind='port')
        if set(actual) != set(expected):
            raise OperationError(f'named AXI4-Lite VHDL Dual {role} port set differs')
        for name, expression in expected.items():
            if actual[name] != expression.casefold():
                raise OperationError(
                    f'named AXI4-Lite VHDL Dual {role} binding differs: {name}')
