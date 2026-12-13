"""Bounded opted-in VHDL write/read/write serialization across response holds."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4lite_to_wishbone.vhd"
ADAPTER_SHA256 = "e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69"
PASS = "VHDL_MIXED_ARRIVAL_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=2 r=1 read=A1B2C3D4"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_mixed_arrival is end entity;
architecture sim of tb_mixed_arrival is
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
        assert ack_count < 3 and ack_count + 1 = request_count
          report "duplicate or out-of-order ACK" severity failure;
        ack_count <= ack_count + 1;
      end if;
    end if;
  end process;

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
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
        case request_count is
          when 0 =>
            assert aw_count = 1 and w_count = 1 and ar_count = 0 and
                   wb_we_o = '1' and wb_adr_o = x"00001040" and
                   wb_dat_o = x"12345678" and wb_sel_o = "1011"
              report "first WB write launch or fields incorrect" severity failure;
          when 1 =>
            assert aw_count = 1 and w_count = 1 and ar_count = 1 and
                   b_count = 1 and wb_we_o = '0' and wb_adr_o = x"00002084" and
                   wb_sel_o = "1111"
              report "second WB read launch or fields incorrect" severity failure;
          when 2 =>
            assert aw_count = 2 and w_count = 2 and ar_count = 1 and
                   b_count = 1 and r_count = 1 and wb_we_o = '1' and
                   wb_adr_o = x"000030C8" and wb_dat_o = x"C0FFEE12" and
                   wb_sel_o = "0101"
              report "third WB write launch or fields incorrect" severity failure;
          when others => assert false report "duplicate or late WB request" severity failure;
        end case;
        request_count <= request_count + 1;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB fields changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "WB request persisted after ACK" severity failure;
      if samples = 3 then
        if request_count = 2 then wb_dat_i <= x"A1B2C3D4"; end if;
        wb_ack_i <= '1';
      end if;
    else
      if samples > 0 then
        assert samples = 3 report "WB request withdrawn before delayed ACK" severity failure;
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
           wb_cyc_o = '0' report "adapter not idle after reset" severity failure;

    awaddr <= x"00001040"; wdata <= x"12345678"; wstrb <= "1011";
    awvalid <= '1'; wvalid <= '1';
    tick; -- AW/W capture, before VHDL launch edge
    assert aw_count = 1 and w_count = 1 and request_count = 0 and
           wb_cyc_o = '0' and bvalid = '0'
      report "first AW/W capture or launch edge incorrect" severity failure;
    awvalid <= '0'; wvalid <= '0';
    awaddr <= x"DEADBEEF"; wdata <= x"FFFFFFFF"; wstrb <= "0000";
    tick; -- WB launch, first sink sample
    assert request_count = 1 and ack_count = 0 and wb_cyc_o = '1' and
           wb_stb_o = '1' and bvalid = '0'
      report "first WB launch missing" severity failure;
    for i in 1 to 2 loop
      tick;
      assert request_count = 1 and ack_count = 0 and wb_cyc_o = '1' and
             bvalid = '0' report "first B before delayed ACK" severity failure;
    end loop;
    tick;
    assert ack_count = 1 and bvalid = '1' and bresp = "00" and
           b_count = 0 and wb_cyc_o = '0' and wb_stb_o = '0'
      report "first write completion incorrect" severity failure;

    araddr <= x"00002084"; arvalid <= '1';
    for i in 1 to 4 loop
      tick;
      assert bvalid = '1' and bresp = "00" and arready = '0' and
             ar_count = 0 and b_count = 0 and request_count = 1 and
             ack_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0'
        report "read accepted or launched while B held" severity failure;
    end loop;
    bready <= '1';
    tick;
    assert bvalid = '0' and b_count = 1 and ar_count = 0 and arready = '1' and
           request_count = 1 and wb_cyc_o = '0'
      report "B consumption or AR reopening incorrect" severity failure;
    bready <= '0';
    tick; -- held AR accepted and WB launched on same edge
    assert ar_count = 1 and request_count = 2 and ack_count = 1 and
           wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '0' and rvalid = '0'
      report "held AR acceptance or read launch incorrect" severity failure;
    arvalid <= '0'; araddr <= x"DEADBEEF";
    for i in 1 to 2 loop
      tick;
      assert ack_count = 1 and request_count = 2 and wb_cyc_o = '1' and
             rvalid = '0' report "R before delayed ACK" severity failure;
    end loop;
    tick;
    assert ack_count = 2 and rvalid = '1' and rresp = "00" and
           rdata = x"A1B2C3D4" and r_count = 0 and wb_cyc_o = '0'
      report "read completion incorrect" severity failure;

    awaddr <= x"000030C8"; wdata <= x"C0FFEE12"; wstrb <= "0101";
    awvalid <= '1'; wvalid <= '1';
    for i in 1 to 4 loop
      tick;
      assert rvalid = '1' and rresp = "00" and rdata = x"A1B2C3D4" and
             awready = '0' and wready = '0' and aw_count = 1 and w_count = 1 and
             r_count = 0 and request_count = 2 and ack_count = 2 and
             wb_cyc_o = '0' and wb_stb_o = '0'
        report "second write accepted or launched while R held" severity failure;
    end loop;
    rready <= '1';
    tick;
    assert rvalid = '0' and r_count = 1 and aw_count = 1 and w_count = 1 and
           awready = '1' and wready = '1' and request_count = 2 and wb_cyc_o = '0'
      report "R consumption or AW/W reopening incorrect" severity failure;
    rready <= '0';
    tick; -- AW/W capture, before VHDL launch edge
    assert aw_count = 2 and w_count = 2 and request_count = 2 and
           ack_count = 2 and wb_cyc_o = '0' and bvalid = '0'
      report "held second AW/W capture or launch edge incorrect" severity failure;
    awvalid <= '0'; wvalid <= '0';
    awaddr <= x"DEADBEEF"; wdata <= x"FFFFFFFF"; wstrb <= "0000";
    tick;
    assert request_count = 3 and ack_count = 2 and wb_cyc_o = '1' and
           wb_stb_o = '1' and wb_we_o = '1' and bvalid = '0'
      report "second WB write launch missing" severity failure;
    for i in 1 to 2 loop
      tick;
      assert ack_count = 2 and request_count = 3 and wb_cyc_o = '1' and
             bvalid = '0' report "second B before delayed ACK" severity failure;
    end loop;
    tick;
    assert ack_count = 3 and bvalid = '1' and bresp = "00" and
           b_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0'
      report "second write completion incorrect" severity failure;
    for i in 1 to 3 loop
      tick;
      assert bvalid = '1' and bresp = "00" and b_count = 1 and
             request_count = 3 and ack_count = 3 and wb_cyc_o = '0'
        report "second B lost or duplicate WB request" severity failure;
    end loop;
    bready <= '1';
    tick;
    assert bvalid = '0' and aw_count = 2 and w_count = 2 and ar_count = 1 and
           b_count = 2 and r_count = 1 and request_count = 3 and
           ack_count = 3 and wb_cyc_o = '0'
      report "final event counts incorrect" severity failure;
    for i in 1 to 2 loop
      tick;
      assert bvalid = '0' and rvalid = '0' and request_count = 3 and
             ack_count = 3 and b_count = 2 and r_count = 1 and
             wb_cyc_o = '0' and wb_stb_o = '0'
        report "late duplicate response or WB request" severity failure;
    end loop;
    report "VHDL_MIXED_ARRIVAL_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=2 r=1 read=A1B2C3D4" severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 400 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_axi4lite_optin_mixed_arrival():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL adapter source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    gnu_time = shutil.which("/usr/bin/time")
    if ghdl is None or gnu_time is None:
        pytest.fail("P4-A VHDL mixed-arrival probe requires GHDL and GNU time")
    mem_available_kib = next(
        int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemAvailable:")
    )
    build_root = Path(os.environ.get("P4A_BUILD_ROOT", "/tmp")).resolve()
    assert build_root.is_dir() and build_root.is_relative_to(Path("/tmp"))
    tmp_free_bytes = shutil.disk_usage("/tmp").free
    print(f"mem_available_kib={mem_available_kib} tmp_free_bytes={tmp_free_bytes}", flush=True)
    assert mem_available_kib >= 12 * 1024 * 1024 and tmp_free_bytes >= 4 * 1024**3
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_mixed_", dir=build_root) as directory:
        work = Path(directory)
        bench = work / "tb_mixed_arrival.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_mixed_arrival"],
            [ghdl, "-r", "--std=08", "tb_mixed_arrival", "--assert-level=error", "--stop-time=400ns"],
        )
        for name, command in zip(("analysis", "elaboration", "run"), commands):
            print(f"{name}_argv=" + json.dumps(command), flush=True)
            start = time.monotonic()
            result = subprocess.run(
                [gnu_time, "-f", "peak_rss_kib=%M", *command],
                cwd=work, capture_output=True, text=True, timeout=30,
            )
            print(f"{name}_elapsed_s={time.monotonic() - start:.3f}", flush=True)
            print(result.stdout + result.stderr, flush=True)
            print(f"scratch_bytes_after_{name}=" + str(sum(p.stat().st_size for p in work.rglob('*') if p.is_file())), flush=True)
            assert result.returncode == 0, f"{name}: {result.stdout}{result.stderr}"
            if name == "run":
                assert PASS in result.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
