"""P4-B / Phase 1 §1B: frozen 64-bit width/lane check for the accepted
synthetic 64-bit classic non-pipelined SV Memory profile (base 11cfc52).

One real Verilator build of internal/memory.sv with DATA_WIDTH=64,
ACK_DELAY_CYCLES=2, STRICT_ADDRESS_CHECKS=1 (source SHA-256 pinned and
asserted before compiling). The same compiled testbench is
run exactly twice (normal, then +mutated_payload) to demonstrate the 64-bit
lane layout and the exact response timing of the byte-masked delayed
responder:

  * five operations, all at byte address 0x40 (one selected 64-bit beat,
    8-byte aligned), memory starts with no initialized image, so the first
    full write determines every byte:
      W sel=FF 0x1111111122222222 (low word 0x22222222, high word
      0x11111111); R => 0x1111111122222222 (proves the low word comes from
      data[31:0] and the high word from data[63:32]; a swapped bridge would
      read 0x2222222211111111); W sel=02 0x000000000000AA00 (low-half byte
      1); W sel=20 0x0000A50000000000 (beat byte 5, high word byte 1);
      R => 0x1111A5112222AA22.
  * each request is driven at a negedge, held stable through its ACK edge,
    and followed by one idle negedge before the next request; requests are
    first sampled at edges 2,6,10,14,18 and ACKed exactly at edges
    4,8,12,16,20 (ACK edge = first-sample edge + ACK_DELAY_CYCLES). The
    per-edge log carries ACK=1 at exactly those five edges and at no other
    sampled edge: one ACK per request, no early or leaked ACK.
  * +mutated_payload changes only the high-half write's payload byte 5
    (0xA5 -> 0xA6); the same positive oracle then shows its first mismatch
    at event index 3, field wdata, and the following read (event index 4)
    returns 0x1111A6112222AA22, whose differing-byte set against the frozen
    readback is exactly byte 5.

8-byte alignment is unproven by this test: the bench only drives the
8-byte-aligned address 0x40, and the responder's STRICT_ADDRESS_CHECKS=1
path enforces only word alignment (addr_i[1:0] == 2'b00) plus whole-beat
range, so this test neither exercises nor establishes beat (8-byte)
alignment enforcement.

Memory-responder trace evidence only: no RISC-V ISA, real-core,
64-to-32 core-bridge or memory-topology, protocol-wide, directed-promotion,
M1/M2/P4-B closure, CFG-02, new frozen-gate, or production claim is made.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from test_memory_response_delay import MEMORY_SV, _compile_testbench, _run_testbench

# Pinned SHA-256 of the frozen internal/memory.sv this evidence describes
# (accepted base 11cfc52). The test refuses to compile if it drifted.
MEMORY_SHA256 = 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a'

# Synthetic single-instance testbench, 64-bit data, no initialized image.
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
    logic [7:0] sel = 8'h00;
    logic [31:0] addr = 32'h0;
    logic [63:0] wdata = 64'h0;
    logic [63:0] rdata;
    logic ack;

    Memory #(.DATA_WIDTH(64), .ACK_DELAY_CYCLES(2),
             .STRICT_ADDRESS_CHECKS(1'b1)) dut (
        .clk(clk), .cyc_i(cyc), .stb_i(stb), .we_i(we), .sel_i(sel),
        .addr_i(addr), .data_i(wdata), .data_o(rdata), .ack_o(ack)
    );

    // +mutated_payload changes only the high-half write's payload byte 5:
    // 0xA5 -> 0xA6. Timing, sel, and address are unchanged.
    logic [63:0] high_wdata = 64'h0000A50000000000;
    initial begin
        if ($test$plusargs("mutated_payload"))
            high_wdata = 64'h0000A60000000000;
    end

    integer cycle = 0;
    always @(posedge clk) begin
        cycle = cycle + 1;
        // Pre-edge ACK sample, race-free: ack is a function of registers
        // updated with NBA (so this reads pre-edge values), and the bus
        // fields are stable since the negedge that drove the request.
        $display("EDGE:%0d,%b", cycle, ack);
        if (ack)
            $display("ACK_EVENT:%0d,%b,%02h,%08h,%016h,%016h",
                     cycle, we, sel, addr, wdata, rdata);
    end

    task automatic drive_op(input integer op);
        begin
            case (op)
                0: begin we = 1; sel = 8'hFF; wdata = 64'h1111111122222222; end
                1: begin we = 0; sel = 8'hFF; wdata = 64'h0000000000000000; end
                2: begin we = 1; sel = 8'h02; wdata = 64'h000000000000AA00; end
                3: begin we = 1; sel = 8'h20; wdata = high_wdata; end
                4: begin we = 0; sel = 8'hFF; wdata = 64'h0000000000000000; end
                default: $fatal(1, "bad op %0d", op);
            endcase
            addr = 32'h40;
            cyc = 1; stb = 1;
        end
    endtask

    initial begin : stim
        @(negedge clk);  // negedge 1: drive op 0, first sampled at edge 2
        for (int op = 0; op < 5; op = op + 1) begin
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
# First-sample edges are 2, 6, 10, 14, 18 (ACK edge minus 2). The final
# readback 0x1111A5112222AA22 places the sel=0x02 byte (0xAA) in low-word
# byte 1 and the sel=0x20 byte (0xA5) in high-word byte 1, fixing the
# low/high 32-bit word order and both lane byte-select positions.
_FIELDS = ('cycle', 'we', 'sel', 'addr', 'wdata', 'rdata')
EXPECTED_EVENTS = (
    (4, 1, 0xFF, 0x40, 0x1111111122222222, 0x0000000000000000),
    (8, 0, 0xFF, 0x40, 0x0000000000000000, 0x1111111122222222),
    (12, 1, 0x02, 0x40, 0x000000000000AA00, 0x0000000000000000),
    (16, 1, 0x20, 0x40, 0x0000A50000000000, 0x0000000000000000),
    (20, 0, 0xFF, 0x40, 0x0000000000000000, 0x1111A5112222AA22),
)

# The five completion edges, and nothing else may carry ACK.
EXPECTED_ACK_EDGES = (4, 8, 12, 16, 20)

_ACK_RE = re.compile(
    r'^ACK_EVENT:(\d+),([01]),([0-9a-fA-F]{2}),([0-9a-fA-F]{8}),'
    r'([0-9a-fA-F]{16}),([0-9a-fA-F]{16})$'
)
_EDGE_RE = re.compile(r'^EDGE:(\d+),([01])$')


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


def _parse_edge_acks(stdout):
    """Parse the per-edge ACK log into {cycle: ack} for every sampled edge."""
    edges = {}
    for line in stdout.splitlines():
        if not line.startswith('EDGE:'):
            continue
        match = _EDGE_RE.match(line)
        if match is None:
            raise AssertionError(f'malformed EDGE line: {line!r}')
        cycle, ack = match.groups()
        edges[int(cycle)] = int(ack)
    return edges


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


def _differing_bytes(expected, actual):
    """Byte positions (0 = least significant) where two 64-bit values differ."""
    return [position for position in range(8)
            if (expected >> (8 * position)) & 0xFF
            != (actual >> (8 * position)) & 0xFF]


@unittest.skipUnless(shutil.which('verilator'), 'Verilator unavailable')
class Memory64BitLaneTests(unittest.TestCase):
    """One compiled testbench, exactly two runs: normal and +mutated_payload."""

    @classmethod
    def setUpClass(cls):
        digest = hashlib.sha256(MEMORY_SV.read_bytes()).hexdigest()
        if digest != MEMORY_SHA256:
            raise AssertionError(
                f'internal/memory.sv drifted from the frozen source: '
                f'{digest} != {MEMORY_SHA256}')
        cls._tmp = tempfile.TemporaryDirectory(prefix='memory-64bit-lanes-')
        cls.root = Path(cls._tmp.name)
        cls.executable = _compile_testbench(cls.root, TESTBENCH_SV)
        cls.normal = cls._simulate()
        cls.mutated = cls._simulate('+mutated_payload')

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
        return (_parse_ack_events(proc.stdout), _parse_edge_acks(proc.stdout))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_normal_run_matches_frozen_oracle(self):
        """Exactly five ordered ACK edges at 4,8,...,20 with the frozen
        64-bit lane layout, stable fields, and readback values; ACK=1 at
        exactly those edges and at no other sampled edge."""
        events, edges = self.normal
        self.assertEqual(len(events), len(EXPECTED_EVENTS),
                         f'expected 5 ACK edges, got {len(events)}: {events}')
        self.assertEqual([event[0] for event in events],
                         list(EXPECTED_ACK_EDGES),
                         'ACK edges are not exactly 4,8,12,16,20')
        self.assertIsNone(_first_mismatch(events))
        # One ACK per request and exact completion edges: across every
        # sampled edge of the run, ACK is high only at the five completion
        # edges (no early ACK one cycle after first sample, no leak).
        self.assertTrue(edges, 'no EDGE records parsed from simulation output')
        self.assertEqual([cycle for cycle, ack in sorted(edges.items()) if ack],
                         list(EXPECTED_ACK_EDGES))
        # Low/high 32-bit word order: the full-width read returns the
        # low word from data[31:0] (0x22222222) and the high word from
        # data[63:32] (0x11111111); a swapped-lane bridge would read
        # 0x2222222211111111 instead.
        self.assertEqual(events[1][5], 0x1111111122222222)
        # Byte selects across both halves: after the sel=0x02 low-half write
        # and the sel=0x20 high-half write, the readback carries 0xAA in
        # low-word byte 1 and 0xA5 in high-word byte 1.
        self.assertEqual(events[4][5], 0x1111A5112222AA22)
        self.assertEqual(events[4][5] & 0xFFFFFFFF, 0x2222AA22)
        self.assertEqual(events[4][5] >> 32, 0x1111A511)

    def test_mutated_payload_run_diverges_at_high_half_wdata(self):
        """+mutated_payload keeps timing and sel but changes the high-half
        write's payload byte 5 (0xA5 -> 0xA6): the same positive oracle's
        first mismatch is event index 3, field wdata; the following read
        identifies the changed byte by position."""
        events, edges = self.mutated
        self.assertEqual(len(events), len(EXPECTED_EVENTS),
                         f'expected 5 ACK edges, got {len(events)}: {events}')
        self.assertEqual([event[0] for event in events],
                         list(EXPECTED_ACK_EDGES),
                         'mutated run changed ACK edge timing')
        self.assertEqual([cycle for cycle, ack in sorted(edges.items()) if ack],
                         list(EXPECTED_ACK_EDGES),
                         'mutated run changed the ACK edge pattern')
        # First discrepancy under the frozen positive oracle: the high-half
        # write's payload field.
        self.assertEqual(
            _first_mismatch(events),
            (3, 'wdata', 0x0000A50000000000, 0x0000A60000000000))
        # Events before the mutated write still match the frozen oracle.
        for index in (0, 1, 2):
            self.assertEqual(events[index], EXPECTED_EVENTS[index],
                             f'event {index} diverged unexpectedly')
        # The following readback identifies the changed byte: exactly byte
        # 5 (high-word byte 1) differs, holding 0xA6 instead of 0xA5.
        self.assertEqual(events[4][5], 0x1111A6112222AA22)
        self.assertEqual(_differing_bytes(EXPECTED_EVENTS[4][5], events[4][5]),
                         [5])
        self.assertEqual((events[4][5] >> 40) & 0xFF, 0xA6)

    def test_parser_rejects_malformed_and_missing_ack_lines(self):
        """A malformed ACK_EVENT line fails; a missing line (empty log) is a
        count mismatch, never a silent pass."""
        good = 'ACK_EVENT:4,1,ff,00000040,1111111122222222,0000000000000000'
        self.assertEqual(_parse_ack_events(good),
                         [(4, 1, 0xFF, 0x40, 0x1111111122222222, 0)])
        for bad in (
            'ACK_EVENT:4,1,ff,00000040,1111111122222222',           # truncated
            'ACK_EVENT:x,1,ff,00000040,1111111122222222,0000000000000000',
            'ACK_EVENT:4,2,ff,00000040,1111111122222222,0000000000000000',
            'ACK_EVENT:4,1,fff,00000040,1111111122222222,0000000000000000',
            'ACK_EVENT:4,1,ff,00000040,111111112222222,0000000000000000',
        ):
            with self.subTest(line=bad):
                with self.assertRaises(AssertionError):
                    _parse_ack_events(bad)
        self.assertEqual(_first_mismatch([]),
                         (None, 'ack_count', len(EXPECTED_EVENTS), 0))


if __name__ == '__main__':
    unittest.main()
