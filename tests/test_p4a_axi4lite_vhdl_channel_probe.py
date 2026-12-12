"""Bounded, frozen VHDL AXI4-Lite negative channel/response observation."""

import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4lite_to_wishbone.vhd"
ADAPTER_SHA256 = "e36b6503625a7577444e898e80a6c079367db12636180d368955194af62e27a0"

BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;

entity tb is
  generic (SCENARIO : integer := 1);
end entity;

architecture sim of tb is
  signal clk, resetn : std_logic := '0';
  signal awaddr, wdata, araddr, wb_dat_i : std_logic_vector(31 downto 0) := (others => '0');
  signal awvalid, wvalid, bready, arvalid, rready : std_logic := '0';
  signal awready, wready, bvalid, arready, rvalid : std_logic;
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal wstrb : std_logic_vector(3 downto 0) := (others => '0');
  signal rdata, wb_adr_o, wb_dat_o : std_logic_vector(31 downto 0);
  signal wb_sel_o : std_logic_vector(3 downto 0);
  signal wb_we_o, wb_stb_o, wb_cyc_o : std_logic;
  signal wb_ack_i, wb_err_i : std_logic := '0';
  signal sink_count : integer := 0;
  signal sink_seen : integer := 0;
  signal edge_no : integer := 0;
