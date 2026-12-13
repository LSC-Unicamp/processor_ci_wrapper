"""Bounded generated VHDL Single simple AXI4 mask and sequence check."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
import test_p4a_simple_vhdl_public_accepted as prior

ROOT = Path(__file__).resolve().parents[1]
PINS = {**prior.PINS,
        'tests/test_p4a_simple_vhdl_public_accepted.py':
        '7769657932569b312a92eb03f2709e72fe865a6ccc6eb108ae879d17082f170e'}
PROFILE = 'simple32-id4-onebeat-okay-v1'


def _pins():
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name


def _core():
    header = prior._core().split('architecture rtl of fixture_core is', 1)[0]
    return header + '''architecture rtl of fixture_core is
  type state_t is (aw0, w0, b0_hold, b0_take, aw1, w1, b1_hold, b1_take,
                   ar2, r2_hold, r2_take, finished);
  signal state : state_t := aw0;
  signal aw_count, w_count, b_count, ar_count, r_count : natural := 0;
  signal b_hold, r_hold : natural := 0;
begin
  AXI_AWVALID <= '1' when state = aw0 or state = aw1 else '0';
  AXI_AWADDR <= x"00001000" when state = aw0 else x"00001004";
  AXI_AWID <= x"1" when state = aw0 else x"2";
  AXI_WVALID <= '1' when state = w0 or state = w1 else '0';
  AXI_WDATA <= x"11223344" when state = w0 else x"55667788";
  AXI_WSTRB <= "0001" when state = w0 else "1000";
  AXI_BREADY <= '1' when state = b0_take or state = b1_take else '0';
  AXI_ARVALID <= '1' when state = ar2 else '0';
  AXI_ARADDR <= x"00002000";
  AXI_ARID <= x"3";
  AXI_RREADY <= '1' when state = r2_take else '0';
  process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      state <= aw0;
      aw_count <= 0; w_count <= 0; b_count <= 0;
      ar_count <= 0; r_count <= 0; b_hold <= 0; r_hold <= 0;
    elsif rising_edge(clk_i) then
      case state is
        when aw0 =>
          if AXI_AWREADY = '1' then aw_count <= aw_count + 1; state <= w0; end if;
        when w0 =>
          if AXI_WREADY = '1' then w_count <= w_count + 1; state <= b0_hold; end if;
        when b0_hold =>
          if AXI_BVALID = '1' then
            assert AXI_BID = x"1" and AXI_BRESP = "00"
              report "first B ID/response mismatch" severity failure;
            b_hold <= b_hold + 1;
            if b_hold = 2 then state <= b0_take; end if;
          end if;
        when b0_take =>
          if AXI_BVALID = '1' then b_count <= b_count + 1; state <= aw1; end if;
        when aw1 =>
          if AXI_AWREADY = '1' then aw_count <= aw_count + 1; state <= w1; end if;
        when w1 =>
          if AXI_WREADY = '1' then w_count <= w_count + 1; state <= b1_hold; end if;
        when b1_hold =>
          if AXI_BVALID = '1' then
            assert AXI_BID = x"2" and AXI_BRESP = "00"
              report "second B ID/response mismatch" severity failure;
            b_hold <= b_hold + 1;
            if b_hold = 5 then state <= b1_take; end if;
          end if;
        when b1_take =>
          if AXI_BVALID = '1' then b_count <= b_count + 1; state <= ar2; end if;
        when ar2 =>
          if AXI_ARREADY = '1' then ar_count <= ar_count + 1; state <= r2_hold; end if;
        when r2_hold =>
          if AXI_RVALID = '1' then
            assert AXI_RID = x"3" and AXI_RRESP = "00" and AXI_RDATA = x"C0DE1234"
              report "R ID/response/data mismatch" severity failure;
            r_hold <= r_hold + 1;
            if r_hold = 2 then state <= r2_take; end if;
          end if;
        when r2_take =>
          if AXI_RVALID = '1' then
            assert aw_count = 2 and w_count = 2 and b_count = 2 and
                   ar_count = 1 and r_count = 0 and b_hold = 6 and r_hold = 3
              report "Processor completion/count mismatch" severity failure;
            report "PROCESSOR_MASK_SEQUENCE_PASS aw=2 w=2 b=2 ar=1 r=1 held_b=6 held_r=3" severity note;
            r_count <= r_count + 1; state <= finished;
          end if;
        when finished =>
          assert AXI_BVALID = '0' and AXI_RVALID = '0'
            report "duplicate response" severity failure;
      end case;
    end if;
  end process;
end architecture;
'''


BENCH = '''library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_data_in : std_logic_vector(31 downto 0) := x"C0DE1234";
  signal core_ack : std_logic := '0';
  signal requests, acks, writes : natural := 0;
begin
  clk <= not clk after 5 ns;
  rst_n <= '1' after 12 ns;
  dut : entity work.processorci_top
    port map (sys_clk => clk, rst_n => rst_n,
      core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
      core_sel => core_sel, core_addr => core_addr,
      core_data_out => core_data_out, core_data_in => core_data_in,
      core_ack => core_ack);
  sink : process
    variable samples : natural := 0;
    variable seen : natural := 0;
    variable prior_fields : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    core_ack <= '0';
    if rst_n = '0' then
      samples := 0; seen := 0;
    elsif core_cyc = '1' and core_stb = '1' then
      if samples = 0 then
        seen := seen + 1;
        assert seen <= 3 report "unsolicited request" severity failure;
        prior_fields := core_addr & core_we & core_data_out & core_sel;
        if seen = 1 then
          assert core_we = '1' and core_addr = x"00001000" and
                 core_data_out = x"11223344" and core_sel = "0001"
            report "first write mask/fields mismatch" severity failure;
        elsif seen = 2 then
          assert core_we = '1' and core_addr = x"00001004" and
                 core_data_out = x"55667788" and core_sel = "1000"
            report "second write mask/fields mismatch" severity failure;
        else
          assert core_we = '0' and core_addr = x"00002000" and core_sel = "1111"
            report "read request mismatch" severity failure;
        end if;
        requests <= requests + 1;
      else
        assert core_addr & core_we & core_data_out & core_sel = prior_fields
          report "held Wishbone fields changed" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "request persisted after ACK" severity failure;
      if samples = 3 then
        core_ack <= '1'; acks <= acks + 1;
        if core_we = '1' then writes <= writes + 1; end if;
      end if;
    else
      samples := 0;
    end if;
  end process;
  finish : process
  begin
    wait for 500 ns;
    assert requests = 3 and acks = 3 and writes = 2 and
           core_cyc = '0' and core_stb = '0'
      report "completion/count mismatch" severity failure;
    report "PUBLIC_VHDL_SINGLE_MASK_SEQUENCE_PASS aw=2 w=2 b=2 ar=1 r=1 wb=3 ack=3 writes=2 masks=1,8" severity note;
    stop;
  end process;
end architecture;
'''


def _render(root: Path):
    source, config, output = (root / x for x in ('source', 'config', 'output'))
    source.mkdir(parents=True)
    config.mkdir()
    core = source / 'fixture_core.vhd'
    core.write_text(_core())
    cfg = config / 'fixture.json'
    cfg.write_text(json.dumps({
        'files': [core.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI', 'memory_interface': 'Single',
                      'accepted_handshake_opt_in': True,
                      'axi4_capability_profile': PROFILE},
        'connections': {f'AXI_{name}': f'AXI_{name}' for name in prior.CHANNELS},
    }))
    with mock.patch.object(main, 'process_vhdl', return_value=(
            core.read_text(), [], [], [str(core)])), \
         mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    return output / 'fixture.vhd', core, cfg


def test_source_only_mask_sequence(tmp_path: Path):
    _pins()
    wrapper, core, cfg = _render(tmp_path / 'pure')
    assert wrapper.read_text().count('ACCEPTED_HANDSHAKE_OPT_IN => true') == 1
    assert json.loads(cfg.read_text())['interface']['axi4_capability_profile'] == PROFILE
    assert 'AXI_WSTRB <= "0001" when state = w0 else "1000"' in core.read_text()
    assert 'PUBLIC_VHDL_SINGLE_MASK_SEQUENCE_PASS' in BENCH


def test_saved_mask_sequence_receipt():
    path = ROOT / 'docs/p4a-simple-vhdl-single-mask-sequence-receipt-2026-12-13.json'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        'd12b6f136b54ef0e75b49fb08e640117f74b7905d6fc721ed2faca1a1b7e473a')
    record = json.loads(path.read_text())
    assert record['source_pins']['internal/axi4_to_wishbone.vhd'] == (
        'b61b95769115229dafab953d4ffa0e09ceafa6059b9c2d62d8efb920a991609c')
    assert record['source_pins']['tests/test_p4a_simple_vhdl_public_accepted.py'] == (
        '9b082e39247b6a2123ef038b0c677b912f32eb3ccc0b151d4556f5e439e65127')
    assert [stage['returncode'] for stage in record['stages']] == [0, 0, 0]
    assert record['stages'][-1]['stdout'].count('PROCESSOR_MASK_SEQUENCE_PASS') == 1
    assert record['stages'][-1]['stdout'].count('PUBLIC_VHDL_SINGLE_MASK_SEQUENCE_PASS') == 1
    assert record['first_mismatch'] is None


def test_generated_single_mask_sequence(tmp_path: Path):
    _pins()
    avail = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert avail and int(avail.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    ghdl = shutil.which('ghdl')
    assert ghdl
    wrapper, core, cfg = _render(tmp_path / 'run')
    bench = tmp_path / 'tb.vhd'
    bench.write_text(BENCH)
    record = {'source_pins': PINS, 'profile': PROFILE,
              'config_sha256': hashlib.sha256(cfg.read_bytes()).hexdigest(),
              'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
              'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
              'stages': []}
    commands = ([ghdl, '-a', '--std=08', str(prior.ADAPTER), str(core), str(wrapper), str(bench)],
                [ghdl, '-e', '--std=08', 'tb'],
                [ghdl, '-r', '--std=08', 'tb', '--assert-level=error', '--stop-time=510ns'])
    for command in commands:
        metric = tmp_path / f'time_{len(record["stages"])}.txt'
        run = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                              '-o', str(metric), *command], cwd=tmp_path,
                             capture_output=True, text=True, timeout=90)
        record['stages'].append({'argv': command, 'returncode': run.returncode,
                                 'time': metric.read_text().strip() if metric.exists() else '',
                                 'stdout': run.stdout, 'stderr': run.stderr})
        record['scratch_bytes'] = sum(p.stat().st_size for p in tmp_path.rglob('*')
                                      if p.is_file())
        (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
        assert run.returncode == 0, record
    assert run.stdout.count('PUBLIC_VHDL_SINGLE_MASK_SEQUENCE_PASS') == 1
    assert run.stdout.count('PROCESSOR_MASK_SEQUENCE_PASS') == 1
    record['first_mismatch'] = None
    (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
    if os.getenv('P4A_VHDL_MASK_RECEIPT'):
        Path(os.environ['P4A_VHDL_MASK_RECEIPT']).write_text(
            json.dumps(record, indent=2) + '\n')
    _pins()
