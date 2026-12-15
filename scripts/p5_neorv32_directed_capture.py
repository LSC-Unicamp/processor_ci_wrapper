"""Capture the accepted NEORV32 T09 response profile under a neutral job.

This opt-in command reuses the existing P1-C program and ACK oracle. It does
not choose an ISA workload or change the normal Wrapper validation command.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import resource
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.hdl_process import capture_validation_commands
from core.inputs.neutral_input import resolve_wrapper_inputs, wrapper_validation_stage
from core.neorv32_record_binding import SOURCES
from core.neutral_validation import plan_neutral_validation, snapshot_include_dirs
from core.validation.per_test_validation import TestCase, run_per_test_validation
from core.validation_report import from_legacy_result
from core.vhdl_response_oracle import VhdlAckEvent


SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32")
CONFIG = ROOT / "tests/fixtures/p5_neorv32_directed/neorv32.json"
WRAPPER = ROOT / "tests/fixtures/p4c_neorv32_selected_wrapper.vhd"
ACK_PLAN = (VhdlAckEvent(False, 0, 0, 5, 0),
            VhdlAckEvent(True, 0x3C, 5, 0, 0))


def _sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"selected file is unavailable: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _retain(source: Path, destination: Path) -> dict[str, str]:
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    destination = destination.with_name(f"{destination.stem}-{digest[:12]}{destination.suffix}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.read_bytes() != raw:
            raise ValueError(f"retained artifact differs: {destination}")
    else:
        with destination.open("xb") as stream:
            stream.write(raw)
    return {"path": str(destination.resolve(strict=True)), "sha256": digest}


def capture(output: Path, build_root: Path) -> dict:
    if output.exists() or build_root.exists():
        raise ValueError("refusing to replace a receipt or reuse a build root")
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    if (available is None or int(available.group(1)) < 12 * 1024 * 1024 or
            shutil.disk_usage("/tmp").free < 4 * 1024**3):
        raise RuntimeError("Wrapper simulator resource gate failed")
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    revision = subprocess.check_output(
        ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip()
    ghdl_version = subprocess.check_output(["ghdl", "--version"], text=True).splitlines()[0]
    match = re.search(r"\b\d+\.\d+(?:\.\d+)?\b", ghdl_version)
    if match is None:
        raise ValueError("GHDL version is unavailable")
    binary_name = shutil.which("ghdl")
    if binary_name is None:
        raise ValueError("GHDL executable is unavailable")
    binary = Path(binary_name).resolve(strict=True)
    implementation_paths = (
        ROOT / "core/hdl_process.py", ROOT / "core/validation/per_test_validation.py",
        ROOT / "core/neutral_validation.py", Path(__file__).resolve())
    job, _ = resolve_wrapper_inputs(
        CONFIG, stage=wrapper_validation_stage(CONFIG), source_root=SOURCE,
        source_revision=revision, catalog=None, defaults={}, frontend="ghdl",
        frontend_version=match.group())
    inputs, neutral = plan_neutral_validation(job, source_root=SOURCE, wrapper=WRAPPER)
    selected_sources = [str(SOURCE / path) for path, _ in SOURCES]
    if (inputs["rtl_file"] != selected_sources or inputs["simulation_cycles"] != 2000 or
            inputs["timeout"] != 120 or inputs["second_memory"] is not True or
            inputs["vhdl_work_library"] != "neorv32" or inputs["vhdl_standard"] != "08" or
            _sha(WRAPPER) != "64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c"):
        raise ValueError("neutral job differs from the accepted T09 profile")
    if (_sha(Path(inputs["memory_file"])) !=
            "18b8d34bd31a7373d782b24f7cfbb18006830efef0840c0bccca8a0954f7c11d" or
            _sha(Path(inputs["data_memory_file"])) !=
            "676c70f4e9eb3437b20f7711cb2b3692f0a7f986015e09462564e885aa3e1433"):
        raise ValueError("selected T09 image differs")
    selected_pins = {path: _sha(path) for path in
                     (CONFIG, WRAPPER, Path(inputs["memory_file"]),
                      Path(inputs["data_memory_file"]), binary, *implementation_paths)}
    for relative, expected in SOURCES:
        path = SOURCE / relative
        if _sha(path) != expected:
            raise ValueError(f"accepted T09 source changed: {relative}")
        selected_pins[path] = expected
    build_root.mkdir(parents=True)
    case = TestCase("t09_split", inputs["memory_file"], 2000, 120,
                    data_memory_file=inputs["data_memory_file"],
                    directed_workload="p1c-neorv32-t09-split",
                    vhdl_expected_ack_events=ACK_PLAN,
                    vhdl_final_write=(0x3C, 5),
                    vhdl_completion_on_signature=True)
    with capture_validation_commands() as commands:
        result = run_per_test_validation(
            (case,), cpu_name="neorv32", files_list=selected_sources,
            include_flags=[], extra_flags=inputs["extra_flag"] or [],
            wrapper_path=WRAPPER, config_path=CONFIG, build_dir=build_root / "builds",
            second_memory=True, validation_backing="dual_separate",
            is_vhdl=True, simulation_mode=inputs["simulation_mode"],
            vhdl_work_library="neorv32", vhdl_standard="08",
            vhdl_source_libraries=inputs["vhdl_source_library"],
            report_path=build_root / "per_case_report.json")["t09_split"]
    batch = json.loads((build_root / "per_case_report.json").read_bytes())
    if any(_sha(path) != expected for path, expected in selected_pins.items()):
        raise ValueError("selected input changed during capture")
    if snapshot_include_dirs(neutral["include_dirs"]) != neutral["include_tree"]:
        raise ValueError("selected include tree changed during capture")
    if subprocess.check_output(["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip() != revision:
        raise ValueError("source revision changed during capture")
    neutral.update({
        "config": {"path": str(CONFIG), "sha256": selected_pins[CONFIG]},
        "frontend_executable": {"path": str(binary),
                                "sha256": selected_pins[binary],
                                "version": ghdl_version},
        "commands": commands,
        "implementation": [{"path": str(path), "sha256": _sha(path)} for path in
                           implementation_paths],
        "defaults": None,
    })
    artifact_root = output.parent / "evidence/p5"
    artifacts = {
        "ack_report": _retain(
            build_root / "builds/t09_split/vhdl_directed_ack_report.txt",
            artifact_root / "neorv32-t09-ack-report.txt"),
        "waveform": _retain(
            build_root / "builds/t09_split/build/top.vcd",
            artifact_root / "neorv32-t09-waveform.vcd"),
        "per_test_report": _retain(
            build_root / "per_case_report.json",
            artifact_root / "neorv32-t09-per-test.json"),
    }
    saved = dict(result, neutral_job=neutral, per_test_validation=batch,
                 phase5_artifacts=artifacts,
                 phase5_capture={"started_at": started_at,
                                 "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                 "selected_pin_count": len(selected_pins)},
                 phase5_profile={"test_id": "t09_split", "source_profile": "p1c-neorv32-t09-split",
                                 "validation_backing": "dual_separate",
                                 "expected_ack_events": [
                                     {"we": event.we, "addr": event.addr, "wdata": event.wdata,
                                      "rdata": event.rdata} for event in ACK_PLAN],
                                 "completion_rule": "signature_write_after_two_checked_acks"},
                 capture_resources={"peak_child_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                                    "scratch_bytes": sum(path.stat().st_size for path in build_root.rglob("*")
                                                         if path.is_file())})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        json.dump(saved, stream, indent=2, sort_keys=True)
        stream.write("\n")
    if (from_legacy_result(result).status_level != "directed" or
            batch["first_failure"] is not None or len(commands) != 4 or
            any(row["returncode"] != 0 for row in commands)):
        raise RuntimeError(f"directed capture failed; receipt retained at {output}")
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--build-root", type=Path, required=True)
    args = parser.parse_args()
    saved = capture(args.output, args.build_root)
    print(json.dumps({"status": from_legacy_result(saved).status_level,
                      "effective_job_digest": saved["neutral_job"]["effective_job_digest"],
                      "output": str(args.output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
