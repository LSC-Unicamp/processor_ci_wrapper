"""Pinned test-only one-outstanding T02x instruction bridge admission."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import main
from core import hdl_process
from test_p2b_t02x_delayed_read import (
    PATCH, PATCH_SHA, ROOT, SAVED, SELECTED, SELECTED_SHA, SOURCE,
    WRAPPER_SHA, _first_failure, _prepare_harness, sha,
)
from test_p2b_t02x_first_transactions import selected_pre_edge_values
from test_p2b_t02x_first_transactions import old_wrapper_copy
from test_p2b_t02x_response_consumption import selected_post_edge_values
from test_p2b_t02x_trace_alignment import _known, _rows

HISTORICAL_PUBLIC_WRAPPER_SHA = "83102974c8be33de526bf3c175f4da77b667f91f090abe800608a5477a81594c"
CURRENT_PUBLIC_WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"


BRIDGE_DECLARATIONS = """  -- Test-only one-outstanding instruction bridge.
  type t02x_fetch_state_t is (fetch_idle, fetch_wait_ack, fetch_response);
  signal t02x_fetch_state : t02x_fetch_state_t := fetch_idle;
  signal t02x_req, t02x_grant, t02x_valid : std_logic;
  signal t02x_addr, t02x_held_addr, t02x_response_word : std_logic_vector(31 downto 0);
"""

BRIDGE_LOGIC = """  t02x_grant <= '1' when t02x_fetch_state = fetch_idle and
                            t02x_req = '1' and rst_core = '0' else '0';
  core_cyc <= '1' when t02x_fetch_state = fetch_wait_ack else '0';
  core_addr <= t02x_held_addr;
  t02x_valid <= '1' when t02x_fetch_state = fetch_response else '0';

  process(clk_core, rst_core)
  begin
    if rst_core = '1' then
      t02x_fetch_state <= fetch_idle;
      t02x_held_addr <= (others => '0');
      t02x_response_word <= (others => '0');
    elsif rising_edge(clk_core) then
      case t02x_fetch_state is
        when fetch_idle =>
          if t02x_req = '1' then
            t02x_held_addr <= t02x_addr;
            t02x_fetch_state <= fetch_wait_ack;
          end if;
        when fetch_wait_ack =>
          if core_ack = '1' then
            t02x_response_word <= core_data_in;
            t02x_fetch_state <= fetch_response;
          end if;
        when fetch_response =>
          t02x_fetch_state <= fetch_idle;
      end case;
    end if;
  end process;
