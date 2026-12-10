"""WRAP-01 / M1: deterministic delayed memory responder evidence.

Real-Verilator synthetic testbench compiling internal/memory.sv directly.
Exercises:
  * default ACK_DELAY_CYCLES=0: immediate combinational ACK, unchanged
    read/write behavior (byte-compatible default path),
  * ACK_DELAY_CYCLES=2: exact ACK edge timing (request first sampled at
    edge N is ACKed immediately before rising edge N+2, which is the single
    completion edge), stable read data from the captured address, one
    byte-masked write verified by readback, and a canceled request that
    produces neither write nor ACK.

Trace-level evidence only: no protocol-compliance claim.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MEMORY_SV = REPO_ROOT / 'internal' / 'memory.sv'

# Synthetic dual-instance testbench.
#
# clk posedge k occurs at t = 10k - 5, negedge k at t = 10k. All stimulus is
# driven just after a negedge so it is stable for the following posedge; the
# EDGE sampler reads ack/data at each posedge (pre-edge values, race-free).
#
# d0: default parameters (ACK_DELAY_CYCLES = 0).
#   W0 write 0x40 sel=F data=0x11111111, first sampled at edge 10,
#   held through edge 11, deasserted before edge 12.
#   R0 read  0x40, first sampled at edge 14, held through edge 15.
# d2: ACK_DELAY_CYCLES = 2.
#   W1 write 0x80 sel=E data=0xAABBCCDD, first sampled at edge 20,
#   completes at edge 22.
#   W2 write 0x100 sel=F data=0x55555555 (sentinel), first sampled at
#   edge 30, completes at edge 32.
#   W3 write 0xC0 sel=F data=0x12345678, first sampled at edge 40,
#   completes at edge 42.
#   R1 read 0xC0, first sampled at edge 50, completes at edge 52.
#   C1 write 0x100 sel=F data=0xDEADBEEF, first sampled at edge 60,
#   deasserted before edge 62 -> canceled in the final wait cycle, no write/ACK.
#   R2 read 0x80, first sampled at edge 70, completes at edge 72.
TESTBENCH_SV = '''
module tb;
    logic clk = 0;
    always #5 clk = ~clk;

    // Instance 1: default parameters (zero-delay, combinational ACK).
    logic        cyc_d0 = 0, stb_d0 = 0, we_d0 = 0;
    logic [3:0]  sel_d0;
    logic [31:0] addr_d0, data_d0_i, data_d0_o;
    logic        ack_d0;
    Memory dut_d0 (
        .clk(clk), .cyc_i(cyc_d0), .stb_i(stb_d0), .we_i(we_d0),
        .sel_i(sel_d0), .addr_i(addr_d0), .data_i(data_d0_i),
        .data_o(data_d0_o), .ack_o(ack_d0)
    );

    // Instance 2: opt-in two-cycle delayed responder.
    logic        cyc_d2 = 0, stb_d2 = 0, we_d2 = 0;
    logic [3:0]  sel_d2;
    logic [31:0] addr_d2, data_d2_i, data_d2_o;
    logic        ack_d2;
    Memory #(.ACK_DELAY_CYCLES(2)) dut_d2 (
        .clk(clk), .cyc_i(cyc_d2), .stb_i(stb_d2), .we_i(we_d2),
        .sel_i(sel_d2), .addr_i(addr_d2), .data_i(data_d2_i),
        .data_o(data_d2_o), .ack_o(ack_d2)
    );

    integer edge_count = 0;
    always @(posedge clk) begin
        edge_count = edge_count + 1;
        $display("EDGE:d0,%0d,%b,%08h", edge_count, ack_d0, data_d0_o);
        $display("EDGE:d2,%0d,%b,%08h", edge_count, ack_d2, data_d2_o);
    end

    initial begin : d0_stim
        @(negedge clk); @(negedge clk); @(negedge clk); @(negedge clk);
        @(negedge clk); @(negedge clk); @(negedge clk); @(negedge clk);
        @(negedge clk);  // negedge 9: W0 first sampled at edge 10
        cyc_d0 = 1; stb_d0 = 1; we_d0 = 1; sel_d0 = 4'hF;
        addr_d0 = 32'h40; data_d0_i = 32'h11111111;
        repeat (2) @(negedge clk);  // negedge 11: deassert before edge 12
        cyc_d0 = 0; stb_d0 = 0; we_d0 = 0;
        repeat (2) @(negedge clk);  // negedge 13: R0 first sampled at edge 14
        cyc_d0 = 1; stb_d0 = 1; we_d0 = 0; sel_d0 = 4'hF;
        addr_d0 = 32'h40;
        repeat (2) @(negedge clk);  // negedge 15: deassert before edge 16
        cyc_d0 = 0; stb_d0 = 0;
    end

    initial begin : d2_stim
        repeat (19) @(negedge clk);  // negedge 19: W1 sampled at edge 20
        cyc_d2 = 1; stb_d2 = 1; we_d2 = 1; sel_d2 = 4'hE;
        addr_d2 = 32'h80; data_d2_i = 32'hAABBCCDD;
        repeat (3) @(negedge clk);  // negedge 22: deassert after edge-22 ACK
        cyc_d2 = 0; stb_d2 = 0; we_d2 = 0;
        repeat (7) @(negedge clk);  // negedge 29: W2 sampled at edge 30
        cyc_d2 = 1; stb_d2 = 1; we_d2 = 1; sel_d2 = 4'hF;
        addr_d2 = 32'h100; data_d2_i = 32'h55555555;
        repeat (3) @(negedge clk);  // negedge 32
        cyc_d2 = 0; stb_d2 = 0; we_d2 = 0;
        repeat (7) @(negedge clk);  // negedge 39: W3 sampled at edge 40
        cyc_d2 = 1; stb_d2 = 1; we_d2 = 1; sel_d2 = 4'hF;
        addr_d2 = 32'hC0; data_d2_i = 32'h12345678;
        repeat (3) @(negedge clk);  // negedge 42
        cyc_d2 = 0; stb_d2 = 0; we_d2 = 0;
        repeat (7) @(negedge clk);  // negedge 49: R1 sampled at edge 50
        cyc_d2 = 1; stb_d2 = 1; we_d2 = 0; sel_d2 = 4'hF;
        addr_d2 = 32'hC0;
        repeat (3) @(negedge clk);  // negedge 52
        cyc_d2 = 0; stb_d2 = 0;
        repeat (7) @(negedge clk);  // negedge 59: C1 sampled at edge 60
        cyc_d2 = 1; stb_d2 = 1; we_d2 = 1; sel_d2 = 4'hF;
        addr_d2 = 32'h100; data_d2_i = 32'hDEADBEEF;
        repeat (2) @(negedge clk);  // negedge 61: deassert before edge 62
        cyc_d2 = 0; stb_d2 = 0; we_d2 = 0;  // cancels in the final wait cycle
        repeat (8) @(negedge clk);  // negedge 69: R2 sampled at edge 70
        cyc_d2 = 1; stb_d2 = 1; we_d2 = 0; sel_d2 = 4'hF;
        addr_d2 = 32'h80;
        repeat (3) @(negedge clk);  // negedge 72
        cyc_d2 = 0; stb_d2 = 0;
        repeat (2) @(negedge clk);  // negedge 74: readback after all edges
        $display("READBACK:d2_0x80,0x%08h", dut_d2.memory[8'h20]);
        $display("READBACK:d2_0xC0,0x%08h", dut_d2.memory[8'h30]);
        $display("READBACK:d2_0x100,0x%08h", dut_d2.memory[8'h40]);
        $display("READBACK:d0_0x40,0x%08h", dut_d0.memory[8'h10]);
        $finish;
    end

    initial begin
        #2000;
        $display("WATCHDOG_TIMEOUT");
        $fatal(1, "testbench watchdog expired");
    end
endmodule
'''

STRICT_ADDRESS_TESTBENCH_SV = '''
module tb;
    logic clk = 0;
    always #5 clk = ~clk;

    logic cyc = 0, we = 0, ack;
    logic [7:0] sel = 8'hFF;
    logic [31:0] addr;
    logic [63:0] rdata;

    Memory #(.MEMORY_SIZE(68), .DATA_WIDTH(64), .ACK_DELAY_CYCLES(2),
             .STRICT_ADDRESS_CHECKS(1'b1)) dut (
        .clk(clk), .cyc_i(cyc), .stb_i(cyc), .we_i(we), .sel_i(sel),
        .addr_i(addr), .data_i(64'h01234567_89ABCDEF), .data_o(rdata), .ack_o(ack)
    );

    initial begin
        if (!$value$plusargs("address=%h", addr))
            $fatal(1, "missing test address");
        if ($test$plusargs("low_lanes"))
            sel = 8'h0F;

        @(negedge clk);
        cyc = 1;
        we = 1;
        do @(posedge clk); while (!ack);
        $display("STRICT_WRITE_ACK");

        @(negedge clk);
        we = 0;
        do @(posedge clk); while (!ack);
        $display("STRICT_READBACK:0x%016h", rdata);
        $finish;
    end

    initial begin
        #200;
        $fatal(1, "WATCHDOG_TIMEOUT");
    end
endmodule
'''

SEEDED_CANCELLATION_TESTBENCH_SV = '''
module tb;
    logic clk = 0;
    always #5 clk = ~clk;

    logic cyc = 0, we = 0, ack;
    logic [31:0] addr, wdata, rdata;
    integer cycle = 0;

    Memory #(.ACK_DELAY_CYCLES(5), .ACK_DELAY_SEED(32'd2)) dut (
        .clk(clk), .cyc_i(cyc), .stb_i(cyc), .we_i(we), .sel_i(4'hF),
        .addr_i(addr), .data_i(wdata), .data_o(rdata), .ack_o(ack)
    );

    always @(posedge clk) begin
        cycle = cycle + 1;
        if (ack)
            $display("SEEDED_ACK:%0d,%b,%08h", cycle, we, rdata);
    end

    initial begin
        @(negedge clk);
        // First sample at edge 2. Withdraw in the last wait cycle before edge 6.
        cyc = 1;
        we = 1;
        addr = 32'h24;
        wdata = 32'hDEADBEEF;
        repeat (4) @(negedge clk);
        cyc = 0;

        // The next request at edge 9 still uses the first four-cycle wait.
        repeat (3) @(negedge clk);
        cyc = 1;
        addr = 32'h20;
        wdata = 32'h12345678;
        repeat (5) @(negedge clk);
        cyc = 0;

        // The read at edge 17 draws the second wait of one cycle.
        repeat (3) @(negedge clk);
        cyc = 1;
        we = 0;
        repeat (2) @(negedge clk);
        cyc = 0;
        repeat (3) @(negedge clk);
        $finish;
    end
endmodule
'''

_EDGE_RE = re.compile(r'EDGE:(d0|d2),(\d+),([01]),([0-9a-fA-F]{8})')
_READBACK_RE = re.compile(r'READBACK:(\w+),0x([0-9a-fA-F]{8})')


def _parse(stdout):
    edges = {'d0': {}, 'd2': {}}
    for tag, cycle, ack, data in _EDGE_RE.findall(stdout):
        edges[tag][int(cycle)] = (int(ack), int(data, 16))
    readback = {tag: int(value, 16) for tag, value in _READBACK_RE.findall(stdout)}
    return edges, readback


def _compile_testbench(root, source, timeout=120):
    shutil.copyfile(MEMORY_SV, root / 'memory.sv')
    (root / 'tb.sv').write_text(source, encoding='utf-8')
    build_dir = root / 'obj_dir'
    build_dir.mkdir(parents=True, exist_ok=True)
    verilator_cmd = [
        'verilator', '--cc', '--exe', '--build', '--timing', '--main',
        '-Wno-fatal', '-Wno-DECLFILENAME',
        '--top-module', 'tb', '--Mdir', str(build_dir),
        'tb.sv', 'memory.sv', '-CFLAGS', '-std=c++17',
    ]
    compile_proc = subprocess.run(
        verilator_cmd, cwd=root, capture_output=True, text=True,
        timeout=timeout,
    )
    if compile_proc.returncode != 0:
        raise AssertionError(
            'Verilator compilation failed:\n'
            f'STDOUT:\n{compile_proc.stdout}\n'
            f'STDERR:\n{compile_proc.stderr}'
        )
    return build_dir / 'Vtb'


def _run_testbench(executable, root, *args):
    return subprocess.run([str(executable), *args], cwd=root,
                          capture_output=True, text=True, timeout=120)


@unittest.skipUnless(shutil.which('verilator'), 'Verilator unavailable')
class MemoryResponseDelayTests(unittest.TestCase):
    """Real-Verilator synthetic tests for internal/memory.sv responders."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix='memory-response-delay-')
        cls.root = Path(cls._tmp.name)
        executable = _compile_testbench(cls.root, TESTBENCH_SV)
        cls.sim = _run_testbench(executable, cls.root)
        cls.edges, cls.readback = _parse(cls.sim.stdout)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_default_zero_delay_immediate_ack(self):
        """ACK_DELAY_CYCLES default 0: combinational ACK on the sampling edge
        itself, combinational read, write committed at the sampling edge."""
        d0 = self.edges['d0']
        self.assertTrue(d0, 'no EDGE records parsed from simulation output')
        ack_cycles = sorted(c for c, (ack, _) in d0.items() if ack)
        # W0 held across edges 10-11, R0 across edges 14-15: combinational
        # ACK is high on every held cycle and nowhere else.
        self.assertEqual(ack_cycles, [10, 11, 14, 15])
        # Combinational read data from 0x40 while R0 is active.
        self.assertEqual(d0[14][1], 0x11111111)
        self.assertEqual(d0[15][1], 0x11111111)
        # Write committed (readback of the d0 memory word).
        self.assertEqual(self.readback.get('d0_0x40'), 0x11111111)

    def test_delayed_ack_exact_edge_timing(self):
        """ACK_DELAY_CYCLES=2: each request first sampled at edge N is ACKed
        immediately before rising edge N+2 only; that edge is the single
        completion edge and no other cycle carries ACK."""
        d2 = self.edges['d2']
        ack_cycles = sorted(c for c, (ack, _) in d2.items() if ack)
        # First-sampled edges 20, 30, 40, 70 complete at +2. The request
        # first sampled at edge 60 is canceled and contributes no ACK.
        self.assertEqual(ack_cycles, [22, 32, 42, 52, 72])
        # The canceled request (first sampled at edge 60) contributes no ACK
        # up to the next request's first-sample edge 70; a late completion of
        # the canceled request would have ACKed at edge 62 at the latest.
        for cycle in range(60, 70):
            self.assertEqual(d2[cycle][0], 0,
                             f'ACK leaked into canceled-request window at edge {cycle}')
        # No ACK before the first request or after the last completion.
        self.assertEqual(d2[20][0], 0)
        self.assertEqual(d2[73][0], 0)

    def test_delayed_write_readback_and_cancel(self):
        """One byte-masked write per request (readback evidence), stable read
        data from the captured address, and a canceled request that leaves no
        write behind."""
        d2 = self.edges['d2']
        # Stable read data from the captured address during the stalled read
        # cycles (immediately before the completion edge) and at completion.
        self.assertEqual(d2[51][1], 0x12345678)
        self.assertEqual(d2[52][1], 0x12345678)
        self.assertEqual(d2[71][1], 0xAABBCC00)
        self.assertEqual(d2[72][1], 0xAABBCC00)
        # Byte-masked write: sel=0xE wrote bytes 1..3 of 0xAABBCCDD only.
        self.assertEqual(self.readback.get('d2_0x80'), 0xAABBCC00)
        self.assertEqual(self.readback.get('d2_0xC0'), 0x12345678)
        # Canceled request: sentinel 0x55555555 at 0x100 survives; the
        # canceled write of 0xDEADBEEF never committed.
        self.assertEqual(self.readback.get('d2_0x100'), 0x55555555)

    def test_negative_delay_rejected(self):
        """ACK_DELAY_CYCLES < 0 is rejected at elaboration/run time via
        $fatal; the simulation must not run to completion."""
        with tempfile.TemporaryDirectory(prefix='memory-negative-delay-') as td:
            root = Path(td)
            source = TESTBENCH_SV.replace(
                'Memory #(.ACK_DELAY_CYCLES(2)) dut_d2',
                'Memory #(.ACK_DELAY_CYCLES(-1)) dut_d2',
            )
            executable = _compile_testbench(root, source)
            run_proc = _run_testbench(executable, root)
            self.assertNotEqual(run_proc.returncode, 0,
                                'simulation must abort on negative delay')
            combined = run_proc.stdout + run_proc.stderr
            self.assertIn('ACK_DELAY_CYCLES', combined)
            self.assertNotIn('WATCHDOG_TIMEOUT', combined)

    def test_strict_address_checks_cover_the_full_beat(self):
        with tempfile.TemporaryDirectory(prefix='memory-strict-address-') as td:
            root = Path(td)
            executable = _compile_testbench(root, STRICT_ADDRESS_TESTBENCH_SV)

            last_valid = _run_testbench(executable, root, '+address=3c')
            self.assertEqual(last_valid.returncode, 0, last_valid.stderr)
            self.assertIn('STRICT_READBACK:0x0123456789abcdef', last_valid.stdout)

            crossing = 'Memory: out-of-range 8-byte access at 0x00000040 (capacity 68 bytes)'
            overflow = 'Memory: out-of-range 8-byte access at 0xfffffffc (capacity 68 bytes)'
            misaligned = 'Memory: misaligned byte address 0x00000012'
            for address, args, diagnostic in (
                ('40', ('+low_lanes',), crossing),
                ('fffffffc', (), overflow),
                ('12', (), misaligned),
            ):
                with self.subTest(address=address):
                    rejected = _run_testbench(executable, root, f'+address={address}', *args)
                    evidence = rejected.stdout + rejected.stderr
                    self.assertNotEqual(rejected.returncode, 0, evidence)
                    self.assertIn(diagnostic, evidence)
                    self.assertNotIn('STRICT_WRITE_ACK', evidence)
                    self.assertNotIn('WATCHDOG_TIMEOUT', evidence)

    def test_seeded_delay_repeats_without_advancing_on_cancellation_or_idle(self):
        expected = ['SEEDED_ACK:13,1,00000000', 'SEEDED_ACK:18,0,12345678']
        with tempfile.TemporaryDirectory(prefix='memory-seeded-cancel-') as td:
            root = Path(td)
            executable = _compile_testbench(root, SEEDED_CANCELLATION_TESTBENCH_SV)
            for run_index in range(2):
                with self.subTest(run=run_index):
                    simulation = _run_testbench(executable, root)
                    self.assertEqual(simulation.returncode, 0, simulation.stderr)
                    acknowledgments = [
                        line for line in simulation.stdout.splitlines()
                        if line.startswith('SEEDED_ACK:')
                    ]
                    self.assertEqual(acknowledgments, expected)


if __name__ == '__main__':
    unittest.main()