begin
  dut : entity work.AXI4Lite_to_Wishbone
    port map (
      ACLK => clk, ARESETN => resetn,
      AWADDR => awaddr, AWPROT => "000", AWVALID => awvalid, AWREADY => awready,
      WDATA => wdata, WSTRB => wstrb, WVALID => wvalid, WREADY => wready,
      BRESP => bresp, BVALID => bvalid, BREADY => bready,
      ARADDR => araddr, ARPROT => "000", ARVALID => arvalid, ARREADY => arready,
      RDATA => rdata, RRESP => rresp, RVALID => rvalid, RREADY => rready,
      wb_adr_o => wb_adr_o, wb_dat_o => wb_dat_o, wb_we_o => wb_we_o,
      wb_stb_o => wb_stb_o, wb_cyc_o => wb_cyc_o, wb_sel_o => wb_sel_o,
      wb_dat_i => wb_dat_i, wb_ack_i => wb_ack_i, wb_err_i => wb_err_i);

  -- The sink sees only Wishbone pins. It ACKs after two falling-edge samples
  -- of the same visible request, independently of AXI master timing.
  sink : process
    variable count : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if resetn = '0' then
      count := 0;
      wb_ack_i <= '0';
    elsif wb_cyc_o = '1' and wb_stb_o = '1' then
      if count = 0 then
        held := wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o;
      else
        assert (wb_adr_o & wb_we_o & wb_dat_o & wb_sel_o) = held
          report "WB request changed before ACK" severity failure;
      end if;
      count := count + 1;
      assert count <= 2 report "WB ACK not consumed" severity failure;
      if count = 2 then
        wb_dat_i <= x"89ABCDEF";
        wb_ack_i <= '1';
      end if;
    else
      assert count = 0 or wb_ack_i = '1'
        report "WB request withdrawn before ACK" severity failure;
      count := 0;
      wb_ack_i <= '0';
    end if;
    sink_count <= count;
  end process;

  sink_ack : process(clk)
  begin
    if rising_edge(clk) and resetn = '1' and wb_ack_i = '1' then
      assert sink_count = 2 and wb_cyc_o = '1' and wb_stb_o = '1'
        report "ACK without stable visible WB request" severity failure;
      if SCENARIO = 1 then
        assert wb_we_o = '1' report "expected WB write" severity failure;
      else
        assert wb_we_o = '0' report "expected WB read" severity failure;
      end if;
      sink_seen <= sink_seen + 1;
      report "SINK scenario=" & integer'image(SCENARIO) &
        " edge=" & integer'image(edge_no) & " adr=" & to_hstring(wb_adr_o) &
        " we=" & std_logic'image(wb_we_o) & " data=" & to_hstring(wb_dat_o) &
        " sel=" & to_hstring(wb_sel_o) severity note;
    end if;
  end process;

  stimulus : process
    procedure sample(phase : string; edge : integer) is
    begin
      report "TRACE scenario=" & integer'image(SCENARIO) &
        " phase=" & phase & " edge=" & integer'image(edge) &
        " awv=" & std_logic'image(awvalid) & " awr=" & std_logic'image(awready) &
        " wv=" & std_logic'image(wvalid) & " wr=" & std_logic'image(wready) &
        " wd=" & to_hstring(wdata) & " ws=" & to_hstring(wstrb) &
        " bv=" & std_logic'image(bvalid) & " br=" & std_logic'image(bready) &
        " bp=" & to_hstring(bresp) &
        " arv=" & std_logic'image(arvalid) & " arr=" & std_logic'image(arready) &
        " rv=" & std_logic'image(rvalid) & " rr=" & std_logic'image(rready) &
        " rd=" & to_hstring(rdata) & " rp=" & to_hstring(rresp) &
        " cyc=" & std_logic'image(wb_cyc_o) & " stb=" & std_logic'image(wb_stb_o) &
        " we=" & std_logic'image(wb_we_o) & " adr=" & to_hstring(wb_adr_o) &
        " data=" & to_hstring(wb_dat_o) & " sel=" & to_hstring(wb_sel_o) &
        " ack=" & std_logic'image(wb_ack_i) &
        " seen=" & integer'image(sink_seen) severity note;
    end procedure;
    procedure tick(edge : integer) is
    begin
      edge_no <= edge;
      wait for 5 ns;
      sample("PRE", edge);
      clk <= '1';
      wait for 1 ns;
      sample("POST", edge);
      wait for 4 ns;
      clk <= '0';
      wait for 0 ns;
    end procedure;
  begin
    assert SCENARIO = 1 or SCENARIO = 2 report "invalid scenario" severity failure;
    tick(0); -- reset
    resetn <= '1';
    tick(1); -- prepare READY
    if SCENARIO = 1 then
      awaddr <= x"00001040";
      awvalid <= '1';
      wdata <= x"DEADBEEF";
      wstrb <= x"1";
      tick(2); -- AW accepted while WVALID=0
      awvalid <= '0';
      wvalid <= '1';
      wdata <= x"12345678";
      wstrb <= x"E";
      tick(3); -- W accepted after WB launch
      wvalid <= '0';
    else
      araddr <= x"00002080";
      arvalid <= '1';
      tick(2); -- AR accepted
      arvalid <= '0';
      tick(3); -- WB request held
    end if;
    tick(4); -- delayed sink ACK
    tick(5); -- response must hold, with READY low
    assert sink_seen = 1 report "expected exactly one accepted WB request" severity failure;
    finish;
  end process;

  watchdog : process
  begin
    wait for 100 ns;
    assert false report "bounded simulation watchdog" severity failure;
  end process;
