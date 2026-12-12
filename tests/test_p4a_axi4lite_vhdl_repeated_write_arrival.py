"""One bounded opted-in VHDL write repeated while its first B is backpressured."""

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

entity tb_repeated_write is end entity;
architecture sim of tb_repeated_write is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i : std_logic := '0';
  signal aw_count, w_count, b_count, request_count, ack_count : integer := 0;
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
      if bvalid = '1' and bready = '1' then b_count <= b_count + 1; end if;
      if wb_ack_i = '1' then
        assert wb_cyc_o = '1' and wb_stb_o = '1'
          report "ACK without qualified WB request" severity failure;
        assert ack_count < 2 report "extra WB ACK" severity failure;
        ack_count <= ack_count + 1;
      end if;
    end if;
  end process;

  -- Independent sink: three falling-edge samples of stable WB pins per write.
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
          assert aw_count = 1 and w_count = 1 and b_count = 0 and
                 wb_we_o = '1' and wb_adr_o = x"00001040" and
                 wb_dat_o = x"12345678" and wb_sel_o = "1011"
            report "first write launch or captured fields incorrect" severity failure;
        elsif request_count = 1 then
          assert aw_count = 2 and w_count = 2 and b_count = 1 and
                 wb_we_o = '1' and wb_adr_o = x"00002084" and
                 wb_dat_o = x"C0FFEE12" and wb_sel_o = "0101"
            report "second write launch or captured fields incorrect" severity failure;
        else
          assert false report "duplicate WB write launch" severity failure;
        end if;
        request_count <= request_count + 1;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB write fields changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "WB request persisted after ACK" severity failure;
      if samples = 3 then wb_ack_i <= '1'; end if;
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
    assert awready = '1' and wready = '1' and bvalid = '0' and wb_cyc_o = '0'
      report "adapter not idle after reset" severity failure;

    awaddr <= x"00001040";
    wdata <= x"12345678";
    wstrb <= "1011";
    awvalid <= '1';
    wvalid <= '1';
    tick; -- first AW/W captured, before the VHDL launch edge
    assert aw_count = 1 and w_count = 1 and request_count = 0 and
           ack_count = 0 and wb_cyc_o = '0' and wb_stb_o = '0' and bvalid = '0'
      report "first AW/W capture or VHDL launch timing incorrect" severity failure;
    awvalid <= '0';
    wvalid <= '0';
    awaddr <= x"DEADBEEF";
    wdata <= x"FFFFFFFF";
    wstrb <= "0000";
    tick; -- first launch and first sink sample
    assert request_count = 1 and ack_count = 0 and wb_cyc_o = '1' and
           wb_stb_o = '1' and bvalid = '0'
      report "first WB write launch missing" severity failure;
    for i in 1 to 2 loop
      tick;
      assert request_count = 1 and ack_count = 0 and wb_cyc_o = '1' and
             wb_stb_o = '1' and bvalid = '0'
        report "first response arrived before independent ACK" severity failure;
    end loop;
    tick; -- first delayed ACK consumed
    assert request_count = 1 and ack_count = 1 and bvalid = '1' and
           bresp = "00" and b_count = 0 and wb_cyc_o = '0' and wb_stb_o = '0'
      report "first write completion incorrect" severity failure;

    awaddr <= x"00002084";
    wdata <= x"C0FFEE12";
    wstrb <= "0101";
    awvalid <= '1';
    wvalid <= '1';
    for i in 1 to 4 loop
      tick; -- second write offered throughout first B backpressure
      assert bvalid = '1' and bresp = "00" and awready = '0' and wready = '0' and
             aw_count = 1 and w_count = 1 and b_count = 0 and
             request_count = 1 and ack_count = 1 and
             wb_cyc_o = '0' and wb_stb_o = '0'
        report "second write accepted or launched before first B consumption" severity failure;
    end loop;
    bready <= '1';
    tick; -- consume first B; offered AW/W are still waiting
    assert bvalid = '0' and b_count = 1 and aw_count = 1 and w_count = 1 and
           request_count = 1 and wb_cyc_o = '0' and awready = '1' and wready = '1'
      report "first B consumption or reopened channels incorrect" severity failure;
    bready <= '0';
    tick; -- held second AW/W captured, before VHDL launch
    assert aw_count = 2 and w_count = 2 and request_count = 1 and
           ack_count = 1 and b_count = 1 and wb_cyc_o = '0' and
           wb_stb_o = '0' and bvalid = '0'
      report "held second AW/W capture or VHDL launch timing incorrect" severity failure;
    awvalid <= '0';
    wvalid <= '0';
    awaddr <= x"DEADBEEF";
    wdata <= x"FFFFFFFF";
    wstrb <= "0000";
    tick; -- second launch and first sink sample
    assert request_count = 2 and ack_count = 1 and b_count = 1 and
           wb_cyc_o = '1' and wb_stb_o = '1' and bvalid = '0'
      report "second WB write launch missing" severity failure;
    for i in 1 to 2 loop
      tick;
      assert request_count = 2 and ack_count = 1 and wb_cyc_o = '1' and
             wb_stb_o = '1' and bvalid = '0'
        report "second response arrived before its own ACK" severity failure;
    end loop;
    tick; -- second delayed ACK consumed
    assert request_count = 2 and ack_count = 2 and b_count = 1 and
           wb_cyc_o = '0' and wb_stb_o = '0' and bvalid = '1' and bresp = "00"
      report "second write completion incorrect" severity failure;
    for i in 1 to 3 loop
      tick;
      assert bvalid = '1' and bresp = "00" and b_count = 1 and
             request_count = 2 and ack_count = 2 and wb_cyc_o = '0'
        report "second B lost under backpressure or duplicate write launched" severity failure;
    end loop;
    bready <= '1';
    tick;
    assert bvalid = '0' and b_count = 2 and aw_count = 2 and w_count = 2 and
           request_count = 2 and ack_count = 2 and wb_cyc_o = '0'
      report "duplicate or missing AW/W, WB, ACK, or B event" severity failure;
    tick; -- ensure no late duplicate B or WB
    assert bvalid = '0' and b_count = 2 and request_count = 2 and
           ack_count = 2 and wb_cyc_o = '0' and wb_stb_o = '0'
      report "late duplicate B or WB request" severity failure;
    report "VHDL_REPEATED_WRITE_PASS requests=2 acks=2 aw=2 w=2 b=2" severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 300 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_axi4lite_optin_repeated_write_arrival():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL adapter source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL repeated-write probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_repeated_write_") as directory:
        work = Path(directory)
        bench = work / "tb_repeated_write.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_repeated_write"],
            [ghdl, "-r", "--std=08", "tb_repeated_write", "--assert-level=error", "--stop-time=300ns"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            if "-r" in command:
                assert "VHDL_REPEATED_WRITE_PASS requests=2 acks=2 aw=2 w=2 b=2" in result.stdout
        print(f"scratch_bytes_before_cleanup={sum(p.stat().st_size for p in work.rglob('*') if p.is_file())}")
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
