"""Bounded pending-WRITE reset and late-ACK check for the opt-in AHB adapter."""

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
  integer edge_no = 0, accepted = 0;

  ahb_to_wishbone #(.HOLD_SINGLE_REQUEST(1'b1),
                    .REQUIRE_VALID_HTRANS(1'b1)) dut (.*);

  // Independent sink: an ACK is an accepted write only with a live request.
  always @(posedge HCLK) begin
    if (HRESETn && wb_cyc && wb_stb && wb_we && wb_ack) begin
      accepted <= accepted + 1;
      $display("SINK edge=%0d adr=%08x data=%08x sel=%x", edge_no,
               wb_adr, wb_dat_w, wb_wstrb);
    end
  end

  task automatic sample(input string phase);
    $display("TRACE %s %0d rst=%0d trans=%0d hready=%0d ack=%0d cyc=%0d stb=%0d we=%0d adr=%08x data=%08x sel=%x accepted=%0d hout=%0d resp=%0d completion=%0d",
             phase, edge_no, HRESETn, HTRANS, HREADY, wb_ack,
             wb_cyc, wb_stb, wb_we, wb_adr, wb_dat_w, wb_wstrb,
             accepted, HREADYOUT, HRESP, dut.ready);
  endtask

  task automatic tick;
    #5 sample("PRE");
    HCLK = 1;
    #1 sample("POST");
    edge_no++;
    #4 HCLK = 0;
  endtask

  initial begin
    tick(); // 0: reset
    HRESETn = 1;
    HADDR = 32'h00001084; HTRANS = 2'b10; HWRITE = 1; HREADY = 1;
    HWDATA = 32'h11223344; // address-phase sentinel
    tick(); // 1: first write request starts
    HTRANS = 0; HREADY = 0; HWDATA = 32'hd3a5c719;
    tick(); // 2: held request, no ACK, data-phase payload

    HRESETn = 0; // asynchronous cancellation before ACK
    #1 sample("ASYNC");
    wb_ack = 1; // late response while reset is held
    tick(); // 3
    HRESETn = 1; HREADY = 1; // IDLE despite HWRITE remaining high
    tick(); // 4: late ACK remains high across release
    wb_ack = 0;
    tick(); // 5: quiet IDLE

    HADDR = 32'h000010c8; HTRANS = 2'b10; HWDATA = 32'h55667788;
    tick(); // 6: second, distinguishable write request
    HTRANS = 0; HREADY = 0; HWDATA = 32'h9b42e6a1;
    tick(); // 7: second request held without ACK
    wb_ack = 1;
    tick(); // 8: only second write accepted
    wb_ack = 0; HREADY = 1;
    tick(); // 9: no duplicate completion or request
    $finish;
  end
endmodule
"""

ROW = re.compile(
    r"^TRACE (PRE|POST|ASYNC) (\d+) rst=(\d+) trans=(\d+) hready=(\d+) "
    r"ack=(\d+) cyc=(\d+) stb=(\d+) we=(\d+) adr=([0-9a-f]+) "
    r"data=([0-9a-f]+) sel=([0-9a-f]+) accepted=(\d+) hout=(\d+) "
    r"resp=(\d+) completion=(\d+)$", re.MULTILINE,
)
SINK = re.compile(r"^SINK edge=(\d+) adr=([0-9a-f]+) data=([0-9a-f]+) sel=([0-9a-f]+)$", re.MULTILINE)


def _trace(output):
    names = ("rst", "trans", "hready", "ack", "cyc", "stb", "we", "adr",
             "data", "sel", "accepted", "hout", "resp", "completion")
    hex_names = {"adr", "data", "sel"}
    rows = {}
    for match in ROW.finditer(output):
        phase, edge, *values = match.groups()
        rows[(phase, int(edge))] = {
            name: int(value, 16 if name in hex_names else 10)
            for name, value in zip(names, values)
        }
    expected = {(phase, edge) for phase in ("PRE", "POST") for edge in range(10)}
    assert set(rows) == expected | {("ASYNC", 3)}, output
    sink = [(int(edge), int(adr, 16), int(data, 16), int(sel, 16))
            for edge, adr, data, sel in SINK.findall(output)]
    return rows, sink


def test_reset_cancels_pending_write_and_late_ack():
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == ADAPTER_SHA256
    verilator = shutil.which("verilator")
    if verilator is None:
        pytest.fail("P4-A pending-WRITE reset evidence unavailable: verilator absent")
    with tempfile.TemporaryDirectory(prefix="p4a_ahb_reset_write_") as temp:
        root = Path(temp)
        bench = root / "tb.sv"
        bench.write_text(BENCH)
        obj = root / "obj"
        argv = [verilator, "--binary", "--timing", "--top-module", "tb",
                "--Wno-fatal", "--Mdir", str(obj), str(bench), str(ADAPTER)]
        print(f"COMPILE_ARGV {argv!r}")
        build = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        assert build.returncode == 0, f"{argv!r}\n{build.stdout}\n{build.stderr}"
        run_argv = [str(obj / "Vtb")]
        print(f"RUN_ARGV {run_argv!r}")
        run = subprocess.run(run_argv, capture_output=True, text=True, timeout=10)
        assert run.returncode == 0, f"{run_argv!r}\n{run.stdout}\n{run.stderr}"
        print("\n".join(line for line in run.stdout.splitlines()
                        if line.startswith(("TRACE ", "SINK "))))
        trace, sink = _trace(run.stdout)

    pre = lambda edge: trace[("PRE", edge)]
    post = lambda edge: trace[("POST", edge)]
    assert (pre(1)["trans"], pre(1)["hready"], pre(1)["hout"]) == (2, 1, 1)
    assert [(post(edge)["cyc"], post(edge)["stb"], post(edge)["we"],
             post(edge)["adr"], post(edge)["sel"], post(edge)["hout"])
            for edge in (1, 2)] == [(1, 1, 1, 0x1084, 0xF, 0)] * 2
    assert (pre(2)["data"], pre(2)["ack"], pre(2)["accepted"]) == (0xD3A5C719, 0, 0)
    assert (trace[("ASYNC", 3)]["rst"], trace[("ASYNC", 3)]["cyc"],
            trace[("ASYNC", 3)]["stb"], trace[("ASYNC", 3)]["hout"]) == (0, 0, 0, 0)
    assert all((trace[(phase, edge)]["cyc"], trace[(phase, edge)]["stb"],
                trace[(phase, edge)]["accepted"]) == (0, 0, 0)
               for phase in ("PRE", "POST") for edge in (3, 4, 5))
    assert (pre(3)["ack"], pre(4)["ack"], pre(4)["trans"],
            pre(4)["hready"], post(4)["hout"]) == (1, 1, 0, 1, 1)
    assert all(post(edge)["completion"] == 0 for edge in range(8))
    assert [(post(edge)["cyc"], post(edge)["stb"], post(edge)["we"],
             post(edge)["adr"], post(edge)["sel"], post(edge)["hout"])
            for edge in (6, 7)] == [(1, 1, 1, 0x10C8, 0xF, 0)] * 2
    assert (pre(8)["data"], pre(8)["ack"], pre(8)["cyc"], pre(8)["stb"]) == (0x9B42E6A1, 1, 1, 1)
    assert sink == [(8, 0x10C8, 0x9B42E6A1, 0xF)]
    assert [post(edge)["accepted"] for edge in range(10)] == [0] * 8 + [1, 1]
    assert [post(edge)["completion"] for edge in range(10)] == [0] * 8 + [1, 0]
    assert [(post(edge)["cyc"], post(edge)["stb"]) for edge in (8, 9)] == [(0, 0)] * 2
    assert all(trace[(phase, edge)]["resp"] == 0
               for phase in ("PRE", "POST") for edge in range(10))