end architecture;
"""

TRACE = re.compile(r"TRACE scenario=\s*(\d+) phase=(PRE|POST) edge=\s*(\d+) (.*)")
SINK = re.compile(r"SINK scenario=\s*(\d+) edge=\s*(\d+) adr=([0-9A-F]+) we='([01])' data=([0-9A-F]+) sel=([0-9A-F]+)")
FIELD = re.compile(r"(\w+)=('?[0-9A-FUXZ]+'?|\d+)")


def _parse(output, scenario):
    rows = {}
    sinks = []
    for line in output.splitlines():
        match = TRACE.search(line)
        if match:
            mode, phase, edge, body = match.groups()
            assert int(mode) == scenario, line
            key = (phase, int(edge))
            assert key not in rows, f"duplicate {key}: {line}"
            rows[key] = {name: value.strip("'") for name, value in FIELD.findall(body)}
        match = SINK.search(line)
        if match:
            mode, edge, adr, we, data, sel = match.groups()
            assert int(mode) == scenario, line
            sinks.append((int(edge), adr, we, data, sel))
    expected = {(phase, edge) for phase in ("PRE", "POST") for edge in range(6)}
    assert set(rows) == expected, f"trace edges {sorted(rows)}; output:\n{output}"
    return rows, sinks


def _check(rows, phase, edge, **expected):
    actual = rows[(phase, edge)]
    for name, value in expected.items():
        assert actual[name] == value, (
            f"first mismatch at {phase} edge {edge} {name}: "
            f"measured {actual[name]}, frozen oracle {value}; pins={actual}"
        )


def test_frozen_vhdl_axi4lite_channel_response_probe():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"VHDL source pin changed: {digest}"
    ghdl = shutil.which("ghdl")
    if ghdl is None:
        pytest.fail("P4-A VHDL channel probe unavailable: GHDL absent; no simulation inference")
    version = subprocess.run([ghdl, "--version"], capture_output=True, text=True, timeout=10)
    if version.returncode != 0 or not re.search(r"GHDL 6(?:\.|\b)", version.stdout):
        pytest.fail(f"P4-A VHDL channel probe unavailable: requires GHDL 6; {version.stdout} {version.stderr}")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_vhdl_") as directory:
        work = Path(directory)
        bench = work / "tb.vhd"
        bench.write_text(BENCH)
        commands = (
            [ghdl, "-a", "--std=08", str(ADAPTER), str(bench)],
            [ghdl, "-e", "--std=08", "tb"],
        )
        for command in commands:
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
            assert result.returncode == 0, (
                f"GHDL setup unavailable: {command!r}\n{result.stdout}\n{result.stderr}"
            )
        traces = {}
        for scenario in (1, 2):
            command = [ghdl, "-r", "--std=08", "tb", f"-gSCENARIO={scenario}",
                       "--assert-level=error", "--stop-time=90ns"]
            result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=10)
            print("\n".join(line for line in result.stdout.splitlines()
                            if "TRACE " in line or "SINK " in line))
            assert result.returncode == 0, f"{command!r}\n{result.stdout}\n{result.stderr}"
            traces[scenario] = _parse(result.stdout, scenario)

    write, write_sinks = traces[1]
    read, read_sinks = traces[2]
    _check(write, "POST", 1, awr="1", wr="0")
    _check(write, "PRE", 2, awv="1", awr="1", wv="0", wr="0", ack="0")
    _check(write, "POST", 2, cyc="1", stb="1", we="1", adr="00001040",
           data="DEADBEEF", sel="1", wr="1", bv="0")
    _check(write, "PRE", 3, wv="1", wr="1", wd="12345678", ws="E", ack="0")
    _check(write, "POST", 3, cyc="1", stb="1", data="DEADBEEF", sel="1", wr="0")
    assert write_sinks == [(4, "00001040", "1", "DEADBEEF", "1")], write_sinks
    _check(write, "PRE", 4, ack="1", br="0", cyc="1")
    _check(write, "POST", 4, cyc="0", stb="0", bv="1", bp="0", seen="1")
    _check(write, "PRE", 5, bv="1", br="0")
    _check(write, "POST", 5, bv="0", br="0", bp="0", seen="1")

    _check(read, "POST", 1, arr="1", rv="0")
    _check(read, "PRE", 2, arv="1", arr="1", ack="0")
    _check(read, "POST", 2, cyc="1", stb="1", we="0", adr="00002080", rv="0")
    _check(read, "POST", 3, cyc="1", stb="1", ack="0")
    assert read_sinks == [(4, "00002080", "0", "00000000", "0")], read_sinks
    _check(read, "PRE", 4, ack="1", rr="0", cyc="1")
    _check(read, "POST", 4, cyc="0", stb="0", rv="1", rd="89ABCDEF", rp="0", seen="1")
    _check(read, "PRE", 5, rv="1", rr="0", rd="89ABCDEF", rp="0")
    _check(read, "POST", 5, rv="0", rr="0", rd="89ABCDEF", rp="0", seen="1")
