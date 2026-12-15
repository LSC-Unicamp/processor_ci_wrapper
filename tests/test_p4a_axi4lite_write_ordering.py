"""Bounded independent-channel ordering probe for the opted-in AXI4-Lite write path.

One Verilator compile and two short runs of the same executable, with the DUT
instantiated at DECOUPLED_WRITE_OPT_IN=1 and SINGLE_ALIGNED_ADDR_GUARD=1:
run 1 accepts W before AW, run 2
accepts AW and W in the same cycle. A synthetic AXI4-Lite master holds each
channel past its handshake to probe double acceptance; an independent WB sink
ACKs only after the request is visible and stable across two samples. The
first failing field and exact edge timing are printed on any divergence.
Explicit error responses, concurrency, reset and width behavior stay open.
"""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "internal/axi4lite_to_wishbone.sv"
PINNED_SHA256 = "f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca"

BENCH = r"""
module tb;
  logic ACLK = 0, ARESETN = 0;
  logic [31:0] AWADDR = 0, WDATA = 0, ARADDR = 0, wb_dat_i = 32'h0;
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
  // Synthetic-master handshake bookkeeping (single posedge monitor).
  // edge_n counts active posedges: the reset edge is 0, first ready edge is 1.
  int edge_n = 0;
  int aw_count = 0, w_count = 0;
  int aw_edge = 0, w_edge = 0, both_edge = 0;
  int ack_edges = 0, ack_edge = 0;
  // Independent WB-sink bookkeeping (negedge sink).
  int seen = 0, waits = 0, ack_count = 0, req_edges = 0, req_edge = 0;
  logic [68:0] held_req;

  AXI4Lite_to_Wishbone #(.DECOUPLED_WRITE_OPT_IN(1),
                         .SINGLE_ALIGNED_ADDR_GUARD(1)) dut (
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

  initial begin
    #500 $fatal(1, "WATCHDOG edge_n=%d", edge_n);
  end

  task automatic tick;
    #5 ACLK = 1;
    #1;
    #4 ACLK = 0;
  endtask

  // Handshake/response monitor: counts every AXI handshake and WB ACK edge.
  always @(posedge ACLK) begin
    if (!ARESETN) begin
      edge_n = 0; aw_count = 0; w_count = 0;
      aw_edge = 0; w_edge = 0; both_edge = 0;
      ack_edges = 0; ack_edge = 0;
    end else begin
      edge_n++;
      if (AWVALID && AWREADY) begin
        aw_count++;
        if (aw_edge == 0) aw_edge = edge_n;
      end
      if (WVALID && WREADY) begin
        w_count++;
        if (w_edge == 0) w_edge = edge_n;
      end
      if (aw_count == 1 && w_count == 1 && both_edge == 0)
        both_edge = edge_n;
      if (wb_ack_i) begin
        if (!(wb_cyc_o && wb_stb_o && wb_we_o))
          $fatal(1, "ACK_WITHOUT_REQUEST edge_n=%d cyc=%b stb=%b we=%b",
                 edge_n, wb_cyc_o, wb_stb_o, wb_we_o);
        ack_edges++;
        if (ack_edge == 0) ack_edge = edge_n;
      end
    end
  end

  // Independent WB sink: ACKs only after a visible stable held request.
  always @(negedge ACLK) begin
    if (!ARESETN) begin
      seen = 0; waits = 0; ack_count = 0; req_edges = 0; req_edge = 0;
      wb_ack_i = 0;
    end else begin
      wb_ack_i = 0;
      if (wb_cyc_o && wb_stb_o) begin
        if (wb_we_o !== 1)
          $fatal(1, "REQ_NOT_WRITE edge_n=%d we=%b", edge_n, wb_we_o);
        if (!seen) begin
          seen = 1; waits = 1; req_edges++;
          if (req_edge == 0) req_edge = edge_n;
          held_req = {wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o};
          $display("WB_REQ_FIRST edge_n=%d adr=%h we=%b dat=%h sel=%h",
                   edge_n, wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o);
        end else begin
          waits++;
          if ({wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o} !== held_req)
            $fatal(1, "UNSTABLE_REQ edge_n=%d first={%h,%b,%h,%h} now={%h,%b,%h,%h}",
                   edge_n, held_req[68:37], held_req[36], held_req[35:4], held_req[3:0],
                   wb_adr_o, wb_we_o, wb_dat_o, wb_sel_o);
        end
        if (waits >= 2 && ack_count == 0) begin
          wb_ack_i = 1; // consumed at the next posedge, exactly once
          ack_count++;
        end
      end else begin
        if (seen && ack_count == 0)
          $fatal(1, "REQ_WITHDRAWN edge_n=%d before any ACK", edge_n);
        seen = 0; waits = 0;
      end
    end
  end

  // No WB activity at all before both handshakes completed.
  always @(negedge ACLK) begin
    if (ARESETN && both_edge == 0 && (wb_cyc_o || wb_stb_o))
      $fatal(1, "EARLY_WB edge_n=%d cyc=%b stb=%b aw_edge=%d w_edge=%d",
             edge_n, wb_cyc_o, wb_stb_o, aw_edge, w_edge);
  end

  initial begin
    if (!$value$plusargs("SCENARIO=%d", scenario) ||
        !(scenario inside {1, 2}))
      $fatal(1, "SCENARIO must be 1 (W-before-AW) or 2 (AW/W same cycle)");
    tick(); // edge_n 0: reset
    ARESETN = 1;
    tick(); // edge_n 1: ready
    if (!(AWREADY && WREADY && !wb_cyc_o && !wb_stb_o))
      $fatal(1, "NOT_READY edge_n=%d awready=%b wready=%b cyc=%b stb=%b",
             edge_n, AWREADY, WREADY, wb_cyc_o, wb_stb_o);

    if (scenario == 1) begin
      // W accepted first with a payload that must be captured independently.
      AWADDR = 32'h0000cafc;
      WDATA  = 32'hdead0001;
      WSTRB  = 4'b0011;
      WVALID = 1;
      tick(); // edge_n 2: W handshake, AW absent
      if (!(w_count == 1 && aw_count == 0))
        $fatal(1, "W1 edge_n=%d w_count=%d aw_count=%d", edge_n, w_count, aw_count);
      // Change the W bus after its handshake and keep WVALID high one extra
      // cycle to probe double acceptance; the captured payload must win.
      WDATA  = 32'hbeef0002;
      WSTRB  = 4'b1100;
      if (wb_cyc_o || wb_stb_o)
        $fatal(1, "EARLY_WB_W_ONLY edge_n=%d cyc=%b stb=%b", edge_n, wb_cyc_o, wb_stb_o);
      AWVALID = 1;
      tick(); // edge_n 3: AW handshake; WB request launched with captured W
      if (!(aw_count == 1 && w_count == 1))
        $fatal(1, "BOTH1 edge_n=%d aw_count=%d w_count=%d", edge_n, aw_count, w_count);
      if (!(wb_cyc_o && wb_stb_o && wb_we_o))
        $fatal(1, "REQ_MISSING edge_n=%d cyc=%b stb=%b we=%b",
               edge_n, wb_cyc_o, wb_stb_o, wb_we_o);
      if (wb_adr_o !== 32'h0000cafc)
        $fatal(1, "ADDR edge_n=%d expected=0000cafc actual=%h", edge_n, wb_adr_o);
      if (wb_dat_o !== 32'hdead0001)
        $fatal(1, "DATA edge_n=%d expected=dead0001 actual=%h (W payload captured at the W handshake must win over the changed bus)",
               edge_n, wb_dat_o);
      if (wb_sel_o !== 4'b0011)
        $fatal(1, "STRB edge_n=%d expected=0011 actual=%b", edge_n, wb_sel_o);
      tick(); // edge_n 4: VALIDs held; no channel may be accepted again
      if (!(aw_count == 1 && w_count == 1))
        $fatal(1, "DOUBLE edge_n=%d aw_count=%d w_count=%d", edge_n, aw_count, w_count);
      if (BVALID !== 0)
        $fatal(1, "EARLY_BVALID edge_n=%d bvalid=%b", edge_n, BVALID);
      if (!(wb_cyc_o && wb_stb_o && wb_we_o && wb_adr_o === 32'h0000cafc &&
            wb_dat_o === 32'hdead0001 && wb_sel_o === 4'b0011))
        $fatal(1, "REQ_CHANGED edge_n=%d adr=%h dat=%h sel=%b",
               edge_n, wb_adr_o, wb_dat_o, wb_sel_o);
      AWVALID = 0; WVALID = 0;
    end else begin
      // AW and W arrive in the same cycle.
      AWADDR = 32'h0000beec;
      WDATA  = 32'h12345678;
      WSTRB  = 4'b1110;
      AWVALID = 1;
      WVALID  = 1;
      tick(); // edge_n 2: both handshakes; WB request launched this edge
      if (!(aw_count == 1 && w_count == 1))
        $fatal(1, "BOTH2 edge_n=%d aw_count=%d w_count=%d", edge_n, aw_count, w_count);
      if (!(wb_cyc_o && wb_stb_o && wb_we_o))
        $fatal(1, "REQ_MISSING edge_n=%d cyc=%b stb=%b we=%b",
               edge_n, wb_cyc_o, wb_stb_o, wb_we_o);
      if (wb_adr_o !== 32'h0000beec)
        $fatal(1, "ADDR edge_n=%d expected=0000beec actual=%h", edge_n, wb_adr_o);
      if (wb_dat_o !== 32'h12345678)
        $fatal(1, "DATA edge_n=%d expected=12345678 actual=%h", edge_n, wb_dat_o);
      if (wb_sel_o !== 4'b1110)
        $fatal(1, "STRB edge_n=%d expected=1110 actual=%b", edge_n, wb_sel_o);
      // Change the buses after launch and hold VALIDs one extra cycle.
      AWADDR = 32'hdeadbeef;
      WDATA  = 32'h99999999;
      WSTRB  = 4'b0001;
      tick(); // edge_n 3: no channel may be accepted again
      if (!(aw_count == 1 && w_count == 1))
        $fatal(1, "DOUBLE edge_n=%d aw_count=%d w_count=%d", edge_n, aw_count, w_count);
      if (BVALID !== 0)
        $fatal(1, "EARLY_BVALID edge_n=%d bvalid=%b", edge_n, BVALID);
      if (!(wb_adr_o === 32'h0000beec && wb_dat_o === 32'h12345678 &&
            wb_sel_o === 4'b1110 && wb_cyc_o && wb_stb_o && wb_we_o))
        $fatal(1, "REQ_CHANGED edge_n=%d adr=%h dat=%h sel=%b",
               edge_n, wb_adr_o, wb_dat_o, wb_sel_o);
      AWVALID = 0; WVALID = 0;
    end

    // The sink samples the held request twice, then ACKs; this tick consumes
    // that ACK: WB released, one B response asserted.
    tick();
    if (!(ack_edges == 1 && ack_edge == edge_n))
      $fatal(1, "ACK_ONCE edge_n=%d ack_edges=%d ack_edge=%d", edge_n, ack_edges, ack_edge);
    if (!(wb_cyc_o === 0 && wb_stb_o === 0))
      $fatal(1, "WB_HELD_AFTER_ACK edge_n=%d cyc=%b stb=%b", edge_n, wb_cyc_o, wb_stb_o);
    if (!(BVALID === 1 && BRESP === 2'b00))
      $fatal(1, "B_RESPONSE edge_n=%d bvalid=%b bresp=%b", edge_n, BVALID, BRESP);
    // BVALID/BRESP hold with BREADY low.
    tick();
    if (!(BVALID === 1 && BRESP === 2'b00 && ack_edges == 1))
      $fatal(1, "B_NOT_HELD edge_n=%d bvalid=%b bresp=%b ack_edges=%d",
             edge_n, BVALID, BRESP, ack_edges);
    BREADY = 1;
    tick(); // consume the response exactly once
    if (!(BVALID === 0 && ack_edges == 1))
      $fatal(1, "B_NOT_CONSUMED_ONCE edge_n=%d bvalid=%b ack_edges=%d",
             edge_n, BVALID, ack_edges);
    BREADY = 0;

    // Final exactly-once accounting.
    if (!(aw_count == 1 && w_count == 1 && ack_edges == 1 && req_edges == 1 &&
          wb_cyc_o === 0 && wb_stb_o === 0 && BVALID === 0))
      $fatal(1, "FINAL edge_n=%d aw_count=%d w_count=%d ack_edges=%d req_edges=%d cyc=%b stb=%b bvalid=%b",
             edge_n, aw_count, w_count, ack_edges, req_edges, wb_cyc_o, wb_stb_o, BVALID);
    $display("ORDERING_PASS scenario=%d aw_edge=%d w_edge=%d both_edge=%d req_edge=%d ack_edge=%d done_edge=%d",
             scenario, aw_edge, w_edge, both_edge, req_edge, ack_edge, edge_n);
    $finish;
  end
endmodule
"""


def test_p4a_axi4lite_write_ordering():
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == PINNED_SHA256
    verilator = shutil.which("verilator")
    if not verilator:
        pytest.fail("Verilator required for the focused SV probe")
    with tempfile.TemporaryDirectory(prefix="p4a_axi4lite_ordering_") as name:
        root = Path(name)
        bench = root / "tb.sv"
        bench.write_text(BENCH)
        obj = root / "obj"
        cmd = [verilator, "--binary", "--timing", "--top-module", "tb",
               "--Wno-fatal", "--Mdir", str(obj), str(bench), str(SOURCE)]
        build = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, build.stdout + build.stderr
        exe = obj / "Vtb"
        for scenario in (1, 2):
            run = subprocess.run([str(exe), f"+SCENARIO={scenario}"],
                                 capture_output=True, text=True, timeout=10)
            assert run.returncode == 0, run.stdout + run.stderr
            assert "ORDERING_PASS" in run.stdout, run.stdout
