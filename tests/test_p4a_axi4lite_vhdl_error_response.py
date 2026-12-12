"""Bounded opt-in VHDL AXI4-Lite write/read error-response edge probe."""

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

entity tb_error is
  generic (SCENARIO : integer := 1);
end entity;

architecture sim of tb_error is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i, wb_err_i : std_logic := '0';
  signal aw_count, w_count, ar_count, ack_count, b_count, r_count : integer := 0;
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
      wb_dat_i => wb_dat_i, wb_ack_i => wb_ack_i, wb_err_i => wb_err_i);

  monitor : process(clk)
  begin
    if rising_edge(clk) and resetn = '1' then
      if awvalid = '1' and awready = '1' then aw_count <= aw_count + 1; end if;
      if wvalid = '1' and wready = '1' then w_count <= w_count + 1; end if;
      if arvalid = '1' and arready = '1' then ar_count <= ar_count + 1; end if;
      if wb_ack_i = '1' then
        assert wb_cyc_o = '1' and wb_stb_o = '1' and wb_err_i = '1'
          report "error ACK without held request" severity failure;
        ack_count <= ack_count + 1;
      end if;
      if bvalid = '1' and bready = '1' then b_count <= b_count + 1; end if;
      if rvalid = '1' and rready = '1' then r_count <= r_count + 1; end if;
    end if;
  end process;

  -- Independent sink waits for two falling-edge samples of unchanged fields.
  sink : process
    variable samples : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if resetn = '0' then
      samples := 0;
      wb_ack_i <= '0';
      wb_err_i <= '0';
    elsif wb_cyc_o = '1' and wb_stb_o = '1' then
      if samples = 0 then
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB fields changed before error ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after error ACK" severity failure;
      if samples = 2 then
        wb_dat_i <= x"CAFEBABE";
        wb_err_i <= '1';
        wb_ack_i <= '1';
      end if;
    else
      if samples > 0 then
        assert samples = 2 report "WB request withdrawn before error ACK" severity failure;
      end if;
      samples := 0;
      wb_ack_i <= '0';
      wb_err_i <= '0';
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
    assert SCENARIO = 1 or SCENARIO = 2 report "invalid scenario" severity failure;
    tick; -- reset
    resetn <= '1';
    wait for 1 ns;
    assert awready = '1' and wready = '1' and arready = '1'
      report "adapter not ready after reset" severity failure;

    if SCENARIO = 1 then
      awaddr <= x"00001040";
      wdata <= x"12345678";
      wstrb <= "1010";
      awvalid <= '1';
      wvalid <= '1';
      tick; -- both AXI write channels captured
      assert aw_count = 1 and w_count = 1 and wb_cyc_o = '0' and bvalid = '0'
        report "write capture or early response mismatch" severity failure;
      awvalid <= '0';
      wvalid <= '0';
      awaddr <= x"DEADBEEF";
      wdata <= x"FFFFFFFF";
      wstrb <= "0000";
      tick; -- request launched from saved fields
      assert wb_cyc_o = '1' and wb_stb_o = '1' and wb_we_o = '1' and
             wb_adr_o = x"00001040" and wb_dat_o = x"12345678" and
             wb_sel_o = "1010" and bvalid = '0'
        report "captured WB write fields mismatch" severity failure;
      -- The sink took its first falling-edge sample during the launch tick.
      tick; -- second sink sample raises ACK after this edge
      assert ack_count = 0 and bvalid = '0' and wb_cyc_o = '1'
        report "write error response appeared before ACK edge" severity failure;
      tick; -- error ACK consumed
      assert ack_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0' and
             bvalid = '1' and bresp = "10"
        report "write SLVERR response mismatch" severity failure;
      tick; -- BREADY remains low
      tick;
      assert bvalid = '1' and bresp = "10" and b_count = 0 and ack_count = 1
        report "write SLVERR lost under backpressure" severity failure;
      bready <= '1';
      tick;
      assert bvalid = '0' and b_count = 1 and ack_count = 1 and
             aw_count = 1 and w_count = 1
        report "write SLVERR not consumed exactly once" severity failure;
    else
      araddr <= x"00002080";
      arvalid <= '1';
      tick; -- read request launched
      assert ar_count = 1 and wb_cyc_o = '1' and wb_stb_o = '1' and
             wb_we_o = '0' and wb_adr_o = x"00002080" and rvalid = '0'
        report "read request fields mismatch" severity failure;
      arvalid <= '0';
      araddr <= x"DEADBEEF";
      -- The sink took its first falling-edge sample during the launch tick.
      tick; -- second sink sample raises ACK after this edge
      assert ack_count = 0 and rvalid = '0' and wb_cyc_o = '1'
        report "read error response appeared before ACK edge" severity failure;
      tick; -- error ACK consumed
      assert ack_count = 1 and wb_cyc_o = '0' and wb_stb_o = '0' and
             rvalid = '1' and rresp = "10" and rdata = x"CAFEBABE"
        report "read SLVERR response/data mismatch" severity failure;
      tick; -- RREADY remains low
      tick;
      assert rvalid = '1' and rresp = "10" and rdata = x"CAFEBABE" and
             r_count = 0 and ack_count = 1
        report "read SLVERR lost under backpressure" severity failure;
      rready <= '1';
      tick;
      assert rvalid = '0' and r_count = 1 and ack_count = 1 and ar_count = 1
        report "read SLVERR not consumed exactly once" severity failure;
    end if;
    report "ERROR_PASS scenario=" & integer'image(SCENARIO) severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 150 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_decoupled_error_responses():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL adapter source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL error-response probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_error_") as directory:
        work = Path(directory)
        bench = work / "tb_error.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_error"],
            [ghdl, "-r", "--std=08", "tb_error", "-gSCENARIO=1", "--assert-level=error", "--stop-time=150ns"],
            [ghdl, "-r", "--std=08", "tb_error", "-gSCENARIO=2", "--assert-level=error", "--stop-time=150ns"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert f"ERROR_PASS scenario={command[4][-1]}" in result.stdout
