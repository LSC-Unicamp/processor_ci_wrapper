"""Pinned test-only T02x instruction and data capture/hold admission."""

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
from test_p2b_t02x_bridge_candidate import (
    BRIDGE_DECLARATIONS, _first_bridge_failure, candidate_wrapper,
)
from test_p2b_t02x_delayed_read import (
    PATCH, PATCH_SHA, ROOT, SAVED, SELECTED, SELECTED_SHA, SOURCE,
    WRAPPER_SHA, _prepare_harness, sha,
)
from test_p2b_t02x_trace_alignment import _known, _rows
from test_p2b_t02x_first_transactions import old_wrapper_copy

HISTORICAL_PUBLIC_WRAPPER_SHA = "83102974c8be33de526bf3c175f4da77b667f91f090abe800608a5477a81594c"
CURRENT_PUBLIC_WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"


DATA_DECLARATIONS = """  -- Test-only data grant, held request and delayed response.
  type t02x_data_state_t is (data_idle, data_wait_ack, data_response);
  signal t02x_data_state : t02x_data_state_t := data_idle;
  signal t02x_data_req, t02x_data_grant, t02x_data_valid : std_logic;
  signal t02x_data_we, t02x_held_we : std_logic;
  signal t02x_data_be, t02x_held_be : std_logic_vector(3 downto 0);
  signal t02x_data_addr, t02x_held_data_addr : std_logic_vector(31 downto 0);
  signal t02x_data_wdata, t02x_held_wdata : std_logic_vector(31 downto 0);
  signal t02x_data_response_word : std_logic_vector(31 downto 0);
"""

DATA_LOGIC = """  t02x_data_grant <= '1' when t02x_data_state = data_idle and
                                 t02x_data_req = '1' and rst_core = '0' else '0';
  data_mem_cyc <= '1' when t02x_data_state = data_wait_ack else '0';
  data_mem_we <= t02x_held_we;
  data_mem_sel <= t02x_held_be;
  data_mem_addr <= t02x_held_data_addr;
  data_mem_data_out <= t02x_held_wdata;
  t02x_data_valid <= '1' when t02x_data_state = data_response else '0';

  process(clk_core, rst_core)
  begin
    if rst_core = '1' then
      t02x_data_state <= data_idle;
      t02x_held_we <= '0';
      t02x_held_be <= (others => '0');
      t02x_held_data_addr <= (others => '0');
      t02x_held_wdata <= (others => '0');
      t02x_data_response_word <= (others => '0');
    elsif rising_edge(clk_core) then
      case t02x_data_state is
        when data_idle =>
          if t02x_data_req = '1' then
            t02x_held_we <= t02x_data_we;
            t02x_held_be <= t02x_data_be;
            t02x_held_data_addr <= t02x_data_addr;
            t02x_held_wdata <= t02x_data_wdata;
            t02x_data_state <= data_wait_ack;
          end if;
        when data_wait_ack =>
          if data_mem_ack = '1' then
            t02x_data_response_word <= data_mem_data_in;
            t02x_data_state <= data_response;
          end if;
        when data_response =>
          t02x_data_state <= data_idle;
      end case;
    end if;
  end process;
"""


def dual_candidate_wrapper(original: str) -> str:
    text = candidate_wrapper(original)
    assert text.count(BRIDGE_DECLARATIONS) == 1
    text = text.replace(BRIDGE_DECLARATIONS,
                        BRIDGE_DECLARATIONS + DATA_DECLARATIONS, 1)
    assert text.count("  clk_core <= sys_clk;") == 1
    text = text.replace("  clk_core <= sys_clk;",
                        DATA_LOGIC + "\n  clk_core <= sys_clk;", 1)
    connections = (
        ("data_req_o          => data_mem_cyc,", "data_req_o          => t02x_data_req,"),
        ("data_gnt_i          => (data_mem_cyc),", "data_gnt_i          => t02x_data_grant,"),
        ("data_rvalid_i       => data_mem_ack_mux,", "data_rvalid_i       => t02x_data_valid,"),
        ("data_we_o           => data_mem_we,", "data_we_o           => t02x_data_we,"),
        ("data_be_o           => data_mem_sel,", "data_be_o           => t02x_data_be,"),
        ("data_addr_o         => data_mem_addr,", "data_addr_o         => t02x_data_addr,"),
        ("data_wdata_o        => data_mem_data_out,", "data_wdata_o        => t02x_data_wdata,"),
        ("data_rdata_i        => data_mem_data_in_mux,",
         "data_rdata_i        => t02x_data_response_word,"),
    )
    for old, new in connections:
        assert text.count(old) == 1, old
        text = text.replace(old, new, 1)
    return text


