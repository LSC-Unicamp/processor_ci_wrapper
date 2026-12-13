"""Bounded SV AXI4-Lite opt-in partial-write and pending-write reset probe."""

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
  logic late_ack_enable = 0;

  int scenario;
  int aw_count = 0, w_count = 0, request_count = 0;
  int qualified_ack_count = 0, late_ack_count = 0, b_count = 0;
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

  // Counts AXI handshakes and distinguishes a qualified response from an
  // unsolicited old-slave ACK after the outstanding write is canceled.
  always @(posedge ACLK) begin
    if (ARESETN) begin
      if (AWVALID && AWREADY) aw_count++;
      if (WVALID && WREADY) w_count++;
      if (wb_ack_i) begin
        if (wb_cyc_o && wb_stb_o) begin
          if (!wb_we_o) $fatal(1, "qualified ACK was not a write");
          qualified_ack_count++;
        end else late_ack_count++;
      end
      if (BVALID && BREADY) b_count++;
    end
  end

  // The independent sink ACKs after two stable falling-edge request samples.
  // late_ack_enable models the canceled request's stale response.
  always @(negedge ACLK) begin
    if (late_ack_enable) begin
      samples = 0;
      wb_ack_i = 1;
    end else if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (!wb_we_o) $fatal(1, "unexpected WB read");
      if (samples == 0) begin
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        request_count++;
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request) begin
        $fatal(1, "WB fields changed while awaiting ACK");
      end
      samples++;
      if (samples > 2) $fatal(1, "WB request persisted after ACK");
      if (samples == 2) wb_ack_i = 1;
    end else begin
      if (samples > 0 && samples != 2)
        $fatal(1, "WB request withdrawn without reset before ACK");
      samples = 0;
      wb_ack_i = 0;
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
    #220 $fatal(1, "bounded watchdog");
  end

  initial begin
    int expected_requests;
    logic [31:0] expected_addr, expected_data;
    logic [3:0] expected_sel;
    if (!$value$plusargs("SCENARIO=%d", scenario) || !(scenario inside {1, 2}))
      $fatal(1, "SCENARIO must be 1 (partial channels) or 2 (pending WB)");
    tick(); // initial reset
    ARESETN = 1;
    tick(); // idle
    check(AWREADY && WREADY && !wb_cyc_o && !BVALID,
          "adapter not idle after initial reset");

    if (scenario == 1) begin
      AWADDR = 32'h00001000;
      AWVALID = 1;
      tick(); // AW-only capture
      check(aw_count == 1 && w_count == 0 && !AWREADY && WREADY &&
            !wb_cyc_o && !BVALID, "AW-only capture mismatch");
      AWVALID = 0;
      ARESETN = 0;
      #1;
      check(!wb_cyc_o && !BVALID, "AW-only reset leaked response");
      tick();
      ARESETN = 1;
      #1;
      check(AWREADY && WREADY, "AW-only reset did not clear pending state");

      WDATA = 32'h11111111;
      WSTRB = 4'b0001;
      WVALID = 1;
      tick(); // W-only capture after AW reset
      check(aw_count == 1 && w_count == 1 && AWREADY && !WREADY &&
            !wb_cyc_o && !BVALID, "W-only capture or phantom write");
      WVALID = 0;
      ARESETN = 0;
      #1;
      check(!wb_cyc_o && !BVALID, "W-only reset leaked response");
      tick();
      ARESETN = 1;
      #1;
      check(AWREADY && WREADY && request_count == 0 &&
            qualified_ack_count == 0, "partial write survived reset");
      expected_requests = 1;
      expected_addr = 32'h00002000;
      expected_data = 32'ha1b2c3d4;
      expected_sel = 4'b1010;
    end else begin
      AWADDR = 32'h00003000;
      WDATA = 32'h01234567;
      WSTRB = 4'b0011;
      AWVALID = 1;
      WVALID = 1;
      tick(); // write launched; first sink sample
      #1; // settle the falling-edge sink's request_count update
      check(request_count == 1 && wb_cyc_o && wb_stb_o && !BVALID &&
            qualified_ack_count == 0, "old write not pending before reset");
      AWVALID = 0;
      WVALID = 0;
      ARESETN = 0;
      late_ack_enable = 1;
      #1;
      check(!wb_cyc_o && !wb_stb_o && !BVALID,
            "reset did not cancel pending WB write");
      tick(); // reset held, late ACK asserted by old sink
      ARESETN = 1;
      tick(); // unsolicited ACK while idle
      check(!wb_cyc_o && !BVALID && qualified_ack_count == 0 &&
            late_ack_count == 1, "late ACK produced a response");
      #1; // deassert after the falling-edge sink has completed its update
      late_ack_enable = 0;
      tick(); // drain stale ACK at the rising edge
      tick(); // ACK low at the rising edge
      if (wb_cyc_o || BVALID || qualified_ack_count != 0 || late_ack_count != 2)
        $fatal(1, "canceled write leaked completion: cyc=%b bvalid=%b qualified=%0d late=%0d",
               wb_cyc_o, BVALID, qualified_ack_count, late_ack_count);
      expected_requests = 2;
      expected_addr = 32'h00004000;
      expected_data = 32'h89abcdef;
      expected_sel = 4'b1100;
    end

    // Distinct fresh transaction after either reset path.
    AWADDR = expected_addr;
    WDATA = expected_data;
    WSTRB = expected_sel;
    AWVALID = 1;
    WVALID = 1;
    tick(); // capture both channels and launch request
    #1; // settle the falling-edge sink's request_count update
    check(aw_count == 2 && w_count == 2 &&
          request_count == expected_requests && wb_cyc_o && wb_stb_o && wb_we_o &&
          wb_adr_o == expected_addr && wb_dat_o == expected_data &&
          wb_sel_o == expected_sel, "fresh WB request or handshake mismatch");
    AWVALID = 0;
    WVALID = 0;
    tick(); // second sink sample raises ACK after this rising edge
    check(qualified_ack_count == 0 && !BVALID && wb_cyc_o,
          "fresh write completed before ACK edge");
    tick(); // ACK consumed
    check(qualified_ack_count == 1 && !wb_cyc_o && !wb_stb_o &&
          BVALID && BRESP == 2'b00, "fresh write completion mismatch");
    tick(); // BREADY low
    check(BVALID && b_count == 0 && qualified_ack_count == 1,
          "fresh response lost under backpressure");
    BREADY = 1;
    tick(); // consume once
    check(!BVALID && b_count == 1 && qualified_ack_count == 1 &&
          request_count == expected_requests && aw_count == 2 && w_count == 2,
          "fresh response duplicated or lost");
    $display("RESET_PASS scenario=%0d", scenario);
    $finish;
  end
endmodule
"""


def test_sv_decoupled_reset_cancellation():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"SV adapter source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A SV reset probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_sv_reset_") as directory:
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
            assert f"RESET_PASS scenario={scenario}" in run.stdout, run.stdout
