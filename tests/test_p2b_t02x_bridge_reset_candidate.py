"""Small reset/cancellation control for the exact test-only T02x bridge logic."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from test_p2b_t02x_bridge_candidate import BRIDGE_DECLARATIONS, BRIDGE_LOGIC
from test_p2b_t02x_dual_bridge_candidate import DATA_DECLARATIONS, DATA_LOGIC


BENCH = r"""library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity t02x_bridge_reset_tb is end entity;
architecture test of t02x_bridge_reset_tb is
  signal clk_core : std_logic := '0';
  signal rst_core : std_logic := '1';
  signal core_cyc, core_stb, core_ack : std_logic := '0';
  signal core_addr, core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack : std_logic := '0';
  signal data_mem_sel : std_logic_vector(3 downto 0) := (others => '0');
  signal data_mem_addr, data_mem_data_out, data_mem_data_in :
    std_logic_vector(31 downto 0) := (others => '0');
  signal grant_count, data_grant_count, valid_count, data_valid_count : integer := 0;
__DECLARATIONS__
begin
  clk_core <= not clk_core after 5 ns;
  core_stb <= core_cyc;
  data_mem_stb <= data_mem_cyc;
__LOGIC__

  count_edges : process(clk_core)
  begin
    if rising_edge(clk_core) then
      if t02x_grant = '1' then grant_count <= grant_count + 1; end if;
      if t02x_data_grant = '1' then data_grant_count <= data_grant_count + 1; end if;
      if t02x_valid = '1' then valid_count <= valid_count + 1; end if;
      if t02x_data_valid = '1' then data_valid_count <= data_valid_count + 1; end if;
    end if;
  end process;

  stimulus : process
  begin
    wait for 20 ns;
    rst_core <= '0';
    t02x_req <= '1';
    t02x_addr <= x"00000010";
    t02x_data_req <= '1';
    t02x_data_we <= '1';
    t02x_data_be <= "1111";
    t02x_data_addr <= x"0000003C";
    t02x_data_wdata <= x"00000005";
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '1' and core_addr = x"00000010" severity failure;
    assert data_mem_cyc = '1' and data_mem_addr = x"0000003C" severity failure;
    t02x_req <= '0';
    t02x_data_req <= '0';
    rst_core <= '1';
    wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' severity failure;
    assert t02x_valid = '0' and t02x_data_valid = '0' severity failure;
    -- Late ACK while reset is active must not be captured as a response.
    core_ack <= '1';
    data_mem_ack <= '1';
    core_data_in <= x"A5A5A5A5";
    data_mem_data_in <= x"5A5A5A5A";
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert t02x_valid = '0' and t02x_data_valid = '0' severity failure;
    core_ack <= '0';
    data_mem_ack <= '0';
    wait for 4 ns;
    rst_core <= '0';
    t02x_req <= '1';
    t02x_addr <= x"00000014";
    t02x_data_req <= '1';
    t02x_data_we <= '0';
    t02x_data_be <= "1111";
    t02x_data_addr <= x"00000040";
    t02x_data_wdata <= (others => '0');
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '1' and core_addr = x"00000014" severity failure;
    assert data_mem_cyc = '1' and data_mem_we = '0' and
           data_mem_addr = x"00000040" and data_mem_sel = "1111" severity failure;
    t02x_req <= '0';
    t02x_data_req <= '0';
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '1' and data_mem_cyc = '1' severity failure;
    core_ack <= '1';
    data_mem_ack <= '1';
    core_data_in <= x"11223344";
    data_mem_data_in <= x"55667788";
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' severity failure;
    assert t02x_valid = '1' and t02x_data_valid = '1' severity failure;
    assert t02x_response_word = x"11223344" and
           t02x_data_response_word = x"55667788" severity failure;
    core_ack <= '0';
    data_mem_ack <= '0';
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert t02x_valid = '0' and t02x_data_valid = '0' severity failure;
    assert grant_count = 2 and data_grant_count = 2 severity failure;
    assert valid_count = 1 and data_valid_count = 1 severity failure;
    report "T02X_BRIDGE_RESET_PASS" severity note;
    stop;
  end process;
end architecture;
"""


def test_reset_cancels_both_pending_requests_once():
    available = int(re.search(r"^MemAvailable:\s+(\d+)",
                              Path("/proc/meminfo").read_text(), re.M).group(1))
    assert available * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    assert shutil.which("ghdl")
    with tempfile.TemporaryDirectory(prefix="t02x-bridge-reset-", dir="/tmp") as scratch:
        root = Path(scratch)
        source = root / "t02x_bridge_reset_tb.vhd"
        rendered = BENCH.replace("__DECLARATIONS__", BRIDGE_DECLARATIONS + DATA_DECLARATIONS)
        rendered = rendered.replace("__LOGIC__", BRIDGE_LOGIC + DATA_LOGIC)
        source.write_text(rendered)
        vcd = root / "top.vcd"
        calls = []
        for cmd in (("ghdl", "-a", "--std=08", str(source)),
                    ("ghdl", "-e", "--std=08", "t02x_bridge_reset_tb"),
                    ("ghdl", "-r", "--std=08", "t02x_bridge_reset_tb",
                     f"--vcd={vcd}", "--stop-time=150ns")):
            result = subprocess.run(cmd, cwd=root, capture_output=True, text=True,
                                    timeout=30, check=False)
            calls.append({"argv": list(cmd), "returncode": result.returncode,
                          "stdout": result.stdout, "stderr": result.stderr})
            if result.returncode:
                break
        retained = os.environ.get("T02X_BRIDGE_RESET_RETAIN_VCD")
        if retained and vcd.is_file():
            shutil.copy2(vcd, retained)
        summary = {
            "calls": calls,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "vcd_sha256": hashlib.sha256(vcd.read_bytes()).hexdigest() if vcd.is_file() else None,
            "scratch_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        }
        evidence = os.environ.get("T02X_BRIDGE_RESET_EVIDENCE")
        if evidence:
            Path(evidence).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        assert len(calls) == 3 and all(call["returncode"] == 0 for call in calls), summary
        assert calls[2]["stdout"].count("T02X_BRIDGE_RESET_PASS") == 1, summary
