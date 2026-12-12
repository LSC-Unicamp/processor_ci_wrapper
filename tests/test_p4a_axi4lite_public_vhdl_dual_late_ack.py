"""One selected generated VHDL dual reset cancellation with independent late ACKs."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS
from test_p4a_axi4lite_public_vhdl_dual_optin import CORE_DUAL, DATA_PORTS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': 'ebb3fae15b18d0b6bc5cafac12e9c774f4faa3b32059707c0916e5d4b8c0200c',
    'core/make_wrapper.py': '08453d2ad1d3738f0c703fdf8875d4a1c191ecad60817f73e6cc85e138cd6be8',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4lite_to_wishbone.vhd': '5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b',
    'templates/wrapper_vhdl.j2': '178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
    'tests/test_p4a_axi4lite_public_vhdl_dual_optin.py': 'cd3b2e049760b0dd03d3952385b503fa9024887c28e57619017149748fedacaf',
}


def replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new, 1)


MONITOR = """
  monitor : process(clk_i)
  begin
    if rising_edge(clk_i) then
      if rst_ni = '1' then
        if not core_sent and AWVALID = '1' and WVALID = '1' and
           AWREADY = '1' and WREADY = '1' then core_sent <= true; end if;
        if not data_sent and DATA_ARVALID = '1' and DATA_ARREADY = '1' then
          data_sent <= true;
        end if;
        if canceled then
          assert BVALID = '0' and RVALID = '0' and
                 DATA_BVALID = '0' and DATA_RVALID = '0'
            report "late ACK leaked AXI response" severity failure;
          if post_count = 3 and not reported then
            assert core_sent and data_sent report "missing AXI launches" severity failure;
            report "PROCESSOR_DUAL_LATE_ACK_CLEAN" severity note;
            reported <= true;
          end if;
          post_count <= post_count + 1;
        end if;
      elsif core_sent and data_sent then
        canceled <= true;
      end if;
    end if;
  end process;
"""


def selected_core() -> str:
    text = replace_once(CORE_DUAL, 'architecture rtl of fixture_core is\nbegin',
                        '''architecture rtl of fixture_core is
  signal core_sent, data_sent, canceled, reported : boolean := false;
  signal post_count : natural := 0;
begin''')
    text = replace_once(text, "AWADDR <= (others => '0'); AWPROT <= (others => '0'); AWVALID <= '0';",
                        "AWADDR <= x\"00001040\"; AWPROT <= \"000\";\n"
                        "  AWVALID <= '0' when core_sent else '1';")
    text = replace_once(text, "WDATA <= (others => '0'); WSTRB <= (others => '0'); WVALID <= '0';",
                        "WDATA <= x\"12345678\"; WSTRB <= \"1110\";\n"
                        "  WVALID <= '0' when core_sent else '1';")
    text = replace_once(text, "DATA_BREADY <= '0'; DATA_ARADDR <= (others => '0');",
                        "DATA_BREADY <= '0'; DATA_ARADDR <= x\"00003000\";")
    text = replace_once(text, "DATA_ARPROT <= (others => '0'); DATA_ARVALID <= '0'; DATA_RREADY <= '0';",
                        "DATA_ARPROT <= \"000\";\n"
                        "  DATA_ARVALID <= '0' when data_sent else '1'; DATA_RREADY <= '0';")
    return replace_once(text, 'end architecture;', MONITOR + 'end architecture;')


BENCH = r"""library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we, core_ack : std_logic := '0';
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack : std_logic := '0';
  signal data_mem_sel : std_logic_vector(3 downto 0);
  signal data_mem_addr, data_mem_data_out : std_logic_vector(31 downto 0);
  signal core_seen, data_seen, core_late, data_late : natural := 0;
