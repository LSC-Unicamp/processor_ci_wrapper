"""Bounded, CPU-independent characterization of AHB SINGLE request holding."""

import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "internal/ahblite_to_wishbone.sv"
PINNED_SHA256 = "1ed625a66972a185f62b0150b4fbcce1cab4a44918f085580683e59a965e039d"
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
  logic [31:0] wb_adr, wb_dat_w, wb_dat_r = 0;
  logic wb_ack = 0;
  integer edge_no = 0;
  integer mode = 0;

  ahb_to_wishbone dut (.*);

  // Sample after the rising-edge nonblocking updates, before the next edge.
  task automatic tick;
    #5 HCLK = 1;
    #1;
    $display("EDGE %0d cyc=%0d stb=%0d adr=%08x we=%0d sel=%x datw=%08x ack=%0d ready=%0d rdata=%08x resp=%0d",
             edge_no, wb_cyc, wb_stb, wb_adr, wb_we, wb_wstrb,
             wb_dat_w, wb_ack, HREADYOUT, HRDATA, HRESP);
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
    // Diagnostic responder returns the latched transaction's ACK/data.
    // Its ACK is deliberately scripted even if the DUT dropped CYC/STB.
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
    r"^EDGE (\d+) cyc=(\d+) stb=(\d+) adr=([0-9a-f]+) "
    r"we=(\d+) sel=([0-9a-f]+) datw=([0-9a-f]+) ack=(\d+) "
    r"ready=(\d+) rdata=([0-9a-f]+) resp=(\d+)$",
    re.MULTILINE,
)


def parse_edges(output):
    fields = ("edge", "cyc", "stb", "adr", "we", "sel", "datw", "ack", "ready", "rdata", "resp")
    edges = [dict(zip(fields, (int(v, 16) if k in {"adr", "sel", "datw", "rdata"} else int(v)
                              for k, v in zip(fields, match.groups()))))
             for match in EDGE_RE.finditer(output)]
    assert [row["edge"] for row in edges] == list(range(6)), output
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
    assert edges[4]["resp"] == 0
    assert edges[4]["rdata"] == READ_VALUE
    assert edges[5]["ready"] == 1 and edges[5]["rdata"] == READ_VALUE
    if write:
        assert all(edges[i]["datw"] == WRITE_VALUE for i in (1, 2, 3))

    hold_failures = [i for i in (2, 3) if
                     (edges[i]["cyc"], edges[i]["stb"]) != (1, 1)
                     or control(edges[i]) != expected_control]
    return "held_request_violation" if hold_failures else "supported"


def test_p4a_ahb_single_delayed_ack_observed_classification():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PINNED_SHA256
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
            observed[name] = classify(edges, write=bool(mode))
            assert all((edges[i]["cyc"], edges[i]["stb"]) == (0, 0)
                       for i in (2, 3)), f"Unexpected {name} wait edges: {edges}"

        # The focused test passes only when the measured adapter is classified
        # honestly. The independent held-request oracle fails at edges 2 and 3.
        assert observed == {"read": "held_request_violation",
                            "write": "held_request_violation"}
