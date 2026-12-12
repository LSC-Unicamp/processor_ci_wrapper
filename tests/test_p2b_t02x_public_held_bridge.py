"""Pinned public selected T02x instruction/data held-request requalification."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import main
from core import hdl_process
from core.t02x_held_bridge import (
    DATA_DECLARATIONS, DATA_LOGIC, INSTRUCTION_DECLARATIONS,
    INSTRUCTION_LOGIC, T02X_PORTS,
)
from test_p2b_t02x_bridge_candidate import (
    BRIDGE_DECLARATIONS, BRIDGE_LOGIC, _first_bridge_failure,
)
from test_p2b_t02x_dual_bridge_candidate import (
    DATA_DECLARATIONS as CANDIDATE_DATA_DECLARATIONS,
    DATA_LOGIC as CANDIDATE_DATA_LOGIC,
    _first_data_bridge_failure,
)
from test_p2b_t02x_delayed_read import (
    PATCH, PATCH_SHA, SAVED, SELECTED, SELECTED_SHA, SOURCE,
    _prepare_harness, sha,
)


ROOT = Path(__file__).resolve().parents[1]
RV_BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
PUBLIC_WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"


def _without_leading_comment(value: str) -> str:
    return "\n".join(line for line in value.splitlines()
                     if "-- Test-only" not in line and "-- One outstanding" not in line)


def _without_ack_low_rearm(logic: str, request: str, ack: str) -> str:
    grant = rf"{request} = '1' and {ack} = '0' and\n +rst_core"
    capture = f"if {request} = '1' and {ack} = '0' then"
    assert len(re.findall(grant, logic)) == 1 and logic.count(capture) == 1
    logic = re.sub(grant, f"{request} = '1' and rst_core", logic, count=1)
    return logic.replace(capture, f"if {request} = '1' then", 1)


def test_production_bridge_matches_measured_candidate_source():
    assert _without_leading_comment(INSTRUCTION_DECLARATIONS) == _without_leading_comment(BRIDGE_DECLARATIONS)
    assert _without_ack_low_rearm(INSTRUCTION_LOGIC, 't02x_req', 'core_ack') == BRIDGE_LOGIC
    assert _without_leading_comment(DATA_DECLARATIONS) == _without_leading_comment(CANDIDATE_DATA_DECLARATIONS)
    assert _without_ack_low_rearm(DATA_LOGIC, 't02x_data_req', 'data_mem_ack') == CANDIDATE_DATA_LOGIC
    assert len(T02X_PORTS) == 13 and len(set(T02X_PORTS.values())) == 13
    assert sha(RV_BENCH / "config/cores/T02x.json") == SELECTED_SHA
    assert (RV_BENCH / "config/cores/T02x.json").read_bytes() == SELECTED.read_bytes()


def test_public_saved_trace_replay():
    vcd = ROOT / "tests/fixtures/t02x_public_held_bridge.vcd"
    assert sha(vcd) == "b56ab33e164cdbb57225f9c411a2f683797bfe705772dc7949eb5f9dcb410021"
    with tempfile.TemporaryDirectory(prefix="t02x-public-replay-", dir="/tmp") as scratch:
        image = _prepare_harness(Path(scratch) / "internal")
        instruction_failure, instruction_events = _first_bridge_failure(
            vcd, image, include_terminal=True)
        data_failure, data_events = _first_data_bridge_failure(vcd, include_terminal=True)
    assert instruction_failure is None and data_failure is None
    assert len([tx for tx in instruction_events["transactions"] if tx.get("valid_ns")]) == 32
    assert [(tx["addr"], tx["we"], tx.get("ack_ns"), tx.get("valid_ns"))
            for tx in data_events] == [(0x3C, 1, 755, 765),
                                      (0x3C, 0, 1415, 1425),
                                      (0x40, 1, 2035, 2045)]


def test_selected_public_held_bridge_once():
    test_production_bridge_matches_measured_candidate_source()
    assert sha(PATCH) == PATCH_SHA
    for relative, digest in SAVED["selected_source_sha256"].items():
        assert sha(SOURCE / relative) == digest, relative
    available = int(re.search(r"^MemAvailable:\s+(\d+)",
                              Path("/proc/meminfo").read_text(), re.M).group(1))
    assert available * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    assert shutil.which("ghdl")
    with tempfile.TemporaryDirectory(prefix="t02x-public-held-", dir="/tmp") as scratch:
        root = Path(scratch)
        harness = root / "internal"
        image = _prepare_harness(harness)
        monitor = harness / "verification_tb.vhd"
        monitor_text = monitor.read_text()
        marker = '        report "Expected output reached at cycle " & integer\'image(cycle_count)\n          severity note;\n        stop;'
        assert monitor_text.count(marker) == 1
        monitor.write_text(monitor_text.replace(marker,
            marker.replace('        stop;', '        wait for 40 ns;\n        stop;'), 1))
        build = root / "build"
        output = root / "output"
        calls = []
        result = {}
        real_capture = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            completed = real_capture(argv, cwd, env=env, timeout=timeout)
            calls.append({"argv": list(map(str, argv)), "returncode": completed.returncode})
            raw_logs = os.environ.get("T02X_PUBLIC_BRIDGE_RAW_LOGS")
            if raw_logs:
                log_dir = Path(raw_logs)
                log_dir.mkdir(parents=True, exist_ok=True)
                index = len(calls)
                for stream in ("stdout", "stderr"):
                    data = getattr(completed, stream, None)
                    if data is not None:
                        target = log_dir / f"call-{index:02d}.{stream}"
                        if isinstance(data, bytes):
                            target.write_bytes(data)
                        else:
                            target.write_text(str(data))
            return completed

        def validate(*args, **kwargs):
            wrapper = Path(args[3]) / "T02x.vhd"
            assert sha(wrapper) == PUBLIC_WRAPPER_SHA
            assert kwargs["vhdl_generics"] == {"PIPELINED_WISHBONE": True}
            with mock.patch.object(hdl_process, "INTERNAL_DIR", str(harness)):
                observed = hdl_process.validate_wrapper_simulation(
                    cpu_name=args[0], files_list=args[1], include_flags=args[2],
                    output_dir=args[3], wrapper_path=wrapper, build_dir=build,
                    second_memory=kwargs["second_memory"], is_vhdl=kwargs["is_vhdl"],
                    extra_flags=kwargs["extra_flags"], vhdl_generics=kwargs["vhdl_generics"],
                    memory_file=image, simulation_cycles=260,
                )
            result.update(observed)
            return observed

        build_error = None
        with mock.patch.object(main, "simulate_to_check", side_effect=validate), \
                mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
            try:
                main.build_wrapper(config=str(RV_BENCH / "config/cores"),
                                   processor="T02x", context=10, model="unused",
                                   processor_path=str(SOURCE), output=str(output),
                                   convert=False, format=False,
                                   ghdl_omit_verilator_latches=True,
                                   ghdl_pipelined_wishbone_generic=True,
                                   expected_wrapper_sha256=PUBLIC_WRAPPER_SHA)
            except Exception as error:
                build_error = repr(error)
        vcd = build / "build/top.vcd"
        retained = os.environ.get("T02X_PUBLIC_BRIDGE_RETAIN_VCD")
        if retained and vcd.is_file():
            shutil.copy2(vcd, retained)
        if vcd.is_file():
            try:
                include_terminal = result.get("status") == "pass"
                instruction_failure, instruction_events = _first_bridge_failure(
                    vcd, image, include_terminal=include_terminal)
                data_failure, data_events = _first_data_bridge_failure(
                    vcd, include_terminal=include_terminal)
            except AssertionError as error:
                instruction_failure, data_failure = f"oracle parsing failed: {error!r}", None
                instruction_events, data_events = {}, []
        else:
            instruction_failure, data_failure = "no VCD produced", None
            instruction_events, data_events = {}, []
        summary = {
            "instruction_first_failure": instruction_failure,
            "data_first_failure": data_failure,
            "instruction_events": instruction_events,
            "data_events": data_events,
            "build_error": build_error, "status": result.get("status"),
            "stage": result.get("stage"), "reason": result.get("reason"),
            "calls": calls, "wrapper_sha256": sha(output / "T02x.vhd") if
            (output / "T02x.vhd").is_file() else None,
            "selected_config_sha256": SELECTED_SHA, "patch_sha256": sha(PATCH),
            "image_sha256": sha(image), "monitor_sha256": sha(monitor),
            "vcd_sha256": sha(vcd) if vcd.is_file() else None,
            "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        }
        evidence = os.environ.get("T02X_PUBLIC_BRIDGE_EVIDENCE")
        if evidence:
            Path(evidence).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        print(json.dumps(summary, sort_keys=True))
        assert [call["returncode"] for call in calls] == [0, 0, 0], summary
        assert build_error is None and summary["wrapper_sha256"] == PUBLIC_WRAPPER_SHA, summary
        assert instruction_failure is None and data_failure is None, summary
