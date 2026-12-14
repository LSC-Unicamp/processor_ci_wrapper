"""Exact generated-edge receipt for the selected AHB Single adapter profile."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


_BUS = ('HADDR', 'HTRANS', 'HWRITE', 'HSIZE', 'HBURST', 'HPROT',
        'HMASTLOCK', 'HWDATA', 'HRDATA', 'HREADY', 'HRESP')
_WB = {
    'wb_cyc': 'core_cyc', 'wb_stb': 'core_stb', 'wb_we': 'core_we',
    'wb_wstrb': 'core_sel', 'wb_adr': 'core_addr',
    'wb_dat_w': 'core_data_out', 'wb_dat_r': 'core_data_in',
    'wb_ack': 'core_ack',
}


@dataclass(frozen=True)
class AhbRenderedBindingReceipt:
    wrapper_sha256: str
    hdl: str
    processor_edges: tuple[tuple[str, str], ...]
    adapter_edges: tuple[tuple[str, str], ...]


def _block(text: str, marker: str) -> str:
    matches = list(re.finditer(marker, text, re.IGNORECASE))
    if len(matches) != 1:
        raise ValueError('Selected AHB rendered instance is missing or duplicated')
    tail = text[matches[0].end():]
    end = re.search(r'(?m)^\s*\);\s*$', tail)
    if end is None:
        raise ValueError('Selected AHB rendered instance has no terminator')
    return tail[:end.start()]


def _associations(block: str, *, is_vhdl: bool, expected: set[str]) -> dict[str, str]:
    actual: dict[str, str] = {}
    pattern = (r'\s*([A-Za-z_]\w*)\s*=>\s*([^,;\n]+)\s*,?\s*'
               if is_vhdl else
               r'\s*\.([A-Za-z_]\w*)\s*\(([^()\n]*)\)\s*,?\s*')
    for line in block.splitlines():
        line = line.split('--' if is_vhdl else '//', 1)[0].strip()
        if not line:
            continue
        match = re.fullmatch(pattern, line, re.IGNORECASE)
        if match is None:
            raise ValueError('Selected AHB rendered association is malformed')
        name, expression = match.groups()
        if name in actual:
            raise ValueError(f'Selected AHB rendered duplicate association {name}')
        actual[name] = expression.strip()
    if set(actual) != expected:
        raise ValueError('Selected AHB rendered association set differs')
    return actual


def admit_rendered_ahb_single(path: Path, *, is_vhdl: bool) -> AhbRenderedBindingReceipt:
    """Check both generated instances before selected candidate validation."""
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError('Selected AHB rendered wrapper is not a regular file')
    raw = source.read_bytes()
    text = raw.decode('utf-8')
    processor_expected = {'clk_i': 'clk_core',
                          'rst_ni': 'not rst_core' if is_vhdl else '~rst_core'}
    processor_expected.update({name: name for name in _BUS})
    adapter_expected = {
        'HCLK': 'clk_core',
        'HRESETn': 'not rst_core' if is_vhdl else '~rst_core',
        **{name: name for name in _BUS if name != 'HMASTLOCK'},
        'HLOCK': 'HMASTLOCK',
        'HREADYOUT': 'HREADY',
        **_WB,
    }
    parameter_expected = {
        'ADDR_WIDTH': '32', 'DATA_WIDTH': '32',
        'HOLD_SINGLE_REQUEST': 'true' if is_vhdl else "1'b1",
        'REQUIRE_VALID_HTRANS': 'true' if is_vhdl else "1'b1",
        'SINGLE_ONLY_RUNTIME_GUARD': 'true' if is_vhdl else "1'b1",
    }
    if is_vhdl:
        processor = _block(text, r'\bu_processor\s*:\s*(?:entity\s+\w+\.)?\w+\s+port\s+map\s*\(')
        adapter = _block(text, r'\bahb2wb_inst\s*:\s*entity\s+work\.ahb_to_wishbone\s+generic\s+map\s*\(')
        generic, separator, adapter_ports = adapter.partition('port map (')
        if not separator:
            raise ValueError('Selected AHB VHDL adapter port map is missing')
        generic = generic.rsplit(')', 1)[0]
        parameter_actual = _associations(
            generic, is_vhdl=True, expected=set(parameter_expected))
        adapter = adapter_ports
    else:
        processor = _block(text, r'\bProcessor\s*\(')
        adapter = _block(text, r'\bahb2wb_inst\s*\(')
        headers = list(re.finditer(
            r'\bahb_to_wishbone\s*#\s*\((.*?)\)\s*ahb2wb_inst\s*\(',
            text, re.DOTALL))
        if len(headers) != 1:
            raise ValueError('Selected AHB SV adapter parameter header differs')
        parameter_actual = _associations(
            headers[0][1], is_vhdl=False, expected=set(parameter_expected))
    if parameter_actual != parameter_expected:
        raise ValueError('Selected AHB rendered adapter parameters differ')
    processor_actual = _associations(processor, is_vhdl=is_vhdl,
                                     expected=set(processor_expected))
    adapter_actual = _associations(adapter, is_vhdl=is_vhdl,
                                   expected=set(adapter_expected))
    if processor_actual != processor_expected:
        raise ValueError('Selected AHB rendered Processor edges differ')
    if adapter_actual != adapter_expected:
        raise ValueError('Selected AHB rendered adapter edges differ')
    return AhbRenderedBindingReceipt(
        hashlib.sha256(raw).hexdigest(), 'vhdl' if is_vhdl else 'sv',
        tuple(sorted(processor_actual.items())), tuple(sorted(adapter_actual.items())),
    )
