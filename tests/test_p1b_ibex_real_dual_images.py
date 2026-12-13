"""Pinned real Ibex CORE/DATA image distinction through the accepted overlay."""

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

from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
SOURCE = BENCH / "cores/ibex"
CONFIG = BENCH / "config/cores/ibex.json"
OVERLAY = ROOT / "tests/fixtures/p1b_ibex_original_overlay.sv"
JOB = ROOT / "docs/cfg02-wrapper-ibex-main-actual-job.json"
PINS = {
    CONFIG: "4bd90ca5fcb2b824fa41ce89616d113f8dcf261daa4e0c873edca06c55b12216",
    OVERLAY: "795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021",
    JOB: "0ca9bbd2779c4f5856c30bb1e8c1292ff49be1ebabb33e9e3a0e2978569226b4",
    SOURCE / "rtl/ibex_top.sv": "4ac2430fa4467bf9be66afc90465240c216f36d0158ec6d0f7064bb36d9a200e",
    ROOT / "internal/memory.sv": "eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a",
    ROOT / "internal/verification_top.sv": "3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb",
    ROOT / "internal/soc_main.cpp": "335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d",
    Path("/usr/bin/verilator"): "d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9",
}
SOURCE_REVISION = "19592a1fc7ba7e85427906cd4d86b8356b91a45d"
PROGRAM = (0x00002103, 0x02202E23, 0x0000006F)  # LW x2,0(x0); SW x2,0x3c(x0); JAL
DATA_PLAN = ((False, 0, 5), (True, 0x3C, 5))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight() -> tuple[list[str], list[str], dict[str, str]]:
    for path, expected in PINS.items():
        assert sha(path) == expected, path
    revision = subprocess.check_output(
        ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip()
    assert revision == SOURCE_REVISION
    assert not subprocess.check_output(
        ["git", "-C", str(SOURCE), "ls-files", "-m"], text=True).strip()
    config = json.loads(CONFIG.read_text())
    job = json.loads(JOB.read_text())
    assert config["two_memory"] is True and config["top_module"] == "ibex_top"
    assert job["source_revision"] == SOURCE_REVISION
    assert job["config_sha256"] == PINS[CONFIG]
    assert job["overlay_sha256"] == PINS[OVERLAY]
    selected = job["selected_compile_sources"]
    assert len(selected) == len(set(selected)) == 65
    assert all((SOURCE / path).is_file() for path in selected)
    source_hashes = {path: sha(SOURCE / path) for path in selected}
    top = (SOURCE / "rtl/ibex_top.sv").read_text()
    for name in ("instr_req_o", "instr_gnt_i", "instr_rvalid_i", "instr_addr_o",
                 "data_req_o", "data_gnt_i", "data_rvalid_i", "data_addr_o",
                 "data_we_o", "data_be_o", "data_wdata_o"):
        assert re.search(rf"\b{name}\b", top)
    wrapper = OVERLAY.read_text()
    for association in (".instr_req_o            (core_cyc)",
                        ".instr_addr_o           (core_addr)",
                        ".data_req_o             (data_mem_cyc)",
                        ".data_addr_o            (data_mem_addr)",
                        ".data_be_o              (data_mem_sel)"):
        assert wrapper.count(association) == 1
    # The accepted overlay is a valid preprocessor-selected Dual declaration,
    # but the current raw-text admission guard cannot parse the final port
    # before `endif. Record this boundary; the runtime below selects the same
    # two independent harness arrays without claiming public admission.
    with pytest.raises(ValueError, match="input data_mem_ack"):
        hdl_process._require_sv_validation_backing_roles(OVERLAY, True)
    includes = [f"-I{SOURCE}"] + [f"-I{SOURCE / name}" for name in config["include_dirs"]]
    return [str(SOURCE / path) for path in selected], includes, source_hashes


def test_ibex_dual_source_and_image_plan():
    preflight()
    assert PROGRAM == (0x00002103, 0x02202E23, 0x0000006F)
    assert PROGRAM[0] != 5  # same byte address has different CORE/DATA image words


@pytest.mark.skipif(os.environ.get("RUN_P1B_IBEX_DUAL") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_ibex_real_dual_images(tmp_path: Path):
    sources, includes, source_hashes = preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_IBEX_DUAL_ROOT", str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    core_image = root / "core.hex"
    data_image = root / "data.hex"
    core_image.write_text("".join(f"{word:08x}\n" for word in PROGRAM))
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
                      "stdout_sha256": sha(root / f"call-{index}.stdout"),
                      "stderr_sha256": sha(root / f"call-{index}.stderr")})
        return result

    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
         mock.patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
        outcome = hdl_process.validate_wrapper_simulation(
            "ibex", sources, includes, extra_flags=["-DPIPELINED_WISHBONE"],
            wrapper_path=OVERLAY, config_path=CONFIG,
            build_dir=root / "build", memory_file=core_image,
            data_memory_file=data_image, simulation_cycles=500, timeout=120,
            second_memory=True)
    stdout = (root / "call-2.stdout").read_text() if len(calls) == 2 else ""
    response = monitor(stdout)
    # The legacy C++ harness emits accepted events only for its selected DATA
    # role in a Dual run. Reconcile that role with its own independent edge
    # stream; retain the full two-port monitor for CORE/DATA classification.
    data_trace = "\n".join(line for line in stdout.splitlines()
                           if line.startswith(("WB_EDGE:data_mem,",
                                               "ACCEPTED_EVENT:data_mem,")))
    accepted = reconcile_accepted(data_trace)
    core_fetches = [(c.addr, c.rdata) for c in response.completions
                    if c.port == "core" and not c.we]
    data_events = [(c.we, c.addr, c.wdata if c.we else c.rdata)
                   for c in response.completions if c.port == "data_mem"]
    receipt = {"foundation": "3d1e575", "pins": {str(p): sha(p) for p in PINS},
               "source_revision": SOURCE_REVISION,
               "source_hashes": source_hashes,
               "core_image_sha256": sha(core_image), "data_image_sha256": sha(data_image),
               "calls": calls, "outcome": outcome,
               "monitor": {**asdict(response),
                           "completions": [asdict(c) for c in response.completions]},
               "data_reconciliation": asdict(accepted),
               "core_fetches": core_fetches, "data_events": data_events,
               "expected_data_events": DATA_PLAN,
               "first_data_mismatch": {"index": 1,
                   "expected": DATA_PLAN[1],
                   "observed": data_events[1] if len(data_events) > 1 else None},
               "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file())}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert len(calls) == 2 and all(c["returncode"] == 0 for c in calls)
    assert outcome["status"] == "pass" and outcome["smoke_only"] is True
    assert response.status == accepted.status == "pass"
    assert (0, PROGRAM[0]) in core_fetches
    assert data_events == [(False, 0, 5), (False, 0, 5),
                           (True, 0x3C, 5), (True, 0x3C, 5)]
    assert data_events[1] != DATA_PLAN[1]  # first one-response mismatch
    assert [(c.addr, c.wdata, c.sel) for c in response.completions if c.we] == [
        (0x3C, 5, 0xF), (0x3C, 5, 0xF)]
