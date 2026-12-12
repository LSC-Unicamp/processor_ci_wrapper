"""Bounded same-cycle control and split AW/W check for simple VHDL AXI4."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4_to_wishbone.vhd"
ADAPTER_SHA256 = "b61b95769115229dafab953d4ffa0e09ceafa6059b9c2d62d8efb920a991609c"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_simple_axi_write_arrival is
  generic (SPLIT : boolean := false);
end entity;

architecture sim of tb_simple_axi_write_arrival is
  signal clk, rst_n : std_logic := '0';
  signal awvalid, wvalid, bready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bid, rid : std_logic_vector(3 downto 0);
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal rdata, wb_addr, wb_wdata : std_logic_vector(31 downto 0);
  signal wb_sel : std_logic_vector(3 downto 0);
  signal wb_cyc, wb_stb, wb_we : std_logic;
  signal wb_ack : std_logic := '0';
  signal request_count, ack_count : integer := 0;
begin
  dut : entity work.axi4_to_wishbone_simple
    port map (
      clk => clk, rst_n => rst_n,
      AXI_AWID => "0101", AXI_AWADDR => x"00001000",
      AXI_AWVALID => awvalid, AXI_AWREADY => awready,
      AXI_WDATA => x"A1B2C3D4", AXI_WSTRB => "1101",
      AXI_WVALID => wvalid, AXI_WREADY => wready,
      AXI_BID => bid, AXI_BRESP => bresp,
      AXI_BVALID => bvalid, AXI_BREADY => bready,
      AXI_ARID => (others => '0'), AXI_ARADDR => (others => '0'),
      AXI_ARVALID => '0', AXI_ARREADY => arready,
      AXI_RID => rid, AXI_RDATA => rdata,
      AXI_RRESP => rresp, AXI_RVALID => rvalid, AXI_RREADY => '0',
      WB_CYC => wb_cyc, WB_STB => wb_stb, WB_WE => wb_we,
      WB_ADDR => wb_addr, WB_WDATA => wb_wdata, WB_SEL => wb_sel,
      WB_RDATA => (others => '0'), WB_ACK => wb_ack);

  monitor : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' and wb_ack = '1' then
      assert wb_cyc = '1' and wb_stb = '1' and wb_we = '1'
        report "ACK without qualified write request" severity failure;
      ack_count <= ack_count + 1;
    end if;
  end process;

  -- Independent sink ACKs any observed write only after two stable
  -- falling-edge samples. Split arrival must not reach it at all.
  sink : process
    variable samples : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0;
      wb_ack <= '0';
    elsif wb_cyc = '1' and wb_stb = '1' then
      if samples = 0 then
        held := wb_addr & wb_we & wb_wdata & wb_sel;
        assert wb_we = '1' and wb_addr = x"00001000" and
               wb_wdata = x"A1B2C3D4" and wb_sel = "1101"
          report "WB write fields mismatch" severity failure;
        request_count <= request_count + 1;
      else
        assert (wb_addr & wb_we & wb_wdata & wb_sel) = held
          report "WB write changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then wb_ack <= '1'; end if;
    else
      if samples > 0 then
        assert samples = 2 report "WB request withdrawn before ACK" severity failure;
      end if;
      samples := 0;
      wb_ack <= '0';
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
    rst_n <= '1';
    if SPLIT then
      awvalid <= '1';
      tick; -- AW without W
      assert request_count = 0 and ack_count = 0 and wb_cyc = '0' and
             bvalid = '0' report "AW-only launched write" severity failure;
      awvalid <= '0';
      wvalid <= '1';
      tick; -- W without AW
      assert request_count = 0 and ack_count = 0 and wb_cyc = '0' and
             bvalid = '0' report "separate W launched write" severity failure;
      wvalid <= '0';
      for i in 1 to 4 loop tick; end loop;
      assert request_count = 0 and ack_count = 0 and wb_cyc = '0' and
             bvalid = '0' and awready = '0' and wready = '0'
        report "split arrival produced request or response" severity failure;
      report "VHDL_SIMPLE_AXI_SPLIT_UNSUPPORTED requests=0 acks=0 bvalid=0" severity note;
    else
      awvalid <= '1';
      wvalid <= '1';
      tick; -- same-cycle VALID control, sink sees first request sample
      assert request_count = 1 and wb_cyc = '1' and wb_stb = '1' and
             wb_we = '1' report "control did not issue write" severity failure;
      awvalid <= '0';
      wvalid <= '0';
      tick; -- second sink sample supplies ACK
      assert ack_count = 0 and bvalid = '0'
        report "B response before ACK" severity failure;
      tick; -- ACK consumed
      assert request_count = 1 and ack_count = 1 and wb_cyc = '0' and
             bvalid = '1' and bid = "0101" and bresp = "00"
        report "control response mismatch" severity failure;
      tick; -- BREADY low
      assert bvalid = '1' and ack_count = 1
        report "B response lost under backpressure" severity failure;
      bready <= '1';
      tick; -- B consumed
      assert bvalid = '0' and request_count = 1 and ack_count = 1
        report "control response did not retire once" severity failure;
      report "VHDL_SIMPLE_AXI_SAME_CYCLE_PASS requests=1 acks=1 bid=5" severity note;
    end if;
    finish;
  end process;

  watchdog : process
  begin
    wait for 100 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_simple_axi4_same_cycle_control_and_split_arrival():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"simple VHDL AXI4 source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A simple VHDL AXI4 probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_simple_axi4_vhdl_arrival_") as directory:
        work = Path(directory)
        bench = work / "tb_simple_axi_write_arrival.vhd"
        bench.write_text(BENCH)
        setup_commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_simple_axi_write_arrival"],
        )
        for command in setup_commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
        for selected, marker in (
            ("false", "VHDL_SIMPLE_AXI_SAME_CYCLE_PASS requests=1 acks=1 bid=5"),
            ("true", "VHDL_SIMPLE_AXI_SPLIT_UNSUPPORTED requests=0 acks=0 bvalid=0"),
        ):
            command = [ghdl, "-r", "--std=08", "tb_simple_axi_write_arrival",
                       f"-gSPLIT={selected}", "--assert-level=error", "--stop-time=100ns"]
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            assert marker in result.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
