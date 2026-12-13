"""Replay two pinned, real-core Wrapper Phase-0 model-free smoke jobs.

The historical RV-Bench checkout is disposable. Source repositories and the
Wrapper tool submodule must be present locally at their pinned revisions.
The report retains actual command records; it never upgrades smoke to ISA or
protocol qualification.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
RV_REV = "bc479527debe00bee704f16a86b2ae739114adad"
IBEX_REV = "19592a1fc7ba7e85427906cd4d86b8356b91a45d"
F03X_REV = "c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81"
TOOLS_REV = "38ce1b65630a002842b9cb462c6237f6acaea715"
MIN_MEM_KIB = 12 * 1024 * 1024
MIN_TMP_BYTES = 4 * 1024**3
TIMEOUT = 120


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True,
                                   timeout=30).strip()


def resources() -> dict[str, int]:
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    free = shutil.disk_usage("/tmp").free
    if available < MIN_MEM_KIB or free < MIN_TMP_BYTES:
        raise RuntimeError(f"resource gate: MemAvailable={available} KiB, /tmp free={free} bytes")
    return {"mem_available_kib": available, "tmp_free_bytes": free}


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bounded(argv: list[str], *, env: dict[str, str] | None = None) -> dict:
    start = time.monotonic()
    process = subprocess.Popen(argv, cwd=ROOT, env=env, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
    return {"argv": argv, "returncode": process.returncode, "timed_out": timed_out,
            "elapsed_s": round(time.monotonic() - start, 3),
            "stdout": stdout, "stderr_tail": stderr[-4000:]}


def install_ghdl_recorder(directory: Path, real: Path) -> tuple[Path, Path]:
    binary = directory / "bin"
    binary.mkdir()
    log = directory / "ghdl-argv.jsonl"
    shim = binary / "ghdl"
    shim.write_text(
        "#!" + sys.executable + "\n"
        "import json, os, sys\n"
        "with open(os.environ['P0A_GHDL_RECORD'], 'a') as stream:\n"
        "    stream.write(json.dumps({'argv': sys.argv, 'cwd': os.getcwd()}) + '\\n')\n"
        "os.execv(os.environ['P0A_REAL_GHDL'], [os.environ['P0A_REAL_GHDL'], *sys.argv[1:]])\n",
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return binary, log


def run_case(kind: str, argv: list[str], report_path: Path,
             *, env: dict[str, str] | None = None) -> dict:
    gate = resources()
    execution = bounded(argv, env=env)
    raw = json.loads(report_path.read_text()) if report_path.is_file() else None
    result = {
        "case": kind, "resource_gate": gate, "execution": execution,
        "raw_report_sha256": sha(report_path) if raw is not None else None,
        "raw_report": raw,
    }
    if raw is None:
        result["classification"] = "unavailable_no_report"
    elif kind == "ibex_sv":
        observed = raw.get("status") == "observed" and (raw.get("cli") or {}).get("result", {}).get("status") == "pass"
        result["classification"] = "executed_signature_smoke" if observed else "executed_failure"
    else:
        observed = raw.get("status") == "validation_pass" and (raw.get("cli") or {}).get("result", {}).get("status") == "pass"
        result["classification"] = "executed_signature_smoke" if observed else "executed_failure"
    return result


def profile(case: dict, memory_sha256: str) -> dict:
    """Summarize the executed boundary without inferring protocol correctness."""
    raw = case.get("raw_report") or {}
    cli = raw.get("cli") or {}
    result = cli.get("result") or {}
    if case["case"] == "ibex_sv":
        hashes = raw.get("after") or {}
        compile_argv = (raw.get("verilator") or {}).get("actual_argv")
        topology = "authored two_memory=true; actual role topology not proved here"
        wrapper_sha256 = hashes.get("wrapper_sha256")
        config_sha256 = hashes.get("config_sha256")
    else:
        hashes = raw.get("post_hashes") or {}
        compile_argv = case.get("ghdl_argv", [])
        topology = "authored two_memory=false and interface.memory_interface=Dual; actual role topology unresolved"
        wrapper_sha256 = hashes.get("overlay")
        config_sha256 = hashes.get("config")
    stdout = result.get("stdout_tail") or ""
    return {
        "selection": "selected_overlay",
        "hdl": "SystemVerilog" if case["case"] == "ibex_sv" else "VHDL-2008",
        "topology": topology,
        "protocol": "unclassified by signature smoke",
        "sink": {"signature_found": result.get("signature_found"),
                 "smoke_only": result.get("smoke_only"),
                 "directed_status": (result.get("directed_validation") or {}).get("status"),
                 "completed_wrong_final_state": False},
        "effective_commands": {"compile": compile_argv, "run": result.get("command")},
        "artifact_sha256": {"config": config_sha256, "selected_wrapper": wrapper_sha256,
                            "memory_image": memory_sha256,
                            "runtime_stdout_tail": hashlib.sha256(stdout.encode()).hexdigest(),
                            "raw_report": case.get("raw_report_sha256")},
        "failure_classification": "none_observed" if case["classification"] == "executed_signature_smoke"
        else "unclassified_failure",
    }


def run(rv_repo: Path, output: Path, resume_from: Path | None = None) -> dict:
    ibex_repo = rv_repo / "cores/ibex"
    f03x_repo = rv_repo / "cores/F03x"
    tools_repo = rv_repo / "tools/wrappers"
    if git(ibex_repo, "rev-parse", "HEAD") != IBEX_REV:
        raise RuntimeError("Ibex source revision differs from pinned corpus")
    if git(f03x_repo, "rev-parse", "HEAD") != F03X_REV:
        raise RuntimeError("F03x source revision differs from pinned corpus")
    if git(tools_repo, "rev-parse", "HEAD") != TOOLS_REV:
        raise RuntimeError("Wrapper tool submodule revision differs from pinned corpus")
    if git(rv_repo, "cat-file", "-t", RV_REV) != "commit":
        raise RuntimeError("historical RV-Bench commit unavailable")
    real_ghdl = Path(shutil.which("ghdl") or "")
    real_verilator = Path(shutil.which("verilator") or "")
    if not real_ghdl.is_file() or not real_verilator.is_file():
        raise RuntimeError("GHDL or Verilator unavailable")
    report = {"kind": "wrapper-p0a-executable-corpus/v1", "wrapper_revision": git(ROOT, "rev-parse", "HEAD"),
              "rv_bench_revision": RV_REV, "source_revisions": {"ibex": IBEX_REV, "F03x": F03X_REV},
              "tool_sha256": {"ghdl": sha(real_ghdl), "verilator": sha(real_verilator)},
              "cases": [], "qualification": "signature_smoke_only"}
    if resume_from is not None:
        previous = json.loads(resume_from.read_text())
        for key in ("kind", "wrapper_revision", "rv_bench_revision", "source_revisions", "tool_sha256"):
            if previous.get(key) != report[key]:
                raise RuntimeError(f"resume report {key} differs from current pins")
        passed = [case for case in previous.get("cases", [])
                  if case.get("case") == "ibex_sv" and case.get("classification") == "executed_signature_smoke"
                  and case.get("execution", {}).get("returncode") == 0]
        if len(passed) != 1:
            raise RuntimeError("resume report has no unique executed Ibex success")
        report["cases"].append(passed[0])
    with tempfile.TemporaryDirectory(prefix="p0a-executable-corpus-") as temp:
        scratch = Path(temp)
        rv = scratch / "rvbench"
        f03x = scratch / "f03x"
        git(rv_repo, "worktree", "add", "--detach", str(rv), RV_REV)
        try:
            # The existing F03x validator copies SOURCE and requires an
            # internal .git directory. A linked worktree has a .git file.
            subprocess.run(["git", "clone", "--quiet", "--local", "--no-hardlinks",
                            str(f03x_repo), str(f03x)], check=True, timeout=30)
            git(f03x, "checkout", "--quiet", "--detach", F03X_REV)
            try:
                (rv / "cores").mkdir(exist_ok=True)
                (rv / "cores/ibex").symlink_to(ibex_repo)
                (rv / "cores/F03x").symlink_to(f03x)
                (rv / "tools/wrappers").rmdir()
                (rv / "tools/wrappers").symlink_to(tools_repo)

                if resume_from is None:
                    ibex_raw = scratch / "ibex-raw.json"
                    ibex_argv = [sys.executable, str(ROOT / "scripts/p0c_ibex_validate_cli.py"),
                                 "--rv-bench-root", str(rv), "--report", str(ibex_raw)]
                    report["cases"].append(run_case("ibex_sv", ibex_argv, ibex_raw))

                f03 = load("p0a_f03x_source", ROOT / "scripts/p0c_f03x_model_free_validate.py")
                f03.DEFAULT_RV = rv
                f03.CONFIG = rv / "config/cores/F03x.json"
                f03.PATCH = rv / f03.PATCH_REL
                f03.OVERLAY = rv / "overlay/F03x/wrappers/F03x.vhd"
                f03.MEMORY = rv / "tools/wrappers/internal/memory.hex"
                f03.SOURCE = rv / "cores/F03x"
                f03.verify_pins()  # no HDL work on a mismatched input
                driver = scratch / "run-f03x.py"
                driver.write_text(
                    "import importlib.util, json, sys\n"
                    "from pathlib import Path\n"
                    f"p=Path({str(ROOT / 'scripts/p0c_f03x_model_free_validate.py')!r})\n"
                    "s=importlib.util.spec_from_file_location('f03', p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
                    f"rv=Path({str(rv)!r}); m.DEFAULT_RV=rv; m.CONFIG=rv/'config/cores/F03x.json'; m.PATCH=rv/m.PATCH_REL; m.OVERLAY=rv/'overlay/F03x/wrappers/F03x.vhd'; m.MEMORY=rv/'tools/wrappers/internal/memory.hex'; m.SOURCE=rv/'cores/F03x'\n"
                    "m.CLI_TIMEOUT_SECONDS=110; m.GHDL_COMMAND_TIMEOUT=100\n"
                    "result=m.run(Path(sys.argv[1])); print(json.dumps({'status':result['status']}))\n",
                    encoding="utf-8")
                bin_dir, command_log = install_ghdl_recorder(scratch, real_ghdl)
                env = os.environ.copy()
                env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
                env["P0A_GHDL_RECORD"] = str(command_log)
                env["P0A_REAL_GHDL"] = str(real_ghdl)
                f03_raw = scratch / "f03x-raw.json"
                f03_case = run_case("f03x_vhdl", [sys.executable, str(driver), str(f03_raw)], f03_raw, env=env)
                f03_case["ghdl_argv"] = [json.loads(line) for line in command_log.read_text().splitlines()] if command_log.exists() else []
                report["cases"].append(f03_case)
            finally:
                pass  # TemporaryDirectory owns the local clone.
        finally:
            git(rv_repo, "worktree", "remove", "--force", str(rv))
    memory_sha256 = sha(tools_repo / "internal/memory.hex")
    for case in report["cases"]:
        case["profile"] = profile(case, memory_sha256)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rv-bench-root", type=Path,
                        default=Path("/home/gabcro/Code/Processor_CI/RV-Bench"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--resume-from", type=Path,
                        help="reuse one pinned successful Ibex case without another compile")
    args = parser.parse_args()
    report = run(args.rv_bench_root.resolve(), args.report.resolve(),
                 args.resume_from.resolve() if args.resume_from else None)
    print(json.dumps({"cases": [(case["case"], case["classification"]) for case in report["cases"]],
                      "report": str(args.report.resolve())}))
    return 0 if all(case["classification"] == "executed_signature_smoke" for case in report["cases"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
