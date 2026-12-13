"""Bounded public selected simple AXI4 SV Dual reset and sink cancellation."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_simple_sv_dual_public_accepted import CORE_CHANNELS, source_core


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4_to_wishbone.sv': '2be27a74afcb64d0a150ff35c9b649f64c1219aa7a92dcbbb233d0516779c5e6',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'tests/test_p4a_simple_sv_dual_public_accepted.py':
        '8d6997308b3abef39acd94ec65a64fa5d212e620f65f89f2f19c8892e48fc9fd',
}
RECEIPT_SHA = {
    'first': 'b897883eba5de74e579f660ce2c0cc8d0c81322da03717aa2289e11e96ff9ba3',
    'cancel': '87ef708296ed5ede6d1612241e9741b899a92e9d8ff7ff698ae4f5671e47f254',
}


def reset_core() -> str:
    header = source_core().split(');', 1)[0] + ');\n'
    return header + r'''
  integer stage = 0;
  integer old_aw = 0, old_w = 0, old_data_ar = 0, old_data_hold = 0;
  integer new_ar = 0, new_data_aw = 0, new_data_w = 0;
  integer new_r = 0, new_data_b = 0;
  assign AXI_AWID = 4'h1;
  assign AXI_AWADDR = 32'h1000;
  assign AXI_AWVALID = stage == 0;
  assign AXI_WDATA = 32'h11223344;
  assign AXI_WSTRB = 4'hB;
  assign AXI_WVALID = stage == 0;
  assign AXI_BREADY = 0;
  assign AXI_ARID = 4'h3;
  assign AXI_ARADDR = 32'h3000;
  assign AXI_ARVALID = stage == 2;
  assign AXI_RREADY = stage == 3;
  assign DATA_AXI_AWID = 4'h4;
  assign DATA_AXI_AWADDR = 32'h4000;
  assign DATA_AXI_AWVALID = stage == 2;
  assign DATA_AXI_WDATA = 32'h55667788;
  assign DATA_AXI_WSTRB = 4'hD;
  assign DATA_AXI_WVALID = stage == 2;
  assign DATA_AXI_BREADY = stage == 3;
  assign DATA_AXI_ARID = 4'h2;
  assign DATA_AXI_ARADDR = 32'h2000;
  assign DATA_AXI_ARVALID = stage == 0;
  assign DATA_AXI_RREADY = 0;

  always @(posedge clk_i) if (rst_ni) begin
    if (AXI_AWVALID && AXI_AWREADY) old_aw++;
    if (AXI_WVALID && AXI_WREADY) old_w++;
    if (DATA_AXI_ARVALID && DATA_AXI_ARREADY) old_data_ar++;
    if (stage == 0 && DATA_AXI_RVALID) begin
      if (DATA_AXI_RID != 4'h2 || DATA_AXI_RRESP != 0 ||
          DATA_AXI_RDATA != 32'hD0D0D0D0)
        $fatal(1, "old held DATA read response mismatch");
      old_data_hold++;
    end
    if (stage >= 1 && (AXI_BVALID || DATA_AXI_RVALID))
      $fatal(1, "canceled pre-reset response leaked");
    if (AXI_ARVALID && AXI_ARREADY) new_ar++;
    if (DATA_AXI_AWVALID && DATA_AXI_AWREADY) new_data_aw++;
    if (DATA_AXI_WVALID && DATA_AXI_WREADY) new_data_w++;
    if (AXI_RVALID && AXI_RREADY) begin
      if (AXI_RID != 4'h3 || AXI_RRESP != 0 || AXI_RDATA != 32'hC0C0C0C0)
        $fatal(1, "fresh CORE read response mismatch");
      new_r++;
    end
    if (DATA_AXI_BVALID && DATA_AXI_BREADY) begin
      if (DATA_AXI_BID != 4'h4 || DATA_AXI_BRESP != 0)
        $fatal(1, "fresh DATA write response mismatch");
      new_data_b++;
    end
  end
endmodule
'''


BENCH = r'''module tb;
  logic clk = 0, rst_n = 0;
  logic core_cyc, core_stb, core_we, core_ack = 0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  logic data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack = 0;
  logic [3:0] data_mem_sel;
  logic [31:0] data_mem_addr, data_mem_data_out;
  integer old_core_samples = 0, old_data_samples = 0;
  integer fresh_core_samples = 0, fresh_data_samples = 0;
  integer old_data_acks = 0, fresh_core_acks = 0, fresh_data_acks = 0;
  integer old_core_ack_timer = 0;
  integer unsolicited_writes = 0;
  logic [68:0] core_prior, data_prior;

  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_data_out), .core_data_in(32'hC0C0C0C0),
    .core_ack(core_ack),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_data_out),
    .data_mem_data_in(32'hD0D0D0D0), .data_mem_ack(data_mem_ack)
  );

  // Each sink cancels its own pending ACK on reset. No late external ACK is injected.
  always @(negedge clk) begin
    core_ack = 0;
    data_mem_ack = 0;
    if (!rst_n) begin
      // Pending sink ACK is canceled; cumulative evidence counters persist.
      old_core_ack_timer = 0;
    end else begin
      if (core_cyc && core_stb) begin
        if (core_addr == 32'h1000) begin
          if (dut.Processor.stage != 0 || !core_we ||
              core_data_out != 32'h11223344 || core_sel != 4'hB)
            $fatal(1, "old CORE request mismatch");
          if (old_core_samples == 0) old_core_ack_timer = 9;
          old_core_samples++;
        end else if (core_addr == 32'h3000) begin
          if (dut.Processor.stage != 2 || core_we)
            $fatal(1, "fresh CORE request mismatch");
          if (fresh_core_samples == 0)
            core_prior = {core_addr, core_we, core_data_out, core_sel};
          else if ({core_addr, core_we, core_data_out, core_sel} !== core_prior)
            $fatal(1, "fresh CORE request changed");
          fresh_core_samples++;
          if (fresh_core_samples > 3) $fatal(1, "CORE request persisted after ACK");
          if (fresh_core_samples == 3) core_ack = 1;
        end else $fatal(1, "unsolicited CORE request");
      end
      if (old_core_ack_timer > 0) begin
        old_core_ack_timer--;
        if (old_core_ack_timer == 0) core_ack = 1;
      end
      if (data_mem_cyc && data_mem_stb) begin
        if (data_mem_addr == 32'h2000) begin
          if (dut.Processor.stage != 0 || data_mem_we)
            $fatal(1, "old DATA request mismatch");
          old_data_samples++;
          if (old_data_samples > 2) $fatal(1, "old DATA request persisted after ACK");
          if (old_data_samples == 2) data_mem_ack = 1;
        end else if (data_mem_addr == 32'h4000) begin
          if (dut.Processor.stage != 2 || !data_mem_we ||
              data_mem_data_out != 32'h55667788 || data_mem_sel != 4'hD)
            $fatal(1, "fresh DATA request mismatch");
          if (fresh_data_samples == 0)
            data_prior = {data_mem_addr, data_mem_we, data_mem_data_out, data_mem_sel};
          else if ({data_mem_addr, data_mem_we, data_mem_data_out, data_mem_sel} !== data_prior)
            $fatal(1, "fresh DATA request changed");
          fresh_data_samples++;
          if (fresh_data_samples > 4) $fatal(1, "DATA request persisted after ACK");
          if (fresh_data_samples == 4) data_mem_ack = 1;
        end else begin
          if (data_mem_we) unsolicited_writes++;
          $fatal(1, "unsolicited DATA request");
        end
      end
    end
  end

  always @(posedge clk) if (rst_n) begin
    if (core_ack) begin
      if (!core_cyc || !core_stb || core_addr != 32'h3000)
        $fatal(1, "stale or unqualified CORE ACK");
      fresh_core_acks++;
    end
    if (data_mem_ack) begin
      if (!data_mem_cyc || !data_mem_stb)
        $fatal(1, "stale or unqualified DATA ACK");
      if (data_mem_addr == 32'h2000) old_data_acks++;
      else if (data_mem_addr == 32'h4000) fresh_data_acks++;
      else $fatal(1, "DATA ACK address mismatch");
    end
  end

  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask
  task automatic no_stale;
    if (core_cyc || core_stb || data_mem_cyc || data_mem_stb ||
        core_ack || data_mem_ack || dut.Processor.AXI_BVALID ||
        dut.Processor.DATA_AXI_RVALID)
      $fatal(1, "stale request, ACK, or response after reset");
  endtask
  initial begin
    #400 $fatal(1, "bounded watchdog");
  end
  initial begin
    tick(); tick();
    rst_n = 1;
    repeat (5) tick();
    if (dut.Processor.old_aw != 1 || dut.Processor.old_w != 1 ||
        dut.Processor.old_data_ar != 1 || dut.Processor.old_data_hold < 2 ||
        old_core_samples != 5 || old_data_samples != 2 || old_data_acks != 1 ||
        old_core_ack_timer != 4 ||
        !core_cyc || !core_stb || !dut.Processor.DATA_AXI_RVALID)
      $fatal(1, "pending CORE and held DATA pre-reset state mismatch");
    dut.Processor.stage = 1;
    rst_n = 0;
    #1; no_stale();
    repeat (2) tick();
    rst_n = 1;
    repeat (3) begin tick(); no_stale(); end
    if (old_core_ack_timer != 0 || fresh_core_acks != 0 ||
        fresh_data_acks != 0 || unsolicited_writes != 0)
      $fatal(1, "sink cancellation failed");

    dut.Processor.stage = 2;
    repeat (7) tick();
    if (dut.Processor.new_ar != 1 || dut.Processor.new_data_aw != 1 ||
        dut.Processor.new_data_w != 1 || fresh_core_samples != 3 ||
        fresh_data_samples != 4 || fresh_core_acks != 1 || fresh_data_acks != 1 ||
        !dut.Processor.AXI_RVALID || !dut.Processor.DATA_AXI_BVALID ||
        dut.Processor.AXI_RID != 4'h3 || dut.Processor.AXI_RDATA != 32'hC0C0C0C0 ||
        dut.Processor.DATA_AXI_BID != 4'h4)
      $fatal(1, "fresh request, response, or ACK count mismatch");
    dut.Processor.stage = 3;
    tick();
    dut.Processor.stage = 4;
    tick();
    if (dut.Processor.new_r != 1 || dut.Processor.new_data_b != 1 ||
        dut.Processor.AXI_RVALID || dut.Processor.DATA_AXI_BVALID ||
        old_core_samples != 5 || old_data_samples != 2 ||
        fresh_core_samples != 3 || fresh_data_samples != 4 || unsolicited_writes != 0)
      $fatal(1, "duplicate or missing post-reset completion");
    $display("SIMPLE_AXI_DUAL_RESET_PASS old_axi_aw_w_ar=1/1/1 old_wb_core_data=5/2 old_ack_core_data=0/1 held_data=1 fresh_axi_ar_aw_w_r_b=1/1/1/1/1 fresh_wb_core_data=3/4 fresh_ack_core_data=1/1 unsolicited_write=0");
    $finish;
  end
endmodule
'''


def render(root: Path) -> tuple[Path, Path, Path]:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True)
    config.mkdir()
    core = source / 'core.sv'
    core.write_text(reset_core())
    interface = {'bus_type': 'AXI', 'memory_interface': 'Dual',
                 'accepted_handshake_opt_in': True,
                 'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'}
    connections = {f'AXI_{name}': f'AXI_{name}' for name in CORE_CHANNELS}
    connections.update({f'DATA_AXI_{name}': f'DATA_AXI_{name}' for name in CORE_CHANNELS})
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': interface, 'connections': connections}, sort_keys=True) + '\n')
    with mock.patch.object(main, 'process_verilog', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    return core, config / 'fixture.json', output / 'fixture.sv'


def test_reset_fixture_source_only(tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    core, config, wrapper = render(tmp_path / 'selected')
    assert json.loads(config.read_text())['interface']['axi4_capability_profile'] == (
        'simple32-id4-onebeat-okay-v1')
    assert wrapper.read_text().count('.ACCEPTED_HANDSHAKE_OPT_IN (1)') == 2
    assert 'DATA_AXI_RID' in core.read_text()
    assert 'SIMPLE_AXI_DUAL_RESET_PASS' in BENCH


def test_saved_reset_receipts():
    for label, expected in RECEIPT_SHA.items():
        suffix = '' if label == 'first' else '-cancel'
        path = ROOT / f'docs/p4a-simple-sv-dual-reset{suffix}-receipt-2026-12-13.json'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
        record = json.loads(path.read_text())
        assert [call['returncode'] for call in record['calls']] == [0, 0]
        assert record['calls'][-1]['stdout'].count('SIMPLE_AXI_DUAL_RESET_PASS') == 1
        assert record['config_sha256'] == (
            '911f0b1b3f69c562b8f3de92440e32c0bb29415d8449f3d554b007021b92cae1')
    assert record['bench_sha256'] == hashlib.sha256(BENCH.encode()).hexdigest()


def test_selected_sv_dual_reset_once(tmp_path: Path):
    test_reset_fixture_source_only(tmp_path / 'pure')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    core, config, wrapper = render(tmp_path / 'run')
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core),
                    str(ROOT / 'internal/axi4_to_wishbone.sv')]
    receipt = {
        'source_pins': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                        for name in PINS},
        'main_sha256': hashlib.sha256((ROOT / 'main.py').read_bytes()).hexdigest(),
        'renderer_sha256': hashlib.sha256((ROOT / 'core/make_wrapper.py').read_bytes()).hexdigest(),
        'config_sha256': hashlib.sha256(config.read_bytes()).hexdigest(),
        'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
        'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
        'calls': [],
    }
    for index, argv in enumerate((compile_argv, [str(obj / 'Vtb')])):
        metric = tmp_path / f'time_{index}.txt'
        run = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                              '-o', str(metric), *argv], cwd=tmp_path,
                             capture_output=True, text=True,
                             timeout=120 if index == 0 else 15)
        receipt['calls'].append({
            'argv': argv, 'returncode': run.returncode,
            'time': metric.read_text().strip(), 'stdout': run.stdout[-6000:],
            'stderr': run.stderr[-4000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        assert run.returncode == 0, receipt
    assert run.stdout.count('SIMPLE_AXI_DUAL_RESET_PASS') == 1
