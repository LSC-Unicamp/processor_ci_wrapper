"""Bounded opt-in AW-before-W write and serial read backpressure probe."""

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
use ieee.numeric_std.all;
use std.env.all;

entity tb_opt is end entity;
architecture sim of tb_opt is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal completions : integer := 0;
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

  -- Independent sink: ACK only after two falling-edge samples of stable WB pins.
  sink : process
    variable count : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if resetn = '0' then
      count := 0;
      wb_ack_i <= '0';
    elsif wb_cyc_o = '1' and wb_stb_o = '1' then
      if count = 0 then
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB request changed before ACK" severity failure;
      end if;
      count := count + 1;
      assert count <= 2 report "WB request persisted after ACK" severity failure;
      if count = 2 then
        wb_dat_i <= x"89ABCDEF";
        wb_ack_i <= '1';
      end if;
    else
      count := 0;
      wb_ack_i <= '0';
    end if;
  end process;

  completion_counter : process(clk)
  begin
    if rising_edge(clk) and resetn = '1' and wb_ack_i = '1' then
      assert wb_cyc_o = '1' and wb_stb_o = '1'
        report "ACK without WB request" severity failure;
      completions <= completions + 1;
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
    assert awready = '1' and wready = '1' severity failure;
    awaddr <= x"00001040";
    awvalid <= '1';
    wdata <= x"DEADBEEF";
    wstrb <= x"1";
    tick; -- AW accepted; WVALID remains low
    awvalid <= '0';
    assert wb_cyc_o = '0' and wb_stb_o = '0' and bvalid = '0'
      report "early WB request before W acceptance" severity failure;
    wdata <= x"12345678";
    wstrb <= x"E";
    wvalid <= '1';
    tick; -- W accepted
    wvalid <= '0';
    wdata <= x"FFFFFFFF";
    wstrb <= x"0";
    assert wb_cyc_o = '0' and wb_stb_o = '0'
      report "WB request before accepted payload capture" severity failure;
    tick; -- captured request launched
    assert wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '1' and
           wb_adr_o = x"00001040" and wb_dat_o = x"12345678" and wb_sel_o = x"E"
      report "first WB write field mismatch" severity failure;
    tick; -- first sink sample, no ACK yet
    assert wb_cyc_o = '1' and wb_dat_o = x"12345678" and wb_sel_o = x"E" and
           bvalid = '0' report "write changed before delayed ACK" severity failure;
    tick; -- second sink sample provided ACK; DUT consumes
    assert completions = 1 and wb_cyc_o = '0' and wb_stb_o = '0' and
           bvalid = '1' and bresp = "00"
      report "write completion or B response mismatch" severity failure;
    tick; -- BREADY low
    assert bvalid = '1' and bresp = "00" and completions = 1
      report "B response lost under backpressure" severity failure;
    bready <= '1';
    tick; -- B consumed
    assert bvalid = '0' and completions = 1
      report "B response not consumed exactly once" severity failure;
    bready <= '0';
    araddr <= x"00002080";
    arvalid <= '1';
    wait for 1 ns;
    assert arready = '1' report "AR not ready after B consumption" severity failure;
    tick; -- AR accepted
    arvalid <= '0';
    assert wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '0' and
           wb_adr_o = x"00002080" report "WB read launch mismatch" severity failure;
    tick; -- first sink sample
    assert rvalid = '0' report "read response before ACK" severity failure;
    tick; -- ACK consumed
    assert completions = 2 and wb_cyc_o = '0' and rvalid = '1' and
           rdata = x"89ABCDEF" and rresp = "00"
      report "read completion or R response mismatch" severity failure;
    tick; -- RREADY low
    assert rvalid = '1' and rdata = x"89ABCDEF" and rresp = "00" and
           completions = 2 report "R response lost under backpressure" severity failure;
    rready <= '1';
    tick; -- R consumed
    assert rvalid = '0' and completions = 2
      report "R response not consumed exactly once" severity failure;
    finish;
  end process;

  watchdog : process
  begin
    wait for 160 ns;
    assert false report "bounded simulation watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_decoupled_write_and_serial_read_optin():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL opt-in probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_optin_") as directory:
        work = Path(directory)
        bench = work / "tb_opt.vhd"
        bench.write_text(BENCH)
        for command in (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_opt"],
            [ghdl, "-r", "--std=08", "tb_opt", "--assert-level=error", "--stop-time=150ns"],
        ):
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
