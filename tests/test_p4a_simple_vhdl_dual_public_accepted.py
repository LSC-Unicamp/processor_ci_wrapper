"""Pinned selected generated VHDL simple AXI4 Dual role fixture."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

import main
from test_p4a_simple_vhdl_public_accepted import _core as single_core
from test_p4a_simple_vhdl_public_accepted import _bench as single_bench
from test_p4a_simple_vhdl_public_accepted import CHANNELS, FEEDBACK


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4_to_wishbone.vhd"
PINS = {
    "main.py": "0990e206372ad2f83530ccbe75ff3b3bd6519ad6a46e82e3e217f9e534b4c56b",
    "core/make_wrapper.py": "0548842290cf3d816d93c11118f42b7f8ecc4aa71779cde0a7e5e46cea52e99e",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "internal/axi4_to_wishbone.vhd": "138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
    "tests/test_p4a_simple_vhdl_public_accepted.py": "802e82f979f7aab8e146a9d370de9c3fdfd863b2b80edb403ad598cdd19cab51",
}

DATA_PORTS = """
    DATA_AXI_AWID : out std_logic_vector(3 downto 0);
    DATA_AXI_AWADDR : out std_logic_vector(31 downto 0);
    DATA_AXI_AWVALID : out std_logic; DATA_AXI_AWREADY : in std_logic;
    DATA_AXI_WDATA : out std_logic_vector(31 downto 0);
    DATA_AXI_WSTRB : out std_logic_vector(3 downto 0);
    DATA_AXI_WVALID : out std_logic; DATA_AXI_WREADY : in std_logic;
    DATA_AXI_BID : in std_logic_vector(3 downto 0);
    DATA_AXI_BRESP : in std_logic_vector(1 downto 0);
    DATA_AXI_BVALID : in std_logic; DATA_AXI_BREADY : out std_logic;
    DATA_AXI_ARID : out std_logic_vector(3 downto 0);
    DATA_AXI_ARADDR : out std_logic_vector(31 downto 0);
    DATA_AXI_ARVALID : out std_logic; DATA_AXI_ARREADY : in std_logic;
    DATA_AXI_RID : in std_logic_vector(3 downto 0);
    DATA_AXI_RDATA : in std_logic_vector(31 downto 0);
    DATA_AXI_RRESP : in std_logic_vector(1 downto 0);
    DATA_AXI_RVALID : in std_logic; DATA_AXI_RREADY : out std_logic
"""
DATA_STATE = """
  type data_state_t is (send_ar, wait_r, hold_r, take_r, send_aw,
                        delay_w, send_w, wait_b, hold_b, take_b, done);
  signal data_state : data_state_t := send_ar;
  signal data_delay : natural := 0;
  signal data_aw_count, data_w_count, data_b_count : natural := 0;
  signal data_ar_count, data_r_count : natural := 0;
  signal data_reported : boolean := false;
"""
DATA_BEHAVIOR = """
  DATA_AXI_AWID <= "1010"; DATA_AXI_AWADDR <= x"00003040";
  DATA_AXI_AWVALID <= '1' when data_state = send_aw else '0';
  DATA_AXI_WDATA <= x"A5B6C7D8"; DATA_AXI_WSTRB <= "0101";
  DATA_AXI_WVALID <= '1' when data_state = send_w else '0';
  DATA_AXI_BREADY <= '1' when data_state = take_b else '0';
  DATA_AXI_ARID <= "1001"; DATA_AXI_ARADDR <= x"00003000";
  DATA_AXI_ARVALID <= '1' when data_state = send_ar else '0';
  DATA_AXI_RREADY <= '1' when data_state = take_r else '0';

  data_machine : process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      data_state <= send_ar; data_delay <= 0;
      data_aw_count <= 0; data_w_count <= 0; data_b_count <= 0;
      data_ar_count <= 0; data_r_count <= 0; data_reported <= false;
    elsif rising_edge(clk_i) then
      if DATA_AXI_AWVALID = '1' and DATA_AXI_AWREADY = '1' then
        assert data_aw_count = 0 report "duplicate DATA AW" severity failure;
        data_aw_count <= data_aw_count + 1;
      end if;
      if DATA_AXI_WVALID = '1' and DATA_AXI_WREADY = '1' then
        assert data_w_count = 0 report "duplicate DATA W" severity failure;
        data_w_count <= data_w_count + 1;
      end if;
      if DATA_AXI_BVALID = '1' and DATA_AXI_BREADY = '1' then
        assert data_b_count = 0 report "duplicate DATA B" severity failure;
        data_b_count <= data_b_count + 1;
      end if;
      if DATA_AXI_ARVALID = '1' and DATA_AXI_ARREADY = '1' then
        assert data_ar_count = 0 report "duplicate DATA AR" severity failure;
        data_ar_count <= data_ar_count + 1;
      end if;
      if DATA_AXI_RVALID = '1' and DATA_AXI_RREADY = '1' then
        assert data_r_count = 0 report "duplicate DATA R" severity failure;
        data_r_count <= data_r_count + 1;
      end if;
      case data_state is
        when send_ar =>
          if DATA_AXI_ARREADY = '1' then data_state <= wait_r; end if;
        when wait_r =>
          if DATA_AXI_RVALID = '1' then
            assert DATA_AXI_RID = "1001" and DATA_AXI_RDATA = x"CAFEBABE" and
                   DATA_AXI_RRESP = "00" report "DATA R mismatch" severity failure;
            data_delay <= 0; data_state <= hold_r;
          end if;
        when hold_r =>
          assert DATA_AXI_RVALID = '1' and DATA_AXI_RDATA = x"CAFEBABE"
            report "DATA R not held" severity failure;
          if data_delay = 2 then data_state <= take_r;
          else data_delay <= data_delay + 1; end if;
        when take_r =>
          assert DATA_AXI_RVALID = '1' report "DATA R vanished" severity failure;
          data_state <= send_aw;
        when send_aw =>
          if DATA_AXI_AWREADY = '1' then data_delay <= 0; data_state <= delay_w; end if;
        when delay_w =>
          if data_delay = 2 then data_state <= send_w;
          else data_delay <= data_delay + 1; end if;
        when send_w =>
          if DATA_AXI_WREADY = '1' then data_state <= wait_b; end if;
        when wait_b =>
          if DATA_AXI_BVALID = '1' then
            assert DATA_AXI_BID = "1010" and DATA_AXI_BRESP = "00"
              report "DATA B mismatch" severity failure;
            data_delay <= 0; data_state <= hold_b;
          end if;
        when hold_b =>
          assert DATA_AXI_BVALID = '1' and DATA_AXI_BRESP = "00"
            report "DATA B not held" severity failure;
          if data_delay = 2 then data_state <= take_b;
          else data_delay <= data_delay + 1; end if;
        when take_b =>
          assert DATA_AXI_BVALID = '1' report "DATA B vanished" severity failure;
          data_state <= done;
        when done =>
          assert data_ar_count = 1 and data_r_count = 1 and
                 data_aw_count = 1 and data_w_count = 1 and data_b_count = 1
            report "DATA AXI count mismatch" severity failure;
          if not data_reported then
            report "PROCESSOR_DATA_DONE aw=1 w=1 b=1 ar=1 r=1" severity note;
            data_reported <= true;
          end if;
      end case;
    end if;
  end process;
