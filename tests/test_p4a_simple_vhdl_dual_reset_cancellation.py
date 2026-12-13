"""Bounded public VHDL Dual simple AXI4 reset with cooperative sink cancellation."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
import test_p4a_simple_vhdl_dual_public_accepted as prior


ROOT = Path(__file__).resolve().parents[1]
PROFILE = "simple32-id4-onebeat-okay-v1"
PINS = dict(prior.PINS)
PINS["tests/test_p4a_simple_vhdl_dual_public_accepted.py"] = (
    "2f5a7d813c4b1118db37d2121bd005217d78ca14e34dc8239cea79d5b735d190"
)


CORE_ARCH = r"""
architecture rtl of fixture_core is
  type core_state_t is (old_send, old_pending, fresh_delay, fresh_ar,
                        fresh_wait_r, fresh_hold_r, fresh_take_r, core_done);
  type data_state_t is (old_ar, old_wait_r, old_hold_r, fresh_aw,
                        fresh_wait_b, fresh_hold_b, fresh_take_b, data_done);
  signal core_state : core_state_t := old_send;
  signal data_state : data_state_t := old_ar;
  signal armed : std_logic := '0';
  signal epoch : std_logic := '0';
  signal old_aw_seen, old_w_seen, fresh_data_aw_seen, fresh_data_w_seen : boolean := false;
  signal fresh_delay_count, core_hold_count, data_hold_count : natural := 0;
  signal old_aw_count, old_w_count, old_ar_count, old_r_hold_count : natural := 0;
  signal fresh_ar_count, fresh_aw_count, fresh_w_count : natural := 0;
  signal fresh_r_count, fresh_b_count : natural := 0;
  signal core_reported, data_reported : boolean := false;
