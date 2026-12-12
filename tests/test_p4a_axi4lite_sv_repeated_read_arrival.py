"""Bounded opted-in SV reads repeated across response backpressure."""

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4lite_to_wishbone.sv"
ADAPTER_SHA256 = "b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a"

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
  int ar_count = 0, r_count = 0, request_count = 0, ack_count = 0;
  int samples = 0;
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
    if (ARVALID && ARREADY) ar_count++;
    if (RVALID && RREADY) r_count++;
    if (AWVALID && AWREADY || WVALID && WREADY || BVALID)
      $fatal(1, "unexpected write activity");
    if (wb_ack_i) begin
      if (!(wb_cyc_o && wb_stb_o && !wb_we_o))
        $fatal(1, "ACK without qualified read request");
      ack_count++;
      if (ack_count > 2) $fatal(1, "duplicate ACK");
    end
  end

  // Independent sink: an ACK follows three stable falling-edge samples.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        if (request_count == 1) begin
          if (!(ar_count == 1 && r_count == 0 && !wb_we_o &&
                wb_adr_o == 32'h00001040))
            $fatal(1, "first read launch incorrect");
        end else if (request_count == 2) begin
          if (!(ar_count == 2 && r_count == 1 && ack_count == 1 &&
                !wb_we_o && wb_adr_o == 32'h00002084))
            $fatal(1, "second read launch incorrect");
        end else $fatal(1, "duplicate WB read launch");
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request)
        $fatal(1, "WB fields changed before ACK");
      samples++;
      if (samples > 3) $fatal(1, "WB request persisted after ACK");
      if (samples == 3) begin
        wb_dat_i = request_count == 1 ? 32'hC0FFEE12 : 32'hA1B2C3D4;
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
    #350 $fatal(1, "bounded watchdog");
  end

  initial begin
    tick(); // reset
    ARESETN = 1;
    tick(); // idle
    check(ARREADY && !RVALID && !wb_cyc_o, "not idle after reset");

    ARADDR = 32'h00001040;
    ARVALID = 1;
    tick(); // first AR accepted and first WB sample
    check(ar_count == 1 && request_count == 1 && ack_count == 0 &&
          wb_cyc_o && wb_stb_o && !wb_we_o && !RVALID,
          "first AR handshake or WB launch missing");
    ARVALID = 0;
    ARADDR = 32'hDEADBEEF;
    repeat (2) begin
      tick();
      check(ar_count == 1 && request_count == 1 && ack_count == 0 &&
            wb_cyc_o && !RVALID, "first response before independent ACK");
    end
    tick(); // first delayed ACK consumed
    check(ar_count == 1 && request_count == 1 && ack_count == 1 &&
          !wb_cyc_o && !wb_stb_o && RVALID && RRESP == 0 &&
          RDATA == 32'hC0FFEE12 && r_count == 0,
          "first read completion incorrect");

    ARADDR = 32'h00002084;
    ARVALID = 1;
    repeat (4) begin
      tick(); // distinct second AR stays offered during R backpressure
      check(!ARREADY && RVALID && RRESP == 0 &&
            RDATA == 32'hC0FFEE12 && ar_count == 1 && r_count == 0 &&
            request_count == 1 && ack_count == 1 &&
            !wb_cyc_o && !wb_stb_o,
            "second AR accepted or launched before first R consumption");
    end
    RREADY = 1;
    tick(); // first R consumed; second AR still waiting
    check(!RVALID && r_count == 1 && ar_count == 1 &&
          request_count == 1 && ack_count == 1 && ARREADY && !wb_cyc_o,
          "first R consumption or reopened AR channel incorrect");
    RREADY = 0;
    tick(); // held second AR accepted and second WB sample
    check(ar_count == 2 && r_count == 1 && request_count == 2 &&
          ack_count == 1 && wb_cyc_o && wb_stb_o && !wb_we_o &&
          wb_adr_o == 32'h00002084 && !RVALID,
          "held second AR did not accept and launch once");
    ARVALID = 0;
    ARADDR = 32'hDEADBEEF;
    repeat (2) begin
      tick();
      check(ar_count == 2 && request_count == 2 && ack_count == 1 &&
            wb_cyc_o && !RVALID, "second response before its own ACK");
    end
    tick(); // second delayed ACK consumed
    check(ar_count == 2 && request_count == 2 && ack_count == 2 &&
          !wb_cyc_o && !wb_stb_o && RVALID && RRESP == 0 &&
          RDATA == 32'hA1B2C3D4 && r_count == 1,
          "second read completion incorrect");
    repeat (3) begin
      tick();
      check(RVALID && RRESP == 0 && RDATA == 32'hA1B2C3D4 &&
            r_count == 1 && ar_count == 2 && request_count == 2 &&
            ack_count == 2 && !wb_cyc_o,
            "second R lost under backpressure or duplicate read launched");
    end
    RREADY = 1;
    tick();
    check(!RVALID && ar_count == 2 && r_count == 2 &&
          request_count == 2 && ack_count == 2 && !wb_cyc_o,
          "duplicate or missing final AR, WB, ACK, or R event");
    tick();
    check(!RVALID && ar_count == 2 && r_count == 2 &&
          request_count == 2 && ack_count == 2 && !wb_cyc_o && !wb_stb_o,
          "late duplicate R or WB request");
    $display("REPEATED_READ_PASS requests=2 acks=2 ar=2 r=2");
    $finish;
  end
endmodule
"""


def test_sv_axi4lite_optin_repeated_read_arrival():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"SV adapter source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A SV repeated-read probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(
        prefix="p4a_axi4lite_sv_repeated_read_", dir=os.environ.get("P4A_BUILD_ROOT")
    ) as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        command = [verilator, "--binary", "--timing", "-j", "1", "--top-module", "tb",
                   "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        run = subprocess.run([str(obj / "Vtb")], cwd=work,
                             capture_output=True, text=True, timeout=10)
        assert run.returncode == 0, run.stdout + run.stderr
        assert "REPEATED_READ_PASS requests=2 acks=2 ar=2 r=2" in run.stdout
        scratch_bytes = sum(path.stat().st_size for path in work.rglob("*") if path.is_file())
        print(f"scratch_bytes_before_cleanup={scratch_bytes}")
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
