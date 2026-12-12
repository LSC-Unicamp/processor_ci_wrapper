"""Bounded VHDL AW-only wait with a held AR on the opted-in AXI4-Lite path."""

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
use std.env.all;

entity tb_partial_ar is
end entity;

architecture sim of tb_partial_ar is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal aw_count, w_count, ar_count, ack_count : integer := 0;
  signal b_count, r_count, request_count : integer := 0;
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
      if wb_ack_i = '1' then
        assert wb_cyc_o = '1' and wb_stb_o = '1'
          report "ACK without qualified WB request" severity failure;
        if ack_count = 0 then
          assert wb_we_o = '1' report "first ACK was not for write" severity failure;
        elsif ack_count = 1 then
          assert wb_we_o = '0' report "second ACK was not for read" severity failure;
        else
          assert false report "extra WB ACK" severity failure;
        end if;
        ack_count <= ack_count + 1;
      end if;
      if bvalid = '1' and bready = '1' then b_count <= b_count + 1; end if;
      if rvalid = '1' and rready = '1' then r_count <= r_count + 1; end if;
    end if;
  end process;

  -- Independent sink ACKs each qualified request only after two stable
  -- falling-edge samples. It does not inspect the DUT's internal state.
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
          assert aw_count = 1 and w_count = 1 and ar_count = 0 and
                 wb_we_o = '1' and wb_adr_o = x"00001040" and
                 wb_dat_o = x"12345678" and wb_sel_o = "1011"
            report "first request was not captured write" severity failure;
        elsif request_count = 1 then
          assert ar_count = 1 and wb_we_o = '0' and wb_adr_o = x"00002080"
            report "second request was not held read" severity failure;
        else
          assert false report "extra WB request" severity failure;
        end if;
        request_count <= request_count + 1;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB fields changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then
        if request_count = 2 then wb_dat_i <= x"C0FFEE12"; end if;
        wb_ack_i <= '1';
      end if;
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
  begin
    tick; -- reset
    resetn <= '1';
    wait for 1 ns;
    assert awready = '1' and wready = '1' and arready = '1' and wb_cyc_o = '0'
      report "adapter not ready after reset" severity failure;

    awaddr <= x"00001040";
    araddr <= x"00002080";
    awvalid <= '1';
    arvalid <= '1';
    wait for 1 ns;
    assert arready = '0' report "ARREADY high while AW is offered" severity failure;
    tick; -- capture AW alone; AR remains held
    assert aw_count = 1 and w_count = 0 and ar_count = 0 and
           awready = '0' and wready = '1' and arready = '0' and
           request_count = 0 and ack_count = 0 and wb_cyc_o = '0' and
           wb_stb_o = '0' and bvalid = '0' and rvalid = '0'
      report "AW-only capture launched work or accepted AR" severity failure;
    awvalid <= '0';
    awaddr <= x"DEADBEEF";
    for i in 1 to 5 loop
      tick;
      assert aw_count = 1 and w_count = 0 and ar_count = 0 and
             awready = '0' and wready = '1' and arready = '0' and
             arvalid = '1' and araddr = x"00002080" and
             request_count = 0 and ack_count = 0 and wb_cyc_o = '0' and
             wb_stb_o = '0' and bvalid = '0' and rvalid = '0'
        report "partial write did not hold AR without work or completion" severity failure;
    end loop;
    wdata <= x"12345678";
    wstrb <= "1011";
    wvalid <= '1';
    tick; -- W captured; VHDL launch remains a separate edge
    assert aw_count = 1 and w_count = 1 and ar_count = 0 and
           request_count = 0 and ack_count = 0 and wb_cyc_o = '0' and
           wb_stb_o = '0' and arready = '0' and bvalid = '0' and rvalid = '0'
      report "W capture launched work before the VHDL launch edge" severity failure;
    wvalid <= '0';
    wdata <= x"FFFFFFFF";
    wstrb <= "0000";
    tick; -- write launches; sink sees first stable sample
    assert request_count = 1 and wb_cyc_o = '1' and wb_stb_o = '1' and
           wb_we_o = '1' and wb_adr_o = x"00001040" and
           wb_dat_o = x"12345678" and wb_sel_o = "1011" and
           ack_count = 0 and ar_count = 0 and arready = '0' and
           bvalid = '0' and rvalid = '0'
      report "write launch or read serialization mismatch" severity failure;
    tick; -- second sink sample supplies delayed ACK
    assert request_count = 1 and ack_count = 0 and bvalid = '0' and
           rvalid = '0' and ar_count = 0 and arready = '0' and
           wb_cyc_o = '1' and wb_stb_o = '1'
      report "early write response or read acceptance" severity failure;
    tick; -- write ACK consumed
    assert ack_count = 1 and request_count = 1 and wb_cyc_o = '0' and
           wb_stb_o = '0' and bvalid = '1' and bresp = "00" and
           ar_count = 0 and arready = '0' and rvalid = '0'
      report "write completion or read serialization mismatch" severity failure;
    for i in 1 to 3 loop
      tick; -- hold BREADY low while ARVALID stays asserted
      assert bvalid = '1' and bresp = "00" and b_count = 0 and
             ar_count = 0 and arready = '0' and arvalid = '1' and
             request_count = 1 and ack_count = 1 and wb_cyc_o = '0'
        report "B response or held AR lost under backpressure" severity failure;
    end loop;
    bready <= '1';
    tick; -- B consumed; ARREADY may now rise
    assert bvalid = '0' and b_count = 1 and ar_count = 0 and
           arready = '1' and request_count = 1 and ack_count = 1
      report "B consumption or AR readiness mismatch" severity failure;
    bready <= '0';
    tick; -- held AR accepted, read launched
    assert ar_count = 1 and request_count = 2 and wb_cyc_o = '1' and
           wb_stb_o = '1' and wb_we_o = '0' and wb_adr_o = x"00002080" and
           rvalid = '0'
      report "held read not accepted after B completion" severity failure;
    arvalid <= '0';
    araddr <= x"DEADBEEF";
    tick; -- second read sample supplies data and ACK
    assert ack_count = 1 and rvalid = '0' and wb_cyc_o = '1'
      report "read response appeared before ACK" severity failure;
    tick; -- read ACK consumed
    assert ack_count = 2 and request_count = 2 and wb_cyc_o = '0' and
           rvalid = '1' and rresp = "00" and rdata = x"C0FFEE12"
      report "read response or data mismatch" severity failure;
    for i in 1 to 3 loop
      tick; -- hold RREADY low
      assert rvalid = '1' and rresp = "00" and rdata = x"C0FFEE12" and
             r_count = 0 and ack_count = 2 and request_count = 2 and
             wb_cyc_o = '0'
        report "R response lost under backpressure" severity failure;
    end loop;
    rready <= '1';
    tick; -- R consumed
    assert rvalid = '0' and r_count = 1 and aw_count = 1 and w_count = 1 and
           ar_count = 1 and request_count = 2 and ack_count = 2 and b_count = 1
      report "lost or duplicate serialized transaction" severity failure;
    tick; -- no late duplicate
    assert request_count = 2 and ack_count = 2 and b_count = 1 and r_count = 1
      report "late duplicate request or response" severity failure;
    report "VHDL_PARTIAL_AR_PASS requests=2 acks=2 aw=1 w=1 ar=1 b=1 r=1" severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 300 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_axi4lite_optin_partial_write_holds_ar():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL adapter source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL partial-write probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_partial_ar_") as directory:
        work = Path(directory)
        bench = work / "tb_partial_ar.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_partial_ar"],
            [ghdl, "-r", "--std=08", "tb_partial_ar", "--assert-level=error", "--stop-time=300ns"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert "VHDL_PARTIAL_AR_PASS requests=2 acks=2 aw=1 w=1 ar=1 b=1 r=1" in result.stdout
        print(f"GHDL scratch bytes: {sum(p.stat().st_size for p in work.rglob('*') if p.is_file())}")
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
