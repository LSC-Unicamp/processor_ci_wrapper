"""P4-B / Phase 1 §1B: frozen finite 64-bit strict memory alignment runtime
check for the synthetic 64-bit classic non-pipelined SV Memory profile.

Bounded runtime check of the Option A decision (word-aligned sliding 64-bit
windows) recorded in docs/p4b-memory-64bit-alignment-boundary-2026-12-12.md
(commit c97030d), extending the source-only audit 1466223 (0x40 -> backing
words 16/17, 0x44 -> words 17/18, overlap in word 17) beyond the accepted
0x40-only runtime evidence 0262c13.

One real Verilator build of internal/memory.sv with DATA_WIDTH=64,
ACK_DELAY_CYCLES=2, STRICT_ADDRESS_CHECKS=1, default MEMORY_SIZE=4096
(source SHA-256 pinned and asserted before compiling). The same compiled
testbench is run exactly twice:

  * Positive run, exact four-operation held-request oracle:
      W@0x40 sel=FF data 0x1111111122222222  (words 16/17)
      W@0x44 sel=FF data 0xAAAAAAAABBBBBBBB  (words 17/18; overwrites 17)
      R@0x40 -> 0xBBBBBBBB22222222
      R@0x44 -> 0xAAAAAAAABBBBBBBB
    Each request is driven at a negedge, held stable through its ACK edge,
    and followed by one idle negedge; operations are first sampled at edges
    2, 6, 10, 14 and ACKed exactly at edges 4, 8, 12, 16 (ACK edge =
    first-sample edge + ACK_DELAY_CYCLES). The per-edge log carries ACK=1 at
    exactly those four edges and at no other sampled edge: one ACK per held
    request at the expected delayed completion edge, no leaked or
    unsolicited ACK.

  * Negative run (+negative_align): one held W@0x42 (word-misaligned) must
    fail the strict alignment check with the explicit DUT fatal diagnostic
    "Memory: misaligned byte address 0x00000042" at or before its first
    sample edge, before any ACK (earliest possible edge 4) or write commit.
    The run must not complete (no SIM_DONE), must produce no ACK, and must
    not end in the bench's NEGATIVE_NOT_FATAL sentinel: a silently accepted
    misaligned write fails this test instead of passing.

The overlap demonstrated here is source-visible backing-store overlap only
(one 32-bit backing word shared by two sliding 64-bit windows). It is not a
claim about physical memory topology, system endianness, or any 64-to-32
core bridge; internal/memory.sv defines bus-side lane order only.

Trace-level evidence only: no RISC-V ISA, real-core, protocol-wide,
directed-promotion, M1/M2/P4-B closure, CFG-02, new frozen-gate, or
production claim is made. Style reference: tests/test_memory_64bit_lanes.py
(unmodified); shared compile/run helpers come from test_memory_response_delay.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from test_memory_response_delay import MEMORY_SV, _compile_testbench, _run_testbench

# Pinned SHA-256 of the frozen internal/memory.sv this evidence describes
# (same pin as the accepted lanes test, tests/test_memory_64bit_lanes.py).
# The test refuses to compile if it drifted.
MEMORY_SHA256 = 'efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a'

# Synthetic single-instance testbench, 64-bit data, no initialized image.
#
# clk posedge k occurs at t = 10k - 5, negedge k at t = 10k. Each positive
# operation is driven at a negedge, held stable (cyc/stb/we/sel/addr/data)
# through its ACK edge, deasserted at the following negedge, and the next
# request starts one idle negedge later. Operation i is driven at negedge
# 4i+1, first sampled at edge 4i+2, and ACKed exactly at edge 4i+4.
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

    // +negative_align switches the stimulus to the strict-alignment control:
    // one held write to byte address 0x42 (word-misaligned). The DUT's strict
    // check must $fatal at or before the first sample edge. If the DUT were
    // to silently accept the request instead, the bench ends with the
    // NEGATIVE_NOT_FATAL sentinel so the harness can distinguish "rejected"
    // from "silently accepted".
    logic negative = 1'b0;
    initial begin
        if ($test$plusargs("negative_align"))
            negative = 1'b1;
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

    task automatic drive_op(input logic we_v, input logic [7:0] sel_v,
                            input logic [31:0] addr_v,
                            input logic [63:0] data_v);
        begin
            we = we_v; sel = sel_v; addr = addr_v; wdata = data_v;
            cyc = 1; stb = 1;
        end
    endtask

    task automatic hold_and_release();
        begin
            repeat (3) @(negedge clk);  // held through the ACK edge
            cyc = 0; stb = 0; we = 0;   // deassert: bus idle from this negedge
            @(negedge clk);             // one idle negedge before next request
        end
    endtask

    initial begin : stim
        @(negedge clk);  // negedge 1: drive op 0, first sampled at edge 2
        if (negative) begin
            // W@0x42: strict checks must $fatal at/before edge 2 (first
            // sample edge), strictly before any ACK (earliest edge 4) or
            // write commit (completion edge).
            drive_op(1'b1, 8'hFF, 32'h42, 64'hDEADBEEFDEADBEEF);
            repeat (6) @(negedge clk);  // well past the hypothetical edge 4
            $display("NEGATIVE_NOT_FATAL");
            $fatal(1, "testbench: misaligned write 0x42 was not rejected");
        end else begin
            // op 0: W@0x40 sel=FF 0x1111111122222222 (words 16/17)
            drive_op(1'b1, 8'hFF, 32'h40, 64'h1111111122222222);
            hold_and_release();
            // op 1: W@0x44 sel=FF 0xAAAAAAAABBBBBBBB (words 17/18; word 17
            // is the overlap word shared with the 0x40 beat)
            drive_op(1'b1, 8'hFF, 32'h44, 64'hAAAAAAAABBBBBBBB);
            hold_and_release();
            // op 2: R@0x40 -> sliding-window oracle 0xBBBBBBBB22222222
            drive_op(1'b0, 8'hFF, 32'h40, 64'h0000000000000000);
            hold_and_release();
            // op 3: R@0x44 -> sliding-window oracle 0xAAAAAAAABBBBBBBB
            drive_op(1'b0, 8'hFF, 32'h44, 64'h0000000000000000);
            hold_and_release();
            repeat (2) @(negedge clk);
            $display("SIM_DONE");
            $finish;
        end
    end

    initial begin
        #1000;
        $display("WATCHDOG_TIMEOUT");
        $fatal(1, "testbench watchdog expired");
    end
endmodule
'''

# Frozen positive oracle: one entry per ACK event, in order. Fields are
# (ack_cycle, we, sel, addr, wdata, rdata); rdata is the expected pre-edge
# read data at the ACK edge (zero for writes, whose data_o is gated off).
# First-sample edges are 2, 6, 10, 14 (ACK edge minus ACK_DELAY_CYCLES = 2).
# The readbacks are the sliding-window (Option A) oracle: the 0x44 beat
# overwrites backing word 17, so R@0x40 returns word 16 (intact) as the low
# word and the overwritten word 17 as the high word, while R@0x44 returns
# word 17 as the low word and word 18 as the high word.
_FIELDS = ('cycle', 'we', 'sel', 'addr', 'wdata', 'rdata')
EXPECTED_EVENTS = (
    (4, 1, 0xFF, 0x40, 0x1111111122222222, 0x0000000000000000),
    (8, 1, 0xFF, 0x44, 0xAAAAAAAABBBBBBBB, 0x0000000000000000),
    (12, 0, 0xFF, 0x40, 0x0000000000000000, 0xBBBBBBBB22222222),
    (16, 0, 0xFF, 0x44, 0x0000000000000000, 0xAAAAAAAABBBBBBBB),
)

# The four completion edges, and nothing else may carry ACK.
EXPECTED_ACK_EDGES = (4, 8, 12, 16)

# The negative control's expected explicit DUT fatal diagnostic
# (internal/memory.sv strict-check block: $fatal(1,
# "Memory: misaligned byte address 0x%08h", addr_i) with addr_i = 0x42).
MISALIGNED_DIAGNOSTIC = 'Memory: misaligned byte address 0x00000042'

# Bench sentinels: any of these in the negative run's output means the run
# did NOT die in the DUT's strict-alignment fatal where expected.
_NOT_REJECTED_SENTINEL = 'NEGATIVE_NOT_FATAL'
_WATCHDOG_SENTINEL = 'WATCHDOG_TIMEOUT'
_DONE_SENTINEL = 'SIM_DONE'

# Default frozen capacity (MEMORY_SIZE not overridden): 4096 bytes of
# 32-bit backing words.
MEMORY_SIZE_BYTES = 4096
_BACKING_WORDS = MEMORY_SIZE_BYTES // 4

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


def _beat_words(addr):
    """Backing-word indices touched by one 64-bit beat at byte address addr.

    Mirrors the frozen source's word index w = addr_i[BIT_INDEX:2] with the
    two-lane split w and w+1 (in-range strict addresses never wrap the
    modulo).
    """
    w = (addr >> 2) % _BACKING_WORDS
    return (w, w + 1)


def _apply_full_write(words, addr, data):
    """Model of the frozen source's full-sel 64-bit write mapping.

    sel_i[lane*4 + byte_index] gates one byte of backing word (w + lane)
    from data_i[lane*32 + byte_index*8 +: 8]; with sel=FF both words take
    one 32-bit half of data (low half -> word w, high half -> word w+1).
    """
    low_word, high_word = _beat_words(addr)
    words[low_word] = data & 0xFFFFFFFF
    words[high_word] = (data >> 32) & 0xFFFFFFFF
    return words


def _read_beat(words, addr):
    """Model of the frozen source's 64-bit read mapping at byte address."""
    low_word, high_word = _beat_words(addr)
    return words[low_word] | (words[high_word] << 32)


