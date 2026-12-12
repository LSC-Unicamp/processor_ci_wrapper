"""Pure comparisons against the saved semantic observation; no HDL invocation."""

import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import p2a_t02x_ghdl_ports as observer
from scripts.p2a_t02x_ghdl_ports import EXPECTED, compare_generics, compare_ports


SAVED = Path(__file__).resolve().parents[1] / 'docs/p2a-t02x-ghdl-ports-2026-12-12.json'


class CompareObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = json.loads(SAVED.read_text())
        if cls.saved['tool_exit_code'] != 0:
            raise unittest.SkipTest('saved semantic XML invocation unavailable')

    def test_saved_observation(self):
        self.assertEqual(compare_ports(self.saved['ports'], EXPECTED)['status'], 'matched')
        self.assertEqual(compare_generics(self.saved['generics'])['status'], 'matched')
        self.assertEqual(self.saved['generic_selection']['state'], 'omitted')
        self.assertEqual(self.saved['generic_comparison']['unresolved'], [])
        self.assertFalse(any('generic defaults remain unresolved or differ' in limit
                             for limit in self.saved['limits']))

    def test_existing_report_blocks_pin_reads_and_ghdl(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'saved.json'
            output.write_text('accepted evidence\n')
            with (patch.object(observer, 'OUTPUT', output),
                  patch.object(observer, 'check_pins') as pins,
                  patch.object(observer.subprocess, 'run') as subprocess_run):
                with self.assertRaises(FileExistsError):
                    observer.main()
                pins.assert_not_called()
                subprocess_run.assert_not_called()
            self.assertEqual(output.read_text(), 'accepted evidence\n')

    def test_reject_width_direction_and_name_mutations(self):
        for field, name, value in (
            ('width', 'instr_addr_o', 31),
            ('direction', 'data_rvalid_i', 'out'),
            ('name', 'instr_req_o', 'data_req_o'),
        ):
            with self.subTest(field=field):
                ports = copy.deepcopy(self.saved['ports'])
                port = next(p for p in ports if p['name'] == name)
                if field == 'width':
                    port['type']['width'] = value
                elif field == 'direction':
                    port['mode'] = value
                else:
                    port['name'] = value
                result = compare_ports(ports, EXPECTED)
                self.assertEqual(result['status'], 'mismatch')
                self.assertEqual(result['first_difference']['field'], field)


if __name__ == '__main__':
    unittest.main()
