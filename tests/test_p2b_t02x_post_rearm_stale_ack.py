"""Pinned T02x negative: a post-rearm stale ACK cannot be identified."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import main
from core.t02x_held_bridge import render_t02x_held_bridge


ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/T02x.json")
SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x")
CONFIG_SHA = "e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843"
BRIDGE_SHA = "f084c12f78524caede3c09b8f2363146ede0dae674cb3770b7e585b83b4ae560"
SAVED_VCD = ROOT / "tests/fixtures/t02x_post_rearm_stale_ack.vcd"
SAVED_VCD_SHA = "5d54095e7d871f185885e8c38dfebc6d62d1f6dbecdac861ac3a7db981c5b2bf"
SAVED_RECEIPT = ROOT / "docs/p2b-t02x-post-rearm-stale-ack-2026-12-12.json"
SAVED_RECEIPT_SHA = "bd5622338bee7c2f6e0bd724e16a312864eba9b28a2d45af181558fb599a25f3"

BENCH = r"""library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
  signal clk_core : std_logic := '0';
  signal rst_core : std_logic := '1';
  signal core_cyc, core_stb, core_ack : std_logic := '0';
  signal core_addr, core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack : std_logic := '0';
  signal data_mem_sel : std_logic_vector(3 downto 0) := (others => '0');
  signal data_mem_addr, data_mem_data_out, data_mem_data_in :
    std_logic_vector(31 downto 0) := (others => '0');
__DECLARATIONS__
begin
  clk_core <= not clk_core after 5 ns;
  core_stb <= core_cyc;
  data_mem_stb <= data_mem_cyc;
__LOGIC__

  -- This sink accepted only the old request. It supplies no response for
  -- the distinct post-reset addresses; its delayed old ACK arrives at 50 ns.
  old_sink : process
  begin
    wait until core_cyc = '1' and data_mem_cyc = '1';
    assert core_addr = x"00000010" and data_mem_addr = x"0000003C"
      report "old request fields differ" severity failure;
    wait until rst_core = '1';
    wait for 24 ns;
    core_data_in <= x"A5A5A5A5";
    data_mem_data_in <= x"5A5A5A5A";
    core_ack <= '1'; data_mem_ack <= '1';
    wait for 10 ns;
    core_ack <= '0'; data_mem_ack <= '0';
    wait;
  end process;

  stimulus : process
  begin
    wait for 20 ns;
    rst_core <= '0';
    t02x_req <= '1'; t02x_addr <= x"00000010";
    t02x_data_req <= '1'; t02x_data_we <= '1';
    t02x_data_be <= "1111"; t02x_data_addr <= x"0000003C";
    t02x_data_wdata <= x"00000005";
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and data_mem_cyc = '1'
      report "old requests not captured" severity failure;
    t02x_req <= '0'; t02x_data_req <= '0'; rst_core <= '1';
    wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0'
      report "reset did not cancel old requests" severity failure;
    wait until rising_edge(clk_core); wait for 1 ns;
    rst_core <= '0';
    t02x_req <= '1'; t02x_addr <= x"00000014";
    t02x_data_req <= '1'; t02x_data_we <= '0';
    t02x_data_be <= "0011"; t02x_data_addr <= x"00000040";
    t02x_data_wdata <= x"00000009";
    wait for 1 ns;
    assert t02x_grant = '1' and t02x_data_grant = '1'
      report "ACK-low rearm did not offer new grants" severity failure;
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and core_addr = x"00000014" and
           data_mem_cyc = '1' and data_mem_addr = x"00000040"
      report "ACK-low rearm did not admit new distinct requests" severity failure;
    t02x_req <= '0'; t02x_data_req <= '0';
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' and
           t02x_valid = '1' and t02x_data_valid = '1' and
           t02x_response_word = x"A5A5A5A5" and
           t02x_data_response_word = x"5A5A5A5A"
      report "post-rearm old ACK was not captured as new completion" severity failure;
    report "T02X_POST_REARM_STALE_ACK_CAPTURED" severity note;
    stop;
  end process;
end architecture;
"""


def test_pinned_inputs_and_bench_shape():
    assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == CONFIG_SHA
    assert hashlib.sha256((ROOT / "core/t02x_held_bridge.py").read_bytes()).hexdigest() == BRIDGE_SHA
    selected = json.loads(CONFIG.read_text())
    assert main._preflight_t02x_readonly_instruction_opt_in(
        selected, "T02x", str(SOURCE), False, True)
    assert BENCH.count("__DECLARATIONS__") == BENCH.count("__LOGIC__") == 1


def test_saved_negative_artifacts_match_one_run():
    assert hashlib.sha256(SAVED_VCD.read_bytes()).hexdigest() == SAVED_VCD_SHA
    assert hashlib.sha256(SAVED_RECEIPT.read_bytes()).hexdigest() == SAVED_RECEIPT_SHA
    receipt = json.loads(SAVED_RECEIPT.read_text())
    assert [call["returncode"] for call in receipt["calls"]] == [0, 0, 0]
    assert "T02X_POST_REARM_STALE_ACK_CAPTURED" in receipt["calls"][-1]["stdout"]


def test_post_rearm_stale_ack_negative_once(tmp_path: Path):
    test_pinned_inputs_and_bench_shape()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl is not None
    declarations, logic = render_t02x_held_bridge()
    source = tmp_path / "tb.vhd"
    source.write_text(BENCH.replace("__DECLARATIONS__", declarations).replace("__LOGIC__", logic))
    calls = []
    for argv in ([ghdl, "-a", "--std=08", str(source)],
                 [ghdl, "-e", "--std=08", "tb"],
                 [ghdl, "-r", "--std=08", "tb", "--assert-level=error", "--stop-time=80ns",
                  f"--vcd={tmp_path / 'post_rearm.vcd'}"]):
        metric = tmp_path / f"time_{len(calls)}.txt"
        result = subprocess.run(["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
                                 "-o", str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True, timeout=60)
        calls.append({"argv": argv, "returncode": result.returncode,
                      "time": metric.read_text().strip(), "stdout": result.stdout,
                      "stderr": result.stderr})
        (tmp_path / "checkpoint.json").write_text(json.dumps({
            "fixture_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "calls": calls}, indent=2) + "\n")
        assert result.returncode == 0, (result.stdout, result.stderr)
    assert "T02X_POST_REARM_STALE_ACK_CAPTURED" in calls[-1]["stdout"]
