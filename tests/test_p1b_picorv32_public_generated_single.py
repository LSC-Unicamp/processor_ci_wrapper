"""Source-pinned public PicoRV32 Single generation and masked effect."""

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
from core.make_wrapper import generate_instance
from core.wishbone_response_monitor import monitor, reconcile_accepted
import test_p1b_picorv32_native_single as native


ROOT = Path(__file__).resolve().parents[1]
SELECTED = ROOT / "tests/fixtures/p1b_picorv32_generated_single.json"
GENERATED_SHA = "0425077c586313fa2a5e7060c3bf417074e673142169153dbeb6f4ce3b1b25ca"
PINS = {
    native.CORE: native.PINS[native.CORE],
    native.CONFIG: native.PINS[native.CONFIG],
    SELECTED: "b4e7c0822694a6e535ce46e2e7756512bd76ba6b584fb2b9e5d327d25d994469",
    ROOT / "main.py": "0161052aa1796d7fdebaff2215e405cec23ac34d0f34684a4fc93b94f5b1e4da",
    ROOT / "core/make_wrapper.py": "dc13c8a08874b27a6cdfca28edeeb9dd3b9e041cf880f83d61e021390045b127",
    ROOT / "core/hdl_process.py": "52b217f1de9d261701a71fd844cc5501454f65dcb1682d0a652181f90cbe6f1e",
    ROOT / "templates/wrapper_sv.j2": "dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e",
    ROOT / "internal/verification_top.sv": native.PINS[ROOT / "internal/verification_top.sv"],
    ROOT / "internal/memory.sv": native.PINS[ROOT / "internal/memory.sv"],
    ROOT / "internal/soc_main.cpp": native.PINS[ROOT / "internal/soc_main.cpp"],
    Path("/usr/bin/verilator"): native.PINS[Path("/usr/bin/verilator")],
}

# The code at 0x100 loads 5. SB changes only byte zero of the nonzero word at
# 0x104; LW and LBU then distinguish the whole-word and byte views. Signature
# remains 5; a separate 0xfc store/readback preserves the complete masked word.
PROGRAM = (0x10000093, 0x0000A103, 0x00208223, 0x0040A183,
           0x0040C203, 0x02402E23, 0x0E302E23, 0x0FC02283, 0x0000006F)
MASKED_WORD = 0xAABBCC05
DATA_PLAN = ((False, 0x100, 5, 0x0),
             (True, 0x104, 0x05050505, 0x1),
             (False, 0x104, MASKED_WORD, 0x0),
             (False, 0x104, MASKED_WORD, 0x0),
             (True, 0x3C, 5, 0xF),
             (True, 0xFC, MASKED_WORD, 0xF),
             (False, 0xFC, MASKED_WORD, 0x0))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight():
    for path, digest in PINS.items():
        assert sha(path) == digest, path
    assert subprocess.check_output(
        ["git", "-C", str(native.CORE.parent), "rev-parse", "HEAD"],
        text=True).strip() == "87c89acc18994c8cf9a2311e871818e87d304568"
    assert not subprocess.check_output(
        ["git", "-C", str(native.CORE.parent), "ls-files", "-m"],
        text=True).strip()
    baseline = json.loads(native.CONFIG.read_text())
    selected = json.loads(SELECTED.read_text())
    assert selected == {**baseline, "top_module": "picorv32_wb",
                        "clock_port": "wb_clk_i",
                        "simulation_use_preprocessed": True,
                        "interface": {"bus_type": "Wishbone", "memory_interface": "Single"},
                        "connections": {
                            "core_cyc": "wbm_cyc_o", "core_stb": "wbm_stb_o",
                            "core_we": "wbm_we_o", "core_sel": "wbm_sel_o",
                            "core_addr": "wbm_adr_o", "core_data_out": "wbm_dat_o",
                            "core_data_in": "wbm_dat_i", "core_ack": "wbm_ack_i"}}
    top = (ROOT / "internal/verification_top.sv").read_text()
    assert top.count(") Memory (") == 1 and top.count(") SecondMemory (") == 1
    assert "`ifdef ENABLE_SECOND_MEMORY\n// Instância da segunda memória" in top
    return {str(path): sha(path) for path in PINS}


