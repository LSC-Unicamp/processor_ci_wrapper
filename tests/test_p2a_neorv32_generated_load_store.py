"""One bounded real-core NEORV32 generated-wrapper load/store checkpoint."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from core.neorv32_record_binding import (
    CONNECTIONS, GENERIC_VALUES, MARKER, POLICY, SOURCES, preflight,
)


BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
SOURCE = BENCH / "cores/neorv32"
CONFIG = Path(os.environ.get("NEORV32_SELECTED_CONFIG", BENCH / "config/cores/neorv32.json"))
GHDL_SHA256 = "6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d"
CONFIG_SHA256 = "9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba"
WRAPPER_SHA256 = "64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c"


# addi x1,x0,0x100; lw x2,0(x1); sw x2,4(x1); then NOPs.
PROGRAM = {0: 0x10000093, 4: 0x0000A103, 8: 0x0020A223}
READ_VALUE = 0x12345678


TB = """library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb_neorv32_load_store is end entity;
architecture sim of tb_neorv32_load_store is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal core_ack : std_logic := '0';
  signal data_mem_cyc, data_mem_stb, data_mem_we : std_logic;
  signal data_mem_sel : std_logic_vector(3 downto 0);
  signal data_mem_addr, data_mem_data_out : std_logic_vector(31 downto 0);
  signal data_mem_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal data_mem_ack : std_logic := '0';
begin
  clk <= not clk after 5 ns;
  dut : entity work.processorci_top
    port map (
      sys_clk => clk, rst_n => rst_n,
      core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
      core_sel => core_sel, core_addr => core_addr,
      core_data_out => core_data_out, core_data_in => core_data_in,
      core_ack => core_ack,
      data_mem_cyc => data_mem_cyc, data_mem_stb => data_mem_stb,
      data_mem_we => data_mem_we, data_mem_sel => data_mem_sel,
      data_mem_addr => data_mem_addr, data_mem_data_out => data_mem_data_out,
      data_mem_data_in => data_mem_data_in, data_mem_ack => data_mem_ack
    );

  reset_driver : process
  begin
    wait until rising_edge(clk);
    wait until rising_edge(clk);
    wait until falling_edge(clk);
    rst_n <= '1';
    wait;
  end process;

  instruction_responder : process
    variable expected_addr : unsigned(31 downto 0) := (others => '0');
    variable fetched : natural := 0;
    variable word : std_logic_vector(31 downto 0);
  begin
    wait until rst_n = '1';
    for request in 0 to 30 loop
      wait until core_stb = '1' for 1800 ns;
      assert core_stb = '1' and core_cyc = '1'
        report "instruction request timeout" severity failure;
      assert core_we = '0' and core_sel = "1111" and
             core_addr = std_logic_vector(expected_addr)
        report "instruction role, mask or sequential address mismatch" severity failure;
      case core_addr is
        when x"00000000" => word := x"10000093"; -- addi x1,x0,0x100
        when x"00000004" => word := x"0000A103"; -- lw x2,0(x1)
        when x"00000008" => word := x"0020A223"; -- sw x2,4(x1)
        when others      => word := x"00000013"; -- addi x0,x0,0
      end case;
      report "NEORV32_IF_REQUEST addr=" & to_hstring(core_addr) &
             " word=" & to_hstring(word) severity note;
      for held in 1 to 2 loop
        wait until rising_edge(clk);
        wait for 1 ns;
        assert core_cyc = '1' and core_stb = '1' and
               core_addr = std_logic_vector(expected_addr) and core_we = '0'
          report "instruction request withdrew before delayed ACK" severity failure;
      end loop;
      core_data_in <= word;
      core_ack <= '1';
      wait until rising_edge(clk);
      wait for 1 ns;
      core_ack <= '0';
      assert core_cyc = '0' and core_stb = '0'
        report "instruction request remained after ACK" severity failure;
      report "NEORV32_IF_ACK addr=" & to_hstring(std_logic_vector(expected_addr))
        severity note;
      expected_addr := expected_addr + 4;
      fetched := fetched + 1;
    end loop;
    wait;
  end process;

  data_responder : process
  begin
    wait until rst_n = '1';
    wait until data_mem_stb = '1' for 1800 ns;
    assert data_mem_stb = '1' and data_mem_cyc = '1'
      report "data read request timeout" severity failure;
    assert data_mem_we = '0' and data_mem_addr = x"00000100" and
           data_mem_sel = "1111"
      report "data read address/mask/direction mismatch" severity failure;
    report "NEORV32_DBUS_READ_REQUEST addr=00000100" severity note;
    for held in 1 to 3 loop
      wait until rising_edge(clk);
      wait for 1 ns;
      assert data_mem_stb = '1' and data_mem_cyc = '1' and
             data_mem_we = '0' and data_mem_addr = x"00000100" and
             data_mem_sel = "1111"
        report "data read request withdrew or changed before delayed ACK"
        severity failure;
    end loop;
    data_mem_data_in <= x"12345678";
    data_mem_ack <= '1';
    wait until rising_edge(clk);
    wait for 1 ns;
    data_mem_ack <= '0';
    assert data_mem_stb = '0' and data_mem_cyc = '0'
      report "data read request remained after ACK" severity failure;
    report "NEORV32_DBUS_READ_ACK value=12345678 held=3" severity note;

    wait until data_mem_stb = '1' for 1800 ns;
    assert data_mem_stb = '1' and data_mem_cyc = '1'
      report "data write after read-response timeout" severity failure;
    assert data_mem_we = '1' and data_mem_addr = x"00000104" and
           data_mem_sel = "1111" and data_mem_data_out = x"12345678"
      report "CPU did not use read response for following store" severity failure;
    report "NEORV32_DBUS_WRITE_REQUEST addr=00000104 value=12345678"
      severity note;
    for held in 1 to 2 loop
      wait until rising_edge(clk);
      wait for 1 ns;
      assert data_mem_stb = '1' and data_mem_cyc = '1' and
             data_mem_we = '1' and data_mem_addr = x"00000104" and
             data_mem_sel = "1111" and data_mem_data_out = x"12345678"
        report "data write request withdrew or changed before delayed ACK"
        severity failure;
    end loop;
    data_mem_ack <= '1';
    wait until rising_edge(clk);
    wait for 1 ns;
    data_mem_ack <= '0';
    assert data_mem_stb = '0' and data_mem_cyc = '0'
      report "data write request remained after ACK" severity failure;
    report "NEORV32_LOAD_STORE_PASS read=00000100 write=00000104 value=12345678"
      severity note;
    finish;
  end process;

  watchdog : process
  begin
    wait for 2200 ns;
    assert false report "NEORV32 load/store watchdog" severity failure;
  end process;
