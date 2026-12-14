"""Profiled public AXI4-Lite Single pending-write reset and fresh read."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_sv_core_optin_runtime import CORE, CHANNELS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '07c94089fb7265aa1cb9e2ddd1ca383493887eff501fbcc252b9fa11c4404c0a',
    'core/make_wrapper.py': 'd9d42fc964da7a97a8d2eb7dbd3288bb53e1f7716ca8b1acddd0c26201adcf7b',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4lite_to_wishbone.sv': 'f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
}
PROFILE = 'lite32-serial-okay-cancel-v1'


def core_text() -> str:
    header = CORE.split(');', 1)[0] + ');\n'
    return header + r'''
  integer stage = 0;
  integer old_aw = 0, old_w = 0, fresh_ar = 0, fresh_r = 0;
  assign AWADDR = 32'h1000; assign AWPROT = 0;
  assign AWVALID = stage == 0;
  assign WDATA = 32'h11223344; assign WSTRB = 4'hB;
  assign WVALID = stage == 0; assign BREADY = 0;
  assign ARADDR = 32'h3000; assign ARPROT = 0;
  assign ARVALID = stage == 2; assign RREADY = stage == 3;
  always @(posedge clk_i) if (rst_ni) begin
    if (AWVALID && AWREADY) old_aw++;
    if (WVALID && WREADY) old_w++;
    if (stage >= 1 && BVALID) $fatal(1, "canceled B response leaked");
    if (ARVALID && ARREADY) fresh_ar++;
    if (RVALID && RREADY) begin
      if (RRESP != 0 || RDATA != 32'hC0C0C0C0)
        $fatal(1, "fresh read response mismatch");
      fresh_r++;
    end
  end
endmodule
'''


BENCH = r'''module tb;
  logic clk = 0, rst_n = 0;
  logic core_cyc, core_stb, core_we, core_ack = 0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  integer old_samples = 0, fresh_samples = 0, fresh_acks = 0;
  integer old_timer = 0, unsolicited_writes = 0;
  logic [68:0] old_fields, fresh_fields;
  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_data_out), .core_data_in(32'hC0C0C0C0),
    .core_ack(core_ack)
  );
  always @(negedge clk) begin
    core_ack = 0;
    if (!rst_n) old_timer = 0;
    else begin
      if (core_cyc && core_stb) begin
        if (core_addr == 32'h1000) begin
          if (dut.Processor.stage != 0 || !core_we || core_sel != 4'hB ||
              core_data_out != 32'h11223344)
            $fatal(1, "old pending write fields mismatch");
          if (old_samples == 0) begin
            old_timer = 9;
            old_fields = {core_addr, core_we, core_data_out, core_sel};
          end else if ({core_addr, core_we, core_data_out, core_sel} !== old_fields)
            $fatal(1, "old pending write changed");
          old_samples++;
        end else if (core_addr == 32'h3000) begin
          if (dut.Processor.stage != 2 || core_we || core_sel != 4'hF)
            $fatal(1, "fresh read fields mismatch");
          if (fresh_samples == 0)
            fresh_fields = {core_addr, core_we, core_data_out, core_sel};
          else if ({core_addr, core_we, core_data_out, core_sel} !== fresh_fields)
            $fatal(1, "fresh read changed");
          fresh_samples++;
          if (fresh_samples > 3) $fatal(1, "fresh request persisted after ACK");
          if (fresh_samples == 3) core_ack = 1;
        end else begin
          if (core_we) unsolicited_writes++;
          $fatal(1, "unsolicited request");
        end
      end
      if (old_timer > 0) begin
        old_timer--;
        if (old_timer == 0) core_ack = 1;
      end
    end
  end
  always @(posedge clk) if (rst_n && core_ack) begin
    if (!core_cyc || !core_stb || core_addr != 32'h3000 || core_we)
      $fatal(1, "stale or unqualified ACK");
    fresh_acks++;
  end
  task automatic tick;
    #5 clk = 1; #1; #4 clk = 0; #1;
  endtask
  task automatic no_stale;
    if (core_cyc || core_stb || core_ack || dut.Processor.BVALID ||
        dut.Processor.RVALID)
      $fatal(1, "stale request, ACK or response after reset");
  endtask
  initial begin #350 $fatal(1, "bounded watchdog"); end
  initial begin
    tick(); tick(); rst_n = 1;
    repeat (5) tick();
    if (dut.Processor.old_aw != 1 || dut.Processor.old_w != 1 ||
        old_samples != 5 || old_timer != 4 || !core_cyc || !core_stb ||
        dut.Processor.BVALID)
      $fatal(1, "pre-reset pending state mismatch");
    dut.Processor.stage = 1;
    rst_n = 0;
    #1; no_stale();
    repeat (2) tick();
    rst_n = 1;
    repeat (3) begin tick(); no_stale(); end
    if (old_timer != 0 || fresh_acks != 0 || unsolicited_writes != 0)
      $fatal(1, "sink cancellation failed");
    dut.Processor.stage = 2;
    repeat (7) tick();
    if (dut.Processor.fresh_ar != 1 || fresh_samples != 3 ||
        fresh_acks != 1 || !dut.Processor.RVALID ||
        dut.Processor.RDATA != 32'hC0C0C0C0)
      $fatal(1, "fresh read completion mismatch");
    dut.Processor.stage = 3;
    tick();
    dut.Processor.stage = 4;
    tick();
    if (dut.Processor.fresh_r != 1 || dut.Processor.RVALID ||
        old_samples != 5 || fresh_samples != 3 || fresh_acks != 1 ||
        unsolicited_writes != 0)
      $fatal(1, "duplicate or missing post-reset completion");
    $display("P1A_AXI4LITE_SV_SINGLE_RESET_PASS old_aw=1 old_w=1 old_wb=5 old_ack=0 fresh_ar=1 fresh_wb=3 fresh_ack=1 fresh_r=1 unsolicited_write=0");
    $finish;
  end
endmodule
'''


def render(root: Path):
    src, cfg, out = (root / name for name in ('source', 'config', 'output'))
    src.mkdir(parents=True); cfg.mkdir()
    core = src / 'core.sv'; core.write_text(core_text())
    config = cfg / 'fixture.json'
    config.write_text(json.dumps({
        'files': [core.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                      'decoupled_write_opt_in': True,
                      'axi4lite_capability_profile': PROFILE},
        'connections': {name: name for name in CHANNELS},
    }))
    with mock.patch.object(main, 'process_verilog', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(cfg), 'fixture', 10, 'unused', str(src),
                           str(out), False, False)
    validator.assert_called_once()
    return core, config, out / 'fixture.sv'


def test_profiled_public_single_reset(tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    core, config, wrapper = render(tmp_path / 'selected')
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == 'c459118c48047c088f15505f98c86791454350e8844704e0fc43d94207447caf'
    assert wrapper.read_text().count('.DECOUPLED_WRITE_OPT_IN (1)') == 1
    assert json.loads(config.read_text())['interface']['axi4lite_capability_profile'] == PROFILE
    bench = tmp_path / 'tb.sv'; bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    verilator = shutil.which('verilator'); assert verilator
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core),
                    str(ROOT / 'internal/axi4lite_to_wishbone.sv')]
    receipt = {'source_pins': PINS,
               'config_sha256': hashlib.sha256(config.read_bytes()).hexdigest(),
               'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
               'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
               'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
               'calls': []}
    for index, argv in enumerate((compile_argv, [str(obj / 'Vtb')])):
        metric = tmp_path / f'time_{index}.txt'
        run = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                              '-o', str(metric), *argv], cwd=tmp_path,
                             capture_output=True, text=True,
                             timeout=120 if index == 0 else 15)
        receipt['calls'].append({
            'argv': argv, 'returncode': run.returncode, 'time': metric.read_text().strip(),
            'stdout': run.stdout[-6000:], 'stderr': run.stderr[-4000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        assert run.returncode == 0, receipt
    assert run.stdout.count('P1A_AXI4LITE_SV_SINGLE_RESET_PASS') == 1
    if os.environ.get('P1A_AXI4LITE_SV_SINGLE_RESET_RECEIPT'):
        Path(os.environ['P1A_AXI4LITE_SV_SINGLE_RESET_RECEIPT']).write_text(
            json.dumps(receipt, indent=2) + '\n')
