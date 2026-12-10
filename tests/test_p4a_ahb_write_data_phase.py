"""Bounded pin-level AHB write-data phase and invalid IDLE observation."""

import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.sv"
ADAPTER_SHA256 = "610ddf680b005194dfaf9da12ee95e456ae2ed94695eeaffef2524164581bcb1"
ADDRESS_SENTINEL = 0x11223344
DATA_PHASE_PAYLOAD = 0xD3A5C719

BENCH = r"""
module tb;
  logic HCLK = 0, HRESETn = 0;
  logic [31:0] HADDR = 0, HWDATA = 0;
  logic [1:0] HTRANS = 0;
  logic HWRITE = 0, HREADY = 0;
  logic [2:0] HSIZE = 3'b010, HBURST = 0;
  logic [3:0] HPROT = 0;
  logic HLOCK = 0;
  logic [31:0] HRDATA;
  logic HREADYOUT;
  logic [1:0] HRESP;
  logic wb_cyc, wb_stb, wb_we;
  logic [3:0] wb_wstrb;
  logic [31:0] wb_adr, wb_dat_w;
  logic [31:0] wb_dat_r = 0;
  logic wb_ack, grant_enable = 0;
  integer edge_no = 0, mode, sink_count = 0;

  // Zero-wait response only to a presented request. The sink samples write
  // data on the same rising edge at which the adapter accepts this ACK.
  assign wb_ack = grant_enable && wb_cyc && wb_stb;
  always @(posedge HCLK) begin
    if (!HRESETn) sink_count <= 0;
    else if (wb_cyc && wb_stb && wb_ack) begin
      sink_count <= sink_count + 1;
      $display("SINK edge=%0d adr=%08x we=%0d sel=%x data=%08x ack=%0d",
               edge_no, wb_adr, wb_we, wb_wstrb, wb_dat_w, wb_ack);
    end
  end

  ahb_to_wishbone #(.HOLD_SINGLE_REQUEST(1'b1)) dut (
    .HCLK, .HRESETn, .HADDR, .HTRANS, .HWRITE, .HSIZE, .HBURST,
    .HPROT, .HLOCK, .HWDATA, .HREADY, .HRDATA, .HREADYOUT, .HRESP,
    .wb_cyc, .wb_stb, .wb_we, .wb_wstrb, .wb_adr, .wb_dat_w,
    .wb_dat_r, .wb_ack
  );

  // PRE is the pin state sampled at the rising edge; POST is after NBAs.
  task automatic tick;
    #5;
    $display("PRE edge=%0d trans=%0d write=%0d hready=%0d hout=%0d hwdata=%08x cyc=%0d stb=%0d ack=%0d datw=%08x count=%0d",
             edge_no, HTRANS, HWRITE, HREADY, HREADYOUT, HWDATA,
             wb_cyc, wb_stb, wb_ack, wb_dat_w, sink_count);
    HCLK = 1;
    #1;
    $display("POST edge=%0d trans=%0d write=%0d hready=%0d hout=%0d hwdata=%08x cyc=%0d stb=%0d ack=%0d datw=%08x count=%0d",
             edge_no, HTRANS, HWRITE, HREADY, HREADYOUT, HWDATA,
             wb_cyc, wb_stb, wb_ack, wb_dat_w, sink_count);
    edge_no++;
    #4 HCLK = 0;
  endtask

  initial begin
    if (!$value$plusargs("MODE=%d", mode) || mode < 0 || mode > 1)
      $fatal(1, "MODE must be 0=write or 1=invalid IDLE");
    tick(); // edge 0: reset
    HRESETn = 1;
    HADDR = 32'h00001084;
    HSIZE = 3'b010; HBURST = 0; HWRITE = 1; HREADY = 1;
    HWDATA = 32'h11223344; // deliberately distinct address-phase value
    HTRANS = mode == 0 ? 2'b10 : 2'b00; // NONSEQ or IDLE
    tick(); // edge 1: address/control acceptance, if NONSEQ
    grant_enable = 1;
    if (mode == 0) begin
      HTRANS = 0; HREADY = 0; // no next address during data-phase stall
      HWDATA = 32'hd3a5c719; // payload begins only after edge 1
    end
    tick(); // edge 2: sink response sample, if a request exists
    if (mode == 0) begin
      HREADY = 1; HWRITE = 0; // completed transfer; stay IDLE
    end
    tick(); // edge 3: check release / unexpected repeated IDLE request
    $finish;
  end
endmodule
"""

PIN_RE = re.compile(
    r"^(PRE|POST) edge=(\d+) trans=(\d+) write=(\d+) hready=(\d+) "
    r"hout=(\d+) hwdata=([0-9a-f]+) cyc=(\d+) stb=(\d+) ack=(\d+) "
    r"datw=([0-9a-f]+) count=(\d+)$", re.MULTILINE,
)
SINK_RE = re.compile(
    r"^SINK edge=(\d+) adr=([0-9a-f]+) we=(\d+) sel=([0-9a-f]+) "
    r"data=([0-9a-f]+) ack=(\d+)$", re.MULTILINE,
)


def parse_trace(output):
    pins = {}
    for match in PIN_RE.finditer(output):
        phase, edge, trans, write, hready, hout, hwdata, cyc, stb, ack, datw, count = match.groups()
        pins[(phase, int(edge))] = {
            "trans": int(trans), "write": int(write), "hready": int(hready),
            "hout": int(hout), "hwdata": int(hwdata, 16), "cyc": int(cyc),
            "stb": int(stb), "ack": int(ack), "datw": int(datw, 16),
            "count": int(count),
        }
    assert set(pins) == {(phase, edge) for phase in ("PRE", "POST")
                         for edge in range(4)}, output
    sink = [{"edge": int(edge), "adr": int(adr, 16), "we": int(we),
             "sel": int(sel, 16), "data": int(data, 16), "ack": int(ack)}
            for edge, adr, we, sel, data, ack in SINK_RE.findall(output)]
    return pins, sink


def classify_write(pins, sink):
    """External AHB phase and Wishbone response-edge oracle."""
    pre = lambda edge: pins[("PRE", edge)]
    post = lambda edge: pins[("POST", edge)]
    assert (pre(1)["trans"], pre(1)["write"], pre(1)["hready"],
            pre(1)["hout"], pre(1)["hwdata"]) == (2, 1, 1, 1, ADDRESS_SENTINEL)
    assert (post(1)["cyc"], post(1)["stb"], post(1)["hout"]) == (1, 1, 0)
    assert (pre(2)["trans"], pre(2)["hready"], pre(2)["hout"],
            pre(2)["hwdata"], pre(2)["cyc"], pre(2)["stb"], pre(2)["ack"]) == (
                0, 0, 0, DATA_PHASE_PAYLOAD, 1, 1, 1)
    assert sink == [{"edge": 2, "adr": 0x1084, "we": 1, "sel": 0xF,
                    "data": DATA_PHASE_PAYLOAD, "ack": 1}]
    assert (post(2)["cyc"], post(2)["stb"], post(2)["hout"],
            post(2)["count"]) == (0, 0, 1, 1)
    assert (pre(3)["hready"], pre(3)["hout"], post(3)["cyc"],
            post(3)["stb"], post(3)["count"]) == (1, 1, 0, 0, 1)
    return "write_data_phase_payload_sampled_once"


def classify_idle(pins, sink):
    """HTRANS=IDLE is invalid regardless of HWRITE; report actual violation."""
    pre = lambda edge: pins[("PRE", edge)]
    post = lambda edge: pins[("POST", edge)]
    assert all(pre(edge)["trans"] == 0 and pre(edge)["write"] == 1
               and pre(edge)["hready"] == 1 for edge in (1, 2, 3))
    requests = [edge for edge in (1, 2, 3)
                if post(edge)["cyc"] and post(edge)["stb"]]
    responses = [row["edge"] for row in sink]
    completions = [edge for edge in (1, 2, 3)
                   if post(edge)["hout"] and not pre(edge)["hout"]]
    assert requests == [1, 3]
    assert responses == [2]
    assert completions == [2]
    assert sink == [{"edge": 2, "adr": 0x1084, "we": 1, "sel": 0xF,
                    "data": ADDRESS_SENTINEL, "ack": 1}]
    return "idle_invalid_request_and_completion"


def test_p4a_ahb_write_data_phase_and_invalid_idle():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A write-data phase evidence unavailable: verilator absent")

    with tempfile.TemporaryDirectory(prefix="p4a_ahb_data_phase_") as temp:
        path = Path(temp)
        bench = path / "tb.sv"
        bench.write_text(BENCH)
        obj = path / "obj"
        argv = [verilator, "--binary", "--timing", "--top-module", "tb",
                "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(argv, text=True, capture_output=True, timeout=120)
        assert build.returncode == 0, (
            f"compile failed; argv={argv!r}\n{build.stdout}\n{build.stderr}")

        observed = {}
        for mode, label, classify in ((0, "write", classify_write),
                                      (1, "idle", classify_idle)):
            run_argv = [str(obj / "Vtb"), f"+MODE={mode}"]
            run = subprocess.run(run_argv, text=True, capture_output=True, timeout=10)
            assert run.returncode == 0, (
                f"{label} run failed; argv={run_argv!r}\n{run.stdout}\n{run.stderr}")
            pins, sink = parse_trace(run.stdout)
            print(f"{label} edge trace:\n" + "\n".join(
                line for line in run.stdout.splitlines()
                if line.startswith(("PRE ", "POST ", "SINK "))))
            observed[label] = classify(pins, sink)

        assert observed == {
            "write": "write_data_phase_payload_sampled_once",
            "idle": "idle_invalid_request_and_completion",
        }
