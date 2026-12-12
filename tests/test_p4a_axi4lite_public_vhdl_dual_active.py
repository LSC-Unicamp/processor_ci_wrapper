"""One bounded generated VHDL AXI4-Lite dual true opt-in transaction."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_vhdl_core_active import CORE as SINGLE_CORE, BENCH as SINGLE_BENCH
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS
from test_p4a_axi4lite_public_vhdl_dual_optin import DATA_DECLARATIONS, DATA_PORTS, _render as render_dual


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '8851b66e2fb9ce1a1723a41c63e297e88a513e61f7b4c5fafe4f3d903077a295',
    'core/make_wrapper.py': 'c26570612315180c5f3c227f7b796c0c8146738278c1679e9c7b5134e1208be2',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4lite_to_wishbone.vhd': '5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b',
    'templates/wrapper_vhdl.j2': '178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
    'tests/test_p4a_axi4lite_public_vhdl_core_active.py': 'cdd2aaf70de7c437eb8ba88d2b714315f40650a0e0b8fbc789220eae5112db86',
}


def replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new, 1)


DATA_CORE = """
  DATA_AWADDR <= (others => '0'); DATA_AWPROT <= "000";
  DATA_AWVALID <= '0'; DATA_WDATA <= (others => '0');
  DATA_WSTRB <= (others => '0'); DATA_WVALID <= '0'; DATA_BREADY <= '0';
  DATA_ARADDR <= x"00003000"; DATA_ARPROT <= "000";
  DATA_ARVALID <= '1' when data_state = send_ar else '0';
  DATA_RREADY <= '1' when data_state = take_r else '0';

  data_machine : process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      data_state <= send_ar;
      data_delay <= 0;
      data_ar_count <= 0; data_r_count <= 0;
      data_reported <= false;
    elsif rising_edge(clk_i) then
      if DATA_ARVALID = '1' and DATA_ARREADY = '1' then
        assert data_ar_count = 0 report "duplicate DATA AR" severity failure;
        data_ar_count <= data_ar_count + 1;
      end if;
      if DATA_RVALID = '1' and DATA_RREADY = '1' then
        assert data_r_count = 0 report "duplicate DATA R" severity failure;
        data_r_count <= data_r_count + 1;
      end if;
      case data_state is
        when send_ar =>
          if DATA_ARREADY = '1' then data_state <= wait_r; end if;
        when wait_r =>
          if DATA_RVALID = '1' then
            assert DATA_RDATA = x"CAFEBABE" and DATA_RRESP = "00"
              report "DATA R response mismatch" severity failure;
            data_state <= hold_r;
          end if;
        when hold_r =>
          assert DATA_RVALID = '1' and DATA_RDATA = x"CAFEBABE"
            report "DATA R response not held" severity failure;
          if data_delay = 2 then data_state <= take_r;
          else data_delay <= data_delay + 1; end if;
        when take_r =>
          assert DATA_RVALID = '1' report "DATA R response vanished" severity failure;
          data_state <= done;
        when done =>
          assert data_ar_count = 1 and data_r_count = 1
            report "DATA AXI handshake count mismatch" severity failure;
          if not data_reported then
            report "PROCESSOR_DATA_DONE ar=1 r=1" severity note;
            data_reported <= true;
          end if;
      end case;
    end if;
  end process;
"""
DATA_SIGNALS = """
  type data_state_t is (send_ar, wait_r, hold_r, take_r, done);
  signal data_state : data_state_t := send_ar;
  signal data_delay, data_ar_count, data_r_count : natural := 0;
  signal data_reported : boolean := false;
"""


def active_core() -> str:
    text = replace_once(SINGLE_CORE, 'RREADY : out std_logic\n  );',
                        'RREADY : out std_logic;\n' + DATA_DECLARATIONS + '  );')
    text = replace_once(text, 'begin\n  AWADDR <=', DATA_SIGNALS + 'begin\n  AWADDR <=')
    text = replace_once(text, 'DATA_RVALID : in std_logic;', 'data_rvalid : IN std_logic;')
    return replace_once(text, 'end architecture;', DATA_CORE + 'end architecture;')


DATA_BENCH_SIGNALS = """
  signal data_mem_cyc, data_mem_stb, data_mem_we : std_logic;
  signal data_mem_sel : std_logic_vector(3 downto 0);
  signal data_mem_addr, data_mem_data_out : std_logic_vector(31 downto 0);
  signal data_mem_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal data_mem_ack : std_logic := '0';
  signal data_requests, data_acks : natural := 0;
