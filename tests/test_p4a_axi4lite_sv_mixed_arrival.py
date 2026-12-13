"""Bounded opted-in SV write/read/write arrival across response backpressure."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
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
      if (ack_count > 3 || ack_count != request_count)
        $fatal(1, "duplicate or out-of-order ACK");
    end
  end

  // Independent sink: three stable falling-edge request samples per ACK.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        case (request_count)
          1: if (!(aw_count == 1 && w_count == 1 && ar_count == 0 &&
                   wb_we_o && wb_adr_o == 32'h00001040 &&
                   wb_dat_o == 32'h12345678 && wb_sel_o == 4'hB))
               $fatal(1, "first WB write launch or fields incorrect");
          2: if (!(aw_count == 1 && w_count == 1 && ar_count == 1 &&
                   b_count == 1 && !wb_we_o &&
                   wb_adr_o == 32'h00002084 && wb_sel_o == 4'hF))
               $fatal(1, "second WB read launch or fields incorrect");
          3: if (!(aw_count == 2 && w_count == 2 && ar_count == 1 &&
                   b_count == 1 && r_count == 1 && wb_we_o &&
                   wb_adr_o == 32'h000030C8 &&
                   wb_dat_o == 32'hC0FFEE12 && wb_sel_o == 4'h5))
               $fatal(1, "third WB write launch or fields incorrect");
          default: $fatal(1, "duplicate or late WB request");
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
        $fatal(1, "WB request withdrawn before delayed ACK");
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
    tick(); // reset
    ARESETN = 1;
    tick(); // idle
    check(AWREADY && WREADY && ARREADY && !wb_cyc_o,
          "adapter not ready after reset");

    AWADDR = 32'h00001040; WDATA = 32'h12345678; WSTRB = 4'hB;
    AWVALID = 1; WVALID = 1;
    tick(); // first AW/W accepted
    check(aw_count == 1 && w_count == 1 && request_count == 1 &&
          ack_count == 0 && wb_cyc_o && !BVALID,
          "first write acceptance or WB launch missing");
    AWVALID = 0; WVALID = 0;
    repeat (2) begin
      tick();
      check(ack_count == 0 && request_count == 1 && wb_cyc_o && !BVALID,
            "first B before delayed ACK");
    end
    tick(); // first ACK consumed
    check(ack_count == 1 && BVALID && BRESP == 0 && !wb_cyc_o && b_count == 0,
          "first write completion incorrect");

    ARADDR = 32'h00002084; ARVALID = 1;
    repeat (4) begin
      tick();
      check(BVALID && BRESP == 0 && !ARREADY && ar_count == 0 &&
            b_count == 0 && request_count == 1 && ack_count == 1 &&
            !wb_cyc_o && !wb_stb_o,
            "read accepted or launched while first B held");
    end
    BREADY = 1;
    tick(); // consume B, keep AR offered
    check(!BVALID && b_count == 1 && ar_count == 0 && ARREADY &&
          request_count == 1 && !wb_cyc_o,
          "first B consumption or AR reopening incorrect");
    BREADY = 0;
    tick(); // held AR accepted
    check(ar_count == 1 && request_count == 2 && ack_count == 1 &&
          wb_cyc_o && wb_stb_o && !wb_we_o && !RVALID,
          "held read acceptance or WB launch incorrect");
    ARVALID = 0;
    repeat (2) begin
      tick();
      check(ack_count == 1 && request_count == 2 && wb_cyc_o && !RVALID,
            "read response before delayed ACK");
    end
    tick(); // read ACK consumed
    check(ack_count == 2 && RVALID && RRESP == 0 &&
          RDATA == 32'hA1B2C3D4 && !wb_cyc_o && r_count == 0,
          "read completion or first response data incorrect");

    AWADDR = 32'h000030C8; WDATA = 32'hC0FFEE12; WSTRB = 4'h5;
    AWVALID = 1; WVALID = 1;
    repeat (4) begin
      tick();
      check(RVALID && RRESP == 0 && RDATA == 32'hA1B2C3D4 &&
            !AWREADY && !WREADY && aw_count == 1 && w_count == 1 &&
            r_count == 0 && request_count == 2 && ack_count == 2 &&
            !wb_cyc_o && !wb_stb_o,
            "second write accepted or launched while R held");
    end
    RREADY = 1;
    tick(); // consume R, keep AW/W offered
    check(!RVALID && r_count == 1 && aw_count == 1 && w_count == 1 &&
          AWREADY && WREADY && request_count == 2 && !wb_cyc_o,
          "R consumption or AW/W reopening incorrect");
    RREADY = 0;
    tick(); // held second write accepted
    check(aw_count == 2 && w_count == 2 && request_count == 3 &&
          ack_count == 2 && wb_cyc_o && wb_stb_o && wb_we_o && !BVALID,
          "held second write acceptance or WB launch incorrect");
    AWVALID = 0; WVALID = 0;
    repeat (2) begin
      tick();
      check(ack_count == 2 && request_count == 3 && wb_cyc_o && !BVALID,
            "second B before delayed ACK");
    end
    tick(); // second write ACK consumed
    check(ack_count == 3 && BVALID && BRESP == 0 && !wb_cyc_o && b_count == 1,
          "second write completion incorrect");
    repeat (3) begin
      tick();
      check(BVALID && BRESP == 0 && b_count == 1 && request_count == 3 &&
            ack_count == 3 && !wb_cyc_o, "second B lost or duplicate WB request");
    end
    BREADY = 1;
    tick();
    check(!BVALID && aw_count == 2 && w_count == 2 && ar_count == 1 &&
          b_count == 2 && r_count == 1 && request_count == 3 &&
          ack_count == 3 && !wb_cyc_o, "final event counts incorrect");
    repeat (2) begin
      tick();
      check(!BVALID && !RVALID && request_count == 3 && ack_count == 3 &&
            b_count == 2 && r_count == 1 && !wb_cyc_o && !wb_stb_o,
            "late duplicate response or WB request");
    end
    $display("MIXED_ARRIVAL_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=2 r=1 read=A1B2C3D4");
    $finish;
  end
endmodule
"""


