"""Selected public simple AXI4 SV Single one-hot mask and consecutive requests."""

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
    'main.py': '3fbe6817c18f9f367cbd1a935114f12ebea7e5952823074fd67962edca16c4b4',
    'core/make_wrapper.py': '522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca',
    'internal/axi4_to_wishbone.sv': '38a177241810e0a5bf231b3128834aff6315f396408e19fd1c350730c431255d',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'tests/test_p4a_simple_sv_public_accepted.py': '264d196165944f9ab290dca6eff52ce724e651cc07d60d6035215be7047531b6',
}
RECEIPT_SHA = '75d0dfecc18625708f06d8e972cc493eb9e12d96d94c2be50e937d2d5e6acb7f'


def core_text() -> str:
    header = source_core().split(');', 1)[0] + ');\n'
    return header + r'''
  integer stage = 0;
  integer aw_count = 0, w_count = 0, b_count = 0;
  integer ar_count = 0, r_count = 0;
  assign AXI_AWID = stage == 0 ? 4'h1 : 4'h2;
  assign AXI_AWADDR = stage == 0 ? 32'h1000 : 32'h2000;
  assign AXI_AWVALID = stage < 2;
  assign AXI_WDATA = stage == 0 ? 32'h11223344 : 32'hAABBCCDD;
  assign AXI_WSTRB = stage == 0 ? 4'h1 : 4'h8;
  assign AXI_WVALID = stage < 2;
  assign AXI_BREADY = 1;
  assign AXI_ARID = 4'h3;
  assign AXI_ARADDR = 32'h3000;
  assign AXI_ARVALID = stage == 2;
  assign AXI_RREADY = 1;

  always @(posedge clk_i) if (rst_ni) begin
    if (AXI_AWVALID && AXI_AWREADY) aw_count <= aw_count + 1;
    if (AXI_WVALID && AXI_WREADY) w_count <= w_count + 1;
    if (AXI_BVALID && AXI_BREADY) begin
      if (AXI_BID != (stage == 0 ? 4'h1 : 4'h2) || AXI_BRESP != 0)
        $fatal(1, "write response ID/status mismatch");
      b_count <= b_count + 1;
      stage <= stage + 1;
    end
    if (AXI_ARVALID && AXI_ARREADY) ar_count <= ar_count + 1;
    if (AXI_RVALID && AXI_RREADY) begin
      if (stage != 2 || AXI_RID != 4'h3 || AXI_RRESP != 0 ||
          AXI_RDATA != 32'hCAFEBABE)
        $fatal(1, "read response mismatch");
      r_count <= r_count + 1;
      stage <= 3;
    end
  end
endmodule
'''


BENCH = r'''module tb;
  logic clk = 0, rst_n = 0;
  logic core_cyc, core_stb, core_we, core_ack = 0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  integer request_count = 0, ack_count = 0, samples = 0;
  integer unexpected_write = 0;
  logic [68:0] stable_request;
  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_data_out), .core_data_in(32'hCAFEBABE),
    .core_ack(core_ack)
  );

  always @(negedge clk) begin
    core_ack = 0;
    if (rst_n && core_cyc && core_stb) begin
      if (samples == 0) begin
        request_count++;
        stable_request = {core_addr, core_we, core_data_out, core_sel};
      end else if ({core_addr, core_we, core_data_out, core_sel} !== stable_request)
        $fatal(1, "Wishbone fields changed before ACK");
      samples++;
      case (request_count)
        1: if (!core_we || core_addr != 32'h1000 ||
               core_sel != 4'h1 || core_data_out != 32'h11223344)
             $fatal(1, "first one-hot write mismatch");
        2: if (!core_we || core_addr != 32'h2000 ||
               core_sel != 4'h8 || core_data_out != 32'hAABBCCDD)
             $fatal(1, "second one-hot write mismatch");
        3: if (core_we || core_addr != 32'h3000 || core_sel != 4'hf)
             $fatal(1, "read request mismatch");
        default: begin
          if (core_we) unexpected_write++;
          $fatal(1, "unsolicited fourth request");
        end
      endcase
      if (samples > 3) $fatal(1, "Wishbone request persisted after delayed ACK");
      if (samples == 3) core_ack = 1;
    end else samples = 0;
  end
  always @(posedge clk) if (rst_n && core_ack) begin
    if (!core_cyc || !core_stb || samples != 3)
      $fatal(1, "unqualified ACK");
    ack_count++;
  end
  task automatic tick;
    #5 clk = 1; #1; #4 clk = 0; #1;
  endtask
  initial begin #500 $fatal(1, "watchdog"); end
  initial begin
    tick(); tick(); rst_n = 1;
    repeat (35) tick();
    if (dut.Processor.stage != 3 || dut.Processor.aw_count != 2 ||
        dut.Processor.w_count != 2 || dut.Processor.b_count != 2 ||
        dut.Processor.ar_count != 1 || dut.Processor.r_count != 1 ||
        request_count != 3 || ack_count != 3 || unexpected_write != 0 ||
        core_cyc || core_stb || core_ack)
      $fatal(1, "consecutive transaction count mismatch");
    $display("SIMPLE_AXI_SINGLE_MASK_PASS aw=2 w=2 b=2 ar=1 r=1 wb_request=3 wb_ack=3 masks=1,8 unsolicited_write=0");
    $finish;
  end
endmodule
'''


