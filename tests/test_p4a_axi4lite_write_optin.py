"""Bounded SV comparison of the frozen default and opted-in write path."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "internal/axi4lite_to_wishbone.sv"
ORIGINAL_SHA256 = "0e890b1a3fa3211b8075834c4b85b132c8d59c4d680b7f471f31131ffff5522b"
EDITED_SHA256 = "b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a"

BENCH = r"""
module tb;
  logic ACLK = 0, ARESETN = 0;
  logic [31:0] AWADDR = 0, WDATA = 0, ARADDR = 0, wb_dat_i = 32'h89abcdef;
  logic [2:0] AWPROT = 0, ARPROT = 0;
  logic [3:0] WSTRB = 0;
  logic AWVALID = 0, WVALID = 0, BREADY = 0, ARVALID = 0, RREADY = 0;
  logic AWREADY, WREADY, BVALID, ARREADY, RVALID;
  logic [1:0] BRESP, RRESP;
  logic [31:0] RDATA, wb_adr_o, wb_dat_o;
  logic [3:0] wb_sel_o;
  logic wb_we_o, wb_stb_o, wb_cyc_o;
  logic wb_ack_i = 0, wb_err_i = 0;
  int mode, waits = 0, completions = 0;
  logic pending = 0;
  logic [68:0] held;

  logic AWREADY0, WREADY0, BVALID0, ARREADY0, RVALID0;
  logic [1:0] BRESP0, RRESP0;
  logic [31:0] RDATA0, wb_adr_o0, wb_dat_o0;
  logic [3:0] wb_sel_o0;
  logic wb_we_o0, wb_stb_o0, wb_cyc_o0;
  logic AWREADY1, WREADY1, BVALID1, ARREADY1, RVALID1;
  logic [1:0] BRESP1, RRESP1;
  logic [31:0] RDATA1, wb_adr_o1, wb_dat_o1;
  logic [3:0] wb_sel_o1;
  logic wb_we_o1, wb_stb_o1, wb_cyc_o1;

  `define INPUTS .ACLK(ACLK), .ARESETN(ARESETN), .AWADDR(AWADDR), .AWPROT(AWPROT), .AWVALID(AWVALID), .WDATA(WDATA), .WSTRB(WSTRB), .WVALID(WVALID), .BREADY(BREADY), .ARADDR(ARADDR), .ARPROT(ARPROT), .ARVALID(ARVALID), .RREADY(RREADY), .wb_dat_i(wb_dat_i), .wb_ack_i(wb_ack_i), .wb_err_i(wb_err_i)
  `define OUTPUTS(N) .AWREADY(AWREADY``N), .WREADY(WREADY``N), .BRESP(BRESP``N), .BVALID(BVALID``N), .ARREADY(ARREADY``N), .RDATA(RDATA``N), .RRESP(RRESP``N), .RVALID(RVALID``N), .wb_adr_o(wb_adr_o``N), .wb_dat_o(wb_dat_o``N), .wb_we_o(wb_we_o``N), .wb_stb_o(wb_stb_o``N), .wb_cyc_o(wb_cyc_o``N), .wb_sel_o(wb_sel_o``N)
  AXI4Lite_to_Wishbone #(.DECOUPLED_WRITE_OPT_IN(0)) dut0 (`INPUTS, `OUTPUTS(0));
  AXI4Lite_to_Wishbone #(.DECOUPLED_WRITE_OPT_IN(1)) dut1 (`INPUTS, `OUTPUTS(1));
  always_comb begin
    AWREADY = mode == 0 ? AWREADY0 : AWREADY1;
    WREADY = mode == 0 ? WREADY0 : WREADY1;
    BRESP = mode == 0 ? BRESP0 : BRESP1;
    BVALID = mode == 0 ? BVALID0 : BVALID1;
    ARREADY = mode == 0 ? ARREADY0 : ARREADY1;
    RDATA = mode == 0 ? RDATA0 : RDATA1;
    RRESP = mode == 0 ? RRESP0 : RRESP1;
    RVALID = mode == 0 ? RVALID0 : RVALID1;
    wb_adr_o = mode == 0 ? wb_adr_o0 : wb_adr_o1;
    wb_dat_o = mode == 0 ? wb_dat_o0 : wb_dat_o1;
    wb_we_o = mode == 0 ? wb_we_o0 : wb_we_o1;
    wb_stb_o = mode == 0 ? wb_stb_o0 : wb_stb_o1;
    wb_cyc_o = mode == 0 ? wb_cyc_o0 : wb_cyc_o1;
    wb_sel_o = mode == 0 ? wb_sel_o0 : wb_sel_o1;
  end

  always @(negedge ACLK) begin
    if (!ARESETN) begin
      pending = 0;
      waits = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (!pending) begin
        pending = 1;
        held = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        waits = 1;
      end else begin
        if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held)
          $fatal(1, "WB request changed before ACK");
        waits++;
      end
      if (waits > 2) $fatal(1, "ACK was not consumed");
      wb_ack_i = waits == 2;
    end else begin
      if (pending && !wb_ack_i) $fatal(1, "request withdrawn before ACK");
      pending = 0;
      waits = 0;
      wb_ack_i = 0;
    end
  end

  always @(posedge ACLK) begin
    if (ARESETN && wb_ack_i) begin
      if (!(pending && wb_cyc_o && wb_stb_o && waits == 2))
        $fatal(1, "ACK without stable WB request");
      completions++;
    end
  end

  task automatic tick;
    #5 ACLK = 1;
    #1;
    #4 ACLK = 0;
  endtask

  task automatic check(input bit condition, input string description);
    if (!condition) $fatal(1, "%s", description);
  endtask

  initial begin
    #500 $fatal(1, "bounded watchdog");
  end

  initial begin
    if (!$value$plusargs("MODE=%d", mode) || !(mode inside {0, 1}))
      $fatal(1, "MODE must be 0 or 1");
    tick(); // reset
    ARESETN = 1;
    tick(); // ready
    check(AWREADY && !wb_cyc_o, "request channel not ready");
    AWADDR = 32'h1040;
    AWVALID = 1;
    WDATA = 32'hdeadbeef;
    WSTRB = 4'h1;
    tick(); // AW accepted, W absent
    AWVALID = 0;
    if (mode == 0) begin
      check(wb_cyc_o && wb_stb_o && wb_we_o && wb_dat_o == 32'hdeadbeef && wb_sel_o == 1,
            "frozen default first mismatch changed");
    end else begin
      check(!wb_cyc_o && !wb_stb_o && WREADY, "early WB write before W handshake");
    end
    WDATA = 32'h12345678;
    WSTRB = 4'he;
    WVALID = 1;
    tick(); // W accepted, or default's stale request held
    WVALID = 0;
    if (mode == 0)
      check(wb_dat_o == 32'hdeadbeef && wb_sel_o == 1,
            "frozen default stale payload changed");
    else
      check(wb_cyc_o && wb_stb_o && wb_we_o && wb_adr_o == 32'h1040 &&
            wb_dat_o == 32'h12345678 && wb_sel_o == 4'he,
            "accepted W payload not captured on WB");
    tick(); // request held, or default ACK
    if (mode == 1)
      check(wb_cyc_o && wb_stb_o &&
            wb_dat_o == 32'h12345678 && wb_sel_o == 4'he,
            "WB request did not hold through delayed ACK");
    tick(); // opted-in ACK, or default response lost
    if (mode == 0) begin
      check(completions == 1 && !BVALID, "frozen default response loss changed");
      $display("DEFAULT_NEGATIVE_FIRST_MISMATCH edge=2 data=deadbeef sel=1");
      $finish;
    end
    check(completions == 1 && !wb_cyc_o && BVALID && BRESP == 0,
          "write completion or response incorrect");
    tick(); // BREADY still low
    check(BVALID && BRESP == 0 && completions == 1,
          "B response did not hold");
    BREADY = 1;
    tick(); // consume B
    check(!BVALID && completions == 1, "B response did not consume once");
    BREADY = 0;
    ARADDR = 32'h2080;
    ARVALID = 1;
    tick(); // read launch
    ARVALID = 0;
    check(wb_cyc_o && wb_stb_o && !wb_we_o && wb_adr_o == 32'h2080,
          "read request not launched");
    tick(); // read held
    check(wb_cyc_o && wb_stb_o, "read request did not hold");
    tick(); // read ACK
    check(completions == 2 && !wb_cyc_o && RVALID && RDATA == 32'h89abcdef && RRESP == 0,
          "read completion incorrect");
    tick(); // RREADY low
    check(RVALID && RDATA == 32'h89abcdef && RRESP == 0,
          "R response did not hold");
    RREADY = 1;
    tick();
    check(!RVALID && completions == 2, "R response did not consume once");
    $display("OPT_IN_PASS write=1 read=1 held_responses=1");
    $finish;
  end
endmodule
"""


def test_axi4lite_write_optin():
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == EDITED_SHA256
    verilator = shutil.which("verilator")
    if not verilator:
        pytest.fail("Verilator required for the focused SV probe")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_write_") as name:
        root = Path(name)
        bench = root / "tb.sv"
        bench.write_text(BENCH)
        obj = root / "obj"
        cmd = [verilator, "--binary", "--timing", "--top-module", "tb",
               "--Wno-fatal", "--Mdir", str(obj), str(bench), str(SOURCE)]
        build = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        for mode, marker in ((0, "DEFAULT_NEGATIVE_FIRST_MISMATCH"),
                             (1, "OPT_IN_PASS")):
            run = subprocess.run([str(obj / "Vtb"), f"+MODE={mode}"],
                                 capture_output=True, text=True, timeout=10)
            assert run.returncode == 0, run.stdout + run.stderr
            assert marker in run.stdout, run.stdout
