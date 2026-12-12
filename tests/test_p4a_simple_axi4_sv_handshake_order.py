"""Compare first WB request against pre-edge AXI handshakes in simple SV AXI4."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4_to_wishbone.sv"
ADAPTER_SHA256 = "4fc2bf8117c14e8395cb50b487951682929d3f463fd3c9fac8900405a5e0d46a"

BENCH = r"""
module tb;
  logic clk = 0, rst_n = 0;
  logic AWVALID = 0, WVALID = 0, ARVALID = 0, BREADY = 0, RREADY = 0;
  logic AWREADY, WREADY, BVALID, ARREADY, RVALID;
  logic [3:0] BID, RID;
  logic [1:0] BRESP, RRESP;
  logic [31:0] RDATA, WB_ADDR, WB_WDATA, WB_RDATA = 0;
  logic [3:0] WB_SEL;
  logic WB_CYC, WB_STB, WB_WE, WB_ACK = 0;
  int aw_count = 0, w_count = 0, ar_count = 0;
  int request_count = 0, ack_count = 0, samples = 0;
  logic [68:0] held_request;
  bit read_case;

  axi4_to_wishbone_simple dut (
    .clk(clk), .rst_n(rst_n),
    .AXI_AWID(4'h5), .AXI_AWADDR(32'h00001000),
    .AXI_AWVALID(AWVALID), .AXI_AWREADY(AWREADY),
    .AXI_WDATA(32'hA1B2C3D4), .AXI_WSTRB(4'hD),
    .AXI_WVALID(WVALID), .AXI_WREADY(WREADY),
    .AXI_BID(BID), .AXI_BRESP(BRESP),
    .AXI_BVALID(BVALID), .AXI_BREADY(BREADY),
    .AXI_ARID(4'h3), .AXI_ARADDR(32'h00002000),
    .AXI_ARVALID(ARVALID), .AXI_ARREADY(ARREADY),
    .AXI_RID(RID), .AXI_RDATA(RDATA),
    .AXI_RRESP(RRESP), .AXI_RVALID(RVALID),
    .AXI_RREADY(RREADY),
    .WB_CYC(WB_CYC), .WB_STB(WB_STB), .WB_WE(WB_WE),
    .WB_ADDR(WB_ADDR), .WB_WDATA(WB_WDATA), .WB_SEL(WB_SEL),
    .WB_RDATA(WB_RDATA), .WB_ACK(WB_ACK)
  );

  // These counts sample VALID and READY at the rising edge before any
  // nonblocking DUT READY update can affect the same edge.
  always @(posedge clk) if (rst_n) begin
    if (AWVALID && AWREADY) aw_count++;
    if (WVALID && WREADY) w_count++;
    if (ARVALID && ARREADY) ar_count++;
    if (WB_ACK) begin
      if (!(WB_CYC && WB_STB)) $fatal(1, "ACK without request");
      ack_count++;
    end
  end

  // Independent sink observes the post-edge request at the following
  // falling edge and ACKs only after two stable samples.
  always @(negedge clk) begin
    if (!rst_n) begin
      samples = 0;
      WB_ACK = 0;
    end else if (WB_CYC && WB_STB) begin
      if (samples == 0) begin
        held_request = {WB_ADDR, WB_WE, WB_WDATA, WB_SEL};
        if (read_case) begin
          if (WB_WE || WB_ADDR != 32'h00002000 || ar_count != 0)
            $fatal(1, "read request was not ahead of AR handshake");
        end else begin
          if (!WB_WE || WB_ADDR != 32'h00001000 ||
              WB_WDATA != 32'hA1B2C3D4 || WB_SEL != 4'hD ||
              aw_count != 0 || w_count != 0)
            $fatal(1, "write request was not ahead of AW/W handshakes");
        end
        request_count++;
      end else if ({WB_ADDR, WB_WE, WB_WDATA, WB_SEL} !== held_request) begin
        $fatal(1, "WB request changed before ACK");
      end
      samples++;
      if (samples > 2) $fatal(1, "WB request persisted after ACK");
      if (samples == 2) begin
        if (read_case) WB_RDATA = 32'hC0FFEE12;
        WB_ACK = 1;
      end
    end else begin
      if (samples > 0 && samples != 2)
        $fatal(1, "WB request withdrawn before ACK");
      samples = 0;
      WB_ACK = 0;
    end
  end

  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1; // settle independent sink
  endtask

  task automatic check(input bit condition, input string message);
    if (!condition) $fatal(1, "%s", message);
  endtask

  initial begin
    #100 $fatal(1, "bounded watchdog");
  end

  initial begin
    read_case = $test$plusargs("read_case");
    tick(); // reset
    rst_n = 1;
    if (read_case) ARVALID = 1;
    else begin AWVALID = 1; WVALID = 1; end
    tick(); // first WB request, before any sampled AXI handshake
    check(request_count == 1 && WB_CYC && WB_STB &&
          aw_count == 0 && w_count == 0 && ar_count == 0,
          "first WB request did not precede AXI handshake");
    tick(); // AXI READY pulse sampled; second sink sample supplies ACK
    if (read_case)
      check(ar_count == 1 && aw_count == 0 && w_count == 0 && ack_count == 0,
            "read handshake/ACK phase mismatch");
    else
      check(aw_count == 1 && w_count == 1 && ar_count == 0 && ack_count == 0,
            "write handshakes/ACK phase mismatch");
    AWVALID = 0; WVALID = 0; ARVALID = 0;
    tick(); // WB ACK consumed
    check(request_count == 1 && ack_count == 1 && !WB_CYC,
          "request did not complete once");
    if (read_case) begin
      check(RVALID && RID == 4'h3 && RDATA == 32'hC0FFEE12,
            "read response mismatch");
      RREADY = 1;
    end else begin
      check(BVALID && BID == 4'h5 && BRESP == 2'b00,
            "write response mismatch");
      BREADY = 1;
    end
    tick(); // response consumed
    check(!BVALID && !RVALID && request_count == 1 && ack_count == 1,
          "response did not retire once");
    if (read_case)
      $display("SV_SIMPLE_AXI_EARLY_READ_REQUEST first_handshakes=0 final_ar=1 requests=1 acks=1");
    else
      $display("SV_SIMPLE_AXI_EARLY_WRITE_REQUEST first_handshakes=0 final_aw=1 final_w=1 requests=1 acks=1");
    $finish;
  end
endmodule
"""


def test_sv_simple_axi4_wb_request_precedes_axi_handshake():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"simple SV AXI4 source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A simple SV AXI4 probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_simple_axi4_sv_handshake_") as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        command = [verilator, "--binary", "--timing", "--top-module", "tb",
                   "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        for option, marker in (
            (None, "SV_SIMPLE_AXI_EARLY_WRITE_REQUEST first_handshakes=0 "
             "final_aw=1 final_w=1 requests=1 acks=1"),
            ("+read_case", "SV_SIMPLE_AXI_EARLY_READ_REQUEST first_handshakes=0 "
             "final_ar=1 requests=1 acks=1"),
        ):
            argv = [str(obj / "Vtb")] + ([option] if option else [])
            run = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=10)
            assert run.returncode == 0, run.stdout + run.stderr
            assert marker in run.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
