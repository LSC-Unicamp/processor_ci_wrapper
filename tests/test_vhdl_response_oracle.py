"""Pure unit tests for the reusable test-only VHDL ACK report oracle.

These tests never invoke a simulator. They cover the positive parse/compare
path and every fail-closed boundary of ``core.vhdl_response_oracle``:
malformed or unpaired markers, duplicate responses, ambiguous ordering,
kind/cycle mismatch inside a pair, non-increasing accepted cycles, exact
cardinality, and an independent expected plan whose wrong load address/data
fails first at index 1 while later signature/tohost events are preserved.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.vhdl_response_oracle import (  # noqa: E402
    ISSUE_AMBIGUOUS_ACCEPT,
    ISSUE_MALFORMED,
    ISSUE_MISSING_RESPONSE,
    ISSUE_NON_INCREASING_CYCLE,
    ISSUE_PAIR_MISMATCH,
    ISSUE_UNPAIRED_RESPONSE,
    RESULT_FAIL,
    RESULT_MALFORMED,
    RESULT_PASS,
    RESULT_UNSUPPORTED,
    VhdlAckEvent,
    compare_vhdl_ack,
    parse_vhdl_ack_events,
)


def accept(kind: str, addr: int, wdata: int, cycle: int) -> str:
    """One GHDL-prefixed VHDL_ACCEPT note line in the exact fixture format."""
    return (
        f"processorci_top.vhd:80:9:@{cycle}ns:(report note): "
        f"VHDL_ACCEPT:{kind},0x{addr:08X},0x{wdata:08X},{cycle}"
    )


def response(kind: str, rdata: int, cycle: int) -> str:
    """One GHDL-prefixed VHDL_RESPONSE note line in the exact format."""
    return (
        f"processorci_top.vhd:85:9:@{cycle}ns:(report note): "
        f"VHDL_RESPONSE:{kind},0x{rdata:08X},{cycle}"
    )


# The accepted four-event classic sequence (store, load, signature, tohost)
# as GHDL would report it, interleaved with unrelated GHDL messages.
GOOD_STDOUT = "\n".join([
    "processorci_top.vhd:80:9:@10ns:(report note): unrelated GHDL chatter",
    accept("W", 0x20, 0xA1B2C3D4, 2),
    response("W", 0x00000000, 2),
    accept("R", 0x20, 0x00000000, 3),
    response("R", 0xA1B2C3D4, 3),
    accept("W", 0x3C, 0x00000005, 4),
    response("W", 0x00000000, 4),
    accept("W", 0xFC, 0xC0DEF00D, 5),
    response("W", 0x00000000, 5),
    "verification_tb_tohost.vhd:60:5:@60ns:(report note): TOHOST_TB_DONE:4,1,1",
])

EXPECTED = [
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
]


class VhdlAckParseTest(unittest.TestCase):
    def test_positive_parse_pairs_events_and_ignores_unrelated_lines(self) -> None:
        parsed = parse_vhdl_ack_events(GOOD_STDOUT)
        self.assertIsNone(parsed.issue)
        self.assertEqual(
            parsed.events,
            (
                VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0x00000000, 2),
                VhdlAckEvent(False, 0x20, 0x00000000, 0xA1B2C3D4, 3),
                VhdlAckEvent(True, 0x3C, 5, 0x00000000, 4),
                VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0x00000000, 5),
            ),
        )

    def test_empty_stdout_parses_no_events(self) -> None:
        parsed = parse_vhdl_ack_events("")
        self.assertEqual(parsed.events, ())
        self.assertIsNone(parsed.issue)

    def test_malformed_accept_marker_fails_closed(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 2),
            "processorci_top.vhd:80:9:@30ns:(report note): VHDL_ACCEPT:X,0x20,0x0,3",
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_MALFORMED)
        self.assertEqual(len(parsed.events), 1)

    def test_malformed_response_marker_fails_closed(self) -> None:
        # Seven hex digits instead of exactly eight.
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            "processorci_top.vhd:85:9:@20ns:(report note): VHDL_RESPONSE:W,0x1234567,2",
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_MALFORMED)
        self.assertEqual(parsed.events, ())

    def test_both_markers_on_one_line_are_ambiguous(self) -> None:
        stdout = (
            "processorci_top.vhd:80:9:@20ns:(report note): "
            "VHDL_ACCEPT:W,0x00000020,0xA1B2C3D4,2 "
            "VHDL_RESPONSE:W,0x00000000,2"
        )
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_MALFORMED)
        self.assertEqual(parsed.events, ())

    def test_unpaired_response_fails_closed(self) -> None:
        stdout = "\n".join([response("W", 0, 2), accept("W", 0x20, 0xA1B2C3D4, 2)])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_UNPAIRED_RESPONSE)

    def test_duplicate_response_fails_closed(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 2),
            response("W", 0, 2),
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_UNPAIRED_RESPONSE)

    def test_missing_response_fails_closed(self) -> None:
        stdout = accept("W", 0x20, 0xA1B2C3D4, 2)
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_MISSING_RESPONSE)
        self.assertEqual(parsed.events, ())

    def test_ambiguous_order_fails_closed(self) -> None:
        # A second accept arrives before the first accept's response, so the
        # following response cannot be attributed unambiguously.
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            accept("R", 0x20, 0x00000000, 3),
            response("R", 0xA1B2C3D4, 3),
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_AMBIGUOUS_ACCEPT)

    def test_pair_kind_mismatch_fails_closed(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("R", 0xA1B2C3D4, 2),
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_PAIR_MISMATCH)

    def test_pair_cycle_mismatch_fails_closed(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 3),
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_PAIR_MISMATCH)

    def test_non_increasing_accepted_cycle_fails_closed(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 5),
            response("W", 0, 5),
            accept("W", 0x3C, 5, 5),
            response("W", 0, 5),
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertEqual(parsed.issue.kind, ISSUE_NON_INCREASING_CYCLE)


class VhdlAckCompareTest(unittest.TestCase):
    def test_positive_compare_passes_with_exact_counts(self) -> None:
        parsed = parse_vhdl_ack_events(GOOD_STDOUT)
        result = compare_vhdl_ack(EXPECTED, parsed)
        self.assertEqual(result.status, RESULT_PASS)
        self.assertIsNone(result.first_mismatch)
        self.assertEqual((result.observed_count, result.expected_count), (4, 4))

    def test_absent_expected_plan_is_unsupported_not_pass(self) -> None:
        parsed = parse_vhdl_ack_events(GOOD_STDOUT)
        result = compare_vhdl_ack(None, parsed)
        self.assertEqual(result.status, RESULT_UNSUPPORTED)
        self.assertIsNone(result.first_mismatch)

    def test_empty_plan_with_empty_stream_passes(self) -> None:
        result = compare_vhdl_ack([], parse_vhdl_ack_events(""))
        self.assertEqual(result.status, RESULT_PASS)
        self.assertEqual((result.observed_count, result.expected_count), (0, 0))

    def test_malformed_stream_is_not_a_pass(self) -> None:
        stdout = "\n".join([accept("W", 0x20, 0xA1B2C3D4, 2), "VHDL_ACCEPT:W,0x20,0x0"])
        result = compare_vhdl_ack(EXPECTED, parse_vhdl_ack_events(stdout))
        self.assertEqual(result.status, RESULT_MALFORMED)
        self.assertIsNone(result.first_mismatch)

    def test_stream_issue_fails_closed_before_comparison(self) -> None:
        # The first event matches, but the stream is unpaired overall.
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 2),
            accept("R", 0x20, 0, 3),
            accept("W", 0x3C, 5, 4),
            response("W", 0, 4),
        ])
        result = compare_vhdl_ack(EXPECTED, parse_vhdl_ack_events(stdout))
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.observed_count, 1)

    def test_signature_line_cannot_count_as_a_behavioral_pass(self) -> None:
        # A signature-style run with no ACK markers must not pass the plan.
        stdout = (
            "verification_tb.vhd:99:9:@500ns:(report note): "
            "Expected output reached: 0x0000003C\n"
        )
        result = compare_vhdl_ack(EXPECTED, parse_vhdl_ack_events(stdout))
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.first_mismatch, 0)

    def test_wrong_load_address_fails_first_at_index_one(self) -> None:
        # BAD_LOAD_ADDRESS mutant shape: the load goes to 0x24 and reads 0.
        # Index 1 mismatches on addr while later signature/tohost events are
        # still parsed and preserved unchanged.
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 2),
            accept("R", 0x24, 0x00000000, 3),
            response("R", 0x00000000, 3),
            accept("W", 0x3C, 0x00000005, 4),
            response("W", 0, 4),
            accept("W", 0xFC, 0xC0DEF00D, 5),
            response("W", 0, 5),
        ])
        parsed = parse_vhdl_ack_events(stdout)
        self.assertIsNone(parsed.issue)
        self.assertEqual(len(parsed.events), 4)
        result = compare_vhdl_ack(EXPECTED, parsed)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.first_mismatch, 1)
        self.assertEqual((result.observed_count, result.expected_count), (4, 4))
        # Later signature/tohost events survive the earlier mismatch, on the
        # compared fields (the plan's cycle values are not part of comparison).
        for index in (2, 3):
            got, want = parsed.events[index], EXPECTED[index]
            self.assertEqual(
                (got.we, got.addr, got.wdata, got.rdata),
                (want.we, want.addr, want.wdata, want.rdata),
            )

    def test_wrong_write_data_fails_first_at_index_one(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xDEADBEEF, 2),
            response("W", 0, 2),
            accept("R", 0x20, 0, 3),
            response("R", 0xA1B2C3D4, 3),
            accept("W", 0x3C, 5, 4),
            response("W", 0, 4),
            accept("W", 0xFC, 0xC0DEF00D, 5),
            response("W", 0, 5),
        ])
        result = compare_vhdl_ack(EXPECTED, parse_vhdl_ack_events(stdout))
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.first_mismatch, 0)

    def test_missing_event_reports_its_index(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 2),
        ])
        result = compare_vhdl_ack(EXPECTED, parse_vhdl_ack_events(stdout))
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.first_mismatch, 1)

    def test_extra_event_reports_length_boundary(self) -> None:
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 2),
            accept("R", 0x20, 0, 3),
            response("R", 0xA1B2C3D4, 3),
            accept("W", 0x3C, 5, 4),
            response("W", 0, 4),
            accept("W", 0xFC, 0xC0DEF00D, 5),
            response("W", 0, 5),
            accept("W", 0x100, 1, 6),
            response("W", 0, 6),
        ])
        result = compare_vhdl_ack(EXPECTED, parse_vhdl_ack_events(stdout))
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.first_mismatch, 4)

    def test_cycle_is_not_compared_against_the_plan(self) -> None:
        # SV/VHDL ACK timing differs: expected cycles are ignored entirely.
        plan = [
            VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 12),
            VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 14),
        ]
        stdout = "\n".join([
            accept("W", 0x20, 0xA1B2C3D4, 2),
            response("W", 0, 2),
            accept("R", 0x20, 0, 3),
            response("R", 0xA1B2C3D4, 3),
        ])
        result = compare_vhdl_ack(plan, parse_vhdl_ack_events(stdout))
        self.assertEqual(result.status, RESULT_PASS)

    def test_inputs_are_never_mutated(self) -> None:
        plan = list(EXPECTED)
        stdout = GOOD_STDOUT
        compare_vhdl_ack(plan, parse_vhdl_ack_events(stdout))
        self.assertEqual(plan, EXPECTED)
        self.assertEqual(stdout, GOOD_STDOUT)

    def test_event_record_is_immutable(self) -> None:
        event = VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 2)
        with self.assertRaises(Exception):
            event.we = False


if __name__ == "__main__":
    unittest.main()
