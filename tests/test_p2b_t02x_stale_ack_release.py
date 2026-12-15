"""Pinned selected T02x bridge reset-release stale-ACK negative oracle."""

import hashlib
import gzip
import json
import re
import shutil
import subprocess
from pathlib import Path

import main


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x')
CONFIG = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/T02x.json')
CONFIG_SHA256 = 'e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843'
BRIDGE_SHA256 = 'f084c12f78524caede3c09b8f2363146ede0dae674cb3770b7e585b83b4ae560'
HISTORICAL_FIXTURE = ROOT / 'tests/fixtures/t02x_stale_ack_pre_rearm.vhd.gz'
HISTORICAL_FIXTURE_SHA256 = '8e18e704ba4187d474187206fef9fd5dd81b20e7f32d8180d71ddd9764ce9f41'

BENCH = r"""library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
  signal clk_core : std_logic := '0';
  signal rst_core : std_logic := '1';
  signal core_cyc, core_stb, core_ack : std_logic := '0';
  signal core_addr, core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack : std_logic := '0';
  signal data_mem_sel : std_logic_vector(3 downto 0) := (others => '0');
  signal data_mem_addr, data_mem_data_out, data_mem_data_in :
    std_logic_vector(31 downto 0) := (others => '0');
__DECLARATIONS__
begin
  clk_core <= not clk_core after 5 ns;
  core_stb <= core_cyc;
  data_mem_stb <= data_mem_cyc;
__LOGIC__

  -- The independent sink's old completion is deliberately held into the
  -- newly selected request. It issues no completion for address 0x14/0x40.
  old_sink : process
  begin
    wait until core_cyc = '1' and data_mem_cyc = '1';
    assert core_addr = x"00000010" and data_mem_addr = x"0000003C"
      report "old requests not observed" severity failure;
    wait until rst_core = '1';
    core_data_in <= x"A5A5A5A5";
    data_mem_data_in <= x"5A5A5A5A";
    core_ack <= '1'; data_mem_ack <= '1';
    wait for 40 ns;
    core_ack <= '0'; data_mem_ack <= '0';
    wait;
  end process;

  stimulus : process
  begin
    wait for 20 ns;
    rst_core <= '0';
    t02x_req <= '1'; t02x_addr <= x"00000010";
    t02x_data_req <= '1'; t02x_data_we <= '1'; t02x_data_be <= "1111";
    t02x_data_addr <= x"0000003C";
    t02x_data_wdata <= x"00000005";
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and data_mem_cyc = '1'
      report "first held requests absent" severity failure;
    t02x_req <= '0'; t02x_data_req <= '0';
    rst_core <= '1';
    wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0'
      report "reset failed to cancel requests" severity failure;
    wait until rising_edge(clk_core); wait for 1 ns;
    assert t02x_valid = '0' and t02x_data_valid = '0'
      report "old ACK captured during reset" severity failure;
    rst_core <= '0';
    t02x_req <= '1'; t02x_addr <= x"00000014";
    t02x_data_req <= '1'; t02x_data_we <= '0'; t02x_data_be <= "0011";
    t02x_data_addr <= x"00000040";
    t02x_data_wdata <= x"00000009";
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and core_addr = x"00000014" and
           data_mem_cyc = '1' and data_mem_addr = x"00000040"
      report "new distinct requests absent" severity failure;
    t02x_req <= '0'; t02x_data_req <= '0';
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_ack = '1' and data_mem_ack = '1'
      report "old ACK not held into new request" severity failure;
    assert core_cyc = '0' and data_mem_cyc = '0' and
           t02x_valid = '1' and t02x_data_valid = '1' and
           t02x_response_word = x"A5A5A5A5" and
           t02x_data_response_word = x"5A5A5A5A"
      report "stale ACK did not complete new request" severity failure;
    report "T02X_STALE_ACK_CAPTURED_AFTER_RESET" severity note;
    stop;
  end process;
end architecture;
"""


def test_exact_selected_preflight_and_source():
    assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == CONFIG_SHA256
    assert hashlib.sha256((ROOT / 'core/t02x_held_bridge.py').read_bytes()).hexdigest() == BRIDGE_SHA256
    assert hashlib.sha256(HISTORICAL_FIXTURE.read_bytes()).hexdigest() == HISTORICAL_FIXTURE_SHA256
    assert hashlib.sha256(gzip.decompress(HISTORICAL_FIXTURE.read_bytes())).hexdigest() == \
        '8a61aa97c692df96c9c6850b88752a0b18c2be78013e438d46b687a084124263'
    selected = json.loads(CONFIG.read_text())
    assert main._preflight_t02x_readonly_instruction_opt_in(selected, 'T02x',
                                                            str(SOURCE), False, True)
    assert BENCH.count('__DECLARATIONS__') == 1
    assert BENCH.count('__LOGIC__') == 1


def test_stale_ack_release_negative_once(tmp_path: Path):
    test_exact_selected_preflight_and_source()
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    ghdl = shutil.which('ghdl')
    assert ghdl
    source = tmp_path / 'tb.vhd'
    source.write_bytes(gzip.decompress(HISTORICAL_FIXTURE.read_bytes()))
    calls = []
    for argv in ([ghdl, '-a', '--std=08', str(source)],
                 [ghdl, '-e', '--std=08', 'tb'],
                 [ghdl, '-r', '--std=08', 'tb', '--assert-level=error', '--stop-time=100ns']):
        metric = tmp_path / f'time_{len(calls)}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True, timeout=60)
        calls.append({'argv': argv, 'returncode': result.returncode,
                      'time': metric.read_text().strip(), 'stdout': result.stdout,
                      'stderr': result.stderr,
                      'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*')
                                           if p.is_file())})
        (tmp_path / 'checkpoint.json').write_text(json.dumps({
            'fixture_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'calls': calls}, indent=2) + '\n')
        assert result.returncode == 0, (result.stdout, result.stderr)
    assert 'T02X_STALE_ACK_CAPTURED_AFTER_RESET' in calls[-1]['stdout']
