"""Bounded VHDL AXI4-Lite opt-in 64-bit masked write/read probe."""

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

entity tb_axi64 is end entity;
architecture sim of tb_axi64 is
  constant INITIAL_WORD : std_logic_vector(63 downto 0) := x"1122334455667788";
  constant WRITE_WORD   : std_logic_vector(63 downto 0) := x"AABBCCDDEEFF0011";
  constant EXPECTED_WORD: std_logic_vector(63 downto 0) := x"AA22CC4455FF7711";
  constant WRITE_MASK   : std_logic_vector(7 downto 0) := x"A5";
  signal clk, resetn : std_logic := '0';
  signal awaddr, araddr : std_logic_vector(31 downto 0) := (others => '0');
  signal wdata, wb_dat_i : std_logic_vector(63 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(7 downto 0) := (others => '0');
  signal rdata, wb_dat_o : std_logic_vector(63 downto 0);
  signal wb_adr_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(7 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal stored_word : std_logic_vector(63 downto 0) := INITIAL_WORD;
  signal aw_count, w_count, ar_count, request_count, ack_count, b_count, r_count : integer := 0;
begin
  dut : entity work.AXI4Lite_to_Wishbone
    generic map (ADDR_WIDTH => 32, DATA_WIDTH => 64, DECOUPLED_WRITE_OPT_IN => true)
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
      if wb_ack_i = '1' then
        assert wb_cyc_o = '1' and wb_stb_o = '1'
          report "ACK without qualified request" severity failure;
        ack_count <= ack_count + 1;
      end if;
      if bvalid = '1' and bready = '1' then b_count <= b_count + 1; end if;
      if rvalid = '1' and rready = '1' then r_count <= r_count + 1; end if;
    end if;
  end process;

  -- Independent one-word sink applies each observed WB byte select and
  -- ACKs only after two falling-edge samples of a stable request.
  sink : process
    variable samples : integer := 0;
    variable held : std_logic_vector(104 downto 0);
  begin
    wait until falling_edge(clk);
    if resetn = '0' then
      samples := 0;
      wb_ack_i <= '0';
      stored_word <= INITIAL_WORD;
      request_count <= 0;
    elsif wb_cyc_o = '1' and wb_stb_o = '1' then
      if samples = 0 then
        request_count <= request_count + 1;
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
        assert wb_adr_o = x"00001000" report "WB address mismatch" severity failure;
        if wb_we_o = '1' then
          assert aw_count = 1 and w_count = 1 and ar_count = 0
            report "write before both AXI handshakes" severity failure;
          assert wb_dat_o = WRITE_WORD and wb_sel_o = WRITE_MASK
            report "64-bit WB write or eight-bit mask mismatch" severity failure;
        else
          assert ar_count = 1 and request_count = 1
            report "read before AR or after duplicate request" severity failure;
        end if;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB request changed before delayed ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then
        if wb_we_o = '1' then
          for lane in 0 to 7 loop
            if wb_sel_o(lane) = '1' then
              stored_word(lane*8+7 downto lane*8) <= wb_dat_o(lane*8+7 downto lane*8);
            end if;
          end loop;
        else
          wb_dat_i <= stored_word;
        end if;
        wb_ack_i <= '1';
      end if;
    else
      if samples > 0 then
        assert samples = 2 report "WB request withdrawn before ACK" severity failure;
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
    assert awready = '1' and wready = '1' and arready = '1'
      report "not ready after reset" severity failure;

    awaddr <= x"00001000";
    awvalid <= '1';
    tick; -- AW accepted alone
    awvalid <= '0';
    awaddr <= x"DEADBEEF";
    assert aw_count = 1 and w_count = 0 and request_count = 0 and
           wb_cyc_o = '0' and bvalid = '0'
      report "early WB before W handshake" severity failure;
    wdata <= WRITE_WORD;
    wstrb <= WRITE_MASK;
    wvalid <= '1';
    tick; -- W accepted; VHDL request still pending
    wvalid <= '0';
    wdata <= (others => '1');
    wstrb <= (others => '0');
    assert aw_count = 1 and w_count = 1 and wb_cyc_o = '0' and bvalid = '0'
      report "WB launched before captured payload settled" severity failure;
    tick; -- saved fields launched; first sink sample
    assert request_count = 1 and wb_cyc_o = '1' and wb_stb_o = '1' and
           wb_we_o = '1' and wb_adr_o = x"00001000" and
           wb_dat_o = WRITE_WORD and wb_sel_o = WRITE_MASK
      report "64-bit captured write mismatch" severity failure;
    tick; -- second sink sample supplies ACK after this rising edge
    assert ack_count = 0 and bvalid = '0' and wb_cyc_o = '1'
      report "write response before ACK edge" severity failure;
    tick; -- ACK consumed
    assert ack_count = 1 and request_count = 1 and wb_cyc_o = '0' and
           bvalid = '1' and bresp = "00" and stored_word = EXPECTED_WORD
      report "64-bit masked write or B response mismatch" severity failure;
    tick;
    tick; -- BREADY low for two extra edges
    assert bvalid = '1' and b_count = 0 and ack_count = 1
      report "B response lost under backpressure" severity failure;
    bready <= '1';
    tick; -- B consumed
    assert bvalid = '0' and b_count = 1 and ack_count = 1
      report "B response not consumed once" severity failure;
    bready <= '0';

    araddr <= x"00001000";
    arvalid <= '1';
    wait for 1 ns;
    assert arready = '1' report "AR not ready after B consumption" severity failure;
    tick; -- AR accepted; first sink sample
    arvalid <= '0';
    araddr <= x"DEADBEEF";
    assert ar_count = 1 and request_count = 2 and wb_cyc_o = '1' and
           wb_stb_o = '1' and wb_we_o = '0' and wb_adr_o = x"00001000" and rvalid = '0'
      report "64-bit read launch mismatch" severity failure;
    tick; -- second sink sample supplies data/ACK after this rising edge
    assert ack_count = 1 and rvalid = '0' and wb_cyc_o = '1'
      report "read response before ACK edge" severity failure;
    tick; -- ACK consumed
    assert ack_count = 2 and request_count = 2 and wb_cyc_o = '0' and
           rvalid = '1' and rresp = "00" and rdata = EXPECTED_WORD
      report "64-bit readback or R response mismatch" severity failure;
    tick;
    tick; -- RREADY low for two extra edges
    assert rvalid = '1' and rdata = EXPECTED_WORD and r_count = 0 and ack_count = 2
      report "R response lost under backpressure" severity failure;
    rready <= '1';
    tick;
    assert rvalid = '0' and r_count = 1 and request_count = 2 and ack_count = 2 and
           aw_count = 1 and w_count = 1 and ar_count = 1
      report "duplicate or lost 64-bit operation" severity failure;
    report "AXI64_PASS stored=" & to_hstring(stored_word) &
           " read=" & to_hstring(rdata) & " sel=" & to_hstring(WRITE_MASK)
      severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 180 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_axi4lite_optin_64bit_masked_write_read():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL adapter source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A 64-bit VHDL AXI4-Lite probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_64bit_") as directory:
        work = Path(directory)
        bench = work / "tb_axi64.vhd"
        bench.write_text(BENCH)
        for command in (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_axi64"],
            [ghdl, "-r", "--std=08", "tb_axi64", "--assert-level=error", "--stop-time=180ns"],
        ):
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert "AXI64_PASS stored=AA22CC4455FF7711 read=AA22CC4455FF7711 sel=A5" in result.stdout