"""


def candidate_wrapper(original: str) -> str:
    changes = (
        ("begin\n\n  clk_core <= sys_clk;", BRIDGE_DECLARATIONS + "\nbegin\n\n" +
         BRIDGE_LOGIC + "\n  clk_core <= sys_clk;"),
        ("instr_req_o         => core_cyc,", "instr_req_o         => t02x_req,"),
        ("instr_gnt_i         => (core_cyc),", "instr_gnt_i         => t02x_grant,"),
        ("instr_rvalid_i      => core_ack_mux,", "instr_rvalid_i      => t02x_valid,"),
        ("instr_addr_o        => core_addr,", "instr_addr_o        => t02x_addr,"),
        ("instr_rdata_i       => core_data_in_mux,", "instr_rdata_i       => t02x_response_word,"),
    )
    text = original
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new, 1)
    return text


def _first_bridge_failure(vcd: Path, image: Path,
                          *, include_terminal: bool = False) -> tuple[str | None, dict]:
    names = {
        "req": "verification_tb.dut.ptop.t02x_req",
        "grant": "verification_tb.dut.ptop.t02x_grant",
        "valid": "verification_tb.dut.ptop.t02x_valid",
        "addr": "verification_tb.dut.ptop.t02x_addr",
        "hart_if": "verification_tb.dut.ptop.u_processor.pipe.harc_if",
        "pc_id": "verification_tb.dut.ptop.u_processor.pipe.pc_id",
        "hart_id": "verification_tb.dut.ptop.u_processor.pipe.harc_id_wire",
        "pc_id_lat": "verification_tb.dut.ptop.u_processor.pipe.pc_id_lat",
        "hart_id_lat": "verification_tb.dut.ptop.u_processor.pipe.harc_id_lat",
        "word_id_lat": "verification_tb.dut.ptop.u_processor.pipe.instr_word_id_lat",
        "response_word": "verification_tb.dut.ptop.t02x_response_word",
        "bus_cyc": "verification_tb.dut.core_cyc",
        "bus_addr": "verification_tb.dut.core_addr",
        "bus_ack": "verification_tb.dut.core_ack",
        "core_pc": "verification_tb.dut.ptop.u_processor.pipe.pc_ie_wire",
        "core_word": "verification_tb.dut.ptop.u_processor.pipe.instr_word_ie_wire",
    }
    last_tick = max(int(line[1:]) for line in vcd.read_text().splitlines()
                    if line.startswith("#"))
    # Timeout can precede final delta updates; a signature stop has a fully
    # sampled pre-edge final write and is included by the positive replay.
    terminal_ns = last_tick // 1_000_000
    if not include_terminal:
        terminal_ns -= 10
    times = tuple(range(25, min(terminal_ns, 2595) + 1, 10))
    before, after = _rows(vcd, times, names)
    words = [int(line, 16) for line in image.read_text().splitlines()]
    details = {"transactions": []}
    outstanding = None
    for t in times:
        row, new = before[t], after[t]
        if _known(row["grant"]) == 1:
            if outstanding is not None:
                return "overlapping instruction grant", details
            address = _known(row["addr"])
            hart = _known(row["hart_if"])
            outstanding = {"grant_ns": t, "address": address, "hart": hart,
                           "wb_edges": 0, "ack_ns": None}
            details["transactions"].append(outstanding)
            if (_known(new["pc_id"]), _known(new["hart_id"])) != (address, hart):
                return "grant did not capture source PC/HART", details
        if _known(row["bus_cyc"]) == 1:
            if outstanding is None:
                return "Wishbone read without an outstanding grant", details
            if _known(row["bus_addr"]) != outstanding["address"]:
                return "held Wishbone address changed", details
            outstanding["wb_edges"] += 1
        if _known(row["bus_ack"]) == 1:
            if outstanding is None or _known(row["bus_cyc"]) != 1:
                return "unqualified Wishbone ACK", details
            if outstanding["ack_ns"] is not None:
                return "duplicate Wishbone ACK", details
            outstanding["ack_ns"] = t
        if _known(row["valid"]) == 1:
            if outstanding is None or outstanding["ack_ns"] is None:
                return "core response without a qualified ACK", details
            if outstanding["ack_ns"] >= t or outstanding["wb_edges"] < 2:
                return "response was not delayed after held Wishbone read", details
            address = outstanding["address"]
            if address % 4 or address >= 4096:
                return "accepted fetch address outside selected memory", details
            expected_word = words[address // 4] if address // 4 < len(words) else 0
            if (_known(row["response_word"]), _known(new["word_id_lat"]),
                    _known(new["pc_id_lat"]), _known(new["hart_id_lat"])) != (
                    expected_word, expected_word, address,
                    outstanding["hart"]):
                return "response word/PC/HART association mismatch", details
            outstanding["valid_ns"] = t
            outstanding = None
    if not details["transactions"] or details["transactions"][0]["grant_ns"] != 25:
        return "first grant edge mismatch", details
    if not any(tx["address"] == 4 for tx in details["transactions"]):
        return "no next address grant at 4", details
    store = [(t, _known(after[t]["core_pc"])) for t in times
             if set(after[t]["core_word"]) <= {"0", "1"} and
             _known(after[t]["core_word"]) == 0x02B02E23]
    details["store_word_pc_edges_ns"] = store[:6]
    if not store or store[0][1] != 0x10:
        return "store word and PC association mismatch", details
    old_pre = selected_pre_edge_values(vcd, times)
    old_post = selected_post_edge_values(vcd, times)
    prior = _first_failure(old_pre, old_post)
    if prior is not None:
        return prior, details
    return None, details


def test_test_only_candidate_against_held_request_sink_once():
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
    with tempfile.TemporaryDirectory(prefix="t02x-bridge-candidate-", dir="/tmp") as scratch:
        root = Path(scratch)
        config = root / "bench/config/cores"
        config.mkdir(parents=True)
        (config / "T02x.json").write_bytes(SELECTED.read_bytes())
        patch = root / "bench" / json.loads(SELECTED.read_text())["patch"]
        patch.parent.mkdir(parents=True)
        patch.write_bytes(PATCH.read_bytes())
        harness = root / "internal"
        image = _prepare_harness(harness)
        build = root / "build"
        output = root / "output"
        calls = []
        result = {}
        real_capture = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            completed = real_capture(argv, cwd, env=env, timeout=timeout)
            calls.append({"argv": list(map(str, argv)), "returncode": completed.returncode})
            raw_logs = os.environ.get("T02X_BRIDGE_RAW_LOGS")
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
            candidate = candidate_wrapper(old_wrapper_copy(root).read_text())
            candidate_path = root / "candidate/T02x.vhd"
            candidate_path.parent.mkdir(parents=True)
            candidate_path.write_text(candidate)
            with mock.patch.object(hdl_process, "INTERNAL_DIR", str(harness)):
                observed = hdl_process.validate_wrapper_simulation(
                    cpu_name=args[0], files_list=args[1], include_flags=args[2],
                    output_dir=args[3], wrapper_path=candidate_path, build_dir=build,
                    second_memory=kwargs["second_memory"], is_vhdl=kwargs["is_vhdl"],
                    extra_flags=kwargs["extra_flags"], vhdl_generics=kwargs["vhdl_generics"],
                    memory_file=image, simulation_cycles=200,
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
        retained_vcd = os.environ.get("T02X_BRIDGE_RETAIN_VCD")
        if retained_vcd and vcd.is_file():
            shutil.copy2(vcd, retained_vcd)
        if vcd.is_file():
            try:
                mismatch, events = _first_bridge_failure(vcd, image)
            except AssertionError as error:
                mismatch, events = f"oracle parsing failed: {error!r}", {}
        else:
            mismatch, events = "no VCD produced", {}
        summary = {
            "first_failure": mismatch, "events": events, "build_error": build_error,
            "status": result.get("status"), "stage": result.get("stage"),
            "reason": result.get("reason"), "calls": calls,
            "base_wrapper_sha256": WRAPPER_SHA,
            "candidate_wrapper_sha256": sha(root / "candidate/T02x.vhd") if
            (root / "candidate/T02x.vhd").is_file() else None,
            "selected_config_sha256": SELECTED_SHA, "patch_sha256": sha(patch),
            "image_sha256": sha(image),
            "vcd_sha256": sha(vcd) if vcd.is_file() else None,
            "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        }
        evidence = os.environ.get("T02X_BRIDGE_EVIDENCE")
        if evidence:
            Path(evidence).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        print(json.dumps(summary, sort_keys=True))
        assert [call["returncode"] for call in calls] == [0, 0, 0], summary
        assert build_error is None, summary
        # Frozen first failure for the instruction-only candidate. The source
        # data path grants before a held-request sink can return its read ACK.
        assert mismatch == "delayed data read ACK at address 0x3c was not observed", summary
        assert result.get("status") == "signature_missing", summary
