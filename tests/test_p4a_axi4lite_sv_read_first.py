"""One bounded read-first AXI4-Lite opt-in serialization check."""

import hashlib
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
  int aw_count = 0, w_count = 0, ar_count = 0;
  int b_count = 0, r_count = 0, request_count = 0, ack_count = 0;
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
    if (AWVALID && AWREADY) aw_count++;
    if (WVALID && WREADY) w_count++;
    if (ARVALID && ARREADY) ar_count++;
    if (wb_ack_i) begin
      if (!(wb_cyc_o && wb_stb_o)) $fatal(1, "ACK without qualified request");
      if (ack_count == 0 && wb_we_o) $fatal(1, "first ACK was not read");
      if (ack_count == 1 && !wb_we_o) $fatal(1, "second ACK was not write");
      if (ack_count > 1) $fatal(1, "extra ACK");
      ack_count++;
    end
    if (BVALID && BREADY) b_count++;
    if (RVALID && RREADY) r_count++;
  end

  // The independent sink ACKs each request only after two stable falling
  // edge samples. It checks accepted WB pins, never DUT internal state.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        if (request_count == 1) begin
          if (!(ar_count == 1 && aw_count == 0 && w_count == 0 &&
                !wb_we_o && wb_adr_o == 32'h00002000))
            $fatal(1, "first request was not read");
        end else if (request_count == 2) begin
          if (!(aw_count == 1 && w_count == 1 && wb_we_o &&
                wb_adr_o == 32'h00001000 &&
                wb_dat_o == 32'hA1B2C3D4 && wb_sel_o == 4'hD))
            $fatal(1, "second request was not captured write");
        end else $fatal(1, "extra WB request");
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request) begin
        $fatal(1, "WB fields changed before ACK");
      end
      samples++;
      if (samples > 2) $fatal(1, "WB request persisted after ACK");
      if (samples == 2) begin
        if (request_count == 1) wb_dat_i = 32'hC0FFEE12;
        wb_ack_i = 1;
      end
    end else begin
      if (samples > 0 && samples != 2)
        $fatal(1, "WB request withdrawn before ACK");
      samples = 0;
      wb_ack_i = 0;
    end
  end

  task automatic tick;
    #5 ACLK = 1;
    #1;
    #4 ACLK = 0;
    #1; // settle independent sink sampling
  endtask

  task automatic check(input bit condition, input string message);
    if (!condition) $fatal(1, "%s", message);
  endtask

  initial begin
    #180 $fatal(1, "bounded watchdog");
  end

  initial begin
    tick(); // reset
    ARESETN = 1;
    tick(); // idle
    check(AWREADY && WREADY && ARREADY && !wb_cyc_o,
          "adapter not ready after reset");

    ARADDR = 32'h00002000;
    ARVALID = 1;
    tick(); // read accepted and launched
    check(ar_count == 1 && request_count == 1 && !wb_we_o && wb_cyc_o &&
          wb_stb_o && wb_adr_o == 32'h00002000 && !RVALID,
          "read-first acceptance mismatch");
    ARVALID = 0;
    ARADDR = 32'hDEADBEEF;
    AWADDR = 32'h00001000;
    WDATA = 32'hA1B2C3D4;
    WSTRB = 4'hD;
    AWVALID = 1;
    WVALID = 1;
    #1;
    check(!AWREADY && !WREADY, "write accepted during read request");
    tick(); // read sink gives delayed ACK
    check(ack_count == 0 && aw_count == 0 && w_count == 0 && !RVALID,
          "early read response or write acceptance");
    tick(); // read ACK consumed
    check(ack_count == 1 && request_count == 1 && !wb_cyc_o &&
          RVALID && RRESP == 2'b00 && RDATA == 32'hC0FFEE12 &&
          aw_count == 0 && w_count == 0 && !AWREADY && !WREADY,
          "read completion or write serialization mismatch");
    tick();
    tick(); // RREADY held low
    check(RVALID && RDATA == 32'hC0FFEE12 && r_count == 0 &&
          aw_count == 0 && w_count == 0 && request_count == 1,
          "read response or pending write lost under backpressure");
    RREADY = 1;
    tick(); // read response consumed
    check(!RVALID && r_count == 1 && aw_count == 0 && w_count == 0 &&
          AWREADY && WREADY && request_count == 1,
          "read consumption or write readiness mismatch");
    RREADY = 0;
    tick(); // held AW/W accepted, write launched
    check(aw_count == 1 && w_count == 1 && request_count == 2 &&
          wb_cyc_o && wb_stb_o && wb_we_o && wb_adr_o == 32'h00001000 &&
          wb_dat_o == 32'hA1B2C3D4 && wb_sel_o == 4'hD,
          "held write not accepted after read response");
    AWVALID = 0;
    WVALID = 0;
    AWADDR = 32'hDEADBEEF;
    WDATA = 32'hFFFFFFFF;
    WSTRB = 0;
    tick(); // second write sample gives ACK
    check(ack_count == 1 && !BVALID, "write response before ACK");
    tick(); // write ACK consumed
    check(ack_count == 2 && request_count == 2 && !wb_cyc_o &&
          BVALID && BRESP == 2'b00, "write completion mismatch");
    tick();
    tick(); // BREADY held low
    check(BVALID && b_count == 0 && ack_count == 2,
          "B response lost under backpressure");
    BREADY = 1;
    tick();
    check(!BVALID && b_count == 1 && ar_count == 1 && aw_count == 1 &&
          w_count == 1 && request_count == 2 && ack_count == 2 && r_count == 1,
          "lost or duplicate serialized operation");
    tick();
    check(request_count == 2 && ack_count == 2 && b_count == 1 && r_count == 1,
          "late duplicate request or response");
    $display("READ_FIRST_PASS requests=%0d acks=%0d aw=%0d w=%0d ar=%0d b=%0d r=%0d",
             request_count, ack_count, aw_count, w_count, ar_count, b_count, r_count);
    $finish;
  end
endmodule
"""


def test_sv_axi4lite_optin_read_first_ordering():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"SV adapter source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A SV read-first probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_sv_read_first_") as directory:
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
        assert "READ_FIRST_PASS requests=2 acks=2 aw=1 w=1 ar=1 b=1 r=1" in run.stdout
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
