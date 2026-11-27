from __future__ import annotations

import unittest

from core.wishbone_response_monitor import monitor


def _edge(*, port='core', rst_n=1, cyc=0, stb=0, ack=0, we=1,
          addr=0x3C, sel=0xF, wdata=5, rdata=0, cycle=10):
    return (
        f'WB_EDGE:{port},{rst_n},{cyc},{stb},{ack},{we},'
        f'0x{addr:08X},0x{sel:X},0x{wdata:08X},0x{rdata:08X},{cycle}'
    )


class WishboneResponseMonitorTests(unittest.TestCase):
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