def test_sv_axi4lite_optin_mixed_arrival():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
    verilator = shutil.which("verilator")
    gnu_time = shutil.which("time")
    if verilator is None or gnu_time is None:
        pytest.fail("P4-A mixed-arrival probe requires Verilator and GNU time")
    build_root = Path(os.environ.get("P4A_BUILD_ROOT", "/tmp"))
    assert build_root.is_dir() and build_root.resolve().is_relative_to(Path("/tmp"))
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_sv_mixed_", dir=build_root) as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        command = [verilator, "--binary", "--timing", "-j", "1", "--top-module", "tb",
                   "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        print("compile_argv=" + json.dumps(command), flush=True)
        start = time.monotonic()
        build = subprocess.run([gnu_time, "-f", "peak_rss_kib=%M", *command],
                               cwd=work, capture_output=True, text=True, timeout=120)
        print(f"compile_elapsed_s={time.monotonic() - start:.3f}", flush=True)
        print(build.stderr, flush=True)
        assert build.returncode == 0, build.stdout + build.stderr
        run_command = [str(obj / "Vtb")]
        print("run_argv=" + json.dumps(run_command), flush=True)
        start = time.monotonic()
        run = subprocess.run([gnu_time, "-f", "peak_rss_kib=%M", *run_command],
                             cwd=work, capture_output=True, text=True, timeout=10)
        print(f"run_elapsed_s={time.monotonic() - start:.3f}", flush=True)
        print(run.stdout + run.stderr, flush=True)
        scratch_bytes = sum(path.stat().st_size for path in work.rglob("*") if path.is_file())
        print(f"scratch_bytes_before_cleanup={scratch_bytes}", flush=True)
        assert run.returncode == 0, run.stdout + run.stderr
        assert "MIXED_ARRIVAL_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=2 r=1 read=A1B2C3D4" in run.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
