"""Selected simple AXI4 forward-port contracts for SV and VHDL."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from test_p4a_simple_sv_public_accepted import (
    CHANNELS as SV_CHANNELS, render as render_sv_single,
    source_core as source_sv_single,
)
from test_p4a_simple_sv_dual_public_accepted import (
    render as render_sv_dual, source_core as source_sv_dual,
)
from test_p4a_simple_vhdl_public_accepted import (
    CHANNELS as VHDL_CHANNELS, _core as core_source, _render as render_core,
)
from test_p4a_simple_vhdl_dual_public_accepted import (
    _core as dual_source, _render as render_vhdl_dual,
)

BASELINE_SHA = {
    ('single', None): '85708ed65b2ea1e1b39942125d7d08f5501512f49b7bb3990ad0ce9790405d48',
    # The selected Single wrapper now enables the source-pinned alignment guard.
    ('single', True): '8637de6afdf17bbfc21f9e138caba6a4fa1a7ae52e5a578ad7312aff81fe2dcf',
    ('dual', None): '4e2e57fd58693b146126ddb5897f4bb33834fb0297f6988b2cac759be86fc8b7',
    ('dual', True): 'a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd',
}
RENDER = {'single': render_sv_single, 'dual': render_sv_dual}
SOURCE = {'single': source_sv_single, 'dual': source_sv_dual}


def _mapping(role: str) -> dict[str, str]:
    prefixes = ('AXI_', 'DATA_AXI_') if role == 'dual' else ('AXI_',)
    return {prefix + name: prefix + name
            for prefix in prefixes for name in SV_CHANNELS}


@pytest.mark.parametrize('role', ('single', 'dual'))
@pytest.mark.parametrize('selection', (None, True))
def test_existing_generated_bytes_are_unchanged(tmp_path: Path, role, selection):
    _, wrapper = RENDER[role](tmp_path / role / str(selection), selection)
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == BASELINE_SHA[role, selection]


@pytest.mark.parametrize('role,prefix,change,reason', (
    ('single', 'AXI_', 'direction', 'one output port'),
    ('single', 'AXI_', 'width', 'width 4'),
    ('dual', 'DATA_AXI_', 'missing', 'one output port'),
    ('dual', 'DATA_AXI_', 'alias_mapping', 'ambiguous mapping'),
))
def test_forward_port_mutations_fail_before_candidate(
        tmp_path: Path, role: str, prefix: str, change: str, reason: str):
    source = SOURCE[role]()
    mapping = _mapping(role)
    signal = prefix + 'AWID'
    declaration = f'output logic [3:0] {signal}'
    assert source.count(declaration) == 1
    if change == 'direction':
        source = source.replace(declaration, f'input logic [3:0] {signal}', 1)
    elif change == 'width':
        source = source.replace(declaration, f'output logic [2:0] {signal}', 1)
    elif change == 'missing':
        source = source.replace(declaration + ',', '', 1)
    elif change == 'alias_mapping':
        mapping['extra_alias'] = signal
    root = tmp_path / role / prefix / change
    with pytest.raises(ValueError, match=rf'(?:{reason}|selected-top admission failed|requires exactly [0-9]+ mapped adapter ports)'):
        RENDER[role](root, True, core_override=source, mapping_override=mapping)
    assert not (root / 'output' / 'fixture.sv').exists()


@pytest.mark.parametrize('role,prefix,name', (
    ('single', 'AXI_', 'AWLEN'),
    ('dual', 'DATA_AXI_', 'WLAST'),
))
def test_unrepresentable_axi_source_port_fails_closed(
        tmp_path: Path, role: str, prefix: str, name: str):
    source = SOURCE[role]()
    source = source.replace('output logic [31:0] AXI_AWADDR,',
                            f'output logic {prefix}{name}, '
                            'output logic [31:0] AXI_AWADDR,', 1)
    root = tmp_path / role / prefix / name
    with pytest.raises(ValueError, match=r'(?:unsupported by the adapter|selected-top admission failed)'):
        RENDER[role](root, True, core_override=source)
    assert not (root / 'output' / 'fixture.sv').exists()


@pytest.mark.parametrize('role,extra', (('dual', 'Data_AXI_WLAST'),))
def test_mixed_case_unrepresentable_prefix_fails_closed(
        tmp_path: Path, role: str, extra: str):
    source = SOURCE[role]().replace(
        'output logic [31:0] AXI_AWADDR,',
        f'output logic {extra}, output logic [31:0] AXI_AWADDR,', 1)
    root = tmp_path / role / extra
    with pytest.raises(ValueError, match='(?:unsupported by the adapter|selected-top admission failed)'):
        RENDER[role](root, True, core_override=source)
    assert not (root / 'output' / 'fixture.sv').exists()


# Selected Single now carries the source-pinned address alignment guard.
SINGLE_SELECTED_SHA = "880cf38d090df06417b33be357a219e21dbac589a96ae2b8dd98afc054c2eb60"
DUAL_SELECTED_SHA = "1d4a4c869ef11613e1429c4e1bb7998a611ff95c52cb9617b47b5c08967afe4a"


def _extra_port(source: str, name: str, type_text: str, *, dual: bool) -> str:
    final_name = "DATA_AXI_RREADY" if dual else "AXI_RREADY"
    marker = f"{final_name} : out std_logic\n"
    assert source.count(marker) == 1
    return source.replace(marker, f"{final_name} : out std_logic;\n"
                          f"    {name} : out {type_text}\n", 1)


@pytest.mark.parametrize("dual", [False, True])
def test_selected_legacy_bytes_and_existing_profiles(tmp_path: Path, dual: bool) -> None:
    render = render_vhdl_dual if dual else render_core
    omitted, _ = render(tmp_path / "omitted", None)
    false, _ = render(tmp_path / "false", False)
    selected, _ = render(tmp_path / "selected", True)
    assert omitted.read_bytes() == false.read_bytes()
    assert hashlib.sha256(selected.read_bytes()).hexdigest() == (
        DUAL_SELECTED_SHA if dual else SINGLE_SELECTED_SHA)
    assert selected.read_text().count("ACCEPTED_HANDSHAKE_OPT_IN => true") == (2 if dual else 1)
    if not dual:
        assert selected.read_text().count("SINGLE_ALIGNED_ADDR_GUARD => true") == 1


@pytest.mark.parametrize("dual,name,type_text", [
    (False, "AXI_AWLEN", "std_logic_vector(7 downto 0)"),
    (False, "DATA_AXI_AWVALID", "std_logic"),
    (True, "DATA_AXI_RLAST", "std_logic"),
])
def test_selected_rejects_unimplemented_axi_port(
        tmp_path: Path, dual: bool, name: str, type_text: str) -> None:
    render = render_vhdl_dual if dual else render_core
    source = dual_source() if dual else core_source()
    changed = _extra_port(source, name, type_text, dual=dual)
    with pytest.raises(ValueError, match=rf"(?:unsupported port {name}|selected-top admission failed)"):
        render(tmp_path / name, True, core_text=changed)


@pytest.mark.parametrize("dual,prefix", [(False, ""), (True, "DATA_")])
def test_selected_requires_role_output_width_and_direction(
        tmp_path: Path, dual: bool, prefix: str) -> None:
    render = render_vhdl_dual if dual else render_core
    source = dual_source() if dual else core_source()
    name = prefix + "AXI_AWID"
    before = f"{name} : out std_logic_vector(3 downto 0)"
    expression = rf"(?<!\w){re.escape(before)}(?=;|\n)"
    assert len(re.findall(expression, source)) == 1
    with pytest.raises(ValueError, match=rf"(?:{name} width 4|selected-top admission failed)"):
        render(tmp_path / "width", True, core_text=re.sub(
            expression, f"{name} : out std_logic_vector(2 downto 0)", source, count=1))
    with pytest.raises(ValueError, match=rf"(?:one output port {name}|selected-top admission failed)"):
        render(tmp_path / "direction", True, core_text=re.sub(
            expression, f"{name} : in std_logic_vector(3 downto 0)", source, count=1))


def test_single_rejects_missing_or_aliased_forward_port(tmp_path: Path) -> None:
    source = core_source()
    with pytest.raises(ValueError, match="(?:one output port AXI_WVALID|selected-top admission failed)"):
        render_core(tmp_path / "missing", True, core_text=source.replace(
            "AXI_WVALID : out std_logic;", "", 1))
    mapping = {f"AXI_{name}": f"AXI_{name}" for name in VHDL_CHANNELS}
    mapping["AXI_AWVALID"] = "AXI_WVALID"
    with pytest.raises(ValueError, match="AXI_AWVALID mapped to itself"):
        render_core(tmp_path / "alias", True, connections=mapping)


@pytest.mark.parametrize("dual", [False, True])
def test_vhdl_casefolded_forward_port_uses_selected_net(tmp_path: Path, dual: bool) -> None:
    render = render_vhdl_dual if dual else render_core
    source = dual_source() if dual else core_source()
    changed = re.sub(r"\bAXI_AWVALID\b", "axi_awvalid", source)
    assert changed != source
    selected, _ = render(tmp_path / "casefolded", True, core_text=changed)
    assert re.search(r"\baxi_awvalid\s*=>\s*AXI_AWVALID\b", selected.read_text())
