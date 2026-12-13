"""Finite opted-in SV reset probe after completed write and read responses."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4lite_to_wishbone.sv"
ADAPTER_SHA256 = "0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238"

BENCH = r"""
module tb;
  logic ACLK = 0, ARESETN = 0;
  logic [31:0] AWADDR = 0, WDATA = 0, ARADDR = 0, wb_dat_i = 0;
  logic [2:0] AWPROT = 0, ARPROT = 0;
  logic [3:0] WSTRB = 0;
  logic AWVALID = 0, WVALID = 0, BREADY = 0, ARVALID = 0, RREADY = 0;
  logic AWREADY, WREADY, BVALID, ARREADY, RVALID;
  logic [1:0] BRESP, RRESP;
  logic [31:0] RDATA, wb_adr_o, wb_dat_o;
  logic [3:0] wb_sel_o;
  logic wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i = 0, wb_err_i = 0;
  int aw_count = 0, w_count = 0, ar_count = 0, b_count = 0, r_count = 0;
  int request_count = 0, ack_count = 0, samples = 0;
  logic [68:0] held_request;

  AXI4Lite_to_Wishbone #(.DECOUPLED_WRITE_OPT_IN(1)) dut (
    .ACLK(ACLK), .ARESETN(ARESETN),
    .AWADDR(AWADDR), .AWPROT(AWPROT), .AWVALID(AWVALID), .AWREADY(AWREADY),
    .WDATA(WDATA), .WSTRB(WSTRB), .WVALID(WVALID), .WREADY(WREADY),
    .BRESP(BRESP), .BVALID(BVALID), .BREADY(BREADY),
    .ARADDR(ARADDR), .ARPROT(ARPROT), .ARVALID(ARVALID), .ARREADY(ARREADY),
    .RDATA(RDATA), .RRESP(RRESP), .RVALID(RVALID), .RREADY(RREADY),
    .wb_adr_o(wb_adr_o), .wb_dat_o(wb_dat_o), .wb_we_o(wb_we_o),
    .wb_stb_o(wb_stb_o), .wb_cyc_o(wb_cyc_o), .wb_sel_o(wb_sel_o),
    .wb_dat_i(wb_dat_i), .wb_ack_i(wb_ack_i), .wb_err_i(wb_err_i)
  );

  always @(posedge ACLK) if (ARESETN) begin
    if (AWVALID && AWREADY) aw_count++;
    if (WVALID && WREADY) w_count++;
    if (ARVALID && ARREADY) ar_count++;
    if (BVALID && BREADY) b_count++;
    if (RVALID && RREADY) r_count++;
    if (wb_ack_i) begin
      if (!(wb_cyc_o && wb_stb_o)) $fatal(1, "ACK without WB request");
      ack_count++;
      if (ack_count != request_count || ack_count > 3)
        $fatal(1, "duplicate or out-of-order WB ACK");
    end
  end

  // Independent sink: ACK only after three stable falling-edge request samples.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        case (request_count)
          1: if (!(wb_we_o && wb_adr_o == 32'h00001040 &&
                   wb_dat_o == 32'h12345678 && wb_sel_o == 4'hB &&
                   aw_count == 1 && w_count == 1 && ar_count == 0))
               $fatal(1, "first WB write source fields or handshakes incorrect");
          2: if (!(!wb_we_o && wb_adr_o == 32'h00002084 &&
                   aw_count == 1 && w_count == 1 && ar_count == 1))
               $fatal(1, "second WB read source fields or handshakes incorrect");
          3: if (!(wb_we_o && wb_adr_o == 32'h000030C8 &&
                   wb_dat_o == 32'hC0FFEE12 && wb_sel_o == 4'h5 &&
                   aw_count == 2 && w_count == 2 && ar_count == 1))
               $fatal(1, "recovery WB write source fields or handshakes incorrect");
          default: $fatal(1, "unsolicited WB request");
        endcase
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request)
        $fatal(1, "WB fields changed before ACK");
      samples++;
      if (samples > 3) $fatal(1, "WB request persisted after ACK");
      if (samples == 3) begin
        if (request_count == 2) wb_dat_i = 32'hA1B2C3D4;
        wb_ack_i = 1;
      end
    end else begin
      if (samples > 0 && samples != 3)
        $fatal(1, "WB request withdrawn before ACK");
      samples = 0;
      wb_ack_i = 0;
    end
  end

  task automatic tick;
    #5 ACLK = 1;
    #1;
    #4 ACLK = 0;
    #1;
  endtask
  task automatic check(input bit condition, input string message);
    if (!condition) $fatal(1, "%s", message);
  endtask
  initial begin
    #500 $fatal(1, "bounded watchdog");
  end
  initial begin
    tick();
    ARESETN = 1;
    tick();
    check(AWREADY && WREADY && ARREADY && !wb_cyc_o && !BVALID && !RVALID,
          "initial idle mismatch");

    AWADDR = 32'h00001040; WDATA = 32'h12345678; WSTRB = 4'hB;
    AWVALID = 1; WVALID = 1;
    tick();
    check(aw_count == 1 && w_count == 1 && request_count == 1 &&
          ack_count == 0 && wb_cyc_o && !BVALID, "write launch mismatch");
    AWVALID = 0; WVALID = 0;
    repeat (2) begin
      tick();
      check(request_count == 1 && ack_count == 0 && wb_cyc_o && !BVALID,
            "write response before ACK");
    end
    tick();
    check(request_count == 1 && ack_count == 1 && !wb_cyc_o && !wb_stb_o &&
          BVALID && BRESP == 0 && b_count == 0, "completed write response mismatch");
    repeat (3) begin
      tick();
      check(BVALID && BRESP == 0 && b_count == 0 && request_count == 1 &&
            ack_count == 1 && !wb_cyc_o, "held B response changed");
    end
    ARESETN = 0;
    #1;
    check(!BVALID && !wb_cyc_o && !wb_stb_o && b_count == 0,
          "reset failed to cancel completed B response");
    tick();
    ARESETN = 1;
    tick();
    check(!BVALID && !RVALID && !wb_cyc_o && request_count == 1 &&
          ack_count == 1 && b_count == 0 && ARREADY,
          "canceled B response reappeared or unsolicited request");

    ARADDR = 32'h00002084; ARVALID = 1;
    tick();
    check(ar_count == 1 && request_count == 2 && ack_count == 1 &&
          wb_cyc_o && !wb_we_o && !RVALID, "read launch mismatch");
    ARVALID = 0;
    repeat (2) begin
      tick();
      check(request_count == 2 && ack_count == 1 && wb_cyc_o && !RVALID,
            "read response before ACK");
    end
    tick();
    check(request_count == 2 && ack_count == 2 && !wb_cyc_o && !wb_stb_o &&
          RVALID && RRESP == 0 && RDATA == 32'hA1B2C3D4 && r_count == 0,
          "completed read response mismatch");
    repeat (3) begin
      tick();
      check(RVALID && RRESP == 0 && RDATA == 32'hA1B2C3D4 && r_count == 0 &&
            request_count == 2 && ack_count == 2 && !wb_cyc_o,
            "held R response or RDATA changed");
    end
    ARESETN = 0;
    #1;
    check(!RVALID && !wb_cyc_o && !wb_stb_o && r_count == 0,
          "reset failed to cancel completed R response");
    tick();
    ARESETN = 1;
    tick();
    check(!RVALID && !BVALID && !wb_cyc_o && request_count == 2 &&
          ack_count == 2 && r_count == 0 && AWREADY && WREADY,
          "canceled R response reappeared or unsolicited request");

    AWADDR = 32'h000030C8; WDATA = 32'hC0FFEE12; WSTRB = 4'h5;
    AWVALID = 1; WVALID = 1;
    tick();
    check(aw_count == 2 && w_count == 2 && request_count == 3 &&
          ack_count == 2 && wb_cyc_o && !BVALID, "recovery write launch mismatch");
    AWVALID = 0; WVALID = 0;
    repeat (2) begin
      tick();
      check(request_count == 3 && ack_count == 2 && wb_cyc_o && !BVALID,
            "recovery response before ACK");
    end
    tick();
    check(request_count == 3 && ack_count == 3 && BVALID && BRESP == 0 &&
          !wb_cyc_o && b_count == 0, "recovery completion mismatch");
    BREADY = 1;
    tick();
    check(!BVALID && !RVALID && !wb_cyc_o && !wb_stb_o &&
          aw_count == 2 && w_count == 2 && ar_count == 1 &&
          b_count == 1 && r_count == 0 && request_count == 3 && ack_count == 3,
          "recovery final counts mismatch");
    BREADY = 0;
    repeat (2) begin
      tick();
      check(!BVALID && !RVALID && !wb_cyc_o && !wb_stb_o &&
            request_count == 3 && ack_count == 3 && b_count == 1 && r_count == 0,
            "late response or request after recovery");
    end
    $display("HELD_RESET_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=1 r=0");
    $finish;
  end