begin
  AXI_AWID <= "0001"; AXI_AWADDR <= x"00001000";
  AXI_AWVALID <= '1' when epoch = '0' and core_state = old_send and not old_aw_seen else '0';
  AXI_WDATA <= x"11223344"; AXI_WSTRB <= "1011";
  AXI_WVALID <= '1' when epoch = '0' and core_state = old_send and not old_w_seen else '0';
  AXI_BREADY <= '0';
  AXI_ARID <= "0011"; AXI_ARADDR <= x"00003000";
  AXI_ARVALID <= '1' when epoch = '1' and core_state = fresh_ar else '0';
  AXI_RREADY <= '1' when core_state = fresh_take_r else '0';

  DATA_AXI_AWID <= "0100"; DATA_AXI_AWADDR <= x"00004000";
  DATA_AXI_AWVALID <= '1' when epoch = '1' and core_state /= fresh_delay and
                              data_state = fresh_aw and
                              not fresh_data_aw_seen else '0';
  DATA_AXI_WDATA <= x"55667788"; DATA_AXI_WSTRB <= "1101";
  DATA_AXI_WVALID <= '1' when epoch = '1' and core_state /= fresh_delay and
                             data_state = fresh_aw and
                             not fresh_data_w_seen else '0';
  DATA_AXI_BREADY <= '1' when data_state = fresh_take_b else '0';
  DATA_AXI_ARID <= "0010"; DATA_AXI_ARADDR <= x"00002000";
  DATA_AXI_ARVALID <= '1' when epoch = '0' and data_state = old_ar else '0';
  DATA_AXI_RREADY <= '0';

  drive : process(clk_i, rst_ni)
  begin
    if rst_ni = '0' then
      if armed = '1' then
        if epoch = '0' then
          assert old_aw_count = 1 and old_w_count = 1 and old_ar_count = 1 and
                 old_r_hold_count >= 2 and AXI_BVALID = '0' and DATA_AXI_RVALID = '1'
            report "pre-reset AXI acceptance or held DATA response missing"
            severity failure;
          report "OLD_DATA_HELD" severity note;
        end if;
        epoch <= '1';
        core_state <= fresh_delay;
        data_state <= fresh_aw;
      else
        core_state <= old_send;
        data_state <= old_ar;
      end if;
      old_aw_seen <= false; old_w_seen <= false;
      fresh_data_aw_seen <= false; fresh_data_w_seen <= false;
      fresh_delay_count <= 0; core_hold_count <= 0; data_hold_count <= 0;
    elsif rising_edge(clk_i) then
      armed <= '1';
      if epoch = '0' then
        if core_state = old_send then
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
            core_state <= old_pending;
          end if;
        end if;
        if data_state = old_ar and DATA_AXI_ARVALID = '1' and
           DATA_AXI_ARREADY = '1' then
          assert old_ar_count = 0 report "duplicate old DATA AR" severity failure;
          old_ar_count <= old_ar_count + 1; data_state <= old_wait_r;
        elsif data_state = old_wait_r and DATA_AXI_RVALID = '1' then
          assert DATA_AXI_RID = "0010" and DATA_AXI_RRESP = "00" and
                 DATA_AXI_RDATA = x"D0D0D0D0"
            report "old DATA response mismatch" severity failure;
          data_state <= old_hold_r;
        elsif data_state = old_hold_r then
          assert DATA_AXI_RVALID = '1' and DATA_AXI_RID = "0010" and
                 DATA_AXI_RDATA = x"D0D0D0D0"
            report "old DATA response not held" severity failure;
          old_r_hold_count <= old_r_hold_count + 1;
        end if;
      else
        if core_state = fresh_delay then
          assert DATA_AXI_RVALID = '0' and AXI_BVALID = '0' and
                 DATA_AXI_BVALID = '0' and AXI_RVALID = '0'
            report "stale AXI response after reset" severity failure;
          if fresh_delay_count = 2 then
            report "RESET_RESPONSE_CLEARED" severity note;
          end if;
          if fresh_delay_count = 4 then core_state <= fresh_ar;
          else fresh_delay_count <= fresh_delay_count + 1; end if;
        elsif core_state = fresh_ar and AXI_ARVALID = '1' and AXI_ARREADY = '1' then
          assert fresh_ar_count = 0 report "duplicate fresh AR" severity failure;
          fresh_ar_count <= fresh_ar_count + 1; core_state <= fresh_wait_r;
        elsif core_state = fresh_wait_r and AXI_RVALID = '1' then
          assert AXI_RID = "0011" and AXI_RRESP = "00" and
                 AXI_RDATA = x"C0C0C0C0"
            report "fresh CORE R mismatch" severity failure;
          core_state <= fresh_hold_r;
        elsif core_state = fresh_hold_r then
          assert AXI_RVALID = '1' and AXI_RID = "0011" and
                 AXI_RDATA = x"C0C0C0C0"
            report "fresh CORE R not held" severity failure;
          if core_hold_count = 2 then core_state <= fresh_take_r;
          else core_hold_count <= core_hold_count + 1; end if;
        elsif core_state = fresh_take_r and AXI_RVALID = '1' and AXI_RREADY = '1' then
          assert fresh_r_count = 0 report "duplicate fresh CORE R" severity failure;
          fresh_r_count <= fresh_r_count + 1; core_state <= core_done;
        elsif core_state = core_done and not core_reported then
          assert fresh_ar_count = 1 and fresh_r_count = 1
            report "fresh CORE AXI count mismatch" severity failure;
          report "CORE_FRESH_DONE ar=1 r=1" severity note;
          core_reported <= true;
        end if;
        if data_state = fresh_aw then
          if DATA_AXI_AWVALID = '1' and DATA_AXI_AWREADY = '1' then
            assert fresh_aw_count = 0 report "duplicate fresh DATA AW" severity failure;
            fresh_data_aw_seen <= true; fresh_aw_count <= fresh_aw_count + 1;
          end if;
          if DATA_AXI_WVALID = '1' and DATA_AXI_WREADY = '1' then
            assert fresh_w_count = 0 report "duplicate fresh DATA W" severity failure;
            fresh_data_w_seen <= true; fresh_w_count <= fresh_w_count + 1;
          end if;
          if (fresh_data_aw_seen or (DATA_AXI_AWVALID = '1' and DATA_AXI_AWREADY = '1')) and
             (fresh_data_w_seen or (DATA_AXI_WVALID = '1' and DATA_AXI_WREADY = '1')) then
            data_state <= fresh_wait_b;
          end if;
        elsif data_state = fresh_wait_b and DATA_AXI_BVALID = '1' then
          assert DATA_AXI_BID = "0100" and DATA_AXI_BRESP = "00"
            report "fresh DATA B mismatch" severity failure;
          data_state <= fresh_hold_b;
        elsif data_state = fresh_hold_b then
          assert DATA_AXI_BVALID = '1' and DATA_AXI_BID = "0100" and
                 DATA_AXI_BRESP = "00"
            report "fresh DATA B not held" severity failure;
          if data_hold_count = 2 then data_state <= fresh_take_b;
          else data_hold_count <= data_hold_count + 1; end if;
        elsif data_state = fresh_take_b and DATA_AXI_BVALID = '1' and
              DATA_AXI_BREADY = '1' then
          assert fresh_b_count = 0 report "duplicate fresh DATA B" severity failure;
          fresh_b_count <= fresh_b_count + 1; data_state <= data_done;
        elsif data_state = data_done and not data_reported then
          assert fresh_aw_count = 1 and fresh_w_count = 1 and fresh_b_count = 1
            report "fresh DATA AXI count mismatch" severity failure;
          report "DATA_FRESH_DONE aw=1 w=1 b=1" severity note;
          data_reported <= true;
        end if;
      end if;
    end if;
  end process;
