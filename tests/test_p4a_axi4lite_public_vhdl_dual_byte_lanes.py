"""Selected VHDL dual DATA one-hot byte writes through a public wrapper."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS
from test_p4a_axi4lite_public_vhdl_dual_active import (
    DATA_BENCH_SINK, DATA_CORE, DATA_SIGNALS, active_bench, active_core,
    replace_once,
)
from test_p4a_axi4lite_public_vhdl_dual_optin import DATA_PORTS, _render


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653',
    'core/make_wrapper.py': '00a13757e4be25a0f3911df3e887a589149ce0278762bce5fab25365c4bbda1e',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4lite_to_wishbone.vhd': '5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b',
    'templates/wrapper_vhdl.j2': '178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
    'tests/test_p4a_axi4lite_public_vhdl_dual_active.py': 'f228b9d69e9e2b64ae68ff490ccc438d87a0ad8d2fec350ca746c4dbb62e3a46',
}


DATA_WRITE_SIGNALS = """
  type data_state_t is (send_aw0, send_w0, wait_b0, hold_b0, take_b0,
                        send_aw1, send_w1, wait_b1, hold_b1, take_b1, done);
  signal data_state : data_state_t := send_aw0;
  signal data_delay, data_aw_count, data_w_count, data_b_count : natural := 0;
  signal data_reported : boolean := false;
"""
DATA_WRITE_CORE = """
  DATA_AWADDR <= x"00003004" when data_state = send_aw1 or data_state = send_w1 or
                                  data_state = wait_b1 or data_state = hold_b1 or
                                  data_state = take_b1 or data_state = done
                 else x"00003000";
  DATA_AWPROT <= "000";
  DATA_AWVALID <= '1' when data_state = send_aw0 or data_state = send_aw1 else '0';
  DATA_WDATA <= x"5A000000" when data_state = send_aw1 or data_state = send_w1 or
                                  data_state = wait_b1 or data_state = hold_b1 or
                                  data_state = take_b1 or data_state = done
                else x"000000A5";
  DATA_WSTRB <= x"8" when data_state = send_aw1 or data_state = send_w1 or
                             data_state = wait_b1 or data_state = hold_b1 or
                             data_state = take_b1 or data_state = done
                else x"1";
  DATA_WVALID <= '1' when data_state = send_w0 or data_state = send_w1 else '0';
  DATA_BREADY <= '1' when data_state = take_b0 or data_state = take_b1 else '0';
  DATA_ARADDR <= (others => '0'); DATA_ARPROT <= "000";
  DATA_ARVALID <= '0'; DATA_RREADY <= '0';

  data_machine : process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      data_state <= send_aw0;
      data_delay <= 0;
      data_aw_count <= 0; data_w_count <= 0; data_b_count <= 0;
      data_reported <= false;
    elsif rising_edge(clk_i) then
      if DATA_AWVALID = '1' and DATA_AWREADY = '1' then
        assert data_aw_count < 2 report "duplicate DATA AW" severity failure;
        data_aw_count <= data_aw_count + 1;
      end if;
      if DATA_WVALID = '1' and DATA_WREADY = '1' then
        assert data_w_count < 2 report "duplicate DATA W" severity failure;
        data_w_count <= data_w_count + 1;
      end if;
      if DATA_BVALID = '1' and DATA_BREADY = '1' then
        assert data_b_count < 2 report "duplicate DATA B" severity failure;
        data_b_count <= data_b_count + 1;
      end if;
      case data_state is
        when send_aw0 =>
          if DATA_AWREADY = '1' then data_state <= send_w0; end if;
        when send_w0 =>
          if DATA_WREADY = '1' then data_state <= wait_b0; end if;
        when wait_b0 =>
          if DATA_BVALID = '1' then
            assert DATA_BRESP = "00" report "first DATA BRESP" severity failure;
            data_delay <= 0; data_state <= hold_b0;
          end if;
        when hold_b0 =>
          assert DATA_BVALID = '1' and DATA_BRESP = "00"
            report "first DATA B not held" severity failure;
          if data_delay = 2 then data_state <= take_b0;
          else data_delay <= data_delay + 1; end if;
        when take_b0 =>
          assert DATA_BVALID = '1' report "first DATA B vanished" severity failure;
          data_state <= send_aw1;
        when send_aw1 =>
          if DATA_AWREADY = '1' then data_state <= send_w1; end if;
        when send_w1 =>
          if DATA_WREADY = '1' then data_state <= wait_b1; end if;
        when wait_b1 =>
          if DATA_BVALID = '1' then
            assert DATA_BRESP = "00" report "second DATA BRESP" severity failure;
            data_delay <= 0; data_state <= hold_b1;
          end if;
        when hold_b1 =>
          assert DATA_BVALID = '1' and DATA_BRESP = "00"
            report "second DATA B not held" severity failure;
          if data_delay = 2 then data_state <= take_b1;
          else data_delay <= data_delay + 1; end if;
        when take_b1 =>
          assert DATA_BVALID = '1' report "second DATA B vanished" severity failure;
          data_state <= done;
        when done =>
          assert data_aw_count = 2 and data_w_count = 2 and data_b_count = 2
            report "DATA write handshake count mismatch" severity failure;
          if not data_reported then
            report "PROCESSOR_DATA_WRITES_DONE aw=2 w=2 b=2" severity note;
            data_reported <= true;
          end if;
      end case;
    end if;
  end process;
