"""One pinned real PicoRV32 Single strict-runtime feasibility check."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from core import hdl_process
from core.per_test_validation import TestCase as ValidationCase, run_per_test_validation
from core.wishbone_response_monitor import monitor, reconcile_accepted
import test_p1b_picorv32_native_single as pico


def test_selected_strict_source():
    pico.preflight()
    assert pico.DATA_PLAN[0] == (False, 0x100, 5)


@pytest.mark.skipif(os.environ.get("RUN_P1D_STRICT_PICO") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_real_strict_pico_single(tmp_path: Path):
    pins = pico.preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1D_STRICT_PICO_ROOT", str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    image = root / "single.hex"
    image.write_text(pico.image_text())
    calls = []
    original = hdl_process._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        started = time.monotonic()
        outcome = original(argv, cwd, env=env, timeout=timeout)
        number = len(calls) + 1
        stdout_path = root / f"call-{number}.stdout"
        stderr_path = root / f"call-{number}.stderr"
        stdout_path.write_text(outcome.stdout)
        stderr_path.write_text(outcome.stderr)
        calls.append({"argv": [str(item) for item in argv], "cwd": str(cwd),
                      "returncode": outcome.returncode, "timeout": timeout,
                      "elapsed_seconds": round(time.monotonic() - started, 3),
                      "stdout_sha256": hashlib.sha256(stdout_path.read_bytes()).hexdigest(),
                      "stderr_sha256": hashlib.sha256(stderr_path.read_bytes()).hexdigest()})
        return outcome

    case = ValidationCase("pico_strict_single", image, 500, 120,
                          directed_workload="p1d-pico-strict-single")
    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
         mock.patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
        result = run_per_test_validation(
            (case,), cpu_name="picorv32", files_list=[str(pico.CORE)],
            include_flags=[], wrapper_path=pico.WRAPPER, config_path=pico.CONFIG,
            build_dir=root / "builds", second_memory=False,
            validation_backing="single_shared", simulation_mode="strict",
            report_path=root / "per_case_report.json")["pico_strict_single"]
    stdout = (root / f"call-{len(calls)}.stdout").read_text() if calls else ""
    response = monitor(stdout) if result["status"] == "pass" else None
    accepted = reconcile_accepted(stdout) if result["status"] == "pass" else None
    receipt = {"pins": pins, "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
               "calls": calls, "result": result,
               "response_status": response.status if response else None,
               "accepted_status": accepted.status if accepted else None,
               "observed_data": pico.data_events(response.completions) if response else None,
               "report_sha256": hashlib.sha256((root / "per_case_report.json").read_bytes()).hexdigest()}
    (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert len(calls) == 1 and calls[0]["returncode"] == 1
    assert "--no-assert" not in calls[0]["argv"] and "-Wno-fatal" not in calls[0]["argv"]
    assert result["status"] == "compile_error" and result["stage"] == "compile"
    assert result["reason"].startswith("%Warning-DECLFILENAME:")
    assert response is None and accepted is None
