"""One pinned T02x run checking registered core response and later PC state."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import main
from core import hdl_process
from test_p2b_t02x_first_transactions import (CONFIG, IMAGE_SHA, PATCH, PATCH_SHA,
                                              ROOT, SAVED, SOURCE,
                                              old_wrapper_copy, sha,
                                              selected_pre_edge_values)


PATHS = (
    "verification_tb.dut.ptop.core_ack_mux",
    "verification_tb.dut.ptop.core_data_in_mux",
    "verification_tb.dut.ptop.data_mem_ack_mux",
    "verification_tb.dut.ptop.u_processor.instr_rvalid_i",
    "verification_tb.dut.ptop.u_processor.instr_rdata_i",
    "verification_tb.dut.ptop.u_processor.data_rvalid_i",
    "verification_tb.dut.ptop.u_processor.data_rdata_i",
    "verification_tb.dut.ptop.u_processor.pipe.instr_word_id_lat",
    "verification_tb.dut.ptop.u_processor.pc_if",
)

HISTORICAL_PUBLIC_WRAPPER_SHA = "83102974c8be33de526bf3c175f4da77b667f91f090abe800608a5477a81594c"
CURRENT_PUBLIC_WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"


def selected_post_edge_values(vcd: Path, times_ns: tuple[int, ...]) -> dict[int, dict[str, str]]:
    """Select exact source-bound paths after all VCD changes at each edge."""
    lines = vcd.read_text().splitlines()
    assert re.search(r"\$timescale\s+1 fs\s+\$end", "\n".join(lines[:30]))
    scope: list[str] = []
    names: dict[str, tuple[str, int]] = {}
    start = None
    for index, line in enumerate(lines):
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "$scope":
            scope.append(parts[2])
        elif parts[0] == "$upscope":
            scope.pop()
        elif parts[0] == "$var":
            name = ".".join((*scope, parts[4].split("[")[0]))
            assert name not in names, name
            names[name] = (parts[3], int(parts[2]))
        elif parts[0] == "$enddefinitions":
            start = index + 1
            break
    assert start is not None
    assert all(path in names for path in PATHS), [path for path in PATHS if path not in names]
    assert [names[path][1] for path in PATHS] == [1, 32, 1, 1, 32, 1, 32, 32, 32]
    wanted = {time_ns * 1_000_000: time_ns for time_ns in times_ns}
    state: dict[str, str] = {}
    selected: dict[int, dict[str, str]] = {}
    current_tick = None

    def finish_tick():
        if current_tick in wanted:
            selected[wanted[current_tick]] = {
                path: state.get(names[path][0], "x" * names[path][1])
                for path in PATHS
            }

    for line in lines[start:]:
        if line.startswith("#"):
            finish_tick()
            current_tick = int(line[1:])
        elif line.startswith("b"):
            parts = line.split()
            if len(parts) == 2:
                state[parts[1]] = parts[0][1:].lower()
        elif line and line[0] in "01xXzZ":
            state[line[1:]] = line[0].lower()
    finish_tick()
    assert set(selected) == set(times_ns), selected.keys()
    return selected


def first_failure(before: dict[int, dict[str, str]],
                  after: dict[int, dict[str, str]]) -> tuple[int, str] | None:
    checks = (
        (0, before[25], "verification_tb.dut.core_ack", "1"),
        (0, after[25], "verification_tb.dut.ptop.u_processor.instr_rvalid_i", "1"),
        (0, after[25], "verification_tb.dut.ptop.u_processor.instr_rdata_i", 0x00500593),
        (1, after[35], "verification_tb.dut.ptop.u_processor.pipe.instr_word_id_lat", 0x00500593),
        (2, after[55], "verification_tb.dut.ptop.u_processor.pc_if", 4),
        (3, before[155], "verification_tb.dut.data_mem_ack", "1"),
        (3, after[155], "verification_tb.dut.ptop.u_processor.data_rvalid_i", "1"),
        (3, after[155], "verification_tb.dut.ptop.u_processor.data_rdata_i", 0),
    )
    for index, row, path, expected in checks:
        bits = row[path]
        if not bits or set(bits) - set("01"):
            return index, f"{path} unknown: {bits}"
        actual = bits if isinstance(expected, str) else int(bits, 2)
        if actual != expected:
            return index, f"{path} = {actual!r}, expected {expected!r}"
    return None


def test_t02x_registered_response_and_next_pc_once():
    historical = json.loads((ROOT / "docs/p2b-t02x-public-held-bridge-2026-12-12.json").read_text())
    assert historical["wrapper_sha256"] == HISTORICAL_PUBLIC_WRAPPER_SHA
    assert sha(CONFIG) == "b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d"
    assert sha(PATCH) == PATCH_SHA
    assert sha(ROOT / "internal/memory.hex") == IMAGE_SHA
    for relative, digest in SAVED["selected_source_sha256"].items():
        assert sha(SOURCE / relative) == digest, relative
    memory = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert memory and int(memory.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    assert shutil.which("ghdl")

    with tempfile.TemporaryDirectory(prefix="p2b-t02x-response-", dir="/tmp") as scratch:
        root = Path(scratch)
        config = root / "config"
        config.mkdir()
        selected = json.loads(CONFIG.read_text())
        selected["patch"] = str(PATCH)
        selected["interface"]["t02x_readonly_instruction_opt_in"] = True
        selected_config = config / "T02x.json"
        selected_config.write_text(json.dumps(selected))
        assert sha(selected_config) == SAVED["config_sha256"]
        harness = root / "internal"
        shutil.copytree(ROOT / "internal", harness)
        tb = harness / "verification_tb.vhd"
        text = tb.read_text()
        assert text.count("        stop;\n      end if;") == 1
        text = text.replace("        stop;\n      end if;", "        null;\n      end if;", 1)
        timeout = ('      assert false\n        report "Timeout waiting for expected output"\n'
                   '        severity failure;')
        assert text.count(timeout) == 1
        text = text.replace(timeout,
                            '      report "T02X_RESPONSE_WINDOW_DONE" severity note;\n'
                            '      stop;', 1)
        tb.write_text(text)
        build = root / "build"
        output = root / "output"
        calls = []
        result = {}
        real_capture = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            completed = real_capture(argv, cwd, env=env, timeout=timeout)
            calls.append({"argv": list(map(str, argv)), "returncode": completed.returncode})
            return completed

        def validate(*args, **kwargs):
            wrapper = Path(args[3]) / "T02x.vhd"
            assert sha(wrapper) == CURRENT_PUBLIC_WRAPPER_SHA
            old_wrapper = old_wrapper_copy(root)
            assert kwargs["vhdl_generics"] == {"PIPELINED_WISHBONE": True}
            pipeline = next(Path(path) for path in args[1]
                            if path.endswith("RTL-Processing_Pipeline.vhd"))
            patched = pipeline.read_text()
            assert "if instr_rvalid_i = '1' then\n        instr_word_ID_lat <= instr_rdata_i;" in patched
            with mock.patch.object(hdl_process, "INTERNAL_DIR", str(harness)):
                observed = hdl_process.validate_wrapper_simulation(
                    cpu_name=args[0], files_list=args[1], include_flags=args[2],
                    output_dir=args[3], wrapper_path=old_wrapper, build_dir=build,
                    second_memory=kwargs["second_memory"], is_vhdl=kwargs["is_vhdl"],
                    extra_flags=kwargs["extra_flags"],
                    vhdl_generics=kwargs["vhdl_generics"], simulation_cycles=18,
                )
            result.update(observed)
            return observed

        with mock.patch.object(main, "simulate_to_check", side_effect=validate), \
                mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
            main.build_wrapper(
                config=str(config), processor="T02x", context=10, model="unused",
                processor_path=str(SOURCE), output=str(output), convert=False,
                format=False, ghdl_omit_verilator_latches=True,
                ghdl_pipelined_wishbone_generic=True,
                expected_wrapper_sha256=CURRENT_PUBLIC_WRAPPER_SHA,
            )
        assert [call["returncode"] for call in calls] == [0, 0, 0], calls
        assert result["status"] == "pass" and result["stage"] == "signature", result
        assert result["smoke_only"] and result["signature_found"]
        assert "Expected output reached at cycle 16" in result["stdout_tail"]
        assert "T02X_RESPONSE_WINDOW_DONE" in result["stdout_tail"]
        vcd = Path(result["vcd_path"])
        before = selected_pre_edge_values(vcd, (25, 155))
        after = selected_post_edge_values(vcd, (25, 35, 55, 155, 165))
        mismatch = first_failure(before, after)
        summary = {"first_failure": mismatch, "calls": calls,
                   "wrapper_sha256": sha(output / "T02x.vhd"),
                   "image_sha256": IMAGE_SHA, "harness_sha256": sha(tb),
                   "vcd_sha256": sha(vcd),
                   "scratch_bytes": sum(path.stat().st_size for path in root.rglob("*")
                                        if path.is_file()),
                   "core_valid_at_25": after[25][PATHS[3]],
                   "captured_word_at_35": after[35][PATHS[7]],
                   "pc_at_55": after[55][PATHS[8]],
                   "data_valid_at_155": after[155][PATHS[5]],
                   "data_word_at_155": after[155][PATHS[6]]}
        print(json.dumps(summary, sort_keys=True))
        assert mismatch is None, summary
