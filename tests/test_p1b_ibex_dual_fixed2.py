"""Selected real Ibex Dual images with two-cycle per-port responders."""

from __future__ import annotations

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
from core.wishbone_response_monitor import _parse_edge, monitor, reconcile_accepted
import test_p1b_ibex_public_corrected_dual as selected
import test_p1b_ibex_real_dual_images as historical


PINS = {
    selected.ROOT / "internal/memory.sv": historical.PINS[historical.ROOT / "internal/memory.sv"],
    selected.ROOT / "internal/verification_top.sv": historical.PINS[historical.ROOT / "internal/verification_top.sv"],
    selected.ROOT / "internal/soc_main.cpp": historical.PINS[historical.ROOT / "internal/soc_main.cpp"],
    Path("/usr/bin/verilator"): historical.PINS[Path("/usr/bin/verilator")],
}


def preflight():
    pins = selected.preflight()
    prior = json.loads((selected.ROOT / "docs/p1b-ibex-public-corrected-dual-2026-12-13.json").read_text())
    assert pins["selected_source_hashes"] == prior["pins"]["selected_source_hashes"]
    assert pins["config_sha256"] == prior["pins"]["config_sha256"]
    assert pins["overlay_sha256"] == prior["pins"]["overlay_sha256"]
    for path, expected in PINS.items():
        assert selected.sha(path) == expected, path
    top = (selected.ROOT / "internal/verification_top.sv").read_text()
    assert top.count(".ACK_DELAY_CYCLES (`WRAPPER_MEMORY_ACK_DELAY_CYCLES)") == 2
    return pins


def classify_terminal_cutoff(stdout: str, delay_cycles: int = 2) -> dict:
    """Admit only a stable request whose first unsampled ACK edge is the stop."""
    full = monitor(stdout)
    assert full.status == "fail" and full.port == "core" and full.field == "ack"
    assert full.reason.endswith("has no response before trace end")
    ends = re.findall(r"^END_OF_SIM,(\d+)$", stdout, re.M)
    assert len(ends) == 1
    stop = int(ends[0])
    assert full.cycle is not None and full.cycle + 2 * delay_cycles == stop
    tail = [edge for line in stdout.splitlines() if line.startswith("WB_EDGE:core,")
            if (edge := _parse_edge(line)) is not None and edge.rst_n
            and edge.cycle >= full.cycle]
    assert [edge.cycle for edge in tail] == list(range(full.cycle, stop, 2))
    assert all(edge.cyc and edge.stb and not edge.ack for edge in tail)
    assert len({(edge.we, edge.addr, edge.sel,
                 edge.wdata if edge.we else None) for edge in tail}) == 1
    assert not any(line.startswith("WB_EDGE:data_mem,") and
                   (edge := _parse_edge(line)) is not None and
                   edge.rst_n and edge.cyc and edge.stb and edge.cycle >= full.cycle
                   for line in stdout.splitlines())
    return {"status": "outstanding_at_stop", "first_request_edge": full.cycle,
            "last_sampled_edge": tail[-1].cycle, "predicted_ack_edge": stop,
            "end_of_sim": stop, "sampled_ack_low_edges": len(tail)}


def test_ibex_fixed2_source_and_images():
    preflight()
    assert historical.PROGRAM[0] == 0x00002103
    assert historical.DATA_PLAN == ((False, 0, 5), (True, 0x3C, 5))


def test_terminal_cutoff_classifier_rejects_late_stop_and_changed_field():
    tail = ("WB_EDGE:core,1,1,1,0,0,0x0000000C,0xF,0x00000000,0x00000000,596\n"
            "WB_EDGE:core,1,1,1,0,0,0x0000000C,0xF,0x00000000,0x00000000,598\n"
            "END_OF_SIM,600\n")
    assert classify_terminal_cutoff(tail)["predicted_ack_edge"] == 600
    with pytest.raises(AssertionError):
        classify_terminal_cutoff(tail.replace("END_OF_SIM,600", "END_OF_SIM,602"))
    with pytest.raises(AssertionError):
        classify_terminal_cutoff(tail.replace("0x0000000C,0xF,0x00000000,0x00000000,598",
                                              "0x00000010,0xF,0x00000000,0x00000000,598"))


