"""Fail-closed public SV AXI4-Lite dual-memory true selection."""

import json
import re
from pathlib import Path
from unittest import mock

import pytest

import main
from core.make_wrapper import generate_instance
from test_p4a_axi4lite_generated_sv_dual_smoke import CHANNELS, CORE


ALL_PORTS = CHANNELS + tuple("DATA_" + name for name in CHANNELS)
FEEDBACK = ("AWREADY", "WREADY", "BRESP", "BVALID", "ARREADY",
            "RDATA", "RRESP", "RVALID")


def _render(root: Path, interface: dict, *, core: str = CORE, mapping=None):
    source, config, output = (root / name for name in ("source", "config", "output"))
    source.mkdir(parents=True)
    config.mkdir()
    (source / "core.sv").write_text(core)
    (config / "fixture.json").write_text(json.dumps({
        "files": ["core.sv"], "top_module": "fixture_core",
        "interface": interface,
        "connections": mapping if mapping is not None else {port: port for port in ALL_PORTS},
    }))
    with mock.patch.object(main, "process_verilog", return_value=(
            core, [], [], [str(source / "core.sv")])), \
         mock.patch.object(main, "simulate_to_check"):
        main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                           str(output), False, False)
    return (output / "fixture.sv").read_bytes()


def test_dual_true_has_two_independent_selected_adapters_and_feedback(tmp_path):
    text = _render(tmp_path, {"bus_type": "AXI-Lite", "memory_interface": "Dual",
                              "decoupled_write_opt_in": True}).decode()
    assert text.count(".DECOUPLED_WRITE_OPT_IN (1)") == 2
    assert text.count("u_AXI4Lite_to_Wishbone (") == 1
    assert text.count("u_data_AXI4Lite_to_Wishbone (") == 1
    assert re.search(r"\.ACLK\s*\(clk_core\).*?\.ARESETN\s*\(~rst_core\)", text, re.S)
    data = text.split("u_data_AXI4Lite_to_Wishbone (", 1)[1]
    assert re.search(r"\.ACLK\s*\(clk_core\).*?\.ARESETN\s*\(~rst_core\)", data, re.S)
    instance = text.split("fixture_core Processor (", 1)[1]
    for port in FEEDBACK:
        for name in (port, "DATA_" + port):
            assert re.search(rf"\.{name}\s*\({name}\)", instance), name


def test_dual_false_matches_omitted_bytes(tmp_path):
    base = {"bus_type": "AXI-Lite", "memory_interface": "Dual"}
    omitted = _render(tmp_path / "omitted", base)
    explicit_false = _render(tmp_path / "false", {
        **base, "decoupled_write_opt_in": False,
    })
    assert omitted == explicit_false
    assert b"DECOUPLED_WRITE_OPT_IN" not in omitted
    assert b".ACLK                 (DATA_ACLK)" in omitted


@pytest.mark.parametrize("bad_port,change", [
    ("DATA_AWREADY", "output logic DATA_AWREADY"),
    ("DATA_RDATA", "input logic [30:0] DATA_RDATA"),
    ("BRESP", "input logic [0:0] BRESP"),
])
def test_dual_feedback_declared_direction_and_width(tmp_path, bad_port, change):
    declaration = {
        "DATA_AWREADY": "input logic DATA_AWREADY",
        "DATA_RDATA": "input logic [31:0] DATA_RDATA",
        "BRESP": "input logic [1:0] BRESP",
    }[bad_port]
    with pytest.raises(ValueError, match="feedback requires"):
        _render(tmp_path, {"bus_type": "AXI-Lite", "memory_interface": "Dual",
                           "decoupled_write_opt_in": True},
                core=CORE.replace(declaration, change, 1))
    assert not (tmp_path / "output" / "fixture.sv").exists()


@pytest.mark.parametrize("change", [
    lambda mapping: mapping.pop("DATA_RVALID"),
    lambda mapping: mapping.__setitem__("DATA_RVALID", "RVALID"),
    lambda mapping: mapping.__setitem__("AWADDR", "DATA_RVALID"),
    lambda mapping: mapping.__setitem__("DATA_AWREADY", "AWREADY"),
])
def test_dual_feedback_mapping_rejects_missing_and_aliases(tmp_path, change):
    mapping = {port: port for port in ALL_PORTS}
    change(mapping)
    with pytest.raises(ValueError, match="feedback requires|ambiguous mapping"):
        _render(tmp_path, {"bus_type": "AXI-Lite", "memory_interface": "Dual",
                           "decoupled_write_opt_in": True}, mapping=mapping)
    assert not (tmp_path / "output" / "fixture.sv").exists()


def test_dual_direct_generator_requires_adapter():
    with pytest.raises(ValueError, match="requires an adapter"):
        generate_instance(CORE, {port: port for port in ALL_PORTS},
                          second_memory=True, use_adapter=False,
                          axi4lite_core_feedback=True)


def test_vhdl_dual_true_remains_rejected_before_source_reads():
    config = {"files": ["core.vhd"],
              "interface": {"bus_type": "AXI-Lite", "memory_interface": "Dual",
                            "decoupled_write_opt_in": True}}
    with pytest.raises(ValueError, match="VHDL AXI-Lite Dual"):
        main._preflight_decoupled_write_opt_in(config, False, True)
