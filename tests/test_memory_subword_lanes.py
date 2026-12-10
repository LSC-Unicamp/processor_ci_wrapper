"""P1-B / Phase 1 §1B: frozen subword lane check for the accepted synthetic
32-bit classic non-pipelined SV Memory profile.

One real Verilator build of internal/memory.sv with DATA_WIDTH=32,
ACK_DELAY_CYCLES=2, STRICT_ADDRESS_CHECKS=1. The same compiled testbench is
run exactly twice (normal, then +wrong_lane) to demonstrate byte and halfword
mask positions and the exact response timing of the byte-masked delayed
responder:

  * seven operations, all at byte address 0x20, memory starts with no
    initialized image, so the first full write determines every byte:
      W sel=F 0x11223344; W sel=2 0x0000AA00 (byte lane 1); R => 0x1122AA44;
      W sel=C 0xBEEF0000 (upper half); R => 0xBEEFAA44;
      W sel=3 0x0000CCDD (lower half); R => 0xBEEFCCDD.
  * each request is driven at a negedge, held stable through its ACK edge,
    and followed by one idle negedge before the next request; requests are
    first sampled at edges 2,6,10,14,18,22,26 and ACKed exactly at edges
    4,8,12,16,20,24,28 (ACK edge = first-sample edge + ACK_DELAY_CYCLES).
  * +wrong_lane changes only the upper-half write's sel from 4'hC to 4'h3;
    the same positive oracle then shows its first mismatch at event index 3,
    field sel, and the following read (event index 4) returns 0x11220000
    instead of 0xBEEFAA44.

Memory-responder trace evidence only: no RISC-V ISA, real-core,
protocol-wide, directed-promotion, M1 or P1-B closure claim, and no
signature or production directed claim is made.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import unittest
from pathlib import Path

from test_memory_response_delay import _compile_testbench, _run_testbench

# Synthetic single-instance testbench, 32-bit data, no initialized image.
#
# clk posedge k occurs at t = 10k - 5, negedge k at t = 10k. Each operation
# is driven at a negedge, held stable (cyc/stb/we/sel/addr/data) through its
# ACK edge, deasserted at the following negedge, and the next request starts
# one idle negedge later. Operation i is driven at negedge 4i+1, first
# sampled at edge 4i+2, and ACKed exactly at edge 4i+4.
TESTBENCH_SV = '''
module tb;
    logic clk = 0;
    always #5 clk = ~clk;

    logic cyc = 0, stb = 0, we = 0;
    logic [3:0] sel = 4'h0;
    logic [31:0] addr = 32'h0, wdata = 32'h0;
    logic [31:0] rdata;
    logic ack;

    Memory #(.DATA_WIDTH(32), .ACK_DELAY_CYCLES(2),
             .STRICT_ADDRESS_CHECKS(1'b1)) dut (
        .clk(clk), .cyc_i(cyc), .stb_i(stb), .we_i(we), .sel_i(sel),
        .addr_i(addr), .data_i(wdata), .data_o(rdata), .ack_o(ack)
    );

    // +wrong_lane changes only the upper-half write's sel: 4'hC -> 4'h3.
    logic [3:0] upper_sel = 4'hC;
    initial begin
        if ($test$plusargs("wrong_lane"))
            upper_sel = 4'h3;
    end

    integer cycle = 0;
    always @(posedge clk) begin
        cycle = cycle + 1;
        // Pre-edge ACK sample, race-free: ack is a function of registers
        // updated with NBA (so this reads pre-edge values), and the bus
        // fields are stable since the negedge that drove the request.
        if (ack)
            $display("ACK_EVENT:%0d,%b,%1h,%08h,%08h,%08h",
                     cycle, we, sel, addr, wdata, rdata);
    end

    task automatic drive_op(input integer op);
        begin
            case (op)
                0: begin we = 1; sel = 4'hF; wdata = 32'h11223344; end
                1: begin we = 1; sel = 4'h2; wdata = 32'h0000AA00; end
                2: begin we = 0; sel = 4'hF; wdata = 32'h00000000; end
                3: begin we = 1; sel = upper_sel; wdata = 32'hBEEF0000; end
                4: begin we = 0; sel = 4'hF; wdata = 32'h00000000; end
                5: begin we = 1; sel = 4'h3; wdata = 32'h0000CCDD; end
                6: begin we = 0; sel = 4'hF; wdata = 32'h00000000; end
                default: $fatal(1, "bad op %0d", op);
            endcase
            addr = 32'h20;
            cyc = 1; stb = 1;
        end
    endtask

    initial begin : stim
        @(negedge clk);  // negedge 1: drive op 0, first sampled at edge 2
        for (int op = 0; op < 7; op = op + 1) begin
            drive_op(op);               // driven at negedge 4*op + 1
            repeat (3) @(negedge clk);  // held through ACK edge 4*op + 4
            cyc = 0; stb = 0; we = 0;   // deassert: bus idle from this negedge
            @(negedge clk);             // one idle negedge before next request
        end
        repeat (2) @(negedge clk);
        $display("SIM_DONE");
        $finish;
    end

    initial begin
        #1000;
        $display("WATCHDOG_TIMEOUT");
        $fatal(1, "testbench watchdog expired");
    end
endmodule
'''

# Frozen oracle: one entry per ACK event, in order. Fields are
# (ack_cycle, we, sel, addr, wdata, rdata); rdata is the expected pre-edge
# read data at the ACK edge (zero for writes, whose data_o is gated off).
# First-sample edges are 2, 6, 10, 14, 18, 22, 26 (ACK edge minus 2).
_FIELDS = ('cycle', 'we', 'sel', 'addr', 'wdata', 'rdata')
EXPECTED_EVENTS = (
    (4, 1, 0xF, 0x20, 0x11223344, 0x00000000),
    (8, 1, 0x2, 0x20, 0x0000AA00, 0x00000000),
    (12, 0, 0xF, 0x20, 0x00000000, 0x1122AA44),
    (16, 1, 0xC, 0x20, 0xBEEF0000, 0x00000000),
    (20, 0, 0xF, 0x20, 0x00000000, 0xBEEFAA44),
    (24, 1, 0x3, 0x20, 0x0000CCDD, 0x00000000),
    (28, 0, 0xF, 0x20, 0x00000000, 0xBEEFCCDD),
)

_ACK_RE = re.compile(
    r'^ACK_EVENT:(\d+),([01]),([0-9a-fA-F]),([0-9a-fA-F]{8}),'
    r'([0-9a-fA-F]{8}),([0-9a-fA-F]{8})$'
)


def _parse_ack_events(stdout):
    """Parse ACK_EVENT log lines into (cycle, we, sel, addr, wdata, rdata).

    Malformed ACK_EVENT lines raise instead of being skipped, so a broken
    or corrupted trace can never pass silently.
    """
    events = []
    for line in stdout.splitlines():
        if not line.startswith('ACK_EVENT:'):
            continue
        match = _ACK_RE.match(line)
        if match is None:
            raise AssertionError(f'malformed ACK_EVENT line: {line!r}')
        cycle, we, sel, addr, wdata, rdata = match.groups()
        events.append((int(cycle), int(we), int(sel, 16), int(addr, 16),
                       int(wdata, 16), int(rdata, 16)))
    return events


def _first_mismatch(events):
    """Compare parsed events against the frozen oracle, field by field.

    Returns None when every event matches, otherwise a tuple
    (event_index, field, expected, actual); event_index is None for an
    ACK-count mismatch (an extra or missing ACK edge).
    """
    if len(events) != len(EXPECTED_EVENTS):
        return (None, 'ack_count', len(EXPECTED_EVENTS), len(events))
    for index, (event, expected) in enumerate(zip(events, EXPECTED_EVENTS)):
        for pos, field in enumerate(_FIELDS):
            if event[pos] != expected[pos]:
                return (index, field, expected[pos], event[pos])
    return None


@unittest.skipUnless(shutil.which('verilator'), 'Verilator unavailable')
class MemorySubwordLaneTests(unittest.TestCase):
    """One compiled testbench, exactly two runs: normal and +wrong_lane."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix='memory-subword-lanes-')
        cls.root = Path(cls._tmp.name)
        cls.executable = _compile_testbench(cls.root, TESTBENCH_SV)
        cls.normal_events = cls._simulate()
        cls.wrong_lane_events = cls._simulate('+wrong_lane')

    @classmethod
    def _simulate(cls, *args):
        proc = _run_testbench(cls.executable, cls.root, *args)
        if proc.returncode != 0:
            raise AssertionError(
                f'simulation {args or ("(normal)",)} failed:\n'
                f'{proc.stdout}\n{proc.stderr}')
        if 'WATCHDOG_TIMEOUT' in proc.stdout:
            raise AssertionError('watchdog expired:\n' + proc.stdout)
        if 'SIM_DONE' not in proc.stdout:
            raise AssertionError('testbench did not finish:\n' + proc.stdout)
        return _parse_ack_events(proc.stdout)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_normal_run_matches_frozen_oracle(self):
        """Exactly seven ordered ACK edges at 4,8,...,28 with the frozen
        byte/halfword mask positions, stable fields, and read values."""
        events = self.normal_events
        self.assertEqual(len(events), len(EXPECTED_EVENTS),
                         f'expected 7 ACK edges, got {len(events)}: {events}')
        self.assertEqual([event[0] for event in events],
                         [entry[0] for entry in EXPECTED_EVENTS],
                         'ACK edges are not exactly 4,8,12,16,20,24,28')
        self.assertIsNone(_first_mismatch(events))
        # Byte/halfword lane evidence (pre-edge read data at each ACK edge):
        # after the sel=2 byte-lane-1 write; after the sel=C upper-half
        # write; after the sel=3 lower-half write.
        self.assertEqual(events[2][5], 0x1122AA44)
        self.assertEqual(events[4][5], 0xBEEFAA44)
        self.assertEqual(events[6][5], 0xBEEFCCDD)

    def test_wrong_lane_run_diverges_at_upper_half_sel(self):
        """+wrong_lane keeps timing but moves the upper-half write to the
        low lanes: first mismatch is event index 3, field sel; the next
        read returns 0x11220000 instead of 0xBEEFAA44."""
        events = self.wrong_lane_events
        self.assertEqual(len(events), len(EXPECTED_EVENTS),
                         f'expected 7 ACK edges, got {len(events)}: {events}')
        self.assertEqual([event[0] for event in events],
                         [entry[0] for entry in EXPECTED_EVENTS],
                         'wrong-lane run changed ACK edge timing')
        self.assertEqual(_first_mismatch(events), (3, 'sel', 0xC, 0x3))
        # The sel=3 upper-half write stored 0x00000000's low bytes instead
        # of 0xBEEF, so the following read shows the corrupted word.
        self.assertEqual(events[4][5], 0x11220000)
        self.assertNotEqual(events[4][5], 0xBEEFAA44)
        # Events before the corrupted write, and the identical lower-half
        # write request itself, still match the frozen oracle.
        for index in (0, 1, 2, 5):
            self.assertEqual(events[index], EXPECTED_EVENTS[index],
                             f'event {index} diverged unexpectedly')
        # Downstream effect: the final read keeps the original 0x1122 high
        # half because 0xBEEF never landed there.
        self.assertEqual(events[6][5], 0x1122CCDD)

    def test_parser_rejects_malformed_and_missing_ack_lines(self):
        """A malformed ACK_EVENT line fails; a missing line (empty log) is a
        count mismatch, never a silent pass."""
        good = 'ACK_EVENT:4,1,f,00000020,11223344,00000000'
        self.assertEqual(_parse_ack_events(good),
                         [(4, 1, 0xF, 0x20, 0x11223344, 0)])
        for bad in (
            'ACK_EVENT:4,1,f,00000020,11223344',           # truncated
            'ACK_EVENT:x,1,f,00000020,11223344,00000000',  # non-numeric cycle
            'ACK_EVENT:4,2,f,00000020,11223344,00000000',  # we not 0/1
            'ACK_EVENT:4,1,ff,00000020,11223344,00000000',  # sel too wide
            'ACK_EVENT:4,1,f,00000020,11223344,0000000',   # short rdata
        ):
            with self.subTest(line=bad):
                with self.assertRaises(AssertionError):
                    _parse_ack_events(bad)
        self.assertEqual(_first_mismatch([]),
                         (None, 'ack_count', len(EXPECTED_EVENTS), 0))


if __name__ == '__main__':
    unittest.main()
