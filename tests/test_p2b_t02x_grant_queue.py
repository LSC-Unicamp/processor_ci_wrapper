"""One real T02x run with grant-accepted, delayed ordered responses."""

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
from test_p2b_t02x_delayed_read import (DATA, DATA_WORD, INSTR, INSTR_DATA,
                                        PATCH, PATCH_SHA, ROOT, SAVED, SELECTED,
                                        SELECTED_SHA, SOURCE, WRAPPER_SHA,
                                        _prepare_harness, sha)
from test_p2b_t02x_first_transactions import (old_wrapper_copy,
                                              selected_pre_edge_values)
from test_p2b_t02x_response_consumption import selected_post_edge_values

HISTORICAL_PUBLIC_WRAPPER_SHA = "83102974c8be33de526bf3c175f4da77b667f91f090abe800608a5477a81594c"
CURRENT_PUBLIC_WRAPPER_SHA = "1928fdbc6000c1b26b7be9d1b4ff4f544416bac354064c799d6e983c29bda894"


GRANT_AWARE_MEMORY = r'''library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;
use ieee.std_logic_textio.all;

entity Memory is
  generic (
    MEMORY_FILE : string := "";
    MEMORY_SIZE : natural := 4096;
    READ_DELAY_CYCLES : natural := 0
  );
  port (
    clk : in std_logic;
    cyc_i : in std_logic;
    stb_i : in std_logic;
    we_i : in std_logic;
    addr_i : in std_logic_vector(31 downto 0);
    data_i : in std_logic_vector(31 downto 0);
    data_o : out std_logic_vector(31 downto 0);
    ack_o : out std_logic
  );
end entity Memory;

architecture rtl of Memory is
  constant WORD_COUNT : natural := MEMORY_SIZE / 4;
  type memory_t is array (0 to WORD_COUNT - 1) of std_logic_vector(31 downto 0);
  impure function init_memory return memory_t is
    file mem_file : text;
    variable line_v : line;
    variable word_v : std_logic_vector(31 downto 0);
    variable result : memory_t := (others => (others => '0'));
    variable index_v : natural := 0;
  begin
    if MEMORY_FILE /= "" then
      file_open(mem_file, MEMORY_FILE, read_mode);
      while not endfile(mem_file) and index_v < WORD_COUNT loop
        readline(mem_file, line_v);
        hread(line_v, word_v);
        result(index_v) := word_v;
        index_v := index_v + 1;
      end loop;
      file_close(mem_file);
    end if;
    return result;
  end function;
  type response_data_t is array (0 to 127) of std_logic_vector(31 downto 0);
  type response_due_t is array (0 to 127) of natural;
  signal words : memory_t := init_memory;
  signal queued_data : response_data_t := (others => (others => '0'));
  signal queued_due : response_due_t := (others => 0);
  signal head : natural range 0 to 128 := 0;
  signal tail : natural range 0 to 128 := 0;
  signal cycle_count : natural := 0;
  signal response_data : std_logic_vector(31 downto 0) := (others => '0');
  signal response_ack : std_logic := '0';
begin
  data_o <= response_data;
  ack_o <= response_ack;
  process(clk)
    variable word_index : natural;
  begin
    if rising_edge(clk) then
      response_ack <= '0';
      if head < tail and queued_due(head) <= cycle_count then
        response_ack <= '1';
        response_data <= queued_data(head);
        head <= head + 1;
      end if;
      if cyc_i = '1' and stb_i = '1' then
        assert tail < 128 report "Grant-aware response queue overflow" severity failure;
        word_index := to_integer(unsigned(addr_i(11 downto 2)));
        assert word_index < WORD_COUNT report "Grant-aware address out of range" severity failure;
        if we_i = '1' then
          words(word_index) <= data_i;
          queued_data(tail) <= (others => '0');
          queued_due(tail) <= cycle_count + 1;
        elsif we_i = '0' then
          queued_data(tail) <= words(word_index);
          queued_due(tail) <= cycle_count + READ_DELAY_CYCLES;
        else
          assert false report "Unknown write enable at grant edge" severity failure;
        end if;
        tail <= tail + 1;
      end if;
      cycle_count <= cycle_count + 1;
    end if;
  end process;
end architecture rtl;
'''


