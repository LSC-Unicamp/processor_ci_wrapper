"""Bounded 64-bit AXI4-Lite opt-in write-mask and readback probe."""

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
  logic [31:0] AWADDR = 0, ARADDR = 0, wb_adr_o;
  logic [63:0] WDATA = 0, RDATA, wb_dat_o, wb_dat_i = 0;
  logic [7:0] WSTRB = 0, wb_sel_o;
  logic [2:0] AWPROT = 0, ARPROT = 0;
  logic AWVALID = 0, WVALID = 0, BREADY = 0, ARVALID = 0, RREADY = 0;
  logic AWREADY, WREADY, BVALID, ARREADY, RVALID;
  logic [1:0] BRESP, RRESP;
  logic wb_we_o, wb_stb_o, wb_cyc_o, wb_ack_i = 0, wb_err_i = 0;

  localparam logic [63:0] INITIAL_WORD = 64'h1122334455667788;
  localparam logic [63:0] WRITE_WORD = 64'hAABBCCDDEEFF0011;
  localparam logic [63:0] EXPECTED_WORD = 64'hAA22CC4455FF7711;
  localparam logic [7:0] WRITE_MASK = 8'hA5;
  logic [63:0] stored_word = INITIAL_WORD;
  int aw_count = 0, w_count = 0, ar_count = 0;
  int request_count = 0, ack_count = 0, b_count = 0, r_count = 0;
  int samples = 0;
  logic [104:0] held_request;

  AXI4Lite_to_Wishbone #(
    .ADDR_WIDTH(32), .DATA_WIDTH(64), .DECOUPLED_WRITE_OPT_IN(1)
  ) dut (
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
      if (!(wb_cyc_o && wb_stb_o)) $fatal(1, "ACK without request");
      ack_count++;
    end
    if (BVALID && BREADY) b_count++;
    if (RVALID && RREADY) r_count++;
  end

  // Independent one-word slave. It ACKs only after two stable falling-edge
  // request samples, then applies each selected byte lane at the WB boundary.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
      stored_word = INITIAL_WORD;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        if (wb_adr_o !== 32'h00001000) $fatal(1, "WB byte address mismatch");
        if (wb_we_o) begin
          if (!(aw_count == 1 && w_count == 1 && ar_count == 0))
            $fatal(1, "write launched before AW and W handshakes");
          if (wb_dat_o !== WRITE_WORD || wb_sel_o !== WRITE_MASK)
            $fatal(1, "64-bit write data or eight-bit lane mask mismatch");
        end else if (!(ar_count == 1 && request_count == 2)) begin
          $fatal(1, "read launched without AR handshake or after duplicate request");
        end
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request) begin
        $fatal(1, "WB request changed before delayed ACK");
      end
      samples++;
      if (samples > 2) $fatal(1, "WB request persisted after ACK");
      if (samples == 2) begin
        if (wb_we_o) begin
          for (int lane = 0; lane < 8; lane++)
            if (wb_sel_o[lane]) stored_word[lane*8 +: 8] = wb_dat_o[lane*8 +: 8];
        end else wb_dat_i = stored_word;
        wb_ack_i = 1;
      end
    end else begin
      if (samples > 0 && samples != 2)
        $fatal(1, "WB request withdrawn before delayed ACK");
      samples = 0;
      wb_ack_i = 0;
    end
  end

  task automatic tick;
    #5 ACLK = 1;
    #1;
    #4 ACLK = 0;
    #1; // settle the falling-edge sink before assertions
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

    // Capture AW alone. Changing the address after this handshake must not
    // affect the later 64-bit WB write.
    AWADDR = 32'h00001000;
    AWVALID = 1;
    tick();
    check(aw_count == 1 && w_count == 0 && request_count == 0 &&
          !wb_cyc_o && !BVALID, "early WB write before W handshake");
    AWVALID = 0;
    AWADDR = 32'hDEADBEEF;
    WDATA = WRITE_WORD;
    WSTRB = WRITE_MASK;
    WVALID = 1;
    tick(); // W accepted; first WB sink sample
    check(aw_count == 1 && w_count == 1 && request_count == 1 &&
          wb_cyc_o && wb_stb_o && wb_we_o &&
          wb_adr_o == 32'h00001000 && wb_dat_o == WRITE_WORD &&
          wb_sel_o == WRITE_MASK && !BVALID,
          "64-bit captured write fields mismatch");
    WVALID = 0;
    WDATA = 64'hFFFFFFFFFFFFFFFF;
    WSTRB = 0;
    tick(); // second WB sample supplies ACK after this rising edge
    check(ack_count == 0 && !BVALID && wb_cyc_o,
          "write response before ACK edge");
    tick(); // ACK consumed
    check(ack_count == 1 && request_count == 1 &&
          !wb_cyc_o && BVALID && BRESP == 2'b00 &&
          stored_word == EXPECTED_WORD,
          "masked write or B response mismatch");
    tick();
    tick(); // BREADY low for two additional rising edges
    check(BVALID && b_count == 0 && ack_count == 1,
          "B response lost under backpressure");
    BREADY = 1;
    tick();
    check(!BVALID && b_count == 1 && ack_count == 1,
          "B response not consumed once");
    BREADY = 0;

    ARADDR = 32'h00001000;
    ARVALID = 1;
    tick(); // AR accepted; first WB read sample
    check(ar_count == 1 && request_count == 2 &&
          wb_cyc_o && wb_stb_o && !wb_we_o &&
          wb_adr_o == 32'h00001000 && !RVALID,
          "64-bit read request mismatch");
    ARVALID = 0;
    ARADDR = 32'hDEADBEEF;
    tick(); // second WB sample supplies read data and ACK
    check(ack_count == 1 && !RVALID && wb_cyc_o,
          "read response before ACK edge");
    tick(); // ACK consumed
    check(ack_count == 2 && request_count == 2 &&
          !wb_cyc_o && RVALID && RRESP == 2'b00 &&
          RDATA == EXPECTED_WORD,
          "64-bit masked readback or R response mismatch");
    tick();
    tick(); // RREADY low for two additional rising edges
    check(RVALID && RDATA == EXPECTED_WORD && r_count == 0 && ack_count == 2,
          "R response lost under backpressure");
    RREADY = 1;
    tick();
    check(!RVALID && r_count == 1 &&
          aw_count == 1 && w_count == 1 && ar_count == 1 &&
          request_count == 2 && ack_count == 2,
          "duplicate or lost 64-bit transaction");
    $display("AXI64_PASS stored=%h read=%h sel=%h requests=%0d acks=%0d",
             stored_word, RDATA, WRITE_MASK, request_count, ack_count);
    $finish;
  end
endmodule
"""


def test_sv_axi4lite_optin_64bit_masked_write_read():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"SV adapter source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A 64-bit SV AXI4-Lite probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_sv_64bit_") as directory:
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
        assert "AXI64_PASS stored=aa22cc4455ff7711 read=aa22cc4455ff7711 sel=a5 requests=2 acks=2" in run.stdout
