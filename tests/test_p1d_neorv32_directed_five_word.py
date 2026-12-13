"""Opt-in real NEORV32 ACK status for the accepted five-word program."""

from __future__ import annotations

import hashlib
import json
import os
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
import test_p1d_real_core_load_store_pair as pair
import test_p4c_neorv32_selected_response_pair as selected


# Derived from the independently saved settled rising-edge VCD in the
# accepted pair receipt, not from the new private ACK report.
ACCEPTED_VCD_SHA256 = "ddefb8c05c313cef7e139d6253079d67f117e75d7567c2b274ca95fac0544785"
PLAN = (
    VhdlAckEvent(False, 0x100, 0, 5, 0),
    VhdlAckEvent(True, 0x104, 5, 0, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
)
COMPLETION = (0x3C, 5)


def _receipt_plan() -> None:
    receipt = json.loads((ROOT / "docs/p1d-real-core-load-store-pair-2026-12-13.json").read_text())
    neo = receipt["attempts"][-1]["cases"]["neo"]
    assert neo["vcd_sha256"] == ACCEPTED_VCD_SHA256
    assert neo["image_sha256"] == "62fbdddc2cad5d81e4e1d1366038a2dcbf6ea7f9d2d0a891ada8adc1315739f9"
    assert neo["data_image_sha256"] == "3c1e6ecae05d258f321f8a2659121e96e1fb87aae216bf7a34c42a4cdcdb06f3"
    assert [(event["kind"], event["address"], event["value"])
            for event in neo["events"]] == list(pair.DATA_EVENTS)
    assert [(event.we, event.addr, event.wdata if event.we else event.rdata)
            for event in PLAN] == [(False, 0x100, 5), (True, 0x104, 5), (True, 0x3C, 5)]


def test_completion_on_signature_preflight(tmp_path: Path):
    _receipt_plan()
    image = tmp_path / "program.hex"
    image.write_text("".join(f"{word:08x}\n" for word in pair.PROGRAM))
    shared = dict(cpu_name="synthetic", files_list=[], include_flags=[],
                  wrapper_path=selected.WRAPPER, build_dir=tmp_path / "build",
                  is_vhdl=True, vhdl_standard="08", second_memory=True)
    good = ValidationCase("same_signature", image, 100, 10,
                    vhdl_expected_ack_events=PLAN, vhdl_final_write=COMPLETION,
                    vhdl_completion_on_signature=True)
    with mock.patch("core.per_test_validation.validate_wrapper_simulation",
                    return_value={"status": "pass"}) as validate:
        assert run_per_test_validation((good,), **shared)["same_signature"]["status"] == "pass"
        assert validate.call_args.kwargs["vhdl_completion_on_signature"] is True
    for bad in (
        ValidationCase("missing_optin", image, 100, 10, vhdl_expected_ack_events=PLAN,
                 vhdl_final_write=COMPLETION),
        ValidationCase("missing_plan", image, 100, 10, vhdl_final_write=COMPLETION,
                 vhdl_completion_on_signature=True),
        ValidationCase("wrong_final", image, 100, 10, vhdl_expected_ack_events=PLAN,
                 vhdl_final_write=(0xFC, 5), vhdl_completion_on_signature=True),
        ValidationCase("wrong_tail", image, 100, 10,
                 vhdl_expected_ack_events=PLAN[:-1] + (VhdlAckEvent(True, 0x104, 5, 0, 0),),
                 vhdl_final_write=COMPLETION, vhdl_completion_on_signature=True),
    ):
        with pytest.raises(ValueError):
            run_per_test_validation((bad,), **shared)


def test_completion_on_signature_report_fail_closed(tmp_path: Path):
    records = [
        "VHDL_ACCEPT:R,0x00000100,0x00000000,13",
        "VHDL_RESPONSE:R,0x00000005,13",
        "VHDL_ACCEPT:W,0x00000104,0x00000005,19",
        "VHDL_RESPONSE:W,0x00000000,19",
        "VHDL_ACCEPT:W,0x0000003C,0x00000005,25",
        "VHDL_RESPONSE:W,0x00000000,25",
        "HARNESS_SIGNATURE",
        "HARNESS_COMPLETE",
    ]

    def run(report: list[str]) -> dict:
        build = tmp_path / f"run-{len(list(tmp_path.glob('run-*')))}"
        def capture(cmd, cwd, env=None, timeout=None):
            if cmd[1] == "-r":
                (build / "vhdl_directed_ack_report.txt").write_text("\n".join(report) + "\n")
            return hdl_process.subprocess.CompletedProcess(cmd, 0, "Expected output reached", "")
        with mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
            return hdl_process.validate_wrapper_simulation(
                "synthetic", [], [], wrapper_path=selected.WRAPPER, build_dir=build,
                is_vhdl=True, second_memory=True, vhdl_standard="08", simulation_cycles=100,
                vhdl_expected_ack_events=PLAN, vhdl_final_write=COMPLETION,
                vhdl_completion_on_signature=True)

    positive = run(records)
    assert (positive["status"], positive["stage"], positive["smoke_only"]) == ("pass", "directed", False)
    assert positive["directed_validation"]["observed_count"] == 3
    for mutation in (
        records[:2] + records[4:],  # missing middle operation
        records[:4] + records[2:4] + records[4:],  # duplicate ACK pair
        records[:2] + [records[2].replace("00000104", "00000108")] + records[3:],
        records[:4] + [records[4].replace("00000005", "00000006")] + records[5:],
        records[:-1],  # missing completion
        records + records[4:6],  # extra post-completion event
    ):
        outcome = run(mutation)
        assert (outcome["status"], outcome["stage"], outcome["smoke_only"]) == (
            "directed_failed", "directed", True)


@pytest.mark.skipif(os.environ.get("RUN_P1D_NEORV32_DIRECTED") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_real_neorv32_directed_status(tmp_path: Path):
    _receipt_plan()
    pins = selected.preflight()
    root = Path(os.environ.get("P1D_NEO_DIRECTED_ROOT", tmp_path))
    root.mkdir(parents=True, exist_ok=True)
    image = root / "program.hex"
    image.write_text("".join(f"{word:08x}\n" for word in pair.PROGRAM))
    data = root / "data.hex"
    data.write_text("00000000\n" * (0x100 // 4) + "00000005\n")
    assert hashlib.sha256(image.read_bytes()).hexdigest() == "62fbdddc2cad5d81e4e1d1366038a2dcbf6ea7f9d2d0a891ada8adc1315739f9"
    assert hashlib.sha256(data.read_bytes()).hexdigest() == "3c1e6ecae05d258f321f8a2659121e96e1fb87aae216bf7a34c42a4cdcdb06f3"
    calls = []
    original = hdl_process._run_capture
    def capture(cmd, cwd, env=None, timeout=None):
        result = original(cmd, cwd, env=env, timeout=timeout)
        calls.append({"argv": [str(x) for x in cmd], "cwd": str(cwd),
                      "returncode": result.returncode,
                      "stdout_sha256": hashlib.sha256(result.stdout.encode()).hexdigest(),
                      "stderr_sha256": hashlib.sha256(result.stderr.encode()).hexdigest()})
        return result
    case = ValidationCase("five_word", image, 2000, 120, data_memory_file=data,
                    directed_workload="p1d-neorv32-five-word", vhdl_expected_ack_events=PLAN,
                    vhdl_final_write=COMPLETION, vhdl_completion_on_signature=True)
    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
        result = run_per_test_validation(
            (case,), cpu_name="neorv32",
            files_list=[str(selected.SOURCE / relative) for relative, _ in SOURCES],
            include_flags=[], wrapper_path=selected.WRAPPER,
            build_dir=root / "builds", second_memory=True, is_vhdl=True,
            vhdl_standard="08", vhdl_work_library="neorv32")['five_word']
    report = root / "builds/five_word/vhdl_directed_ack_report.txt"
    receipt = {"foundation": "dcf1b05", "pins": pins,
               "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
               "data_image_sha256": hashlib.sha256(data.read_bytes()).hexdigest(),
               "calls": calls, "result": result,
               "report_sha256": hashlib.sha256(report.read_bytes()).hexdigest() if report.is_file() else None}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert [call["argv"][1] for call in calls] == ["-i", "-i", "-m", "-r"]
    assert all(call["returncode"] == 0 for call in calls)
    assert (result["status"], result["stage"], result["smoke_only"]) == ("pass", "directed", False)
    directed = result["directed_validation"]
    assert (directed["status"], directed["observed_count"], directed["expected_count"]) == (
        "passed", 3, 3)
    assert (directed["signature_count"], directed["completion_count"]) == (1, 1)
    assert directed["first_mismatch"] is None