def _first_data_bridge_failure(vcd: Path, *, include_terminal: bool = False
                               ) -> tuple[str | None, list[dict]]:
    names = {
        "grant": "verification_tb.dut.ptop.t02x_data_grant",
        "valid": "verification_tb.dut.ptop.t02x_data_valid",
        "we": "verification_tb.dut.ptop.t02x_data_we",
        "be": "verification_tb.dut.ptop.t02x_data_be",
        "addr": "verification_tb.dut.ptop.t02x_data_addr",
        "wdata": "verification_tb.dut.ptop.t02x_data_wdata",
        "response": "verification_tb.dut.ptop.t02x_data_response_word",
        "cyc": "verification_tb.dut.ptop.data_mem_cyc",
        "stb": "verification_tb.dut.ptop.data_mem_stb",
        "bus_we": "verification_tb.dut.ptop.data_mem_we",
        "bus_be": "verification_tb.dut.ptop.data_mem_sel",
        "bus_addr": "verification_tb.dut.ptop.data_mem_addr",
        "bus_wdata": "verification_tb.dut.ptop.data_mem_data_out",
        "ack": "verification_tb.dut.ptop.data_mem_ack",
    }
    last_tick = max(int(line[1:]) for line in vcd.read_text().splitlines()
                    if line.startswith("#"))
    terminal_ns = last_tick // 1_000_000
    if not include_terminal:
        terminal_ns -= 10
    times = tuple(range(25, min(terminal_ns, 2595) + 1, 10))
    before, _ = _rows(vcd, times, names)
    transactions: list[dict] = []
    outstanding = None
    for t in times:
        row = before[t]
        if _known(row["grant"]) == 1:
            if outstanding is not None:
                return "overlapping data grant", transactions
            outstanding = {
                "grant_ns": t,
                "we": _known(row["we"]), "be": _known(row["be"]),
                "addr": _known(row["addr"]), "wdata": _known(row["wdata"]),
                "bus_edges": 0, "ack_ns": None,
            }
            transactions.append(outstanding)
        if _known(row["cyc"]) == 1:
            if outstanding is None or _known(row["stb"]) != 1:
                return "data Wishbone launch without pending grant", transactions
            actual = tuple(_known(row[name]) for name in
                           ("bus_we", "bus_be", "bus_addr", "bus_wdata"))
            expected = tuple(outstanding[name] for name in ("we", "be", "addr", "wdata"))
            if actual != expected:
                return "captured data request fields changed before ACK", transactions
            outstanding["bus_edges"] += 1
        if _known(row["ack"]) == 1:
            if outstanding is None or _known(row["cyc"]) != 1:
                return "unqualified data ACK", transactions
            if outstanding["ack_ns"] is not None:
                return "duplicate data ACK", transactions
            outstanding["ack_ns"] = t
        if _known(row["valid"]) == 1:
            if outstanding is None or outstanding["ack_ns"] is None:
                return "data response without ACK", transactions
            if outstanding["ack_ns"] >= t:
                return "data response not after ACK", transactions
            if outstanding["we"] == 0 and outstanding["bus_edges"] < 2:
                return "data read request not held until delayed ACK", transactions
            if outstanding["we"] == 0 and outstanding["addr"] == 0x3C and \
                    _known(row["response"]) != 5:
                return "loaded response data mismatch", transactions
            outstanding["valid_ns"] = t
            outstanding = None
    if not any(tx["we"] == 1 and tx["addr"] == 0x3C and tx["wdata"] == 5
               for tx in transactions):
        return "initial store was not accepted", transactions
    if not any(tx["we"] == 0 and tx["addr"] == 0x3C and tx.get("valid_ns")
               for tx in transactions):
        return "delayed load did not complete", transactions
    if not any(tx["we"] == 1 and tx["addr"] == 0x40 and tx["wdata"] == 5
               for tx in transactions):
        return "final load-derived store was not accepted", transactions
    if outstanding is not None:
        return "final data response not observed", transactions
    return None, transactions


def test_saved_dual_bridge_trace_replay():
    vcd = Path(__file__).resolve().parent / "fixtures/t02x_dual_bridge_candidate.vcd"
    assert sha(vcd) == "47c0a64288cbc1f2f890a0d2ae547cb273d7ea79ac8a6b842b92183d402ff07a"
    with tempfile.TemporaryDirectory(prefix="t02x-dual-replay-", dir="/tmp") as scratch:
        image = _prepare_harness(Path(scratch) / "internal")
        instruction_failure, instruction_events = _first_bridge_failure(
            vcd, image, include_terminal=True)
        data_failure, data_events = _first_data_bridge_failure(vcd, include_terminal=True)
    assert instruction_failure is None
    assert data_failure is None
    assert len([tx for tx in instruction_events["transactions"] if tx.get("valid_ns")]) == 32
    assert [(tx["addr"], tx["we"], tx.get("ack_ns"), tx.get("valid_ns"))
            for tx in data_events] == [(0x3C, 1, 755, 765),
                                      (0x3C, 0, 1415, 1425),
                                      (0x40, 1, 2035, 2045)]


