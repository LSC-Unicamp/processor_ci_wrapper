"""Observe one held VHDL simple-AXI4 read response after WB data release."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4_to_wishbone.vhd"
ADAPTER_SHA256 = "60e104269a9ddd676cd26ffa893e865fe67bfa8d54fcdbfefb64bf67b589e8db"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_simple_axi_read_hold is
end entity;

architecture sim of tb_simple_axi_read_hold is
  signal clk, rst_n : std_logic := '0';
  signal arvalid, rready : std_logic := '0';
  signal arready, rvalid, awready, wready, bvalid : std_logic;
  signal bid, rid : std_logic_vector(3 downto 0);
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal rdata, wb_addr, wb_wdata : std_logic_vector(31 downto 0);
  signal wb_sel : std_logic_vector(3 downto 0);
  signal wb_cyc, wb_stb, wb_we : std_logic;
  signal wb_rdata : std_logic_vector(31 downto 0) := (others => '0');
  signal wb_ack : std_logic := '0';
  signal request_count, ack_count : integer := 0;
begin
  dut : entity work.axi4_to_wishbone_simple
    port map (
      clk => clk, rst_n => rst_n,
      AXI_AWID => (others => '0'), AXI_AWADDR => (others => '0'),
      AXI_AWVALID => '0', AXI_AWREADY => awready,
      AXI_WDATA => (others => '0'), AXI_WSTRB => (others => '0'),
      AXI_WVALID => '0', AXI_WREADY => wready,
      AXI_BID => bid, AXI_BRESP => bresp, AXI_BVALID => bvalid, AXI_BREADY => '0',
      AXI_ARID => "0011", AXI_ARADDR => x"00002000",
      AXI_ARVALID => arvalid, AXI_ARREADY => arready,
      AXI_RID => rid, AXI_RDATA => rdata, AXI_RRESP => rresp,
      AXI_RVALID => rvalid, AXI_RREADY => rready,
      WB_CYC => wb_cyc, WB_STB => wb_stb, WB_WE => wb_we,
      WB_ADDR => wb_addr, WB_WDATA => wb_wdata, WB_SEL => wb_sel,
      WB_RDATA => wb_rdata, WB_ACK => wb_ack);

  monitor : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' and wb_ack = '1' then
      assert wb_cyc = '1' and wb_stb = '1' and wb_we = '0'
        report "ACK without qualified read request" severity failure;
      ack_count <= ack_count + 1;
    end if;
  end process;

  sink : process
    variable samples : integer := 0;
    variable held_addr : std_logic_vector(31 downto 0);
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0;
      wb_ack <= '0';
    elsif wb_cyc = '1' and wb_stb = '1' then
      if samples = 0 then
        held_addr := wb_addr;
        assert wb_we = '0' and wb_addr = x"00002000"
          report "first WB request not the selected read" severity failure;
        request_count <= request_count + 1;
      else
        assert wb_we = '0' and wb_addr = held_addr
          report "read request changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "read request persisted after ACK" severity failure;
      if samples = 2 then
        wb_rdata <= x"11223344";
        wb_ack <= '1';
      end if;
    else
      if samples > 0 then
        assert samples = 2 report "read request withdrawn before ACK" severity failure;
        wb_rdata <= x"DEADBEEF"; -- independent slave releases its ACK data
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
    arvalid <= '1';
    tick; -- read selected; sink sees first stable sample
    assert request_count = 1 and wb_cyc = '1' and wb_stb = '1'
      report "read did not reach independent slave" severity failure;
    arvalid <= '0';
    tick; -- second sink sample supplies data and ACK
    assert ack_count = 0 and rvalid = '0'
      report "response appeared before ACK" severity failure;
    tick; -- ACK consumed; sink releases WB data after request drops
    assert request_count = 1 and ack_count = 1 and wb_cyc = '0' and
           rvalid = '1' and rid = "0011" and rresp = "00" and
           wb_rdata = x"DEADBEEF" and rdata = x"DEADBEEF" and rready = '0'
      report "source-derived held-read data divergence not observed" severity failure;
    report "VHDL_SIMPLE_AXI_READ_MISMATCH expected=0x11223344 actual=0xDEADBEEF requests=1 acks=1" severity note;
    tick; -- RREADY still low; the divergent data remains exposed
    assert rvalid = '1' and rdata = x"DEADBEEF" and ack_count = 1
      report "held-response observation changed" severity failure;
    rready <= '1';
    tick; -- response consumed
    assert rvalid = '0' and request_count = 1 and ack_count = 1
      report "read response did not retire once" severity failure;
    finish;
  end process;

  watchdog : process
  begin
    wait for 100 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_simple_axi4_read_data_changes_under_held_response():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"simple VHDL AXI4 source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A simple VHDL AXI4 probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_simple_axi4_read_hold_") as directory:
        work = Path(directory)
        bench = work / "tb_simple_axi_read_hold.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_simple_axi_read_hold"],
            [ghdl, "-r", "--std=08", "tb_simple_axi_read_hold",
             "--assert-level=error", "--stop-time=100ns"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert (
                    "VHDL_SIMPLE_AXI_READ_MISMATCH expected=0x11223344 "
                    "actual=0xDEADBEEF requests=1 acks=1"
                ) in result.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
