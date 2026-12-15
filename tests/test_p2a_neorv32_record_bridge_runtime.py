"""Bounded GHDL transaction check of the exact emitted NEORV32 bridge text."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

from core.neorv32_record_binding import (
    PACKAGE_SHA256, render_record_bridge,
)


SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32")
PACKAGE = SOURCE / "rtl/core/neorv32_package.vhd"
GHDL_SHA256 = "6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d"


def _scratch_bytes(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _bench() -> str:
    declarations, assignments = render_record_bridge()
    return f"""library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
library neorv32;
use neorv32.neorv32_package.all;

entity tb_neorv32_bridge is end entity;
architecture sim of tb_neorv32_bridge is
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
    variable core_samples : natural := 0;
    variable data_samples : natural := 0;
    variable core_responses : natural := 0;
    variable data_responses : natural := 0;
  begin
    ibus_req <= ireq;
    dbus_req <= dreq;
    wait until rising_edge(clk_core);
    wait for 1 ns;
    rst_core <= '0';
    ireq.addr := x"00000020";
    ireq.ben := "1111";
    ireq.rw := '0';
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
    assert core_cyc = '1' and core_stb = '1' and core_we = '0' and
           core_addr = x"00000020" and core_sel = "1111"
      report "instruction request capture mismatch" severity failure;
    assert data_mem_cyc = '1' and data_mem_stb = '1' and data_mem_we = '1' and
           data_mem_addr = x"00000044" and data_mem_data_out = x"A1B2C3D4" and
           data_mem_sel = "0101"
      report "data request capture or role mismatch" severity failure;
    ireq.stb := '0';
    dreq.stb := '0';
    ibus_req <= ireq;
    dbus_req <= dreq;

    for step in 1 to 2 loop
      wait until rising_edge(clk_core);
      wait for 1 ns;
      assert core_cyc = '1' and core_stb = '1' and core_addr = x"00000020"
        report "instruction request withdrew before delayed ACK" severity failure;
      assert data_mem_cyc = '1' and data_mem_stb = '1' and
             data_mem_addr = x"00000044" and data_mem_sel = "0101"
        report "data request withdrew or changed before delayed ACK" severity failure;
      assert ibus_rsp.ack = '0' and dbus_rsp.ack = '0'
        report "premature CPU response" severity failure;
      core_samples := core_samples + 1;
      data_samples := data_samples + 1;
    end loop;

    core_data_in <= x"11223344";
    core_ack <= '1';
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert core_cyc = '0' and core_stb = '0' and
           ibus_rsp.ack = '1' and ibus_rsp.err = '0' and
           ibus_rsp.data = x"11223344"
      report "instruction delayed response mismatch" severity failure;
    assert data_mem_cyc = '1' and data_mem_stb = '1' and dbus_rsp.ack = '0'
      report "data role changed on instruction ACK" severity failure;
    core_responses := core_responses + 1;
    core_ack <= '0';

    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert ibus_rsp.ack = '0' and data_mem_cyc = '1' and data_mem_stb = '1'
      report "instruction duplicate response or data early withdrawal" severity failure;
    data_samples := data_samples + 1;
    data_mem_data_in <= x"55667788";
    data_mem_ack <= '1';
    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert data_mem_cyc = '0' and data_mem_stb = '0' and
           dbus_rsp.ack = '1' and dbus_rsp.err = '0' and
           dbus_rsp.data = x"55667788"
      report "data delayed response mismatch" severity failure;
    assert ibus_rsp.ack = '0'
      report "instruction role responded to data ACK" severity failure;
    data_responses := data_responses + 1;
    data_mem_ack <= '0';

    wait until rising_edge(clk_core);
    wait for 1 ns;
    assert ibus_rsp.ack = '0' and dbus_rsp.ack = '0' and
           core_cyc = '0' and data_mem_cyc = '0'
      report "duplicate response or request after completion" severity failure;
    assert core_samples = 2 and data_samples = 3 and
           core_responses = 1 and data_responses = 1
      report "request/response witness count mismatch" severity failure;
    report "NEORV32_BRIDGE_PASS core_samples=2 data_samples=3 core_rsp=1 data_rsp=1"
      severity note;
    finish;
  end process;
end architecture;
"""


def test_independent_instruction_read_and_data_write_with_delayed_acks(tmp_path: Path):
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    assert hashlib.sha256(PACKAGE.read_bytes()).hexdigest() == PACKAGE_SHA256
    ghdl = Path(shutil.which("ghdl") or "")
    assert ghdl.is_file() and hashlib.sha256(ghdl.read_bytes()).hexdigest() == GHDL_SHA256
    bench = tmp_path / "tb_neorv32_bridge.vhd"
    bench.write_text(_bench())
    commands = [
        [str(ghdl), "-a", "--std=08", "--work=neorv32", str(PACKAGE)],
        [str(ghdl), "-a", "--std=08", "-P.", str(bench)],
        [str(ghdl), "-e", "--std=08", "-P.", "tb_neorv32_bridge"],
        [str(ghdl), "-r", "--std=08", "-P.", "tb_neorv32_bridge", "--stop-time=200ns"],
    ]
    record = {"bench_sha256": hashlib.sha256(bench.read_bytes()).hexdigest(),
              "package_sha256": PACKAGE_SHA256, "ghdl_sha256": GHDL_SHA256,
              "calls": []}
    for index, argv in enumerate(commands):
        metric = tmp_path / f"time_{index}.txt"
        result = subprocess.run(
            ["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
             "-o", str(metric), *argv],
            cwd=tmp_path, text=True, capture_output=True, timeout=60,
        )
        (tmp_path / f"stdout_{index}.txt").write_text(result.stdout)
        (tmp_path / f"stderr_{index}.txt").write_text(result.stderr)
        record["calls"].append({
            "argv": argv, "returncode": result.returncode,
            "time": metric.read_text().strip(),
            "stdout": result.stdout[-2000:], "stderr": result.stderr[-2000:],
            "scratch_bytes": _scratch_bytes(tmp_path),
        })
        (tmp_path / "checkpoint.json").write_text(json.dumps(record, indent=2))
        assert result.returncode == 0, (
            f"GHDL step {index} failed; raw evidence at {tmp_path}: {result.stderr[-700:]}"
        )
    assert "NEORV32_BRIDGE_PASS core_samples=2 data_samples=3 core_rsp=1 data_rsp=1" in (
        tmp_path / "stdout_3.txt").read_text()
