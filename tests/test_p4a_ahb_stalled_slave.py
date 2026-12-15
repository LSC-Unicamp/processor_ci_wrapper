"""Independent, bounded stalled-Wishbone qualification of opt-in AHB SINGLE."""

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
READ_VALUE = 0xA5C31D72
WRITE_VALUE = 0x63B4E219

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
  logic [31:0] first_addr = 0;
  logic first_we = 0;
  logic [3:0] first_sel = 0;
  integer consecutive = 0, grants = 0, edge_no = 0, mode;
  logic stable = 0;

  ahb_to_wishbone #(.HOLD_SINGLE_REQUEST(1'b1), .REQUIRE_VALID_HTRANS(1'b1)) dut (
    .HCLK, .HRESETn, .HADDR, .HTRANS, .HWRITE, .HSIZE, .HBURST,
    .HPROT, .HLOCK, .HWDATA, .HREADY, .HRDATA, .HREADYOUT, .HRESP,
    .wb_cyc, .wb_stb, .wb_we, .wb_wstrb, .wb_adr, .wb_dat_w,
    .wb_dat_r, .wb_ack
  );

  // The responder observes only sampled Wishbone pins. Three consecutive
  // rising edges with the same active request are required to grant ACK.
  // A withdrawn or changed request resets qualification and cannot be ACKed.
  always @(posedge HCLK) begin
    if (!HRESETn) begin
      consecutive <= 0;
      grants <= 0;
      wb_ack <= 0;
      stable <= 0;
    end else if (!wb_cyc || !wb_stb) begin
      consecutive <= 0;
      wb_ack <= 0;
      stable <= 0;
    end else if (!stable || wb_adr != first_addr ||
                 wb_we != first_we || wb_wstrb != first_sel) begin
      first_addr <= wb_adr;
      first_we <= wb_we;
      first_sel <= wb_wstrb;
      consecutive <= 1;
      wb_ack <= 0;
      stable <= 1;
    end else if (consecutive < 3) begin
      consecutive <= consecutive + 1;
      wb_ack <= (mode != 2 && consecutive == 2);
      if (mode != 2 && consecutive == 2) grants <= grants + 1;
    end else begin
      wb_ack <= 0;
    end
  end

  task automatic tick;
    #5 HCLK = 1;
    #1;
    $display("EDGE %0d cyc=%0d stb=%0d adr=%08x we=%0d sel=%x datw=%08x ack=%0d grants=%0d qualified=%0d ready=%0d rdata=%08x resp=%0d",
             edge_no, wb_cyc, wb_stb, wb_adr, wb_we, wb_wstrb,
             wb_dat_w, wb_ack, grants, consecutive, HREADYOUT, HRDATA, HRESP);
    edge_no++;
    #4 HCLK = 0;
  endtask

  initial begin
    if (!$value$plusargs("MODE=%d", mode) || mode < 0 || mode > 2)
      $fatal(1, "MODE must be 0=read, 1=write, or 2=no-ACK");
    tick(); // edge 0: reset
    HRESETn = 1;
    HADDR = mode == 1 ? 32'h00001084 : 32'h00001040;
    HWRITE = mode == 1;
    HWDATA = 32'h63b4e219;
    HTRANS = 2'b10; // NONSEQ, aligned word SINGLE
    HREADY = 1;
    tick(); // edge 1: address/control accepted
    HTRANS = 0; // IDLE until completion, no second request
    HREADY = 0;
    if (mode == 2) begin
      repeat (8) tick(); // edges 2..9: bounded no-ACK wait
    end else begin
      repeat (5) tick(); // edges 2..6: qualifying wait, ACK, response
    end
    $finish;
  end
