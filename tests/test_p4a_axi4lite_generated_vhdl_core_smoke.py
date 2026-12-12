"""One bounded generated VHDL AXI4-Lite core-only compile probe."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest import mock

import pytest

import main


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "2830592c32529a1edd4cf3cb6aa3267f4e5a47df2a559341006c12be8988f3d2",
    "core/make_wrapper.py": "c26570612315180c5f3c227f7b796c0c8146738278c1679e9c7b5134e1208be2",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
    "internal/axi4lite_to_wishbone.vhd": "5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b",
}
PORTS = (
    "AWADDR", "AWPROT", "AWVALID", "AWREADY", "WDATA", "WSTRB",
    "WVALID", "WREADY", "BRESP", "BVALID", "BREADY", "ARADDR",
    "ARPROT", "ARVALID", "ARREADY", "RDATA", "RRESP", "RVALID",
    "RREADY",
)
CORE = """library ieee;
use ieee.std_logic_1164.all;

entity fixture_core is
  port (
    clk_i : in std_logic; rst_ni : in std_logic;
    AWADDR : out std_logic_vector(31 downto 0);
    AWPROT : out std_logic_vector(2 downto 0);
    AWVALID : out std_logic; AWREADY : in std_logic;
    WDATA : out std_logic_vector(31 downto 0);
    WSTRB : out std_logic_vector(3 downto 0);
    WVALID : out std_logic; WREADY : in std_logic;
    BRESP : in std_logic_vector(1 downto 0);
    BVALID : in std_logic; BREADY : out std_logic;
    ARADDR : out std_logic_vector(31 downto 0);
    ARPROT : out std_logic_vector(2 downto 0);
    ARVALID : out std_logic; ARREADY : in std_logic;
    RDATA : in std_logic_vector(31 downto 0);
    RRESP : in std_logic_vector(1 downto 0);
    RVALID : in std_logic; RREADY : out std_logic
  );
end entity;

architecture rtl of fixture_core is
begin
  AWADDR <= (others => '0'); AWPROT <= (others => '0'); AWVALID <= '0';
  WDATA <= (others => '0'); WSTRB <= (others => '0'); WVALID <= '0';
  BREADY <= '0'; ARADDR <= (others => '0'); ARPROT <= (others => '0');
  ARVALID <= '0'; RREADY <= '0';
end architecture;
"""
BENCH = """library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
begin
  dut : entity work.processorci_top
    port map (
      sys_clk => clk, rst_n => rst_n,
      core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
      core_sel => core_sel, core_addr => core_addr,
      core_data_out => core_data_out,
      core_data_in => (others => '0'), core_ack => '0'
    );
  process
  begin
    wait for 2 ns; rst_n <= '1';
    wait for 2 ns; clk <= '1';
    wait for 2 ns; clk <= '0';
    wait for 2 ns;
    assert core_cyc = '0' and core_stb = '0'
      report "idle core started a transfer" severity failure;
    report "GENERATED_VHDL_CORE_SMOKE_PASS" severity note;
    finish;
  end process;
