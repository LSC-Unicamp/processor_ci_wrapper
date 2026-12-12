"""One bounded simple SV AXI4 held-read response check."""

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
  logic AXI_ARVALID = 0, AXI_RREADY = 0;
  logic AXI_AWREADY, AXI_WREADY, AXI_BVALID, AXI_ARREADY, AXI_RVALID;
  logic [3:0] AXI_BID, AXI_RID;
  logic [1:0] AXI_BRESP, AXI_RRESP;
  logic [31:0] AXI_RDATA, WB_ADDR, WB_WDATA;
  logic [3:0] WB_SEL;
  logic WB_CYC, WB_STB, WB_WE, WB_ACK = 0;
  logic [31:0] WB_RDATA = 0;
  int request_count = 0, ack_count = 0, samples = 0;
  logic [31:0] held_addr;

  axi4_to_wishbone_simple dut (
    .clk(clk), .rst_n(rst_n),
    .AXI_AWID(4'b0), .AXI_AWADDR(32'b0),
    .AXI_AWVALID(1'b0), .AXI_AWREADY(AXI_AWREADY),
    .AXI_WDATA(32'b0), .AXI_WSTRB(4'b0),
    .AXI_WVALID(1'b0), .AXI_WREADY(AXI_WREADY),
    .AXI_BID(AXI_BID), .AXI_BRESP(AXI_BRESP),
    .AXI_BVALID(AXI_BVALID), .AXI_BREADY(1'b0),
    .AXI_ARID(4'h3), .AXI_ARADDR(32'h00002000),
    .AXI_ARVALID(AXI_ARVALID), .AXI_ARREADY(AXI_ARREADY),
    .AXI_RID(AXI_RID), .AXI_RDATA(AXI_RDATA),
    .AXI_RRESP(AXI_RRESP), .AXI_RVALID(AXI_RVALID),
    .AXI_RREADY(AXI_RREADY),
    .WB_CYC(WB_CYC), .WB_STB(WB_STB), .WB_WE(WB_WE),
    .WB_ADDR(WB_ADDR), .WB_WDATA(WB_WDATA), .WB_SEL(WB_SEL),
    .WB_RDATA(WB_RDATA), .WB_ACK(WB_ACK)
  );

  always @(posedge clk) if (rst_n && WB_ACK) begin
    if (!(WB_CYC && WB_STB && !WB_WE))
      $fatal(1, "ACK without qualified read request");
    ack_count++;
  end

  // Independent sink: two stable falling-edge samples before ACK. It
  // releases its read data after the WB request is withdrawn.
  always @(negedge clk) begin
    if (!rst_n) begin
      samples = 0;
      WB_ACK = 0;
    end else if (WB_CYC && WB_STB) begin
      if (samples == 0) begin
        held_addr = WB_ADDR;
        if (WB_WE || WB_ADDR != 32'h00002000)
          $fatal(1, "first WB request not selected read");
        request_count++;
      end else if (WB_WE || WB_ADDR != held_addr) begin
        $fatal(1, "read request changed before ACK");
      end
      samples++;
      if (samples > 2) $fatal(1, "request persisted after ACK");
      if (samples == 2) begin
        WB_RDATA = 32'h11223344;
        WB_ACK = 1;
      end
    end else begin
      if (samples > 0) begin
        if (samples != 2) $fatal(1, "request withdrawn before ACK");
        WB_RDATA = 32'hDEADBEEF;
      end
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
    tick(); // reset
    rst_n = 1;
    AXI_ARVALID = 1;
    tick(); // selected read reaches sink
    check(request_count == 1 && WB_CYC && WB_STB && !WB_WE &&
          WB_ADDR == 32'h00002000, "read did not reach independent sink");
    AXI_ARVALID = 0;
    tick(); // second sink sample supplies data and ACK
    check(ack_count == 0 && !AXI_RVALID, "response before ACK");
    tick(); // ACK consumed; sink releases WB data
    check(request_count == 1 && ack_count == 1 && !WB_CYC &&
          AXI_RVALID && !AXI_RREADY && AXI_RID == 4'h3 &&
          AXI_RRESP == 2'b00 && WB_RDATA == 32'hDEADBEEF &&
          AXI_RDATA == 32'h11223344,
          "SV RDATA did not retain ACK value under held response");
    tick(); // RREADY still low
    check(AXI_RVALID && AXI_RDATA == 32'h11223344 && ack_count == 1,
          "held response data or validity changed");
    AXI_RREADY = 1;
    tick(); // response consumed
    check(!AXI_RVALID && request_count == 1 && ack_count == 1,
          "response did not retire once");
    $display("SV_SIMPLE_AXI_READ_HOLD_PASS expected=0x11223344 actual=0x11223344 requests=1 acks=1");
    $finish;
  end
endmodule
"""


def test_sv_simple_axi4_read_data_stays_held_after_wb_release():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"simple SV AXI4 source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A simple SV AXI4 probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_simple_axi4_sv_read_hold_") as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        command = [verilator, "--binary", "--timing", "--top-module", "tb",
                   "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        run = subprocess.run([str(obj / "Vtb")], cwd=work,
                             capture_output=True, text=True, timeout=10)
        assert run.returncode == 0, run.stdout + run.stderr
        assert (
            "SV_SIMPLE_AXI_READ_HOLD_PASS expected=0x11223344 "
            "actual=0x11223344 requests=1 acks=1"
        ) in run.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
