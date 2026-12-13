"""Finite VHDL opt-in reset probe after completed held responses."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4lite_to_wishbone.vhd"
ADAPTER_SHA256 = "e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_held_reset is end entity;
architecture sim of tb_held_reset is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal aw_count, w_count, ar_count, b_count, r_count : integer := 0;
  signal request_count, ack_count : integer := 0;
begin
  dut : entity work.AXI4Lite_to_Wishbone
    generic map (DECOUPLED_WRITE_OPT_IN => true)
    port map (
      ACLK => clk, ARESETN => resetn,
      AWADDR => awaddr, AWPROT => "000", AWVALID => awvalid, AWREADY => awready,
      WDATA => wdata, WSTRB => wstrb, WVALID => wvalid, WREADY => wready,
      BRESP => bresp, BVALID => bvalid, BREADY => bready,
      ARADDR => araddr, ARPROT => "000", ARVALID => arvalid, ARREADY => arready,
      RDATA => rdata, RRESP => rresp, RVALID => rvalid, RREADY => rready,
      wb_adr_o => wb_adr_o, wb_dat_o => wb_dat_o, wb_we_o => wb_we_o,
      wb_stb_o => wb_stb_o, wb_cyc_o => wb_cyc_o, wb_sel_o => wb_sel_o,
      wb_dat_i => wb_dat_i, wb_ack_i => wb_ack_i, wb_err_i => '0');

  monitor : process(clk)
  begin
    if rising_edge(clk) and resetn = '1' then
      if awvalid = '1' and awready = '1' then aw_count <= aw_count + 1; end if;
      if wvalid = '1' and wready = '1' then w_count <= w_count + 1; end if;
      if arvalid = '1' and arready = '1' then ar_count <= ar_count + 1; end if;
      if bvalid = '1' and bready = '1' then b_count <= b_count + 1; end if;
      if rvalid = '1' and rready = '1' then r_count <= r_count + 1; end if;
      if wb_ack_i = '1' then
        assert wb_cyc_o = '1' and wb_stb_o = '1'
          report "ACK without WB request" severity failure;
        assert ack_count + 1 = request_count and ack_count < 3
          report "duplicate or out-of-order WB ACK" severity failure;
        ack_count <= ack_count + 1;
      end if;
    end if;
  end process;

  -- Independent sink: ACK after three stable falling-edge request samples.
  sink : process
    variable samples : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if resetn = '0' then
      samples := 0;
      wb_ack_i <= '0';
    elsif wb_cyc_o = '1' and wb_stb_o = '1' then
      if samples = 0 then
        request_count <= request_count + 1;
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
        case request_count is
          when 0 =>
            assert wb_we_o = '1' and wb_adr_o = x"00001040" and
                   wb_dat_o = x"12345678" and wb_sel_o = "1011" and
                   aw_count = 1 and w_count = 1 and ar_count = 0
              report "first WB write source fields or handshakes incorrect" severity failure;
          when 1 =>
            assert wb_we_o = '0' and wb_adr_o = x"00002084" and
                   aw_count = 1 and w_count = 1 and ar_count = 1
              report "WB read source fields or handshakes incorrect" severity failure;
          when 2 =>
            assert wb_we_o = '1' and wb_adr_o = x"000030C8" and
                   wb_dat_o = x"C0FFEE12" and wb_sel_o = "0101" and
                   aw_count = 2 and w_count = 2 and ar_count = 1
              report "recovery WB write source fields or handshakes incorrect" severity failure;
          when others => assert false report "unsolicited WB request" severity failure;
        end case;
      else
        if request_count = 2 then
          assert wb_adr_o = x"00002084" and wb_we_o = '0'
            report "WB read fields changed before ACK" severity failure;
        else
          assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
            report "WB write fields changed before ACK" severity failure;
        end if;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "WB request persisted after ACK" severity failure;
      if samples = 3 then
        if request_count = 2 then wb_dat_i <= x"A1B2C3D4"; end if;
        wb_ack_i <= '1';
      end if;
    else
      if samples > 0 then
        assert samples = 3 report "WB request withdrawn before ACK" severity failure;
      end if;
      samples := 0;
      wb_ack_i <= '0';
    end if;
  end process;

  stimulus : process
    procedure tick is
    begin
      wait for 5 ns;
      clk <= '1';
      wait for 1 ns;
      clk <= '0';
      wait for 4 ns;
    end procedure;
  begin
    tick;
    resetn <= '1';
    wait for 1 ns;
    assert awready = '1' and wready = '1' and arready = '1' and
           bvalid = '0' and rvalid = '0' and wb_cyc_o = '0'
      report "initial idle mismatch" severity failure;

    awaddr <= x"00001040"; wdata <= x"12345678"; wstrb <= "1011";
    awvalid <= '1'; wvalid <= '1';
    tick; -- capture AW and W; VHDL launches write one edge later
    assert aw_count = 1 and w_count = 1 and request_count = 0 and
           wb_cyc_o = '0' and bvalid = '0'
      report "first write capture timing mismatch" severity failure;
    awvalid <= '0'; wvalid <= '0';
    tick; -- launch and first sink sample
    assert request_count = 1 and ack_count = 0 and wb_cyc_o = '1' and bvalid = '0'
      report "first write launch mismatch" severity failure;
    for i in 1 to 2 loop
      tick;
      assert request_count = 1 and ack_count = 0 and wb_cyc_o = '1' and bvalid = '0'
        report "write response before ACK" severity failure;
    end loop;
    tick;
    assert request_count = 1 and ack_count = 1 and wb_cyc_o = '0' and
           wb_stb_o = '0' and bvalid = '1' and bresp = "00" and b_count = 0
      report "completed write response mismatch" severity failure;
    for i in 1 to 3 loop
      tick;
      assert bvalid = '1' and bresp = "00" and b_count = 0 and
             request_count = 1 and ack_count = 1 and wb_cyc_o = '0'
        report "held B response changed" severity failure;
    end loop;
    resetn <= '0';
    wait for 1 ns;
    assert bvalid = '0' and wb_cyc_o = '0' and wb_stb_o = '0' and b_count = 0
      report "reset failed to cancel completed B response" severity failure;
    tick;
    resetn <= '1';
    tick;
    assert bvalid = '0' and rvalid = '0' and wb_cyc_o = '0' and
           request_count = 1 and ack_count = 1 and b_count = 0 and arready = '1'
      report "canceled B response reappeared or unsolicited request" severity failure;

    araddr <= x"00002084"; arvalid <= '1';
    tick; -- AR accepted and read launched at same edge
    assert ar_count = 1 and request_count = 2 and ack_count = 1 and
           wb_cyc_o = '1' and wb_we_o = '0' and rvalid = '0'
      report "read launch mismatch" severity failure;
    arvalid <= '0';
    for i in 1 to 2 loop
      tick;
      assert request_count = 2 and ack_count = 1 and wb_cyc_o = '1' and rvalid = '0'
        report "read response before ACK" severity failure;
    end loop;
    tick;
    assert request_count = 2 and ack_count = 2 and wb_cyc_o = '0' and
           wb_stb_o = '0' and rvalid = '1' and rresp = "00" and
           rdata = x"A1B2C3D4" and r_count = 0
      report "completed read response mismatch" severity failure;
    for i in 1 to 3 loop
      tick;
      assert rvalid = '1' and rresp = "00" and rdata = x"A1B2C3D4" and
             r_count = 0 and request_count = 2 and ack_count = 2 and wb_cyc_o = '0'
        report "held R response or RDATA changed" severity failure;
    end loop;
    resetn <= '0';
    wait for 1 ns;
    assert rvalid = '0' and wb_cyc_o = '0' and wb_stb_o = '0' and r_count = 0
      report "reset failed to cancel completed R response" severity failure;
    tick;
    resetn <= '1';
    tick;
    assert rvalid = '0' and bvalid = '0' and wb_cyc_o = '0' and
           request_count = 2 and ack_count = 2 and r_count = 0 and
           awready = '1' and wready = '1'
      report "canceled R response reappeared or unsolicited request" severity failure;

    awaddr <= x"000030C8"; wdata <= x"C0FFEE12"; wstrb <= "0101";
    awvalid <= '1'; wvalid <= '1';
    tick; -- capture, not launch
    assert aw_count = 2 and w_count = 2 and request_count = 2 and
           wb_cyc_o = '0' and bvalid = '0'
      report "recovery write capture timing mismatch" severity failure;
    awvalid <= '0'; wvalid <= '0';
    tick; -- launch
    assert request_count = 3 and ack_count = 2 and wb_cyc_o = '1' and bvalid = '0'
      report "recovery write launch mismatch" severity failure;
    for i in 1 to 2 loop
      tick;
      assert request_count = 3 and ack_count = 2 and wb_cyc_o = '1' and bvalid = '0'
        report "recovery response before ACK" severity failure;
    end loop;
    tick;
    assert request_count = 3 and ack_count = 3 and bvalid = '1' and
           bresp = "00" and wb_cyc_o = '0' and b_count = 0
      report "recovery completion mismatch" severity failure;
    bready <= '1';
    tick;
    assert bvalid = '0' and rvalid = '0' and wb_cyc_o = '0' and wb_stb_o = '0' and
           aw_count = 2 and w_count = 2 and ar_count = 1 and
           b_count = 1 and r_count = 0 and request_count = 3 and ack_count = 3
      report "recovery final counts mismatch" severity failure;
    bready <= '0';
    for i in 1 to 2 loop
      tick;
      assert bvalid = '0' and rvalid = '0' and wb_cyc_o = '0' and wb_stb_o = '0' and
             request_count = 3 and ack_count = 3 and b_count = 1 and r_count = 0
        report "late response or request after recovery" severity failure;
    end loop;
    report "HELD_RESET_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=1 r=0" severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 350 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_decoupled_held_response_reset():
    before = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert before == ADAPTER_SHA256, f"VHDL adapter source pin changed before compile: {before}"
    ghdl = shutil.which("ghdl")
    assert ghdl, "GHDL absent"
    available_kib = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                             if line.startswith("MemAvailable:")))
    assert available_kib >= 12 * 1024 * 1024, f"MemAvailable below 12 GiB: {available_kib} KiB"
    stat = os.statvfs("/tmp")
    free_bytes = stat.f_bavail * stat.f_frsize
    assert free_bytes >= 4 * 1024**3, f"/tmp free below 4 GiB: {free_bytes} bytes"
    with tempfile.TemporaryDirectory(prefix="p4a_vhdl_held_response_reset_", dir="/tmp") as directory:
        work = Path(directory)
        bench = work / "tb_held_reset.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_held_reset"],
            [ghdl, "-r", "--std=08", "tb_held_reset", "--assert-level=error", "--stop-time=350ns"],
        )
        print(f"source_sha_before={before} MemAvailable_KiB={available_kib} tmp_free_bytes={free_bytes}")
        try:
            for index, command in enumerate(commands):
                time_file = work / f"step_{index}.time"
                print(f"step_{index}_argv={command!r}")
                result = subprocess.run(["/usr/bin/time", "-v", "-o", str(time_file), *command],
                                        cwd=work, capture_output=True, text=True, timeout=30)
                print(f"step_{index}_exit={result.returncode}\nstep_{index}_time:\n{time_file.read_text()}")
                print(f"step_{index}_stdout={result.stdout}\nstep_{index}_stderr={result.stderr}")
                assert result.returncode == 0, result.stdout + result.stderr
                if index == 2:
                    assert "HELD_RESET_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=1 r=0" in result.stdout
        finally:
            scratch_bytes = sum(path.stat().st_size for path in work.rglob("*") if path.is_file())
            after = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
            print(f"scratch_bytes={scratch_bytes} source_sha_after={after}")
            assert after == before, f"VHDL adapter source changed after run: {after}"