end architecture;
"""


def _scratch_bytes(path):
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def test_generated_vhdl_core_only_smoke():
    mem = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert mem and int(mem.group(1)) * 1024 >= 12 * 1024**3, "blocked: MemAvailable <12 GiB"
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3, "blocked: /tmp free <4 GiB"
    for relative, expected in PINS.items():
        actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        assert actual == expected, f"source pin changed: {relative} {actual}"
    ghdl = shutil.which("ghdl")
    assert ghdl, "blocked: GHDL unavailable"

    with tempfile.TemporaryDirectory(prefix="p4a-generated-vhdl-core-", dir="/tmp") as scratch:
        work = Path(scratch)
        source, config, output = (work / name for name in ("source", "config", "output"))
        source.mkdir()
        config.mkdir()
        core = source / "fixture_core.vhd"
        core.write_text(CORE)
        (config / "fixture.json").write_text(json.dumps({
            "files": [core.name], "top_module": "fixture_core",
            "interface": {"bus_type": "AXI-Lite", "memory_interface": "Single"},
            "connections": {name: name for name in PORTS},
        }))
        with mock.patch.object(main, "process_vhdl", return_value=(CORE, [], [], [str(core)])), \
             mock.patch.object(main, "simulate_to_check") as built_in_validation:
            main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                               str(output), False, False)
        built_in_validation.assert_called_once()
        wrapper_file = output / "fixture.vhd"
        wrapper = wrapper_file.read_text()
        declarations, concurrent = wrapper.split("\nbegin\n", 1)
        adapter_source = (ROOT / "core/bus_defines.py").read_text()
        adapter_declarations = adapter_source.split('axi4_lite_adapter_vhd = """', 1)[1].split(
            'u_AXI4Lite_to_Wishbone :', 1
        )[0]
        adapter_signals = re.findall(r"(?m)^signal\s+(\w+)\s*:", adapter_declarations)
        assert len(adapter_signals) == 19
        for signal_name in adapter_signals:
            assert re.search(rf"(?m)^\s*signal\s+{signal_name}\s*:", declarations)
            assert not re.search(rf"(?m)^\s*signal\s+{signal_name}\s*:", concurrent)
        assert "u_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone" not in declarations
        assert "u_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone" in concurrent
        assert wrapper.count("u_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone") == 1
        instance = wrapper.split("u_AXI4Lite_to_Wishbone : entity work.AXI4Lite_to_Wishbone", 1)[1]
        generic_map = instance.split("port map (", 1)[0]
        assert re.search(r"ADDR_WIDTH\s*=>\s*32", generic_map)
        assert re.search(r"DATA_WIDTH\s*=>\s*32", generic_map)
        assert "DECOUPLED_WRITE_OPT_IN" not in generic_map
        assert re.search(r"DECOUPLED_WRITE_OPT_IN\s*:\s*boolean\s*:=\s*false",
                         (ROOT / "internal/axi4lite_to_wishbone.vhd").read_text())
        assert re.search(r"wb_err_i\s*=>\s*'0'", instance)
        (work / "tb.vhd").write_text(BENCH)

        rss_file = work / "peak-rss-kib.txt"
        command = ["/usr/bin/time", "-f", "%M", "-o", str(rss_file), ghdl,
                   "-a", "--std=08", str(ROOT / "internal/axi4lite_to_wishbone.vhd"),
                   str(core), str(wrapper_file), str(work / "tb.vhd")]
        started = time.monotonic()
        try:
            analysis = subprocess.run(command, cwd=work, capture_output=True,
                                      text=True, timeout=90)
        except subprocess.TimeoutExpired as error:
            pytest.fail(f"single GHDL analysis exceeded 90 seconds: {error}; "
                        f"scratch_bytes={_scratch_bytes(work)}")
        rss_text = rss_file.read_text() if rss_file.exists() else ""
        rss_match = re.search(r"(?m)^(\d+)\s*$", rss_text)
        peak = rss_match.group(1) if rss_match else "unknown"
        metrics = f"peak_rss_kib={peak} scratch_bytes={_scratch_bytes(work)}"
        assert analysis.returncode == 0, (
            f"single generated-wrapper GHDL analysis failed; {metrics}\n"
            f"{analysis.stdout}{analysis.stderr}")
        remaining = max(0.001, 90 - (time.monotonic() - started))
        elaboration = subprocess.run([ghdl, "-e", "--std=08", "tb"], cwd=work,
                                     capture_output=True, text=True, timeout=remaining)
        assert elaboration.returncode == 0, (
            f"single generated-wrapper GHDL elaboration failed; {metrics}\n"
            f"{elaboration.stdout}{elaboration.stderr}")
        remaining = min(5, max(0.001, 90 - (time.monotonic() - started)))
        run = subprocess.run([ghdl, "-r", "--std=08", "tb", "--stop-time=20ns"],
                             cwd=work, capture_output=True, text=True, timeout=remaining)
        assert run.returncode == 0, f"short run failed; {metrics}\n{run.stdout}{run.stderr}"
        assert "GENERATED_VHDL_CORE_SMOKE_PASS" in run.stdout
        print(f"generated VHDL wrapper analysis, elaboration, and short run passed; {metrics}")
