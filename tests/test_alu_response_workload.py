"""Bounded synthetic response-driven ALU/data-path workload with a negative mutation.

WRAP-01 / M1 test-side, response-aware evidence for the ALU/data-path part of
the workload set. The synthetic non-ISA bus-master fixture, its memory images
and the independent monitor/oracle checks live entirely under
``tests/fixtures/alu_response`` and this file. Nothing here changes production
validation behaviour, or claims RISC-V ALU ISA correctness, a real core,
reusable production promotion, or M1 closure. The unnamed runs stay
``smoke_only=True`` with ``directed_validation.status == 'unknown'``; only the
explicitly named ``synthetic_response_alu_tohost_v1`` profile can earn a
directed pass, and its negative mutation keeps the real signature while the
same plan fails at the computed result.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.hdl_process import validate_wrapper_simulation
from core.directed_workload import ALU_RESPONSE_WORKLOAD_ID
from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events
from core.wishbone_response_monitor import monitor

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'alu_response' / 'processorci_top.sv'

# Word-addressed hex lines as accepted by the internal Memory ($readmemh):
# word index N is byte address 4*N. The data image pins operand A at 0x20 and
# operand B at 0x24, and preloads a sentinel word at the result address 0x28
# that the computed write must overwrite. The core port stays idle for the
# whole run, so the core image content is never read; it carries a single
# documented placeholder word.
CORE_IMAGE_TEXT = '@00\n00000000\n'
DATA_IMAGE_TEXT = '@08\n00000007\n@09\n0000000B\n@10\nDEADBEEF\n'

A_ADDR = 0x20
B_ADDR = 0x24
RESULT_ADDR = 0x28
SIGNATURE_ADDR = 0x3C
SIGNATURE_DATA = 5
TOHOST_ADDR = 0xFC
TOHOST_DATA = 0xC0DEF00D

A_WORD = 0x00000007             # operand A pinned at 0x20
B_WORD = 0x0000000B             # operand B pinned at 0x24
COMPUTED_SUM = A_WORD + B_WORD  # 18: the response-derived A + B
WRONG_SUM = COMPUTED_SUM + 1    # 19: the INJECT_WRONG_ALU arithmetic result
SENTINEL_WORD = 0xDEADBEEF      # preloaded at 0x28; must be overwritten

# The exact ordered selected data_mem ACCEPTED_EVENT plan (positive run):
#   12: data_mem read 0x20 -> operand A word 7 (captured on ACK)
#   14: data_mem read 0x24 -> operand B word 11 (captured on ACK)
#   16: accepted data_mem computed write 0x28 <- A + B = 18
#   18: data_mem readback of 0x28 -> the computed sum 18
#   20: accepted data_mem signature write 0x3C <- 5
#   22: accepted data_mem final tohost write 0xFC <- 0xC0DEF00D
POSITIVE_PLAN = [
    ExpectedEvent('data_mem', False, A_ADDR, 0xF, 0, A_WORD, 12),
    ExpectedEvent('data_mem', False, B_ADDR, 0xF, 0, B_WORD, 14),
    ExpectedEvent('data_mem', True, RESULT_ADDR, 0xF, COMPUTED_SUM, 0, 16),
    ExpectedEvent('data_mem', False, RESULT_ADDR, 0xF, 0, COMPUTED_SUM, 18),
    ExpectedEvent('data_mem', True, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA, 0, 20),
    ExpectedEvent('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 22),
]

# The exact ordered per-port completion set expected from the response-edge
# monitor (positive run): six data_mem completions; the idle core port
# contributes none.
EXPECTED_COMPLETIONS = {
    ('data_mem', 12, False, A_ADDR, 0xF, 0, A_WORD),
    ('data_mem', 14, False, B_ADDR, 0xF, 0, B_WORD),
    ('data_mem', 16, True, RESULT_ADDR, 0xF, COMPUTED_SUM, 0),
    ('data_mem', 18, False, RESULT_ADDR, 0xF, 0, COMPUTED_SUM),
    ('data_mem', 20, True, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA, 0),
    ('data_mem', 22, True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0),
}


def _completion_tuples(result) -> set:
    return {
        (event.port, event.cycle, event.we, event.addr, event.sel,
         event.wdata, event.rdata)
        for event in result.completions
    }


def _parsed_events(stdout: str):
    events, malformed = parse_accepted_events(stdout)
    return events, malformed


def _alu_checks(testcase: unittest.TestCase, events) -> None:
    """The written value must be provable from the two returned operands.

    The first two responses supply operands A and B; the cycle-16 write must
    carry exactly their 32-bit sum, and the cycle-18 readback must return that
    computed value (not the preloaded sentinel), proving the computed write
    landed through the accepted bus.
    """
    testcase.assertEqual(len(events), 6)
    read_a, read_b, write_result, read_back = events[:4]
    # Operand A comes from the actual first response at 0x20.
    testcase.assertEqual(
        (read_a.we, read_a.addr, read_a.sel, read_a.cycle, read_a.rdata),
        (False, A_ADDR, 0xF, 12, A_WORD),
    )
    # Operand B comes from the actual second response at 0x24.
    testcase.assertEqual(
        (read_b.we, read_b.addr, read_b.sel, read_b.cycle, read_b.rdata),
        (False, B_ADDR, 0xF, 14, B_WORD),
    )
    # The computed write is the sum of the two captured response words.
    testcase.assertEqual(
        (write_result.we, write_result.addr, write_result.sel,
         write_result.cycle, write_result.wdata),
        (True, RESULT_ADDR, 0xF, 16, COMPUTED_SUM),
    )
    testcase.assertEqual(write_result.wdata, read_a.rdata + read_b.rdata)
    # The readback returns the computed sum, not the preloaded sentinel.
    testcase.assertEqual(
        (read_back.we, read_back.addr, read_back.sel, read_back.cycle,
         read_back.rdata),
        (False, RESULT_ADDR, 0xF, 18, COMPUTED_SUM),
    )
    testcase.assertNotEqual(read_back.rdata, SENTINEL_WORD)


def _write_checks(testcase: unittest.TestCase, events,
                  computed_wdata: int = COMPUTED_SUM) -> None:
    """Signature and final tohost happen exactly once, tohost is last."""
    writes = [event for event in events if event.we]
    testcase.assertEqual(
        [(event.cycle, event.addr, event.sel, event.wdata) for event in writes],
        [(16, RESULT_ADDR, 0xF, computed_wdata),
         (20, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA),
         (22, TOHOST_ADDR, 0xF, TOHOST_DATA)],
    )
    tohost = [event for event in events if event.addr == TOHOST_ADDR]
    testcase.assertEqual(len(tohost), 1, events)
    last = events[-1]
    testcase.assertEqual(
        (last.port, last.we, last.addr, last.sel, last.wdata, last.cycle),
        ('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 22),
    )


class AluResponseWorkloadTest(unittest.TestCase):
    def test_alu_positive_and_negative_mutations(self):
        with tempfile.TemporaryDirectory(prefix='alu-response-workload-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text(CORE_IMAGE_TEXT, encoding='utf-8')
            data_image.write_text(DATA_IMAGE_TEXT, encoding='utf-8')

            def run(build_name: str, extra_flags: list[str]):
                with patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
                    return validate_wrapper_simulation(
                        cpu_name='alu_response', files_list=[], include_flags=[],
                        wrapper_path=FIXTURE, build_dir=root / build_name,
                        second_memory=True, memory_file=core_image,
                        data_memory_file=data_image, simulation_cycles=32,
                        extra_flags=extra_flags,
                    )

            # Distinct temporary build paths per variant; two small builds.
            positive = run('positive-build', [])
            negative = run('negative-build', ['-DINJECT_WRONG_ALU'])

            # ---- Positive run: smoke-only signature, exact oracle plan. ----
            self.assertEqual(positive['status'], 'pass', positive)
            self.assertTrue(positive['signature_found'])
            self.assertTrue(positive['smoke_only'])
            self.assertEqual(positive['directed_validation']['status'], 'unknown')

            positive_stdout = positive['stdout_tail']
            events, malformed = _parsed_events(positive_stdout)
            self.assertIsNone(malformed)
            self.assertEqual(len(events), 6)
            self.assertTrue(all(event.port == 'data_mem' for event in events))
            # Concrete cycle numbers are strictly increasing (order check).
            cycles = [event.cycle for event in events]
            self.assertEqual(cycles, sorted(cycles))
            self.assertEqual(len(set(cycles)), len(cycles))
            _alu_checks(self, events)
            _write_checks(self, events)

            selected = '\n'.join(
                event.raw_line for event in events if event.port == 'data_mem')
            oracle = compare(POSITIVE_PLAN, selected)
            self.assertEqual(oracle.status, 'pass', oracle.reason)
            self.assertEqual(oracle.event_count, 6)
            self.assertEqual(oracle.expected_count, 6)

            observed = monitor(positive_stdout)
            self.assertEqual(observed.status, 'pass', observed.reason)
            self.assertEqual(len(observed.completions), 6)
            self.assertEqual(_completion_tuples(observed), EXPECTED_COMPLETIONS)

            # ---- Negative run: same operands, wrong arithmetic result. ----
            self.assertEqual(negative['status'], 'pass', negative)
            self.assertTrue(negative['signature_found'])
            # The negative run remains smoke-only with no directed promotion.
            self.assertTrue(negative['smoke_only'])
            self.assertEqual(negative['directed_validation']['status'], 'unknown')

            negative_stdout = negative['stdout_tail']
            neg_events, neg_malformed = _parsed_events(negative_stdout)
            self.assertIsNone(neg_malformed)
            self.assertEqual(len(neg_events), 6)
            self.assertTrue(all(event.port == 'data_mem' for event in neg_events))
            # Both operand responses are unchanged: the same words at 0x20/0x24.
            self.assertEqual(
                [(neg_events[0].cycle, neg_events[0].we, neg_events[0].addr,
                  neg_events[0].sel, neg_events[0].rdata),
                 (neg_events[1].cycle, neg_events[1].we, neg_events[1].addr,
                  neg_events[1].sel, neg_events[1].rdata)],
                [(12, False, A_ADDR, 0xF, A_WORD),
                 (14, False, B_ADDR, 0xF, B_WORD)],
            )
            # Only the arithmetic changed: the computed write carries WRONG_SUM
            # and the readback observes the same wrong value.
            self.assertEqual(
                [(event.cycle, event.we, event.addr, event.sel, event.wdata)
                 for event in neg_events if event.we],
                [(16, True, RESULT_ADDR, 0xF, WRONG_SUM),
                 (20, True, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA),
                 (22, True, TOHOST_ADDR, 0xF, TOHOST_DATA)],
            )
            self.assertEqual(neg_events[3].rdata, WRONG_SUM)

            neg_selected = '\n'.join(
                event.raw_line for event in neg_events if event.port == 'data_mem')
            # The same independent positive plan fails FIRST at the computed
            # write: index 2, field wdata (expected 18, observed 19).
            neg_oracle = compare(POSITIVE_PLAN, neg_selected)
            self.assertEqual(neg_oracle.status, 'fail', neg_oracle.reason)
            self.assertEqual(neg_oracle.index, 2)
            self.assertEqual(neg_oracle.field, 'wdata')
            self.assertEqual(neg_oracle.expected.wdata, COMPUTED_SUM)
            self.assertEqual(neg_oracle.observed.wdata, WRONG_SUM)
            self.assertEqual(neg_oracle.event_count, 6)
            # The cycle-18 readback observed the wrong value.
            readback = next(event for event in neg_oracle.events
                            if event.cycle == 18 and not event.we)
            self.assertEqual(readback.rdata, WRONG_SUM)

            neg_observed = monitor(negative_stdout)
            self.assertEqual(neg_observed.status, 'pass', neg_observed.reason)
            self.assertEqual(len(neg_observed.completions), 6)
            expected_negative = set(EXPECTED_COMPLETIONS)
            expected_negative.remove(
                ('data_mem', 16, True, RESULT_ADDR, 0xF, COMPUTED_SUM, 0))
            expected_negative.remove(
                ('data_mem', 18, False, RESULT_ADDR, 0xF, 0, COMPUTED_SUM))
            expected_negative.update({
                ('data_mem', 16, True, RESULT_ADDR, 0xF, WRONG_SUM, 0),
                ('data_mem', 18, False, RESULT_ADDR, 0xF, 0, WRONG_SUM),
            })
            self.assertEqual(_completion_tuples(neg_observed), expected_negative)

    def test_named_response_alu_positive_and_wrong_sum(self):
        """The named synthetic profile passes positively and fails negatively.

        The caller explicitly selects ``ALU_RESPONSE_WORKLOAD_ID``; the plan
        is never inferred from fixture defines, flags or trace content. The
        positive run earns a directed pass and clears ``smoke_only``; the
        INJECT_WRONG_ALU run keeps the real signature and final tohost write
        but fails the same named plan at the computed result.
        """
        with tempfile.TemporaryDirectory(prefix='named-alu-response-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text(CORE_IMAGE_TEXT, encoding='utf-8')
            data_image.write_text(DATA_IMAGE_TEXT, encoding='utf-8')

            def run(build_name: str, extra_flags: list[str]):
                # A known named workload makes the validator enable
                # TRACE_WB_EDGES itself; no env patch or flag inference here.
                return validate_wrapper_simulation(
                    cpu_name='alu_response', files_list=[], include_flags=[],
                    wrapper_path=FIXTURE, build_dir=root / build_name,
                    second_memory=True, memory_file=core_image,
                    data_memory_file=data_image, simulation_cycles=32,
                    extra_flags=extra_flags,
                    directed_workload=ALU_RESPONSE_WORKLOAD_ID,
                )

            # Distinct temporary build paths per variant; two small builds.
            positive = run('named-positive-build', [])
            negative = run('named-negative-build', ['-DINJECT_WRONG_ALU'])

        self.assertEqual((positive['status'], positive['stage']),
                         ('pass', 'directed'), positive)
        self.assertTrue(positive['signature_found'])
        self.assertFalse(positive['smoke_only'])
        evidence = positive['directed_validation']
        self.assertEqual(evidence['status'], 'passed')
        self.assertEqual(evidence['workload_id'], ALU_RESPONSE_WORKLOAD_ID)
        self.assertEqual((evidence['monitor_status'], evidence['oracle_status']),
                         ('pass', 'pass'))
        # Exact accepted/response cardinality 6 and one final tohost write.
        self.assertEqual((evidence['accepted_count'], evidence['response_count'],
                          evidence['completion_count']), (6, 6, 1))
        self.assertEqual(
            {(event['port'], event['cycle'], event['we'], event['addr'],
              event['sel'], event['wdata'], event['rdata'])
             for event in evidence['response_events']}, EXPECTED_COMPLETIONS)
        pos_events, pos_malformed = parse_accepted_events(positive['stdout_tail'])
        self.assertIsNone(pos_malformed)
        _write_checks(self, pos_events)

        # Same named ID, wrong arithmetic: the real signature and the single
        # final tohost write are retained, but the result stays smoke-only and
        # the same plan fails at the first oracle mismatch: index 2, field
        # wdata (expected 18, observed 19).
        self.assertEqual((negative['status'], negative['stage']),
                         ('directed_failed', 'directed'), negative)
        self.assertTrue(negative['signature_found'])
        self.assertTrue(negative['smoke_only'])
        bad = negative['directed_validation']
        self.assertEqual(bad['status'], 'failed')
        self.assertEqual(bad['workload_id'], ALU_RESPONSE_WORKLOAD_ID)
        self.assertEqual((bad['monitor_status'], bad['oracle_status']),
                         ('pass', 'fail'))
        self.assertEqual((bad['accepted_count'], bad['response_count'],
                          bad['completion_count']), (6, 6, 1))
        self.assertIn('index 2 mismatches on field wdata', bad['reason'])
        self.assertEqual(bad['expected_events'][2]['wdata'], COMPUTED_SUM)
        self.assertEqual(bad['observed_events'][2]['wdata'], WRONG_SUM)
        neg_events, neg_malformed = parse_accepted_events(negative['stdout_tail'])
        self.assertIsNone(neg_malformed)
        _write_checks(self, neg_events, computed_wdata=WRONG_SUM)


if __name__ == '__main__':
    unittest.main()
