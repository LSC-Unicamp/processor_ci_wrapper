"""One bounded Verilator run with independently delayed Wishbone responses."""

import hashlib
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'internal/vexriscv_wb_word30_endpoint.sv'

BENCH = r"""
module tb;
  logic clk = 0, reset = 1, sink_quiesced = 1;
  logic ro_cyc = 0, ro_stb = 0, ro_we = 0;
  logic [3:0] ro_sel = 4'hf;
  logic [29:0] ro_adr = 0;
  logic [31:0] ro_wdata = 32'hxxxxxxxx, ro_rdata;
  logic [2:0] ro_cti = 0;
  logic [1:0] ro_bte = 0;
  logic ro_ack, ro_err, ro_wb_cyc, ro_wb_stb, ro_wb_we;
  logic [3:0] ro_wb_sel;
  logic [31:0] ro_wb_adr, ro_wb_wdata;
  logic [31:0] ro_sink_data = 0;
  logic ro_sink_ack = 0, ro_sink_err = 0;

  logic rw_cyc = 0, rw_stb = 0, rw_we = 0;
  logic [3:0] rw_sel = 4'hf;
  logic [29:0] rw_adr = 0;
  logic [31:0] rw_wdata = 0, rw_rdata;
  logic [2:0] rw_cti = 0;
  logic [1:0] rw_bte = 0;
  logic rw_ack, rw_err, rw_wb_cyc, rw_wb_stb, rw_wb_we;
  logic [3:0] rw_wb_sel;
  logic [31:0] rw_wb_adr, rw_wb_wdata;
  logic [31:0] rw_sink_data = 0;
  logic rw_sink_ack = 0, rw_sink_err = 0;
  logic ro_prev_req = 0, rw_prev_req = 0;
  int ro_requests = 0, ro_acks = 0, ro_errors = 0;
  int rw_requests = 0, rw_acks = 0, rw_errors = 0;

  vexriscv_wb_word30_endpoint #(.READ_ONLY(1'b1)) ro (
    .clk(clk), .reset(reset), .sink_quiesced_i(sink_quiesced),
    .cpu_cyc_i(ro_cyc), .cpu_stb_i(ro_stb), .cpu_we_i(ro_we),
    .cpu_sel_i(ro_sel), .cpu_adr_i(ro_adr), .cpu_dat_o_i(ro_wdata),
    .cpu_cti_i(ro_cti), .cpu_bte_i(ro_bte), .cpu_dat_i_o(ro_rdata),
    .cpu_ack_o(ro_ack), .cpu_err_o(ro_err),
    .wb_cyc_o(ro_wb_cyc), .wb_stb_o(ro_wb_stb), .wb_we_o(ro_wb_we),
    .wb_sel_o(ro_wb_sel), .wb_adr_o(ro_wb_adr), .wb_dat_o(ro_wb_wdata),
    .wb_dat_i(ro_sink_data), .wb_ack_i(ro_sink_ack), .wb_err_i(ro_sink_err)
  );
  vexriscv_wb_word30_endpoint #(.READ_ONLY(1'b0)) rw (
    .clk(clk), .reset(reset), .sink_quiesced_i(sink_quiesced),
    .cpu_cyc_i(rw_cyc), .cpu_stb_i(rw_stb), .cpu_we_i(rw_we),
    .cpu_sel_i(rw_sel), .cpu_adr_i(rw_adr), .cpu_dat_o_i(rw_wdata),
    .cpu_cti_i(rw_cti), .cpu_bte_i(rw_bte), .cpu_dat_i_o(rw_rdata),
    .cpu_ack_o(rw_ack), .cpu_err_o(rw_err),
    .wb_cyc_o(rw_wb_cyc), .wb_stb_o(rw_wb_stb), .wb_we_o(rw_wb_we),
    .wb_sel_o(rw_wb_sel), .wb_adr_o(rw_wb_adr), .wb_dat_o(rw_wb_wdata),
    .wb_dat_i(rw_sink_data), .wb_ack_i(rw_sink_ack), .wb_err_i(rw_sink_err)
  );

  always @(posedge clk) if (!reset) begin
    if (ro_wb_cyc && !ro_prev_req) ro_requests++;
    if (rw_wb_cyc && !rw_prev_req) rw_requests++;
    if (ro_ack) ro_acks++;
    if (ro_err) ro_errors++;
    if (rw_ack) rw_acks++;
    if (rw_err) rw_errors++;
    if (ro_ack && ro_err || rw_ack && rw_err) $fatal(1, "ACK and ERR overlap");
    ro_prev_req <= ro_wb_cyc;
    rw_prev_req <= rw_wb_cyc;
  end else begin
    ro_prev_req <= 0;
    rw_prev_req <= 0;
  end

  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask
  task automatic check(input bit good, input string message);
    if (!good) $fatal(1, "%s", message);
  endtask
  initial begin
    #1500 $fatal(1, "bounded watchdog");
  end
  initial begin
    tick(); tick(); reset = 0; tick();

    // Invalid mode is a local ERR and never launches a downstream request.
    ro_cyc = 1; ro_stb = 1; ro_bte = 2'b01;
    tick(); check(ro_err && !ro_ack && !ro_wb_cyc, "invalid BTE launched");
    tick(); ro_cyc = 0; ro_stb = 0; ro_bte = 0; tick();

    // 30-bit maximum must become FFFFFFFC, with stable delayed read fields.
    ro_cyc = 1; ro_stb = 1; ro_adr = 30'h3fff_ffff;
    ro_cti = 3'b000;
    tick();
    repeat (3) begin
      check(ro_wb_cyc && ro_wb_stb && !ro_wb_we &&
            ro_wb_adr == 32'hffff_fffc && ro_wb_sel == 4'hf &&
            ro_wb_wdata == 0 && !ro_ack, "read request not held");
      tick();
    end
    ro_sink_data = 32'hc0ff_ee12; ro_sink_ack = 1;
    tick(); check(ro_ack && !ro_err && ro_rdata == 32'hc0ff_ee12 &&
                  !ro_wb_cyc, "read ACK/data mismatch");
    ro_sink_ack = 0; tick(); ro_cyc = 0; ro_stb = 0; tick();

    // Two linear instruction beats: independent sink ACK per word.
    ro_cyc = 1; ro_stb = 1; ro_adr = 30'h100; ro_cti = 3'b010;
    tick(); check(ro_wb_cyc && ro_wb_adr == 32'h400, "burst first address");
    tick(); tick(); ro_sink_ack = 1; tick();
    check(ro_ack && !ro_err, "burst first ACK");
    ro_sink_ack = 0; tick();
    ro_adr = 30'h101; ro_cti = 3'b111;
    tick(); check(ro_wb_cyc && ro_wb_adr == 32'h404 &&
                  !ro_wb_we, "burst terminal address");
    tick(); tick(); ro_sink_ack = 1; tick();
    check(ro_ack && !ro_err, "burst terminal ACK");
    ro_sink_ack = 0; tick(); ro_cyc = 0; ro_stb = 0; tick();

    // The pinned iBus increments its burst index on ERR as well as ACK.
    // A sink ERR on CTI=010 must permit the next sequential terminal beat.
    ro_cyc = 1; ro_stb = 1; ro_adr = 30'h120; ro_cti = 3'b010;
    tick(); check(ro_wb_cyc && ro_wb_adr == 32'h480, "ERR burst first launch");
    ro_sink_err = 1; tick();
    check(ro_err && !ro_ack && !ro_wb_cyc, "continuing ERR missing");
    ro_sink_err = 0; tick();
    ro_adr = 30'h121; ro_cti = 3'b111;
    tick(); check(ro_wb_cyc && ro_wb_adr == 32'h484,
                  "next beat after continuing ERR missing");
    ro_sink_data = 32'h1234_abcd; ro_sink_ack = 1; tick();
    check(ro_ack && !ro_err && ro_rdata == 32'h1234_abcd,
          "terminal ACK after continuing ERR missing");
    ro_sink_ack = 0; tick(); ro_cyc = 0; ro_stb = 0; tick();

    // Data write keeps SEL, data and byte address; ERR excludes ACK.
    rw_cyc = 1; rw_stb = 1; rw_we = 1; rw_sel = 4'hb;
    rw_adr = 30'h101; rw_wdata = 32'h1122_3344;
    tick();
    repeat (3) begin
      check(rw_wb_cyc && rw_wb_we && rw_wb_adr == 32'h404 &&
            rw_wb_sel == 4'hb && rw_wb_wdata == 32'h1122_3344 &&
            !rw_ack && !rw_err, "data write not held");
      tick();
    end
    rw_sink_err = 1; tick();
    check(rw_err && !rw_ack && !rw_wb_cyc, "data ERR mismatch");
    rw_sink_err = 0; tick(); rw_cyc = 0; rw_stb = 0; tick();

    // Unknown CTI rejects before any new downstream request.
    rw_cyc = 1; rw_stb = 1; rw_we = 0; rw_cti = 3'b001;
    tick(); check(rw_err && !rw_wb_cyc, "invalid CTI launched");
    tick(); rw_cyc = 0; rw_stb = 0; rw_cti = 0; tick();

    // Reset cancels a pending request. An unreset sink's late response is
    // drained while a new CPU request waits; it cannot complete that request.
    rw_cyc = 1; rw_stb = 1; rw_adr = 30'h80;
    tick(); check(rw_wb_cyc && rw_wb_adr == 32'h200, "pre-reset launch");
    sink_quiesced = 0; reset = 1; tick();
    check(!rw_wb_cyc && !rw_ack && !rw_err, "reset failed to cancel");
    reset = 0; rw_adr = 30'h81;
    tick(); tick(); check(!rw_wb_cyc && !rw_ack && !rw_err,
                         "new request before late response drain");
    rw_sink_ack = 1; tick(); check(!rw_ack && !rw_err && !rw_wb_cyc,
                                  "late response attributed to new request");
    rw_sink_ack = 0; tick(); tick();
    check(rw_wb_cyc && rw_wb_adr == 32'h204, "post-drain request missing");
    rw_sink_data = 32'ha1b2_c3d4; tick(); rw_sink_ack = 1; tick();
    check(rw_ack && !rw_err && rw_rdata == 32'ha1b2_c3d4,
          "post-drain response mismatch");
    rw_sink_ack = 0; tick(); rw_cyc = 0; rw_stb = 0; tick();

    $display("VEX_WB_WORD30_COUNTS ro_req=%0d ro_ack=%0d ro_err=%0d rw_req=%0d rw_ack=%0d rw_err=%0d",
             ro_requests, ro_acks, ro_errors, rw_requests, rw_acks, rw_errors);
    check(ro_requests == 5 && ro_acks == 4 && ro_errors == 2,
          "RO request/terminal totals");
    // The reset-aborted request is checked immediately after launch; reset
    // precedes the monitor's next rising edge, so it is not in this count.
    check(rw_requests == 2 && rw_acks == 1 && rw_errors == 2,
          "RW counted request/terminal totals");
    $display("VEX_WB_WORD30_PASS ro_req=%0d ro_ack=%0d ro_err=%0d rw_req=%0d rw_ack=%0d rw_err=%0d",
             ro_requests, ro_acks, ro_errors, rw_requests, rw_acks, rw_errors);
    $finish;
  end
endmodule
"""


def test_vexriscv_word30_endpoint(tmp_path):
    assert SOURCE.is_file() and not SOURCE.is_symlink()
    source_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    mem_available = next(int(line.split()[1]) * 1024 for line in
                         Path('/proc/meminfo').read_text().splitlines()
                         if line.startswith('MemAvailable:'))
    tmp_free = shutil.disk_usage(tmp_path).free
    assert mem_available >= 12 * 1024**3
    assert tmp_free >= 4 * 1024**3
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    compile_argv = ['/usr/bin/verilator', '--binary', '--timing', '-j', '1',
                    '-Wno-fatal', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(SOURCE)]
    compile_result = subprocess.run(compile_argv, capture_output=True, text=True,
                                    timeout=120, check=False)
    assert compile_result.returncode == 0, compile_result.stderr
    run_result = subprocess.run([str(obj / 'Vtb')], capture_output=True, text=True,
                                timeout=15, check=False)
    assert run_result.returncode == 0, run_result.stdout + run_result.stderr
    assert 'VEX_WB_WORD30_PASS ro_req=5 ro_ack=4 ro_err=2 rw_req=2 rw_ack=1 rw_err=2' in run_result.stdout
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == source_hash
