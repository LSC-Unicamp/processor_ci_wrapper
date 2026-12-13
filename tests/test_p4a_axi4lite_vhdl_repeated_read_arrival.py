"""Bounded opt-in VHDL AXI4-Lite reads repeated across R backpressure."""

import hashlib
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

entity tb_repeated_read is end entity;
architecture sim of tb_repeated_read is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal ar_count, r_count, request_count, ack_count : integer := 0;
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
      if arvalid = '1' and arready = '1' then ar_count <= ar_count + 1; end if;
      if rvalid = '1' and rready = '1' then r_count <= r_count + 1; end if;
      assert not (awvalid = '1' and awready = '1') and
             not (wvalid = '1' and wready = '1') and bvalid = '0'
        report "unexpected write activity" severity failure;
      if wb_ack_i = '1' then
        assert wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '0'
          report "ACK without qualified read request" severity failure;
        assert ack_count < 2 report "duplicate ACK" severity failure;
        ack_count <= ack_count + 1;
      end if;
    end if;
  end process;

  -- The independent slave ACKs only after three falling-edge samples.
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
        if request_count = 0 then
          assert ar_count = 1 and r_count = 0 and wb_we_o = '0' and
                 wb_adr_o = x"00001040"
            report "first read launch incorrect" severity failure;
        elsif request_count = 1 then
          assert ar_count = 2 and r_count = 1 and ack_count = 1 and
                 wb_we_o = '0' and wb_adr_o = x"00002084"
            report "second read launch incorrect" severity failure;
        else
          assert false report "duplicate WB read launch" severity failure;
        end if;
        request_count <= request_count + 1;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB fields changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "WB request persisted after ACK" severity failure;
      if samples = 3 then
        if request_count = 1 then wb_dat_i <= x"C0FFEE12";
        else wb_dat_i <= x"A1B2C3D4"; end if;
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
    tick; -- reset
    resetn <= '1';
    wait for 1 ns;
    assert arready = '1' and rvalid = '0' and wb_cyc_o = '0'
      report "adapter not idle after reset" severity failure;

    araddr <= x"00001040";
    arvalid <= '1';
    tick; -- first AR accepted and WB sampled
    assert ar_count = 1 and request_count = 1 and ack_count = 0 and
           wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '0' and rvalid = '0'
      report "first AR handshake or read launch missing" severity failure;
    arvalid <= '0';
    araddr <= x"DEADBEEF";
    for i in 1 to 2 loop
      tick;
      assert ar_count = 1 and request_count = 1 and ack_count = 0 and
             wb_cyc_o = '1' and rvalid = '0'
        report "first response before independent ACK" severity failure;
    end loop;
    tick; -- first ACK consumed
    assert ar_count = 1 and request_count = 1 and ack_count = 1 and
           wb_cyc_o = '0' and wb_stb_o = '0' and rvalid = '1' and
           rresp = "00" and rdata = x"C0FFEE12" and r_count = 0
      report "first read completion incorrect" severity failure;

    araddr <= x"00002084";
    arvalid <= '1';
    for i in 1 to 4 loop
      tick; -- second AR offered during first R backpressure
      assert arready = '0' and rvalid = '1' and rresp = "00" and
             rdata = x"C0FFEE12" and ar_count = 1 and r_count = 0 and
             request_count = 1 and ack_count = 1 and wb_cyc_o = '0'
        report "second AR accepted or launched before first R consumption" severity failure;
    end loop;
    rready <= '1';
    tick; -- first R consumed, second AR still waiting
    assert rvalid = '0' and r_count = 1 and ar_count = 1 and
           request_count = 1 and ack_count = 1 and arready = '1' and wb_cyc_o = '0'
      report "first R consumption or reopened AR channel incorrect" severity failure;
    rready <= '0';
    tick; -- second AR accepted and WB sampled
    assert ar_count = 2 and r_count = 1 and request_count = 2 and
           ack_count = 1 and wb_cyc_o = '1' and wb_stb_o = '1' and
           wb_we_o = '0' and wb_adr_o = x"00002084" and rvalid = '0'
      report "held second AR did not launch exactly once" severity failure;
    arvalid <= '0';
    araddr <= x"DEADBEEF";
    for i in 1 to 2 loop
      tick;
      assert ar_count = 2 and request_count = 2 and ack_count = 1 and
             wb_cyc_o = '1' and rvalid = '0'
        report "second response before independent ACK" severity failure;
    end loop;
    tick; -- second ACK consumed
    assert ar_count = 2 and request_count = 2 and ack_count = 2 and
           wb_cyc_o = '0' and wb_stb_o = '0' and rvalid = '1' and
           rresp = "00" and rdata = x"A1B2C3D4" and r_count = 1
      report "second read completion incorrect" severity failure;
    for i in 1 to 3 loop
      tick;
      assert rvalid = '1' and rresp = "00" and rdata = x"A1B2C3D4" and
             r_count = 1 and ar_count = 2 and request_count = 2 and
             ack_count = 2 and wb_cyc_o = '0'
        report "second R lost under backpressure or duplicate read launched" severity failure;
    end loop;
    rready <= '1';
    tick;
    assert rvalid = '0' and ar_count = 2 and r_count = 2 and
           request_count = 2 and ack_count = 2 and wb_cyc_o = '0'
      report "duplicate or missing final AR, WB, ACK or R event" severity failure;
    tick;
    assert rvalid = '0' and ar_count = 2 and r_count = 2 and
           request_count = 2 and ack_count = 2 and wb_cyc_o = '0' and wb_stb_o = '0'
      report "late duplicate R or WB request" severity failure;
    report "VHDL_REPEATED_READ_PASS requests=2 acks=2 ar=2 r=2" severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 300 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_axi4lite_optin_repeated_read_arrival():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL adapter source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL repeated-read probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_repeated_read_") as directory:
        work = Path(directory)
        bench = work / "tb_repeated_read.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_repeated_read"],
            [ghdl, "-r", "--std=08", "tb_repeated_read", "--assert-level=error", "--stop-time=300ns"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert "VHDL_REPEATED_READ_PASS requests=2 acks=2 ar=2 r=2" in result.stdout
        print(f"scratch_bytes_before_cleanup={sum(p.stat().st_size for p in work.rglob('*') if p.is_file())}")
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
