"""Selected AHB SINGLE read/write/read ordering with an independent WB sink."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.vhd"
ADAPTER_SHA = "354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_ahb_alternating is end entity;
architecture sim of tb_ahb_alternating is
  signal clk, reset_n : std_logic := '0';
  signal haddr : std_logic_vector(31 downto 0) := (others => '0');
  signal htrans : std_logic_vector(1 downto 0) := "00";
  signal hwrite : std_logic := '0';
  signal hwdata : std_logic_vector(31 downto 0) := (others => '0');
  signal hready : std_logic := '0';
  signal hrdata, wb_adr, wb_dat_w : std_logic_vector(31 downto 0);
  signal hreadyout, wb_cyc, wb_stb, wb_we : std_logic;
  signal hresp : std_logic_vector(1 downto 0);
  signal wb_wstrb : std_logic_vector(3 downto 0);
  signal wb_ack : std_logic := '0';
  signal wb_dat_r : std_logic_vector(31 downto 0);
  signal request_count, ack_count, sample_count : integer := 0;
begin
  dut : entity work.ahb_to_wishbone
    generic map (HOLD_SINGLE_REQUEST => true, REQUIRE_VALID_HTRANS => true)
    port map (
      HCLK => clk, HRESETn => reset_n,
      HADDR => haddr, HTRANS => htrans, HWRITE => hwrite,
      HSIZE => "010", HBURST => "000", HPROT => "0000", HLOCK => '0',
      HWDATA => hwdata, HREADY => hready,
      HRDATA => hrdata, HREADYOUT => hreadyout, HRESP => hresp,
      wb_cyc => wb_cyc, wb_stb => wb_stb, wb_we => wb_we,
      wb_wstrb => wb_wstrb, wb_adr => wb_adr, wb_dat_w => wb_dat_w,
      wb_dat_r => wb_dat_r, wb_ack => wb_ack);

  wb_dat_r <= x"11223344" when ack_count = 0 else
              x"55667788" when ack_count = 2 else x"00000000";

  completed : process(clk)
  begin
    if rising_edge(clk) and reset_n = '1' and wb_ack = '1' then
      assert wb_cyc = '1' and wb_stb = '1' and sample_count = 2
        report "ACK without two stable WB samples" severity failure;
      ack_count <= ack_count + 1;
    end if;
  end process;

  -- ACK only after two checked, stable samples. The AHB master is separate.
  sink : process
  begin
    wait until falling_edge(clk);
    if reset_n = '1' and wb_cyc = '1' and wb_stb = '1' then
      assert wb_wstrb = "1111" and hresp = "00"
        report "WB strobe or AHB response mismatch" severity failure;
      case ack_count is
        when 0 =>
          assert wb_adr = x"00001040" and wb_we = '0'
            report "first read request mismatch" severity failure;
        when 1 =>
          assert wb_adr = x"00001044" and wb_we = '1' and
                 wb_dat_w = x"A1B2C3D4"
            report "middle write request/data mismatch" severity failure;
        when 2 =>
          assert wb_adr = x"00001048" and wb_we = '0'
            report "final read request mismatch" severity failure;
        when others =>
          assert false report "unsolicited fourth WB request" severity failure;
      end case;
      if sample_count = 0 then request_count <= request_count + 1; end if;
      assert sample_count < 2 report "duplicate held request sample" severity failure;
      sample_count <= sample_count + 1;
      wb_ack <= '1' when sample_count = 1 else '0';
    else
      sample_count <= 0;
      wb_ack <= '0';
    end if;
  end process;

  stimulus : process
    procedure tick is
    begin
      wait for 5 ns; clk <= '1'; wait for 1 ns;
      clk <= '0'; wait for 4 ns;
    end procedure;
    procedure issue(addr : std_logic_vector(31 downto 0);
                    wr : std_logic; data : std_logic_vector(31 downto 0)) is
    begin
      haddr <= addr; hwrite <= wr; htrans <= "10"; hready <= '1';
      wait for 5 ns; clk <= '1'; wait for 1 ns;
      -- AHB write data phase begins after the address acceptance edge.
      hwdata <= data; htrans <= "00"; hready <= '0';
      wait for 1 ns; -- settle HWDATA through the adapter before sink sampling
      clk <= '0'; wait for 3 ns;
      assert hreadyout = '0' and wb_cyc = '1' and wb_stb = '1'
        report "new address did not launch a held WB request" severity failure;
    end procedure;
  begin
    tick; -- reset edge
    reset_n <= '1';
    issue(x"00001040", '0', x"00000000");
    tick; tick; -- two sink samples followed by ACK edge
    assert request_count = 1 and ack_count = 1 and
           hreadyout = '1' and hrdata = x"11223344"
      report "first read completion mismatch" severity failure;

    issue(x"00001044", '1', x"A1B2C3D4");
    tick; tick;
    assert request_count = 2 and ack_count = 2 and hreadyout = '1'
      report "write completion mismatch" severity failure;

    issue(x"00001048", '0', x"00000000");
    tick; tick;
    assert request_count = 3 and ack_count = 3 and
           hreadyout = '1' and hrdata = x"55667788"
      report "final read completion mismatch" severity failure;
    tick; tick;
    assert request_count = 3 and ack_count = 3 and wb_cyc = '0' and
           wb_stb = '0' and wb_ack = '0'
      report "unsolicited request after three completions" severity failure;
    report "P1A_AHB_ALTERNATING_PASS requests=3 acks=3 reads=2 writes=1" severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 200 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_selected_ahb_single_alternating_read_write_read():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("GHDL unavailable for AHB protocol check")
    with tempfile.TemporaryDirectory(prefix="p1a-ahb-alternating-") as directory:
        work = Path(directory)
        bench = work / "tb_ahb_alternating.vhd"
        bench.write_text(BENCH)
        for argv in (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb_ahb_alternating"],
            [ghdl, "-r", "--std=08", "tb_ahb_alternating",
             "--assert-level=error", "--stop-time=200ns"],
        ):
            result = subprocess.run(argv, cwd=work, capture_output=True,
                                    text=True, timeout=30)
            assert result.returncode == 0, (argv, result.stdout, result.stderr)
        assert "P1A_AHB_ALTERNATING_PASS requests=3 acks=3 reads=2 writes=1" in result.stdout
