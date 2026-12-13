"""One selected public Ibex overlay route with exact real Dual response plan."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
from unittest import mock

import pytest

import main
from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted
import test_p1b_ibex_real_dual_images as historical


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
SOURCE = BENCH / "cores/ibex"
CONFIG = BENCH / "config/cores/ibex.json"
OVERLAY = BENCH / "overlay/ibex/wrappers/ibex.sv"
CURRENT_SHA = "7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight() -> dict:
    assert sha(OVERLAY) == CURRENT_SHA
    root_revision = subprocess.check_output(
        ["git", "-C", str(BENCH), "rev-parse", "HEAD"], text=True).strip()
    assert subprocess.check_output(
        ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip() == historical.SOURCE_REVISION
    assert not subprocess.check_output(
        ["git", "-C", str(SOURCE), "ls-files", "-m"], text=True).strip()
    assert main._checked_sv_overlay(str(OVERLAY), "ibex", "ibex_top") == OVERLAY
    assert sha(historical.OVERLAY) == historical.PINS[historical.OVERLAY]
    job = json.loads(historical.JOB.read_text())
    config = json.loads(CONFIG.read_text())
    assert config["two_memory"] is True
    assert len(job["selected_compile_sources"]) == 65
    assert job["source_revision"] == historical.SOURCE_REVISION
    assert sha(CONFIG) == historical.PINS[historical.CONFIG]
    assert sha(SOURCE / "rtl/ibex_top.sv") == historical.PINS[SOURCE / "rtl/ibex_top.sv"]
    old = historical.OVERLAY.read_text()
    new = OVERLAY.read_text()
    for before, after in ((".instr_gnt_i            (_core_ack)",
                           ".instr_gnt_i            (core_ack)"),
                          (".data_gnt_i             (_data_mem_ack)",
                           ".data_gnt_i             (data_mem_ack)")):
        assert old.count(before) == new.count(after) == 1
        old = old.replace(before, after, 1)
    assert new == old
    return {"source_revision": historical.SOURCE_REVISION,
            "root_revision": root_revision,
            "config_sha256": sha(CONFIG), "overlay_sha256": sha(OVERLAY),
            "historical_overlay_sha256": sha(historical.OVERLAY),
            "selected_source_hashes": {
                name: sha(SOURCE / name) for name in job["selected_compile_sources"]}}


def test_current_overlay_two_line_pin_and_historical_fixture():
    preflight()


@pytest.mark.skipif(os.environ.get("RUN_P1B_IBEX_PUBLIC_DUAL") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_public_corrected_ibex_real_dual(tmp_path: Path):
    pins = preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_IBEX_PUBLIC_ROOT", str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    (root / "output").mkdir(exist_ok=True)
    core_image = root / "core.hex"
    data_image = root / "data.hex"
    core_image.write_text("".join(f"{word:08x}\n" for word in historical.PROGRAM))
    data_image.write_text("00000005\n" + "00000000\n" * 15)
    calls = []
    selected = []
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
                      "stdout_sha256": sha(root / f"call-{index}.stdout"),
                      "stderr_sha256": sha(root / f"call-{index}.stderr")})
        return result

    def validate_selected(cpu_name, files_list, include_flags, output_dir,
                          second_memory=False, is_vhdl=False, extra_flags=None, **kwargs):
        assert cpu_name == "ibex" and second_memory is True and is_vhdl is False
        assert "-DPIPELINED_WISHBONE" in extra_flags
        expected = json.loads(historical.JOB.read_text())["selected_compile_sources"]
        assert list(files_list) == [str(SOURCE / name) for name in expected]
        candidate = Path(output_dir) / "ibex.sv"
        assert sha(candidate) == CURRENT_SHA
        selected.append({"candidate": str(candidate), "sha256": sha(candidate),
                         "source_count": len(files_list),
                         "source_hashes": {str(p): sha(Path(p)) for p in files_list}})
        outcome = hdl_process.validate_wrapper_simulation(
            cpu_name, files_list, include_flags, extra_flags=extra_flags,
            wrapper_path=candidate, config_path=CONFIG,
            build_dir=root / "simulation", memory_file=core_image,
            data_memory_file=data_image, simulation_cycles=500, timeout=120,
            second_memory=True)
        selected[-1]["outcome"] = outcome
        if outcome["status"] != "pass":
            raise AssertionError(f"Selected Ibex validator: {outcome['status']} {outcome['reason']}")
        return True

    try:
        with mock.patch.object(main, "BUILD_DIR", str(root / "preprocess")), \
             mock.patch.object(hdl_process, "BUILD_DIR", str(root / "preprocess")), \
             mock.patch.object(main, "simulate_to_check", side_effect=validate_selected), \
             mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
             mock.patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
            main.build_wrapper(str(CONFIG.parent), "ibex", 0, "unused", str(SOURCE),
                               str(root / "output"), False, False,
                               sv_overlay=str(OVERLAY))
    finally:
        stdout = (root / "call-2.stdout").read_text() if len(calls) == 2 else ""
        response = monitor(stdout)
        data_trace = "\n".join(line for line in stdout.splitlines()
                               if line.startswith(("WB_EDGE:data_mem,",
                                                   "ACCEPTED_EVENT:data_mem,")))
        accepted = reconcile_accepted(data_trace)
        data_events = [(c.we, c.addr, c.wdata if c.we else c.rdata)
                       for c in response.completions if c.port == "data_mem"]
        receipt = {"foundation": "6380427", "pins": pins,
                   "core_image_sha256": sha(core_image), "data_image_sha256": sha(data_image),
                   "calls": calls, "selected": selected,
                   "monitor": {**asdict(response),
                               "completions": [asdict(c) for c in response.completions]},
                   "data_reconciliation": asdict(accepted), "data_events": data_events,
                   "expected_data_events": historical.DATA_PLAN,
                   "promoted_sha256": sha(root / "output/ibex.sv")
                   if (root / "output/ibex.sv").is_file() else None,
                   "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file())}
        (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert len(calls) == 2 and all(call["returncode"] == 0 for call in calls)
    assert len(selected) == 1 and selected[0]["source_count"] == 65
    assert selected[0]["source_hashes"] == {
        str(SOURCE / name): digest for name, digest in pins["selected_source_hashes"].items()}
    assert (root / "output/ibex.sv").is_file()
    assert sha(root / "output/ibex.sv") == CURRENT_SHA
    assert response.status == accepted.status == "pass"
    assert any(c.port == "core" and c.addr == 0 and not c.we and
               c.rdata == historical.PROGRAM[0] for c in response.completions)
    assert data_events == list(historical.DATA_PLAN)
    assert [(c.addr, c.wdata, c.sel) for c in response.completions if c.we] == [
        (0x3C, 5, 0xF)]
