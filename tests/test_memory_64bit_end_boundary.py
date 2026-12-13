"""Bounded strict 64-bit endpoint check for the synthetic SV responder.

One compiled fixture exercises the default zero-delay path at the final legal
4096-byte beat, its 4-byte sliding overlap, byte masks, and the next rejected
base. This does not establish physical storage or a 64-to-32 core bridge.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from test_memory_response_delay import MEMORY_SV, _compile_testbench, _run_testbench


MEMORY_SHA256 = "eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a"

TESTBENCH = r"""
module tb;
    logic clk = 0;
    always #5 clk = ~clk;
    logic cyc = 0, stb = 0, we = 0;
    logic [7:0] sel = 0;
    logic [31:0] addr = 0;
    logic [63:0] wdata = 0;
    logic [63:0] rdata;
    logic ack;

    Memory #(.DATA_WIDTH(64), .STRICT_ADDRESS_CHECKS(1'b1)) dut (
        .clk(clk), .cyc_i(cyc), .stb_i(stb), .we_i(we), .sel_i(sel),
        .addr_i(addr), .data_i(wdata), .data_o(rdata), .ack_o(ack)
    );

    task automatic write_beat(input logic [31:0] a,
                              input logic [7:0] mask,
                              input logic [63:0] value);
        @(negedge clk);
        addr = a; sel = mask; wdata = value; we = 1; cyc = 1; stb = 1;
        #1;
        if (ack !== 1'b1) $fatal(1, "missing zero-delay write ACK at %h", a);
        @(posedge clk);
        @(negedge clk);
        cyc = 0; stb = 0; we = 0;
        #1;
        if (ack !== 1'b0) $fatal(1, "ACK leaked after write");
    endtask

    task automatic read_beat(input logic [31:0] a,
                             input logic [63:0] expected);
        @(negedge clk);
        addr = a; sel = 8'hff; we = 0; cyc = 1; stb = 1;
        #1;
        if (ack !== 1'b1 || rdata !== expected)
            $fatal(1, "read mismatch at %h: ACK=%b data=%h expected=%h",
                   a, ack, rdata, expected);
        $display("READ:%08h,%016h", a, rdata);
        @(negedge clk);
        cyc = 0; stb = 0;
        #1;
        if (ack !== 1'b0) $fatal(1, "ACK leaked after read");
    endtask

    initial begin
        if ($test$plusargs("negative_range")) begin
            @(negedge clk);
            addr = 32'hffc; sel = 8'h01; wdata = 64'hdeadbeef;
            we = 1; cyc = 1; stb = 1;
            #1;
            if (ack !== 1'b0) $fatal(1, "invalid beat acknowledged");
            @(posedge clk);
            #1;
            $fatal(1, "RANGE_NOT_REJECTED");
        end else begin
            write_beat(32'hff4, 8'hff, 64'h1122334455667788);
            write_beat(32'hff8, 8'hf0, 64'haabbccddeeff0011);
            write_beat(32'hff8, 8'h03, 64'h0000000000009988);
            read_beat(32'hff4, 64'h1122998855667788);
            read_beat(32'hff8, 64'haabbccdd11229988);
            $display("END_BOUNDARY_PASS");
            $finish;
        end
    end

    initial begin
        #300;
        $fatal(1, "WATCHDOG_TIMEOUT");
    end
endmodule
"""


@unittest.skipUnless(shutil.which("verilator"), "Verilator unavailable")
class Memory64BitEndBoundaryTests(unittest.TestCase):
    def test_last_beat_masked_overlap_and_next_base_rejected(self) -> None:
        self.assertEqual(hashlib.sha256(MEMORY_SV.read_bytes()).hexdigest(), MEMORY_SHA256)
        with tempfile.TemporaryDirectory(prefix="memory-64bit-end-") as directory:
            root = Path(directory)
            executable = _compile_testbench(root, TESTBENCH)
            positive = _run_testbench(executable, root)
            self.assertEqual(positive.returncode, 0, positive.stdout + positive.stderr)
            self.assertIn("READ:00000ff4,1122998855667788", positive.stdout)
            self.assertIn("READ:00000ff8,aabbccdd11229988", positive.stdout)
            self.assertIn("END_BOUNDARY_PASS", positive.stdout)
            negative = _run_testbench(executable, root, "+negative_range")
            combined = negative.stdout + negative.stderr
            self.assertNotEqual(negative.returncode, 0, combined)
            self.assertIn("Memory: out-of-range 8-byte access at 0x00000ffc", combined)
            self.assertNotIn("RANGE_NOT_REJECTED", combined)
            self.assertNotIn("WATCHDOG_TIMEOUT", combined)
            self.assertNotIn("END_BOUNDARY_PASS", combined)


if __name__ == "__main__":
    unittest.main()
