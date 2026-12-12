"""One pinned T02x GHDL run with an independent two-event bus oracle."""

from __future__ import annotations

import hashlib
import gzip
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

import main
from core import hdl_process


ROOT = Path(__file__).resolve().parents[1]
RV = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
CONFIG = ROOT / "tests/fixtures/t02x_original_known_bad.json"
MIGRATED_SHA = "e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843"
SOURCE = RV / "cores/T02x"
PATCH = RV / "overlay/_repos/T02x/patches/T02x.patch"
SAVED = json.loads((ROOT / "docs/p2b-t02x-readonly-job-raw-2026-12-12.json").read_text())
WRAPPER_SHA = "66c7486db2f724b11fdbab73d97f360122a9850c809b58876ebd832b20a3b906"
HISTORICAL_PUBLIC_WRAPPER_SHA = "83102974c8be33de526bf3c175f4da77b667f91f090abe800608a5477a81594c"
CURRENT_PUBLIC_WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"
OLD_WRAPPER_FIXTURE = ROOT / "tests/fixtures/t02x_selected_old_wiring.vhd.gz"


def old_wrapper_copy(root: Path) -> Path:
    wrapper = root / "historical/T02x.vhd"
    wrapper.parent.mkdir(parents=True, exist_ok=True)
    wrapper.write_bytes(gzip.decompress(OLD_WRAPPER_FIXTURE.read_bytes()))
    assert sha(wrapper) == WRAPPER_SHA
    return wrapper


IMAGE_SHA = "5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec"
PATCH_SHA = "f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selected_pre_edge_values(vcd: Path, times_ns: tuple[int, ...]) -> dict[int, dict[str, str]]:
    """Read exact harness paths immediately before the named rising edges."""
    lines = vcd.read_text().splitlines()
    scope: list[str] = []
    paths: dict[str, tuple[str, int]] = {}
    first = None
    for index, line in enumerate(lines):
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "$scope":
            scope.append(parts[2])
        elif parts[0] == "$upscope":
            scope.pop()
        elif parts[0] == "$var":
            path = ".".join((*scope, parts[4].split("[")[0]))
            if path in paths:
                raise AssertionError(f"duplicate VCD declaration {path}")
            paths[path] = (parts[3], int(parts[2]))
        elif parts[0] == "$enddefinitions":
            first = index + 1
            break
    assert first is not None
    assert re.search(r"\$timescale\s+1 fs\s+\$end", "\n".join(lines[:first]))
    wanted = ("verification_tb.clk", "verification_tb.rst_n",
              "verification_tb.dut.core_cyc", "verification_tb.dut.core_stb",
              "verification_tb.dut.core_we", "verification_tb.dut.core_addr",
              "verification_tb.dut.core_data_in", "verification_tb.dut.core_ack",
              "verification_tb.dut.data_mem_cyc", "verification_tb.dut.data_mem_stb",
              "verification_tb.dut.data_mem_we", "verification_tb.dut.data_mem_addr",
              "verification_tb.dut.data_mem_data_out", "verification_tb.dut.data_mem_ack")
    assert all(name in paths for name in wanted), [name for name in wanted if name not in paths]
    state: dict[str, str] = {}
    selected: dict[int, dict[str, str]] = {}
    for line in lines[first:]:
        if line.startswith("#"):
            tick = int(line[1:])
            if tick in {time * 1_000_000 for time in times_ns}:
                selected[tick // 1_000_000] = {
                    name: state.get(paths[name][0], "x" * paths[name][1])
                    for name in wanted
                }
        elif line.startswith("b"):
            parts = line.split()
            if len(parts) == 2:
                state[parts[1]] = parts[0][1:].lower()
        elif line and line[0] in "01xXzZ":
            state[line[1:]] = line[0].lower()
    assert set(selected) == set(times_ns), selected.keys()
    return selected


def first_failure(rows: dict[int, dict[str, str]]) -> tuple[int, str] | None:
    """Compare the first fetch and first data write at the sampled ACK edge."""
    expected = (
        (25, {"core_cyc": "1", "core_stb": "1", "core_we": "0",
              "core_addr": 0, "core_data_in": 0x00500593, "core_ack": "1"}),
        (155, {"data_mem_cyc": "1", "data_mem_stb": "1", "data_mem_we": "1",
               "data_mem_addr": 0x3C, "data_mem_data_out": 5, "data_mem_ack": "1"}),
    )
    for index, (time_ns, values) in enumerate(expected):
        row = rows[time_ns]
        for signal, want in values.items():
            raw = row[f"verification_tb.dut.{signal}"]
            if any(bit not in "01" for bit in raw):
                return index, f"{signal} unknown at {time_ns} ns: {raw}"
            actual = raw if isinstance(want, str) else int(raw, 2)
            if actual != want:
                return index, f"{signal} at {time_ns} ns: {actual!r} != {want!r}"
    for time_ns in range(25, 155, 10):
        row = rows[time_ns]
        if all(row[f"verification_tb.dut.{name}"] == "1"
               for name in ("data_mem_cyc", "data_mem_stb", "data_mem_ack")):
            return 1, f"earlier data completion at {time_ns} ns"
    return None