def test_test_only_dual_bridge_against_held_request_sink_once():
    historical = json.loads((ROOT / "docs/p2b-t02x-public-held-bridge-2026-12-12.json").read_text())
    assert historical["wrapper_sha256"] == HISTORICAL_PUBLIC_WRAPPER_SHA
    assert sha(SELECTED) == SELECTED_SHA
    assert sha(PATCH) == PATCH_SHA
    for relative, digest in SAVED["selected_source_sha256"].items():
        assert sha(SOURCE / relative) == digest, relative
    available = int(re.search(r"^MemAvailable:\s+(\d+)",
                              Path("/proc/meminfo").read_text(), re.M).group(1))
    assert available * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    assert shutil.which("ghdl")
    with tempfile.TemporaryDirectory(prefix="t02x-dual-bridge-", dir="/tmp") as scratch:
        root = Path(scratch)
        config = root / "bench/config/cores"
        config.mkdir(parents=True)
        (config / "T02x.json").write_bytes(SELECTED.read_bytes())
        patch = root / "bench" / json.loads(SELECTED.read_text())["patch"]
        patch.parent.mkdir(parents=True)
        patch.write_bytes(PATCH.read_bytes())
        harness = root / "internal"
        image = _prepare_harness(harness)
        # Keep the monitor alive beyond its first observed signature so the
        # final write ACK and core response can be checked independently.
        monitor = harness / "verification_tb.vhd"
        monitor_text = monitor.read_text()
        stop_marker = '        report "Expected output reached at cycle " & integer\'image(cycle_count)\n          severity note;\n        stop;'
        assert monitor_text.count(stop_marker) == 1
        monitor.write_text(monitor_text.replace(stop_marker,
            stop_marker.replace('        stop;', '        wait for 40 ns;\n        stop;'), 1))
        build = root / "build"
        output = root / "output"
        calls = []
        result = {}
        real_capture = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            completed = real_capture(argv, cwd, env=env, timeout=timeout)
            calls.append({"argv": list(map(str, argv)), "returncode": completed.returncode})
            raw_logs = os.environ.get("T02X_DUAL_BRIDGE_RAW_LOGS")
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
            assert sha(wrapper) == CURRENT_PUBLIC_WRAPPER_SHA
            candidate = root / "candidate/T02x.vhd"
            candidate.parent.mkdir(parents=True)
            candidate.write_text(dual_candidate_wrapper(old_wrapper_copy(root).read_text()))
            with mock.patch.object(hdl_process, "INTERNAL_DIR", str(harness)):
                observed = hdl_process.validate_wrapper_simulation(
                    cpu_name=args[0], files_list=args[1], include_flags=args[2],
                    output_dir=args[3], wrapper_path=candidate, build_dir=build,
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
                main.build_wrapper(config=str(config), processor="T02x", context=10,
                                   model="unused", processor_path=str(SOURCE),
                                   output=str(output), convert=False, format=False,
                                   ghdl_omit_verilator_latches=True,
                                   ghdl_pipelined_wishbone_generic=True)
            except Exception as error:
                build_error = repr(error)
        vcd = build / "build/top.vcd"
        retained = os.environ.get("T02X_DUAL_BRIDGE_RETAIN_VCD")
        if retained and vcd.is_file():
            shutil.copy2(vcd, retained)
        if vcd.is_file():
            try:
                complete_monitor = result.get("status") == "pass"
                instruction_failure, instruction_events = _first_bridge_failure(
                    vcd, image, include_terminal=complete_monitor)
                data_failure, data_events = _first_data_bridge_failure(
                    vcd, include_terminal=complete_monitor)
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
            "calls": calls, "base_wrapper_sha256": WRAPPER_SHA,
            "candidate_wrapper_sha256": sha(root / "candidate/T02x.vhd") if
            (root / "candidate/T02x.vhd").is_file() else None,
            "selected_config_sha256": SELECTED_SHA,
            "patch_sha256": sha(patch), "image_sha256": sha(image),
            "monitor_sha256": sha(monitor),
            "vcd_sha256": sha(vcd) if vcd.is_file() else None,
            "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        }
        evidence = os.environ.get("T02X_DUAL_BRIDGE_EVIDENCE")
        if evidence:
            Path(evidence).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        print(json.dumps(summary, sort_keys=True))
        assert [call["returncode"] for call in calls] == [0, 0, 0], summary
        assert build_error is None, summary
        assert instruction_failure is None and data_failure is None, summary
