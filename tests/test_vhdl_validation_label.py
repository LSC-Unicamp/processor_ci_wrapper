from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.hdl_process import validate_wrapper_simulation
from core.directed_workload import WORKLOAD_ID


class VhdlValidationLabelTests(unittest.TestCase):
    """Focused mocked tests of the VHDL signature validation label.

    No external simulator is required: the GHDL compile/run capture is mocked.
    """

    def _make_wrapper(self, root):
        wrapper = root / "wrapper.vhd"
        wrapper.write_text(
            'library ieee;\n'
            'use ieee.std_logic_1164.all;\n'
            'entity processorci_top is\n'
            'end entity;\n'
            'architecture rtl of processorci_top is\n'
            'begin\n'
            'end architecture;\n'
        )
        return wrapper

    def _mock_capture(self, stdout_text, returncode=0):
        fake = mock.MagicMock()
        fake.stdout = stdout_text
        fake.stderr = ''
        fake.returncode = returncode
        return mock.patch('core.hdl_process._run_capture', return_value=fake)

    def test_vhdl_success_path_is_signature_only(self):
        """VHDL 'Expected output reached' returns pass with smoke_only/signature_found True."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = self._make_wrapper(root)
            with self._mock_capture(
                stdout_text='some log\nExpected output reached\nmore log\n'
            ):
                result = validate_wrapper_simulation(
                    'fixture',
                    [str(wrapper)],
                    [],
                    wrapper_path=wrapper,
                    is_vhdl=True,
                    build_dir=root / 'build',
                )
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['stage'], 'signature')
        self.assertTrue(result['smoke_only'])
        self.assertTrue(result['signature_found'])
        self.assertIn('signature-only', result['reason'])
        self.assertFalse(result['transaction_validation']['complete'])

    def test_vhdl_negative_status_is_signature_missing(self):
        """VHDL run without expected signature returns signature_missing with both flags False."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = self._make_wrapper(root)
            with self._mock_capture(
                stdout_text='simulation finished\nno signature here\n'
            ):
                result = validate_wrapper_simulation(
                    'fixture',
                    [str(wrapper)],
                    [],
                    wrapper_path=wrapper,
                    is_vhdl=True,
                    build_dir=root / 'build',
                )
        self.assertEqual(result['status'], 'signature_missing')
        self.assertEqual(result['stage'], 'signature')
        self.assertFalse(result['smoke_only'])
        self.assertFalse(result['signature_found'])
        self.assertIn('not found', result['reason'])

    def test_directed_request_is_unsupported_for_vhdl(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = self._make_wrapper(root)
            with self._mock_capture(stdout_text='Expected output reached\n'):
                result = validate_wrapper_simulation(
                    'fixture', [str(wrapper)], [], wrapper_path=wrapper,
                    is_vhdl=True, build_dir=root / 'build',
                    directed_workload=WORKLOAD_ID,
                )
        self.assertEqual(result['status'], 'pass')
        self.assertTrue(result['smoke_only'])
        self.assertEqual(result['directed_validation']['status'], 'unsupported')


if __name__ == '__main__':
    unittest.main()