begin
  clk <= not clk after 5 ns;
  dut : entity work.processorci_top
    port map (
      sys_clk => clk, rst_n => rst_n,
      core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
      core_sel => core_sel, core_addr => core_addr,
      core_data_out => core_data_out, core_data_in => (others => '0'),
      core_ack => core_ack,
      data_mem_cyc => data_mem_cyc, data_mem_stb => data_mem_stb,
      data_mem_we => data_mem_we, data_mem_sel => data_mem_sel,
      data_mem_addr => data_mem_addr, data_mem_data_out => data_mem_data_out,
      data_mem_data_in => x"CAFEBABE", data_mem_ack => data_mem_ack
    );

  independent_sinks : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' then
      if core_cyc = '1' and core_stb = '1' then
        assert core_we = '1' and core_addr = x"00001040" and
               core_data_out = x"12345678" and core_sel = "1110"
          report "core WB request fields changed" severity failure;
        if core_seen = 0 then core_seen <= 1; end if;
      end if;
      if data_mem_cyc = '1' and data_mem_stb = '1' then
        assert data_mem_we = '0' and data_mem_addr = x"00003000"
          report "data WB request fields changed" severity failure;
        if data_seen = 0 then data_seen <= 1; end if;
      end if;
      if core_ack = '1' then
        assert core_cyc = '0' and core_stb = '0'
          report "core late ACK qualified as active" severity failure;
        core_late <= core_late + 1;
      end if;
      if data_mem_ack = '1' then
        assert data_mem_cyc = '0' and data_mem_stb = '0'
          report "data late ACK qualified as active" severity failure;
        data_late <= data_late + 1;
      end if;
    end if;
  end process;

  stimulus : process
  begin
    wait for 12 ns;
    rst_n <= '1';
    wait until core_cyc = '1' and data_mem_cyc = '1';
    wait until rising_edge(clk);
    wait for 1 ns;
    assert core_seen = 1 and data_seen = 1
      report "both independent WB requests were not sampled" severity failure;
    rst_n <= '0';
    wait for 1 ns;
    assert core_cyc = '0' and core_stb = '0' and
           data_mem_cyc = '0' and data_mem_stb = '0'
      report "reset did not cancel both requests" severity failure;
    core_ack <= '1';
    wait for 12 ns;
    rst_n <= '1';
    wait until rising_edge(clk);
    wait for 1 ns;
    assert core_late = 1 and data_late = 0 and
           core_cyc = '0' and data_mem_cyc = '0'
      report "core late ACK leaked completion" severity failure;
    core_ack <= '0';
    data_mem_ack <= '1';
    wait until rising_edge(clk);
    wait for 1 ns;
    assert core_late = 1 and data_late = 1 and
           core_cyc = '0' and data_mem_cyc = '0'
      report "data late ACK leaked completion" severity failure;
    data_mem_ack <= '0';
    wait for 55 ns;
    assert core_seen = 1 and data_seen = 1 and
           core_late = 1 and data_late = 1 and
           core_cyc = '0' and data_mem_cyc = '0'
      report "late ACK caused duplicate request" severity failure;
    report "DUAL_LATE_ACK_RESET_PASS core_requests=1 data_requests=1 core_late=1 data_late=1"
      severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 200 ns;
    assert false report "dual late ACK watchdog" severity failure;
  end process;
end architecture;
"""


def test_dual_reset_fixture_source_roles():
    core = selected_core()
    assert core.count('DATA_ARVALID <=') == 1
    assert core.count('  AWVALID <=') == 1
    assert 'PROCESSOR_DUAL_LATE_ACK_CLEAN' in core
    assert 'core_late = 1 and data_late = 1' in BENCH


def test_selected_dual_reset_with_independent_late_acks(tmp_path: Path):
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    ghdl = shutil.which('ghdl')
    assert ghdl
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir(); config.mkdir()
    core = source / 'fixture_core.vhd'
    core.write_text(selected_core())
    (config / 'fixture.json').write_text(json.dumps({
        'files': [core.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True},
        'connections': {name: name for name in PORTS + DATA_PORTS},
    }))
    with mock.patch.object(main, 'process_vhdl', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    wrapper = output / 'fixture.vhd'
    assert wrapper.read_text().count('DECOUPLED_WRITE_OPT_IN => true') == 2
    bench = tmp_path / 'tb.vhd'
    bench.write_text(BENCH)
    commands = [
        [ghdl, '-a', '--std=08', str(ROOT / 'internal/axi4lite_to_wishbone.vhd'),
         str(core), str(wrapper), str(bench)],
        [ghdl, '-e', '--std=08', 'tb'],
        [ghdl, '-r', '--std=08', 'tb', '--assert-level=error', '--stop-time=200ns'],
    ]
    record = {'source_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
              'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
              'calls': []}
    for index, argv in enumerate(commands):
        metric = tmp_path / f'time_{index}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90)
        record['calls'].append({
            'argv': argv, 'returncode': result.returncode,
            'time': metric.read_text().strip(),
            'stdout': result.stdout[-6000:], 'stderr': result.stderr[-3000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, f'GHDL step {index}: {result.stderr} {result.stdout}'
    assert record['calls'][-1]['stdout'].count('PROCESSOR_DUAL_LATE_ACK_CLEAN') == 1
    assert record['calls'][-1]['stdout'].count('DUAL_LATE_ACK_RESET_PASS') == 1
