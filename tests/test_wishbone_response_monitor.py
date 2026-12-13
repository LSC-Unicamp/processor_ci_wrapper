from __future__ import annotations

import unittest
import json
from pathlib import Path

from core.wishbone_response_monitor import monitor, reconcile_accepted


def _edge(*, port='core', rst_n=1, cyc=0, stb=0, ack=0, we=1,
          addr=0x3C, sel=0xF, wdata=5, rdata=0, cycle=10):
    return (
        f'WB_EDGE:{port},{rst_n},{cyc},{stb},{ack},{we},'
        f'0x{addr:08X},0x{sel:X},0x{wdata:08X},0x{rdata:08X},{cycle}'
    )


class WishboneResponseMonitorTests(unittest.TestCase):
    def test_saved_classic_completion_and_accepted_event_reconciliation(self):
        receipt = Path(__file__).resolve().parents[1] / (
            'docs/p0a-classic-wb-directed-receipt-2026-12-13.json')
        stdout = json.loads(receipt.read_text())['result']['stdout_tail']
        accepted = [line for line in stdout.splitlines()
                    if line.startswith('ACCEPTED_EVENT:')]
        self.assertEqual(len(accepted), 4)
        good = reconcile_accepted(stdout)
        self.assertEqual((good.status, good.completion_count, good.accepted_count),
                         ('pass', 4, 4))

        missing = reconcile_accepted(stdout.replace(accepted[1] + '\n', '', 1))
        self.assertEqual((missing.status, missing.index, missing.field),
                         ('fail', 1, 'cycle'))
        extra = reconcile_accepted(stdout.replace(accepted[0],
                                                  accepted[0] + '\n' + accepted[0], 1))
        self.assertEqual((extra.status, extra.index, extra.field),
                         ('fail', 1, 'cycle'))
        changed = reconcile_accepted(stdout.replace('0x000000FC,0xF,0xC0DEF00D',
                                                     '0x000000FC,0xF,0xC0DEF00E', 1))
        self.assertEqual((changed.status, changed.index, changed.field),
                         ('fail', 3, 'wdata'))
        absent = reconcile_accepted('\n'.join(
            line for line in stdout.splitlines() if not line.startswith('ACCEPTED_EVENT:')))
        self.assertEqual(absent.status, 'unsupported')

    def test_reconciliation_preserves_interleaved_port_order(self):
        trace = '\n'.join([
            _edge(port='core', cyc=1, stb=1, cycle=10),
            _edge(port='data_mem', cyc=1, stb=1, ack=1, cycle=10),
            'ACCEPTED_EVENT:data_mem,W,0x0000003C,0xF,0x00000005,0x00000000,10',
            _edge(port='core', cyc=1, stb=1, ack=1, cycle=12),
            'ACCEPTED_EVENT:core,W,0x0000003C,0xF,0x00000005,0x00000000,12',
        ])
        self.assertEqual(reconcile_accepted(trace).status, 'pass')
        orphan = trace + '\nACCEPTED_EVENT:core,W,0x0000003C,0xF,0x00000005,0x00000000,14'
        result = reconcile_accepted(orphan)
        self.assertEqual((result.status, result.index, result.field),
                         ('fail', 2, '<count>'))

    def test_immediate_and_consecutive_equal_responses(self):
        trace = '\n'.join([
            _edge(cyc=1, stb=1, ack=1, cycle=10),
            _edge(cyc=1, stb=1, ack=1, cycle=12),
            'END_OF_SIM,100',
        ])
        result = monitor(trace)
        self.assertEqual(result.status, 'pass', result.reason)
        self.assertEqual([item.cycle for item in result.completions], [10, 12])
        self.assertEqual(result.port_counts, (('core', 2),))

    def test_delayed_response_requires_stable_request(self):
        start = _edge(cyc=1, stb=1, cycle=10)
        wait = _edge(cyc=1, stb=1, cycle=12)
        accept = _edge(cyc=1, stb=1, ack=1, cycle=14)
        self.assertEqual(monitor('\n'.join([start, wait, accept])).status, 'pass')

        changed = monitor('\n'.join([
            start, wait, _edge(cyc=1, stb=1, ack=1, addr=0x40, cycle=14),
        ]))
        self.assertEqual((changed.status, changed.field, changed.cycle),
                         ('fail', 'addr', 14))
        dropped = monitor('\n'.join([start, _edge(cyc=1, stb=0, cycle=12)]))
        self.assertEqual((dropped.status, dropped.field), ('fail', 'stb'))

    def test_unsolicited_and_missing_response(self):
        unsolicited = monitor(_edge(ack=1))
        self.assertEqual((unsolicited.status, unsolicited.field), ('fail', 'ack'))
        missing = monitor(_edge(cyc=1, stb=1, ack=0))
        self.assertEqual((missing.status, missing.port, missing.cycle),
                         ('fail', 'core', 10))
        self.assertIn('no response', missing.reason)

    def test_interleaved_ports_and_reset_epoch(self):
        trace = '\n'.join([
            _edge(port='core', cyc=1, stb=1, cycle=10),
            _edge(port='data_mem', cyc=1, stb=1, ack=1, cycle=10),
            _edge(port='core', rst_n=0, cyc=1, stb=1, cycle=12),
            _edge(port='data_mem', cyc=1, stb=1, ack=1, cycle=12),
            _edge(port='core', rst_n=0, cycle=14),
            _edge(port='core', cyc=1, stb=1, ack=1, cycle=16),
        ])
        result = monitor(trace)
        self.assertEqual(result.status, 'pass', result.reason)
        self.assertEqual(result.port_counts, (('core', 1), ('data_mem', 2)))
        self.assertEqual([(item.port, item.epoch) for item in result.completions],
                         [('data_mem', 0), ('data_mem', 0), ('core', 1)])

        stale = monitor('\n'.join([
            _edge(cyc=1, stb=1, cycle=10),
            _edge(rst_n=0, cycle=12),
            _edge(ack=1, cycle=14),
        ]))
        self.assertEqual((stale.status, stale.field, stale.cycle),
                         ('fail', 'ack', 14))

    def test_absent_malformed_and_duplicate_cycle(self):
        self.assertEqual(monitor('END_OF_SIM,100').status, 'unsupported')
        malformed = monitor(_edge(cyc=1, stb=1, ack=1) + '\nWB_EDGE:broken')
        self.assertEqual(malformed.status, 'malformed')
        self.assertEqual(len(malformed.completions), 1)
        duplicate = monitor('\n'.join([_edge(cycle=10), _edge(cycle=10)]))
        self.assertEqual((duplicate.status, duplicate.field), ('fail', 'cycle'))


if __name__ == '__main__':
    unittest.main()
