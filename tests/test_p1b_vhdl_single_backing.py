"""Finite full-word VHDL Single shared validation-harness backing."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from unittest import mock

import pytest

from core import hdl_process
from core.vhdl_response_oracle import VhdlAckEvent


ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "tests/fixtures/vhdl_response_parity/processorci_top.vhd"
IMAGE = ROOT / "internal/memory.hex"
PINS = {
    WRAPPER: "167a167327618feb215a604933595739a0da1dd1278d4179d8949986897b91ab",
    IMAGE: "5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec",
    ROOT / "internal/memory.vhd": "6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4",
    ROOT / "internal/verification_top.vhd": "08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc",
    ROOT / "internal/verification_tb.vhd": "953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5",
    Path("/usr/bin/ghdl"): "6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d",
}
PLAN = (
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_single_backing_preflight_and_render(tmp_path: Path):
    for path, expected in PINS.items():
        assert sha(path) == expected, path
    hdl_process._require_vhdl_validation_backing_roles(WRAPPER, False)
    top = hdl_process._render_vhdl_verification_top(False)
    assert top.count("MainMemory : entity work.Memory") == 1
    assert "SecondMemory : entity work.Memory" not in top
    assert top.count("MEMORY_FILE => \"/eda/processor_ci_connector/internal/memory.hex\"") == 1
    for replacement in (
        ("core_addr     : out std_logic_vector(31 downto 0)",
         "core_addr     : out std_logic_vector(63 downto 0)"),
        ("core_ack      : in  std_logic", "core_ack      : out std_logic"),
    ):
        source = WRAPPER.read_text()
        assert source.count(replacement[0]) == 1
        mutant = tmp_path / "mutant.vhd"
        mutant.write_text(source.replace(*replacement, 1))
        build = tmp_path / "must_not_build"
        with pytest.raises(ValueError, match="VHDL single_shared"):
            hdl_process.validate_wrapper_simulation(
                "synthetic", [], [], wrapper_path=mutant, build_dir=build,
                is_vhdl=True, validation_backing="single_shared")
        assert not build.exists()
    for wrapper, second, data, masked in (
        (ROOT / "tests/fixtures/p4c_neorv32_selected_wrapper.vhd", False, None, False),
        (WRAPPER, True, None, False),
        (WRAPPER, False, IMAGE, False),
        (WRAPPER, False, None, True),
    ):
        build = tmp_path / "must_not_build"
        with pytest.raises(ValueError):
            hdl_process.validate_wrapper_simulation(
                "synthetic", [], [], wrapper_path=wrapper, build_dir=build,
                is_vhdl=True, second_memory=second, data_memory_file=data,
                vhdl_memory_byte_select=masked, validation_backing="single_shared")
        assert not build.exists()


@pytest.mark.skipif(os.environ.get("RUN_P1B_VHDL_SINGLE_BACKING") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_selected_single_backing_directed_runtime(tmp_path: Path):
    for path, expected in PINS.items():
        assert sha(path) == expected, path
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_VHDL_SINGLE_ROOT", tmp_path))
    root.mkdir(parents=True, exist_ok=True)
    calls = []
    original = hdl_process._run_capture
    def capture(cmd, cwd, env=None, timeout=None):
        result = original(cmd, cwd, env=env, timeout=timeout)
        calls.append({"argv": [str(item) for item in cmd], "cwd": str(cwd),
                      "returncode": result.returncode,
                      "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest(),
                      "stderr_sha256": hashlib.sha256(result.stderr.encode()).hexdigest()})
        (root / f"call-{len(calls)}.stdout").write_text(result.stdout)
        (root / f"call-{len(calls)}.stderr").write_text(result.stderr)
        return result
    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
        outcome = hdl_process.validate_wrapper_simulation(
            "synthetic", [], [], wrapper_path=WRAPPER, build_dir=root / "build",
            is_vhdl=True, vhdl_standard="08", memory_file=IMAGE,
            simulation_cycles=20, validation_backing="single_shared",
            vhdl_expected_ack_events=PLAN, vhdl_final_write=(0xFC, 0xC0DEF00D))
    top = root / "build/verification_top.vhd"
    report = root / "build/vhdl_directed_ack_report.txt"
    receipt = {"foundation": "eb2c209", "pins": {str(path): sha(path) for path in PINS},
               "calls": calls, "outcome": outcome,
               "rendered_top_sha256": sha(top) if top.is_file() else None,
               "report_sha256": sha(report) if report.is_file() else None}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert [call["argv"][1] for call in calls] == ["-i", "-m", "-r"]
    assert all(call["returncode"] == 0 for call in calls)
    assert (outcome["status"], outcome["stage"], outcome["smoke_only"]) == (
        "pass", "directed", False)
    assert outcome["directed_validation"]["observed_count"] == 4
    assert outcome["directed_validation"]["first_mismatch"] is None
    assert top.read_text().count("MainMemory : entity work.Memory") == 1
    assert "SecondMemory : entity work.Memory" not in top.read_text()
