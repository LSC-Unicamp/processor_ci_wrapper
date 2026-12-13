"""Selected T02x bridge reset cancellation with Wrapper's actual Memory entity."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import main
from core import hdl_process
from core.t02x_held_bridge import render_t02x_held_bridge


ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/T02x.json")
SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x")
MEMORY = ROOT / "internal/memory.vhd"
TOP = ROOT / "internal/verification_top.vhd"
CONFIG_SHA = "e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843"
MEMORY_SHA = "78665abcab877a986ff0c30c1acdc6ca575971a9e893962495bfd8910fc8003d"
TOP_SHA = "08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc"
BRIDGE_SHA = "f084c12f78524caede3c09b8f2363146ede0dae674cb3770b7e585b83b4ae560"
HDL_PROCESS_SHA = "63b279f1650f8883be451192001e52b0edb8cc77fc0020e997550a39599c2367"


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

  MainMemory : entity work.Memory
    generic map (MEMORY_FILE => "__MAIN_HEX__", MEMORY_SIZE => 4096)
    port map (clk => clk_core, cyc_i => core_cyc, stb_i => core_stb,
      we_i => '0', addr_i => core_addr, data_i => (others => '0'),
      data_o => core_data_in, ack_o => core_ack);
  SecondMemory : entity work.Memory
    generic map (MEMORY_FILE => "__DATA_HEX__", MEMORY_SIZE => 4096)
    port map (clk => clk_core, cyc_i => data_mem_cyc, stb_i => data_mem_stb,
      we_i => data_mem_we, addr_i => data_mem_addr, data_i => data_mem_data_out,
      data_o => data_mem_data_in, ack_o => data_mem_ack);

  stimulus : process
  begin
    wait for 20 ns;
    rst_core <= '0';
    t02x_req <= '1'; t02x_addr <= x"00000010";
    t02x_data_req <= '1'; t02x_data_we <= '0';
    t02x_data_be <= "1111"; t02x_data_addr <= x"0000003C";
    t02x_data_wdata <= (others => '0');
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and data_mem_cyc = '1' and
           core_ack = '1' and data_mem_ack = '1' and
           core_data_in = x"A5A5A5A5" and data_mem_data_in = x"5A5A5A5A"
      report "old bundled-memory request/ACK/data absent" severity failure;
    t02x_req <= '0'; t02x_data_req <= '0'; rst_core <= '1';
    wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' and
           core_ack = '0' and data_mem_ack = '0'
      report "bundled memory ACK persisted after cancellation" severity failure;
    wait until rising_edge(clk_core); wait for 1 ns;
    assert t02x_valid = '0' and t02x_data_valid = '0'
      report "canceled response reached the core" severity failure;
    rst_core <= '0';
    t02x_req <= '1'; t02x_addr <= x"00000014";
    t02x_data_req <= '1'; t02x_data_we <= '0';
    t02x_data_be <= "0011"; t02x_data_addr <= x"00000040";
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '1' and data_mem_cyc = '1' and
           core_addr = x"00000014" and data_mem_addr = x"00000040" and
           core_ack = '1' and data_mem_ack = '1' and
           core_data_in = x"11223344" and data_mem_data_in = x"55667788"
      report "new bundled-memory request/ACK/data mismatch" severity failure;
    t02x_req <= '0'; t02x_data_req <= '0';
    wait until rising_edge(clk_core); wait for 1 ns;
    assert core_cyc = '0' and data_mem_cyc = '0' and
           t02x_valid = '1' and t02x_data_valid = '1' and
           t02x_response_word = x"11223344" and
           t02x_data_response_word = x"55667788"
      report "new response was not paired with new request" severity failure;
    report "T02X_BUNDLED_MEMORY_RESET_CONTRACT_PASS" severity note;
    stop;
  end process;
end architecture;
"""


def _write_image(path: Path, old_index: int, old_word: str,
                 new_index: int, new_word: str) -> None:
    words = ["00000000"] * (new_index + 1)
    words[old_index] = old_word
    words[new_index] = new_word
    path.write_text("\n".join(words) + "\n")


