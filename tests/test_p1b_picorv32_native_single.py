"""Pinned test-only real PicoRV32 Single Wishbone backing checkpoint."""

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


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
CORE = BENCH / "cores/picorv32/picorv32.v"
CONFIG = BENCH / "config/cores/picorv32.json"
WRAPPER = ROOT / "tests/fixtures/p1b_picorv32_native_single.sv"
PINS = {
    CORE: "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622",
    CONFIG: "5d1ebde8a445dccafb619c42a8c10780b9bbcf96d79c13728da13091216d50d1",
    WRAPPER: "64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f",
    ROOT / "internal/memory.sv": "eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a",
    ROOT / "internal/verification_top.sv": "3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb",
    ROOT / "internal/soc_main.cpp": "335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d",
    Path("/usr/bin/verilator"): "d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9",
}

# RV32I: set base 0x100, load 5, write/read 0x104, write signature
# and independent final-state location 0xfc, then loop on the final JAL.
PROGRAM = (
    0x10000093, 0x0000A103, 0x0020A223, 0x0040A183,
    0x02302E23, 0x0E302E23, 0x0FC02203, 0x0000006F,
)
DATA_PLAN = (
    (False, 0x100, 5), (True, 0x104, 5), (False, 0x104, 5),
    (True, 0x3C, 5), (True, 0xFC, 5), (False, 0xFC, 5),
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight() -> dict[str, str]:
    for path, expected in PINS.items():
        assert sha(path) == expected, path
    config = json.loads(CONFIG.read_text())
    assert config["two_memory"] is False
    assert config["top_module"] == "picorv32"
    assert config["files"] == ["picorv32.v"]
    source = CORE.read_text()
    assert source.count("module picorv32_wb #(") == 1
    for connection in ("wbm_adr_o <= mem_addr;", "wbm_dat_o <= mem_wdata;",
                       "wbm_sel_o <= mem_wstrb;", "mem_rdata <= wbm_dat_i;",
                       "if (wbm_ack_i) begin"):
        assert source.count(connection) == 1, connection
    hdl_process._require_sv_validation_backing_roles(WRAPPER, False)
    return {str(path): sha(path) for path in PINS}


def image_text() -> str:
    words = list(PROGRAM) + [0] * (0x100 // 4 - len(PROGRAM)) + [5, 0]
    assert len(words) == 66 and words[64:66] == [5, 0]
    return "".join(f"{word:08x}\n" for word in words)


def data_events(completions) -> list[tuple[bool, int, int]]:
    addresses = {address for _, address, _ in DATA_PLAN}
    return [(event.we, event.addr,
             event.wdata if event.we else event.rdata)
            for event in completions if event.addr in addresses]


def test_native_single_source_and_image():
    preflight()
    assert PROGRAM[:3] == (0x10000093, 0x0000A103, 0x0020A223)
    assert image_text().splitlines()[64:66] == ["00000005", "00000000"]


@pytest.mark.skipif(os.environ.get("RUN_P1B_PICO_SINGLE") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_native_single_real_load_store(tmp_path: Path):
    pins = preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_PICO_SINGLE_ROOT", str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    image = root / "single.hex"
    image.write_text(image_text())
    calls = []
    original = hdl_process._run_capture

    def capture(cmd, cwd, env=None, timeout=None):
        started = time.monotonic()
        result = original(cmd, cwd, env=env, timeout=timeout)
        number = len(calls) + 1
        (root / f"call-{number}.stdout").write_text(result.stdout)
        (root / f"call-{number}.stderr").write_text(result.stderr)
        calls.append({"argv": [str(arg) for arg in cmd], "cwd": str(cwd),
                      "timeout": timeout, "returncode": result.returncode,
                      "elapsed_seconds": round(time.monotonic() - started, 3),
                      "stdout_sha256": sha(root / f"call-{number}.stdout"),
                      "stderr_sha256": sha(root / f"call-{number}.stderr")})
        return result

    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
         mock.patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
        outcome = hdl_process.validate_wrapper_simulation(
            "picorv32", [str(CORE)], [], wrapper_path=WRAPPER,
            config_path=CONFIG, build_dir=root / "build", memory_file=image,
            simulation_cycles=500, timeout=120, second_memory=False,
            validation_backing="single_shared")
    stdout = (root / "call-2.stdout").read_text() if len(calls) >= 2 else ""
    response = monitor(stdout)
    accepted = reconcile_accepted(stdout)
    observed = data_events(response.completions)
    receipt = {"foundation": "cac8d58", "pins": pins,
               "image_sha256": sha(image), "program": [f"{word:08x}" for word in PROGRAM],
               "calls": calls, "outcome": outcome,
               "monitor": {**asdict(response), "completions": [asdict(c) for c in response.completions]},
               "accepted_reconciliation": asdict(accepted),
               "expected_data_events": DATA_PLAN, "observed_data_events": observed,
               "scratch_bytes": sum(path.stat().st_size for path in root.rglob("*") if path.is_file())}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert len(calls) == 2 and all(call["returncode"] == 0 for call in calls)
    assert outcome["status"] == "pass" and outcome["smoke_only"] is True
    assert response.status == "pass", response.reason
    assert accepted.status == "pass", accepted.reason
    assert observed == list(DATA_PLAN)
    assert [(c.addr, c.rdata) for c in response.completions[:3]] == [
        (0, PROGRAM[0]), (4, PROGRAM[1]), (8, PROGRAM[2])]
    assert [(c.addr, c.wdata) for c in response.completions if c.we] == [
        (0x104, 5), (0x3C, 5), (0xFC, 5)]
    assert all(c.sel == 0xF for c in response.completions if c.we)
