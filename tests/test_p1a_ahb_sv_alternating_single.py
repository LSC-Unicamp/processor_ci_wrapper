"""Selected SV AHB SINGLE read/write/read ordering with an independent WB sink."""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.sv"
ADAPTER_SHA = "3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d"

BENCH = r"""
module tb;
  logic HCLK = 0, HRESETn = 0;
  logic [31:0] HADDR = 0, HWDATA = 0;
  logic [1:0] HTRANS = 0;
  logic HWRITE = 0, HREADY = 0;
  logic [31:0] HRDATA, wb_adr, wb_dat_w, wb_dat_r;
  logic HREADYOUT, wb_cyc, wb_stb, wb_we;
  logic [1:0] HRESP;
  logic [3:0] wb_wstrb;
  logic wb_ack = 0;
  int request_count = 0, ack_count = 0, sample_count = 0;

  ahb_to_wishbone #(
    .HOLD_SINGLE_REQUEST(1'b1), .REQUIRE_VALID_HTRANS(1'b1)
  ) dut (
    .HCLK, .HRESETn, .HADDR, .HTRANS, .HWRITE,
    .HSIZE(3'b010), .HBURST(3'b000), .HPROT(4'b0000), .HLOCK(1'b0),
    .HWDATA, .HREADY, .HRDATA, .HREADYOUT, .HRESP,
    .wb_cyc, .wb_stb, .wb_we, .wb_wstrb, .wb_adr, .wb_dat_w,
    .wb_dat_r, .wb_ack
  );

  assign wb_dat_r = ack_count == 0 ? 32'h11223344 :
                    ack_count == 2 ? 32'h55667788 : 32'h00000000;

  // This sink is independent of the AHB master and ACKs only after two
  // checked stable samples of one Wishbone request.
  always @(negedge HCLK) begin
    if (HRESETn && wb_cyc && wb_stb) begin
      if (wb_wstrb !== 4'hf || HRESP !== 2'b00)
        $fatal(1, "WB strobe or AHB response mismatch");
      case (ack_count)
        0: if (wb_adr !== 32'h00001040 || wb_we !== 1'b0)
             $fatal(1, "first read request mismatch");
        1: if (wb_adr !== 32'h00001044 || wb_we !== 1'b1 ||
               wb_dat_w !== 32'ha1b2c3d4)
             $fatal(1, "middle write request/data mismatch");
        2: if (wb_adr !== 32'h00001048 || wb_we !== 1'b0)
             $fatal(1, "final read request mismatch");
        default: $fatal(1, "unsolicited fourth WB request");
      endcase
      if (sample_count == 0) request_count++;
      if (sample_count >= 2) $fatal(1, "duplicate held request sample");
      sample_count++;
      wb_ack = (sample_count == 2);
    end else begin
      sample_count = 0;
      wb_ack = 0;
    end
  end

  always @(posedge HCLK) begin
    if (HRESETn && wb_ack) begin
      if (!wb_cyc || !wb_stb || sample_count != 2)
        $fatal(1, "ACK without two stable WB samples");
      ack_count <= ack_count + 1;
    end
  end

  task automatic tick;
    #5 HCLK = 1;
    #1;
    HCLK = 0;
    #4;
  endtask

  task automatic issue(input logic [31:0] addr, input logic wr,
                       input logic [31:0] data);
    HADDR = addr;
    HWRITE = wr;
    HTRANS = 2'b10; // NONSEQ address phase
    HREADY = 1;
    #5 HCLK = 1; // accept address
    #1;
    // The write data phase starts after the address edge and remains stable
    // throughout the delayed response. Never mutate a stalled transfer.
    HWDATA = data;
    HTRANS = 2'b00;
    HREADY = 0;
    #1; // settle HWDATA through the adapter before sink sampling
    HCLK = 0;
    #3;
    if (HREADYOUT !== 1'b0 || wb_cyc !== 1'b1 || wb_stb !== 1'b1)
      $fatal(1, "new address did not launch a held WB request");
  endtask

  initial begin
    tick(); // reset edge
    HRESETn = 1;

    issue(32'h00001040, 1'b0, 32'h00000000);
    tick(); tick();
    if (request_count != 1 || ack_count != 1 || HREADYOUT !== 1'b1 ||
        HRDATA !== 32'h11223344)
      $fatal(1, "first read completion mismatch");

    issue(32'h00001044, 1'b1, 32'ha1b2c3d4);
    tick(); tick();
    if (request_count != 2 || ack_count != 2 || HREADYOUT !== 1'b1)
      $fatal(1, "write completion mismatch");

    issue(32'h00001048, 1'b0, 32'h00000000);
    tick(); tick();
    if (request_count != 3 || ack_count != 3 || HREADYOUT !== 1'b1 ||
        HRDATA !== 32'h55667788)
      $fatal(1, "final read completion mismatch");
    tick(); tick();
    if (request_count != 3 || ack_count != 3 || wb_cyc !== 1'b0 ||
        wb_stb !== 1'b0 || wb_ack !== 1'b0)
      $fatal(1, "unsolicited request after three completions");
    $display("P1A_AHB_SV_ALTERNATING_PASS requests=3 acks=3 reads=2 writes=1");
    $finish;
  end

  initial begin
    #200 $fatal(1, "bounded watchdog");
  end
endmodule
"""


def _mem_available_bytes():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    pytest.fail("MemAvailable unavailable for resource preflight")


def test_selected_ahb_sv_single_alternating_read_write_read():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("Verilator unavailable for AHB protocol check")
    assert _mem_available_bytes() >= 12 * 1024**3
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3

    with tempfile.TemporaryDirectory(prefix="p1a-ahb-sv-alternating-", dir="/tmp") as directory:
        work = Path(directory)
        bench = work / "tb.sv"
        bench.write_text(BENCH)
        obj = work / "obj"
        build_argv = [verilator, "--binary", "--timing", "-j", "1",
                      "--top-module", "tb", "--Wno-fatal", "--Mdir", str(obj),
                      str(bench), str(ADAPTER)]
        build = subprocess.run(build_argv, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, (build_argv, build.stdout, build.stderr)
        run_argv = [str(obj / "Vtb")]
        run = subprocess.run(run_argv, capture_output=True, text=True, timeout=10)
        assert run.returncode == 0, (run_argv, run.stdout, run.stderr)
        marker = "P1A_AHB_SV_ALTERNATING_PASS requests=3 acks=3 reads=2 writes=1"
        assert marker in run.stdout, run.stdout
        print(marker)
