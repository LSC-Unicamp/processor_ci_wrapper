"""Pinned real NEORV32 split-image directed completion for P1-C T09."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from core import hdl_process
from core.neorv32_record_binding import SOURCES
from core.per_test_validation import TestCase as ValidationCase, run_per_test_validation
from core.vhdl_response_oracle import VhdlAckEvent
import test_p4c_neorv32_selected_response_pair as selected


PLAN = (VhdlAckEvent(False, 0, 0, 5, 0),
        VhdlAckEvent(True, 0x3C, 5, 0, 0))


def test_t09_source_plan():
    selected.preflight()
    assert selected.PROGRAM == (0x00002103, 0x02202E23, 0x0000006F)
    assert [(event.we, event.addr, event.wdata if event.we else event.rdata)
            for event in PLAN] == [(False, 0, 5), (True, 0x3C, 5)]


def test_saved_t09_data_image_mutation_keeps_instruction_fetch():
    """The independent older pair changes DATA only at shared byte address zero."""
    saved = json.loads((ROOT / "docs/p4c-neorv32-selected-response-pair-2026-12-12.json").read_text())
    positive, mutant = saved["runs"]
    assert [row["label"] for row in saved["runs"]] == ["positive", "mutant"]
    assert saved["instruction_sha256"] == positive["image_hashes_recovered_after_run"][next(
        path for path in positive["image_hashes_recovered_after_run"] if path.endswith("instruction.hex"))]
    assert positive["data_sha256"] != mutant["data_sha256"]
    assert positive["inputs_before"] == positive["inputs_after"] == saved["input_hashes"]
    assert mutant["inputs_before"] == mutant["inputs_after"] == saved["input_hashes"]
    assert [(e["role"], e["write"], e["addr"], e["value"]) for e in positive["events"]] == [
        ("core", False, 0, selected.PROGRAM[0]), ("data_mem", False, 0, 5),
        ("data_mem", True, 0x3C, 5)]
    assert [(e["role"], e["write"], e["addr"], e["value"]) for e in mutant["events"]] == [
        ("core", False, 0, selected.PROGRAM[0]), ("data_mem", False, 0, 6),
        ("data_mem", True, 0x3C, 6)]
    assert positive["first_mismatch"] is None
    assert mutant["first_mismatch"] == {"index": 1, "field": "value", "expected": 5, "observed": 6}
    assert positive["result"]["status"] == "pass" and mutant["result"]["signature_found"] is False


@pytest.mark.skipif(os.environ.get("RUN_P1C_NEO_T09") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_t09_real_directed_split(tmp_path: Path):
    pins = selected.preflight()
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    assert available * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1C_NEO_T09_ROOT", tmp_path))
    root.mkdir(parents=True, exist_ok=True)
    image = root / "instruction.hex"
    image.write_text("".join(f"{word:08X}\n" for word in selected.PROGRAM))
    data = root / "data.hex"
    data.write_text("00000005\n")
    calls = []
    original = hdl_process._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        outcome = original(argv, cwd, env=env, timeout=timeout)
        calls.append({"argv": [str(item) for item in argv], "cwd": str(cwd),
                      "returncode": outcome.returncode,
                      "stdout_sha256": hashlib.sha256(outcome.stdout.encode()).hexdigest(),
                      "stderr_sha256": hashlib.sha256(outcome.stderr.encode()).hexdigest()})
        return outcome

    case = ValidationCase("t09_split", image, 2000, 120, data_memory_file=data,
                    directed_workload="p1c-neorv32-t09-split",
                    vhdl_expected_ack_events=PLAN, vhdl_final_write=(0x3C, 5),
                    vhdl_completion_on_signature=True)
    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
        result = run_per_test_validation(
            (case,), cpu_name="neorv32",
            files_list=[str(selected.SOURCE / relative) for relative, _ in SOURCES],
            include_flags=[], wrapper_path=selected.WRAPPER,
            build_dir=root / "builds", second_memory=True,
            validation_backing="dual_separate", is_vhdl=True,
            vhdl_standard="08", vhdl_work_library="neorv32",
            report_path=root / "per_case_report.json")["t09_split"]
    report = json.loads((root / "per_case_report.json").read_text())
    receipt = {"pins": pins, "instruction_sha256": selected.sha(image),
               "data_sha256": selected.sha(data), "calls": calls,
               "result": result, "per_case_report": report}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert [call["argv"][1] for call in calls] == ["-i", "-i", "-m", "-r"]
    assert all(call["returncode"] == 0 for call in calls)
    assert (result["status"], result["stage"], result["smoke_only"]) == ("pass", "directed", False)
    assert result["directed_validation"]["observed_count"] == 2
    assert result["directed_validation"]["first_mismatch"] is None
    assert report["schema_version"] == "per-test-validation/v1"
    assert report["first_failure"] is None
