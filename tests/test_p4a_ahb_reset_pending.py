"""Bounded reset and late-ACK edge check for the opt-in AHB SINGLE path."""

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
  logic [31:0] wb_dat_r = 0;
  logic wb_ack = 0;
  integer edge_no = 0;

  ahb_to_wishbone #(.HOLD_SINGLE_REQUEST(1'b1),
                    .REQUIRE_VALID_HTRANS(1'b1)) dut (.*);

  task automatic sample(input string phase);
    $display("TRACE %s %0d rst=%0d trans=%0d hready=%0d ack=%0d cyc=%0d stb=%0d adr=%08x ready=%0d rdata=%08x resp=%0d completion=%0d",
             phase, edge_no, HRESETn, HTRANS, HREADY, wb_ack,
             wb_cyc, wb_stb, wb_adr, HREADYOUT, HRDATA, HRESP, dut.ready);
  endtask

  task automatic tick;
    #5 HCLK = 1;
    #1 sample("POST");
    edge_no++;
    #4 HCLK = 0;
  endtask

  initial begin
    tick(); // edge 0: reset
    HRESETn = 1;
    HADDR = 32'h00001040;
    HTRANS = 2'b10; // NONSEQ
    HREADY = 1;
    tick(); // edge 1: request accepted, no ACK
    HTRANS = 0; HREADY = 0;
    tick(); // edge 2: request still pending

    // Reset before a response. The late ACK is not associated with an
    // active Wishbone request and must not complete the canceled transfer.
    HRESETn = 0;
    wb_ack = 1;
    wb_dat_r = 32'hdeadbeef;
    #1 sample("ASYNC");
    tick(); // edge 3: reset held with late ACK
    HRESETn = 1;
    HWRITE = 1; // IDLE must remain invalid despite write direction
    HREADY = 1;
    tick(); // edge 4: late ACK still high after reset release
    wb_ack = 0;
    tick(); // edge 5: quiet idle

    HWRITE = 0;
    HADDR = 32'h00001044;
    HTRANS = 2'b10; HREADY = 1;
    tick(); // edge 6: new request after reset
    HTRANS = 0; HREADY = 0;
    wb_ack = 1;
    wb_dat_r = 32'ha5c31d72;
    tick(); // edge 7: new request completes
    $finish;
  end
endmodule
"""

ROW = re.compile(
    r"^TRACE (POST|ASYNC) (\d+) rst=(\d+) trans=(\d+) hready=(\d+) "
    r"ack=(\d+) cyc=(\d+) stb=(\d+) adr=([0-9a-f]+) ready=(\d+) "
    r"rdata=([0-9a-f]+) resp=(\d+) completion=(\d+)$", re.MULTILINE,
)


def _trace(output):
    rows = {}
    for match in ROW.finditer(output):
        phase, edge, *values = match.groups()
        keys = ("rst", "trans", "hready", "ack", "cyc", "stb", "adr",
                "ready", "rdata", "resp", "completion")
        rows[(phase, int(edge))] = {
            key: int(value, 16) if key in {"adr", "rdata"} else int(value)
            for key, value in zip(keys, values)
        }
    assert set(rows) == {("POST", edge) for edge in range(8)} | {("ASYNC", 3)}, output
    return rows


def test_reset_cancels_pending_read_and_late_ack():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A reset evidence unavailable: verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_ahb_reset_") as temp:
        root = Path(temp)
        bench = root / "tb.sv"
        bench.write_text(BENCH)
        obj = root / "obj"
        argv = [verilator, "--binary", "--timing", "--top-module", "tb",
                "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        build = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, f"{argv!r}\n{build.stdout}\n{build.stderr}"
        run_argv = [str(obj / "Vtb")]
        run = subprocess.run(run_argv, capture_output=True, text=True, timeout=10)
        assert run.returncode == 0, f"{run_argv!r}\n{run.stdout}\n{run.stderr}"
        print("\n".join(line for line in run.stdout.splitlines()
                        if line.startswith("TRACE ")))
        trace = _trace(run.stdout)

    post = lambda edge: trace[("POST", edge)]
    assert [(post(edge)["cyc"], post(edge)["stb"], post(edge)["adr"])
            for edge in (1, 2)] == [(1, 1, 0x1040)] * 2
    assert [post(edge)["ready"] for edge in (1, 2)] == [0, 0]
    assert (trace[("ASYNC", 3)]["rst"], trace[("ASYNC", 3)]["cyc"],
            trace[("ASYNC", 3)]["stb"], trace[("ASYNC", 3)]["ready"]) == (0, 0, 0, 0)
    assert all((post(edge)["cyc"], post(edge)["stb"]) == (0, 0)
               for edge in (3, 4, 5))
    assert post(4)["ack"] == 1 and post(4)["trans"] == 0
    assert [post(edge)["rdata"] for edge in (3, 4, 5)] == [post(2)["rdata"]] * 3
    assert [post(edge)["completion"] for edge in (0, 1, 2, 3, 4, 5, 6, 7)] == [0, 0, 0, 0, 0, 0, 0, 1]
    assert (post(6)["cyc"], post(6)["stb"], post(6)["adr"],
            post(6)["ready"]) == (1, 1, 0x1044, 0)
    assert (post(7)["cyc"], post(7)["stb"], post(7)["rdata"],
            post(7)["ready"]) == (0, 0, 0xA5C31D72, 1)
    assert all(post(edge)["resp"] == 0 for edge in range(8))
