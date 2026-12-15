"""One bounded GHDL check of the selected VHDL Memory delayed responder."""

import hashlib
from pathlib import Path
import shutil
import subprocess

from core.hdl_process import _render_vhdl_verification_top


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


MASKED_BENCH = r"""library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb_memory_vhdl_mask is end entity;
architecture test of tb_memory_vhdl_mask is
  signal clk : std_logic := '0';
  signal cyc0, stb0, we0 : std_logic := '0';
  signal cyc2, stb2, we2 : std_logic := '0';
  signal sel : std_logic_vector(3 downto 0) := (others => '1');
  signal addr : std_logic_vector(31 downto 0) := x"00000040";
  signal wdata : std_logic_vector(31 downto 0) := (others => '0');
  signal legacy_data, masked_data, delayed_data : std_logic_vector(31 downto 0);
  signal legacy_ack, masked_ack, delayed_ack : std_logic;
begin
  clk <= not clk after 5 ns;
  legacy : entity work.Memory
    port map (clk => clk, cyc_i => cyc0, stb_i => stb0, we_i => we0,
              sel_i => sel, addr_i => addr, data_i => wdata,
              data_o => legacy_data, ack_o => legacy_ack);
  masked : entity work.Memory
    generic map (BYTE_MASK_OPT_IN => true)
    port map (clk => clk, cyc_i => cyc0, stb_i => stb0, we_i => we0,
              sel_i => sel, addr_i => addr, data_i => wdata,
              data_o => masked_data, ack_o => masked_ack);
  delayed : entity work.Memory
    generic map (BYTE_MASK_OPT_IN => true, ACK_DELAY_CYCLES => 2)
    port map (clk => clk, cyc_i => cyc2, stb_i => stb2, we_i => we2,
              sel_i => sel, addr_i => addr, data_i => wdata,
              data_o => delayed_data, ack_o => delayed_ack);

  stimulus : process
    procedure write_all(mask : std_logic_vector(3 downto 0);
                        value : std_logic_vector(31 downto 0)) is
    begin
      wait until falling_edge(clk);
      sel <= mask; wdata <= value; we0 <= '1'; we2 <= '1';
      cyc0 <= '1'; stb0 <= '1'; cyc2 <= '1'; stb2 <= '1';
      wait for 1 ns;
      assert legacy_ack = '1' and masked_ack = '1' and delayed_ack = '0'
        report "write launch ACK" severity failure;
      wait until rising_edge(clk); wait for 1 ns;
      cyc0 <= '0'; stb0 <= '0';
      wait until rising_edge(clk); wait for 1 ns;
      assert delayed_ack = '1' report "early/late delayed mask ACK" severity failure;
      wait until rising_edge(clk); wait for 1 ns;
      cyc2 <= '0'; stb2 <= '0';
      assert delayed_ack = '0' report "duplicate delayed mask ACK" severity failure;
    end procedure;
  begin
    write_all("1111", x"11223344");
    write_all("0010", x"0000AA00");
    write_all("1100", x"BBCC0000");
    wait until falling_edge(clk);
    we0 <= '0'; we2 <= '0'; cyc0 <= '1'; stb0 <= '1';
    cyc2 <= '1'; stb2 <= '1';
    wait for 1 ns;
    assert legacy_ack = '1' and masked_ack = '1' and delayed_ack = '0'
      report "read launch ACK" severity failure;
    assert legacy_data = x"BBCC0000"
      report "omitted/default whole-word behavior changed" severity failure;
    assert masked_data = x"BBCCAA44"
      report "zero-delay byte/halfword masked readback" severity failure;
    wait until rising_edge(clk); wait for 1 ns;
    cyc0 <= '0'; stb0 <= '0';
    wait until rising_edge(clk); wait for 1 ns;
    assert delayed_ack = '1' and delayed_data = x"BBCCAA44"
      report "delayed byte/halfword masked readback" severity failure;
    wait until rising_edge(clk); wait for 1 ns;
    cyc2 <= '0'; stb2 <= '0';
    assert delayed_ack = '0' report "duplicate delayed read ACK" severity failure;
    report "VHDL_MASK_PASS legacy=BBCC0000 selected=BBCCAA44"
      severity note;
    finish;
  end process;
  watchdog : process
  begin
    wait for 300 ns;
    assert false report "masked memory watchdog" severity failure;
  end process;
end architecture;
"""


def test_selected_vhdl_byte_mask_and_legacy_whole_word(tmp_path):
    assert hashlib.sha256(MEMORY.read_bytes()).hexdigest() == (
        "6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4")
    for dual, digest in (
        (False, "d5373e72c77b6fce8dc98dffeb626977b0ec5940db92bc333bd0fb7ee8ff5bb0"),
        (True, "29d80ca68f4ea24ee2e16a02c36cdb39cb0d57a2022f3ac8c933c3f6b0f2cafc"),
    ):
        default = _render_vhdl_verification_top(dual)
        assert hashlib.sha256(default.encode()).hexdigest() == digest
        selected = _render_vhdl_verification_top(dual, byte_mask_opt_in=True)
        count = 2 if dual else 1
        assert selected.count("BYTE_MASK_OPT_IN => true") == count
        assert selected.count("sel_i  =>") == count
        assert selected.count("core_sel      => core_sel") == 1
        assert selected.count("data_mem_sel      => data_mem_sel") == (1 if dual else 0)
    ghdl = shutil.which("ghdl")
    assert ghdl is not None
    bench = tmp_path / "tb_memory_vhdl_mask.vhd"
    bench.write_text(MASKED_BENCH)
    for command in (
        [ghdl, "-a", "--std=08", str(MEMORY), str(bench)],
        [ghdl, "-e", "--std=08", "tb_memory_vhdl_mask"],
        [ghdl, "-r", "--std=08", "tb_memory_vhdl_mask", "--stop-time=300ns"],
    ):
        result = subprocess.run(command, cwd=tmp_path, capture_output=True,
                                text=True, timeout=30)
        assert result.returncode == 0, (command, result.stdout, result.stderr)
    assert "VHDL_MASK_PASS legacy=BBCC0000 selected=BBCCAA44" in result.stdout
