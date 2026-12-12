"""Bounded AW-only wait with a held AR on the opted-in SV AXI4-Lite path."""

import hashlib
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
      ack_count++;
    end
    if (BVALID && BREADY) b_count++;
    if (RVALID && RREADY) r_count++;
  end

  // The independent slave ACKs each continuously held request only after
  // three falling-edge samples. It rejects a request before both write halves.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        if (request_count == 1) begin
          if (!(aw_count == 1 && w_count == 1 && ar_count == 0 &&
                wb_we_o && wb_adr_o == 32'h00001040 &&
                wb_dat_o == 32'h12345678 && wb_sel_o == 4'hB))
            $fatal(1, "early or incorrect write request");
        end else if (request_count == 2) begin
          if (!(ar_count == 1 && !wb_we_o && wb_adr_o == 32'h00002080))
            $fatal(1, "incorrect held read request");
        end else $fatal(1, "extra WB request");
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request) begin
        $fatal(1, "WB request fields changed before ACK");
      end
      samples++;
      if (samples > 3) $fatal(1, "WB request persisted after ACK");
      if (samples == 3) begin
        if (request_count == 2) wb_dat_i = 32'hC0FFEE12;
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
    #350 $fatal(1, "bounded watchdog");
  end

  initial begin
    tick(); // reset
    ARESETN = 1;
    tick(); // idle
    check(AWREADY && WREADY && ARREADY && !wb_cyc_o && !BVALID && !RVALID,
          "adapter not ready after reset");

    AWADDR = 32'h00001040;
    AWVALID = 1;
    ARADDR = 32'h00002080;
    ARVALID = 1;
    #1;
    check(!ARREADY, "ARREADY asserted while AWVALID is offered");
    tick(); // AW alone accepted, AR remains pending
    check(aw_count == 1 && w_count == 0 && ar_count == 0 &&
          !AWREADY && WREADY && !ARREADY && !wb_cyc_o && !wb_stb_o &&
          request_count == 0 && ack_count == 0 && !BVALID && !RVALID,
          "AW-only capture launched work or accepted AR");
    AWVALID = 0;
    AWADDR = 32'hDEADBEEF; // prove the captured address is used later

    repeat (5) begin
      tick();
      check(aw_count == 1 && w_count == 0 && ar_count == 0 &&
            !AWREADY && WREADY && !ARREADY && ARVALID &&
            ARADDR == 32'h00002080 && !wb_cyc_o && !wb_stb_o &&
            request_count == 0 && ack_count == 0 && !BVALID && !RVALID,
            "partial write did not hold AR without work or completion");
    end

    WDATA = 32'h12345678;
    WSTRB = 4'hB;
    WVALID = 1;
    tick(); // W accepted and first WB sample observed
    check(aw_count == 1 && w_count == 1 && ar_count == 0 &&
          request_count == 1 && ack_count == 0 && wb_cyc_o && wb_stb_o &&
          wb_we_o && wb_adr_o == 32'h00001040 &&
          wb_dat_o == 32'h12345678 && wb_sel_o == 4'hB &&
          !ARREADY && !BVALID && !RVALID,
          "W handshake or first write request mismatch");
    WVALID = 0;
    WDATA = 32'hFFFFFFFF;
    WSTRB = 0;
    repeat (2) begin
      tick(); // second and third WB samples; ACK arrives after rising edge
      check(ack_count == 0 && ar_count == 0 && !BVALID && !RVALID &&
            request_count == 1 && wb_cyc_o && wb_stb_o && !ARREADY,
            "early completion while WB ACK delayed");
    end
    tick(); // write ACK consumed
    check(ack_count == 1 && request_count == 1 && !wb_cyc_o && !wb_stb_o &&
          BVALID && BRESP == 0 && !ARREADY && ar_count == 0 && !RVALID,
          "write completion or held AR serialization mismatch");
    repeat (3) begin
      tick(); // BREADY low; ARVALID remains held
      check(BVALID && BRESP == 0 && b_count == 0 && ar_count == 0 &&
            !ARREADY && request_count == 1 && ack_count == 1 && !wb_cyc_o,
            "B backpressure lost or read accepted early");
    end
    BREADY = 1;
    tick();
    check(!BVALID && b_count == 1 && ar_count == 0 && ARREADY &&
          request_count == 1 && ack_count == 1, "B consumption mismatch");
    BREADY = 0;
    tick(); // held AR accepted; first read WB sample
    check(ar_count == 1 && request_count == 2 && wb_cyc_o && wb_stb_o &&
          !wb_we_o && wb_adr_o == 32'h00002080 && !RVALID,
          "held AR handshake or read request mismatch");
    ARVALID = 0;
    ARADDR = 32'hDEADBEEF;
    repeat (2) begin
      tick();
      check(ack_count == 1 && request_count == 2 && wb_cyc_o &&
            !RVALID && !BVALID, "read response appeared before ACK");
    end
    tick(); // read ACK consumed
    check(ack_count == 2 && request_count == 2 && !wb_cyc_o && !wb_stb_o &&
          RVALID && RRESP == 0 && RDATA == 32'hC0FFEE12,
          "read completion or data mismatch");
    repeat (3) begin
      tick();
      check(RVALID && RRESP == 0 && RDATA == 32'hC0FFEE12 &&
            r_count == 0 && ack_count == 2 && request_count == 2 && !wb_cyc_o,
            "R backpressure lost or extra request");
    end
    RREADY = 1;
    tick();
    check(!RVALID && r_count == 1 && b_count == 1 && aw_count == 1 &&
          w_count == 1 && ar_count == 1 && request_count == 2 && ack_count == 2,
          "duplicate or lost handshake or completion");
    $display("PARTIAL_AR_PASS requests=2 acks=2 aw=1 w=1 ar=1 b=1 r=1");
    $finish;
  end
endmodule
"""


def test_sv_axi4lite_optin_partial_write_holds_ar():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"SV adapter source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A SV partial-write probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_sv_partial_ar_") as directory:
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
        assert "PARTIAL_AR_PASS requests=2 acks=2 aw=1 w=1 ar=1 b=1 r=1" in run.stdout
