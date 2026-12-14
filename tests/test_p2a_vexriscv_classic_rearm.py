"""One source-pinned same-address classic store/load endpoint run."""

import hashlib
from pathlib import Path
import shutil
import subprocess

from core import vexriscv_dual_admission as pin


ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = ROOT / 'internal/vexriscv_wb_word30_endpoint.sv'
PINS = {
    ENDPOINT: 'c47db3fb7c8fbd87c5371a1cc60b868fd81b9a5de59f208a0445b9ab2ff3a540',
    pin._SOURCE: pin._SOURCE_SHA256,
    pin._CONFIG: pin._CONFIG_SHA256,
    pin._TOOL: pin._TOOL_SHA256,
}


BENCH = r"""
module tb;
  logic clk = 0, reset = 1, sink_quiesced = 1;
  logic cyc = 0, stb = 0, we = 1;
  logic [3:0] sel = 4'hf;
  logic [29:0] adr = 30'h3c00_0400;
  logic [31:0] wdata = 32'd42, rdata;
  logic [2:0] cti = 3'b000;
  logic [1:0] bte = 2'b00;
  logic cpu_ack, cpu_err, wb_cyc, wb_stb, wb_we;
  logic [3:0] wb_sel;
  logic [31:0] wb_adr, wb_wdata;
  logic [31:0] sink_rdata = 0;
  logic sink_ack = 0, sink_err = 0;
  logic prev_request = 0;
  int requests = 0, responses = 0;

  vexriscv_wb_word30_endpoint #(.READ_ONLY(1'b0)) dut (
    .clk(clk), .reset(reset), .sink_quiesced_i(sink_quiesced),
    .cpu_cyc_i(cyc), .cpu_stb_i(stb), .cpu_we_i(we),
    .cpu_sel_i(sel), .cpu_adr_i(adr), .cpu_dat_o_i(wdata),
    .cpu_cti_i(cti), .cpu_bte_i(bte), .cpu_dat_i_o(rdata),
    .cpu_ack_o(cpu_ack), .cpu_err_o(cpu_err),
    .wb_cyc_o(wb_cyc), .wb_stb_o(wb_stb), .wb_we_o(wb_we),
    .wb_sel_o(wb_sel), .wb_adr_o(wb_adr), .wb_dat_o(wb_wdata),
    .wb_dat_i(sink_rdata), .wb_ack_i(sink_ack), .wb_err_i(sink_err)
  );

  always @(posedge clk) begin
    if (reset) begin
      prev_request <= 0;
    end else begin
      if (wb_cyc && !prev_request) requests++;
      if (cpu_ack || cpu_err) responses++;
      if (cpu_err) $fatal(1, "unexpected CPU ERR");
      prev_request <= wb_cyc;
    end
  end
  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask
  task automatic check(input bit okay, input string message);
    if (!okay) $fatal(1, "%s", message);
  endtask
  initial begin
    #1000 $fatal(1, "bounded watchdog");
  end
  initial begin
    tick(); tick(); reset = 0; tick();
    cyc = 1; stb = 1;
    tick(); check(wb_cyc && wb_stb && wb_we && wb_adr == 32'hf000_1000 &&
                  wb_sel == 4'hf && wb_wdata == 32'd42, "store launch");
    tick(); tick(); check(wb_cyc && !cpu_ack, "store not held");
    sink_ack = 1; tick(); check(cpu_ack && !cpu_err && !wb_cyc, "store ACK");
    sink_ack = 0; tick();
    repeat (3) begin
      check(!wb_cyc && !cpu_ack && !cpu_err, "identical held store duplicated");
      tick();
    end
    // Vex keeps CYC/STB and the word address high, changing only WE.
    we = 0;
    tick(); check(wb_cyc && wb_stb && !wb_we && wb_adr == 32'hf000_1000,
                  "same-address load did not launch");
    tick(); tick(); check(wb_cyc && !cpu_ack, "load not held");
    sink_rdata = 32'd42; sink_ack = 1; tick();
    check(cpu_ack && !cpu_err && rdata == 32'd42 && !wb_cyc, "load ACK/data");
    sink_ack = 0; tick();
    repeat (3) begin
      check(!wb_cyc && !cpu_ack && !cpu_err, "identical held load duplicated");
      tick();
    end
    cyc = 0; stb = 0; tick();
    check(requests == 2 && responses == 2, "request/response counts");
    $display("VEX_CLASSIC_REARM_PASS requests=%0d responses=%0d", requests, responses);
    $finish;
  end
endmodule
"""


def test_same_address_store_load_and_identical_hold(tmp_path):
    for path, expected in PINS.items():
        assert path.is_file() and not path.is_symlink()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
    assert subprocess.check_output(
        ['git', '-C', str(pin._CHECKOUT), 'rev-parse', 'HEAD'], text=True,
    ).strip() == pin._CHECKOUT_HEAD
    available = next(int(line.split()[1]) * 1024 for line in
                     Path('/proc/meminfo').read_text().splitlines()
                     if line.startswith('MemAvailable:'))
    assert available >= 12 * 1024**3
    assert shutil.disk_usage(tmp_path).free >= 4 * 1024**3
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    argv = [str(pin._TOOL), '--binary', '--timing', '-j', '1', '-Wno-fatal',
            '--top-module', 'tb', '--Mdir', str(obj), str(bench), str(ENDPOINT)]
    (tmp_path / 'compile.argv').write_text('\n'.join(argv) + '\n')
    compile_result = subprocess.run(argv, capture_output=True, text=True,
                                    timeout=120, check=False)
    (tmp_path / 'compile.stdout').write_text(compile_result.stdout)
    (tmp_path / 'compile.stderr').write_text(compile_result.stderr)
    assert compile_result.returncode == 0, compile_result.stderr
    run = subprocess.run([str(obj / 'Vtb')], capture_output=True, text=True,
                         timeout=15, check=False)
    (tmp_path / 'run.stdout').write_text(run.stdout)
    (tmp_path / 'run.stderr').write_text(run.stderr)
    assert run.returncode == 0 and '%Fatal' not in run.stdout + run.stderr, (
        run.stdout + run.stderr)
    assert 'VEX_CLASSIC_REARM_PASS requests=2 responses=2' in run.stdout
    for path, expected in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