def test_bundled_sink_source_and_selected_profile():
    assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == CONFIG_SHA
    assert hashlib.sha256(MEMORY.read_bytes()).hexdigest() == MEMORY_SHA
    assert hashlib.sha256(TOP.read_bytes()).hexdigest() == TOP_SHA
    assert hashlib.sha256((ROOT / "core/t02x_held_bridge.py").read_bytes()).hexdigest() == BRIDGE_SHA
    assert hashlib.sha256((ROOT / "core/hdl_process.py").read_bytes()).hexdigest() == HDL_PROCESS_SHA
    assert "ack_o <= cyc_i and stb_i;" in MEMORY.read_text()
    rendered_top = hdl_process._render_vhdl_verification_top(True)
    assert rendered_top.count("MainMemory : entity work.Memory") == 1
    assert rendered_top.count("SecondMemory : entity work.Memory") == 1
    assert "ack_o  => core_ack" in rendered_top
    assert "ack_o  => data_mem_ack" in rendered_top
    job_source = (ROOT / "core/hdl_process.py").read_text()
    assert "os.path.join(INTERNAL_DIR, 'memory.vhd')" in job_source
    assert "rendered_verification_top = build_path / 'verification_top.vhd'" in job_source
    assert "simulation_files = list(files_list) + harness_files" in job_source
    assert main._preflight_t02x_readonly_instruction_opt_in(
        json.loads(CONFIG.read_text()), "T02x", str(SOURCE), False, True)


def test_selected_vhdl_job_binds_bundled_sink(tmp_path: Path, monkeypatch):
    test_bundled_sink_source_and_selected_profile()
    wrapper = tmp_path / "wrapper.vhd"
    wrapper.write_text("-- source binding fixture\n")
    image = tmp_path / "memory.hex"
    image.write_text("00000000\n")
    seen = []

    def capture(argv, cwd, env=None, timeout=None):
        seen.append(tuple(argv))
        return subprocess.CompletedProcess(argv, 0, "Expected output reached\n", "")

    monkeypatch.setattr(hdl_process, "_run_capture", capture)
    result = hdl_process.validate_wrapper_simulation(
        "T02x", [], [], wrapper_path=wrapper, second_memory=True,
        is_vhdl=True, build_dir=tmp_path / "build", memory_file=image,
        data_memory_file=image, vhdl_standard="08",
    )
    assert result["status"] == "pass"
    assert len(seen) == 3
    assert seen[0].count(str(MEMORY)) == 1
    assert all(str(MEMORY) not in argv for argv in seen[1:])
    rendered = (tmp_path / "build/verification_top.vhd").read_text()
    assert rendered.count("entity work.Memory") == 2
    assert "ack_o  => core_ack" in rendered
    assert "ack_o  => data_mem_ack" in rendered


def test_actual_bundled_memory_cancels_ack_and_pairs_new_response(tmp_path: Path):
    test_bundled_sink_source_and_selected_profile()
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl is not None
    main_hex, data_hex = tmp_path / "main.hex", tmp_path / "data.hex"
    _write_image(main_hex, 4, "A5A5A5A5", 5, "11223344")
    _write_image(data_hex, 15, "5A5A5A5A", 16, "55667788")
    declarations, logic = render_t02x_held_bridge()
    source = tmp_path / "tb.vhd"
    source.write_text(BENCH.replace("__DECLARATIONS__", declarations)
                      .replace("__LOGIC__", logic)
                      .replace("__MAIN_HEX__", str(main_hex))
                      .replace("__DATA_HEX__", str(data_hex)))
    calls = []
    for argv in ([ghdl, "-a", "--std=08", str(MEMORY), str(source)],
                 [ghdl, "-e", "--std=08", "tb"],
                 [ghdl, "-r", "--std=08", "tb", "--assert-level=error", "--stop-time=80ns",
                  f"--vcd={tmp_path / 'bundled_reset.vcd'}"]):
        metric = tmp_path / f"time_{len(calls)}.txt"
        result = subprocess.run(["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
                                 "-o", str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True, timeout=60)
        calls.append({"argv": argv, "returncode": result.returncode,
                      "time": metric.read_text().strip(), "stdout": result.stdout,
                      "stderr": result.stderr})
        (tmp_path / "checkpoint.json").write_text(json.dumps({
            "fixture_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "main_image_sha256": hashlib.sha256(main_hex.read_bytes()).hexdigest(),
            "data_image_sha256": hashlib.sha256(data_hex.read_bytes()).hexdigest(),
            "calls": calls}, indent=2) + "\n")
        assert result.returncode == 0, (result.stdout, result.stderr)
    assert "T02X_BUNDLED_MEMORY_RESET_CONTRACT_PASS" in calls[-1]["stdout"]
