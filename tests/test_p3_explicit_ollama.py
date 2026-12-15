"""Ordinary generation has no implicit model or remote service selection."""

import os
import sys
import json
from unittest import mock

import pytest

import core
import main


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