"""

DATA_WRITE_SINK = """
  data_sink : process
    variable samples : natural := 0;
    variable seen : natural := 0;
    variable prior : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0; seen := 0; data_mem_ack <= '0';
    elsif data_mem_cyc = '1' and data_mem_stb = '1' then
      if samples = 0 then
        assert seen < 2 report "extra DATA WB write" severity failure;
        if seen = 0 then
          assert data_mem_we = '1' and data_mem_addr = x"00003000" and
                 data_mem_data_out = x"000000A5" and data_mem_sel = x"1"
            report "low-byte DATA write mismatch" severity failure;
        else
          assert data_mem_we = '1' and data_mem_addr = x"00003004" and
                 data_mem_data_out = x"5A000000" and data_mem_sel = x"8"
            report "high-byte DATA write mismatch" severity failure;
        end if;
        prior := data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel;
        seen := seen + 1; data_requests <= seen;
      else
        assert (data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel) = prior
          report "DATA WB fields changed while ACK delayed" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "DATA WB request persisted after ACK" severity failure;
      if samples = 3 then data_mem_ack <= '1'; end if;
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


def _source() -> str:
    text = active_core()
    return replace_once(replace_once(text, DATA_SIGNALS, DATA_WRITE_SIGNALS),
                        DATA_CORE, DATA_WRITE_CORE)


def _bench() -> str:
    text = replace_once(active_bench(), DATA_BENCH_SINK, DATA_WRITE_SINK)
    text = replace_once(text, 'data_requests = 1 and data_acks = 1',
                        'data_requests = 2 and data_acks = 2')
    text = replace_once(text, 'wait for 280 ns;', 'wait for 360 ns;')
    text = replace_once(text, 'GENERATED_VHDL_DUAL_ACTIVE_PASS',
                        'GENERATED_VHDL_DUAL_BYTE_LANES_PASS')
    return replace_once(text, 'data_requests=1 data_acks=1"',
                        'data_requests=2 data_acks=2"')


def test_selected_dual_data_byte_lane_source(tmp_path: Path):
    source, bench = _source(), _bench()
    selected = _render(tmp_path, {
        'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
        'decoupled_write_opt_in': True,
    }, core=source).decode()
    assert selected.count('DECOUPLED_WRITE_OPT_IN => true') == 2
    assert re.search(r'\bdata_awready\s*=>\s*DATA_AWREADY\b', selected, re.I)
    assert re.search(r'\bdata_bvalid\s*=>\s*DATA_BVALID\b', selected, re.I)
    assert 'data_mem_sel = x"1"' in bench and 'data_mem_sel = x"8"' in bench
    assert 'data_requests = 2 and data_acks = 2' in bench
    assert 'data_requests=2 data_acks=2"' in bench


def test_selected_dual_data_byte_lanes_once(tmp_path: Path):
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    for relative, digest in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == digest, relative
    ghdl = shutil.which('ghdl')
    assert ghdl
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir(); config.mkdir()
    core = source / 'fixture_core.vhd'
    core.write_text(_source())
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
    text = wrapper.read_text()
    assert text.count('DECOUPLED_WRITE_OPT_IN => true') == 2
    bench = tmp_path / 'tb.vhd'
    bench.write_text(_bench())
    commands = [
        [ghdl, '-a', '--std=08', str(ROOT / 'internal/axi4lite_to_wishbone.vhd'),
         str(core), str(wrapper), str(bench)],
        [ghdl, '-e', '--std=08', 'tb'],
        [ghdl, '-r', '--std=08', 'tb', '--assert-level=error', '--stop-time=370ns'],
    ]
    record = {'foundation': 'b359318',
              'source_pins': PINS,
              'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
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
            'time': metric.read_text().strip(), 'stdout': result.stdout,
            'stderr': result.stderr,
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, f'GHDL step {index}: {result.stderr} {result.stdout}'
    assert 'GENERATED_VHDL_DUAL_BYTE_LANES_PASS' in record['calls'][-1]['stdout']
    assert record['calls'][-1]['stdout'].count('PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1') == 1
    assert record['calls'][-1]['stdout'].count('PROCESSOR_DATA_WRITES_DONE aw=2 w=2 b=2') == 1
