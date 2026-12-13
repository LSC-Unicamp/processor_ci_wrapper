"""One bounded four-event directed comparison of the SV and VHDL validators."""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import hdl_process  # noqa: E402
from core.directed_workload import WORKLOAD_ID  # noqa: E402
from core.vhdl_response_oracle import VhdlAckEvent  # noqa: E402


SV = ROOT / "tests/fixtures/directed_workload/processorci_top.sv"
VHDL = ROOT / "tests/fixtures/vhdl_response_parity/processorci_top.vhd"
MEMORY = ROOT / "internal/memory.hex"
PINS = {
    "sv_fixture": "0af290a5a53ffaab319a48b0ff6a0324e731f55be06f3a9431c1b42d4588c59a",
    "vhdl_fixture": "167a167327618feb215a604933595739a0da1dd1278d4179d8949986897b91ab",
    "memory_image": "5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec",
}
EXPECTED = (
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
)
FIELDS = ("we", "addr", "wdata", "rdata")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight() -> dict:
    paths = {"sv_fixture": SV, "vhdl_fixture": VHDL, "memory_image": MEMORY}
    found = {name: sha(path) for name, path in paths.items()}
    if found != PINS:
        raise RuntimeError(f"selected source pins changed: {found}")
    tools = {}
    for name in ("verilator", "ghdl"):
        selected = shutil.which(name)
        if not selected:
            raise RuntimeError(f"{name} unavailable")
        tool = Path(selected).resolve()
        tools[name] = {"path": str(tool), "sha256": sha(tool)}
    return {"selected_inputs": found, "tools": tools}


def gate() -> dict:
    available_kib = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                         if line.startswith("MemAvailable:"))
    free_bytes = shutil.disk_usage("/tmp").free
    if available_kib < 12 * 1024 * 1024 or free_bytes < 4 * 1024**3:
        raise RuntimeError(f"resource gate: {available_kib} KiB RAM, {free_bytes} /tmp bytes")
    return {"mem_available_kib": available_kib, "tmp_free_bytes": free_bytes}


def normalized(result: dict) -> list[dict]:
    evidence = result["directed_validation"]
    observed = evidence["observed_events"]
    responses = evidence["response_events"]
    if len(observed) != len(responses):
        raise ValueError("accepted and response counts differ")
    return [{field: (accepted[field] if field != "rdata" else response[field])
             for field in FIELDS}
            for accepted, response in zip(observed, responses)]


def first_mismatch(actual: list[dict], expected: list[dict]) -> int | None:
    for index, target in enumerate(expected):
        if index >= len(actual) or actual[index] != target:
            return index
    return len(expected) if len(actual) != len(expected) else None


def run_backend(name: str, wrapper: Path, build: Path, *, vhdl: bool) -> dict:
    launch = gate()
    calls = []
    original = hdl_process._run_capture

    def capture(argv, cwd, **kwargs):
        result = original(argv, cwd, **kwargs)
        calls.append({"argv": [str(part) for part in argv], "cwd": str(cwd),
                      "returncode": result.returncode, "stdout": result.stdout,
                      "stderr": result.stderr})
        return result

    options = {"is_vhdl": True, "vhdl_expected_ack_events": EXPECTED,
               "vhdl_final_write": (0xFC, 0xC0DEF00D)} if vhdl else {}
    start = time.monotonic()
    with mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
        result = hdl_process.validate_wrapper_simulation(
            f"p1d_{name}", [], [], wrapper_path=wrapper, build_dir=build,
            memory_file=MEMORY, simulation_cycles=40, timeout=120,
            directed_workload=WORKLOAD_ID, **options)
    elapsed = time.monotonic() - start
    artifacts = {str(path.relative_to(build)): {"sha256": sha(path), "bytes": path.stat().st_size}
                 for path in sorted(build.rglob("*")) if path.is_file() and
                 path.name in {"verification_top.sv", "verification_top.vhd",
                               "verification_tb.vhd", "vhdl_directed_ack_report.txt"}}
    return {"backend": name, "resource_gate": launch, "elapsed_seconds": round(elapsed, 3),
            "cumulative_child_peak_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "calls": calls, "result": result, "normalized_events": normalized(result),
            "artifacts": artifacts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    pins = preflight()
    if args.preflight:
        print(json.dumps(pins, sort_keys=True))
        return 0
    expected = [{key: getattr(event, key) for key in FIELDS} for event in EXPECTED]
    report = {"schema": "wrapper-p1d-cross-backend-directed/v1", "pins": pins,
              "expected_events": expected, "runs": [], "first_mismatch": None,
              "qualification": "synthetic_classic_four_event_only"}
    with tempfile.TemporaryDirectory(prefix="p1d-cross-backend-") as directory:
        root = Path(directory)
        for name, wrapper, vhdl in (("sv", SV, False), ("vhdl", VHDL, True)):
            report["runs"].append(run_backend(name, wrapper, root / name, vhdl=vhdl))
    for run in report["runs"]:
        result = run["result"]
        mismatch = first_mismatch(run["normalized_events"], expected)
        if result["status"] != "pass" or result["stage"] != "directed" or \
                result["smoke_only"] or result["directed_validation"]["status"] != "passed" or \
                mismatch is not None:
            report["first_mismatch"] = {"backend": run["backend"], "index": mismatch,
                                        "status": result["status"]}
            break
    if report["first_mismatch"] is None:
        mismatch = first_mismatch(report["runs"][0]["normalized_events"],
                                  report["runs"][1]["normalized_events"])
        if mismatch is not None:
            report["first_mismatch"] = {"backend": "cross_backend", "index": mismatch}
    report["status"] = "pass" if report["first_mismatch"] is None else "fail"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "first_mismatch": report["first_mismatch"],
                      "output": str(args.output)}))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
