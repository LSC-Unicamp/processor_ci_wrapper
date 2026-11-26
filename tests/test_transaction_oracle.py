from __future__ import annotations

import unittest

from core.transaction_oracle import (
    ExpectedEvent,
    OracleResult,
    compare,
    parse_accepted_events,
    RESULT_FAIL,
    RESULT_MALFORMED,
    RESULT_PASS,
    RESULT_UNSUPPORTED,
)


def _evt(port='core', we=True, addr=0x3C, sel=0xF, wdata=0x5, rdata=0x0, cycle=10):
    return ExpectedEvent(port=port, we=we, addr=addr, sel=sel,
                         wdata=wdata, rdata=rdata, cycle=cycle)


def _line(port='core', we=True, addr=0x3C, sel=0xF, wdata=0x5, rdata=0x0, cycle=10):
    kind = 'W' if we else 'R'
    return f'ACCEPTED_EVENT:{port},{kind},0x{addr:08X},0x{sel:X},0x{wdata:08X},0x{rdata:08X},{cycle}'


class TransactionOracleParseTests(unittest.TestCase):
    """Unit tests for the ACCEPTED_EVENT parser."""

    def test_parse_single_write_event(self):
        stdout = _line() + '\n'
        events, malformed = parse_accepted_events(stdout)
        self.assertIsNone(malformed)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev.port, 'core')
        self.assertTrue(ev.we)
        self.assertEqual(ev.addr, 0x3C)
        self.assertEqual(ev.sel, 0xF)
        self.assertEqual(ev.wdata, 0x5)
        self.assertEqual(ev.rdata, 0x0)
        self.assertEqual(ev.cycle, 10)
        self.assertEqual(ev.raw_line, _line())

    def test_parse_read_event(self):
        stdout = _line(we=False, addr=0x10, sel=0xF, wdata=0x0, rdata=0xA, cycle=20) + '\n'
        events, malformed = parse_accepted_events(stdout)
        self.assertIsNone(malformed)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertFalse(ev.we)
        self.assertEqual(ev.addr, 0x10)
        self.assertEqual(ev.rdata, 0xA)

    def test_parse_ignores_non_accepted_lines(self):
        stdout = (
            '0x0000003C,0x00000005,10\n'
            'BUS:W,0x0000003C,0x00000005,0x00000000,10\n'
            'END_OF_SIM,100\n'
            + _line() + '\n'
        )
        events, malformed = parse_accepted_events(stdout)
        self.assertIsNone(malformed)
        self.assertEqual(len(events), 1)

    def test_parse_malformed_record(self):
        stdout = 'ACCEPTED_EVENT:core,W,0x3C,0xF,0x5\n'  # missing fields
        events, malformed = parse_accepted_events(stdout)
        self.assertEqual(events, [])
        self.assertIsNotNone(malformed)
        self.assertIn('ACCEPTED_EVENT:', malformed)

    def test_parse_malformed_bad_we(self):
        stdout = 'ACCEPTED_EVENT:core,X,0x0000003C,0xF,0x00000005,0x00000000,10\n'
        events, malformed = parse_accepted_events(stdout)
        self.assertEqual(events, [])
        self.assertIsNotNone(malformed)

    def test_parse_preserves_events_before_malformed_record(self):
        events, malformed = parse_accepted_events(_line() + '\nACCEPTED_EVENT:broken\n')
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].raw_line, _line())
        self.assertEqual(malformed, 'ACCEPTED_EVENT:broken')

    def test_parse_data_mem_port(self):
        stdout = _line(port='data_mem', we=False, addr=0x100, sel=0x3,
                       wdata=0x0, rdata=0x42, cycle=5) + '\n'
        events, malformed = parse_accepted_events(stdout)
        self.assertIsNone(malformed)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev.port, 'data_mem')
        self.assertFalse(ev.we)
        self.assertEqual(ev.addr, 0x100)
        self.assertEqual(ev.sel, 0x3)
        self.assertEqual(ev.rdata, 0x42)


