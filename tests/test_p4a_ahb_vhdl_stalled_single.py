"""Bounded original VHDL AHB SINGLE request-hold check under missing ACK."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.vhd"
PIN = "12c7ffdd8a122e225d00e0ddf9d0ffd9ff142298768e33b4d1618c9727b14c73"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_ahb_stalled_single is
  generic (WRITE_CASE : boolean := false);
end entity;

architecture sim of tb_ahb_stalled_single is
  signal clk, reset_n : std_logic := '0';
  signal hwrite : std_logic := '0';
  signal htrans : std_logic_vector(1 downto 0) := "00";
  signal hrdata, wb_adr, wb_dat_w : std_logic_vector(31 downto 0);
  signal hreadyout, wb_cyc, wb_stb, wb_we : std_logic;
  signal hresp : std_logic_vector(1 downto 0);
  signal wb_wstrb : std_logic_vector(3 downto 0);
  signal wb_ack : std_logic := '0';
  signal request_samples : integer := 0;
  signal early_withdrawal : std_logic := '0';
begin
  dut : entity work.ahb_to_wishbone
    port map (
      HCLK => clk, HRESETn => reset_n,
      HADDR => x"00001040", HTRANS => htrans, HWRITE => hwrite,
      HSIZE => "010", HBURST => "000", HPROT => "0000", HLOCK => '0',
      HWDATA => x"A1B2C3D4", HREADY => '1',
      HRDATA => hrdata, HREADYOUT => hreadyout, HRESP => hresp,
      wb_cyc => wb_cyc, wb_stb => wb_stb, wb_we => wb_we,
      wb_wstrb => wb_wstrb, wb_adr => wb_adr, wb_dat_w => wb_dat_w,
      wb_dat_r => x"C0FFEE12", wb_ack => wb_ack);

  -- This slave would ACK only after two consecutive stable request samples.
  -- It must never ACK a withdrawn request.
  sink : process
  begin
    wait until falling_edge(clk);
    if reset_n = '1' then
      if wb_cyc = '1' and wb_stb = '1' then
        assert wb_adr = x"00001040" and wb_wstrb = "1111"
          report "first WB request fields mismatch" severity failure;
        if WRITE_CASE then
          assert wb_we = '1' and wb_dat_w = x"A1B2C3D4"
            report "WB write fields mismatch" severity failure;
        else
          assert wb_we = '0' report "WB read direction mismatch" severity failure;
        end if;
        request_samples <= request_samples + 1;
        if request_samples = 1 then wb_ack <= '1'; end if;
      elsif request_samples = 1 then
        early_withdrawal <= '1';
      end if;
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
    reset_n <= '1';
    htrans <= "10";
    if WRITE_CASE then hwrite <= '1'; end if;
    tick; -- request appears for first slave sample
    assert request_samples = 1 and wb_cyc = '1' and wb_stb = '1' and
           wb_ack = '0' and hreadyout = '0'
      report "first request or wait phase mismatch" severity failure;
    tick; -- request disappears before the slave can ACK
    assert request_samples = 1 and early_withdrawal = '1' and
           wb_cyc = '0' and wb_stb = '0' and wb_ack = '0'
      report "withdrawal phase mismatch" severity failure;
    for i in 1 to 3 loop tick; end loop;
    assert request_samples = 1 and early_withdrawal = '1' and
           wb_cyc = '0' and wb_stb = '0' and wb_ack = '0' and
           hreadyout = '0' and hresp = "00"
      report "unexpected completion without slave ACK" severity failure;
    if WRITE_CASE then
      report "VHDL_AHB_STALLED_SINGLE_WRITE withdrawn=1 samples=1 ack=0 completion=0" severity note;
    else
      report "VHDL_AHB_STALLED_SINGLE_READ withdrawn=1 samples=1 ack=0 completion=0" severity note;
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


def test_vhdl_ahb_single_withdraws_stalled_read_and_write():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL AHB probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_ahb_vhdl_stalled_single_") as directory:
        work = Path(directory)
        bench = work / "tb_ahb_stalled_single.vhd"
        bench.write_text(BENCH)
        for command in (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_ahb_stalled_single"],
        ):
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
        for write_case, marker in (
            ("false", "VHDL_AHB_STALLED_SINGLE_READ withdrawn=1 samples=1 ack=0 completion=0"),
            ("true", "VHDL_AHB_STALLED_SINGLE_WRITE withdrawn=1 samples=1 ack=0 completion=0"),
        ):
            command = [ghdl, "-r", "--std=08", "tb_ahb_stalled_single",
                       f"-gWRITE_CASE={write_case}", "--assert-level=error", "--stop-time=100ns"]
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            assert marker in result.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN
