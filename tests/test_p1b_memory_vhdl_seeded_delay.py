"""Bounded seeded VHDL per-instance wait and cancellation evidence."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
MEMORY = ROOT / "internal/memory.vhd"
MEMORY_SHA = "78665abcab877a986ff0c30c1acdc6ca575971a9e893962495bfd8910fc8003d"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_memory_vhdl_seeded is end entity;
architecture test of tb_memory_vhdl_seeded is
  signal clk : std_logic := '0';
  signal cyc_a, stb_a, we_a, ack_a : std_logic := '0';
  signal cyc_b, stb_b, we_b, ack_b : std_logic := '0';
  signal cyc_f, stb_f, we_f, ack_f : std_logic := '0';
  signal cyc_z, stb_z, we_z, ack_z : std_logic := '0';
  signal addr_a, wdata_a, rdata_a : std_logic_vector(31 downto 0) := (others => '0');
  signal addr_b, wdata_b, rdata_b : std_logic_vector(31 downto 0) := (others => '0');
  signal addr_f, wdata_f, rdata_f : std_logic_vector(31 downto 0) := (others => '0');
  signal addr_z, wdata_z, rdata_z : std_logic_vector(31 downto 0) := (others => '0');
  signal count_a, count_b, count_f, count_z : natural := 0;
begin
  clk <= not clk after 5 ns;
  seeded_a : entity work.Memory
    generic map (ACK_DELAY_CYCLES => 5, ACK_DELAY_SEED => 2)
    port map (clk => clk, cyc_i => cyc_a, stb_i => stb_a, we_i => we_a,
              addr_i => addr_a, data_i => wdata_a, data_o => rdata_a, ack_o => ack_a);
  seeded_b : entity work.Memory
    generic map (ACK_DELAY_CYCLES => 5, ACK_DELAY_SEED => 2)
    port map (clk => clk, cyc_i => cyc_b, stb_i => stb_b, we_i => we_b,
              addr_i => addr_b, data_i => wdata_b, data_o => rdata_b, ack_o => ack_b);
  fixed_two : entity work.Memory
    generic map (ACK_DELAY_CYCLES => 2)
    port map (clk => clk, cyc_i => cyc_f, stb_i => stb_f, we_i => we_f,
              addr_i => addr_f, data_i => wdata_f, data_o => rdata_f, ack_o => ack_f);
  zero_default : entity work.Memory
    port map (clk => clk, cyc_i => cyc_z, stb_i => stb_z, we_i => we_z,
              addr_i => addr_z, data_i => wdata_z, data_o => rdata_z, ack_o => ack_z);

  sampled_acks : process(clk)
  begin
    if rising_edge(clk) then
      if ack_a = '1' then count_a <= count_a + 1; end if;
      if ack_b = '1' then count_b <= count_b + 1; end if;
      if ack_f = '1' then count_f <= count_f + 1; end if;
      if ack_z = '1' then count_z <= count_z + 1; end if;
    end if;
  end process;

  stimulus : process
    procedure edge is
    begin
      wait until rising_edge(clk);
      wait for 1 ns; -- inspect settled outputs after the completion edge
    end procedure;
  begin
    wait until falling_edge(clk); -- all request fields settle before capture
    cyc_a <= '1'; stb_a <= '1'; we_a <= '1';
    addr_a <= x"00000040"; wdata_a <= x"11111111";
    cyc_b <= '1'; stb_b <= '1'; we_b <= '1';
    addr_b <= x"00000080"; wdata_b <= x"DEADBEEF";
    cyc_f <= '1'; stb_f <= '1'; we_f <= '0'; addr_f <= x"000000C0";
    cyc_z <= '1'; stb_z <= '1'; we_z <= '1';
    addr_z <= x"000000C0"; wdata_z <= x"33333333";
    wait for 1 ns;
    assert ack_z = '1' and ack_a = '0' and ack_b = '0' and ack_f = '0'
      report "zero/fixed/seeded launch mismatch" severity failure;

    edge; -- first capture: seed 2 draws four cycles; fixed draws two
    assert count_z = 1 and ack_a = '0' and ack_b = '0' and ack_f = '0'
      report "first capture mismatch" severity failure;
    we_z <= '0';
    wait for 1 ns;
    assert ack_z = '1' and rdata_z = x"33333333"
      report "default immediate write/read changed" severity failure;
    cyc_z <= '0'; stb_z <= '0';

    edge; -- fixed countdown reaches one
    assert ack_f = '1' and ack_a = '0' and ack_b = '0' and ack_z = '0'
      report "fixed two-cycle wait changed" severity failure;
    cyc_b <= '0'; stb_b <= '0'; -- cancel B before its fourth-cycle ACK

    edge; -- fixed completion, B cancellation
    assert count_f = 1 and ack_f = '0' and ack_b = '0' and ack_a = '0'
      report "fixed completion or seeded cancellation mismatch" severity failure;
    cyc_f <= '0'; stb_f <= '0';

    edge; -- A countdown reaches one
    assert ack_a = '1' and ack_b = '0'
      report "seed 2 first wait must be four cycles" severity failure;
    edge; -- A first completion; B never completed
    assert count_a = 1 and count_b = 0 and ack_a = '0' and ack_b = '0'
      report "first seeded completion count mismatch" severity failure;

    -- A's successful write advances its own draw to one cycle. B's canceled
    -- write leaves B's first four-cycle draw available. Readback also proves
    -- the canceled write did not change B's backing memory.
    we_a <= '0';
    cyc_b <= '1'; stb_b <= '1'; we_b <= '0';
    edge;
    assert ack_a = '1' and ack_b = '0' and
           rdata_a = x"11111111" and rdata_b = x"00000000"
      report "independent seed draw or captured read data mismatch" severity failure;
    edge;
    assert count_a = 2 and ack_a = '0' and ack_b = '0'
      report "seed 2 second wait must be one cycle" severity failure;
    cyc_a <= '0'; stb_a <= '0';
    edge; -- B countdown two
    assert ack_b = '0' report "B early ACK after cancellation" severity failure;
    edge; -- B countdown one
    assert ack_b = '1' and rdata_b = x"00000000"
      report "B did not reuse first draw" severity failure;
    edge; -- B completion
    assert count_b = 1 and ack_b = '0'
      report "B completion count mismatch" severity failure;
    cyc_b <= '0'; stb_b <= '0';
    edge;
    assert count_a = 2 and count_b = 1 and count_f = 1 and count_z = 1 and
           ack_a = '0' and ack_b = '0' and ack_f = '0' and ack_z = '0'
      report "unsolicited or duplicate ACK" severity failure;
    report "P1B_VHDL_SEEDED_PASS A=4,1 B=cancel,4 fixed=2 zero=0 acks=2,1,1,1"
      severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 150 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
"""


def test_vhdl_seeded_per_instance_wait_and_controls():
    assert hashlib.sha256(MEMORY.read_bytes()).hexdigest() == MEMORY_SHA
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("GHDL unavailable for seeded VHDL responder check")
    with tempfile.TemporaryDirectory(prefix="p1b-vhdl-seeded-") as directory:
        work = Path(directory)
        bench = work / "tb_memory_vhdl_seeded.vhd"
        bench.write_text(BENCH)
        for argv in (
            [ghdl, "-a", "--std=08", str(MEMORY), str(bench)],
            [ghdl, "-e", "--std=08", "tb_memory_vhdl_seeded"],
            [ghdl, "-r", "--std=08", "tb_memory_vhdl_seeded",
             "--assert-level=error", "--stop-time=150ns"],
        ):
            result = subprocess.run(argv, cwd=work, capture_output=True,
                                    text=True, timeout=30)
            assert result.returncode == 0, (argv, result.stdout, result.stderr)
        assert "P1B_VHDL_SEEDED_PASS A=4,1 B=cancel,4 fixed=2 zero=0 acks=2,1,1,1" in result.stdout
        print(result.stdout.strip())
