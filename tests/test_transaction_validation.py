from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.hdl_process import (
    _parse_signature,
    _validate_transactions,
    validate_wrapper_simulation,
)


def _bus_line(we, addr, wdata, rdata, cycle):
    kind = 'W' if we else 'R'
    return f'BUS:{kind},0x{addr:08X},0x{wdata:08X},0x{rdata:08X},{cycle}'


class TransactionValidationTests(unittest.TestCase):
    """Unit tests for the deterministic bus-trace validator.

    The validator checks trace-level consistency only (observed cycles strictly
    increasing, plus an explicit END_OF_SIM marker). It is NOT protocol
    validation: no expected address/data/mask or one-response handshake
    invariant is checked.
    """

    def test_known_good_trace_consistent(self):
        stdout = (
            _bus_line(1, 0x3C, 0x5, 0x0, 10)
            + '\n'
            + _bus_line(0, 0x10, 0x0, 0xA, 20)
            + '\n'
            + 'END_OF_SIM,100\n'
        )
        result = _validate_transactions(stdout)
        self.assertTrue(result['ordered'])
        self.assertTrue(result['complete'])
        self.assertEqual(result['transaction_count'], 2)
        self.assertTrue(result['trace_consistent'])
        self.assertEqual(result['complete_cycle'], 100)

    def test_signature_but_broken_unordered(self):
        stdout = (
            '0x0000003C,0x00000005,10\n'  # legacy signature line
            + _bus_line(1, 0x3C, 0x5, 0x0, 10) + '\n'
            + _bus_line(0, 0x10, 0x0, 0xA, 5) + '\n'  # out of order
            + 'END_OF_SIM,100\n'
        )
        self.assertTrue(_parse_signature(stdout))
        result = _validate_transactions(stdout)
        self.assertFalse(result['ordered'])
        self.assertTrue(result['complete'])
        self.assertFalse(result['trace_consistent'])

    def test_signature_but_broken_wrong_transaction(self):
        """Negative regression: signature present but transaction content is
        wrong (address/data do not match the signed expectation). Trace may be
        ordered and complete, but this is NOT protocol validation and must not
        be treated as passing any expected sequence."""
        stdout = (
            '0x0000003C,0x00000005,10\n'  # legacy signature line
            + _bus_line(1, 0xDEAD, 0xBEEF, 0x0, 10) + '\n'  # wrong addr/data
            + _bus_line(0, 0x10, 0x0, 0xA, 20) + '\n'
            + 'END_OF_SIM,100\n'
        )
        self.assertTrue(_parse_signature(stdout))
        result = _validate_transactions(stdout)
        self.assertTrue(result['ordered'])
        self.assertTrue(result['complete'])
        self.assertTrue(result['trace_consistent'])
        self.assertEqual(result['transactions'][0]['addr'], 0xDEAD)
        self.assertEqual(result['transactions'][0]['wdata'], 0xBEEF)

    def test_signature_but_broken_missing_completion(self):
        stdout = (
            '0x0000003C,0x00000005,10\n'
            + _bus_line(1, 0x3C, 0x5, 0x0, 10) + '\n'
            + _bus_line(0, 0x10, 0x0, 0xA, 20) + '\n'
            # no COMPLETE marker
        )
        self.assertTrue(_parse_signature(stdout))
        result = _validate_transactions(stdout)
        self.assertTrue(result['ordered'])
        self.assertFalse(result['complete'])
        self.assertFalse(result['trace_consistent'])

    def test_no_transactions_not_trace_consistent(self):
        result = _validate_transactions('END_OF_SIM,100\n')
        self.assertTrue(result['complete'])
        self.assertFalse(result['trace_consistent'])

    def test_empty_stdout(self):
        result = _validate_transactions('')
        self.assertFalse(result['ordered'])
        self.assertFalse(result['complete'])
        self.assertFalse(result['trace_consistent'])
        self.assertEqual(result['transaction_count'], 0)

    def test_legacy_signature_alone_is_not_trace_consistent(self):
        stdout = '0x0000003C,0x00000005,42\n'
        self.assertTrue(_parse_signature(stdout))
        self.assertFalse(_validate_transactions(stdout)['trace_consistent'])


