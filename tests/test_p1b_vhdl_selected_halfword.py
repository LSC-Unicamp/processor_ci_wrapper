"""Selected NEORV32 split-image halfword write and full-word readback."""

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
import test_p4c_neorv32_selected_response_pair as selected


INSTRUCTIONS = (0x00001123, 0x00002103, 0x02202E23, 0x0000006F)
DATA_WORD = 0xAABB0005


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.skipif(os.environ.get("RUN_P1B_VHDL_HALFWORD") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_selected_neorv32_halfword_split_image(tmp_path: Path):
    pins = selected.preflight()
    assert sha(ROOT / "internal/memory.vhd") == "6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4"
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_VHDL_HALFWORD_ROOT", tmp_path))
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
            wrapper_path=selected.WRAPPER, build_dir=root / "build",
            second_memory=True, is_vhdl=True, vhdl_work_library="neorv32",
            memory_file=instruction, data_memory_file=data,
            simulation_cycles=250, vhdl_memory_byte_select=True)
    vcd = root / "build/build/top.vcd"
    receipt = {"foundation": "e6c1412", "pins": pins,
               "instruction_sha256": sha(instruction), "data_sha256": sha(data),
               "calls": calls, "outcome": outcome,
               "vcd_sha256": sha(vcd) if vcd.is_file() else None}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert [call["argv"][1] for call in calls] == ["-i", "-i", "-m", "-r"]
    assert all(call["returncode"] == 0 for call in calls)
    assert (outcome["status"], outcome["stage"], outcome["smoke_only"]) == (
        "pass", "signature", True)
    rendered = (root / "build/verification_top.vhd").read_text()
    assert rendered.count("BYTE_MASK_OPT_IN => true") == 2
    samples = _snapshots(vcd, extra_names={"data_mem_sel[3:0]"})
    acknowledged = [sample for sample in samples if all(
        sample.get(f"data_mem_{role}") == "1" for role in ("cyc", "stb", "ack"))]
    first_fetches = [sample for sample in samples if _active(sample, "core", False, 0)]
    writes = [sample for sample in samples if _active(sample, "data_mem", True, 2)]
    reads = [sample for sample in samples if _active(sample, "data_mem", False, 0)]
    signatures = [sample for sample in samples if _active(sample, "data_mem", True, 0x3C)]
    assert (len(writes), len(reads), len(signatures)) == (1, 1, 1)
    assert len(acknowledged) == 3
    assert len(first_fetches) == 1
    assert first_fetches[0]["core_data_in[31:0]"] == f"{INSTRUCTIONS[0]:032b}"
    assert writes[0]["data_mem_sel[3:0]"] == "1100"
    assert writes[0]["data_mem_data_out[31:0]"] == f"{0:032b}"
    assert reads[0]["data_mem_data_in[31:0]"] == f"{5:032b}"
    assert signatures[0]["data_mem_data_out[31:0]"] == f"{5:032b}"
    assert int(writes[0]["_time_fs"]) < int(reads[0]["_time_fs"]) < int(signatures[0]["_time_fs"])
