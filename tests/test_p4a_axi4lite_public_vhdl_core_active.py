"""One active public generated VHDL AXI4-Lite core-only true opt-in transaction."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "87439c628292820f56d6919163c67f95abbd2fbcfe493ea28e319787d74f8892",
    "core/make_wrapper.py": "522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "internal/axi4lite_to_wishbone.vhd": "e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
}

CORE = r"""library ieee;
use ieee.std_logic_1164.all;

entity fixture_core is
  port (
    clk_i : in std_logic; rst_ni : in std_logic;
    AWADDR : out std_logic_vector(31 downto 0);
    AWPROT : out std_logic_vector(2 downto 0);
    AWVALID : out std_logic; awready : in std_logic;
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
  type state_t is (send_aw, delay_w, send_w, wait_b, hold_b, take_b,
                   send_ar, wait_r, hold_r, take_r, done);
  signal state : state_t := send_aw;
  signal delay_count : natural := 0;
  signal aw_count, w_count, b_count, ar_count, r_count : natural := 0;
  signal done_reported : boolean := false;
begin
  AWADDR <= x"00001040"; AWPROT <= "000";
  WDATA <= x"12345678"; WSTRB <= x"E";
  ARADDR <= x"00002080"; ARPROT <= "000";
  AWVALID <= '1' when state = send_aw else '0';
  WVALID <= '1' when state = send_w else '0';
  BREADY <= '1' when state = take_b else '0';
  ARVALID <= '1' when state = send_ar else '0';
  RREADY <= '1' when state = take_r else '0';

  process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      state <= send_aw;
      delay_count <= 0;
      aw_count <= 0; w_count <= 0; b_count <= 0;
      ar_count <= 0; r_count <= 0;
      done_reported <= false;
    elsif rising_edge(clk_i) then
      if AWVALID = '1' and AWREADY = '1' then
        assert aw_count = 0 report "duplicate AW handshake" severity failure;
        aw_count <= aw_count + 1;
      end if;
      if WVALID = '1' and WREADY = '1' then
        assert w_count = 0 report "duplicate W handshake" severity failure;
        w_count <= w_count + 1;
      end if;
      if BVALID = '1' and BREADY = '1' then
        assert b_count = 0 report "duplicate B handshake" severity failure;
        b_count <= b_count + 1;
      end if;
      if ARVALID = '1' and ARREADY = '1' then
        assert ar_count = 0 report "duplicate AR handshake" severity failure;
        ar_count <= ar_count + 1;
      end if;
      if RVALID = '1' and RREADY = '1' then
        assert r_count = 0 report "duplicate R handshake" severity failure;
        r_count <= r_count + 1;
      end if;
      case state is
        when send_aw =>
          if AWREADY = '1' then state <= delay_w; end if;
        when delay_w =>
          if delay_count = 3 then state <= send_w;
          else delay_count <= delay_count + 1; end if;
        when send_w =>
          if WREADY = '1' then state <= wait_b; end if;
        when wait_b =>
          if BVALID = '1' then
            assert BRESP = "00" report "B response error" severity failure;
            delay_count <= 0; state <= hold_b;
          end if;
        when hold_b =>
          assert BVALID = '1' and BRESP = "00"
            report "B response not held" severity failure;
          if delay_count = 2 then state <= take_b;
          else delay_count <= delay_count + 1; end if;
        when take_b =>
          assert BVALID = '1' report "B response vanished" severity failure;
          state <= send_ar;
        when send_ar =>
          if ARREADY = '1' then state <= wait_r; end if;
        when wait_r =>
          if RVALID = '1' then
            assert RDATA = x"89ABCDEF" and RRESP = "00"
              report "R response mismatch" severity failure;
            delay_count <= 0; state <= hold_r;
          end if;
        when hold_r =>
          assert RVALID = '1' and RDATA = x"89ABCDEF" and RRESP = "00"
            report "R response not held" severity failure;
          if delay_count = 2 then state <= take_r;
          else delay_count <= delay_count + 1; end if;
        when take_r =>
          assert RVALID = '1' report "R response vanished" severity failure;
          state <= done;
        when done =>
          assert aw_count = 1 and w_count = 1 and b_count = 1 and
                 ar_count = 1 and r_count = 1
            report "AXI handshake count mismatch" severity failure;
          if not done_reported then
            report "PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1" severity note;
            done_reported <= true;
          end if;
      end case;
    end if;
  end process;
end architecture;
"""

BENCH = r"""library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_data_in : std_logic_vector(31 downto 0) := (others => '0');
  signal core_ack : std_logic := '0';
  signal requests, acks : natural := 0;
begin
  clk <= not clk after 5 ns;
  rst_n <= '1' after 12 ns;
  dut : entity work.processorci_top
    port map (
      sys_clk => clk, rst_n => rst_n,
      core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
      core_sel => core_sel, core_addr => core_addr,
      core_data_out => core_data_out, core_data_in => core_data_in,
      core_ack => core_ack
    );

  sink : process
    variable samples : natural := 0;
    variable prior : std_logic_vector(68 downto 0);
    variable seen : natural := 0;
  begin
    wait until falling_edge(clk);
    if rst_n = '0' then
      samples := 0; seen := 0; core_ack <= '0';
    elsif core_cyc = '1' and core_stb = '1' then
      if samples = 0 then
        assert seen < 2 report "duplicate WB request" severity failure;
        if seen = 0 then
          assert core_we = '1' and core_addr = x"00001040" and
                 core_data_out = x"12345678" and core_sel = x"E"
            report "WB write fields mismatch" severity failure;
        else
          assert core_we = '0' and core_addr = x"00002080" and core_sel = x"F"
            report "WB read fields mismatch" severity failure;
        end if;
        prior := core_addr & core_we & core_data_out & core_sel;
        seen := seen + 1; requests <= seen;
      else
        assert (core_addr & core_we & core_data_out & core_sel) = prior
          report "WB request changed before ACK" severity failure;
      end if;
      samples := samples + 1;
      assert samples <= 2 report "WB request persisted after ACK" severity failure;
      if samples = 2 then
        core_data_in <= x"89ABCDEF"; core_ack <= '1';
      end if;
    else
      samples := 0; core_ack <= '0';
    end if;
  end process;

  ack_counter : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' and core_ack = '1' then
      assert core_cyc = '1' and core_stb = '1'
        report "ACK without request" severity failure;
      acks <= acks + 1;
    end if;
  end process;

  check : process
  begin
    wait for 280 ns;
    assert requests = 2 and acks = 2
      report "WB request/ACK count mismatch" severity failure;
    assert core_cyc = '0' and core_stb = '0'
      report "WB request remained active" severity failure;
    report "GENERATED_VHDL_ACTIVE_PASS requests=2 acks=2"
      severity note;
    finish;
  end process;
end architecture;
"""


def _render(work: Path) -> tuple[Path, Path]:
    source, config, output = (work / name for name in ("source", "config", "output"))
    source.mkdir()
    config.mkdir()
    core = source / "fixture_core.vhd"
    core.write_text(CORE)
    (config / "fixture.json").write_text(json.dumps({
        "files": [core.name], "top_module": "fixture_core",
        "interface": {"bus_type": "AXI-Lite", "memory_interface": "Single",
                      "decoupled_write_opt_in": True},
        "connections": {name: name for name in PORTS},
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(CORE, [], [], [str(core)])), \
         mock.patch.object(main, "simulate_to_check") as validation:
        main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                           str(output), False, False)
    validation.assert_called_once()
    return output / "fixture.vhd", core


def test_public_vhdl_active_generated_wrapper_once():
    memory = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert memory and int(memory.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative

    with tempfile.TemporaryDirectory(prefix="p4a-public-vhdl-active-", dir="/tmp") as scratch:
        work = Path(scratch)
        wrapper, core = _render(work)
        text = wrapper.read_text()
        assert text.count("DECOUPLED_WRITE_OPT_IN => true") == 1
        for signal in ("AWREADY", "WREADY", "BRESP", "BVALID", "ARREADY",
                       "RDATA", "RRESP", "RVALID"):
            port_name = "awready" if signal == "AWREADY" else signal
            assert re.search(rf"\b{port_name}\s*=>\s*{signal}\b", text)
        bench = work / "tb.vhd"
        bench.write_text(BENCH)
        rss = work / "rss-kib.txt"
        argv = ["/usr/bin/time", "-f", "%M", "-o", str(rss), ghdl,
                "-a", "--std=08", str(ROOT / "internal/axi4lite_to_wishbone.vhd"),
                str(core), str(wrapper), str(bench)]
        start = time.monotonic()
        analysis = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=90)
        metrics = lambda: (f"peak_rss_kib={rss.read_text().strip() if rss.exists() else 'unknown'} "
                           f"scratch_bytes={sum(p.stat().st_size for p in work.rglob('*') if p.is_file())}")
        assert analysis.returncode == 0, f"analysis {metrics()}\n{analysis.stdout}{analysis.stderr}"
        elaboration = subprocess.run([ghdl, "-e", "--std=08", "tb"], cwd=work,
                                     capture_output=True, text=True,
                                     timeout=max(1, 90 - (time.monotonic() - start)))
        assert elaboration.returncode == 0, f"elaboration {metrics()}\n{elaboration.stdout}{elaboration.stderr}"
        run = subprocess.run([ghdl, "-r", "--std=08", "tb", "--assert-level=error",
                              "--stop-time=290ns"], cwd=work, capture_output=True,
                             text=True, timeout=5)
        assert run.returncode == 0, f"run {metrics()}\n{run.stdout}{run.stderr}"
        assert "GENERATED_VHDL_ACTIVE_PASS" in run.stdout, run.stdout
        assert run.stdout.count("PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1") == 1, run.stdout
        print(f"public VHDL active generated-wrapper pass {metrics()}; argv={argv!r}")