end architecture;
"""


def core_source() -> str:
    old = prior._core()
    marker = "architecture rtl of fixture_core is"
    assert old.count(marker) == 1
    return old.split(marker, 1)[0] + CORE_ARCH


BENCH = r"""library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we, core_ack : std_logic := '0';
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
  signal core_data_in : std_logic_vector(31 downto 0) := x"C0C0C0C0";
  signal data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack : std_logic := '0';
  signal data_mem_sel : std_logic_vector(3 downto 0);
  signal data_mem_addr, data_mem_data_out : std_logic_vector(31 downto 0);
  signal data_mem_data_in : std_logic_vector(31 downto 0) := x"D0D0D0D0";
  signal old_core_samples, old_data_samples, old_data_acks : natural := 0;
  signal fresh_core_samples, fresh_data_samples, fresh_core_acks, fresh_data_acks : natural := 0;
  signal pending_old_ack : natural := 0;
  signal unsolicited_writes : natural := 0;
begin
  clk <= not clk after 5 ns;
  dut : entity work.processorci_top port map (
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

  core_sink : process
    variable timer : natural := 0;
    variable old_samples, new_samples : natural := 0;
    variable prior_fields : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    core_ack <= '0';
    if rst_n = '0' then
      timer := 0; pending_old_ack <= 0;
    elsif core_cyc = '1' and core_stb = '1' then
      if core_addr = x"00001000" then
        assert core_we = '1' and core_sel = "1011" and
               core_data_out = x"11223344"
          report "old CORE request mismatch" severity failure;
        if old_samples = 0 then timer := 9; end if;
        old_samples := old_samples + 1; old_core_samples <= old_samples;
      elsif core_addr = x"00003000" then
        assert core_we = '0' report "fresh CORE read mismatch" severity failure;
        if new_samples = 0 then
          prior_fields := core_addr & core_we & core_data_out & core_sel;
        else
          assert (core_addr & core_we & core_data_out & core_sel) = prior_fields
            report "fresh CORE request changed" severity failure;
        end if;
        new_samples := new_samples + 1; fresh_core_samples <= new_samples;
        assert new_samples <= 3 report "CORE request persisted after ACK" severity failure;
        if new_samples = 3 then core_ack <= '1'; end if;
      else
        assert false report "unsolicited CORE request" severity failure;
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

  data_sink : process
    variable old_samples, new_samples : natural := 0;
    variable prior_fields : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    data_mem_ack <= '0';
    if rst_n = '0' then null;
    elsif data_mem_cyc = '1' and data_mem_stb = '1' then
      if data_mem_addr = x"00002000" then
        assert data_mem_we = '0' report "old DATA read mismatch" severity failure;
        old_samples := old_samples + 1; old_data_samples <= old_samples;
        assert old_samples <= 2 report "old DATA request persisted" severity failure;
        if old_samples = 2 then
          data_mem_ack <= '1'; old_data_acks <= old_data_acks + 1;
        end if;
      elsif data_mem_addr = x"00004000" then
        assert data_mem_we = '1' and data_mem_sel = "1101" and
               data_mem_data_out = x"55667788"
          report "fresh DATA write mismatch" severity failure;
        if new_samples = 0 then
          prior_fields := data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel;
        else
          assert (data_mem_addr & data_mem_we & data_mem_data_out & data_mem_sel) = prior_fields
            report "fresh DATA request changed" severity failure;
        end if;
        new_samples := new_samples + 1; fresh_data_samples <= new_samples;
        assert new_samples <= 4 report "DATA request persisted after ACK" severity failure;
        if new_samples = 4 then data_mem_ack <= '1'; end if;
      else
        if data_mem_we = '1' then unsolicited_writes <= unsolicited_writes + 1; end if;
        assert false report "unsolicited DATA request" severity failure;
      end if;
    end if;
  end process;

  ack_count : process(clk)
  begin
    if rising_edge(clk) and rst_n = '1' then
      if core_ack = '1' then
        assert core_cyc = '1' and core_stb = '1' and core_addr = x"00003000"
          report "stale or unqualified CORE ACK" severity failure;
        fresh_core_acks <= fresh_core_acks + 1;
      end if;
      if data_mem_ack = '1' then
        assert data_mem_cyc = '1' and data_mem_stb = '1'
          report "unqualified DATA ACK" severity failure;
        if data_mem_addr = x"00004000" then fresh_data_acks <= fresh_data_acks + 1; end if;
      end if;
    end if;
  end process;

  stimulus : process
  begin
    wait for 12 ns; rst_n <= '1';
    wait until old_core_samples = 6;
    wait for 1 ns;
    assert old_data_samples = 2 and old_data_acks = 1 and
           pending_old_ack = 3 and core_cyc = '1' and core_stb = '1'
      report "pending CORE ACK or DATA completion missing" severity failure;
    rst_n <= '0';
    wait for 1 ns;
    assert core_cyc = '0' and core_stb = '0' and
           data_mem_cyc = '0' and data_mem_stb = '0'
      report "pending request survived reset" severity failure;
    wait for 20 ns;
    assert pending_old_ack = 0 and core_ack = '0' and data_mem_ack = '0'
      report "sink ACK cancellation failed" severity failure;
    rst_n <= '1';
    for i in 1 to 3 loop
      wait until falling_edge(clk); wait for 1 ns;
      assert core_cyc = '0' and core_stb = '0' and
             data_mem_cyc = '0' and data_mem_stb = '0' and
             core_ack = '0' and data_mem_ack = '0'
        report "stale request or ACK in reset gap" severity failure;
    end loop;
    wait for 170 ns;
    assert old_core_samples = 6 and old_data_samples = 2 and old_data_acks = 1 and
           fresh_core_samples = 3 and fresh_data_samples = 4 and
           fresh_core_acks = 1 and fresh_data_acks = 1 and
           unsolicited_writes = 0 and core_cyc = '0' and data_mem_cyc = '0'
      report "fresh completion or no-duplicate count mismatch" severity failure;
    report "VHDL_DUAL_RESET_PASS old_core=6/0 old_data=2/1 fresh_core=3/1 fresh_data=4/1"
      severity note;
    finish;
  end process;
end architecture;
"""


def _pin() -> None:
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative


def _render(root: Path) -> tuple[Path, Path, Path, Path]:
    src, cfg, out = (root / part for part in ("source", "config", "output"))
    src.mkdir(parents=True); cfg.mkdir()
    core = src / "fixture_core.vhd"
    body = core_source()
    core.write_text(body)
    config = cfg / "fixture.json"
    config.write_text(json.dumps({
        "files": [core.name, str(prior.ADAPTER)], "top_module": "fixture_core",
        "interface": {"bus_type": "AXI", "memory_interface": "Dual",
                      "accepted_handshake_opt_in": True,
                      "axi4_capability_profile": PROFILE},
        "connections": {prefix + "AXI_" + name: prefix + "AXI_" + name
                        for prefix in ("", "DATA_") for name in prior.CHANNELS},
    }))
    with mock.patch.object(main, "process_vhdl", return_value=(
            body, [], [], [str(core), str(prior.ADAPTER)])), \
         mock.patch.object(main, "simulate_to_check") as validator:
        main.build_wrapper(str(cfg), "fixture", 10, "unused", str(src),
                           str(out), False, False)
    validator.assert_called_once()
    return out / "fixture.vhd", core, config, src


def test_source_only_vhdl_dual_reset(tmp_path: Path) -> None:
    _pin()
    wrapper, core, config, _src = _render(tmp_path / "pure")
    assert wrapper.read_text().count("ACCEPTED_HANDSHAKE_OPT_IN => true") == 2
    assert json.loads(config.read_text())["interface"]["axi4_capability_profile"] == PROFILE
    assert core.read_text().count("old_core_samples") == 0
    assert "pending_old_ack" in BENCH and "fresh_data_samples" in BENCH


def test_saved_reset_receipts() -> None:
    names = (
        "p4a-simple-vhdl-dual-reset-first-receipt-2026-12-13.json",
        "p4a-simple-vhdl-dual-reset-corrected-receipt-2026-12-13.json",
        "p4a-simple-vhdl-dual-reset-response-clear-receipt-2026-12-13.json",
    )
    hashes = (
        "7b2dd0526ec4612667fdfabcf2151c559a2ae472c8a68bcc6796926844053bdf",
        "4c5ca118bf66a6bf125db85f2d3d4eb7dcbfae4fd011d7d3aaa646b1a3a6e44b",
        "faa82f22fa3901289234ea92067339b79d2e1eb932222e717d00a49758da38e2",
    )
    first, corrected, response_clear = (
        json.loads((ROOT / "docs" / name).read_text()) for name in names
    )
    for name, digest in zip(names, hashes):
        assert hashlib.sha256((ROOT / "docs" / name).read_bytes()).hexdigest() == digest
    assert [stage["returncode"] for stage in first["stages"]] == [0, 0, 1]
    assert "pre-reset AXI acceptance or held DATA response missing" in (
        first["stages"][-1]["stdout"])
    assert [stage["returncode"] for stage in corrected["stages"]] == [0, 0, 0]
    assert corrected["bench_sha256"] == hashlib.sha256(BENCH.encode()).hexdigest()
    assert corrected["stages"][-1]["stdout"].count("VHDL_DUAL_RESET_PASS") == 1
    assert [stage["returncode"] for stage in response_clear["stages"]] == [0, 0, 0]
    assert response_clear["stages"][-1]["stdout"].count("RESET_RESPONSE_CLEARED") == 1
    assert response_clear["core_sha256"] == hashlib.sha256(core_source().encode()).hexdigest()
    assert response_clear["bench_sha256"] == hashlib.sha256(BENCH.encode()).hexdigest()
    assert first["config_sha256"] == corrected["config_sha256"]
    assert first["wrapper_sha256"] == corrected["wrapper_sha256"] == (
        response_clear["wrapper_sha256"])
    assert first["bench_sha256"] != corrected["bench_sha256"]
    assert corrected["bench_sha256"] == response_clear["bench_sha256"]
    assert corrected["core_sha256"] != response_clear["core_sha256"]


def test_generated_vhdl_dual_reset_once(tmp_path: Path) -> None:
    _pin()
    mem = re.search(r"^MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert mem and int(mem.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl
    wrapper, core, config, _src = _render(tmp_path / "selected")
    bench = tmp_path / "tb.vhd"
    bench.write_text(BENCH)
    commands = (
        [ghdl, "-a", "--std=08", str(prior.ADAPTER), str(core), str(wrapper), str(bench)],
        [ghdl, "-e", "--std=08", "tb"],
        [ghdl, "-r", "--std=08", "tb", "--assert-level=error", "--stop-time=500ns"],
    )
    record = {"source_pins": PINS, "profile": PROFILE,
              "config_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
              "core_sha256": hashlib.sha256(core.read_bytes()).hexdigest(),
              "wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              "bench_sha256": hashlib.sha256(bench.read_bytes()).hexdigest(),
              "stages": []}
    for command in commands:
        metric = tmp_path / f"time_{len(record['stages'])}.txt"
        result = subprocess.run(["/usr/bin/time", "-f", "elapsed_s=%e peak_rss_kib=%M",
                                 "-o", str(metric), *command], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90)
        record["stages"].append({"argv": command, "returncode": result.returncode,
                                 "time": metric.read_text().strip() if metric.exists() else "",
                                 "stdout": result.stdout, "stderr": result.stderr})
        record["scratch_bytes"] = sum(p.stat().st_size for p in tmp_path.rglob("*")
                                      if p.is_file())
        (tmp_path / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
        assert result.returncode == 0, record
    log = record["stages"][-1]["stdout"]
    for marker in ("OLD_DATA_HELD", "RESET_RESPONSE_CLEARED",
                   "CORE_FRESH_DONE ar=1 r=1",
                   "DATA_FRESH_DONE aw=1 w=1 b=1",
                   "VHDL_DUAL_RESET_PASS old_core=6/0 old_data=2/1 fresh_core=3/1 fresh_data=4/1"):
        assert log.count(marker) == 1, (marker, log)
    record["first_mismatch"] = None
    (tmp_path / "receipt.json").write_text(json.dumps(record, indent=2) + "\n")
    if os.environ.get("P4A_VHDL_DUAL_RESET_RECEIPT"):
        Path(os.environ["P4A_VHDL_DUAL_RESET_RECEIPT"]).write_text(
            json.dumps(record, indent=2) + "\n")
    _pin()