@pytest.mark.skipif(os.environ.get("RUN_P1B_IBEX_FIXED2") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_ibex_dual_fixed2_one_response(tmp_path: Path):
    pins = preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_IBEX_FIXED2_ROOT", str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    core_image, data_image = root / "core.hex", root / "data.hex"
    core_image.write_text("".join(f"{word:08x}\n" for word in historical.PROGRAM))
    data_image.write_text("00000005\n" + "00000000\n" * 15)
    sources, includes, source_hashes = historical.preflight()
    calls = []
    original = hdl_process._run_capture

    def capture(cmd, cwd, env=None, timeout=None):
        start = time.monotonic()
        result = original(cmd, cwd, env=env, timeout=timeout)
        number = len(calls) + 1
        (root / f"call-{number}.stdout").write_text(result.stdout)
        (root / f"call-{number}.stderr").write_text(result.stderr)
        calls.append({"argv": [str(item) for item in cmd], "cwd": str(cwd),
                      "returncode": result.returncode, "timeout": timeout,
                      "elapsed_seconds": round(time.monotonic() - start, 3),
                      "stdout_sha256": selected.sha(root / f"call-{number}.stdout"),
                      "stderr_sha256": selected.sha(root / f"call-{number}.stderr")})
        return result

    outcome = None
    try:
        with mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
             mock.patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
            outcome = hdl_process.validate_wrapper_simulation(
                "ibex", sources, includes,
                extra_flags=["-DPIPELINED_WISHBONE", "-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2"],
                wrapper_path=selected.OVERLAY, config_path=selected.CONFIG,
                build_dir=root / "build", memory_file=core_image,
                data_memory_file=data_image, second_memory=True,
                validation_backing="dual_separate", simulation_cycles=600, timeout=120)
    finally:
        stdout = (root / "call-2.stdout").read_text() if len(calls) >= 2 else ""
        response = monitor(stdout)
        terminal = None
        terminal_error = None
        if stdout:
            try:
                terminal = classify_terminal_cutoff(stdout)
            except AssertionError as error:
                terminal_error = str(error) or "terminal cutoff classification failed"
        data_trace = "\n".join(line for line in stdout.splitlines() if line.startswith(
            ("WB_EDGE:data_mem,", "ACCEPTED_EVENT:data_mem,")))
        accepted = reconcile_accepted(data_trace)
        data_response = monitor(data_trace)
        edges = [edge for line in stdout.splitlines() if line.startswith("WB_EDGE:")
                 if (edge := _parse_edge(line)) is not None]
        data_edges = [edge for edge in edges if edge.port == "data_mem" and edge.rst_n]
        core_edges = [edge for edge in edges if edge.port == "core" and edge.rst_n]
        last_core_ack = max((edge.cycle for edge in core_edges if edge.ack), default=-1)
        # The JAL loop is still fetching when the fixed simulation bound ends.
        # Qualify every completed CORE response and classify that terminal tail
        # separately from a response failure during the finite DATA workload.
        core_prefix = monitor("\n".join(edge.raw_line for edge in core_edges
                                        if edge.cycle <= last_core_ack))
        completions = [c for c in response.completions if c.port == "data_mem"]
        delay_checks = []
        for completion in completions:
            index = next((i for i, edge in enumerate(data_edges)
                          if edge.cycle == completion.cycle), None)
            prior = data_edges[index - 2:index + 1] if index is not None and index >= 2 else []
            delay_checks.append({"completion_cycle": completion.cycle,
                                 "cycles": [edge.cycle for edge in prior],
                                 "acks": [edge.ack for edge in prior],
                                 "fields": [(edge.we, edge.addr, edge.sel,
                                             edge.wdata if edge.we else None)
                                            for edge in prior]})
        core_delay_checks = []
        for completion in core_prefix.completions:
            index = next((i for i, edge in enumerate(core_edges)
                          if edge.cycle == completion.cycle), None)
            prior = core_edges[index - 2:index + 1] if index is not None and index >= 2 else []
            core_delay_checks.append({"completion_cycle": completion.cycle,
                                      "cycles": [edge.cycle for edge in prior],
                                      "acks": [edge.ack for edge in prior],
                                      "fields": [(edge.we, edge.addr, edge.sel)
                                                 for edge in prior]})
        data_events = [(c.we, c.addr, c.wdata if c.we else c.rdata) for c in completions]
        receipt = {"foundation": "9811100", "pins": pins,
                   "source_hashes": source_hashes,
                   "core_image_sha256": selected.sha(core_image),
                   "data_image_sha256": selected.sha(data_image), "calls": calls,
                   "outcome": outcome, "monitor": asdict(response),
                   "terminal_cutoff": terminal, "terminal_cutoff_error": terminal_error,
                   "data_monitor": asdict(data_response),
                   "core_completed_prefix": asdict(core_prefix),
                   "data_reconciliation": asdict(accepted),
                   "data_events": data_events, "delay_checks": delay_checks,
                   "core_delay_checks": core_delay_checks,
                   "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file())}
        (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert len(calls) == 2 and all(call["returncode"] == 0 for call in calls)
    assert outcome["status"] == "pass"
    assert terminal_error is None
    assert terminal == {"status": "outstanding_at_stop",
                        "first_request_edge": 596, "last_sampled_edge": 598,
                        "predicted_ack_edge": 600, "end_of_sim": 600,
                        "sampled_ack_low_edges": 2}
    assert response.cycle > last_core_ack
    assert data_response.status == accepted.status == core_prefix.status == "pass"
    assert len(core_prefix.completions) == 97
    assert any(c.port == "core" and not c.we and c.addr == 0 and
               c.rdata == historical.PROGRAM[0] for c in response.completions)
    assert data_events == list(historical.DATA_PLAN)
    assert [(c.addr, c.wdata, c.sel) for c in completions if c.we] == [(0x3C, 5, 0xF)]
    assert len(delay_checks) == 2
    for check in delay_checks:
        assert check["cycles"] == [check["completion_cycle"] - 4,
                                    check["completion_cycle"] - 2,
                                    check["completion_cycle"]]
        assert check["acks"] == [False, False, True]
        assert len(set(map(tuple, check["fields"]))) == 1
    for check in core_delay_checks:
        assert check["cycles"] == [check["completion_cycle"] - 4,
                                    check["completion_cycle"] - 2,
                                    check["completion_cycle"]]
        assert check["acks"] == [False, False, True]
        assert len(set(map(tuple, check["fields"]))) == 1