class WrapperSimulationTransactionTests(unittest.TestCase):
    """Integration-style tests driving validate_wrapper_simulation with a
    mocked simulation so the new result fields are exercised end to end."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='txn-validation-test-')
        self.root = Path(self.tmp.name)
        self.wrapper = self.root / 'wrapper.sv'
        self.wrapper.write_text(
            'module processorci_top;\n'
            '  logic clk, rst_n, cyc, stb, we;\n'
            '  logic [31:0] addr, data_out, data_in;\n'
            'endmodule\n',
            encoding='utf-8',
        )
        self.build_dir = self.root / 'build'

    def tearDown(self):
        self.tmp.cleanup()

    def _run_validated(self, stdout_text, returncode=0):
        def fake_capture(cmd, cwd=None, env=None, timeout=None):
            # The real flow wipes build/ at startup; create a fake simulation
            # executable during the (mocked) compile step so the build check
            # inside validate_wrapper_simulation passes.
            if cmd and 'verilator' in str(cmd[0]):
                sim_exe = self.build_dir / 'build' / 'Vverification_top'
                sim_exe.parent.mkdir(parents=True, exist_ok=True)
                sim_exe.touch()
            return subprocess.CompletedProcess([], returncode, stdout_text, '')

        with mock.patch('core.hdl_process._run_capture', side_effect=fake_capture):
            return validate_wrapper_simulation(
                'fixture',
                [],
                [],
                wrapper_path=self.wrapper,
                build_dir=self.build_dir,
            )

    def test_known_good_full_pass(self):
        stdout = (
            '0x0000003C,0x00000005,10\n'  # legacy signature line
            + _bus_line(1, 0x3C, 0x5, 0x0, 10) + '\n'
            + _bus_line(0, 0x10, 0x0, 0xA, 20) + '\n'
            + 'END_OF_SIM,100\n'
        )
        result = self._run_validated(stdout)
        self.assertEqual(result['status'], 'pass')
        # Any signature success is smoke-only / signature-only, never full
        # behavioral validation.
        self.assertTrue(result['smoke_only'])
        self.assertTrue(result['signature_found'])
        self.assertTrue(result['transaction_validation']['trace_consistent'])
        self.assertTrue(result['transaction_validation']['ordered'])
        self.assertTrue(result['transaction_validation']['complete'])
        self.assertIn('smoke-only/signature-only', result['reason'])
        self.assertNotIn('full', result['reason'].lower())

    def test_signature_but_broken_is_smoke_only(self):
        stdout = (
            '0x0000003C,0x00000005,10\n'
            + _bus_line(1, 0x3C, 0x5, 0x0, 10) + '\n'
            + _bus_line(0, 0x10, 0x0, 0xA, 5) + '\n'
            + 'END_OF_SIM,100\n'
        )
        result = self._run_validated(stdout)
        # The legacy signature still yields a 'pass' outcome but it is labelled
        # smoke-only and must not be claimed as full or protocol validation.
        self.assertEqual(result['status'], 'pass')
        self.assertTrue(result['smoke_only'])
        self.assertTrue(result['signature_found'])
        self.assertFalse(result['transaction_validation']['trace_consistent'])
        self.assertFalse(result['transaction_validation']['ordered'])
        self.assertIn('smoke-only/signature-only', result['reason'])
        self.assertNotIn('full', result['reason'].lower())

    def test_signature_plus_wrong_transaction_is_not_protocol_pass(self):
        """Negative regression: a signature is present and the trace is
        internally consistent, but the transaction content is wrong. This is
        trace-level consistency only, never protocol validation, and must not
        be treated as passing any expected address/data sequence."""
        stdout = (
            '0x0000003C,0x00000005,10\n'
            + _bus_line(1, 0xDEAD, 0xBEEF, 0x0, 10) + '\n'
            + _bus_line(0, 0x10, 0x0, 0xA, 20) + '\n'
            + 'END_OF_SIM,100\n'
        )
        result = self._run_validated(stdout)
        self.assertEqual(result['status'], 'pass')
        self.assertTrue(result['signature_found'])
        # Trace is ordered and complete -> trace-level consistency holds.
        self.assertTrue(result['transaction_validation']['trace_consistent'])
        # But the transaction content does not match the signed expectation;
        # the validator performs no expected-sequence/protocol check.
        tx = result['transaction_validation']['transactions'][0]
        self.assertEqual(tx['addr'], 0xDEAD)
        self.assertEqual(tx['wdata'], 0xBEEF)
        # A signature plus wrong transaction does not qualify behaviorally:
        # it is smoke-only / signature-only, never a protocol or behavioral
        # pass. trace_consistent is evidence only.
        self.assertTrue(result['smoke_only'])
        self.assertIn('smoke-only/signature-only', result['reason'])


if __name__ == '__main__':
    unittest.main()