def _first_failure(before: dict[int, dict[str, str]],
                   after: dict[int, dict[str, str]]) -> tuple[str | None, dict]:
    def bit(row: dict[str, str], name: str) -> int | None:
        raw = row[name]
        return int(raw, 2) if raw and set(raw) <= set("01") else None

    times = sorted(before)
    evidence = {}
    request = next((t for t in times if bit(before[t], "verification_tb.dut.core_cyc") == 1
                    and bit(before[t], "verification_tb.dut.core_stb") == 1
                    and bit(before[t], "verification_tb.dut.core_addr") == 0), None)
    evidence["first_instruction_request_ns"] = request
    if request is None:
        return "no grant-edge instruction request at address 0", evidence
    response = next((t for t in times if t > request and
                     bit(before[t], "verification_tb.dut.core_ack") == 1 and
                     bit(before[t], "verification_tb.dut.core_data_in") == 0x00500593), None)
    evidence["first_instruction_response_ns"] = response
    if response is None:
        return "no queued first instruction response word", evidence
    if response - request < 20:
        return "first instruction response was not delayed two cycles", evidence
    received = next((t for t in times if t >= response and bit(after[t], INSTR) == 1 and
                     bit(after[t], INSTR_DATA) == 0x00500593), None)
    evidence["first_core_instruction_valid_ns"] = received
    if received is None:
        return "core did not receive queued first instruction response", evidence
    write = next((t for t in times if t > received and
                  bit(before[t], "verification_tb.dut.data_mem_cyc") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_stb") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_we") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_addr") == 0x3C and
                  bit(before[t], "verification_tb.dut.data_mem_data_out") == 5), None)
    evidence["first_data_write_request_ns"] = write
    if write is None:
        return "first store to address 0x3c was not granted", evidence
    read = next((t for t in times if t > write and
                 bit(before[t], "verification_tb.dut.data_mem_cyc") == 1 and
                 bit(before[t], "verification_tb.dut.data_mem_stb") == 1 and
                 bit(before[t], "verification_tb.dut.data_mem_we") == 0 and
                 bit(before[t], "verification_tb.dut.data_mem_addr") == 0x3C), None)
    evidence["data_read_request_ns"] = read
    if read is None:
        return "data read from address 0x3c was not granted", evidence
    data_received = next((t for t in times if t >= read + 30 and
                          bit(after[t], DATA) == 1 and bit(after[t], DATA_WORD) == 5), None)
    evidence["core_data_read_valid_ns"] = data_received
    if data_received is None:
        return "core did not receive delayed data read value 5", evidence
    final = next((t for t in times if t > data_received and
                  bit(before[t], "verification_tb.dut.data_mem_cyc") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_stb") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_we") == 1 and
                  bit(before[t], "verification_tb.dut.data_mem_addr") == 0x40 and
                  bit(before[t], "verification_tb.dut.data_mem_data_out") == 5), None)
    evidence["final_data_write_request_ns"] = final
    if final is None:
        return "loaded value was not used by final store", evidence
    return None, evidence


def test_selected_t02x_grant_queued_responses_once():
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
    with tempfile.TemporaryDirectory(prefix="t02x-grant-queue-", dir="/tmp") as scratch:
        root = Path(scratch)
        bench = root / "bench"
        config = bench / "config/cores"
        config.mkdir(parents=True)
        (config / "T02x.json").write_bytes(SELECTED.read_bytes())
        patch = bench / json.loads(SELECTED.read_text())["patch"]
        patch.parent.mkdir(parents=True)
        patch.write_bytes(PATCH.read_bytes())
        harness = root / "internal"
        image = _prepare_harness(harness)
        (harness / "memory.vhd").write_text(GRANT_AWARE_MEMORY)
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
            with mock.patch.object(hdl_process, "INTERNAL_DIR", str(harness)):
                observed = hdl_process.validate_wrapper_simulation(
                    cpu_name=args[0], files_list=args[1], include_flags=args[2],
                    output_dir=args[3], wrapper_path=old_wrapper, build_dir=build,
                    second_memory=kwargs["second_memory"], is_vhdl=kwargs["is_vhdl"],
                    extra_flags=kwargs["extra_flags"], vhdl_generics=kwargs["vhdl_generics"],
                    memory_file=image, simulation_cycles=80,
                )
            result.update(observed)
            return observed

        build_error = None
        with mock.patch.object(main, "simulate_to_check", side_effect=validate), \
                mock.patch.object(hdl_process, "_run_capture", side_effect=capture):
            try:
                main.build_wrapper(
                    config=str(config), processor="T02x", context=10, model="unused",
                    processor_path=str(SOURCE), output=str(output), convert=False,
                    format=False, ghdl_omit_verilator_latches=True,
                    ghdl_pipelined_wishbone_generic=True,
                    expected_wrapper_sha256=CURRENT_PUBLIC_WRAPPER_SHA,
                )
            except Exception as error:
                build_error = repr(error)
        vcd = build / "build/top.vcd"
        event_evidence = {}
        if vcd.is_file():
            last_tick = max(int(line[1:]) for line in vcd.read_text().splitlines()
                            if line.startswith("#"))
            times = tuple(range(25, min(last_tick // 1_000_000, 805) + 1, 10))
            before = selected_pre_edge_values(vcd, times)
            after = selected_post_edge_values(vcd, times)
            mismatch, event_evidence = _first_failure(before, after)
        else:
            mismatch = f"no VCD after {result.get('stage')}: {result.get('reason')}"
        summary = {
            "first_failure": mismatch, "events": event_evidence, "build_error": build_error,
            "status": result.get("status"), "stage": result.get("stage"),
            "reason": result.get("reason"), "calls": calls,
            "wrapper_sha256": sha(output / "T02x.vhd") if (output / "T02x.vhd").is_file() else WRAPPER_SHA,
            "selected_config_sha256": SELECTED_SHA, "patch_sha256": sha(patch),
            "image_sha256": sha(image), "memory_model_sha256": sha(harness / "memory.vhd"),
            "vcd_sha256": sha(vcd) if vcd.is_file() else None,
            "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        }
        retained_vcd = os.environ.get("T02X_QUEUE_RETAIN_VCD")
        if retained_vcd and vcd.is_file():
            shutil.copy2(vcd, retained_vcd)
        evidence = os.environ.get("T02X_QUEUE_EVIDENCE")
        if evidence:
            Path(evidence).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        print(json.dumps(summary, sort_keys=True))
        assert [call["returncode"] for call in calls] == [0, 0, 0], summary
        assert build_error is None, summary
        assert mismatch == "data read from address 0x3c was not granted", summary
        assert result["status"] == "signature_missing", summary