def image_text() -> str:
    words = list(PROGRAM) + [0] * (0x100 // 4 - len(PROGRAM)) + [5, 0xAABBCC00]
    assert len(words) == 66
    return "".join(f"{word:08x}\n" for word in words)


def generated_associations(candidate: Path):
    text = candidate.read_text()
    for port, signal in (("wb_rst_i", "rst_core"),
                         ("wb_clk_i", "clk_core"),
                         ("wbm_adr_o", "core_addr"),
                         ("wbm_dat_o", "core_data_out"),
                         ("wbm_dat_i", "_core_data_in"),
                         ("wbm_we_o", "core_we"),
                         ("wbm_sel_o", "core_sel"),
                         ("wbm_stb_o", "core_stb"),
                         ("wbm_ack_i", "_core_ack"),
                         ("wbm_cyc_o", "core_cyc")):
        assert len(re.findall(rf"\.{port}\s*\(\s*{signal}\s*\)", text)) == 1, port
    assert text.count("picorv32_wb Processor (") == 1
    assert "`define ENABLE_SECOND_MEMORY" not in text
    hdl_process._require_sv_validation_backing_roles(candidate, False)
    digest = sha(candidate)
    assert digest == GENERATED_SHA
    return digest


def public_build(root: Path, validator):
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (root / "output").mkdir(exist_ok=True)
    shutil.copyfile(SELECTED, config_dir / "picorv32.json")
    with mock.patch.object(main, "BUILD_DIR", str(root / "preprocess")), \
         mock.patch.object(hdl_process, "BUILD_DIR", str(root / "preprocess")), \
         mock.patch.object(main, "simulate_to_check", side_effect=validator):
        main.build_wrapper(str(config_dir), "picorv32", 12, "unused",
                           str(native.CORE.parent), str(root / "output"),
                           False, False, strict_mapping=True)
    return root / "output/picorv32.sv"


def test_port_comment_does_not_hide_reset_input_direction():
    header = "module cpu(output logic done, // Wishbone interface\n input logic wb_rst_i);"
    instance, _, _ = generate_instance(header, {})
    assert ".wb_rst_i (rst_core)" in instance


def test_public_generated_single_source_and_reset(tmp_path: Path):
    preflight()
    selected_calls = []

    def inspect(cpu_name, files_list, include_flags, output_dir, **kwargs):
        assert cpu_name == "picorv32" and files_list == [str(tmp_path / "preprocess/picorv32_processed.sv")]
        assert kwargs["second_memory"] is False
        candidate = Path(output_dir) / "picorv32.sv"
        selected_calls.append(generated_associations(candidate))
        return True

    candidate = public_build(tmp_path, inspect)
    assert selected_calls == [sha(candidate)]
    assert image_text().splitlines()[64:66] == ["00000005", "aabbcc00"]


@pytest.mark.skipif(os.environ.get("RUN_P1B_PICO_PUBLIC_SINGLE") != "1",
                    reason="requires coordinated Wrapper simulator slot")
def test_public_generated_single_masked_effect(tmp_path: Path):
    pins = preflight()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    root = Path(os.environ.get("P1B_PICO_PUBLIC_SINGLE_ROOT", str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    image = root / "single.hex"
    image.write_text(image_text())
    calls = []
    selected = []
    original = hdl_process._run_capture

    def capture(cmd, cwd, env=None, timeout=None):
        start = time.monotonic()
        result = original(cmd, cwd, env=env, timeout=timeout)
        number = len(calls) + 1
        (root / f"call-{number}.stdout").write_text(result.stdout)
        (root / f"call-{number}.stderr").write_text(result.stderr)
        calls.append({"argv": [str(item) for item in cmd], "cwd": str(cwd),
                      "timeout": timeout, "returncode": result.returncode,
                      "elapsed_seconds": round(time.monotonic() - start, 3),
                      "stdout_sha256": sha(root / f"call-{number}.stdout"),
                      "stderr_sha256": sha(root / f"call-{number}.stderr")})
        return result

    def validate_selected(cpu_name, files_list, include_flags, output_dir, **kwargs):
        assert cpu_name == "picorv32" and files_list == [str(root / "preprocess/picorv32_processed.sv")]
        assert kwargs["second_memory"] is False
        candidate = Path(output_dir) / "picorv32.sv"
        digest = generated_associations(candidate)
        selected.append({"candidate_sha256": digest, "second_memory": False,
                         "processed_sha256": sha(Path(files_list[0]))})
        outcome = hdl_process.validate_wrapper_simulation(
            cpu_name, files_list, include_flags, wrapper_path=candidate,
            config_path=root / "config/picorv32.json", build_dir=root / "build",
            memory_file=image, simulation_cycles=500, timeout=120,
            second_memory=False, validation_backing="single_shared")
        selected[-1]["outcome"] = outcome
        if outcome["status"] != "pass":
            raise AssertionError(f"Selected Pico validator: {outcome['status']} {outcome['reason']}")
        return True

    try:
        with mock.patch.object(hdl_process, "_run_capture", side_effect=capture), \
             mock.patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
            candidate = public_build(root, validate_selected)
    finally:
        stdout = (root / "call-2.stdout").read_text() if len(calls) >= 2 else ""
        response = monitor(stdout)
        accepted = reconcile_accepted(stdout)
        addresses = {address for _, address, _, _ in DATA_PLAN}
        observed = [(c.we, c.addr, c.wdata if c.we else c.rdata, c.sel)
                    for c in response.completions if c.addr in addresses]
        receipt = {"foundation": "f1a4921", "pins": pins,
                   "selected_config_sha256": sha(root / "config/picorv32.json"),
                   "image_sha256": sha(image), "program": [f"{word:08x}" for word in PROGRAM],
                   "calls": calls, "selected": selected,
                   "monitor": asdict(response), "accepted": asdict(accepted),
                   "expected_data_events": DATA_PLAN, "observed_data_events": observed,
                   "promoted_sha256": sha(root / "output/picorv32.sv")
                   if (root / "output/picorv32.sv").is_file() else None,
                   "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file())}
        (root / "checkpoint.json").write_text(json.dumps(receipt, indent=2) + "\n")
    assert len(calls) == 2 and all(call["returncode"] == 0 for call in calls)
    assert not any("-DENABLE_SECOND_MEMORY" in arg for arg in calls[0]["argv"])
    assert len(selected) == 1 and selected[0]["outcome"]["status"] == "pass"
    assert sha(candidate) == selected[0]["candidate_sha256"]
    assert response.status == accepted.status == "pass"
    assert observed == list(DATA_PLAN)
    assert observed[1][2] & 0xFF == 5 and observed[1][3] == 0x1
    assert observed[2][2] == 0xAABBCC05  # untouched upper lanes survived SB
    assert [(c.addr, c.rdata) for c in response.completions[:3]] == [
        (0, PROGRAM[0]), (4, PROGRAM[1]), (8, PROGRAM[2])]
