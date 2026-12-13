"""Bounded synthetic branch/jump response-aware workload with a negative mutation.

WRAP-01 / M1 test-side, response-aware evidence for the branch/jump part of
the workload set. The synthetic non-ISA bus-master fixture, its memory images
and the independent monitor/oracle checks live entirely under
``tests/fixtures/control_flow`` and this file. Nothing here changes production
validation behaviour, promotes a directed result, or claims RISC-V branch/jump
ISA correctness, a real core, or M1 closure: every run stays
``smoke_only=True`` with ``directed_validation.status == 'unknown'``.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.hdl_process import validate_wrapper_simulation
from core.directed_workload import CONTROL_FLOW_WORKLOAD_ID
from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events
from core.wishbone_response_monitor import monitor

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'control_flow' / 'processorci_top.sv'

# Word-addressed hex lines as accepted by the internal Memory ($readmemh):
# word index N is byte address 4*N. The data image pins the branch condition
# word at 0x20 (bit 0 = 1 -> taken), the jump-target words at the taken (0x40)
# and fallback (0x24) path addresses, and the word read at the jump target
# 0x60. The core port stays idle for the whole run, so the core image content
# is never read; it carries a single documented placeholder word.
CORE_IMAGE_TEXT = '@00\n00000000\n'
DATA_IMAGE_TEXT = '@08\n00000001\n@09\n00000060\n@10\n00000060\n@18\nDEADBEEF\n'

COND_ADDR = 0x20
TAKEN_ADDR = 0x40
FALLBACK_ADDR = 0x24
JUMP_TARGET_ADDR = 0x60
SIGNATURE_ADDR = 0x3C
SIGNATURE_DATA = 5
TOHOST_ADDR = 0xFC
TOHOST_DATA = 0xC0DEF00D

COND_WORD = 0x00000001       # bit 0 = 1 -> the pinned branch is TAKEN
TAKEN_WORD = 0x00000060      # jump-target word on the taken path
FALLBACK_WORD = 0x00000060   # jump-target word on the fallback path
TARGET_WORD = 0xDEADBEEF     # word read at the jump target; unused

# The exact ordered selected data_mem ACCEPTED_EVENT plan (positive run):
#   12: data_mem read 0x20 -> condition word with bit 0 = 1 (taken)
#   14: data_mem read 0x40 -> jump-target word 0x60 (taken path)
#   16: data_mem read 0x60 -> the jump target supplied by the cycle-14 response
#   18: accepted data_mem signature write 0x3C <- 5
#   20: accepted data_mem final tohost write 0xFC <- 0xC0DEF00D
POSITIVE_PLAN = [
    ExpectedEvent('data_mem', False, COND_ADDR, 0xF, 0, COND_WORD, 12),
    ExpectedEvent('data_mem', False, TAKEN_ADDR, 0xF, 0, TAKEN_WORD, 14),
    ExpectedEvent('data_mem', False, JUMP_TARGET_ADDR, 0xF, 0, TARGET_WORD, 16),
    ExpectedEvent('data_mem', True, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA, 0, 18),
    ExpectedEvent('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 20),
]

# The exact ordered per-port completion set expected from the response-edge
# monitor (positive run): five data_mem completions; the idle core port
# contributes none.
EXPECTED_COMPLETIONS = {
    ('data_mem', 12, False, COND_ADDR, 0xF, 0, COND_WORD),
    ('data_mem', 14, False, TAKEN_ADDR, 0xF, 0, TAKEN_WORD),
    ('data_mem', 16, False, JUMP_TARGET_ADDR, 0xF, 0, TARGET_WORD),
    ('data_mem', 18, True, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA, 0),
    ('data_mem', 20, True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0),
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


def _control_flow_checks(testcase: unittest.TestCase, events) -> None:
    """The taken branch and the jump must be provable from returned words.

    The first response at 0x20 must have bit 0 set (the fixture's taken
    condition), the second read must therefore land on the taken address
    0x40 (never the fallback 0x24), and the third read must land on the jump
    target returned by the second response.
    """
    testcase.assertEqual(len(events), 5)
    first, second, third = events[0], events[1], events[2]
    # First response at 0x20 selects the branch; bit 0 = 1 means taken.
    testcase.assertEqual((first.we, first.addr, first.cycle), (False, COND_ADDR, 12))
    testcase.assertTrue(first.rdata & 1, 'pinned condition word must be odd')
    # The branch was taken: the second read is at 0x40, not the fallback.
    testcase.assertEqual(second.addr, TAKEN_ADDR)
    testcase.assertNotEqual(second.addr, FALLBACK_ADDR)
    # The second response supplies the explicit jump target, and the third
    # read lands on exactly that returned word.
    testcase.assertEqual(second.rdata, JUMP_TARGET_ADDR)
    testcase.assertEqual(third.addr, second.rdata)
    testcase.assertEqual(third.cycle, 16)


def _write_checks(testcase: unittest.TestCase, events) -> None:
    """Signature and final tohost happen exactly once, tohost is last."""
    writes = [event for event in events if event.we]
    testcase.assertEqual(
        [(event.cycle, event.addr, event.sel, event.wdata) for event in writes],
        [(18, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA),
         (20, TOHOST_ADDR, 0xF, TOHOST_DATA)],
    )
    tohost = [event for event in events if event.addr == TOHOST_ADDR]
    testcase.assertEqual(len(tohost), 1, events)
    last = events[-1]
    testcase.assertEqual(
        (last.port, last.we, last.addr, last.sel, last.wdata, last.cycle),
        ('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 20),
    )


class ControlFlowWorkloadTest(unittest.TestCase):
    def test_named_response_control_flow_rejects_wrong_branch(self):
        """An explicit named plan promotes only the response-correct branch."""
        with tempfile.TemporaryDirectory(prefix='named-control-flow-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text(CORE_IMAGE_TEXT, encoding='utf-8')
            data_image.write_text(DATA_IMAGE_TEXT, encoding='utf-8')

            def run(name: str, flags: list[str]):
                return validate_wrapper_simulation(
                    cpu_name='control_flow', files_list=[], include_flags=[],
                    wrapper_path=FIXTURE, build_dir=root / name,
                    second_memory=True, memory_file=core_image,
                    data_memory_file=data_image, simulation_cycles=32,
                    extra_flags=flags, directed_workload=CONTROL_FLOW_WORKLOAD_ID,
                )

            positive = run('positive', [])
            negative = run('wrong-branch', ['-DINJECT_WRONG_BRANCH'])

        self.assertEqual((positive['status'], positive['stage']), ('pass', 'directed'))
        self.assertFalse(positive['smoke_only'])
        passed = positive['directed_validation']
        self.assertEqual((passed['status'], passed['workload_id']),
                         ('passed', CONTROL_FLOW_WORKLOAD_ID))
        self.assertEqual((passed['accepted_count'], passed['response_count'],
                          passed['completion_count']), (5, 5, 1))

        self.assertEqual((negative['status'], negative['stage']),
                         ('directed_failed', 'directed'))
        self.assertTrue(negative['signature_found'])
        self.assertTrue(negative['smoke_only'])
        failed = negative['directed_validation']
        self.assertEqual((failed['status'], failed['workload_id'],
                          failed['oracle_status']),
                         ('failed', CONTROL_FLOW_WORKLOAD_ID, 'fail'))
        self.assertIn('event at index 1', failed['reason'])
        self.assertIn('addr', failed['reason'])

    def test_control_flow_positive_and_negative_mutations(self):
        with tempfile.TemporaryDirectory(prefix='control-flow-workload-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text(CORE_IMAGE_TEXT, encoding='utf-8')
            data_image.write_text(DATA_IMAGE_TEXT, encoding='utf-8')

            def run(build_name: str, extra_flags: list[str]):
                with patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
                    return validate_wrapper_simulation(
                        cpu_name='control_flow', files_list=[], include_flags=[],
                        wrapper_path=FIXTURE, build_dir=root / build_name,
                        second_memory=True, memory_file=core_image,
                        data_memory_file=data_image, simulation_cycles=32,
                        extra_flags=extra_flags,
                    )

            # Distinct temporary build paths per variant; two small builds.
            positive = run('positive-build', [])
            negative = run('negative-build', ['-DINJECT_WRONG_BRANCH'])

            # ---- Positive run: smoke-only signature, exact oracle plan. ----
            self.assertEqual(positive['status'], 'pass', positive)
            self.assertTrue(positive['signature_found'])
            self.assertTrue(positive['smoke_only'])
            self.assertEqual(positive['directed_validation']['status'], 'unknown')

            positive_stdout = positive['stdout_tail']
            events, malformed = _parsed_events(positive_stdout)
            self.assertIsNone(malformed)
            self.assertEqual(len(events), 5)
            self.assertTrue(all(event.port == 'data_mem' for event in events))
            # Concrete cycle numbers are strictly increasing (order check).
            cycles = [event.cycle for event in events]
            self.assertEqual(cycles, sorted(cycles))
            self.assertEqual(len(set(cycles)), len(cycles))
            _control_flow_checks(self, events)
            _write_checks(self, events)

            selected = '\n'.join(
                event.raw_line for event in events if event.port == 'data_mem')
            oracle = compare(POSITIVE_PLAN, selected)
            self.assertEqual(oracle.status, 'pass', oracle.reason)
            self.assertEqual(oracle.event_count, 5)
            self.assertEqual(oracle.expected_count, 5)

            observed = monitor(positive_stdout)
            self.assertEqual(observed.status, 'pass', observed.reason)
            self.assertEqual(len(observed.completions), 5)
            self.assertEqual(_completion_tuples(observed), EXPECTED_COMPLETIONS)

            # ---- Negative run: same first response, wrong branch address. ----
            self.assertEqual(negative['status'], 'pass', negative)
            self.assertTrue(negative['signature_found'])
            # The negative run remains smoke-only with no directed promotion.
            self.assertTrue(negative['smoke_only'])
            self.assertEqual(negative['directed_validation']['status'], 'unknown')

            negative_stdout = negative['stdout_tail']
            neg_events, neg_malformed = _parsed_events(negative_stdout)
            self.assertIsNone(neg_malformed)
            self.assertEqual(len(neg_events), 5)
            self.assertTrue(all(event.port == 'data_mem' for event in neg_events))
            # The first response is unchanged: the same condition word at 0x20.
            self.assertEqual(
                (neg_events[0].cycle, neg_events[0].we, neg_events[0].addr,
                 neg_events[0].sel, neg_events[0].rdata),
                (12, False, COND_ADDR, 0xF, COND_WORD),
            )
            # Only the branch decision changed: the second read is the
            # fallback 0x24 instead of the taken 0x40, with the same cycle.
            self.assertEqual(
                (neg_events[1].cycle, neg_events[1].we, neg_events[1].addr,
                 neg_events[1].sel, neg_events[1].rdata),
                (14, False, FALLBACK_ADDR, 0xF, FALLBACK_WORD),
            )
            # Signature and tohost still happen in the negative run.
            _write_checks(self, neg_events)

            neg_selected = '\n'.join(
                event.raw_line for event in neg_events if event.port == 'data_mem')
            # The same independent positive plan fails at the branch-address
            # event: index 1, field addr (expected 0x40, observed 0x24).
            neg_oracle = compare(POSITIVE_PLAN, neg_selected)
            self.assertEqual(neg_oracle.status, 'fail', neg_oracle.reason)
            self.assertEqual(neg_oracle.index, 1)
            self.assertEqual(neg_oracle.field, 'addr')
            self.assertEqual(neg_oracle.expected.addr, TAKEN_ADDR)
            self.assertEqual(neg_oracle.observed.addr, FALLBACK_ADDR)
            self.assertEqual(neg_oracle.event_count, 5)

            neg_observed = monitor(negative_stdout)
            self.assertEqual(neg_observed.status, 'pass', neg_observed.reason)
            self.assertEqual(len(neg_observed.completions), 5)
            expected_negative = set(EXPECTED_COMPLETIONS)
            expected_negative.remove(
                ('data_mem', 14, False, TAKEN_ADDR, 0xF, 0, TAKEN_WORD))
            expected_negative.add(
                ('data_mem', 14, False, FALLBACK_ADDR, 0xF, 0, FALLBACK_WORD))
            self.assertEqual(_completion_tuples(neg_observed), expected_negative)


if __name__ == '__main__':
    unittest.main()
