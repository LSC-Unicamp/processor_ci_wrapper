"""Test-only Ibex grant/response split against pinned Dual images."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import asdict
from pathlib import Path
from unittest import mock

import pytest

from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted
import test_p1b_ibex_real_dual_images as original_case


def candidate_text() -> str:
    source = original_case.OVERLAY.read_text()
    replacements = (
        (".instr_gnt_i            (_core_ack)",
         ".instr_gnt_i            (core_ack)"),
        (".data_gnt_i             (_data_mem_ack)",
         ".data_gnt_i             (data_mem_ack)"),
    )
    for before, after in replacements:
        assert source.count(before) == 1
        assert after not in source
        source = source.replace(before, after, 1)
    assert source.count(".instr_rvalid_i         (_core_ack)") == 1
    assert source.count(".data_rvalid_i          (_data_mem_ack)") == 1
    assert source.count(".instr_rdata_i          (_core_data_in)") == 1
    assert source.count(".data_rdata_i           (_data_mem_data_in)") == 1
    return source


def test_candidate_changes_only_grant_phase():
    original_case.preflight()
    source = original_case.OVERLAY.read_text()
    candidate = candidate_text()
    assert len(candidate.splitlines()) == len(source.splitlines())
    assert candidate != source
    assert candidate.count(".instr_gnt_i            (core_ack)") == 1
    assert candidate.count(".data_gnt_i             (data_mem_ack)") == 1


@pytest.mark.skipif(os.environ.get("RUN_P1B_IBEX_SPLIT_PHASE") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_candidate_real_dual_one_response(tmp_path: Path):
    sources, includes, source_hashes = original_case.preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_IBEX_SPLIT_PHASE_ROOT", str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    wrapper = root / "candidate.sv"
    core_image = root / "core.hex"
    data_image = root / "data.hex"
    wrapper.write_text(candidate_text())
    core_image.write_text("".join(f"{word:08x}\n" for word in original_case.PROGRAM))
    data_image.write_text("00000005\n" + "00000000\n" * 15)
    calls = []
    original = hdl_process._run_capture

    def capture(cmd, cwd, env=None, timeout=None):
        started = time.monotonic()
        result = original(cmd, cwd, env=env, timeout=timeout)
        index = len(calls) + 1
        (root / f"call-{index}.stdout").write_text(result.stdout)
        (root / f"call-{index}.stderr").write_text(result.stderr)
        calls.append({"argv": [str(arg) for arg in cmd], "cwd": str(cwd),
                      "timeout": timeout, "returncode": result.returncode,
                      "elapsed_seconds": round(time.monotonic() - started, 3),
                      "stdout_sha256": original_case.sha(root / f"call-{index}.stdout"),
                      "stderr_sha256": original_case.sha(root / f"call-{index}.stderr")})
        return result

    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
         mock.patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
        outcome = hdl_process.validate_wrapper_simulation(
            "ibex", sources, includes, extra_flags=["-DPIPELINED_WISHBONE"],
            wrapper_path=wrapper, config_path=original_case.CONFIG,
            build_dir=root / "build", memory_file=core_image,
            data_memory_file=data_image, simulation_cycles=500, timeout=120,
            second_memory=True)
    stdout = (root / "call-2.stdout").read_text() if len(calls) == 2 else ""
    response = monitor(stdout)
    data_trace = "\n".join(line for line in stdout.splitlines()
                           if line.startswith(("WB_EDGE:data_mem,",
                                               "ACCEPTED_EVENT:data_mem,")))
    accepted = reconcile_accepted(data_trace)
    core_fetches = [(c.addr, c.rdata) for c in response.completions
                    if c.port == "core" and not c.we]
    data_events = [(c.we, c.addr, c.wdata if c.we else c.rdata)
                   for c in response.completions if c.port == "data_mem"]
    receipt = {"foundation": "d10c781", "original_overlay_sha256": original_case.sha(original_case.OVERLAY),
               "candidate_sha256": original_case.sha(wrapper),
               "core_image_sha256": original_case.sha(core_image),
               "data_image_sha256": original_case.sha(data_image),
               "selected_source_count": len(source_hashes), "calls": calls,
               "outcome": outcome,
               "monitor": {**asdict(response),
                           "completions": [asdict(c) for c in response.completions]},
               "data_reconciliation": asdict(accepted),
               "core_fetches": core_fetches, "data_events": data_events,
               "expected_data_events": original_case.DATA_PLAN,
               "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file())}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert len(calls) == 2 and all(call["returncode"] == 0 for call in calls)
    assert outcome["status"] == "pass" and outcome["smoke_only"] is True
    assert response.status == accepted.status == "pass"
    assert (0, original_case.PROGRAM[0]) in core_fetches
    assert data_events == list(original_case.DATA_PLAN)
    assert [(c.addr, c.wdata, c.sel) for c in response.completions if c.we] == [
        (0x3C, 5, 0xF)]
