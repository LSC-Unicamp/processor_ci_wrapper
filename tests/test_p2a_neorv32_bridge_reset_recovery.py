"""One selected NEORV32 bridge cancellation and distinct recovery check."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from core.neorv32_record_binding import PACKAGE_SHA256, render_record_bridge


PACKAGE = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32/rtl/core/neorv32_package.vhd')
GHDL_SHA256 = '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d'
BRIDGE_SHA256 = '0b32d8b5667ca340161c1cf87d07379f75cbb2e0a22e77c776d29273e8939701'


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _bench() -> str:
    declarations, assignments = render_record_bridge()
    return f'''library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
library neorv32;
use neorv32.neorv32_package.all;

entity tb_bridge_reset is end entity;
architecture sim of tb_bridge_reset is
  signal clk_core : std_logic := '0';
  signal rst_core : std_logic := '1';
  signal core_cyc, core_stb, core_we, core_ack : std_logic := '0';
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack : std_logic := '0';
  signal data_mem_sel : std_logic_vector(3 downto 0);
  signal data_mem_addr, data_mem_data_out : std_logic_vector(31 downto 0);
  signal data_mem_data_in : std_logic_vector(31 downto 0) := (others => '0');
{declarations}
begin
  clk_core <= not clk_core after 5 ns;
{assignments}
  stimulus : process
    variable ireq : bus_req_t := req_terminate_c;
    variable dreq : bus_req_t := req_terminate_c;
  begin
    ibus_req <= ireq;
    dbus_req <= dreq;
    wait until rising_edge(clk_core);
    wait for 1 ns;
    rst_core <= '0';
    ireq.addr := x"00000020";
    ireq.ben := "1111";
    ireq.stb := '1';
    dreq.addr := x"00000044";
    dreq.data := x"A1B2C3D4";
    dreq.ben := "0101";
    dreq.rw := '1';
    dreq.stb := '1';
    ibus_req <= ireq;
    dbus_req <= dreq;
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '1' and core_stb = '1' and core_addr = x"00000020"
      report "old instruction not captured" severity failure;
    assert data_mem_cyc = '1' and data_mem_stb = '1' and
           data_mem_addr = x"00000044" and data_mem_we = '1'
      report "old data write not captured" severity failure;
    ireq.stb := '0';
    dreq.stb := '0';
    ibus_req <= ireq;
    dbus_req <= dreq;
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '1' and data_mem_cyc = '1' and
           ibus_rsp.ack = '0' and dbus_rsp.ack = '0'
      report "old requests did not wait for ACK" severity failure;

    rst_core <= '1';
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' and
           ibus_rsp.ack = '0' and dbus_rsp.ack = '0'
      report "reset did not cancel both pending requests" severity failure;
    core_ack <= '1';
    data_mem_ack <= '1';
    core_data_in <= x"DEADBEEF";
    data_mem_data_in <= x"BAD0BAD0";
    rst_core <= '0';
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' and
           ibus_rsp.ack = '0' and dbus_rsp.ack = '0'
      report "old idle ACK produced a CPU response" severity failure;
    core_ack <= '0';
    data_mem_ack <= '0';

    ireq.addr := x"00000080";
    ireq.stb := '1';
    dreq.addr := x"000000A4";
    dreq.data := x"55667788";
    dreq.ben := "1010";
    dreq.stb := '1';
    ibus_req <= ireq;
    dbus_req <= dreq;
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '1' and core_addr = x"00000080" and core_sel = "1111"
      report "new instruction request mismatch" severity failure;
    assert data_mem_cyc = '1' and data_mem_addr = x"000000A4" and
           data_mem_data_out = x"55667788" and data_mem_sel = "1010"
      report "new data request mismatch" severity failure;
    ireq.stb := '0';
    dreq.stb := '0';
    ibus_req <= ireq;
    dbus_req <= dreq;
    for step in 1 to 2 loop
      wait until rising_edge(clk_core);
      wait for 1 ns;
      assert core_cyc = '1' and data_mem_cyc = '1' and
             core_addr = x"00000080" and data_mem_addr = x"000000A4" and
             ibus_rsp.ack = '0' and dbus_rsp.ack = '0'
        report "new requests changed or responded before fresh ACK" severity failure;
    end loop;
    core_ack <= '1';
    core_data_in <= x"12345678";
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '0' and ibus_rsp.ack = '1' and
           ibus_rsp.data = x"12345678" and data_mem_cyc = '1' and
           dbus_rsp.ack = '0'
      report "new instruction completion or role isolation mismatch" severity failure;
    core_ack <= '0';
    data_mem_ack <= '1';
    data_mem_data_in <= x"CAFEBABE";
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert ibus_rsp.ack = '0' and data_mem_cyc = '0' and
           dbus_rsp.ack = '1' and dbus_rsp.data = x"CAFEBABE"
      report "new data completion or duplicate instruction response" severity failure;
    data_mem_ack <= '0';
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert ibus_rsp.ack = '0' and dbus_rsp.ack = '0' and
           core_cyc = '0' and data_mem_cyc = '0'
      report "duplicate recovery response or request" severity failure;
    report "NEORV32_RESET_RECOVERY_PASS canceled=2 idle_old_ack=2 fresh=2"
      severity note;
    finish;
  end process;
end architecture;
'''


def test_neorv32_pending_reset_and_distinct_recovery(tmp_path: Path):
    bridge = Path(__file__).resolve().parents[1] / 'core/neorv32_record_binding.py'
    assert _sha(bridge) == BRIDGE_SHA256
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert _sha(PACKAGE) == PACKAGE_SHA256
    ghdl = Path(shutil.which('ghdl') or '')
    assert ghdl.is_file() and _sha(ghdl) == GHDL_SHA256
    bench = tmp_path / 'tb_bridge_reset.vhd'
    bench.write_text(_bench())
    argv = [
        [str(ghdl), '-a', '--std=08', '--work=neorv32', str(PACKAGE)],
        [str(ghdl), '-a', '--std=08', '-P.', str(bench)],
        [str(ghdl), '-e', '--std=08', '-P.', 'tb_bridge_reset'],
        [str(ghdl), '-r', '--std=08', '-P.', 'tb_bridge_reset', '--stop-time=200ns'],
    ]
    record = {'foundation': '6d519b6', 'package_sha256': PACKAGE_SHA256,
              'ghdl_sha256': GHDL_SHA256,
              'bridge_source_sha256': BRIDGE_SHA256,
              'bench_sha256': _sha(bench), 'calls': []}
    for index, command in enumerate(argv):
        time_file = tmp_path / f'time_{index}.txt'
        result = subprocess.run(
            ['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
             '-o', str(time_file), *command], cwd=tmp_path,
            capture_output=True, text=True, timeout=60,
        )
        record['calls'].append({
            'argv': command, 'returncode': result.returncode,
            'stdout': result.stdout, 'stderr': result.stderr,
            'time': time_file.read_text(),
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, f'GHDL step {index}: {result.stderr}'
    assert 'NEORV32_RESET_RECOVERY_PASS canceled=2 idle_old_ack=2 fresh=2' in record['calls'][-1]['stdout']
