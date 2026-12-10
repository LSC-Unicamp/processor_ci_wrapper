"""Bounded, CPU-independent characterization of AHB SINGLE request holding."""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.sv"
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
  logic [31:0] HRDATA [0:1];
  logic [1:0] HREADYOUT;
  logic [1:0] HRESP [0:1];
  logic [1:0] wb_cyc, wb_stb, wb_we;
  logic [3:0] wb_wstrb [0:1];
  logic [31:0] wb_adr [0:1], wb_dat_w [0:1], wb_dat_r = 0;
  logic wb_ack = 0;
  integer edge_no = 0;
  integer mode = 0;

  // Instance 0 deliberately omits the new parameter: this tests its default.
  ahb_to_wishbone legacy (
    .HCLK, .HRESETn, .HADDR, .HTRANS, .HWRITE, .HSIZE, .HBURST,
    .HPROT, .HLOCK, .HWDATA, .HREADY,
    .HRDATA(HRDATA[0]), .HREADYOUT(HREADYOUT[0]), .HRESP(HRESP[0]),
    .wb_cyc(wb_cyc[0]), .wb_stb(wb_stb[0]), .wb_we(wb_we[0]),
    .wb_wstrb(wb_wstrb[0]), .wb_adr(wb_adr[0]), .wb_dat_w(wb_dat_w[0]),
    .wb_dat_r, .wb_ack
  );
  ahb_to_wishbone #(.HOLD_SINGLE_REQUEST(1'b1)) held (
    .HCLK, .HRESETn, .HADDR, .HTRANS, .HWRITE, .HSIZE, .HBURST,
    .HPROT, .HLOCK, .HWDATA, .HREADY,
    .HRDATA(HRDATA[1]), .HREADYOUT(HREADYOUT[1]), .HRESP(HRESP[1]),
    .wb_cyc(wb_cyc[1]), .wb_stb(wb_stb[1]), .wb_we(wb_we[1]),
    .wb_wstrb(wb_wstrb[1]), .wb_adr(wb_adr[1]), .wb_dat_w(wb_dat_w[1]),
    .wb_dat_r, .wb_ack
  );

  // Sample after the rising-edge nonblocking updates, before the next edge.
  task automatic tick;
    #5 HCLK = 1;
    #1;
    for (int i = 0; i < 2; i++) begin
      $display("EDGE %0d variant=%0d cyc=%0d stb=%0d adr=%08x we=%0d sel=%x datw=%08x ack=%0d ready=%0d rdata=%08x resp=%0d completion=%0d",
               edge_no, i, wb_cyc[i], wb_stb[i], wb_adr[i], wb_we[i],
               wb_wstrb[i], wb_dat_w[i], wb_ack, HREADYOUT[i],
               HRDATA[i], HRESP[i], i == 0 ? legacy.ready : held.ready);
    end
    edge_no++;
    #4 HCLK = 0;
  endtask

  initial begin
    if (!$value$plusargs("MODE=%d", mode)) $fatal(1, "MODE required");
    if (mode != 0 && mode != 1) $fatal(1, "invalid MODE");
    tick(); // reset edge 0
    HRESETn = 1;
    HADDR = mode ? 32'h00001084 : 32'h00001040;
    HWRITE = (mode == 1);
    HWDATA = 32'h63b4e219;
    HTRANS = 2'b10; // NONSEQ
    HREADY = 1;
    tick(); // edge 1: accept SINGLE word
    HTRANS = 0; // IDLE; do not present a second transfer
    HREADY = 0;
    tick(); // edge 2: delayed slave response, no ACK
    tick(); // edge 3: delayed slave response, no ACK
    // Diagnostic ACK is scripted for both instances, including legacy's
    // withdrawn request; only the held instance has a valid request here.
    wb_dat_r = 32'ha5c31d72;
    wb_ack = 1;
    tick(); // edge 4: completion
    wb_ack = 0;
    tick(); // edge 5: response settled
    $finish;
  end
