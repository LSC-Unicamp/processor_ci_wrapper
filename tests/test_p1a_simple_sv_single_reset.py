"""Selected public simple AXI4 Single pending-write reset and fresh read."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from test_p4a_simple_sv_public_accepted import render, source_core


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '3c2f4af8d442dae7c7b86eaeb9632e7870e8588f308f7628c55f5db69d5eabc9',
    'core/make_wrapper.py': '0548842290cf3d816d93c11118f42b7f8ecc4aa71779cde0a7e5e46cea52e99e',
    'internal/axi4_to_wishbone.sv': 'c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'tests/test_p4a_simple_sv_public_accepted.py':
        '2dbabc4a05cfe5b57b3362abc655ed1273b5db232174e2132289eb5936e8a9d6',
}


def core_text() -> str:
    header = source_core().split(');', 1)[0] + ');\n'
    return header + r'''
  integer stage = 0;
  integer old_aw = 0, old_w = 0, fresh_ar = 0, fresh_r = 0;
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
  always @(posedge clk_i) if (rst_ni) begin
    if (AXI_AWVALID && AXI_AWREADY) old_aw++;
    if (AXI_WVALID && AXI_WREADY) old_w++;
    if (stage >= 1 && AXI_BVALID) $fatal(1, "canceled B response leaked");
    if (AXI_ARVALID && AXI_ARREADY) fresh_ar++;
    if (AXI_RVALID && AXI_RREADY) begin
      if (AXI_RID != 4'h3 || AXI_RRESP != 0 || AXI_RDATA != 32'hC0C0C0C0)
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
    if (core_cyc || core_stb || core_ack || dut.Processor.AXI_BVALID ||
        dut.Processor.AXI_RVALID)
      $fatal(1, "stale request, ACK or response after reset");
  endtask
  initial begin #350 $fatal(1, "bounded watchdog"); end
  initial begin
    tick(); tick(); rst_n = 1;
    repeat (5) tick();
    if (dut.Processor.old_aw != 1 || dut.Processor.old_w != 1 ||
        old_samples != 5 || old_timer != 4 || !core_cyc || !core_stb ||
        dut.Processor.AXI_BVALID)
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
        fresh_acks != 1 || !dut.Processor.AXI_RVALID ||
        dut.Processor.AXI_RID != 4'h3 ||
        dut.Processor.AXI_RDATA != 32'hC0C0C0C0)
      $fatal(1, "fresh read completion mismatch");
    dut.Processor.stage = 3;
    tick();
    dut.Processor.stage = 4;
    tick();
    if (dut.Processor.fresh_r != 1 || dut.Processor.AXI_RVALID ||
        old_samples != 5 || fresh_samples != 3 || fresh_acks != 1 ||
        unsolicited_writes != 0)
      $fatal(1, "duplicate or missing post-reset completion");
    $display("P1A_SIMPLE_SV_SINGLE_RESET_PASS old_aw=1 old_w=1 old_wb=5 old_ack=0 fresh_ar=1 fresh_wb=3 fresh_ack=1 fresh_r=1 unsolicited_write=0");
    $finish;
  end
endmodule
'''


def test_public_single_reset(tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    core, wrapper = render(tmp_path / 'selected', True, core_override=core_text())
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == '8637de6afdf17bbfc21f9e138caba6a4fa1a7ae52e5a578ad7312aff81fe2dcf'
    assert wrapper.read_text().count('.ACCEPTED_HANDSHAKE_OPT_IN (1)') == 1
    assert json.loads((tmp_path / 'selected/config/fixture.json').read_text())['interface'][
        'axi4_capability_profile'] == 'simple32-id4-onebeat-okay-v1'
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    verilator = shutil.which('verilator')
    assert verilator
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core),
                    str(ROOT / 'internal/axi4_to_wishbone.sv')]
    receipt = {'source_pins': PINS,
               'config_sha256': hashlib.sha256((tmp_path / 'selected/config/fixture.json').read_bytes()).hexdigest(),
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
    assert run.stdout.count('P1A_SIMPLE_SV_SINGLE_RESET_PASS') == 1
    if os.environ.get('P1A_SINGLE_SV_RESET_RECEIPT'):
        Path(os.environ['P1A_SINGLE_SV_RESET_RECEIPT']).write_text(json.dumps(receipt, indent=2) + '\n')