@unittest.skipUnless(shutil.which('verilator'), 'Verilator unavailable')
class Memory64BitOverlapTests(unittest.TestCase):
    """One compiled testbench, exactly two runs: positive oracle, then the
    +negative_align strict-alignment control."""

    @classmethod
    def setUpClass(cls):
        digest = hashlib.sha256(MEMORY_SV.read_bytes()).hexdigest()
        if digest != MEMORY_SHA256:
            raise AssertionError(
                f'internal/memory.sv drifted from the frozen source: '
                f'{digest} != {MEMORY_SHA256}')
        cls._tmp = tempfile.TemporaryDirectory(prefix='memory-64bit-overlap-')
        cls.root = Path(cls._tmp.name)
        cls.executable = _compile_testbench(cls.root, TESTBENCH_SV)
        cls.positive = cls._simulate_positive()
        cls.negative = cls._simulate_negative()

    @classmethod
    def _simulate_positive(cls):
        proc = _run_testbench(cls.executable, cls.root)
        if proc.returncode != 0:
            raise AssertionError(
                'positive simulation failed:\n'
                f'{proc.stdout}\n{proc.stderr}')
        if _WATCHDOG_SENTINEL in proc.stdout:
            raise AssertionError('watchdog expired:\n' + proc.stdout)
        if _DONE_SENTINEL not in proc.stdout:
            raise AssertionError('testbench did not finish:\n' + proc.stdout)
        return (_parse_ack_events(proc.stdout), _parse_edge_acks(proc.stdout))

    @classmethod
    def _simulate_negative(cls):
        # Expected to die in the DUT's strict-alignment $fatal; the negative
        # contract (diagnostic, no ACK, no silent acceptance) is asserted in
        # test_negative_run_fatals_before_ack_or_write.
        return _run_testbench(cls.executable, cls.root, '+negative_align')

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_positive_run_matches_sliding_window_oracle(self):
        """Exactly four ordered ACK edges at 4,8,12,16 with the frozen
        sliding-window readbacks; ACK=1 at exactly those edges and at no
        other sampled edge (one ACK per held request, no leaked ACK)."""
        events, edges = self.positive
        self.assertEqual(len(events), len(EXPECTED_EVENTS),
                         f'expected 4 ACK edges, got {len(events)}: {events}')
        self.assertEqual([event[0] for event in events],
                         list(EXPECTED_ACK_EDGES),
                         'ACK edges are not exactly 4,8,12,16')
        self.assertIsNone(_first_mismatch(events))
        # One ACK per request and exact completion edges: across every
        # sampled edge of the run, ACK is high only at the four completion
        # edges (no early ACK one cycle after first sample, no leak, no
        # unsolicited ACK on an idle bus).
        self.assertTrue(edges, 'no EDGE records parsed from simulation output')
        self.assertEqual([cycle for cycle, ack in sorted(edges.items()) if ack],
                         list(EXPECTED_ACK_EDGES))
        # Sliding-window readbacks: R@0x40 keeps word 16 intact as the low
        # word and returns the word-17 overwrite as the high word; R@0x44
        # returns word 17 as the low word and word 18 as the high word.
        self.assertEqual(events[2][5], 0xBBBBBBBB22222222)
        self.assertEqual(events[3][5], 0xAAAAAAAABBBBBBBB)

    def test_overlap_is_backing_word_17_shared_by_both_beats(self):
        """The 0x40 and 0x44 beats overlap in exactly one backing word
        (word 17), and the frozen oracle readbacks are exactly the
        sliding-window values derived from that overlap. Pure arithmetic on
        the frozen source's word indexing; no simulator involved."""
        beat0 = _beat_words(0x40)
        beat1 = _beat_words(0x44)
        self.assertEqual(beat0, (16, 17))
        self.assertEqual(beat1, (17, 18))
        overlap = set(beat0) & set(beat1)
        self.assertEqual(overlap, {17})
        # Apply the two full-sel writes in order, then read both beats back
        # through the frozen read mapping.
        words = {}
        _apply_full_write(words, 0x40, 0x1111111122222222)
        self.assertEqual(words, {16: 0x22222222, 17: 0x11111111})
        _apply_full_write(words, 0x44, 0xAAAAAAAABBBBBBBB)
        # The 0x44 write overwrote the shared word 17 (0x11111111 ->
        # 0xBBBBBBBB) and left word 16 untouched.
        self.assertEqual(words, {16: 0x22222222, 17: 0xBBBBBBBB,
                                 18: 0xAAAAAAAA})
        self.assertEqual(_read_beat(words, 0x40), 0xBBBBBBBB22222222)
        self.assertEqual(_read_beat(words, 0x44), 0xAAAAAAAABBBBBBBB)
        # The model agrees with the frozen oracle's readback fields.
        self.assertEqual(_read_beat(words, 0x40), EXPECTED_EVENTS[2][5])
        self.assertEqual(_read_beat(words, 0x44), EXPECTED_EVENTS[3][5])

    def test_negative_run_fatals_before_ack_or_write(self):
        """+negative_align drives one held W@0x42 (word-misaligned). The
        strict check must $fatal with the explicit diagnostic at or before
        the first sample edge (edge 2), before any ACK (earliest possible
        edge 4) or write commit (completion edge). A silently accepted
        request fails here instead of passing."""
        proc = self.negative
        combined = proc.stdout + proc.stderr
        if os.environ.get('MEMORY_64BIT_OVERLAP_DUMP_OUTPUT'):
            print('--- negative run returncode ---')
            print(proc.returncode)
            print('--- negative run stdout ---')
            print(proc.stdout)
            print('--- negative run stderr ---')
            print(proc.stderr)
        # The simulation must not complete normally: it died in a fatal.
        self.assertNotEqual(proc.returncode, 0,
                            'negative run exited normally; the misaligned '
                            'write was silently accepted:\n'
                            f'{proc.stdout}\n{proc.stderr}')
        # Explicit fatal diagnostic from the DUT's strict check.
        self.assertIn(MISALIGNED_DIAGNOSTIC, combined,
                      'expected the strict-alignment fatal diagnostic in:\n'
                      f'{proc.stdout}\n{proc.stderr}')
        # Not the bench's "silently accepted" sentinel, not a watchdog
        # expiry, and the run never reached SIM_DONE.
        self.assertNotIn(_NOT_REJECTED_SENTINEL, combined,
                         'misaligned write was not rejected by the DUT')
        self.assertNotIn(_WATCHDOG_SENTINEL, combined,
                         'negative run hit the watchdog instead of the DUT '
                         'fatal:\n' + proc.stdout)
        self.assertNotIn(_DONE_SENTINEL, combined,
                         'negative run completed normally:\n' + proc.stdout)
        # No ACK was ever observed and no ACK_EVENT was logged: the earliest
        # possible ACK edge for a request first sampled at edge 2 is edge 4,
        # so the fatal must have occurred before any completion.
        edges = _parse_edge_acks(proc.stdout)
        ack_events = _parse_ack_events(proc.stdout)
        self.assertEqual(ack_events, [],
                         f'unexpected ACK events before the fatal: {ack_events}')
        self.assertEqual([cycle for cycle, ack in sorted(edges.items()) if ack],
                         [],
                         'ACK observed before the strict-alignment fatal')
        # Death at or before the first sample edge (edge 2): every sampled
        # edge of the run is at most 2.
        self.assertTrue(edges, 'no EDGE records parsed from negative run')
        self.assertLessEqual(max(edges), 2,
                             'run survived past the first sample edge')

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
