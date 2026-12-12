"""Bounded VHDL AHB IDLE/HWRITE and NONSEQ transfer-validity check."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.vhd"
PIN = "354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_ahb_validity is
  generic (
    STRICT_CASE : boolean := false;
    VALID_CASE : boolean := false
  );
end entity;

architecture sim of tb_ahb_validity is
  signal clk, reset_n : std_logic := '0';
  signal htrans : std_logic_vector(1 downto 0) := "00";
  signal hwrite : std_logic := '0';
  signal hrdata, wb_adr, wb_dat_w : std_logic_vector(31 downto 0);
  signal hreadyout, wb_cyc, wb_stb, wb_we : std_logic;
  signal hresp : std_logic_vector(1 downto 0);
  signal wb_wstrb : std_logic_vector(3 downto 0);
  signal wb_ack : std_logic := '0';
  signal request_count, ack_count : integer := 0;
begin
  dut : entity work.ahb_to_wishbone
    generic map (REQUIRE_VALID_HTRANS => STRICT_CASE)
    port map (
      HCLK => clk, HRESETn => reset_n,
      HADDR => x"00001040", HTRANS => htrans, HWRITE => hwrite,
      HSIZE => "010", HBURST => "000", HPROT => "0000", HLOCK => '0',
      HWDATA => x"A1B2C3D4", HREADY => '1',
      HRDATA => hrdata, HREADYOUT => hreadyout, HRESP => hresp,
      wb_cyc => wb_cyc, wb_stb => wb_stb, wb_we => wb_we,
      wb_wstrb => wb_wstrb, wb_adr => wb_adr, wb_dat_w => wb_dat_w,
      wb_dat_r => x"C0FFEE12", wb_ack => wb_ack);

  monitor : process(clk)
  begin
    if rising_edge(clk) and reset_n = '1' and wb_ack = '1' then
      assert wb_cyc = '1' and wb_stb = '1'
        report "ACK without qualified request" severity failure;
      ack_count <= ack_count + 1;
    end if;
  end process;

  -- Independent slave ACKs one observed WB request after one falling sample.
  sink : process
  begin
    wait until falling_edge(clk);
    if reset_n = '1' then
      if wb_cyc = '1' and wb_stb = '1' then
        assert request_count = 0 and wb_we = '1' and
               wb_adr = x"00001040" and wb_wstrb = "1111" and
               wb_dat_w = x"A1B2C3D4"
          report "unexpected or malformed WB request" severity failure;
        request_count <= request_count + 1;
        wb_ack <= '1';
      else
        wb_ack <= '0';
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
    hwrite <= '1';
    if VALID_CASE then htrans <= "10"; end if;
    tick; -- start or reject the offered transfer
    hwrite <= '0'; htrans <= "00";
    if STRICT_CASE and not VALID_CASE then
      assert request_count = 0 and ack_count = 0 and wb_cyc = '0' and
             wb_stb = '0' and wb_ack = '0' and hreadyout = '1'
        report "strict IDLE/HWRITE-high launched WB" severity failure;
      for i in 1 to 3 loop tick; end loop;
      assert request_count = 0 and ack_count = 0 and wb_cyc = '0' and
             wb_stb = '0' and hreadyout = '1'
        report "strict invalid transfer later launched" severity failure;
      report "VHDL_AHB_STRICT_IDLE_SUPPRESSED requests=0 acks=0" severity note;
    else
      assert request_count = 1 and ack_count = 0 and wb_cyc = '1' and
             wb_stb = '1' and wb_ack = '1' and hreadyout = '0'
        report "offered transfer did not reach independent slave" severity failure;
      tick; -- one slave ACK consumed
      assert request_count = 1 and ack_count = 1 and wb_cyc = '0' and
             wb_stb = '0' and wb_ack = '0' and hreadyout = '1'
        report "WB completion mismatch" severity failure;
      if VALID_CASE then
        report "VHDL_AHB_STRICT_NONSEQ_COMPLETED requests=1 acks=1" severity note;
      else
        report "VHDL_AHB_DEFAULT_IDLE_WRONGLY_COMPLETED requests=1 acks=1" severity note;
      end if;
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


def test_vhdl_ahb_default_idle_and_selected_validity_gate():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL AHB validity probe unavailable: GHDL absent")
    with tempfile.TemporaryDirectory(prefix="p4a_ahb_vhdl_validity_") as directory:
        work = Path(directory)
        bench = work / "tb_ahb_validity.vhd"
        bench.write_text(BENCH)
        for command in (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_ahb_validity"],
        ):
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
        for strict, valid, marker in (
            ("false", "false", "VHDL_AHB_DEFAULT_IDLE_WRONGLY_COMPLETED requests=1 acks=1"),
            ("true", "false", "VHDL_AHB_STRICT_IDLE_SUPPRESSED requests=0 acks=0"),
            ("true", "true", "VHDL_AHB_STRICT_NONSEQ_COMPLETED requests=1 acks=1"),
        ):
            command = [ghdl, "-r", "--std=08", "tb_ahb_validity",
                       f"-gSTRICT_CASE={strict}", f"-gVALID_CASE={valid}",
                       "--assert-level=error", "--stop-time=100ns"]
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            assert marker in result.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN
