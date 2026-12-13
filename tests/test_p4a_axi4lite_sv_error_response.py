"""Bounded SV AXI4-Lite opt-in write/read error response probe."""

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
  logic wb_we_o, wb_stb_o, wb_cyc_o;
  logic wb_ack_i = 0, wb_err_i = 0;

  int scenario;
  int aw_count = 0, w_count = 0, ar_count = 0;
  int ack_count = 0, b_count = 0, r_count = 0, request_count = 0;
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

  // AXI handshakes and qualified WB error ACKs are counted at rising edges.
  always @(posedge ACLK) begin
    if (ARESETN) begin
      if (AWVALID && AWREADY) aw_count++;
      if (WVALID && WREADY) w_count++;
      if (ARVALID && ARREADY) ar_count++;
      if (wb_ack_i) begin
        if (!(wb_cyc_o && wb_stb_o && wb_err_i))
          $fatal(1, "error ACK without qualified request");
        ack_count++;
      end
      if (BVALID && BREADY) b_count++;
      if (RVALID && RREADY) r_count++;
    end
  end

  // Independent sink ACKs only after two falling-edge samples of stable pins.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
      wb_err_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        if (scenario == 1 && !(aw_count == 1 && w_count == 1 && ar_count == 0))
          $fatal(1, "early write WB request");
        if (scenario == 2 && !(ar_count == 1 && aw_count == 0 && w_count == 0))
          $fatal(1, "early read WB request");
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request) begin
        $fatal(1, "WB request changed before error ACK");
      end
      samples++;
      if (samples > 2) $fatal(1, "WB request persisted after error ACK");
      if (samples == 2) begin
        wb_dat_i = 32'hcafebabe;
        wb_err_i = 1;
        wb_ack_i = 1;
      end
    end else begin
      if (samples > 0 && samples != 2)
        $fatal(1, "WB request withdrawn before delayed ACK");
      samples = 0;
      wb_ack_i = 0;
      wb_err_i = 0;
    end
  end

  task automatic tick;
    #5 ACLK = 1;
    #1;
    #4 ACLK = 0;
  endtask

  task automatic check(input bit condition, input string message);
    if (!condition) $fatal(1, "%s", message);
  endtask

  initial begin
    #150 $fatal(1, "bounded watchdog");
  end

  initial begin
    if (!$value$plusargs("SCENARIO=%d", scenario) || !(scenario inside {1, 2}))
      $fatal(1, "SCENARIO must be 1 (write) or 2 (read)");
    tick(); // reset
    ARESETN = 1;
    tick(); // ready
    check(AWREADY && WREADY && ARREADY && !wb_cyc_o && !BVALID && !RVALID,
          "adapter not idle after reset");

    if (scenario == 1) begin
      AWADDR = 32'h00001040;
      WDATA = 32'h12345678;
      WSTRB = 4'b1010;
      AWVALID = 1;
      WVALID = 1;
      tick(); // channels accepted, write request launched
      check(aw_count == 1 && w_count == 1 && ar_count == 0 &&
            wb_cyc_o && wb_stb_o && wb_we_o &&
            wb_adr_o == 32'h00001040 && wb_dat_o == 32'h12345678 &&
            wb_sel_o == 4'b1010 && !BVALID,
            "write capture or early response mismatch");
      AWVALID = 0;
      WVALID = 0;
      AWADDR = 32'hdeadbeef;
      WDATA = 32'hffffffff;
      WSTRB = 0;
      tick(); // second sink sample raises error ACK after this rising edge
      check(ack_count == 0 && !BVALID && wb_cyc_o,
            "write response appeared before ACK edge");
      tick(); // error ACK consumed
      check(ack_count == 1 && request_count == 1 && !wb_cyc_o && !wb_stb_o &&
            BVALID && BRESP == 2'b10, "write SLVERR mismatch");
      tick();
      tick(); // BREADY low for two edges
      check(BVALID && BRESP == 2'b10 && b_count == 0 && ack_count == 1,
            "write SLVERR lost under backpressure");
      BREADY = 1;
      tick();
      check(!BVALID && b_count == 1 && ack_count == 1 &&
            aw_count == 1 && w_count == 1 && request_count == 1,
            "write SLVERR not consumed exactly once");
    end else begin
      ARADDR = 32'h00002080;
      ARVALID = 1;
      tick(); // read request launched
      check(ar_count == 1 && aw_count == 0 && w_count == 0 &&
            wb_cyc_o && wb_stb_o && !wb_we_o &&
            wb_adr_o == 32'h00002080 && !RVALID,
            "read request fields mismatch");
      ARVALID = 0;
      ARADDR = 32'hdeadbeef;
      tick(); // second sink sample raises error ACK after this rising edge
      check(ack_count == 0 && !RVALID && wb_cyc_o,
            "read response appeared before ACK edge");
      tick(); // error ACK consumed
      check(ack_count == 1 && request_count == 1 && !wb_cyc_o && !wb_stb_o &&
            RVALID && RRESP == 2'b10 && RDATA == 32'hcafebabe,
            "read SLVERR or data mismatch");
      tick();
      tick(); // RREADY low for two edges
      check(RVALID && RRESP == 2'b10 && RDATA == 32'hcafebabe &&
            r_count == 0 && ack_count == 1,
            "read SLVERR lost under backpressure");
      RREADY = 1;
      tick();
      check(!RVALID && r_count == 1 && ack_count == 1 &&
            ar_count == 1 && request_count == 1,
            "read SLVERR not consumed exactly once");
    end
    $display("ERROR_PASS scenario=%0d", scenario);
    $finish;
  end
endmodule
"""


def test_sv_decoupled_error_responses():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"SV adapter source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A SV error-response probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_sv_error_") as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        build_cmd = [verilator, "--binary", "--timing", "--top-module", "tb",
                     "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(build_cmd, cwd=work, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        for scenario in (1, 2):
            run = subprocess.run([str(obj / "Vtb"), f"+SCENARIO={scenario}"],
                                 cwd=work, capture_output=True, text=True, timeout=10)
            assert run.returncode == 0, run.stdout + run.stderr
            assert f"ERROR_PASS scenario={scenario}" in run.stdout, run.stdout