endmodule
"""

EDGE_RE = re.compile(
    r"^EDGE (\d+) variant=(\d+) cyc=(\d+) stb=(\d+) adr=([0-9a-f]+) "
    r"we=(\d+) sel=([0-9a-f]+) datw=([0-9a-f]+) ack=(\d+) "
    r"ready=(\d+) rdata=([0-9a-f]+) resp=(\d+) completion=(\d+)$",
    re.MULTILINE,
)


def parse_edges(output):
    fields = ("edge", "variant", "cyc", "stb", "adr", "we", "sel", "datw",
              "ack", "ready", "rdata", "resp", "completion")
    rows = [dict(zip(fields, (int(v, 16) if k in {"adr", "sel", "datw", "rdata"} else int(v)
                              for k, v in zip(fields, match.groups()))))
            for match in EDGE_RE.finditer(output)]
    assert len(rows) == 12, output
    edges = {variant: [row for row in rows if row["variant"] == variant]
             for variant in (0, 1)}
    for variant in (0, 1):
        assert [row["edge"] for row in edges[variant]] == list(range(6)), output
    return edges


def classify(edges, *, write):
    """Independent edge oracle: a request persists until its ACK edge."""
    expected_addr = 0x1084 if write else 0x1040
    expected_control = (expected_addr, int(write), 0xF)
    def control(row):
        return row["adr"], row["we"], row["sel"]

    assert edges[1]["ack"] == 0
    assert (edges[1]["cyc"], edges[1]["stb"]) == (1, 1)
    assert control(edges[1]) == expected_control
    assert edges[1]["ready"] == 0
    assert all(edges[i]["ack"] == 0 and edges[i]["ready"] == 0 for i in (2, 3))
    assert edges[4]["ack"] == 1 and edges[4]["ready"] == 1
    assert [row["completion"] for row in edges] == [0, 0, 0, 0, 1, 0]
    assert edges[4]["resp"] == 0
    assert edges[4]["rdata"] == READ_VALUE
    assert edges[5]["ready"] == 1 and edges[5]["rdata"] == READ_VALUE
    if write:
        assert all(edges[i]["datw"] == WRITE_VALUE for i in (1, 2, 3))

    hold_failures = [i for i in (2, 3) if
                     (edges[i]["cyc"], edges[i]["stb"]) != (1, 1)
                     or control(edges[i]) != expected_control]
    assert all(control(edges[i]) == expected_control for i in (2, 3, 4))
    assert (edges[4]["cyc"], edges[4]["stb"]) == (0, 0)
    assert (edges[5]["cyc"], edges[5]["stb"]) == (0, 0)
    return "held_request_violation" if hold_failures else "held_request_pass"


def test_p4a_ahb_single_delayed_ack_default_and_opt_in():
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A handshake evidence unavailable: verilator executable absent")

    with tempfile.TemporaryDirectory(prefix="p4a_ahb_single_") as temp:
        temp_path = Path(temp)
        bench = temp_path / "tb.sv"
        bench.write_text(BENCH)
        obj = temp_path / "obj"
        argv = [verilator, "--binary", "--timing", "--top-module", "tb",
                "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(argv, text=True, capture_output=True, timeout=120)
        assert build.returncode == 0, (
            f"P4-A handshake evidence unavailable: compile failed; argv={argv!r}\n"
            f"stdout:\n{build.stdout}\nstderr:\n{build.stderr}"
        )

        observed = {}
        for mode, name in ((0, "read"), (1, "write")):
            run_argv = [str(obj / "Vtb"), f"+MODE={mode}"]
            run = subprocess.run(run_argv, text=True, capture_output=True, timeout=10)
            assert run.returncode == 0, (
                f"P4-A handshake evidence unavailable: {name} run failed; "
                f"argv={run_argv!r}\n{run.stdout}\n{run.stderr}"
            )
            edges = parse_edges(run.stdout)
            print(f"{name} edge trace:\n" + "\n".join(
                line for line in run.stdout.splitlines() if line.startswith("EDGE ")))
            observed[name] = {variant: classify(edges[variant], write=bool(mode))
                              for variant in (0, 1)}
            assert all((edges[0][i]["cyc"], edges[0][i]["stb"]) == (0, 0)
                       for i in (2, 3)), f"Unexpected default {name} wait edges: {edges[0]}"
            assert all((edges[1][i]["cyc"], edges[1][i]["stb"]) == (1, 1)
                       for i in (2, 3)), f"Unexpected opt-in {name} wait edges: {edges[1]}"

        assert observed == {
            "read": {0: "held_request_violation", 1: "held_request_pass"},
            "write": {0: "held_request_violation", 1: "held_request_pass"},
        }