class TransactionOracleCompareTests(unittest.TestCase):
    """Unit tests for the accepted-event comparator."""

    # ------------------------------------------------------------------
    # Positive: known-good exact match.
    # ------------------------------------------------------------------
    def test_known_good_exact_match(self):
        expected = [_evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10)]
        stdout = _line(addr=0x3C, sel=0xF, wdata=0x5, cycle=10) + '\n'
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_PASS)
        self.assertEqual(result.event_count, 1)
        self.assertEqual(result.expected_count, 1)
        self.assertIn('match', result.reason)

    def test_known_good_two_events(self):
        expected = [
            _evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10),
            _evt(addr=0x44, sel=0x3, wdata=0x9, cycle=20),
        ]
        stdout = (
            _line(addr=0x3C, sel=0xF, wdata=0x5, cycle=10) + '\n'
            + _line(addr=0x44, sel=0x3, wdata=0x9, cycle=20) + '\n'
        )
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_PASS)
        self.assertEqual(result.event_count, 2)

    def test_empty_plan_with_no_events_passes(self):
        """An explicit plan expecting zero events passes when nothing observed."""
        result = compare([], '')
        self.assertEqual(result.status, RESULT_PASS)
        self.assertEqual(result.event_count, 0)
        self.assertEqual(result.expected_count, 0)

    # ------------------------------------------------------------------
    # Negative: signature-pass / wrong-extra-event semantics.
    # ------------------------------------------------------------------
    def test_extra_wrong_event_is_fail(self):
        """Signature passes but an extra wrong transaction is present -> fail.

        Mirrors the signature_pass_behavior_fail fixture: the design emits the
        expected signature event plus a second wrong transaction. The oracle
        must reject the extra event even though the first event matches.
        """
        expected = [_evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10)]
        stdout = (
            _line(addr=0x3C, sel=0xF, wdata=0x5, cycle=10) + '\n'
            + _line(addr=0x3C, sel=0xF, wdata=0x9, cycle=20) + '\n'  # wrong extra
        )
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.index, 1)
        self.assertEqual(result.field, '<extra>')
        self.assertIsNotNone(result.observed)
        self.assertEqual(result.observed.wdata, 0x9)
        self.assertIn('extra', result.reason)

    # ------------------------------------------------------------------
    # Negative: delayed ACK must not produce a duplicate accepted event.
    # ------------------------------------------------------------------
    def test_delayed_ack_no_duplicate(self):
        """Exactly one accepted event; a duplicate must be a fail."""
        expected = [_evt(addr=0x40, sel=0xF, wdata=0x7, cycle=12)]
        stdout = (
            _line(addr=0x40, sel=0xF, wdata=0x7, cycle=12) + '\n'
            + _line(addr=0x40, sel=0xF, wdata=0x7, cycle=12) + '\n'  # duplicate
        )
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.index, 1)
        self.assertEqual(result.field, '<extra>')

    def test_earlier_mismatch_precedes_extra_event(self):
        result = compare([_evt()], _line(addr=0x44) + '\n' + _line() + '\n')
        self.assertEqual((result.status, result.index, result.field),
                         (RESULT_FAIL, 0, 'addr'))

    def test_earlier_mismatch_precedes_missing_event(self):
        result = compare([_evt(), _evt(addr=0x44)], _line(addr=0x40) + '\n')
        self.assertEqual((result.status, result.index, result.field),
                         (RESULT_FAIL, 0, 'addr'))

    # ------------------------------------------------------------------
    # Negative: mask / address mismatch.
    # ------------------------------------------------------------------
    def test_sel_mask_mismatch(self):
        expected = [_evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10)]
        stdout = _line(addr=0x3C, sel=0x3, wdata=0x5, cycle=10) + '\n'  # wrong sel
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.index, 0)
        self.assertEqual(result.field, 'sel')
        self.assertEqual(result.observed.sel, 0x3)
        self.assertEqual(result.expected.sel, 0xF)
        self.assertIn('sel', result.reason)
        self.assertIn('0x3', result.raw_line or '')

    def test_address_mismatch(self):
        expected = [_evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10)]
        stdout = _line(addr=0xDEAD, sel=0xF, wdata=0x5, cycle=10) + '\n'
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.index, 0)
        self.assertEqual(result.field, 'addr')
        self.assertEqual(result.observed.addr, 0xDEAD)

    def test_write_data_mismatch(self):
        expected = [_evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10)]
        stdout = _line(addr=0x3C, sel=0xF, wdata=0xBEEF, cycle=10) + '\n'
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.field, 'wdata')

    def test_read_data_mismatch(self):
        expected = [_evt(we=False, addr=0x10, sel=0xF, rdata=0xA, cycle=20)]
        stdout = _line(we=False, addr=0x10, sel=0xF, wdata=0x0, rdata=0xB, cycle=20) + '\n'
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.field, 'rdata')

    def test_cycle_mismatch(self):
        expected = [_evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10)]
        stdout = _line(addr=0x3C, sel=0xF, wdata=0x5, cycle=99) + '\n'
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.field, 'cycle')

    # ------------------------------------------------------------------
    # Negative: missing event (fewer observed than expected).
    # ------------------------------------------------------------------
    def test_missing_second_event(self):
        expected = [
            _evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10),
            _evt(addr=0x44, sel=0x3, wdata=0x9, cycle=20),
        ]
        stdout = _line(addr=0x3C, sel=0xF, wdata=0x5, cycle=10) + '\n'  # only one
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.index, 1)
        self.assertEqual(result.field, '<missing>')
        self.assertIsNotNone(result.expected)
        self.assertEqual(result.expected.addr, 0x44)
        self.assertIsNone(result.observed)

    # ------------------------------------------------------------------
    # Unsupported vs failing plan distinction.
    # ------------------------------------------------------------------
    def test_no_expected_plan_is_unsupported(self):
        """None expected -> unsupported, distinct from a failing plan."""
        result = compare(None, _line() + '\n')
        self.assertEqual(result.status, RESULT_UNSUPPORTED)
        self.assertEqual(result.event_count, 0)
        self.assertEqual(result.expected_count, 0)
        self.assertIsNone(result.index)
        self.assertIsNone(result.field)
        self.assertIn('unsupported', result.reason)

    def test_unsupported_is_not_pass_or_fail(self):
        result = compare(None, '')
        self.assertNotEqual(result.status, RESULT_PASS)
        self.assertNotEqual(result.status, RESULT_FAIL)

    def test_empty_plan_with_events_is_fail(self):
        """Explicit empty plan expecting zero events fails when events observed."""
        result = compare([], _line() + '\n')
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.index, 0)
        self.assertEqual(result.field, '<extra>')

    # ------------------------------------------------------------------
    # Malformed handling.
    # ------------------------------------------------------------------
    def test_malformed_record_status(self):
        expected = [_evt()]
        stdout = _line() + '\nACCEPTED_EVENT:core,W,0x3C\n'  # malformed
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_MALFORMED)
        self.assertIsNotNone(result.raw_line)
        self.assertIn('ACCEPTED_EVENT:', result.raw_line)
        self.assertEqual((result.index, result.field, result.event_count),
                         (1, '<malformed>', 1))
        self.assertEqual(len(result.events), 1)

    def test_earlier_mismatch_precedes_later_malformed_record(self):
        result = compare([_evt()], _line(addr=0x44) + '\nACCEPTED_EVENT:broken\n')
        self.assertEqual((result.status, result.index, result.field),
                         (RESULT_FAIL, 0, 'addr'))
        self.assertEqual(result.raw_line, _line(addr=0x44))

    def test_earlier_extra_precedes_later_malformed_record(self):
        result = compare([], _line() + '\nACCEPTED_EVENT:broken\n')
        self.assertEqual((result.status, result.index, result.field),
                         (RESULT_FAIL, 0, '<extra>'))
        self.assertEqual(result.raw_line, _line())

    # ------------------------------------------------------------------
    # Out-of-order handling (cycle compared at the matching index).
    # ------------------------------------------------------------------
    def test_out_of_order_cycle_mismatch(self):
        expected = [
            _evt(addr=0x3C, sel=0xF, wdata=0x5, cycle=10),
            _evt(addr=0x44, sel=0x3, wdata=0x9, cycle=20),
        ]
        stdout = (
            _line(addr=0x44, sel=0x3, wdata=0x9, cycle=20) + '\n'
            + _line(addr=0x3C, sel=0xF, wdata=0x5, cycle=10) + '\n'
        )
        result = compare(expected, stdout)
        self.assertEqual(result.status, RESULT_FAIL)
        self.assertEqual(result.index, 0)
        self.assertEqual(result.field, 'addr')  # first event addr differs

    def test_result_is_dataclass_immutable(self):
        result = compare([], '')
        with self.assertRaises(Exception):
            result.event_count = 999


if __name__ == '__main__':
    unittest.main()