def test_t02x_historical_and_current_wrapper_pins():
    historical = json.loads((ROOT / "docs/p2b-t02x-public-held-bridge-2026-12-12.json").read_text())
    current = json.loads((ROOT / "docs/p2b-t02x-ack-low-rearm-public-receipt.json").read_text())
    assert historical["wrapper_sha256"] == HISTORICAL_PUBLIC_WRAPPER_SHA
    assert current["wrapper_sha256"] == CURRENT_PUBLIC_WRAPPER_SHA
    assert HISTORICAL_PUBLIC_WRAPPER_SHA != CURRENT_PUBLIC_WRAPPER_SHA
    assert hashlib.sha256(gzip.decompress(OLD_WRAPPER_FIXTURE.read_bytes())).hexdigest() == WRAPPER_SHA


def test_pinned_t02x_first_fetch_and_data_write_once():
    historical = json.loads((ROOT / "docs/p2b-t02x-public-held-bridge-2026-12-12.json").read_text())
    assert historical["wrapper_sha256"] == HISTORICAL_PUBLIC_WRAPPER_SHA
    migrated_path = os.environ.get("T02X_MIGRATED_CONFIG")
    selected_input = Path(migrated_path) if migrated_path else CONFIG
    assert sha(selected_input) == (MIGRATED_SHA if migrated_path else
                                   "b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d")
    assert sha(PATCH) == PATCH_SHA
    assert sha(ROOT / "internal/memory.hex") == IMAGE_SHA
    raw = json.loads(selected_input.read_text())
    if migrated_path:
        assert raw["interface"]["t02x_readonly_instruction_opt_in"] is True
    assert len(raw["files"]) == 7
    assert set(raw["files"]) == set(SAVED["selected_source_sha256"])
    for relative, digest in SAVED["selected_source_sha256"].items():
        assert sha(SOURCE / relative) == digest, relative
    assert SAVED["selected_wrapper_sha256"] == WRAPPER_SHA
    memory = re.search(r"^MemAvailable:\s+(\d+)",
                       Path("/proc/meminfo").read_text(), re.M)
    assert memory
    available = int(memory.group(1))
    assert available * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    assert shutil.which("ghdl")

    with tempfile.TemporaryDirectory(prefix="p2b-t02x-directed-", dir="/tmp") as scratch:
        root = Path(scratch)
        config = root / "config"
        config.mkdir()
        selected = json.loads(selected_input.read_text())
        selected["patch"] = str(PATCH)
        if not migrated_path:
            selected["interface"]["t02x_readonly_instruction_opt_in"] = True
        selected_config = config / "T02x.json"
        selected_config.write_text(json.dumps(selected))
        assert sha(selected_config) == SAVED["config_sha256"]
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
            observed = hdl_process.validate_wrapper_simulation(
                cpu_name=args[0], files_list=args[1], include_flags=args[2],
                output_dir=args[3], wrapper_path=old_wrapper, build_dir=build,
                second_memory=kwargs["second_memory"], is_vhdl=kwargs["is_vhdl"],
                extra_flags=kwargs["extra_flags"],
                vhdl_generics=kwargs["vhdl_generics"],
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
        times_ns = tuple(range(25, 156, 10))
        rows = selected_pre_edge_values(Path(result["vcd_path"]), times_ns)
        assert all(rows[time_ns]["verification_tb.clk"] == "0" for time_ns in times_ns)
        assert all(rows[time_ns]["verification_tb.rst_n"] == "1" for time_ns in times_ns)
        mismatch = first_failure(rows)
        assert mismatch is None, mismatch
        scratch_bytes = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
        print(json.dumps({"accepted_first_fetch_ns": 25, "accepted_first_data_ns": 155,
                          "first_failure": mismatch, "calls": calls,
                          "wrapper_sha256": sha(output / "T02x.vhd"),
                          "image_sha256": IMAGE_SHA, "scratch_bytes": scratch_bytes},
                         sort_keys=True))
