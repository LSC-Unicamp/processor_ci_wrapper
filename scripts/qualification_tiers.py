"""Run local Wrapper qualification tiers in isolated artifact roots.

Hosted CI is deferred. Each invocation is explicit and keeps its raw result;
it never promotes a wrapper or changes an archived evidence receipt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QUICK = (
    "tests/test_contract_json.py", "tests/test_interface_plan.py",
    "tests/test_neutral_input.py", "tests/test_flat_compatibility.py",
    "tests/test_p3_workflow_initial.py", "tests/test_p5_integration_report.py",
)
PROTOCOL = ("tests/test_p6_current_protocol_fixtures.py",)
TIMEOUT = {"quick": 180, "protocol": 300, "core": 1200, "broad": 1800}
MAX_PROCESS_MEMORY = 4 * 1024**3


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_tree_digest() -> tuple[str, int]:
    selected = []
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).split(b"\0")
    for raw in tracked:
        if not raw:
            continue
        name = os.fsdecode(raw)
        if name == "main.py" or name.split("/", 1)[0] in {
                "core", "scripts", "internal", "templates", "tests", "schemas", "contracts"}:
            selected.append((name, sha(ROOT / name)))
    digest = hashlib.sha256(json.dumps(selected, separators=(",", ":")).encode()).hexdigest()
    return digest, len(selected)


def process_limits(tier: str) -> None:
    resource.setrlimit(resource.RLIMIT_AS, (MAX_PROCESS_MEMORY, MAX_PROCESS_MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (TIMEOUT[tier], TIMEOUT[tier]))


def run_step(argv: list[str], tier: str, env: dict[str, str]) -> tuple[int, str, str]:
    process = subprocess.Popen(argv, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, start_new_session=True,
                               preexec_fn=lambda: process_limits(tier))
    try:
        stdout, stderr = process.communicate(timeout=TIMEOUT[tier])
        return process.returncode, stdout, stderr
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        return 124, stdout, stderr


def preflight(tier: str) -> None:
    if tier == "quick":
        return
    match = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    if not match or int(match.group(1)) * 1024 < 12 * 1024**3:
        raise RuntimeError("qualification requires 12 GiB MemAvailable before simulator launch")
    if shutil.disk_usage("/tmp").free < 4 * 1024**3:
        raise RuntimeError("qualification requires 4 GiB free in /tmp before simulator launch")


def commands(tier: str, output: Path) -> list[list[str]]:
    python = sys.executable
    if tier == "quick":
        return [[python, "-m", "pytest", "-q", *QUICK]]
    if tier == "protocol":
        return [[python, "-m", "pytest", "-q", *PROTOCOL]]
    if tier == "core":
        return [
            [python, "-m", "scripts.pico_wiring_matrix", "--run-root",
             str(output / "pico"), "--output", str(output / "pico.json")],
            [python, "-m", "scripts.neorv32_wiring_matrix", "--run-root",
             str(output / "neorv32"), "--output", str(output / "neorv32.json")],
        ]
    return [[python, "-m", "pytest", "-q", "tests"]]


def run_tier(tier: str, output: Path) -> dict:
    if output.exists():
        raise ValueError(f"artifact root already exists: {output}")
    preflight(tier)
    output.mkdir(parents=True)
    inputs = (QUICK if tier == "quick" else PROTOCOL if tier == "protocol" else
              ("scripts/pico_wiring_matrix.py", "scripts/neorv32_wiring_matrix.py")
              if tier == "core" else ("tests/conftest.py",))
    pins = {name: sha(ROOT / name) for name in inputs}
    pins["scripts/qualification_tiers.py"] = sha(Path(__file__))
    tree_digest, tree_count = source_tree_digest()
    tools = {"python": sys.executable}
    if tier in {"protocol", "core", "broad"}:
        for name in ("verilator", "ghdl"):
            path = shutil.which(name)
            if path is None:
                raise RuntimeError(f"{tier} qualification tier requires {name}")
            tools[name] = path
    tool_hashes = {name: sha(Path(path)) for name, path in tools.items()}
    key = hashlib.sha256(json.dumps({"tier": tier, "inputs": pins,
                                     "source_tree_sha256": tree_digest,
                                     "tool_sha256": tool_hashes},
                                 sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    report = {"schema": "wrapper-phase6-local-tier/v1", "tier": tier,
              "input_sha256": pins, "source_tree_sha256": tree_digest,
              "source_tree_file_count": tree_count, "tool_sha256": tool_hashes,
              "max_process_memory_bytes": MAX_PROCESS_MEMORY,
              "max_process_cpu_seconds": TIMEOUT[tier],
              "wall_timeout_s": TIMEOUT[tier], "cache_key": key, "steps": []}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    env = os.environ.copy()
    env["MAKEFLAGS"] = "-j1"
    for index, argv in enumerate(commands(tier, output)):
        preflight(tier)
        started = time.monotonic()
        before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        code, stdout, stderr = run_step(argv, tier, env)
        (output / f"step-{index}.stdout.txt").write_text(stdout)
        (output / f"step-{index}.stderr.txt").write_text(stderr)
        row = {"argv": argv, "returncode": code,
               "elapsed_s": round(time.monotonic() - started, 3),
               "peak_child_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
               "previous_peak_child_rss_kib": before,
               "artifact_bytes": sum(path.stat().st_size for path in output.rglob("*")
                                     if path.is_file()),
               "stdout_sha256": sha(output / f"step-{index}.stdout.txt"),
               "stderr_sha256": sha(output / f"step-{index}.stderr.txt")}
        report["steps"].append(row)
        report["status"] = "pass" if code == 0 else "fail"
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        if code != 0:
            break
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tier", choices=("quick", "protocol", "core", "broad"))
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--list", action="store_true", help="print planned argv without running")
    args = parser.parse_args()
    if args.list:
        print(json.dumps(commands(args.tier, args.artifact_root), indent=2))
        return 0
    report = run_tier(args.tier, args.artifact_root)
    print(json.dumps({"tier": args.tier, "status": report["status"],
                      "report": str(args.artifact_root / "report.json")}, sort_keys=True))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
