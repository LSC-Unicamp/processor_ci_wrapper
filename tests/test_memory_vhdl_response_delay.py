"""One bounded GHDL check of the selected VHDL Memory delayed responder."""

from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
MEMORY = ROOT / "internal/memory.vhd"

BENCH = r"""library ieee;
use ieee.std_logic_1164.all;

entity tb_memory_vhdl_delay is end entity;
architecture test of tb_memory_vhdl_delay is
  signal clk : std_logic := '0';
  signal cyc0, stb0, we0, ack0 : std_logic := '0';
  signal cyc2, stb2, we2, ack2 : std_logic := '0';
  signal addr0, data0, read0 : std_logic_vector(31 downto 0) := (others => '0');
  signal addr2, data2, read2 : std_logic_vector(31 downto 0) := (others => '0');
  signal count0, count2 : natural := 0;
begin
  clk <= not clk after 5 ns;
  legacy : entity work.Memory
    port map (clk => clk, cyc_i => cyc0, stb_i => stb0, we_i => we0,
              addr_i => addr0, data_i => data0, data_o => read0, ack_o => ack0);
  delayed : entity work.Memory
    generic map (ACK_DELAY_CYCLES => 2)
    port map (clk => clk, cyc_i => cyc2, stb_i => stb2, we_i => we2,
              addr_i => addr2, data_i => data2, data_o => read2, ack_o => ack2);

  sample : process(clk)
  begin
    if rising_edge(clk) then
      if ack0 = '1' then count0 <= count0 + 1; end if;
      if ack2 = '1' then count2 <= count2 + 1; end if;
    end if;
  end process;

  stimulus : process
  begin
    wait for 11 ns;
    cyc0 <= '1'; stb0 <= '1'; we0 <= '1';
    addr0 <= x"00000040"; data0 <= x"11223344";
    cyc2 <= '1'; stb2 <= '1'; we2 <= '1';
    addr2 <= x"00000040"; data2 <= x"11223344";
    wait for 1 ns;
    assert ack0 = '1' and ack2 = '0' report "default/delayed launch" severity failure;
    wait for 9 ns;
    cyc0 <= '0'; stb0 <= '0';
    assert ack2 = '0' report "early delayed write ACK" severity failure;
    wait for 10 ns;
    cyc0 <= '1'; stb0 <= '1'; we0 <= '0';
    assert ack2 = '1' report "missing delayed write ACK" severity failure;
    wait for 1 ns;
    assert ack0 = '1' and read0 = x"11223344"
      report "legacy immediate readback" severity failure;
    wait for 9 ns;
    cyc0 <= '0'; stb0 <= '0'; cyc2 <= '0'; stb2 <= '0';
    assert ack2 = '0' report "duplicate delayed write ACK" severity failure;

    wait for 10 ns;
    cyc2 <= '1'; stb2 <= '1'; we2 <= '0'; addr2 <= x"00000040";
    wait for 10 ns;
    assert ack2 = '0' report "early delayed read ACK" severity failure;
    wait for 10 ns;
    assert ack2 = '1' and read2 = x"11223344"
      report "delayed read data/ACK" severity failure;
    wait for 10 ns;
    cyc2 <= '0'; stb2 <= '0';

    wait for 10 ns;
    cyc2 <= '1'; stb2 <= '1'; we2 <= '1';
    data2 <= x"DEADBEEF";
    wait for 10 ns;
    assert ack2 = '0' report "early cancelable write ACK" severity failure;
    wait for 10 ns;
    cyc2 <= '0'; stb2 <= '0';
    wait for 1 ns;
    assert ack2 = '0' report "withdrawn request ACK" severity failure;
    wait for 9 ns;
    assert ack2 = '0' report "late canceled ACK" severity failure;

    cyc2 <= '1'; stb2 <= '1'; we2 <= '0';
    wait for 10 ns;
    assert ack2 = '0' report "early readback ACK" severity failure;
    wait for 10 ns;
    assert ack2 = '1' and read2 = x"11223344"
      report "canceled write changed memory" severity failure;
    wait for 10 ns;
    cyc2 <= '0'; stb2 <= '0';
    wait for 10 ns;
    assert count0 = 2 and count2 = 3
      report "response count mismatch" severity failure;
    report "VHDL_DELAY_PASS default=2 delayed=3 canceled=0" severity note;
    wait;
  end process;
end architecture;
"""


def test_default_and_two_cycle_vhdl_responder(tmp_path):
    ghdl = shutil.which("ghdl")
    assert ghdl is not None
    bench = tmp_path / "tb_memory_vhdl_delay.vhd"
    bench.write_text(BENCH)
    commands = (
        [ghdl, "-a", "--std=08", str(MEMORY), str(bench)],
        [ghdl, "-e", "--std=08", "tb_memory_vhdl_delay"],
        [ghdl, "-r", "--std=08", "tb_memory_vhdl_delay", "--stop-time=170ns"],
    )
    results = []
    for command in commands:
        result = subprocess.run(command, cwd=tmp_path, capture_output=True,
                                text=True, timeout=30)
        results.append(result)
        if result.returncode:
            break
    assert all(result.returncode == 0 for result in results), results
    assert "VHDL_DELAY_PASS default=2 delayed=3 canceled=0" in results[-1].stdout
