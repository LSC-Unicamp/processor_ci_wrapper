"""Pure guards for the historical architectural-effect comparator."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scripts.p0_cv32e40s_arch_differential as capture

from scripts.p0_cv32e40s_arch_differential import PINS, first_difference, verify_pins


class ArchDifferentialTest(unittest.TestCase):
    def test_pin_drift_fails_closed(self):
        verify_pins(dict(PINS))
        drifted = dict(PINS, reference_wrapper_sha256='wrong')
        with self.assertRaisesRegex(RuntimeError, 'reference_wrapper_sha256'):
            verify_pins(drifted)
        missing = dict(PINS)
        del missing['memory_image_sha256']
        with self.assertRaisesRegex(RuntimeError, 'memory_image_sha256'):
            verify_pins(missing)

    def test_capture_guards_and_first_report_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / 'first.json'
            corrected = Path(tmp) / 'corrected.json'
            original = b'{"first": true}\n'
            first.write_bytes(original)
            with patch.object(capture, 'FIRST_REPORT_SHA256', capture.sha(original)):
                with self.assertRaisesRegex(RuntimeError, 'default capture refused'):
                    capture.guard_capture('default', first, corrected)
                self.assertEqual(capture.guard_capture('--capture-corrected', first, corrected), capture.sha(original))
                capture.write_new_report({'corrected': True}, corrected)
                with self.assertRaisesRegex(RuntimeError, 'already exists'):
                    capture.guard_capture('--capture-corrected', first, corrected)
                with self.assertRaises(FileExistsError):
                    capture.write_new_report({'overwrite': True}, corrected)
                self.assertEqual(first.read_bytes(), original)
                first.write_bytes(b'changed')
                corrected.unlink()
                with self.assertRaisesRegex(RuntimeError, 'first report hash drifted'):
                    capture.guard_capture('--capture-corrected', first, corrected)

    def test_first_difference_compares_ordered_effects(self):
        common = {'pc': '00001000', 'register': 'x1', 'value': '00000001'}
        left = [common, {'pc': '00001004', 'register': 'x2', 'value': '00000002'}]
        right = [common, {'pc': '00001004', 'register': 'x2', 'value': '00000003'}]
        self.assertEqual(first_difference(left, right)['ordinal'], 1)
        self.assertEqual(first_difference(left[:1], right)['reference'], right[1])
        self.assertIsNone(first_difference(right, right))


if __name__ == '__main__':
    unittest.main()
