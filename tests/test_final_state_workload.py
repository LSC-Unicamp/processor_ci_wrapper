"""Bounded synthetic final-memory-state workload with a negative mutation.

WRAP-01 / M1 test-side, response-aware evidence for the frozen
final-state/load-store criterion. The synthetic split bus-master fixture, its
memory images and the independent monitor/oracle checks live entirely under
``tests/fixtures/final_state`` and this file. The unnamed runs retain
signature-only smoke evidence; the explicitly named synthetic profile can
earn a directed pass. Neither run claims ISA or real-core coverage.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.hdl_process import validate_wrapper_simulation
from core.directed_workload import SPLIT_FINAL_STATE_WORKLOAD_ID, assess
from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events
from core.wishbone_response_monitor import monitor

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'final_state' / 'processorci_top.sv'

# Word-addressed hex lines as accepted by the internal Memory ($readmemh):
# word index 8 is byte address 0x20. The two images differ at that word so
# the simultaneous cycle-12 reads are distinguishable per port.
CORE_IMAGE_TEXT = '@08\nA1B2C3D4\n'
DATA_IMAGE_TEXT = '@08\n11223344\n'

SIGNATURE_ADDR = 0x3C
SIGNATURE_DATA = 5
TOHOST_ADDR = 0xFC
TOHOST_DATA = 0xC0DEF00D
DATA_WRITE_ADDR = 0x24
DATA_WRITE_DATA = 0xDEADBEEF
WRONG_DATA_WRITE_DATA = 0xDEADBE00

# The exact ordered selected data_mem ACCEPTED_EVENT plan (positive run):
#   12: initial data_mem read 0x11223344 at 0x20
#   14: data_mem write 0xDEADBEEF at 0x24
#   16: data_mem readback 0xDEADBEEF at 0x24
#   18: accepted data_mem signature write 0x3C <- 5
#   20: accepted data_mem final tohost write 0xFC <- 0xC0DEF00D
POSITIVE_PLAN = [
    ExpectedEvent('data_mem', False, 0x20, 0xF, 0, 0x11223344, 12),
    ExpectedEvent('data_mem', True, DATA_WRITE_ADDR, 0xF, DATA_WRITE_DATA, 0, 14),
    ExpectedEvent('data_mem', False, DATA_WRITE_ADDR, 0xF, 0, DATA_WRITE_DATA, 16),
    ExpectedEvent('data_mem', True, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA, 0, 18),
    ExpectedEvent('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0, 20),
]

# The exact ordered per-port completion set expected from the response-edge
# monitor: six completions including the core initial read at cycle 12.
EXPECTED_COMPLETIONS = {
    ('core', 12, False, 0x20, 0xF, 0, 0xA1B2C3D4),
    ('data_mem', 12, False, 0x20, 0xF, 0, 0x11223344),
    ('data_mem', 14, True, DATA_WRITE_ADDR, 0xF, DATA_WRITE_DATA, 0),
    ('data_mem', 16, False, DATA_WRITE_ADDR, 0xF, 0, DATA_WRITE_DATA),
    ('data_mem', 18, True, SIGNATURE_ADDR, 0xF, SIGNATURE_DATA, 0),
    ('data_mem', 20, True, TOHOST_ADDR, 0xF, TOHOST_DATA, 0),
}


def _completion_tuples(result) -> set:
    return {
        (event.port, event.cycle, event.we, event.addr, event.sel,
         event.wdata, event.rdata)
        for event in result.completions
    }


def _selected_data_mem_events(stdout: str):
    events, malformed = parse_accepted_events(stdout)
    return events, malformed


def _tohost_checks(testcase: unittest.TestCase, events) -> None:
    """Final tohost write happens exactly once and is the last event."""
    tohost = [event for event in events if event.addr == TOHOST_ADDR]
    testcase.assertEqual(len(tohost), 1, events)
    last = events[-1]
    testcase.assertEqual(
        (last.port, last.we, last.addr, last.sel, last.wdata, last.cycle),
        ('data_mem', True, TOHOST_ADDR, 0xF, TOHOST_DATA, 20),
    )


class FinalStateWorkloadTest(unittest.TestCase):
    def test_named_split_final_state_positive_and_wrong_write(self):
        with tempfile.TemporaryDirectory(prefix='named-final-state-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text(CORE_IMAGE_TEXT, encoding='utf-8')
            data_image.write_text(DATA_IMAGE_TEXT, encoding='utf-8')

            def run(build_name: str, extra_flags: list[str]):
                with patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
                    return validate_wrapper_simulation(
                        cpu_name='final_state', files_list=[], include_flags=[],
                        wrapper_path=FIXTURE, build_dir=root / build_name,
                        second_memory=True, memory_file=core_image,
                        data_memory_file=data_image, simulation_cycles=32,
                        extra_flags=extra_flags,
                        directed_workload=SPLIT_FINAL_STATE_WORKLOAD_ID,
                    )

            positive = run('named-positive-build', [])
            negative = run('named-negative-build', ['-DINJECT_WRONG_FINAL'])

        self.assertEqual((positive['status'], positive['stage']), ('pass', 'directed'),
                         positive)
        self.assertTrue(positive['signature_found'])
        self.assertFalse(positive['smoke_only'])
        evidence = positive['directed_validation']
        self.assertEqual(evidence['status'], 'passed')
        self.assertEqual(evidence['workload_id'], SPLIT_FINAL_STATE_WORKLOAD_ID)
        self.assertEqual((evidence['monitor_status'], evidence['oracle_status']),
                         ('pass', 'pass'))
        self.assertEqual((evidence['accepted_count'], evidence['response_count'],
                          evidence['completion_count']), (5, 6, 1))
        self.assertEqual(
            {(event['port'], event['cycle'], event['we'], event['addr'],
              event['sel'], event['wdata'], event['rdata'])
             for event in evidence['response_events']}, EXPECTED_COMPLETIONS)
        _tohost_checks(self, parse_accepted_events(positive['stdout_tail'])[0])

        # Mutate only the core completion in the captured trace. The selected
        # data_mem ACCEPTED_EVENT plan still passes its independent oracle.
        changed = 0
        mutated_lines = []
        for line in positive['stdout_tail'].splitlines():
            fields = line.split(',')
            if (len(fields) == 11 and fields[0] == 'WB_EDGE:core' and
                    fields[4] == '1' and fields[10] == '12'):
                self.assertEqual(fields[9].lower(), '0xa1b2c3d4')
                fields[9] = '0xA1B2C3D5'
                line = ','.join(fields)
                changed += 1
            mutated_lines.append(line)
        self.assertEqual(changed, 1)
        mutated_stdout = '\n'.join(mutated_lines)
        self.assertEqual(compare(POSITIVE_PLAN, mutated_stdout).status, 'pass')
        core_bad = assess(mutated_stdout, signature_found=True,
                          workload_id=SPLIT_FINAL_STATE_WORKLOAD_ID)
        self.assertEqual(core_bad['status'], 'failed')
        self.assertEqual((core_bad['monitor_status'], core_bad['oracle_status']),
                         ('pass', 'pass'))
        self.assertEqual((core_bad['accepted_count'], core_bad['response_count']),
                         (5, 6))
        self.assertEqual(core_bad['reason'], 'response 0 mismatches rdata')

        self.assertEqual((negative['status'], negative['stage']),
                         ('directed_failed', 'directed'), negative)
        self.assertTrue(negative['signature_found'])
        self.assertTrue(negative['smoke_only'])
        bad = negative['directed_validation']
        self.assertEqual(bad['status'], 'failed')
        self.assertEqual(bad['workload_id'], SPLIT_FINAL_STATE_WORKLOAD_ID)
        self.assertEqual((bad['monitor_status'], bad['oracle_status']),
                         ('pass', 'fail'))
        self.assertEqual((bad['accepted_count'], bad['response_count'],
                          bad['completion_count']), (5, 6, 1))
        self.assertIn('index 1 mismatches on field wdata', bad['reason'])
        self.assertEqual(bad['observed_events'][1]['wdata'], WRONG_DATA_WRITE_DATA)
        self.assertEqual(bad['observed_events'][3]['wdata'], SIGNATURE_DATA)
        _tohost_checks(self, parse_accepted_events(negative['stdout_tail'])[0])

    def test_final_state_positive_and_negative_mutations(self):
        with tempfile.TemporaryDirectory(prefix='final-state-workload-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text(CORE_IMAGE_TEXT, encoding='utf-8')
            data_image.write_text(DATA_IMAGE_TEXT, encoding='utf-8')

            def run(build_name: str, extra_flags: list[str]):
                with patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
                    return validate_wrapper_simulation(
                        cpu_name='final_state', files_list=[], include_flags=[],
                        wrapper_path=FIXTURE, build_dir=root / build_name,
                        second_memory=True, memory_file=core_image,
                        data_memory_file=data_image, simulation_cycles=32,
                        extra_flags=extra_flags,
                    )

            # Distinct temporary build paths per variant.
            positive = run('positive-build', [])
            negative = run('negative-build', ['-DINJECT_WRONG_FINAL'])

            # ---- Positive run: smoke-only signature, exact oracle plan. ----
            self.assertEqual(positive['status'], 'pass', positive)
            self.assertTrue(positive['signature_found'])
            self.assertTrue(positive['smoke_only'])
            self.assertEqual(positive['directed_validation']['status'], 'unknown')

            positive_stdout = positive['stdout_tail']
            events, malformed = _selected_data_mem_events(positive_stdout)
            self.assertIsNone(malformed)
            self.assertEqual(len(events), 5)
            self.assertTrue(all(event.port == 'data_mem' for event in events))
            _tohost_checks(self, events)

            selected = '\n'.join(
                event.raw_line for event in events if event.port == 'data_mem')
            oracle = compare(POSITIVE_PLAN, selected)
            self.assertEqual(oracle.status, 'pass', oracle.reason)
            self.assertEqual(oracle.event_count, 5)
            self.assertEqual(oracle.expected_count, 5)

            observed = monitor(positive_stdout)
            self.assertEqual(observed.status, 'pass', observed.reason)
            self.assertEqual(len(observed.completions), 6)
            self.assertEqual(_completion_tuples(observed), EXPECTED_COMPLETIONS)

            # ---- Negative run: same signature/tohost, oracle must fail. ----
            self.assertEqual(negative['status'], 'pass', negative)
            self.assertTrue(negative['signature_found'])
            # The negative run remains smoke-only with no directed promotion.
            self.assertTrue(negative['smoke_only'])
            self.assertEqual(negative['directed_validation']['status'], 'unknown')

            negative_stdout = negative['stdout_tail']
            neg_events, neg_malformed = _selected_data_mem_events(negative_stdout)
            self.assertIsNone(neg_malformed)
            self.assertEqual(len(neg_events), 5)
            self.assertTrue(all(event.port == 'data_mem' for event in neg_events))
            # Signature and tohost still happen in the negative run.
            self.assertEqual(
                [(event.cycle, event.we, event.addr, event.wdata)
                 for event in neg_events if event.we],
                [(14, True, DATA_WRITE_ADDR, WRONG_DATA_WRITE_DATA),
                 (18, True, SIGNATURE_ADDR, SIGNATURE_DATA),
                 (20, True, TOHOST_ADDR, TOHOST_DATA)],
            )
            _tohost_checks(self, neg_events)

            neg_selected = '\n'.join(
                event.raw_line for event in neg_events if event.port == 'data_mem')
            # The same independent positive plan fails at the first wrong
            # write: index 1, field wdata.
            neg_oracle = compare(POSITIVE_PLAN, neg_selected)
            self.assertEqual(neg_oracle.status, 'fail', neg_oracle.reason)
            self.assertEqual(neg_oracle.index, 1)
            self.assertEqual(neg_oracle.field, 'wdata')
            self.assertEqual(neg_oracle.expected.wdata, DATA_WRITE_DATA)
            self.assertEqual(neg_oracle.observed.wdata, WRONG_DATA_WRITE_DATA)
            self.assertEqual(neg_oracle.event_count, 5)
            # The cycle-16 readback observed the wrong payload.
            readback = next(event for event in neg_oracle.events
                            if event.cycle == 16 and not event.we)
            self.assertEqual(readback.rdata, WRONG_DATA_WRITE_DATA)

            neg_observed = monitor(negative_stdout)
            self.assertEqual(neg_observed.status, 'pass', neg_observed.reason)
            self.assertEqual(len(neg_observed.completions), 6)
            expected_negative = set(EXPECTED_COMPLETIONS)
            expected_negative.remove(
                ('data_mem', 14, True, DATA_WRITE_ADDR, 0xF, DATA_WRITE_DATA, 0))
            expected_negative.remove(
                ('data_mem', 16, False, DATA_WRITE_ADDR, 0xF, 0, DATA_WRITE_DATA))
            expected_negative.update({
                ('data_mem', 14, True, DATA_WRITE_ADDR, 0xF, WRONG_DATA_WRITE_DATA, 0),
                ('data_mem', 16, False, DATA_WRITE_ADDR, 0xF, 0, WRONG_DATA_WRITE_DATA),
            })
            self.assertEqual(_completion_tuples(neg_observed), expected_negative)


if __name__ == '__main__':
    unittest.main()