"""


def _core() -> str:
    source = single_core()
    marker = "AXI_RREADY : out std_logic\n  );"
    assert source.count(marker) == 1
    source = source.replace(marker, "AXI_RREADY : out std_logic;\n" + DATA_PORTS + "  );", 1)
    assert source.count("begin\n  AXI_AWADDR") == 1
    source = source.replace("begin\n  AXI_AWADDR", DATA_STATE + "begin\n  AXI_AWADDR", 1)
    source = source.replace("end architecture;", DATA_BEHAVIOR + "end architecture;", 1)
    return source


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
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0; seen := 0; data_mem_ack <= '0';
    elsif data_mem_cyc = '1' and data_mem_stb = '1' then
      if samples = 0 then
        assert seen < 2 report "duplicate DATA request" severity failure;
        if seen = 0 then
          assert data_mem_we = '0' and data_mem_addr = x"00003000"
            report "DATA read fields mismatch" severity failure;
        else
          assert data_mem_we = '1' and data_mem_addr = x"00003040" and
                 data_mem_data_out = x"A5B6C7D8" and data_mem_sel = "0101"
            report "DATA write fields mismatch" severity failure;
        end if;
        held := data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel;
        seen := seen + 1; data_requests <= seen;
      else
        assert (data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel) = held
          report "DATA request changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 3 report "DATA request persisted after ACK" severity failure;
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


def _bench() -> str:
    source = single_bench()
    source = source.replace("  signal requests, acks : natural := 0;",
                            "  signal requests, acks : natural := 0;" + DATA_BENCH_SIGNALS, 1)
    source = source.replace("core_ack => core_ack",
                            "core_ack => core_ack,\n"
                            "      data_mem_cyc => data_mem_cyc, data_mem_stb => data_mem_stb,\n"
                            "      data_mem_we => data_mem_we, data_mem_sel => data_mem_sel,\n"
                            "      data_mem_addr => data_mem_addr,\n"
                            "      data_mem_data_out => data_mem_data_out,\n"
                            "      data_mem_data_in => data_mem_data_in, data_mem_ack => data_mem_ack", 1)
    source = source.replace("  check : process", DATA_BENCH_SINK + "\n  check : process", 1)
    source = source.replace("wait for 280 ns;", "wait for 390 ns;", 1)
    source = source.replace("assert requests = 2 and acks = 2",
                            "assert requests = 2 and acks = 2 and\n"
                            "           data_requests = 2 and data_acks = 2", 1)
    source = source.replace("PUBLIC_VHDL_SIMPLE_AXI_ACCEPTED_PASS requests=2 acks=2",
                            "PUBLIC_VHDL_DUAL_AXI_ACCEPTED_PASS core=2/2 data=2/2", 1)
    return source


def _render(root: Path, selection: object, *, core_text: str | None = None,
            mapping: dict | None = None, include_adapter: bool = True) -> tuple[Path, Path]:
    source, config, output = (root / name for name in ("source", "config", "output"))
    source.mkdir(parents=True)
    config.mkdir()
    body = _core() if core_text is None else core_text
    core = source / "fixture_core.vhd"
    core.write_text(body)
    interface = {"bus_type": "AXI", "memory_interface": "Dual"}
    if selection is not None:
        interface["accepted_handshake_opt_in"] = selection
        if selection is True:
            interface["axi4_capability_profile"] = "simple32-id4-onebeat-okay-v1"
    (config / "fixture.json").write_text(json.dumps({
        "files": [core.name] + ([str(ADAPTER)] if include_adapter else []),
        "top_module": "fixture_core", "interface": interface,
        "connections": (mapping if mapping is not None else {
            prefix + "AXI_" + name: prefix + "AXI_" + name
            for prefix in ("", "DATA_") for name in CHANNELS}),
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(
            body, [], [], [str(core), str(ADAPTER)])), \
         mock.patch.object(main, "simulate_to_check") as validator:
        main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                           str(output), False, False)
    validator.assert_called_once()
    return output / "fixture.vhd", core


def _pin_sources() -> None:
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
