import unittest

from core.checked_vhdl_binding import Binding, BindingError, Port, checked_port_map


class CheckedBindingTest(unittest.TestCase):
    def setUp(self):
        self.ports = [Port('clk_i', 'in', 1, 'clock'), Port('req_o', 'out', 1, 'request'),
                      Port('gnt_i', 'in', 1, 'grant'), Port('rvalid_i', 'in', 1, 'response_valid')]
        self.bindings = [Binding('clk_i', 'signal', 'clk', 1, 'clock'),
                         Binding('req_o', 'signal', 'req', 1, 'request'),
                         Binding('gnt_i', 'signal', 'req', 1, 'grant'),
                         Binding('rvalid_i', 'signal', 'registered_ack', 1, 'response_valid')]

    def test_explicit_plan(self):
        self.assertEqual(checked_port_map(self.ports, self.bindings)['rvalid_i'], 'registered_ack')

    def test_missing_grant_rejected(self):
        with self.assertRaisesRegex(BindingError, 'missing required binding: gnt_i'):
            checked_port_map(self.ports, [b for b in self.bindings if b.port != 'gnt_i'])

    def test_swapped_response_rejected(self):
        wrong = self.bindings[:-1] + [Binding('rvalid_i', 'signal', 'other_ack', 1, 'data_response_valid')]
        with self.assertRaisesRegex(BindingError, 'width/role mismatch'):
            checked_port_map(self.ports, wrong)

    def test_unknown_and_default_rejected(self):
        with self.assertRaisesRegex(BindingError, 'unknown port'):
            checked_port_map(self.ports, self.bindings + [Binding('alien', 'signal', 'x', 1, 'clock')])
        wrong = self.bindings[:-1] + [Binding('rvalid_i', 'constant', "'0'", 1, 'response_valid')]
        with self.assertRaisesRegex(BindingError, 'active protocol port requires signal'):
            checked_port_map(self.ports, wrong)
        with self.assertRaisesRegex(BindingError, 'unsupported constant'):
            checked_port_map(
                self.ports + [Port('enable_i', 'in', 1, 'control')],
                self.bindings + [Binding('enable_i', 'constant', '0', 1, 'control')],
            )


if __name__ == '__main__': unittest.main()
