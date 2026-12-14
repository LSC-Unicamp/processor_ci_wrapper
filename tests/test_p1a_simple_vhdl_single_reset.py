"""Selected public VHDL simple AXI4 Single pending-write reset and fresh read."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import test_p4a_simple_vhdl_public_accepted as prior


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '0990e206372ad2f83530ccbe75ff3b3bd6519ad6a46e82e3e217f9e534b4c56b',
    'core/make_wrapper.py': '0548842290cf3d816d93c11118f42b7f8ecc4aa71779cde0a7e5e46cea52e99e',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4_to_wishbone.vhd': '138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551',
    'templates/wrapper_vhdl.j2': '178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
    'tests/test_p4a_simple_vhdl_public_accepted.py':
        '802e82f979f7aab8e146a9d370de9c3fdfd863b2b80edb403ad598cdd19cab51',
}


def core_text() -> str:
    header = prior._core().split('architecture rtl of fixture_core is', 1)[0]
    return header + '''architecture rtl of fixture_core is
  type state_t is (old_send, old_pending, fresh_delay, fresh_ar,
                   fresh_wait_r, fresh_hold_r, fresh_take_r, finished);
  signal state : state_t := old_send;
  signal armed, epoch : std_logic := '0';
  signal old_aw_seen, old_w_seen : boolean := false;
  signal old_aw_count, old_w_count, fresh_ar_count, fresh_r_count : natural := 0;
  signal delay_count, hold_count : natural := 0;
begin
  AXI_AWID <= x"1"; AXI_AWADDR <= x"00001000";
  AXI_AWVALID <= '1' when epoch = '0' and state = old_send and not old_aw_seen else '0';
  AXI_WDATA <= x"11223344"; AXI_WSTRB <= "1011";
  AXI_WVALID <= '1' when epoch = '0' and state = old_send and not old_w_seen else '0';
  AXI_BREADY <= '0';
  AXI_ARID <= x"3"; AXI_ARADDR <= x"00003000";
  AXI_ARVALID <= '1' when epoch = '1' and state = fresh_ar else '0';
  AXI_RREADY <= '1' when state = fresh_take_r else '0';
  drive : process(clk_i)
  begin
    if rising_edge(clk_i) then
      if rst_ni = '0' then
      if armed = '1' then
        if epoch = '0' then
          assert old_aw_count = 1 and old_w_count = 1
            report "pre-reset AXI acceptance mismatch" severity failure;
        end if;
        epoch <= '1'; state <= fresh_delay;
      else
        state <= old_send;
      end if;
      old_aw_seen <= false; old_w_seen <= false;
      delay_count <= 0; hold_count <= 0;
      else
      armed <= '1';
      case state is
        when old_send =>
          if AXI_AWVALID = '1' and AXI_AWREADY = '1' then
            assert old_aw_count = 0 report "duplicate old AW" severity failure;
            old_aw_seen <= true; old_aw_count <= old_aw_count + 1;
          end if;
          if AXI_WVALID = '1' and AXI_WREADY = '1' then
            assert old_w_count = 0 report "duplicate old W" severity failure;
            old_w_seen <= true; old_w_count <= old_w_count + 1;
          end if;
          if (old_aw_seen or (AXI_AWVALID = '1' and AXI_AWREADY = '1')) and
             (old_w_seen or (AXI_WVALID = '1' and AXI_WREADY = '1')) then
            state <= old_pending;
          end if;
        when old_pending =>
          assert AXI_BVALID = '0' report "old write completed before reset" severity failure;
        when fresh_delay =>
          assert AXI_BVALID = '0' and AXI_RVALID = '0'
            report "stale response after reset" severity failure;
          if delay_count = 3 then state <= fresh_ar;
          else delay_count <= delay_count + 1; end if;
        when fresh_ar =>
          if AXI_ARVALID = '1' and AXI_ARREADY = '1' then
            assert fresh_ar_count = 0 report "duplicate fresh AR" severity failure;
            fresh_ar_count <= fresh_ar_count + 1; state <= fresh_wait_r;
          end if;
        when fresh_wait_r =>
          if AXI_RVALID = '1' then
            assert AXI_RID = x"3" and AXI_RRESP = "00" and
                   AXI_RDATA = x"C0C0C0C0"
              report "fresh read response mismatch" severity failure;
            state <= fresh_hold_r;
          end if;
        when fresh_hold_r =>
          assert AXI_RVALID = '1' and AXI_RID = x"3" and
                 AXI_RDATA = x"C0C0C0C0"
            report "fresh read response not held" severity failure;
          if hold_count = 2 then state <= fresh_take_r;
          else hold_count <= hold_count + 1; end if;
        when fresh_take_r =>
          if AXI_RVALID = '1' and AXI_RREADY = '1' then
            assert fresh_ar_count = 1 and fresh_r_count = 0
              report "fresh AR/R count mismatch" severity failure;
            report "CORE_FRESH_READ_PASS ar=1 r=1 old_aw=1 old_w=1" severity note;
            fresh_r_count <= fresh_r_count + 1; state <= finished;
          end if;
        when finished =>
          assert AXI_BVALID = '0' and AXI_RVALID = '0'
            report "duplicate response" severity failure;
      end case;
      end if;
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
  signal core_data_in : std_logic_vector(31 downto 0) := x"C0C0C0C0";
  signal core_ack : std_logic := '0';
  signal old_samples, fresh_samples, fresh_ack_issued, fresh_ack_accepted : natural := 0;
  signal pending_old_ack : natural := 0;
begin
  clk <= not clk after 5 ns;
  dut : entity work.processorci_top port map (
    sys_clk => clk, rst_n => rst_n,
    core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
    core_sel => core_sel, core_addr => core_addr,
    core_data_out => core_data_out, core_data_in => core_data_in,
    core_ack => core_ack);
  sink : process
    variable timer : natural := 0;
    variable old_count, new_count : natural := 0;
    variable old_fields, fresh_fields : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    core_ack <= '0';
    if rst_n = '0' then
      timer := 0; pending_old_ack <= 0;
    elsif core_cyc = '1' and core_stb = '1' then
      if core_addr = x"00001000" then
        assert core_we = '1' and core_sel = "1011" and
               core_data_out = x"11223344"
          report "old pending write fields mismatch" severity failure;
        if old_count = 0 then
          timer := 9;
          old_fields := core_addr & core_we & core_data_out & core_sel;
        else
          assert core_addr & core_we & core_data_out & core_sel = old_fields
            report "old request changed" severity failure;
        end if;
        old_count := old_count + 1; old_samples <= old_count;
      elsif core_addr = x"00003000" then
        assert core_we = '0' and core_sel = "1111"
          report "fresh read fields mismatch" severity failure;
        if new_count = 0 then
          fresh_fields := core_addr & core_we & core_data_out & core_sel;
        else
          assert core_addr & core_we & core_data_out & core_sel = fresh_fields
            report "fresh request changed" severity failure;
        end if;
        new_count := new_count + 1; fresh_samples <= new_count;
        assert new_count <= 3 report "fresh request persisted" severity failure;
        if new_count = 3 then core_ack <= '1'; fresh_ack_issued <= fresh_ack_issued + 1; end if;
      else
        assert false report "unsolicited Wishbone request" severity failure;
      end if;
      if timer > 0 then
        timer := timer - 1;
        if timer = 0 then core_ack <= '1'; end if;
      end if;
      pending_old_ack <= timer;
    else
      if timer > 0 then
        timer := timer - 1;
        if timer = 0 then core_ack <= '1'; end if;
      end if;
      pending_old_ack <= timer;
    end if;
  end process;
  ack_guard : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' and core_ack = '1' then
      assert core_cyc = '1' and core_stb = '1' and
             core_addr = x"00003000" and core_we = '0'
        report "stale or unqualified ACK" severity failure;
      fresh_ack_accepted <= fresh_ack_accepted + 1;
    end if;
  end process;
  stimulus : process
  begin
    wait for 12 ns; rst_n <= '1';
    wait until old_samples = 5;
    wait for 1 ns;
    assert pending_old_ack = 4 and core_cyc = '1' and core_stb = '1'
      report "pre-reset pending state mismatch" severity failure;
    rst_n <= '0';
    wait for 1 ns;
    assert core_cyc = '0' and core_stb = '0' and core_ack = '0'
      report "pending request or response survived reset" severity failure;
    wait for 20 ns;
    assert pending_old_ack = 0 and core_ack = '0'
      report "sink ACK cancellation failed" severity failure;
    rst_n <= '1';
    for i in 1 to 2 loop
      wait until falling_edge(clk); wait for 1 ns;
      assert core_cyc = '0' and core_stb = '0' and core_ack = '0'
        report "stale request or response in reset gap" severity failure;
    end loop;
    wait until fresh_ack_accepted = 1 for 160 ns;
    assert fresh_ack_accepted = 1
      report "fresh WB read did not complete" severity failure;
    wait for 60 ns;
    assert old_samples = 5 and fresh_samples = 3 and
           fresh_ack_issued = 1 and fresh_ack_accepted = 1 and
           core_cyc = '0' and core_stb = '0'
      report "fresh completion or no-duplicate count mismatch" severity failure;
    report "P1A_SIMPLE_VHDL_SINGLE_RESET_PASS old_aw=1 old_w=1 old_wb=5 old_ack=0 fresh_ar=1 fresh_wb=3 fresh_ack=1 fresh_r=1"
      severity note;
    finish;
  end process;
  watchdog : process
  begin
    wait for 350 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
'''


def test_public_vhdl_single_reset(tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    wrapper, core = prior._render(tmp_path / 'selected', True, core_text=core_text())
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == '880cf38d090df06417b33be357a219e21dbac589a96ae2b8dd98afc054c2eb60'
    assert wrapper.read_text().count('ACCEPTED_HANDSHAKE_OPT_IN => true') == 1
    assert json.loads((tmp_path / 'selected/config/fixture.json').read_text())['interface'][
        'axi4_capability_profile'] == 'simple32-id4-onebeat-okay-v1'
    bench = tmp_path / 'tb.vhd'; bench.write_text(BENCH)
    ghdl = shutil.which('ghdl'); assert ghdl
    calls = [
        [ghdl, '-a', '--std=08', f'--workdir={tmp_path}', str(ROOT / 'internal/axi4_to_wishbone.vhd'),
         str(core), str(wrapper), str(bench)],
        [ghdl, '-e', '--std=08', f'--workdir={tmp_path}', 'tb'],
        [ghdl, '-r', '--std=08', f'--workdir={tmp_path}', 'tb', '--stop-time=350ns'],
    ]
    receipt = {'source_pins': PINS,
               'config_sha256': hashlib.sha256((tmp_path / 'selected/config/fixture.json').read_bytes()).hexdigest(),
               'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
               'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
               'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
               'calls': []}
    for index, argv in enumerate(calls):
        metric = tmp_path / f'time_{index}.txt'
        run = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                              '-o', str(metric), *argv], cwd=tmp_path,
                             capture_output=True, text=True, timeout=30)
        receipt['calls'].append({
            'argv': argv, 'returncode': run.returncode, 'time': metric.read_text().strip(),
            'stdout': run.stdout[-6000:], 'stderr': run.stderr[-4000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        assert run.returncode == 0, receipt
    assert run.stdout.count('P1A_SIMPLE_VHDL_SINGLE_RESET_PASS') == 1
    assert run.stdout.count('CORE_FRESH_READ_PASS ar=1 r=1 old_aw=1 old_w=1') == 1
    if os.environ.get('P1A_SINGLE_VHDL_RESET_RECEIPT'):
        Path(os.environ['P1A_SINGLE_VHDL_RESET_RECEIPT']).write_text(json.dumps(receipt, indent=2) + '\n')
