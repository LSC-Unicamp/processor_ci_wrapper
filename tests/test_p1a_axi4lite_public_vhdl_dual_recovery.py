"""Profiled public VHDL AXI4-Lite Dual cooperative reset and recovery."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS
from test_p4a_axi4lite_public_vhdl_dual_optin import CORE_DUAL, DATA_PORTS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "ab7a3918e1876954aa03979e6115dcd8202ef98619b5543875babc29065f39c0",
    "core/make_wrapper.py": "dc13c8a08874b27a6cdfca28edeeb9dd3b9e041cf880f83d61e021390045b127",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "internal/axi4lite_to_wishbone.vhd": "e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
    "tests/test_p4a_axi4lite_public_vhdl_dual_optin.py": "c0b5d1ba3d4f3fd3c24119c652996778fe0507b7e3546d01c5d92f48d34ad1ac",
}
PROFILE = "lite32-serial-okay-cancel-v1"
MARKER = "P1A_AXI4LITE_VHDL_DUAL_RECOVERY_PASS"


def core_text() -> str:
    header = CORE_DUAL.split("architecture rtl of fixture_core is", 1)[0]
    return header + r'''
architecture rtl of fixture_core is
  signal epoch, armed : std_logic := '0';
  signal delay_count, core_hold, data_hold : natural := 0;
  signal old_aw, old_w, old_data_ar : natural := 0;
  signal fresh_core_ar, fresh_data_aw, fresh_data_w : natural := 0;
  signal fresh_core_r, fresh_data_b : natural := 0;
  signal reported : boolean := false;
begin
  AWADDR <= x"00001040"; AWPROT <= "000";
  AWVALID <= '1' when epoch = '0' and old_aw = 0 else '0';
  WDATA <= x"12345678"; WSTRB <= "1110";
  WVALID <= '1' when epoch = '0' and old_w = 0 else '0';
  BREADY <= '0';
  ARADDR <= x"00002040"; ARPROT <= "000";
  ARVALID <= '1' when epoch = '1' and delay_count >= 4 and fresh_core_ar = 0 else '0';
  RREADY <= '1' when core_hold >= 3 else '0';
  DATA_AWADDR <= x"00004000"; DATA_AWPROT <= "000";
  DATA_AWVALID <= '1' when epoch = '1' and delay_count >= 4 and fresh_data_aw = 0 else '0';
  DATA_WDATA <= x"A1B2C3D4"; DATA_WSTRB <= "1101";
  DATA_WVALID <= '1' when epoch = '1' and delay_count >= 4 and fresh_data_w = 0 else '0';
  DATA_BREADY <= '1' when data_hold >= 3 else '0';
  DATA_ARADDR <= x"00003000"; DATA_ARPROT <= "000";
  DATA_ARVALID <= '1' when epoch = '0' and old_data_ar = 0 else '0';
  DATA_RREADY <= '0';

  monitor : process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      if armed = '1' and epoch = '0' then
        assert old_aw = 1 and old_w = 1 and old_data_ar = 1
          report "old AXI acceptances missing before reset" severity failure;
        epoch <= '1';
      end if;
      delay_count <= 0;
      core_hold <= 0;
      data_hold <= 0;
    elsif rising_edge(clk_i) then
      armed <= '1';
      if epoch = '0' then
        if AWVALID = '1' and AWREADY = '1' then old_aw <= old_aw + 1; end if;
        if WVALID = '1' and WREADY = '1' then old_w <= old_w + 1; end if;
        if DATA_ARVALID = '1' and DATA_ARREADY = '1' then
          old_data_ar <= old_data_ar + 1;
        end if;
        assert BVALID = '0' and DATA_RVALID = '0'
          report "old transaction completed before reset" severity failure;
      else
        if delay_count < 4 then
          delay_count <= delay_count + 1;
          assert BVALID = '0' and RVALID = '0' and
                 DATA_BVALID = '0' and DATA_RVALID = '0'
            report "stale response in reset gap" severity failure;
        end if;
        if ARVALID = '1' and ARREADY = '1' then
          fresh_core_ar <= fresh_core_ar + 1;
        end if;
        if DATA_AWVALID = '1' and DATA_AWREADY = '1' then
          fresh_data_aw <= fresh_data_aw + 1;
        end if;
        if DATA_WVALID = '1' and DATA_WREADY = '1' then
          fresh_data_w <= fresh_data_w + 1;
        end if;
        if RVALID = '1' then
          assert fresh_core_ar = 1 and RRESP = "00" and RDATA = x"CAFEBABE"
            report "fresh core R mismatch" severity failure;
          if RREADY = '0' then core_hold <= core_hold + 1; end if;
          if RREADY = '1' then fresh_core_r <= fresh_core_r + 1; end if;
        end if;
        if DATA_BVALID = '1' then
          assert fresh_data_aw = 1 and fresh_data_w = 1 and DATA_BRESP = "00"
            report "fresh data B mismatch" severity failure;
          if DATA_BREADY = '0' then data_hold <= data_hold + 1; end if;
          if DATA_BREADY = '1' then fresh_data_b <= fresh_data_b + 1; end if;
        end if;
        if fresh_core_r = 1 and fresh_data_b = 1 and not reported then
          assert old_aw = 1 and old_w = 1 and old_data_ar = 1 and
                 fresh_core_ar = 1 and fresh_data_aw = 1 and fresh_data_w = 1 and
                 core_hold >= 3 and data_hold >= 3
            report "AXI accepted/completed or held count mismatch" severity failure;
          report "PROCESSOR_DUAL_RECOVERY_PASS old_aw=1 old_w=1 old_data_ar=1 fresh_core_ar=1 fresh_data_aw=1 fresh_data_w=1 fresh_core_r=1 fresh_data_b=1"
            severity note;
          reported <= true;
        end if;
        assert fresh_core_r <= 1 and fresh_data_b <= 1
          report "duplicate fresh response" severity failure;
      end if;
    end if;
  end process;
end architecture;
'''


BENCH = r'''library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we, core_ack : std_logic := '0';
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack : std_logic := '0';
  signal data_mem_sel : std_logic_vector(3 downto 0);
  signal data_mem_addr, data_mem_data_out : std_logic_vector(31 downto 0);
  signal old_core, old_data, new_core, new_data : natural := 0;
  signal new_core_ack, new_data_ack : natural := 0;
begin
  clk <= not clk after 5 ns;
  dut : entity work.processorci_top port map (
    sys_clk => clk, rst_n => rst_n,
    core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
    core_sel => core_sel, core_addr => core_addr,
    core_data_out => core_data_out, core_data_in => x"CAFEBABE",
    core_ack => core_ack,
    data_mem_cyc => data_mem_cyc, data_mem_stb => data_mem_stb,
    data_mem_we => data_mem_we, data_mem_sel => data_mem_sel,
    data_mem_addr => data_mem_addr, data_mem_data_out => data_mem_data_out,
    data_mem_data_in => x"13579BDF", data_mem_ack => data_mem_ack
  );
  sink : process
    variable core_prior, data_prior : std_logic_vector(68 downto 0);
    variable core_count, data_count : natural := 0;
  begin
    wait until falling_edge(clk);
    core_ack <= '0'; data_mem_ack <= '0';
    if rst_n = '0' then
      core_count := 0; data_count := 0;
    else
      if core_cyc = '1' and core_stb = '1' then
        if core_addr = x"00001040" then
          assert core_we = '1' and core_sel = x"E" and core_data_out = x"12345678"
            report "old core write fields" severity failure;
          old_core <= old_core + 1;
        elsif core_addr = x"00002040" then
          assert core_we = '0' and core_sel = x"F"
            report "fresh core read fields" severity failure;
          if core_count = 0 then
            core_prior := core_addr & core_we & core_data_out & core_sel;
          else
            assert core_addr & core_we & core_data_out & core_sel = core_prior
              report "fresh core fields changed" severity failure;
          end if;
          core_count := core_count + 1; new_core <= new_core + 1;
          assert core_count <= 3 report "extra core request sample" severity failure;
          if core_count = 3 then core_ack <= '1'; end if;
        else
          assert false report "unsolicited core request" severity failure;
        end if;
      end if;
      if data_mem_cyc = '1' and data_mem_stb = '1' then
        if data_mem_addr = x"00003000" then
          assert data_mem_we = '0' and data_mem_sel = x"F"
            report "old data read fields" severity failure;
          old_data <= old_data + 1;
        elsif data_mem_addr = x"00004000" then
          assert data_mem_we = '1' and data_mem_sel = x"D" and
                 data_mem_data_out = x"A1B2C3D4"
            report "fresh data write fields" severity failure;
          if data_count = 0 then
            data_prior := data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel;
          else
            assert data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel = data_prior
              report "fresh data fields changed" severity failure;
          end if;
          data_count := data_count + 1; new_data <= new_data + 1;
          assert data_count <= 3 report "extra data request sample" severity failure;
          if data_count = 3 then data_mem_ack <= '1'; end if;
        else
          assert false report "unsolicited data request" severity failure;
        end if;
      end if;
    end if;
  end process;
  ack_guard : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' then
      if core_ack = '1' then
        assert core_cyc = '1' and core_stb = '1' and core_addr = x"00002040"
          report "stale core ACK" severity failure;
        new_core_ack <= new_core_ack + 1;
      end if;
      if data_mem_ack = '1' then
        assert data_mem_cyc = '1' and data_mem_stb = '1' and
               data_mem_addr = x"00004000"
          report "stale data ACK" severity failure;
        new_data_ack <= new_data_ack + 1;
      end if;
    end if;
  end process;
  stimulus : process
  begin
    wait for 12 ns; rst_n <= '1';
    wait until old_core >= 3 and old_data >= 3;
    wait for 1 ns;
    assert old_core <= 5 and old_data <= 5 and
           core_ack = '0' and data_mem_ack = '0'
      report "old request window exceeded or ACKed before reset" severity failure;
    rst_n <= '0';
    wait for 1 ns;
    assert core_cyc = '0' and core_stb = '0' and
           data_mem_cyc = '0' and data_mem_stb = '0'
      report "old requests survived reset" severity failure;
    wait for 20 ns; rst_n <= '1';
    for i in 1 to 2 loop
      wait until falling_edge(clk); wait for 1 ns;
      assert core_cyc = '0' and core_stb = '0' and core_ack = '0' and
             data_mem_cyc = '0' and data_mem_stb = '0' and data_mem_ack = '0'
        report "stale request or ACK in recovery gap" severity failure;
    end loop;
    wait until new_core_ack = 1 and new_data_ack = 1 for 180 ns;
    assert new_core_ack = 1 and new_data_ack = 1
      report "fresh ACKs missing" severity failure;
    wait for 70 ns;
    assert old_core >= 3 and old_core <= 5 and
           old_data >= 3 and old_data <= 5 and
           new_core = 3 and new_data = 3 and
           new_core_ack = 1 and new_data_ack = 1 and
           core_cyc = '0' and data_mem_cyc = '0'
      report "WB counts or terminal state mismatch" severity failure;
    report "P1A_AXI4LITE_VHDL_DUAL_RECOVERY_PASS old_core=" &
           integer'image(old_core) & " old_data=" & integer'image(old_data) &
           " old_ack=0 fresh_core=3 fresh_data=3 fresh_core_ack=1 fresh_data_ack=1"
      severity note;
    finish;
  end process;
  watchdog : process
  begin
    wait for 400 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
'''


def render(work: Path) -> tuple[Path, Path, Path]:
    source, config, output = (work / name for name in ("source", "config", "output"))
    source.mkdir(parents=True); config.mkdir()
    core = source / "fixture_core.vhd"; text = core_text(); core.write_text(text)
    cfg = config / "fixture.json"
    cfg.write_text(json.dumps({
        "files": [core.name], "top_module": "fixture_core",
        "interface": {"bus_type": "AXI-Lite", "memory_interface": "Dual",
                      "decoupled_write_opt_in": True,
                      "axi4lite_capability_profile": PROFILE},
        "connections": {name: name for name in PORTS + DATA_PORTS},
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(text, [], [], [str(core)])), \
         mock.patch.object(main, "simulate_to_check") as validator:
        main.build_wrapper(str(config), "fixture", 10, "unused", str(source),
                           str(output), False, False)
    validator.assert_called_once()
    return core, cfg, output / "fixture.vhd"


def test_profiled_public_vhdl_dual_recovery(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    available = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    core, cfg, wrapper = render(tmp_path / "selected")
    assert wrapper.read_text().count("DECOUPLED_WRITE_OPT_IN => true") == 2
    assert json.loads(cfg.read_text())["interface"]["axi4lite_capability_profile"] == PROFILE
    bench = tmp_path / "tb.vhd"; bench.write_text(BENCH)
    ghdl = shutil.which("ghdl"); assert ghdl
    calls = [
        [ghdl, "-a", "--std=08", f"--workdir={tmp_path}",
         str(ROOT / "internal/axi4lite_to_wishbone.vhd"), str(core), str(wrapper), str(bench)],
        [ghdl, "-e", "--std=08", f"--workdir={tmp_path}", "tb"],
        [ghdl, "-r", "--std=08", f"--workdir={tmp_path}", "tb",
         "--assert-level=error", "--stop-time=400ns"],
    ]
    receipt = {"source_pins": PINS,
               "config_sha256": hashlib.sha256(cfg.read_bytes()).hexdigest(),
               "core_sha256": hashlib.sha256(core.read_bytes()).hexdigest(),
               "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
               "bench_sha256": hashlib.sha256(bench.read_bytes()).hexdigest(),
               "calls": []}
    for index, argv in enumerate(calls):
        metric = tmp_path / f"time_{index}.txt"
        run = subprocess.run(
            ["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M", "-o", str(metric), *argv],
            cwd=tmp_path, capture_output=True, text=True, timeout=30,
        )
        receipt["calls"].append({
            "argv": argv, "returncode": run.returncode,
            "time": metric.read_text().strip(),
            "stdout": run.stdout[-6000:], "stderr": run.stderr[-4000:],
            "scratch_bytes": sum(p.stat().st_size for p in tmp_path.rglob("*") if p.is_file()),
        })
        (tmp_path / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        assert run.returncode == 0, receipt
    assert run.stdout.count(MARKER) == 1
    assert run.stdout.count("PROCESSOR_DUAL_RECOVERY_PASS") == 1
    if os.environ.get("P1A_AXI4LITE_VHDL_DUAL_RECOVERY_RECEIPT"):
        Path(os.environ["P1A_AXI4LITE_VHDL_DUAL_RECOVERY_RECEIPT"]).write_text(
            json.dumps(receipt, indent=2) + "\n"
        )
