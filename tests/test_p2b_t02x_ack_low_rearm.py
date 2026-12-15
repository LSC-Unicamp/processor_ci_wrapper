"""Selected T02x ACK-low rearm after reset with separate core/data sinks."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from core.t02x_held_bridge import (DATA_DECLARATIONS, DATA_LOGIC,
                                   INSTRUCTION_DECLARATIONS, INSTRUCTION_LOGIC)
from test_p2b_t02x_readonly_optin import test_public_generated_route_preserves_default_bytes
from test_p2b_t02x_stale_ack_release import BENCH, test_exact_selected_preflight_and_source


ROOT = Path(__file__).resolve().parents[1]
BRIDGE_SHA256 = 'f084c12f78524caede3c09b8f2363146ede0dae674cb3770b7e585b83b4ae560'

NEW_SINK = r"""  old_and_new_sink : process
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
    wait until core_cyc = '1' and data_mem_cyc = '1';
    assert core_addr = x"00000014" and data_mem_addr = x"00000040" and
           data_mem_we = '0' and data_mem_sel = "0011"
      report "new request roles or fields mismatch" severity failure;
    wait until falling_edge(clk_core);
    assert core_cyc = '1' and data_mem_cyc = '1' and
           core_addr = x"00000014" and data_mem_addr = x"00000040"
      report "new requests changed before ACK" severity failure;
    wait until falling_edge(clk_core);
    core_data_in <= x"11223344";
    data_mem_data_in <= x"55667788";
    core_ack <= '1'; data_mem_ack <= '1';
    wait until rising_edge(clk_core); wait for 1 ns;
    core_ack <= '0'; data_mem_ack <= '0';
    wait;
  end process;

"""

NEW_STIMULUS_TAIL = r"""    rst_core <= '0';
    t02x_req <= '1'; t02x_addr <= x"00000014";
    t02x_data_req <= '1'; t02x_data_we <= '0'; t02x_data_be <= "0011";
    t02x_data_addr <= x"00000040";
    t02x_data_wdata <= x"00000009";
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_ack = '1' and data_mem_ack = '1' and
           t02x_grant = '0' and t02x_data_grant = '0' and
           core_cyc = '0' and data_mem_cyc = '0' and
           t02x_valid = '0' and t02x_data_valid = '0'
      report "stale ACK was admitted on first release edge" severity failure;
    wait until rising_edge(clk_core); wait for 1 ns;
    assert t02x_grant = '0' and t02x_data_grant = '0' and
           core_cyc = '0' and data_mem_cyc = '0'
      report "stale ACK was admitted while held high" severity failure;
    wait until core_ack = '0' and data_mem_ack = '0'; wait for 1 ns;
    assert t02x_grant = '1' and t02x_data_grant = '1' and
           core_cyc = '0' and data_mem_cyc = '0'
      report "bridge did not rearm after ACK low" severity failure;
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and core_addr = x"00000014" and
           data_mem_cyc = '1' and data_mem_addr = x"00000040" and
           data_mem_sel = "0011" and data_mem_we = '0'
      report "new distinct requests absent" severity failure;
    t02x_req <= '0'; t02x_data_req <= '0';
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and data_mem_cyc = '1' and
           t02x_valid = '0' and t02x_data_valid = '0'
      report "new requests did not hold for new ACK" severity failure;
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' and
           t02x_valid = '1' and t02x_data_valid = '1' and
           t02x_response_word = x"11223344" and
           t02x_data_response_word = x"55667788"
      report "new ACK/response mismatch" severity failure;
    report "T02X_ACK_LOW_REARM_PASS" severity note;
    stop;
  end process;
end architecture;
"""


def selected_positive_bench() -> str:
    start = BENCH.index('  old_sink : process')
    end = BENCH.index('  stimulus : process', start)
    text = BENCH[:start] + NEW_SINK + BENCH[end:]
    marker = '    rst_core <= \'0\';\n    t02x_req <= \'1\'; t02x_addr <= x"00000014";'
    start = text.index(marker)
    text = text[:start] + NEW_STIMULUS_TAIL
    assert text.count('__DECLARATIONS__') == 1 and text.count('__LOGIC__') == 1
    return text.replace('__DECLARATIONS__', INSTRUCTION_DECLARATIONS + DATA_DECLARATIONS) \
               .replace('__LOGIC__', INSTRUCTION_LOGIC + DATA_LOGIC)


def test_selected_rearm_source_and_default_bytes(tmp_path: Path):
    test_exact_selected_preflight_and_source()
    assert hashlib.sha256((ROOT / 'core/t02x_held_bridge.py').read_bytes()).hexdigest() == BRIDGE_SHA256
    assert INSTRUCTION_LOGIC.count("t02x_req = '1' and core_ack = '0'") == 2
    assert DATA_LOGIC.count("t02x_data_req = '1' and data_mem_ack = '0'") == 2
    test_public_generated_route_preserves_default_bytes(tmp_path)
    assert 'T02X_ACK_LOW_REARM_PASS' in selected_positive_bench()


def test_selected_rearm_positive_once(tmp_path: Path):
    test_selected_rearm_source_and_default_bytes(tmp_path / 'pure')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    ghdl = shutil.which('ghdl')
    assert ghdl
    source = tmp_path / 'tb.vhd'
    source.write_text(selected_positive_bench())
    calls = []
    for argv in ([ghdl, '-a', '--std=08', str(source)],
                 [ghdl, '-e', '--std=08', 'tb'],
                 [ghdl, '-r', '--std=08', 'tb', '--assert-level=error', '--stop-time=130ns']):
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
    assert 'T02X_ACK_LOW_REARM_PASS' in calls[-1]['stdout']
