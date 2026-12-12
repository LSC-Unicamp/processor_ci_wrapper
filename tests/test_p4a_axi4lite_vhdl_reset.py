"""Bounded VHDL AXI4-Lite opt-in write reset and late-ACK probe.

One GHDL setup and two short scenarios cover partial-channel cancellation and
reset of a launched WB write. A fresh write must recover in either scenario.
"""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4lite_to_wishbone.vhd"
ADAPTER_SHA256 = "5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb_reset is
  generic (SCENARIO : integer := 1);
end entity;

architecture sim of tb_reset is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal late_ack_enable : std_logic := '0';
  signal aw_count, w_count, wb_seen_count, qualified_ack_count, late_ack_count, b_count : integer := 0;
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
      if wb_ack_i = '1' then
        if wb_cyc_o = '1' and wb_stb_o = '1' then
          assert wb_we_o = '1' report "qualified ACK was not a write" severity failure;
          qualified_ack_count <= qualified_ack_count + 1;
        else
          late_ack_count <= late_ack_count + 1;
        end if;
      end if;
      if bvalid = '1' and bready = '1' then b_count <= b_count + 1; end if;
    end if;
  end process;

  -- Independent sink ACKs after two stable falling-edge request samples.
  -- late_ack_enable models the old slave's response arriving after reset.
  sink : process
    variable samples : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if late_ack_enable = '1' then
      samples := 0;
      wb_ack_i <= '1';
    elsif resetn = '0' then
      samples := 0;
      wb_ack_i <= '0';
    elsif wb_cyc_o = '1' and wb_stb_o = '1' then
      assert wb_we_o = '1' report "unexpected WB read" severity failure;
      if samples = 0 then
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
        wb_seen_count <= wb_seen_count + 1;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB fields changed while awaiting ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then wb_ack_i <= '1'; end if;
    else
      if samples > 0 then
        assert samples = 2 or resetn = '0'
          report "WB request withdrawn before ACK without reset" severity failure;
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
    variable expected_addr, expected_data : std_logic_vector(31 downto 0);
    variable expected_sel : std_logic_vector(3 downto 0);
    variable expected_seen : integer;
  begin
    assert SCENARIO = 1 or SCENARIO = 2 report "invalid scenario" severity failure;
    tick; -- initial reset
    resetn <= '1';
    wait for 1 ns;
    assert awready = '1' and wready = '1' and bvalid = '0' and wb_cyc_o = '0'
      report "not idle after initial reset" severity failure;

    if SCENARIO = 1 then
      -- AW-only capture, then asynchronous reset. It must not combine with
      -- the following W-only capture to launch a phantom write.
      awaddr <= x"00001000";
      awvalid <= '1';
      tick;
      assert aw_count = 1 and w_count = 0 and awready = '0' and wready = '1' and
             wb_cyc_o = '0' and bvalid = '0'
        report "AW-only capture mismatch" severity failure;
      awvalid <= '0';
      resetn <= '0';
      wait for 1 ns;
      assert wb_cyc_o = '0' and bvalid = '0' report "AW reset leaked response" severity failure;
      tick;
      resetn <= '1';
      wait for 1 ns;
      assert awready = '1' and wready = '1' report "AW reset did not clear pending" severity failure;

      -- W-only capture, followed by another reset.
      wdata <= x"11111111";
      wstrb <= "0001";
      wvalid <= '1';
      tick;
      assert aw_count = 1 and w_count = 1 and awready = '1' and wready = '0' and
             wb_cyc_o = '0' and bvalid = '0'
        report "W-only capture mismatch" severity failure;
      wvalid <= '0';
      resetn <= '0';
      wait for 1 ns;
      assert wb_cyc_o = '0' and bvalid = '0' report "W reset leaked response" severity failure;
      tick;
      resetn <= '1';
      wait for 1 ns;
      assert awready = '1' and wready = '1' report "W reset did not clear pending" severity failure;
      expected_addr := x"00002000";
      expected_data := x"A1B2C3D4";
      expected_sel := "1010";
      expected_seen := 1;
      assert wb_seen_count = 0 and qualified_ack_count = 0
        report "partial channel caused WB request" severity failure;
    else
      -- Launch a write and reset after the first independent-sink sample,
      -- before that sink can ACK it.
      awaddr <= x"00003000";
      wdata <= x"01234567";
      wstrb <= "0011";
      awvalid <= '1';
      wvalid <= '1';
      tick; -- both channels captured
      awvalid <= '0';
      wvalid <= '0';
      tick; -- WB launched; sink takes first sample at falling edge
      assert wb_cyc_o = '1' and wb_stb_o = '1' and wb_seen_count = 1 and
             qualified_ack_count = 0 and bvalid = '0'
        report "old write did not launch before reset" severity failure;
      resetn <= '0';
      late_ack_enable <= '1';
      wait for 1 ns;
      assert wb_cyc_o = '0' and wb_stb_o = '0' and bvalid = '0'
        report "reset did not cancel old WB request" severity failure;
      tick; -- reset held, ACK from canceled request becomes high
      resetn <= '1';
      tick; -- unsolicited ACK sampled while idle
      assert wb_cyc_o = '0' and bvalid = '0' and qualified_ack_count = 0 and
             late_ack_count = 1
        report "late ACK generated write response" severity failure;
      late_ack_enable <= '0';
      tick; -- drain the ACK already held high at this rising edge
      tick; -- ACK low at this rising edge
      assert wb_cyc_o = '0' and bvalid = '0' and qualified_ack_count = 0 and
             late_ack_count = 2
        report "canceled write leaked completion after late ACK" severity failure;
      expected_addr := x"00004000";
      expected_data := x"89ABCDEF";
      expected_sel := "1100";
      expected_seen := 2;
    end if;

    -- A distinct fresh write must be accepted and completed exactly once.
    awaddr <= expected_addr;
    wdata <= expected_data;
    wstrb <= expected_sel;
    awvalid <= '1';
    wvalid <= '1';
    tick; -- capture both channels
    assert aw_count = 2 and w_count = 2 and wb_cyc_o = '0' and bvalid = '0'
      report "fresh write capture mismatch" severity failure;
    awvalid <= '0';
    wvalid <= '0';
    tick; -- launch; first sink sample is within this tick
    assert wb_seen_count = expected_seen and wb_cyc_o = '1' and wb_stb_o = '1' and
           wb_we_o = '1' and wb_adr_o = expected_addr and
           wb_dat_o = expected_data and wb_sel_o = expected_sel
      report "fresh WB request fields mismatch" severity failure;
    tick; -- second sink sample supplies ACK after this rising edge
    assert qualified_ack_count = 0 and bvalid = '0' and wb_cyc_o = '1'
      report "fresh write completed before ACK edge" severity failure;
    tick; -- ACK consumed
    assert qualified_ack_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0' and
           bvalid = '1' and bresp = "00"
      report "fresh write completion mismatch" severity failure;
    tick; -- BREADY low
    assert bvalid = '1' and qualified_ack_count = 1 and b_count = 0
      report "fresh response lost under backpressure" severity failure;
    bready <= '1';
    tick; -- B response consumed once
    assert bvalid = '0' and b_count = 1 and qualified_ack_count = 1 and
           wb_seen_count = expected_seen and aw_count = 2 and w_count = 2
      report "fresh response duplicated or lost" severity failure;
    report "RESET_PASS scenario=" & integer'image(SCENARIO) severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 190 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_decoupled_reset_cancellation():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL adapter source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL reset probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_reset_") as directory:
        work = Path(directory)
        bench = work / "tb_reset.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_reset"],
            [ghdl, "-r", "--std=08", "tb_reset", "-gSCENARIO=1", "--assert-level=error", "--stop-time=190ns"],
            [ghdl, "-r", "--std=08", "tb_reset", "-gSCENARIO=2", "--assert-level=error", "--stop-time=190ns"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert f"RESET_PASS scenario={command[4][-1]}" in result.stdout
