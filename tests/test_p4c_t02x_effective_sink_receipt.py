"""Opt-in identity check for the selected T02x bundled verification sink."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

import main
from core import hdl_process


ROOT = Path(__file__).resolve().parents[1]
SELECTED = ROOT / "tests/fixtures/t02x_selected_readonly.json"
SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x")
PATCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench/overlay/_repos/T02x/patches/T02x.patch")


def _job(tmp_path: Path, monkeypatch, *, internal: Path | None = None):
    wrapper = tmp_path / "T02x.vhd"
    wrapper.write_text("-- selected binding probe\n")
    image = tmp_path / "memory.hex"
    image.write_text("00000000\n")
    calls = []

    def capture(argv, cwd, env=None, timeout=None):
        calls.append(tuple(argv))
        return subprocess.CompletedProcess(argv, 0, "Expected output reached\n", "")

    monkeypatch.setattr(hdl_process, "_run_capture", capture)
    if internal is not None:
        monkeypatch.setattr(hdl_process, "INTERNAL_DIR", str(internal))
    kwargs = dict(cpu_name="T02x", files_list=[], include_flags=[],
                  wrapper_path=wrapper, second_memory=True, is_vhdl=True,
                  build_dir=tmp_path / "build", memory_file=image,
                  data_memory_file=image, vhdl_standard="08",
                  t02x_bundled_sink_contract=True)
    return kwargs, calls


def test_pinned_job_receipt_names_compiled_sink_and_two_bindings(tmp_path, monkeypatch):
    kwargs, calls = _job(tmp_path, monkeypatch)
    result = hdl_process.validate_wrapper_simulation(**kwargs)
    receipt = result["bundled_sink_receipt"]
    assert result["status"] == "pass"
    assert len(calls) == 3
    assert receipt["compile_argv"] == list(calls[0])
    assert receipt["memory_path"] == str(ROOT / "internal/memory.vhd")
    assert receipt["compiled_memory_path"] == str(tmp_path / "build/t02x_bundled_memory.vhd")
    assert receipt["compile_argv"].count(receipt["compiled_memory_path"]) == 1
    assert str(ROOT / "internal/memory.vhd") not in receipt["compile_argv"]
    assert receipt["compile_argv"].count(str(tmp_path / "build/verification_top.vhd")) == 1
    assert receipt["memory_sha256"] == "78665abcab877a986ff0c30c1acdc6ca575971a9e893962495bfd8910fc8003d"
    assert receipt["top_template_sha256"] == "08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc"


def test_substituted_memory_rejected_before_ghdl(tmp_path, monkeypatch):
    internal = tmp_path / "substitute"
    shutil.copytree(ROOT / "internal", internal)
    (internal / "memory.vhd").write_text(
        (internal / "memory.vhd").read_text().replace(
            "ack_o <= cyc_i and stb_i;", "ack_o <= '1';"))
    kwargs, calls = _job(tmp_path, monkeypatch, internal=internal)
    with pytest.raises(ValueError, match="source path substituted"):
        hdl_process.validate_wrapper_simulation(**kwargs)
    assert calls == []


def test_compiled_copy_drift_rejected_after_compile(tmp_path, monkeypatch):
    kwargs, _ = _job(tmp_path, monkeypatch)

    def mutate(argv, cwd, env=None, timeout=None):
        (tmp_path / "build/t02x_bundled_memory.vhd").write_text("entity Memory is end;\n")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(hdl_process, "_run_capture", mutate)
    with pytest.raises(ValueError, match="changed during GHDL"):
        hdl_process.validate_wrapper_simulation(**kwargs)


def test_public_generation_forwards_explicit_job_check(tmp_path):
    selected = copy.deepcopy(json.loads(SELECTED.read_text()))
    selected["patch"] = str(PATCH)
    config = tmp_path / "config"
    config.mkdir()
    (config / "T02x.json").write_text(json.dumps(selected))
    with mock.patch.object(main, "simulate_to_check") as validation:
        main.build_wrapper(
            config=str(config), processor="T02x", context=10, model="unused",
            processor_path=str(SOURCE), output=str(tmp_path / "output"),
            convert=False, format=False, ghdl_omit_verilator_latches=True,
            ghdl_pipelined_wishbone_generic=True,
            t02x_bundled_sink_contract=True,
        )
    validation.assert_called_once()
    assert validation.call_args.kwargs["t02x_bundled_sink_contract"] is True
    assert (tmp_path / "output/T02x.vhd").is_file()


def test_public_generation_records_effective_ghdl_argv(tmp_path, caplog):
    selected = copy.deepcopy(json.loads(SELECTED.read_text()))
    selected["patch"] = str(PATCH)
    config = tmp_path / "config"
    config.mkdir()
    (config / "T02x.json").write_text(json.dumps(selected))
    build = tmp_path / "build"
    calls = []

    def capture(argv, cwd, env=None, timeout=None):
        calls.append(tuple(argv))
        return subprocess.CompletedProcess(argv, 0, "Expected output reached\n", "")

    with mock.patch.object(main, "BUILD_DIR", str(build)), \
            mock.patch.object(hdl_process, "BUILD_DIR", str(build)), \
            mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
            caplog.at_level("INFO"):
        main.build_wrapper(
            config=str(config), processor="T02x", context=10, model="unused",
            processor_path=str(SOURCE), output=str(tmp_path / "output"),
            convert=False, format=False, ghdl_omit_verilator_latches=True,
            ghdl_pipelined_wishbone_generic=True,
            t02x_bundled_sink_contract=True,
        )
    assert len(calls) == 3
    receipt_lines = [record.message for record in caplog.records
                     if record.message.startswith("T02x bundled sink job receipt: ")]
    assert len(receipt_lines) == 1
    receipt = json.loads(receipt_lines[0].split(": ", 1)[1])
    assert receipt["compile_argv"] == list(calls[0])
    assert receipt["compiled_memory_path"] in calls[0]
    assert receipt["memory_path"] not in calls[0]


def test_public_generation_preserves_known_good_on_sink_failure(tmp_path):
    selected = copy.deepcopy(json.loads(SELECTED.read_text()))
    selected["patch"] = str(PATCH)
    config = tmp_path / "config"
    config.mkdir()
    (config / "T02x.json").write_text(json.dumps(selected))
    output = tmp_path / "output"
    output.mkdir()
    known_good = output / "T02x.vhd"
    known_good.write_bytes(b"known good\n")
    with mock.patch.object(main, "simulate_to_check", side_effect=ValueError("sink substituted")):
        with pytest.raises(ValueError, match="sink substituted"):
            main.build_wrapper(
                config=str(config), processor="T02x", context=10, model="unused",
                processor_path=str(SOURCE), output=str(output), convert=False,
                format=False, ghdl_omit_verilator_latches=True,
                ghdl_pipelined_wishbone_generic=True,
                t02x_bundled_sink_contract=True,
            )
    assert known_good.read_bytes() == b"known good\n"


def test_unselected_public_generation_rejects_job_check_before_staging(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    selected = json.loads(SELECTED.read_text())
    selected["interface"]["t02x_readonly_instruction_opt_in"] = False
    (config / "T02x.json").write_text(json.dumps(selected))
    with pytest.raises(ValueError, match="requires selected read-only"):
        main.build_wrapper(
            config=str(config), processor="T02x", context=10, model="unused",
            processor_path=str(SOURCE), output=str(tmp_path / "output"),
            convert=False, format=False, t02x_bundled_sink_contract=True,
        )
    assert not (tmp_path / "output").exists()


def test_public_validate_command_forwards_explicit_job_check(tmp_path, monkeypatch, capsys):
    wrapper = tmp_path / "T02x.vhd"
    wrapper.write_text("-- selected validation input\n")
    captured = {}

    def validate(**kwargs):
        captured.update(kwargs)
        return {"status": "pass", "bundled_sink_receipt": {"scope": "test"}}

    monkeypatch.setattr(main, "validate_wrapper_simulation", validate)
    monkeypatch.setattr(sys, "argv", ["main.py", "--validate", "--processor", "T02x",
                                  "--wrapper-path", str(wrapper), "--second-memory",
                                  "--t02x-bundled-sink-contract"])
    with pytest.raises(SystemExit) as done:
        main.main()
    assert done.value.code == 0
    assert captured["t02x_bundled_sink_contract"] is True
    assert captured["second_memory"] is True
    assert json.loads(capsys.readouterr().out)["bundled_sink_receipt"] == {"scope": "test"}


def test_generation_logs_the_scoped_receipt(monkeypatch, caplog):
    captured = {}

    def validate(**kwargs):
        captured.update(kwargs)
        return {"status": "pass", "bundled_sink_receipt": {"scope": "bundled only"}}

    monkeypatch.setattr(hdl_process, "validate_wrapper_simulation", validate)
    with caplog.at_level("INFO"):
        assert hdl_process.simulate_to_check(
            "T02x", [], [], is_vhdl=True, second_memory=True,
            t02x_bundled_sink_contract=True,
        )
    assert captured["t02x_bundled_sink_contract"] is True
    assert 'T02x bundled sink job receipt: {"scope": "bundled only"}' in caplog.text
