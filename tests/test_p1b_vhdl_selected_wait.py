"""Opt-in fixed CORE and seeded DATA waits through a selected VHDL wrapper."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from core import hdl_process
from core.neorv32_record_binding import SOURCES
from test_p4b_neorv32_selected_split_images import _active, _snapshots
from test_p1b_vhdl_selected_halfword import INSTRUCTIONS, DATA_WORD
import test_p4c_neorv32_selected_response_pair as selected


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _role_ack_bits(samples: list[dict[str, str]], role: str, write: str,
                   address: int) -> str:
    held = [sample for sample in samples
            if sample.get(f"{role}_cyc") == "1"
            and sample.get(f"{role}_stb") == "1"
            and sample.get(f"{role}_we") == write
            and sample.get(f"{role}_addr[31:0]") == f"{address:032b}"]
    return "".join(sample[f"{role}_ack"] for sample in held)


def test_wait_profile_selection_is_default_off_and_fail_closed(tmp_path: Path):
    assert sha(ROOT / "internal/memory.vhd") == "6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4"
    assert hashlib.sha256(hdl_process._render_vhdl_verification_top(True, True).encode()).hexdigest() == (
        "62fe73cba48c9a75199c3e15b820e53ff4b185b26a7564f446a892429f07141e")
    selected_top = hdl_process._render_vhdl_verification_top(
        True, True, core_memory_wait=(2, 0), data_memory_wait=(5, 2))
    assert selected_top.count("ACK_DELAY_CYCLES => 2") == 1
    assert selected_top.count("ACK_DELAY_CYCLES => 5") == 1
    assert selected_top.count("ACK_DELAY_SEED => 0") == 1
    assert selected_top.count("ACK_DELAY_SEED => 2") == 1
    assert selected_top.count("BYTE_MASK_OPT_IN => true") == 2
    default_tb = (ROOT / "internal/verification_tb.vhd").read_text()
    gated_top, gated_tb = hdl_process._vhdl_ack_gated_signature(selected_top, default_tb)
    assert "ack      <= data_mem_ack;" in gated_top
    assert "ack      => ack" in gated_tb
    assert "and ack = '1'" in gated_tb
    assert "and ack = '1'" not in default_tb
    base = dict(wrapper_path=selected.WRAPPER, build_dir=tmp_path / "must_not_build",
                is_vhdl=True, second_memory=True)
    for overrides in (
        {"vhdl_core_memory_wait": (0, 1)},
        {"vhdl_core_memory_wait": (1, -1)},
        {"vhdl_core_memory_wait": (1, True)},
        {"vhdl_data_memory_wait": (1, 2), "second_memory": False},
        {"vhdl_data_memory_wait": (1, 2), "is_vhdl": False},
    ):
        with pytest.raises(ValueError):
            hdl_process.validate_wrapper_simulation("fixture", [], [], **(base | overrides))
        assert not (tmp_path / "must_not_build").exists()


def test_saved_wait_trace_separates_premature_signature_from_ack_gated_completion():
    first = ROOT / "tests/fixtures/p1b_neorv32_wait_premature_signature.vcd"
    corrected = ROOT / "tests/fixtures/p1b_neorv32_wait_ack_gated.vcd"
    assert sha(first) == "19bf23fc64beab32be36b46e4de19a252751bbf236811f91da859ffe548a5644"
    assert sha(corrected) == "378591c1ff675ecc9a81dc50fa40ccb1102e80857ce85bde615da9d04baa9506"
    before = _snapshots(first)
    after = _snapshots(corrected)
    assert _role_ack_bits(before, "data_mem", "1", 0x3C) == "0"
    assert _role_ack_bits(after, "core", "0", 0) == "001"
    assert _role_ack_bits(after, "data_mem", "1", 2) == "00001"
    assert _role_ack_bits(after, "data_mem", "0", 0) == "01"
    assert _role_ack_bits(after, "data_mem", "1", 0x3C) == "000001"


@pytest.mark.skipif(os.environ.get("RUN_P1B_VHDL_SELECTED_WAIT") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_selected_neorv32_fixed_seeded_waits(tmp_path: Path):
    pins = selected.preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_VHDL_WAIT_ROOT", tmp_path))
    root.mkdir(parents=True, exist_ok=True)
    instruction = root / "instruction.hex"
    data = root / "data.hex"
    instruction.write_text("".join(f"{word:08X}\n" for word in INSTRUCTIONS))
    data.write_text(f"{DATA_WORD:08X}\n")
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
            "neorv32", [str(selected.SOURCE / relative) for relative, _ in SOURCES], [],
            wrapper_path=selected.WRAPPER, build_dir=root / "build", second_memory=True,
            is_vhdl=True, vhdl_work_library="neorv32", memory_file=instruction,
            data_memory_file=data, simulation_cycles=1200, vhdl_memory_byte_select=True,
            vhdl_core_memory_wait=(2, 0), vhdl_data_memory_wait=(5, 2))
    vcd = root / "build/build/top.vcd"
    receipt = {"foundation": "421b5b6", "pins": pins,
               "instruction_sha256": sha(instruction), "data_sha256": sha(data),
               "calls": calls, "outcome": outcome,
               "vcd_sha256": sha(vcd) if vcd.is_file() else None}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert [call["argv"][1] for call in calls] == ["-i", "-i", "-m", "-r"]
    assert all(call["returncode"] == 0 for call in calls)
    assert (outcome["status"], outcome["stage"], outcome["smoke_only"]) == (
        "pass", "signature", True)
    rendered = (root / "build/verification_top.vhd").read_text()
    assert rendered.count("ACK_DELAY_CYCLES => 2") == 1
    assert rendered.count("ACK_DELAY_CYCLES => 5") == 1
    assert rendered.count("ACK_DELAY_SEED => 2") == 1
    assert "ack      <= data_mem_ack;" in rendered
    assert "and ack = '1'" in (root / "build/verification_tb.vhd").read_text()
    samples = _snapshots(vcd, extra_names={"data_mem_sel[3:0]"})
    for role, write, address, expected_acks in (
        ("core", "0", 0, "001"),
        ("data_mem", "1", 2, "00001"),
        ("data_mem", "0", 0, "01"),
        ("data_mem", "1", 0x3C, "000001"),
    ):
        assert _role_ack_bits(samples, role, write, address) == expected_acks
    acked = [sample for sample in samples if all(
        sample.get(f"data_mem_{role}") == "1" for role in ("cyc", "stb", "ack"))]
    writes = [sample for sample in acked if _active(sample, "data_mem", True, 2)]
    reads = [sample for sample in acked if _active(sample, "data_mem", False, 0)]
    signatures = [sample for sample in acked if _active(sample, "data_mem", True, 0x3C)]
    assert (len(acked), len(writes), len(reads), len(signatures)) == (3, 1, 1, 1)
    assert writes[0]["data_mem_sel[3:0]"] == "1100"
    assert reads[0]["data_mem_data_in[31:0]"] == f"{5:032b}"
    assert signatures[0]["data_mem_data_out[31:0]"] == f"{5:032b}"
    assert int(writes[0]["_time_fs"]) < int(reads[0]["_time_fs"]) < int(signatures[0]["_time_fs"])
