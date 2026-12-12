"""Selected SV dual reset cancellation with two late ACKs and crossed fresh roles."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_sv_dual_active import CORE, PORTS
from test_p4a_axi4lite_public_sv_dual_error import LEGACY_DUAL_SHA256
from test_p4a_axi4lite_public_sv_dual_optin import _render


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '98cbf8b2e77a1a276968be6a0839d400baae0557201a0b2583bf2bd27fa2ea1c',
    'core/make_wrapper.py': 'd764633850c6a9e2c750345df68369dd3911570baef9d3ea89a9827e743b82f7',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'internal/axi4lite_to_wishbone.sv': 'b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a',
}


def reset_core() -> str:
    assert CORE.count(');') >= 1
    header = CORE.split(');', 1)[0] + ');\n'
    return header + r'''
  // Test stimulus persists across the wrapper reset so the two epochs are
  // controlled independently. The testbench changes stage only off clock.
  integer stage = 0;
  integer old_aw = 0, old_w = 0, old_data_ar = 0;
  integer new_ar = 0, new_data_aw = 0, new_data_w = 0;
  integer new_r = 0, new_data_b = 0;
  assign AWADDR = 32'h00001000;
  assign AWPROT = 0;
  assign AWVALID = (stage == 0);
  assign WDATA = 32'hAABBCCDD;
  assign WSTRB = 4'h3;
  assign WVALID = (stage == 0);
  assign BREADY = 0;
  assign ARADDR = 32'h00002000;
  assign ARPROT = 0;
  assign ARVALID = (stage == 2);
  assign RREADY = (stage == 4);
  assign DATA_AWADDR = 32'h00001000;
  assign DATA_AWPROT = 0;
  assign DATA_AWVALID = (stage == 2);
  assign DATA_WDATA = 32'h12345678;
  assign DATA_WSTRB = 4'hC;
  assign DATA_WVALID = (stage == 2);
  assign DATA_BREADY = (stage == 4);
  assign DATA_ARADDR = 32'h00002000;
  assign DATA_ARPROT = 0;
  assign DATA_ARVALID = (stage == 0);
  assign DATA_RREADY = 0;

  always @(posedge clk_i) if (rst_ni) begin
    if (AWVALID && AWREADY) old_aw++;
    if (WVALID && WREADY) old_w++;
    if (DATA_ARVALID && DATA_ARREADY) old_data_ar++;
    if (ARVALID && ARREADY) new_ar++;
    if (DATA_AWVALID && DATA_AWREADY) new_data_aw++;
    if (DATA_WVALID && DATA_WREADY) new_data_w++;
    if (RVALID && RREADY) begin
      if (RRESP != 0 || RDATA != 32'h13579BDF)
        $fatal(1, "fresh core read response mismatch");
      new_r++;
    end
    if (DATA_BVALID && DATA_BREADY) begin
      if (DATA_BRESP != 0) $fatal(1, "fresh data write response mismatch");
      new_data_b++;
    end
    if (BVALID || DATA_RVALID) $fatal(1, "canceled response leaked after reset");
  end
endmodule
'''


BENCH = r'''module tb;
  logic clk = 0, rst_n = 0;
  logic core_cyc, core_stb, core_we;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  logic core_ack, old_core_late = 0, fresh_core_ack = 0;
  logic data_mem_cyc, data_mem_stb, data_mem_we;
  logic [3:0] data_mem_sel;
  logic [31:0] data_mem_addr, data_mem_data_out;
  logic data_mem_ack, old_data_late = 0, fresh_data_ack = 0;
  int old_core_requests = 0, old_data_requests = 0;
  int fresh_core_requests = 0, fresh_data_requests = 0;
  int fresh_core_samples = 0, fresh_data_samples = 0;
  int fresh_core_acks = 0, fresh_data_acks = 0;
  int late_core_edges = 0, late_data_edges = 0;
  logic [68:0] core_prior, data_prior;
  assign core_ack = old_core_late || fresh_core_ack;
  assign data_mem_ack = old_data_late || fresh_data_ack;

  // Named omission exercises the selected wrapper's explicit zero defaults.
  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_data_out), .core_data_in(32'h13579BDF),
    .core_ack(core_ack),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_data_out),
    .data_mem_data_in(32'h0), .data_mem_ack(data_mem_ack)
  );

  always @(negedge clk) begin
    fresh_core_ack = 0; fresh_data_ack = 0;
    if (rst_n && core_cyc && core_stb) begin
      if (core_addr == 32'h1000) begin
        if (old_core_requests != 0 || !core_we || core_data_out != 32'hAABBCCDD || core_sel != 4'h3)
          $fatal(1, "old core write role mismatch");
        old_core_requests++;
      end else if (core_addr == 32'h2000) begin
        if (core_we || fresh_core_requests > 0 && fresh_core_samples == 0)
          $fatal(1, "fresh core read role mismatch");
        if (fresh_core_samples == 0) begin
          fresh_core_requests++;
          core_prior = {core_addr, core_we, core_data_out, core_sel};
        end else if ({core_addr, core_we, core_data_out, core_sel} !== core_prior)
          $fatal(1, "fresh core request changed");
        fresh_core_samples++;
        if (fresh_core_samples > 3) $fatal(1, "core request persisted after ACK");
        if (fresh_core_samples == 3) fresh_core_ack = 1;
      end else $fatal(1, "unexpected core address");
    end
    if (rst_n && data_mem_cyc && data_mem_stb) begin
      if (data_mem_addr == 32'h2000) begin
        if (old_data_requests != 0 || data_mem_we)
          $fatal(1, "old data read role mismatch");
        old_data_requests++;
      end else if (data_mem_addr == 32'h1000) begin
        if (!data_mem_we || data_mem_data_out != 32'h12345678 || data_mem_sel != 4'hC)
          $fatal(1, "fresh data write role mismatch");
        if (fresh_data_samples == 0) begin
          fresh_data_requests++;
          data_prior = {data_mem_addr, data_mem_we, data_mem_data_out, data_mem_sel};
        end else if ({data_mem_addr, data_mem_we, data_mem_data_out, data_mem_sel} !== data_prior)
          $fatal(1, "fresh data request changed");
        fresh_data_samples++;
        if (fresh_data_samples > 2) $fatal(1, "data request persisted after ACK");
        if (fresh_data_samples == 2) fresh_data_ack = 1;
      end else $fatal(1, "unexpected data address");
    end
  end

  always @(posedge clk) if (rst_n) begin
    if (core_ack) begin
      if (core_cyc && core_stb) fresh_core_acks++;
      else late_core_edges++;
    end
    if (data_mem_ack) begin
      if (data_mem_cyc && data_mem_stb) fresh_data_acks++;
      else late_data_edges++;
    end
  end

  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask
  task automatic no_old_response;
    if (core_cyc || core_stb || data_mem_cyc || data_mem_stb ||
        dut.Processor.BVALID || dut.Processor.DATA_RVALID)
      $fatal(1, "late ACK leaked canceled request or response");
  endtask
  initial begin
    #300 $fatal(1, "bounded watchdog");
  end
  initial begin
    tick(); tick();
    rst_n = 1;
    tick();
    if (old_core_requests != 1 || old_data_requests != 1 ||
        dut.Processor.old_aw != 1 || dut.Processor.old_w != 1 ||
        dut.Processor.old_data_ar != 1 || !core_cyc || !data_mem_cyc)
      $fatal(1, "both old requests were not pending before reset");
    dut.Processor.stage = 1;
    rst_n = 0;
    old_core_late = 1;
    #1; no_old_response();
    tick();
    rst_n = 1;
    tick(); no_old_response();
    old_data_late = 1;
    tick(); no_old_response();
    old_core_late = 0;
    tick(); no_old_response();
    old_data_late = 0;
    tick(); no_old_response();
    if (late_core_edges != 2 || late_data_edges != 2 ||
        fresh_core_acks != 0 || fresh_data_acks != 0)
      $fatal(1, "late ACK separation mismatch core=%0d data=%0d", late_core_edges, late_data_edges);

    dut.Processor.stage = 2;
    tick();
    dut.Processor.stage = 3;
    if (fresh_core_requests != 1 || fresh_data_requests != 1 ||
        dut.Processor.new_ar != 1 || dut.Processor.new_data_aw != 1 ||
        dut.Processor.new_data_w != 1)
      $fatal(1, "fresh opposite-address requests did not launch once");
    repeat (4) tick();
    if (fresh_core_acks != 1 || fresh_data_acks != 1 ||
        !dut.Processor.RVALID || !dut.Processor.DATA_BVALID ||
        dut.Processor.RDATA != 32'h13579BDF ||
        dut.Processor.RRESP != 0 || dut.Processor.DATA_BRESP != 0)
      $fatal(1, "fresh response or ACK mismatch");
    repeat (2) begin
      tick();
      if (!dut.Processor.RVALID || !dut.Processor.DATA_BVALID)
        $fatal(1, "fresh response not held through backpressure");
    end
    dut.Processor.stage = 4;
    tick();
    if (dut.Processor.RVALID || dut.Processor.DATA_BVALID ||
        dut.Processor.new_r != 1 || dut.Processor.new_data_b != 1 ||
        old_core_requests != 1 || old_data_requests != 1 ||
        fresh_core_requests != 1 || fresh_data_requests != 1 ||
        fresh_core_acks != 1 || fresh_data_acks != 1)
      $fatal(1, "duplicate or missing final response");
    $display("DUAL_RESET_LATE_ACK_PASS old_req=1/1 late_edges=2/2 fresh_req=1/1 fresh_ack=1/1 fresh_resp=1/1");
    $finish;
  end
endmodule
'''


def test_reset_fixture_and_default_bytes(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    assert 'assign DATA_AWADDR = 32\'h00001000;' in reset_core()
    assert 'assign ARADDR = 32\'h00002000;' in reset_core()
    assert '.core_err(' not in BENCH and '.data_mem_err(' not in BENCH
    base = {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual'}
    omitted = _render(tmp_path / 'omitted', base)
    explicit_false = _render(tmp_path / 'false', {**base, 'decoupled_write_opt_in': False})
    assert omitted == explicit_false
    assert hashlib.sha256(omitted).hexdigest() == LEGACY_DUAL_SHA256


def test_selected_dual_reset_late_ack_once(tmp_path: Path):
    test_reset_fixture_and_default_bytes(tmp_path / 'pure')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir(); config.mkdir()
    core = source / 'core.sv'
    core.write_text(reset_core())
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True},
        'connections': {name: name for name in PORTS},
    }))
    with mock.patch.object(main, 'process_verilog', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    wrapper = output / 'fixture.sv'
    selected = wrapper.read_text()
    assert selected.count('.DECOUPLED_WRITE_OPT_IN (1)') == 2
    assert selected.count("input  logic        core_err = 1'b0") == 1
    assert selected.count("input  logic        data_mem_err = 1'b0") == 1
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core),
                    str(ROOT / 'internal/axi4lite_to_wishbone.sv')]
    record = {'config_sha256': hashlib.sha256((config / 'fixture.json').read_bytes()).hexdigest(),
              'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
              'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
              'calls': []}
    for index, argv in enumerate((compile_argv, [str(obj / 'Vtb')])):
        metric = tmp_path / f'time_{index}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90 if index == 0 else 10)
        record['calls'].append({
            'argv': argv, 'returncode': result.returncode, 'time': metric.read_text().strip(),
            'stdout': result.stdout[-6000:], 'stderr': result.stderr[-3000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, (result.stdout, result.stderr)
    assert record['calls'][-1]['stdout'].count(
        'DUAL_RESET_LATE_ACK_PASS old_req=1/1 late_edges=2/2 fresh_req=1/1 fresh_ack=1/1 fresh_resp=1/1') == 1