def _pinned() -> None:
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name


def test_mask_source_and_render(tmp_path: Path):
    _pinned()
    core, wrapper = render(tmp_path, True, core_override=core_text())
    assert core.read_text().count('AXI_WSTRB') >= 1
    assert wrapper.read_text().count('.ACCEPTED_HANDSHAKE_OPT_IN (1)') == 1
    assert json.loads((tmp_path / 'config/fixture.json').read_text())['interface'][
        'axi4_capability_profile'] == 'simple32-id4-onebeat-okay-v1'
    assert BENCH.count('SIMPLE_AXI_SINGLE_MASK_PASS') == 1


def test_saved_mask_receipt():
    path = ROOT / 'docs/p4a-simple-sv-single-masks-receipt-2026-12-13.json'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RECEIPT_SHA
    record = json.loads(path.read_text())
    assert record['source_pins']['internal/axi4_to_wishbone.sv'] == (
        '2be27a74afcb64d0a150ff35c9b649f64c1219aa7a92dcbbb233d0516779c5e6')
    assert record['source_pins']['main.py'] == (
        '137ef02d84920eebda5169dda189ade1c678130d137db6b9965bdc09c7cd0c19')
    assert [call['returncode'] for call in record['calls']] == [0, 0]
    assert record['config_sha256'] == '1638b248c1e9ac68a2df6ae19f30c14d209b3a4bf5a0a92b8853cae4474e18aa'
    assert record['core_sha256'] == hashlib.sha256(core_text().encode()).hexdigest()
    assert record['bench_sha256'] == 'd4b47625c38794b99442de3d0881722acf343c9397b7c36bc8081421d0fe32f8'
    assert record['calls'][-1]['stdout'].count('SIMPLE_AXI_SINGLE_MASK_PASS') == 1


def test_generated_single_masks_once(tmp_path: Path):
    test_mask_source_and_render(tmp_path / 'pure')
    memory = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert memory and int(memory.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    core, wrapper = render(tmp_path / 'run', True, core_override=core_text())
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core),
                    str(ROOT / 'internal/axi4_to_wishbone.sv')]
    receipt = {
        'source_pins': PINS,
        'config_sha256': hashlib.sha256((tmp_path / 'run/config/fixture.json').read_bytes()).hexdigest(),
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
            'time': metric.read_text().strip() if metric.exists() else '',
            'stdout': run.stdout[-6000:], 'stderr': run.stderr[-4000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        assert run.returncode == 0, receipt
    assert run.stdout.count('SIMPLE_AXI_SINGLE_MASK_PASS') == 1
    _pinned()
    if os.environ.get('P4A_SINGLE_MASK_RECEIPT'):
        Path(os.environ['P4A_SINGLE_MASK_RECEIPT']).write_text(json.dumps(receipt, indent=2) + '\n')
