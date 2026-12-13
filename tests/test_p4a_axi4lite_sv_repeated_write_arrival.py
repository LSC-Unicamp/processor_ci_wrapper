"""One bounded opted-in SV write repeated while its first B is backpressured."""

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
  int aw_count = 0, w_count = 0, b_count = 0;
  int request_count = 0, ack_count = 0, samples = 0;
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
    if (BVALID && BREADY) b_count++;
    if (wb_ack_i) begin
      if (!(wb_cyc_o && wb_stb_o)) $fatal(1, "ACK without WB request");
      ack_count++;
    end
  end

  // Each write receives its own ACK only after three stable WB samples.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      samples = 0;
      wb_ack_i = 0;
    end else if (wb_cyc_o && wb_stb_o) begin
      if (samples == 0) begin
        request_count++;
        held_request = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
        if (request_count == 1) begin
          if (!(aw_count == 1 && w_count == 1 && b_count == 0 &&
                wb_we_o && wb_adr_o == 32'h00001040 &&
                wb_dat_o == 32'h12345678 && wb_sel_o == 4'hB))
            $fatal(1, "first write launch or captured fields incorrect");
        end else if (request_count == 2) begin
          if (!(aw_count == 2 && w_count == 2 && b_count == 1 &&
                wb_we_o && wb_adr_o == 32'h00002084 &&
                wb_dat_o == 32'hC0FFEE12 && wb_sel_o == 4'h5))
            $fatal(1, "second write launch or captured fields incorrect");
        end else $fatal(1, "duplicate WB write launch");
      end else if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_request) begin
        $fatal(1, "WB write fields changed before ACK");
      end
      samples++;
      if (samples > 3) $fatal(1, "WB request persisted after ACK");
      if (samples == 3) wb_ack_i = 1;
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
    check(AWREADY && WREADY && !BVALID && !wb_cyc_o, "not idle after reset");

    AWADDR = 32'h00001040;
    WDATA = 32'h12345678;
    WSTRB = 4'hB;
    AWVALID = 1;
    WVALID = 1;
    tick(); // first AW/W accepted, first WB sample
    check(aw_count == 1 && w_count == 1 && request_count == 1 &&
          ack_count == 0 && wb_cyc_o && wb_stb_o && !BVALID,
          "first AW/W handshake or WB launch missing");
    AWVALID = 0;
    WVALID = 0;
    AWADDR = 32'hDEADBEEF;
    WDATA = 32'hFFFFFFFF;
    WSTRB = 0;
    repeat (2) begin
      tick();
      check(ack_count == 0 && request_count == 1 && wb_cyc_o &&
            !BVALID, "first response arrived before independent ACK");
    end
    tick(); // first delayed ACK consumed
    check(ack_count == 1 && request_count == 1 && BVALID && BRESP == 0 &&
          !wb_cyc_o && !wb_stb_o && b_count == 0,
          "first write completion incorrect");

    AWADDR = 32'h00002084;
    WDATA = 32'hC0FFEE12;
    WSTRB = 4'h5;
    AWVALID = 1;
    WVALID = 1;
    repeat (4) begin
      tick(); // second write stays offered throughout B backpressure
      check(BVALID && BRESP == 0 && !AWREADY && !WREADY &&
            aw_count == 1 && w_count == 1 && b_count == 0 &&
            request_count == 1 && ack_count == 1 &&
            !wb_cyc_o && !wb_stb_o,
            "second write accepted or launched before first B consumption");
    end
    BREADY = 1;
    tick(); // first B consumed; held AW/W still waiting
    check(!BVALID && b_count == 1 && aw_count == 1 && w_count == 1 &&
          request_count == 1 && !wb_cyc_o && AWREADY && WREADY,
          "first B consumption or reopened channels incorrect");
    BREADY = 0;
    tick(); // held second AW/W accepted, second WB sample
    check(aw_count == 2 && w_count == 2 && request_count == 2 &&
          ack_count == 1 && b_count == 1 && wb_cyc_o && wb_stb_o && !BVALID,
          "held second write did not accept and launch exactly once");
    AWVALID = 0;
    WVALID = 0;
    AWADDR = 32'hDEADBEEF;
    WDATA = 32'hFFFFFFFF;
    WSTRB = 0;
    repeat (2) begin
      tick();
      check(request_count == 2 && ack_count == 1 && wb_cyc_o &&
            !BVALID, "second response arrived before its own ACK");
    end
    tick(); // second delayed ACK consumed
    check(request_count == 2 && ack_count == 2 && !wb_cyc_o &&
          !wb_stb_o && BVALID && BRESP == 0 && b_count == 1,
          "second write completion incorrect");
    repeat (3) begin
      tick();
      check(BVALID && BRESP == 0 && b_count == 1 &&
            request_count == 2 && ack_count == 2 && !wb_cyc_o,
            "second B lost under backpressure or duplicate write launched");
    end
    BREADY = 1;
    tick();
    check(!BVALID && b_count == 2 && aw_count == 2 && w_count == 2 &&
          request_count == 2 && ack_count == 2 && !wb_cyc_o,
          "duplicate or missing final AW/W, WB, ACK, or B event");
    tick(); // ensure no repeated B or WB after response consumption
    check(!BVALID && b_count == 2 && request_count == 2 && ack_count == 2 &&
          !wb_cyc_o && !wb_stb_o, "late duplicate B or WB request");
    $display("REPEATED_WRITE_PASS requests=2 acks=2 aw=2 w=2 b=2");
    $finish;
  end
endmodule
"""


def test_sv_axi4lite_optin_repeated_write_arrival():
    digest = hashlib.sha256(ADAPTER.read_bytes()).hexdigest()
    assert digest == ADAPTER_SHA256, f"SV adapter source pin changed: {digest}"
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A SV repeated-write probe unavailable: Verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_sv_repeated_write_") as directory:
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
        assert "REPEATED_WRITE_PASS requests=2 acks=2 aw=2 w=2 b=2" in run.stdout
        scratch_bytes = sum(path.stat().st_size for path in work.rglob("*") if path.is_file())
        print(f"scratch_bytes_before_cleanup={scratch_bytes}")