endmodule
"""


def test_sv_decoupled_held_response_reset():
    before = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert before == ADAPTER_SHA256, f"SV adapter source pin changed before compile: {before}"
    verilator = shutil.which("verilator")
    assert verilator, "Verilator absent"
    available_kib = int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                             if line.startswith("MemAvailable:")))
    assert available_kib >= 12 * 1024 * 1024, f"MemAvailable below 12 GiB: {available_kib} KiB"
    stat = os.statvfs("/tmp")
    free_bytes = stat.f_bavail * stat.f_frsize
    assert free_bytes >= 4 * 1024**3, f"/tmp free below 4 GiB: {free_bytes} bytes"
    with tempfile.TemporaryDirectory(prefix="p4a_sv_held_response_reset_", dir="/tmp") as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        build_cmd = [verilator, "--binary", "--timing", "--top-module", "tb",
                     "--Wno-fatal", "-j", "1", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        run_cmd = [str(obj / "Vtb")]
        print(f"source_sha_before={before}")
        print(f"build_argv={build_cmd!r}")
        print(f"run_argv={run_cmd!r}")
        try:
            build = subprocess.run(["/usr/bin/time", "-v", "-o", str(work / "build.time"), *build_cmd],
                                   cwd=work, capture_output=True, text=True, timeout=120)
            print(f"build_exit={build.returncode}\nbuild_time:\n{(work / 'build.time').read_text()}")
            assert build.returncode == 0, build.stdout + build.stderr
            run = subprocess.run(["/usr/bin/time", "-v", "-o", str(work / "run.time"), *run_cmd],
                                 cwd=work, capture_output=True, text=True, timeout=10)
            print(f"run_exit={run.returncode}\nrun_time:\n{(work / 'run.time').read_text()}")
            print(f"run_stdout={run.stdout}\nrun_stderr={run.stderr}")
            assert run.returncode == 0, run.stdout + run.stderr
            assert "HELD_RESET_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=1 r=0" in run.stdout
        finally:
            scratch_bytes = sum(path.stat().st_size for path in work.rglob("*") if path.is_file())
            after = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
            print(f"scratch_bytes={scratch_bytes} source_sha_after={after}")
            assert after == before, f"SV adapter source changed after run: {after}"