endmodule
"""

EDGE_RE = re.compile(
    r"^EDGE (\d+) cyc=(\d+) stb=(\d+) adr=([0-9a-f]+) we=(\d+) "
    r"sel=([0-9a-f]+) datw=([0-9a-f]+) ack=(\d+) grants=(\d+) "
    r"qualified=(\d+) ready=(\d+) rdata=([0-9a-f]+) resp=(\d+)$",
    re.MULTILINE,
)
FIELDS = ("edge", "cyc", "stb", "adr", "we", "sel", "datw", "ack",
          "grants", "qualified", "ready", "rdata", "resp")
HEX_FIELDS = {"adr", "sel", "datw", "rdata"}


def parse_edges(output, count):
    rows = [dict(zip(FIELDS, (int(value, 16) if name in HEX_FIELDS else int(value)
                              for name, value in zip(FIELDS, match.groups()))))
            for match in EDGE_RE.finditer(output)]
    assert [row["edge"] for row in rows] == list(range(count)), output
    return rows


def classify(rows, mode):
    """Compare each sampled edge to an oracle independent of DUT internals."""
    no_ack = mode == 2
    address = 0x1084 if mode == 1 else 0x1040
    control = (address, int(mode == 1), 0xF)
    assert rows[0]["ready"] == 0 and rows[0]["ack"] == 0
    assert rows[0]["grants"] == 0
    wait_edges = range(1, len(rows) if no_ack else 5)
    for edge in wait_edges:
        row = rows[edge]
        assert (row["cyc"], row["stb"]) == (1, 1), (edge, row)
        assert (row["adr"], row["we"], row["sel"]) == control, (edge, row)
        assert row["datw"] == WRITE_VALUE, (edge, row)
        assert row["ready"] == 0 and row["resp"] == 0, (edge, row)
    assert [row["qualified"] for row in rows[1:5]] == [0, 1, 2, 3]
    if no_ack:
        assert all(row["ack"] == 0 and row["grants"] == 0 for row in rows)
        assert all(row["ready"] == 0 for row in rows)
        assert all((row["cyc"], row["stb"]) == (1, 1) for row in rows[1:])
        return "bounded_stall_no_completion"

    assert [row["ack"] for row in rows] == [0, 0, 0, 0, 1, 0, 0]
    assert [row["grants"] for row in rows] == [0, 0, 0, 0, 1, 1, 1]
    assert [row["ready"] for row in rows] == [0, 0, 0, 0, 0, 1, 1]
    assert all(row["rdata"] == READ_VALUE for row in rows[5:])
    assert all(row["resp"] == 0 for row in rows)
    assert all((row["cyc"], row["stb"]) == (0, 0) for row in rows[5:])
    return "one_qualified_ack_one_completion"


def probe_p4a_opt_in_with_independent_stalled_slave():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A stalled-slave evidence unavailable: verilator absent")

    with tempfile.TemporaryDirectory(prefix="p4a_stalled_slave_") as temp:
        path = Path(temp)
        bench = path / "tb.sv"
        bench.write_text(BENCH)
        obj = path / "obj"
        argv = [verilator, "--binary", "--timing", "--top-module", "tb",
                "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(argv, text=True, capture_output=True, timeout=120)
        assert build.returncode == 0, (
            f"compile failed; argv={argv!r}\n{build.stdout}\n{build.stderr}"
        )

        observed = {}
        for mode, label, count in ((0, "read", 7), (1, "write", 7),
                                   (2, "no_ack", 10)):
            run_argv = [str(obj / "Vtb"), f"+MODE={mode}"]
            run = subprocess.run(run_argv, text=True, capture_output=True, timeout=10)
            assert run.returncode == 0, (
                f"{label} failed; argv={run_argv!r}\n{run.stdout}\n{run.stderr}"
            )
            rows = parse_edges(run.stdout, count)
            print(f"{label} edge trace:\n" + "\n".join(
                line for line in run.stdout.splitlines() if line.startswith("EDGE ")))
            observed[label] = classify(rows, mode)

        assert observed == {
            "read": "one_qualified_ack_one_completion",
            "write": "one_qualified_ack_one_completion",
            "no_ack": "bounded_stall_no_completion",
        }
