"""One pinned historical CV32E40S signature/ACT capture in disposable builds."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parents[1]
BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
TESTS = Path("/home/gabcro/Code/Processor_CI/processor_ci_tests")
CORE = BENCH / "cores/cv32e40s"
CONFIG = BENCH / "config/cores/cv32e40s.json"
PACKAGE = TESTS / "build/act4-cv32e40s/packages/I-addi-00.json"
INTERNAL = BENCH / "tools/wrappers/internal"
REPORT = HERE / "docs/p0-cv32e40s-historical-pair-2026-12-10.json"
PINS = {
    "rv_bench_revision": "bc479527debe00bee704f16a86b2ae739114adad",
    "core_revision": "9d9cae78b01a11458953133d1173c61933a2ba86",
    "config_sha256": "a494b346757a8834116ec4548cc584734f462cbf8d72202b780000f569c799d8",
    "historical_wrapper_sha256": "94a9c545600a457515ffde1de363e211899ce08f241d5621146a3a8f39caed84",
    "act_package_sha256": "0b3d677cebd54bf713769a3483589a54300a36567c73f8ed4dbb43a4c1e2a4ec",
    "smoke_memory_sha256": "5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def revision(path: Path) -> str:
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()


def verify() -> bytes:
    actual = {
        "rv_bench_revision": revision(BENCH),
        "core_revision": revision(CORE),
        "config_sha256": digest(CONFIG.read_bytes()),
        "act_package_sha256": digest(PACKAGE.read_bytes()),
        "smoke_memory_sha256": digest((INTERNAL / "memory.hex").read_bytes()),
    }
    historical = subprocess.check_output(
        ["git", "-C", str(BENCH), "show", "cb4378a^:overlay/cv32e40s/wrappers/cv32e40s.sv"]
    )
    actual["historical_wrapper_sha256"] = digest(historical)
    mismatches = {key: {"expected": value, "actual": actual[key]}
                  for key, value in PINS.items() if actual[key] != value}
    if mismatches:
        raise RuntimeError(f"pinned input mismatch: {mismatches}")
    return historical


def setup_validator(work: Path):
    module = types.ModuleType("core")
    module.__path__ = [str(BENCH / "tools/wrappers/core")]
    module.BUILD_DIR = str(work / "build")
    module.INTERNAL_DIR = str(work / "internal")
    sys.modules["core"] = module
    sys.path.insert(0, str(BENCH / "tools/wrappers"))
    from core import hdl_process
    commands = []
    original = hdl_process._run_capture

    def recorded(cmd, cwd, env=None, timeout=None):
        entry = {"argv": [str(part) for part in cmd], "cwd": str(cwd),
                 "timeout_seconds": timeout}
        commands.append(entry)
        started = time.monotonic()
        result = original(cmd, cwd, env=env, timeout=timeout)
        entry["elapsed_seconds"] = round(time.monotonic() - started, 3)
        entry["returncode"] = result.returncode
        return result

    hdl_process._run_capture = recorded
    return hdl_process, commands


def run_validator(hdl_process, commands, work: Path, wrapper: Path,
                  *, cycles: int, memory_file: Path | None = None) -> dict:
    config = json.loads(CONFIG.read_text())
    files = [str(CORE / name) for name in (config.get("sim_files") or config["files"])]
    includes = [f"-I{CORE}"] + [f"-I{CORE / name}" for name in config["include_dirs"]]
    result = hdl_process.validate_wrapper_simulation(
        "cv32e40s", files, includes, wrapper_path=wrapper, config_path=CONFIG,
        second_memory=True, build_dir=work / "build", simulation_cycles=cycles,
        trace_all_transactions=True, timeout=300, memory_file=memory_file)
    return {"status": result["status"], "stage": result["stage"],
            "reason": result["reason"], "stdout_tail": result["stdout_tail"],
            "stderr_tail": result["stderr_tail"], "commands": list(commands),
            "runtime_half_cycle_budget": cycles}


def main() -> int:
    report = {"schema": "p0-cv32e40s-historical-pair/v1", "pins": PINS,
              "executing_wrapper_repo_revision": revision(HERE),
              "signature": {"status": "unavailable"},
              "act_i_addi": {"status": "not_run"}, "pair_status": "unavailable",
              "claim": "One historical candidate only; no ISA, M1, or causal closure.",
              "remaining_criterion": "A precise first architecturally failing ACT instruction and response-level trace are not recorded; one candidate does not meet the two-case P1-C/M1 condition."}
    exit_code = 0
    try:
        historical = verify()
        report["pins_verified"] = True
        report["tool"] = subprocess.check_output(["verilator", "--version"], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="p0-cv32e40s-historical-") as temp:
            work = Path(temp)
            shutil.copytree(INTERNAL, work / "internal")
            wrapper = work / "cv32e40s.sv"
            wrapper.write_bytes(historical)
            smoke_program = (work / "internal/memory.hex").read_bytes()
            if digest(smoke_program) != PINS["smoke_memory_sha256"]:
                raise RuntimeError("copied smoke memory differs from pinned source")
            report["signature_program"] = {
                "source": "RV-Bench tools/wrappers/internal/memory.hex",
                "sha256": digest(smoke_program),
                "memory_profile": "RV-Bench two independent 4096-byte Memory instances; instruction image in first, empty second",
                "expected_bus_write": {"address": "0x0000003c", "data": "0x00000005"},
            }
            hdl_process, commands = setup_validator(work)
            smoke = run_validator(hdl_process, commands, work, wrapper, cycles=4000)
            report["signature"] = smoke
            if smoke["status"] != "pass":
                return 0

            # The ACT harness is copied and patched only inside the temporary tree.
            sys.path.insert(0, str(TESTS / "tools"))
            sys.path.insert(0, str(TESTS))
            from run_act4_cv32e40s_rtl import MAIN_CPP, MEMORY_BYTES
            from riscv_test_runner.core.package import initial_memory, outcome

            package = json.loads(PACKAGE.read_text())
            if package["test_source"] != "ACT4" or package["test_id"] != "I-addi-00" or package["entry"] != 0:
                raise RuntimeError("unexpected ACT package metadata")
            memory = initial_memory(package, supported_isa={"rv32i", "rv32im"})
            high = max(memory) + 1
            status_addr = package["oracle"]["address"]
            if high > MEMORY_BYTES or status_addr + 8 > MEMORY_BYTES:
                raise RuntimeError("ACT image exceeds 512 KiB profile")
            words = [int.from_bytes(bytes(memory.get(addr + offset, 0) for offset in range(4)), "little")
                     for addr in range(0, MEMORY_BYTES, 4)]
            image = "".join(f"{word:08x}\n" for word in words).encode()
            (work / "internal/memory.hex").write_bytes(image)
            top_path = work / "internal/verification_top.sv"
            top = top_path.read_text()
            if top.count(".MEMORY_SIZE (4096)") != 2 or top.count('.MEMORY_FILE ("")') != 1:
                raise RuntimeError("private ACT memory patch markers changed")
            top = top.replace(".MEMORY_SIZE (4096)", f".MEMORY_SIZE ({MEMORY_BYTES})")
            top = top.replace('.MEMORY_FILE ("")', '.MEMORY_FILE ("processor_ci_connector/internal/memory.hex")')
            if top.count("output logic [31:0] data_in") != 1:
                raise RuntimeError("private ACT monitor marker changed")
            top = top.replace("output logic [31:0] data_in", "output logic [31:0] data_in,\n    output logic instr_req_mon,\n    output logic [31:0] instr_addr_mon,\n    output logic [31:0] core_pc_mon")
            top = top.replace("endmodule", "assign instr_req_mon = core_cyc && core_stb;\nassign instr_addr_mon = core_addr;\nassign core_pc_mon = ptop.Processor.pc_if;\nendmodule")
            top_path.write_text(top)
            (work / "internal/soc_main.cpp").write_text(MAIN_CPP.replace("TARGET_ADDR", str(status_addr)))
            hdl_process.EXPECTED_SIGNATURE = (status_addr, 1)
            commands.clear()
            act = run_validator(hdl_process, commands, work, wrapper, cycles=2000000,
                                memory_file=work / "internal/memory.hex")
            observed = None
            for line in act["stdout_tail"].splitlines():
                fields = line.split(",")
                if len(fields) == 3 and fields[0] == f"0x{status_addr:08X}":
                    observed = int(fields[1], 16)
            classified = "INCONCLUSIVE"
            if observed is not None:
                observed_memory = dict(memory)
                for offset, byte in enumerate(observed.to_bytes(4, "little")):
                    observed_memory[status_addr + offset] = byte
                classified = outcome(package, observed_memory, stopped=True)
            first_store = ("DATA:W,00008360,00000000,80" in act["stdout_tail"]
                           and "RESULT:TIMEOUT IF=33 DATA=1 LAST_PC=00041114" in act["stdout_tail"])
            act.update({"program": {"package_sha256": PINS["act_package_sha256"],
                                    "memory_image_sha256": digest(image),
                                    "load_high_address": high,
                                    "memory_profile": "two independent 524288-byte Memory instances, both initialized with ACT image"},
                        "tohost_address": status_addr, "tohost_expected": 1,
                        "tohost_observed": observed, "classified_outcome": classified,
                        "first_observable_stall": (
                            "First data operation is store request W address 0x00008360, data 0x00000000 at C++ half-cycle 80; no later data operation or tohost write before 2,000,000 half-cycle timeout. Exact instruction and first architecturally differing result are unavailable."
                            if first_store and observed is None else "unavailable"),
                        "accepted_completed_bus_vicinity": (
                            "The memory model drives ack_o=cyc_i&&stb_i, so the store is granted while its request is asserted. Historical wrapper data_rvalid_q is gated by !data_mem_we and cannot report a completion response for this write. This completion conclusion uses the pinned RTL; the C++ trace prints request activity only."
                            if first_store else "unavailable")})
            report["act_i_addi"] = act
            report["pair_status"] = ("no_failure_pair" if act["status"] == "pass" and observed == 1
                                     else "partial_failure_evidence")
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["pair_status"] = "error"
        exit_code = 1
    finally:
        REPORT.write_text(json.dumps(report, indent=2) + "\n")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