"""
DATA_BENCH_SINK = """
  data_sink : process
    variable samples : natural := 0;
    variable seen : natural := 0;
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0; seen := 0; data_mem_ack <= '0';
    elsif data_mem_cyc = '1' and data_mem_stb = '1' then
      assert data_mem_we = '0' and data_mem_addr = x"00003000"
        report "DATA WB read fields mismatch" severity failure;
      if samples = 0 then
        assert seen = 0 report "duplicate DATA WB request" severity failure;
        seen := seen + 1; data_requests <= seen;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "DATA WB request persisted after ACK" severity failure;
      if samples = 3 then
        data_mem_data_in <= x"CAFEBABE"; data_mem_ack <= '1';
      end if;
    else
      samples := 0; data_mem_ack <= '0';
    end if;
  end process;

  data_ack_counter : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' and data_mem_ack = '1' then
      assert data_mem_cyc = '1' and data_mem_stb = '1'
        report "DATA ACK without request" severity failure;
      data_acks <= data_acks + 1;
    end if;
  end process;
"""


def active_bench() -> str:
    text = replace_once(SINGLE_BENCH, '  signal requests, acks : natural := 0;',
                        '  signal requests, acks : natural := 0;' + DATA_BENCH_SIGNALS)
    text = replace_once(text, 'core_data_out => core_data_out, core_data_in => core_data_in,\n      core_ack => core_ack',
                        'core_data_out => core_data_out, core_data_in => core_data_in,\n'
                        '      core_ack => core_ack,\n'
                        '      data_mem_cyc => data_mem_cyc, data_mem_stb => data_mem_stb,\n'
                        '      data_mem_we => data_mem_we, data_mem_sel => data_mem_sel,\n'
                        '      data_mem_addr => data_mem_addr,\n'
                        '      data_mem_data_out => data_mem_data_out,\n'
                        '      data_mem_data_in => data_mem_data_in,\n'
                        '      data_mem_ack => data_mem_ack')
    text = replace_once(text, '  check : process', DATA_BENCH_SINK + '\n  check : process')
    text = replace_once(text, 'assert requests = 2 and acks = 2',
                        'assert requests = 2 and acks = 2 and\n'
                        '           data_requests = 1 and data_acks = 1')
    text = replace_once(text, 'report "GENERATED_VHDL_ACTIVE_PASS requests=2 acks=2"',
                        'report "GENERATED_VHDL_DUAL_ACTIVE_PASS core_requests=2 core_acks=2 data_requests=1 data_acks=1"')
    return text


def test_dual_active_fixture_has_distinct_roles():
    core, bench = active_core(), active_bench()
    assert core.count('DATA_AWREADY : in std_logic') == 1
    assert core.count('DATA_RDATA : in std_logic_vector(31 downto 0)') == 1
    assert core.count('data_rvalid : IN std_logic;') == 1
    assert 'data_mem_ack => data_mem_ack' in bench
    assert 'core_ack => core_ack' in bench


def test_dual_casefold_public_feedback_map(tmp_path: Path):
    text = render_dual(tmp_path, {
        'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
        'decoupled_write_opt_in': True,
    }, core=active_core()).decode()
    instance = text.split('u_processor :', 1)[1]
    assert re.search(r'\bawready\s*=>\s*AWREADY\b', instance)
    assert re.search(r'\bdata_rvalid\s*=>\s*DATA_RVALID\b', instance)
    assert "data_rvalid => '0'" not in instance
    assert "data_rvalid => RVALID" not in instance


def test_dual_active_generated_wrapper_once(tmp_path: Path):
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
    core.write_text(active_core())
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
    rendered = wrapper.read_text()
    assert rendered.count('DECOUPLED_WRITE_OPT_IN => true') == 2
    instance = rendered.split('u_processor :', 1)[1]
    assert re.search(r'\bawready\s*=>\s*AWREADY\b', instance)
    assert re.search(r'\bdata_rvalid\s*=>\s*DATA_RVALID\b', instance)
    bench = tmp_path / 'tb.vhd'
    bench.write_text(active_bench())
    commands = [
        [ghdl, '-a', '--std=08', str(ROOT / 'internal/axi4lite_to_wishbone.vhd'),
         str(core), str(wrapper), str(bench)],
        [ghdl, '-e', '--std=08', 'tb'],
        [ghdl, '-r', '--std=08', 'tb', '--assert-level=error', '--stop-time=290ns'],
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
    assert 'GENERATED_VHDL_DUAL_ACTIVE_PASS' in record['calls'][-1]['stdout']
    assert record['calls'][-1]['stdout'].count('PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1') == 1
    assert record['calls'][-1]['stdout'].count('PROCESSOR_DATA_DONE ar=1 r=1') == 1
