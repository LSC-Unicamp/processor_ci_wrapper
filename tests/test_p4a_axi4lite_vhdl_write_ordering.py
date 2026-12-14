"""Bounded VHDL AXI4-Lite opt-in write channel ordering probe.

One GHDL analysis/elaboration and two runs cover W-before-AW and same-cycle
AW/W. The independent WB sink waits for two stable falling-edge samples.
"""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4lite_to_wishbone.vhd"
ADAPTER_SHA256 = "ca5e2a21208703d514f8ac23d8475e7b977d6aa03dd6ea9fe4605c9a1db3a3e9"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb_order is
  generic (SCENARIO : integer := 1);
end entity;

architecture sim of tb_order is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal aw_count, w_count, ack_count, b_count : integer := 0;
begin
  dut : entity work.AXI4Lite_to_Wishbone
    generic map (DECOUPLED_WRITE_OPT_IN => true,
                 SINGLE_ALIGNED_ADDR_GUARD => true)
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
        assert wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '1'
          report "ACK without held write request" severity failure;
        ack_count <= ack_count + 1;
      end if;
      if bvalid = '1' and bready = '1' then b_count <= b_count + 1; end if;
    end if;
  end process;

  -- The sink never predicts the DUT state. It ACKs after two stable samples.
  sink : process
    variable samples : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if resetn = '0' then
      samples := 0;
      wb_ack_i <= '0';
    elsif wb_cyc_o = '1' and wb_stb_o = '1' then
      assert aw_count = 1 and w_count = 1
        report "WB launched before both AXI handshakes" severity failure;
      assert wb_we_o = '1' report "WB request was not a write" severity failure;
      if samples = 0 then
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB fields changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then wb_ack_i <= '1'; end if;
    else
      if samples > 0 then
        assert samples = 2 report "WB request withdrawn before delayed ACK" severity failure;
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
  begin
    assert SCENARIO = 1 or SCENARIO = 2 report "invalid scenario" severity failure;
    tick; -- reset
    resetn <= '1';
    wait for 1 ns;
    assert awready = '1' and wready = '1' and wb_cyc_o = '0'
      report "adapter not ready after reset" severity failure;

    if SCENARIO = 1 then
      expected_addr := x"0000CAFC";
      expected_data := x"DEAD0001";
      expected_sel := "0011";
      awaddr <= expected_addr;
      wdata <= expected_data;
      wstrb <= expected_sel;
      wvalid <= '1';
      tick; -- W accepted alone
      assert w_count = 1 and aw_count = 0 and wb_cyc_o = '0' and wb_stb_o = '0'
        report "W-first acceptance or early WB mismatch" severity failure;
      wdata <= x"BEEF0002";
      wstrb <= "1100";
      awvalid <= '1';
      tick; -- AW accepted, WVALID held high but cannot be reaccepted
      assert w_count = 1 and aw_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0'
        report "W-first second handshake or early WB mismatch" severity failure;
      awaddr <= x"DEADBEEF";
      tick; -- request launched from captured fields
    else
      expected_addr := x"0000BEEC";
      expected_data := x"12345678";
      expected_sel := "1110";
      awaddr <= expected_addr;
      wdata <= expected_data;
      wstrb <= expected_sel;
      awvalid <= '1';
      wvalid <= '1';
      tick; -- both channels accepted together, no early request
      assert aw_count = 1 and w_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0'
        report "same-cycle handshake or early WB mismatch" severity failure;
      awaddr <= x"DEADBEEF";
      wdata <= x"99999999";
      wstrb <= "0001";
      tick; -- request launched from captured fields
    end if;

    assert aw_count = 1 and w_count = 1 and
           wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '1' and
           wb_adr_o = expected_addr and wb_dat_o = expected_data and wb_sel_o = expected_sel
      report "captured WB write fields or duplicate handshake mismatch" severity failure;
    -- Keep both VALIDs asserted for one more edge to expose double acceptance.
    tick; -- sink's second sample supplies ACK after this rising edge
    assert aw_count = 1 and w_count = 1 and ack_count = 0 and bvalid = '0' and
           wb_cyc_o = '1' and wb_adr_o = expected_addr and
           wb_dat_o = expected_data and wb_sel_o = expected_sel
      report "write changed, duplicated or responded before ACK" severity failure;
    awvalid <= '0';
    wvalid <= '0';
    tick; -- delayed ACK consumed
    assert ack_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0' and
           bvalid = '1' and bresp = "00"
      report "one ACK or B response mismatch" severity failure;
    tick; -- BREADY low
    assert bvalid = '1' and bresp = "00" and ack_count = 1 and b_count = 0
      report "B response lost under backpressure" severity failure;
    bready <= '1';
    tick; -- B consumed
    assert bvalid = '0' and b_count = 1 and ack_count = 1 and
           aw_count = 1 and w_count = 1 and wb_cyc_o = '0'
      report "B response not consumed once or duplicate request" severity failure;
    report "ORDER_PASS scenario=" & integer'image(SCENARIO) severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 120 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_decoupled_write_ordering():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL ordering probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_order_") as directory:
        work = Path(directory)
        bench = work / "tb_order.vhd"
        bench.write_text(BENCH)
        for command in (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_order"],
            [ghdl, "-r", "--std=08", "tb_order", "-gSCENARIO=1", "--assert-level=error", "--stop-time=120ns"],
            [ghdl, "-r", "--std=08", "tb_order", "-gSCENARIO=2", "--assert-level=error", "--stop-time=120ns"],
        ):
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert f"ORDER_PASS scenario={command[4][-1]}" in result.stdout
