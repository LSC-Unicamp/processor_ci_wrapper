"""Pure ordered port comparison; no HDL tool invocation."""

import copy
import unittest

from core.f03x_checked_binding import ROWS
from scripts.p2a_f03x_ghdl_ports import compare_ports


def observed():
    return [{'name': name, 'mode': direction, 'type': {'width': width}}
            for name, direction, width, *_ in ROWS]


class ComparePortsTests(unittest.TestCase):
    def test_exact_rows(self):
        result = compare_ports(observed(), ROWS)
        self.assertEqual(result['status'], 'matched')

    def test_each_field_mutation(self):
        for field, value in [('name', 'wrong'), ('mode', 'out'), ('width', 8)]:
            with self.subTest(field=field):
                ports = copy.deepcopy(observed())
                if field == 'width':
                    ports[0]['type']['width'] = value
                else:
                    ports[0][field] = value
                result = compare_ports(ports, ROWS)
                self.assertEqual(result['status'], 'mismatch')
                self.assertEqual(result['first_difference']['field'],
                                 'direction' if field == 'mode' else field)
                self.assertEqual(result['first_difference']['index'], 0)

    def test_unresolved_width(self):
        ports = observed()
        ports[0]['type'] = {'width': None, 'limit': 'XML range unavailable'}
        result = compare_ports(ports, ROWS)
        self.assertEqual(result['status'], 'partial/unresolved')
        self.assertEqual(result['first_unresolved']['reason'], 'XML range unavailable')


if __name__ == '__main__':
    unittest.main()
