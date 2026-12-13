"""Finite public VHDL Dual backing admission without an HDL launch."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

import main
from core import hdl_process
import test_p4c_neorv32_selected_response_pair as selected


def test_selected_dual_roles_and_fail_closed_selection(tmp_path: Path, monkeypatch, capsys):
    source_pins = selected.preflight()
    assert source_pins["connections"] == 13
    selected_wrapper = selected.WRAPPER
    hdl_process._require_vhdl_dual_separate_backing(selected_wrapper)
    core_image = tmp_path / "instruction.hex"
    data_image = tmp_path / "data.hex"
    core_image.write_text("00001123\n")
    data_image.write_text("AABB0005\n")

    for replacement, reason in (
        ("core_addr      : out std_logic_vector(63 downto 0)", "out core_addr[31:0]"),
        ("data_mem_ack       : out std_logic", "in data_mem_ack"),
        ("data_mem_sel       : out std_logic_vector(7 downto 0)", "out data_mem_sel[3:0]"),
    ):
        original = {
            "core_addr      : out std_logic_vector(63 downto 0)":
                "core_addr      : out std_logic_vector(31 downto 0)",
            "data_mem_ack       : out std_logic": "data_mem_ack       : in  std_logic",
            "data_mem_sel       : out std_logic_vector(7 downto 0)":
                "data_mem_sel       : out std_logic_vector(3 downto 0)",
        }[replacement]
        text = selected_wrapper.read_text()
        assert text.count(original) == 1
        mutated = tmp_path / "mutated.vhd"
        mutated.write_text(text.replace(original, replacement, 1))
        build = tmp_path / "must_not_build"
        with pytest.raises(ValueError, match=reason.replace("[", r"\[").replace("]", r"\]")):
            hdl_process.validate_wrapper_simulation(
                "neorv32", [], [], wrapper_path=mutated, build_dir=build,
                second_memory=True, is_vhdl=True, memory_file=core_image,
                data_memory_file=data_image, validation_backing="dual_separate")
        assert not build.exists()

    for wrapper, second, data, backing, message in (
        (selected_wrapper, True, None, "dual_separate", "explicit data_memory_file"),
        (selected_wrapper, True, tmp_path / "absent.hex", "dual_separate", "existing data image"),
        (selected_wrapper, False, data_image, "dual_separate", "disagrees with selected bus roles"),
        (selected_wrapper, False, None, "single_shared", "VHDL single_shared"),
        (selected_wrapper, True, data_image, "dual_shared", "real arbiter"),
    ):
        build = tmp_path / "must_not_build"
        with pytest.raises(ValueError, match=message):
            hdl_process.validate_wrapper_simulation(
                "neorv32", [], [], wrapper_path=wrapper, build_dir=build,
                second_memory=second, is_vhdl=True, memory_file=core_image,
                data_memory_file=data, validation_backing=backing)
        assert not build.exists()

    forwarded = {}
    monkeypatch.setattr(main, "validate_wrapper_simulation",
                        lambda **kwargs: forwarded.update(kwargs) or {"status": "pass"})
    monkeypatch.setattr(sys, "argv", ["main.py", "--validate", "-p", "neorv32",
                                     "--wrapper-path", str(selected_wrapper),
                                     "--second-memory", "--memory-file", str(core_image),
                                     "--data-memory-file", str(data_image),
                                     "--validation-backing", "dual_separate"])
    with pytest.raises(SystemExit) as exit_status:
        main.main()
    assert exit_status.value.code == 0
    assert forwarded["validation_backing"] == "dual_separate"
    assert forwarded["is_vhdl"] is True
    assert json.loads(capsys.readouterr().out)["status"] == "pass"


def test_dual_image_render_is_distinct_before_compilation(tmp_path: Path):
    selected.preflight()
    core_image = tmp_path / "instruction.hex"
    data_image = tmp_path / "data.hex"
    core_image.write_text("00001123\n")
    data_image.write_text("AABB0005\n")
    build = tmp_path / "build"
    with mock.patch.object(hdl_process, "_run_capture",
                           return_value=subprocess.CompletedProcess([], 1, "", "deliberate stop")) as run:
        outcome = hdl_process.validate_wrapper_simulation(
            "neorv32", [], [], wrapper_path=selected.WRAPPER, build_dir=build,
            second_memory=True, is_vhdl=True, memory_file=core_image,
            data_memory_file=data_image, validation_backing="dual_separate")
    assert run.call_count == 1
    assert outcome["status"] == "compile_error"
    rendered = (build / "verification_top.vhd").read_text()
    assert rendered.count("MainMemory : entity work.Memory") == 1
    assert rendered.count("SecondMemory : entity work.Memory") == 1
    assert rendered.count(f'MEMORY_FILE => "{core_image.resolve()}"') == 1
    assert rendered.count(f'MEMORY_FILE => "{data_image.resolve()}"') == 1
    assert core_image.read_bytes() != data_image.read_bytes()
    assert hashlib.sha256(core_image.read_bytes()).hexdigest() != hashlib.sha256(data_image.read_bytes()).hexdigest()
