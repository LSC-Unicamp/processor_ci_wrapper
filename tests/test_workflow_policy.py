"""MCP workflow selection, budget, and repair safety policies."""

import json
import os
import sys
import time
from unittest import mock

import pytest

import core
import main
from core.workflow.budget import LIMITS, reserve_operation
from core.workflow.initial import WorkflowInputError
from core.workflow.repair_policy import guard_repair_surface

def test_legacy_model_requires_explicit_host_and_model():
    with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(core, "_ollama_client") as client:
        with pytest.raises(ValueError, match="OLLAMA_HOST"):
            core.send_prompt("prompt", "chosen-model")
        client.assert_not_called()
    with mock.patch.dict(os.environ, {"OLLAMA_HOST": "http://localhost:11434"}), \
            mock.patch.object(core, "_ollama_client") as client:
        with pytest.raises(ValueError, match="explicit model"):
            core.send_prompt("prompt", "")
        client.assert_not_called()
    with mock.patch.dict(os.environ, {"SERVER_URL": "http://legacy:11434"}, clear=True), \
            mock.patch.object(core, "_ollama_client") as client:
        client.return_value.generate.return_value = {"response": "ok"}
        assert core.send_prompt("prompt", "chosen-model") == (1, "ok")
        client.assert_called_once_with("http://legacy:11434")


def test_existing_main_command_uses_model_only_when_requested():
    with mock.patch.object(sys, "argv", ["main.py", "-p", "chip", "-P", "/source"]), \
            mock.patch.object(main, "build_wrapper", return_value=None) as build:
        main.main()
        assert build.call_args.kwargs["model"] is None
    with mock.patch.object(sys, "argv", ["main.py", "-p", "chip", "-P", "/source",
                                        "-m", "chosen-model"]), \
            mock.patch.object(main, "build_wrapper", return_value=None) as build:
        main.main()
        assert build.call_args.kwargs["model"] == "chosen-model"


@pytest.mark.parametrize("metadata,fragment", [
    ({}, "interface metadata is missing"),
    ({"interface": {"bus_type": "Wishbone", "memory_interface": "Single"}},
     "interface connections are missing"),
])
def test_missing_authored_inputs_stop_before_model_call(tmp_path, metadata, fragment):
    config = tmp_path / "config"
    config.mkdir()
    (config / "chip.json").write_text(json.dumps({"files": ["core.sv"],
                                                    "top_module": "chip", **metadata}))
    (tmp_path / "core.sv").write_text("module chip(input clk); endmodule\n")
    with mock.patch.object(main, "process_verilog", return_value=(
            "module chip(input clk); endmodule", [], [], [])), \
            mock.patch.object(main, "detect_hdl_type", return_value="verilog"), \
            mock.patch.object(main, "extract_interface_and_memory_ports") as extract, \
            mock.patch.object(main, "connect_interfaces") as connect:
        with pytest.raises(ValueError, match=fragment):
            main._build_wrapper(str(config), "chip", 10, None, str(tmp_path),
                                str(tmp_path / "out"), False, False)
        extract.assert_not_called()
        connect.assert_not_called()


def test_connection_repair_preserves_existing_directives():
    original = "`include \"defs.vh\"\nmodule top; .wbm_ack_i (1'b0)\nendmodule\n"
    changed = original.replace(".wbm_ack_i (1'b0)", ".wbm_ack_i (core_ack)")
    guard_repair_surface(original, changed)


def test_template_comment_repair_preserves_render_controls():
    original = "{% if second_memory %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n"
    guard_repair_surface(original, "// review\n" + original)


@pytest.mark.parametrize("original,changed", (
    ("assert (ready);\n", "// assert (ready);\n"),
    ("module top; endmodule\n", "module top; initial $assertoff; endmodule\n"),
    ("module top; endmodule\n", "`define DISABLE_ASSERTIONS\nmodule top; endmodule\n"),
    ("`define CHECKS 1\nmodule top; endmodule\n",
     "`define CHECKS 0\nmodule top; endmodule\n"),
    ("assert ready report \"bad\";\n", "null;\n"),
    ("initial if (bad) $fatal(1);\n", "initial if (bad) $display(\"bad\");\n"),
    ("module top; endmodule\n", "module top; /* verilator lint_off WIDTH */ endmodule\n"),
    ("module top; /* verilator lint_on WIDTH */ endmodule\n", "module top; endmodule\n"),
    ("`timescale 1ns/1ps\nmodule top; endmodule\n",
     "`timescale 1ps/1ps\nmodule top; endmodule\n"),
    ("module top; endmodule\n", "module top; /* verilator public_flat */ endmodule\n"),
    ("`pragma protect begin\nmodule top; endmodule\n",
     "`pragma protect end\nmodule top; endmodule\n"),
    ("{% if second_memory %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n",
     "{% if false %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n"),
    ("{% if second_memory %}\n`define ENABLE_SECOND_MEMORY\n{% endif %}\n",
     "`define ENABLE_SECOND_MEMORY\n{% if second_memory %}\n{% endif %}\n"),
    ("`define ENABLE_SECOND_MEMORY\nmodule top; endmodule\n",
     "/*\n`define ENABLE_SECOND_MEMORY\n*/\nmodule top; endmodule\n"),
))
def test_assertion_or_compiler_control_edits_reject(original, changed):
    with pytest.raises(WorkflowInputError, match="assertion-bearing|compiler and template|tool pragmas|block-comment"):
        guard_repair_surface(original, changed)


def test_budget_reservation_is_persistent_and_fails_closed(tmp_path):
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    reserve_operation(state, "inspect-project")
    reserve_operation(state, "propose-patch")
    record = json.loads((state / "workflow-budget.json").read_text())
    assert record["counts"] == {"read": 1, "proposal": 1,
                                "compile": 0, "simulation": 0}
    assert os.stat(state / "workflow-budget.json").st_mode & 0o077 == 0
    record["counts"]["proposal"] = LIMITS["proposal"]
    (state / "workflow-budget.json").write_text(json.dumps(record))
    with pytest.raises(WorkflowInputError, match="proposal budget exhausted"):
        reserve_operation(state, "propose-patch")
    record["started_at"] = int(time.time()) - 3601
    (state / "workflow-budget.json").write_text(json.dumps(record))
    with pytest.raises(WorkflowInputError, match="elapsed-time budget exhausted"):
        reserve_operation(state, "inspect-project")


def test_nested_repair_reserves_compiler_and_oracle_capacity(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    monkeypatch.setattr("core.workflow.budget.MIN_AVAILABLE_MEMORY", 0)
    monkeypatch.setattr("core.workflow.budget.MIN_SCRATCH_FREE", 0)
    reserve_operation(state, "validate-patch")
    record = json.loads((state / "workflow-budget.json").read_text())
    assert record["counts"]["compile"] == record["counts"]["simulation"] == 1
    reserve_operation(state, "validate-state-machine-patch")
    record = json.loads((state / "workflow-budget.json").read_text())
    assert record["counts"]["compile"] == record["counts"]["simulation"] == 9
    with pytest.raises(WorkflowInputError, match="compile budget exhausted"):
        reserve_operation(state, "validate-state-machine-patch")
