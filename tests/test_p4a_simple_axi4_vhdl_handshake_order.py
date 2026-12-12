"""Measure simple VHDL AXI4 WB launch against sampled AXI handshakes."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4_to_wishbone.vhd"
PIN = "b61b95769115229dafab953d4ffa0e09ceafa6059b9c2d62d8efb920a991609c"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_simple_axi_handshake is
  generic (READ_CASE : boolean := false);
end entity;

architecture sim of tb_simple_axi_handshake is
  signal clk, rst_n : std_logic := '0';
  signal awvalid, wvalid, arvalid, bready, rready : std_logic := '0';
  signal awready, wready, arready, bvalid, rvalid : std_logic;
  signal bid, rid : std_logic_vector(3 downto 0);
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal rdata, wb_addr, wb_wdata : std_logic_vector(31 downto 0);
  signal wb_rdata : std_logic_vector(31 downto 0) := (others => '0');
  signal wb_sel : std_logic_vector(3 downto 0);
  signal wb_cyc, wb_stb, wb_we : std_logic;
  signal wb_ack : std_logic := '0';
  signal aw_count, w_count, ar_count, request_count, ack_count : integer := 0;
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
      AXI_ARID => "0011", AXI_ARADDR => x"00002000",
      AXI_ARVALID => arvalid, AXI_ARREADY => arready,
      AXI_RID => rid, AXI_RDATA => rdata,
      AXI_RRESP => rresp, AXI_RVALID => rvalid, AXI_RREADY => rready,
      WB_CYC => wb_cyc, WB_STB => wb_stb, WB_WE => wb_we,
      WB_ADDR => wb_addr, WB_WDATA => wb_wdata, WB_SEL => wb_sel,
      WB_RDATA => wb_rdata, WB_ACK => wb_ack);

  monitor : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' then
      if awvalid = '1' and awready = '1' then aw_count <= aw_count + 1; end if;
      if wvalid = '1' and wready = '1' then w_count <= w_count + 1; end if;
      if arvalid = '1' and arready = '1' then ar_count <= ar_count + 1; end if;
      if wb_ack = '1' then
        assert wb_cyc = '1' and wb_stb = '1'
          report "ACK without request" severity failure;
        ack_count <= ack_count + 1;
      end if;
    end if;
  end process;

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
        if READ_CASE then
          assert wb_we = '0' and wb_addr = x"00002000" and ar_count = 0
            report "read request did not precede AR handshake" severity failure;
        else
          assert wb_we = '1' and wb_addr = x"00001000" and
                 wb_wdata = x"A1B2C3D4" and wb_sel = "1101" and
                 aw_count = 0 and w_count = 0
            report "write request did not precede AW/W handshakes" severity failure;
        end if;
        request_count <= request_count + 1;
      else
        assert (wb_addr & wb_we & wb_wdata & wb_sel) = held
          report "WB request changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then
        if READ_CASE then wb_rdata <= x"C0FFEE12"; end if;
        wb_ack <= '1';
      end if;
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
    if READ_CASE then arvalid <= '1';
    else awvalid <= '1'; wvalid <= '1'; end if;
    tick; -- first WB request, before AXI READY is sampled
    assert request_count = 1 and wb_cyc = '1' and wb_stb = '1' and
           aw_count = 0 and w_count = 0 and ar_count = 0
      report "first WB request phase mismatch" severity failure;
    tick; -- READY pulse sampled; second sink sample supplies ACK
    if READ_CASE then
      assert ar_count = 1 and aw_count = 0 and w_count = 0 and ack_count = 0
        report "AR handshake phase mismatch" severity failure;
    else
      assert aw_count = 1 and w_count = 1 and ar_count = 0 and ack_count = 0
        report "AW/W handshake phase mismatch" severity failure;
    end if;
    awvalid <= '0'; wvalid <= '0'; arvalid <= '0';
    tick; -- WB ACK consumed
    assert request_count = 1 and ack_count = 1 and wb_cyc = '0'
      report "WB completion mismatch" severity failure;
    if READ_CASE then
      assert rvalid = '1' and rid = "0011" and rdata = x"C0FFEE12"
        report "read response mismatch" severity failure;
      rready <= '1';
    else
      assert bvalid = '1' and bid = "0101" and bresp = "00"
        report "write response mismatch" severity failure;
      bready <= '1';
    end if;
    tick; -- response consumed
    assert bvalid = '0' and rvalid = '0' and request_count = 1 and ack_count = 1
      report "response retirement mismatch" severity failure;
    if READ_CASE then
      report "VHDL_SIMPLE_AXI_EARLY_READ_REQUEST first_handshakes=0 final_ar=1 requests=1 acks=1" severity note;
    else
      report "VHDL_SIMPLE_AXI_EARLY_WRITE_REQUEST first_handshakes=0 final_aw=1 final_w=1 requests=1 acks=1" severity note;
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


def test_vhdl_simple_axi4_wb_request_precedes_axi_handshake():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A simple VHDL AXI4 probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_simple_axi4_vhdl_handshake_") as directory:
        work = Path(directory)
        bench = work / "tb_simple_axi_handshake.vhd"
        bench.write_text(BENCH)
        for command in (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_simple_axi_handshake"],
        ):
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
        for selected, marker in (
            ("false", "VHDL_SIMPLE_AXI_EARLY_WRITE_REQUEST first_handshakes=0 "
             "final_aw=1 final_w=1 requests=1 acks=1"),
            ("true", "VHDL_SIMPLE_AXI_EARLY_READ_REQUEST first_handshakes=0 "
             "final_ar=1 requests=1 acks=1"),
        ):
            command = [ghdl, "-r", "--std=08", "tb_simple_axi_handshake",
                       f"-gREAD_CASE={selected}", "--assert-level=error", "--stop-time=100ns"]
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            assert marker in result.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN
