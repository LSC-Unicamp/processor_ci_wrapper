"""Bounded, independent WB-slave observation of source-labeled INCR4 stall."""

import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.sv"
ADAPTER_SHA256 = "3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d"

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
  logic [31:0] wb_dat_r = 32'ha5c31d72;
  logic wb_ack = 0;
  logic [31:0] held_addr = 0;
  logic held_we = 0;
  logic [3:0] held_sel = 0;
  logic holding = 0;
  integer consecutive = 0, grants = 0, edge_no = 0, mode;

  ahb_to_wishbone #(.HOLD_SINGLE_REQUEST(1'b1),
                    .REQUIRE_VALID_HTRANS(1'b1)) dut (
    .HCLK, .HRESETn, .HADDR, .HTRANS, .HWRITE, .HSIZE, .HBURST,
    .HPROT, .HLOCK, .HWDATA, .HREADY, .HRDATA, .HREADYOUT, .HRESP,
    .wb_cyc, .wb_stb, .wb_we, .wb_wstrb, .wb_adr, .wb_dat_w,
    .wb_dat_r, .wb_ack
  );

  // Independent slave samples only pre-edge WB pins. A changed or withdrawn
  // request clears qualification. ACK appears only on the third stable sample.
  always @(posedge HCLK) begin
    if (!HRESETn || !wb_cyc || !wb_stb) begin
      consecutive <= 0;
      holding <= 0;
      wb_ack <= 0;
      if (!HRESETn) grants <= 0;
    end else if (!holding || wb_adr != held_addr ||
                 wb_we != held_we || wb_wstrb != held_sel) begin
      held_addr <= wb_adr;
      held_we <= wb_we;
      held_sel <= wb_wstrb;
      holding <= 1;
      consecutive <= 1;
      wb_ack <= 0;
    end else if (consecutive < 3) begin
      consecutive <= consecutive + 1;
      wb_ack <= (consecutive == 2);
      if (consecutive == 2) grants <= grants + 1;
    end else begin
      wb_ack <= 0;
    end
  end

  task automatic sample(input string phase);
    $display("EDGE %0d %s hready=%0d htrans=%0d haddr=%08x hburst=%0d cyc=%0d stb=%0d adr=%08x we=%0d sel=%x ack=%0d count=%0d grants=%0d ready=%0d resp=%0d",
      edge_no, phase, HREADY, HTRANS, HADDR, HBURST, wb_cyc,
      wb_stb, wb_adr, wb_we, wb_wstrb, wb_ack, consecutive,
      grants, HREADYOUT, HRESP);
  endtask

  task automatic tick;
    sample("PRE");
    #5 HCLK = 1;
    #1 sample("POST"); // after DUT/slave nonblocking updates
    edge_no++;
    #4 HCLK = 0;
  endtask

  initial begin
    if (!$value$plusargs("MODE=%d", mode) || mode < 0 || mode > 1)
      $fatal(1, "MODE must be 0=SINGLE or 1=source-labeled INCR4");
    tick(); // edge 0 reset
    HRESETn = 1;
    HADDR = 32'h00001040;
    HTRANS = 2'b10; // NONSEQ
    HBURST = mode == 0 ? 3'b000 : 3'b001;
    HREADY = mode == 0;
    if (mode == 1) tick(); // edge 1 blocked address
    HREADY = 1;
    tick(); // SINGLE edge 1 or burst edge 2: accepted address
    HADDR = 32'h00001044;
    HTRANS = mode == 0 ? 2'b00 : 2'b11; // IDLE or SEQ
    HREADY = 0;
    if (mode == 0) repeat (5) tick(); // edges 2..6, includes qualified ACK
    else repeat (4) tick(); // edges 3..6, bounded ACK-free wait
    $finish;
  end

  initial begin
    #1000 $fatal(1, "bounded watchdog expired");
  end
endmodule
"""

LINE = re.compile(
    r"^EDGE (\d+) (PRE|POST) hready=(\d+) htrans=(\d+) "
    r"haddr=([0-9a-f]+) hburst=(\d+) cyc=(\d+) stb=(\d+) "
    r"adr=([0-9a-f]+) we=(\d+) sel=([0-9a-f]+) ack=(\d+) "
    r"count=(\d+) grants=(\d+) ready=(\d+) resp=(\d+)$",
    re.MULTILINE,
)
FIELDS = ("edge", "phase", "hready", "htrans", "haddr", "hburst",
          "cyc", "stb", "adr", "we", "sel", "ack", "count",
          "grants", "ready", "resp")
HEX = {"haddr", "adr", "sel"}


def parse(output, count):
    rows = {}
    for match in LINE.finditer(output):
        row = {name: (value if name == "phase" else int(value, 16)
                      if name in HEX else int(value))
               for name, value in zip(FIELDS, match.groups())}
        rows[row["edge"], row["phase"]] = row
    assert list(rows) == [(edge, phase) for edge in range(count)
                         for phase in ("PRE", "POST")], output
    return rows


def pins(row):
    return row["cyc"], row["stb"], row["adr"], row["we"], row["sel"]


def check_single(rows):
    assert rows[0, "POST"]["ready"] == 0
    assert pins(rows[1, "PRE"])[:2] == (0, 0)
    assert (rows[1, "PRE"]["hready"], rows[1, "PRE"]["htrans"],
            rows[1, "PRE"]["hburst"]) == (1, 2, 0)
    assert [pins(rows[e, "POST"]) for e in range(1, 5)] == [
        (1, 1, 0x1040, 0, 0xF)] * 4
    assert [rows[e, "PRE"]["count"] for e in range(2, 5)] == [0, 1, 2]
    assert [rows[e, "POST"]["count"] for e in range(2, 5)] == [1, 2, 3]
    assert [rows[e, "POST"]["ack"] for e in range(7)] == [0, 0, 0, 0, 1, 0, 0]
    assert [rows[e, "POST"]["grants"] for e in range(7)] == [0, 0, 0, 0, 1, 1, 1]
    assert [rows[e, "POST"]["ready"] for e in range(7)] == [0, 0, 0, 0, 0, 1, 1]
    assert pins(rows[5, "PRE"]) == (1, 1, 0x1040, 0, 0xF)
    assert pins(rows[5, "POST"])[:2] == (0, 0)
    assert rows[5, "POST"]["ack"] == 0
    assert rows[5, "POST"]["ready"] == 1
    assert all(rows[e, "POST"]["resp"] == 0 for e in range(7))


def check_burst(rows):
    assert rows[0, "POST"]["ready"] == 0
    blocked = rows[1, "PRE"]
    assert (blocked["hready"], blocked["htrans"], blocked["haddr"],
            blocked["hburst"]) == (0, 2, 0x1040, 1)
    assert pins(rows[1, "POST"])[:2] == (0, 0)
    assert rows[1, "POST"]["ready"] == 1  # idle readiness, not completion
    accepted = rows[2, "PRE"]
    assert (accepted["hready"], accepted["htrans"], accepted["haddr"],
            accepted["hburst"]) == (1, 2, 0x1040, 1)
    assert pins(rows[2, "POST"]) == (1, 1, 0x1040, 0, 0xF)
    assert (rows[2, "POST"]["ack"], rows[2, "POST"]["grants"],
            rows[2, "POST"]["ready"]) == (0, 0, 0)
    stalled = rows[3, "PRE"]
    assert (stalled["hready"], stalled["htrans"], stalled["haddr"],
            stalled["hburst"]) == (0, 3, 0x1044, 1)
    assert pins(stalled) == (1, 1, 0x1040, 0, 0xF)
    assert (stalled["ack"], stalled["count"], stalled["grants"]) == (0, 0, 0)
    # First violated support invariant: the pending first beat must remain
    # asserted through an ACK-free edge. Pin the observed withdrawal exactly.
    assert pins(rows[3, "POST"]) == (0, 0, 0x1040, 0, 0xF), rows[3, "POST"]
    assert (rows[3, "POST"]["count"], rows[3, "POST"]["ack"],
            rows[3, "POST"]["grants"], rows[3, "POST"]["ready"]) == (1, 0, 0, 0)
    assert all((rows[e, "PRE"]["hready"], rows[e, "PRE"]["htrans"],
                rows[e, "PRE"]["haddr"], rows[e, "PRE"]["hburst"]) ==
               (0, 3, 0x1044, 1) for e in range(4, 7))
    assert all(pins(rows[e, "POST"]) == (0, 0, 0x1040, 0, 0xF)
               for e in range(4, 7))
    assert rows[4, "PRE"]["count"] == 1
    assert [rows[e, "POST"]["count"] for e in range(4, 7)] == [0, 0, 0]
    assert all(rows[e, "POST"]["ack"] == 0 and
               rows[e, "POST"]["grants"] == 0 and
               rows[e, "POST"]["ready"] == 0 and
               rows[e, "POST"]["resp"] == 0 for e in range(2, 7))


def test_p4a_ahb_stalled_incr4_first_beat():
    # Refuse to compile changed source under this frozen observation's label.
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A stalled INCR4 evidence unavailable: verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_stalled_incr4_") as temp:
        path = Path(temp)
        bench = path / "tb.sv"
        bench.write_text(BENCH)
        obj = path / "obj"
        compile_cmd = [verilator, "--binary", "--timing", "--top-module", "tb",
                       "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(compile_cmd, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, f"{compile_cmd!r}\n{build.stdout}\n{build.stderr}"
        for mode, label in ((0, "single_control"), (1, "stalled_incr4")):
            run_cmd = [str(obj / "Vtb"), f"+MODE={mode}"]
            run = subprocess.run(run_cmd, capture_output=True, text=True, timeout=10)
            assert run.returncode == 0, f"{run_cmd!r}\n{run.stdout}\n{run.stderr}"
            rows = parse(run.stdout, 7)
            trace = "\n".join(line for line in run.stdout.splitlines()
                              if line.startswith("EDGE "))
            print(f"{label} trace:\n{trace}")
            try:
                (check_single if mode == 0 else check_burst)(rows)
            except AssertionError as error:
                pytest.fail(f"{label}: unknown/changed observation: {error}\n{trace}")
