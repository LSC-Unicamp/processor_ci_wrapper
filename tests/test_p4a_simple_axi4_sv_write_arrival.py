"""Bounded same-cycle control and split AW/W check for simple SV AXI4."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/axi4_to_wishbone.sv"
ADAPTER_SHA256 = "38a177241810e0a5bf231b3128834aff6315f396408e19fd1c350730c431255d"

BENCH = r"""
module tb;
  logic clk = 0, rst_n = 0;
  logic AXI_AWVALID = 0, AXI_WVALID = 0, AXI_BREADY = 0;
  logic AXI_AWREADY, AXI_WREADY, AXI_BVALID, AXI_ARREADY, AXI_RVALID;
  logic [3:0] AXI_BID, AXI_RID;
  logic [1:0] AXI_BRESP, AXI_RRESP;
  logic [31:0] AXI_RDATA, WB_ADDR, WB_WDATA;
  logic [3:0] WB_SEL;
  logic WB_CYC, WB_STB, WB_WE, WB_ACK = 0;
  int request_count = 0, ack_count = 0, samples = 0;
  logic [68:0] held_request;

  axi4_to_wishbone_simple dut (
    .clk(clk), .rst_n(rst_n),
    .AXI_AWID(4'h5), .AXI_AWADDR(32'h00001000),
    .AXI_AWVALID(AXI_AWVALID), .AXI_AWREADY(AXI_AWREADY),
    .AXI_WDATA(32'hA1B2C3D4), .AXI_WSTRB(4'hD),
    .AXI_WVALID(AXI_WVALID), .AXI_WREADY(AXI_WREADY),
    .AXI_BID(AXI_BID), .AXI_BRESP(AXI_BRESP),
    .AXI_BVALID(AXI_BVALID), .AXI_BREADY(AXI_BREADY),
    .AXI_ARID(4'b0), .AXI_ARADDR(32'b0),
    .AXI_ARVALID(1'b0), .AXI_ARREADY(AXI_ARREADY),
    .AXI_RID(AXI_RID), .AXI_RDATA(AXI_RDATA),
    .AXI_RRESP(AXI_RRESP), .AXI_RVALID(AXI_RVALID),
    .AXI_RREADY(1'b0),
    .WB_CYC(WB_CYC), .WB_STB(WB_STB), .WB_WE(WB_WE),
    .WB_ADDR(WB_ADDR), .WB_WDATA(WB_WDATA), .WB_SEL(WB_SEL),
    .WB_RDATA(32'b0), .WB_ACK(WB_ACK)
  );

  always @(posedge clk) if (rst_n && WB_ACK) begin
    if (!(WB_CYC && WB_STB && WB_WE))
      $fatal(1, "ACK without qualified write request");
    ack_count++;
  end

  // The independent sink will ACK any observed request after two stable
  // falling-edge samples. The split case must not reach this sink at all.
  always @(negedge clk) begin
    if (!rst_n) begin
      samples = 0;
      WB_ACK = 0;
    end else if (WB_CYC && WB_STB) begin
      if (samples == 0) begin
        held_request = {WB_ADDR, WB_WE, WB_WDATA, WB_SEL};
        if (!(WB_WE && WB_ADDR == 32'h00001000 &&
              WB_WDATA == 32'hA1B2C3D4 && WB_SEL == 4'hD))
          $fatal(1, "WB write fields mismatch");
        request_count++;
      end else if ({WB_ADDR, WB_WE, WB_WDATA, WB_SEL} !== held_request) begin
        $fatal(1, "WB request changed before ACK");
      end
      samples++;
      if (samples > 2) $fatal(1, "WB request persisted after ACK");
      if (samples == 2) WB_ACK = 1;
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
    tick(); // reset
    rst_n = 1;
    if ($test$plusargs("split_aw_w")) begin
      AXI_AWVALID = 1;
      tick(); // AW without W
      check(request_count == 0 && ack_count == 0 && !WB_CYC && !AXI_BVALID,
            "AW-only unexpectedly launched write");
      AXI_AWVALID = 0;
      AXI_WVALID = 1;
      tick(); // W without AW
      check(request_count == 0 && ack_count == 0 && !WB_CYC && !AXI_BVALID,
            "separate W unexpectedly launched write");
      AXI_WVALID = 0;
      repeat (4) tick();
      check(request_count == 0 && ack_count == 0 && !WB_CYC &&
            !AXI_BVALID && !AXI_AWREADY && !AXI_WREADY,
            "split arrival produced a request or response");
      $display("SV_SIMPLE_AXI_SPLIT_UNSUPPORTED requests=0 acks=0 bvalid=0");
    end else begin
      AXI_AWVALID = 1;
      AXI_WVALID = 1;
      tick(); // both valid together; request reaches sink
      check(request_count == 1 && WB_CYC && WB_STB && WB_WE,
            "same-cycle control did not issue write");
      AXI_AWVALID = 0;
      AXI_WVALID = 0;
      tick(); // second sink sample supplies ACK
      check(ack_count == 0 && !AXI_BVALID, "response before ACK");
      tick(); // ACK consumed
      check(request_count == 1 && ack_count == 1 && !WB_CYC &&
            AXI_BVALID && AXI_BID == 4'h5 && AXI_BRESP == 2'b00,
            "same-cycle control response mismatch");
      tick(); // BREADY low
      check(AXI_BVALID && ack_count == 1,
            "control B response lost under backpressure");
      AXI_BREADY = 1;
      tick(); // response consumed
      check(!AXI_BVALID && request_count == 1 && ack_count == 1,
            "control response did not retire once");
      $display("SV_SIMPLE_AXI_SAME_CYCLE_PASS requests=1 acks=1 bid=5");
    end
    $finish;
  end
endmodule
"""


def test_sv_simple_axi4_same_cycle_control_and_split_arrival():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"simple SV AXI4 source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A simple SV AXI4 probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_simple_axi4_sv_arrival_") as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        command = [verilator, "--binary", "--timing", "--top-module", "tb",
                   "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        for option, marker in (
            (None, "SV_SIMPLE_AXI_SAME_CYCLE_PASS requests=1 acks=1 bid=5"),
            ("+split_aw_w", "SV_SIMPLE_AXI_SPLIT_UNSUPPORTED requests=0 acks=0 bvalid=0"),
        ):
            argv = [str(obj / "Vtb")] + ([option] if option else [])
            run = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=10)
            assert run.returncode == 0, run.stdout + run.stderr
            assert marker in run.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
