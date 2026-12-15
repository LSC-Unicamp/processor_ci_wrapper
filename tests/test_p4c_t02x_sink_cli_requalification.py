"""Keep the public VHDL validation command's omitted-contract behavior."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core import hdl_process


ROOT = Path(__file__).resolve().parents[1]


def test_omitted_contract_keeps_original_memory_argv(tmp_path, monkeypatch):
    wrapper = tmp_path / "T02x.vhd"
    wrapper.write_text("-- pure argv control\n")
    image = tmp_path / "memory.hex"
    image.write_text("00000000\n")
    calls = []

    def capture(argv, cwd, env=None, timeout=None):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "Expected output reached\n", "")

    monkeypatch.setattr(hdl_process, "_run_capture", capture)
    result = hdl_process.validate_wrapper_simulation(
        "T02x", [], [], wrapper_path=wrapper, second_memory=True, is_vhdl=True,
        build_dir=tmp_path / "build", memory_file=image, data_memory_file=image,
        vhdl_standard="08",
    )
    assert result["status"] == "pass"
    assert "bundled_sink_receipt" not in result
    assert len(calls) == 3
    assert calls[0] == [
        "ghdl", "-i", "--std=08", "--work=work",
        f"--workdir={tmp_path / 'build'}", f"-P{tmp_path / 'build'}",
        str(wrapper), str(ROOT / "internal/memory.vhd"),
        str(tmp_path / "build/verification_top.vhd"),
        str(tmp_path / "build/verification_tb.vhd"),
    ]
