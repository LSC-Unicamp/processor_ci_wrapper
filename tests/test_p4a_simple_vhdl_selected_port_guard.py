"""Pure public generated simple VHDL AXI4 selected-port boundary."""

import hashlib
import re
from pathlib import Path

import pytest

from test_p4a_simple_vhdl_public_accepted import (
    CHANNELS, _core as core_source, _render as render_core,
)
from test_p4a_simple_vhdl_dual_public_accepted import (
    _core as dual_source, _render as render_dual,
)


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
    render = render_dual if dual else render_core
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
    (False, "AXI_WLAST", "std_logic"),
    (False, "AXI_BUSER", "std_logic_vector(1 downto 0)"),
    (False, "DATA_AXI_AWVALID", "std_logic"),
    (True, "DATA_AXI_ARBURST", "std_logic_vector(1 downto 0)"),
    (True, "DATA_AXI_RLAST", "std_logic"),
    (True, "AXI_RERROR", "std_logic"),
])
def test_selected_rejects_unimplemented_axi_port(
        tmp_path: Path, dual: bool, name: str, type_text: str) -> None:
    render = render_dual if dual else render_core
    source = dual_source() if dual else core_source()
    changed = _extra_port(source, name, type_text, dual=dual)
    with pytest.raises(ValueError, match=rf"(?:unsupported port {name}|selected-top admission failed)"):
        render(tmp_path / name, True, core_text=changed)


@pytest.mark.parametrize("dual,prefix", [(False, ""), (True, ""), (True, "DATA_")])
def test_selected_requires_role_output_width_and_direction(
        tmp_path: Path, dual: bool, prefix: str) -> None:
    render = render_dual if dual else render_core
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
    mapping = {f"AXI_{name}": f"AXI_{name}" for name in CHANNELS}
    mapping["AXI_AWVALID"] = "AXI_WVALID"
    with pytest.raises(ValueError, match="AXI_AWVALID mapped to itself"):
        render_core(tmp_path / "alias", True, connections=mapping)


@pytest.mark.parametrize("dual", [False, True])
def test_vhdl_casefolded_forward_port_uses_selected_net(tmp_path: Path, dual: bool) -> None:
    render = render_dual if dual else render_core
    source = dual_source() if dual else core_source()
    changed = re.sub(r"\bAXI_AWVALID\b", "axi_awvalid", source)
    assert changed != source
    selected, _ = render(tmp_path / "casefolded", True, core_text=changed)
    assert re.search(r"\baxi_awvalid\s*=>\s*AXI_AWVALID\b", selected.read_text())