end architecture;
"""


def _scratch_bytes(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def test_pinned_generated_neorv32_load_store(tmp_path: Path):
    assert PROGRAM == {0: 0x10000093, 4: 0x0000A103, 8: 0x0020A223}
    assert READ_VALUE == 0x12345678
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = Path(shutil.which("ghdl") or "")
    assert ghdl.is_file() and hashlib.sha256(ghdl.read_bytes()).hexdigest() == GHDL_SHA256
    assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == CONFIG_SHA256
    config = json.loads(CONFIG.read_text())
    assert config["interface"][MARKER] is True
    assert config["generic_map"] == GENERIC_VALUES
    assert config["connections"] == CONNECTIONS
    assert config["neorv32_bridge_policy"] == POLICY
    assert preflight(config, "neorv32", SOURCE, is_vhdl=True, generated_route=True)

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "neorv32.json").write_text(json.dumps(config))
    output = tmp_path / "generated"
    with mock.patch.object(main, "connect_interfaces", side_effect=AssertionError(
            "authored roles must bypass the model")), \
            mock.patch.object(main, "_validate_staged_wrapper") as validator:
        main.build_wrapper(
            str(config_dir), "neorv32", 10, "unused", str(SOURCE),
            str(output), False, False,
        )
    assert validator.call_count == 1
    wrapper = output / "neorv32.vhd"
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == WRAPPER_SHA256
    bench = tmp_path / "tb_neorv32_load_store.vhd"
    bench.write_text(TB)
    build = tmp_path / "ghdl"
    build.mkdir()

    commands = [
        [str(ghdl), "-a", "--std=08", "--work=neorv32",
         *(str(SOURCE / relative) for relative, _ in SOURCES)],
        [str(ghdl), "-a", "--std=08", "-P.", str(wrapper), str(bench)],
        [str(ghdl), "-e", "--std=08", "-P.", "tb_neorv32_load_store"],
        [str(ghdl), "-r", "--std=08", "-P.", "tb_neorv32_load_store",
         "--stop-time=2300ns"],
    ]
    record = {
        "wrapper_sha256": WRAPPER_SHA256,
        "bench_sha256": hashlib.sha256(bench.read_bytes()).hexdigest(),
        "source_count": len(SOURCES), "ghdl_sha256": GHDL_SHA256,
        "program": {f"{address:08x}": f"{word:08x}" for address, word in PROGRAM.items()},
        "read_value": f"{READ_VALUE:08x}", "calls": [],
    }
    for index, argv in enumerate(commands):
        metric = build / f"time_{index}.txt"
        result = subprocess.run(
            ["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
             "-o", str(metric), *argv],
            cwd=build, text=True, capture_output=True, timeout=120,
        )
        (build / f"stdout_{index}.txt").write_text(result.stdout)
        (build / f"stderr_{index}.txt").write_text(result.stderr)
        record["calls"].append({
            "argv": argv, "returncode": result.returncode,
            "time": metric.read_text().strip(),
            "stdout": result.stdout[-4000:], "stderr": result.stderr[-4000:],
            "scratch_bytes": _scratch_bytes(build),
        })
        (tmp_path / "checkpoint.json").write_text(json.dumps(record, indent=2))
        assert result.returncode == 0, (
            f"GHDL step {index} failed; raw evidence at {tmp_path}: "
            f"{result.stderr[-800:]} {result.stdout[-500:]}"
        )
    observed = (build / "stdout_3.txt").read_text()
    assert "NEORV32_DBUS_READ_ACK value=12345678 held=3" in observed
    assert "NEORV32_DBUS_WRITE_REQUEST addr=00000104 value=12345678" in observed
    assert "NEORV32_LOAD_STORE_PASS read=00000100 write=00000104 value=12345678" in observed
