"""Regression tests for Wrapper fixtures exercising real validation logic.

These tests call `core.hdl_process.validate_wrapper_simulation` directly against
explicit synthetic fixtures under `tests/fixtures/**`. They exercise the actual
validation pipeline (Verilator compilation, simulation execution, signature
parsing, and behavioral transaction validation) rather than signature-only
certification, and are independent of external core commits, RTL repos, Ollama,
or network access.

Each fixture asserts the structured result (status, stage, reason) plus the
provenance fields (smoke_only, signature_found, transaction_validation) so that
both the outcome and *why* it occurred are captured.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.hdl_process import validate_wrapper_simulation  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def fixture_path(name: str) -> Path:
    return FIXTURES_DIR / name / "processorci_top.sv"


class RegressionFixtureTests(unittest.TestCase):
    """Validate the known-good and known-failing regression fixtures."""

    def _build_dir(self, name: str) -> Path:
        return FIXTURES_DIR / name / "build"

    def test_known_good_passes(self) -> None:
        """A correct wrapper produces the expected signature -> full pass.

        The known_good fixture writes 0x5 to addr 0x3C, which _parse_signature
        recognizes as EXPECTED_SIGNATURE == (0x3C, 0x5). Because the write is
        emitted as an ordered accepted transaction and the run ends with the
        explicit COMPLETE marker, full transaction validation passes, so the
        result is a full (not smoke-only) pass.
        """
        result = validate_wrapper_simulation(
            cpu_name="known_good",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("known_good"),
            build_dir=self._build_dir("known_good"),
        )
        self.assertEqual(result["status"], "pass", result["reason"])
        self.assertEqual(result["stage"], "runtime")
        self.assertIn("Full transaction validation passed", result["reason"])
        self.assertFalse(result["smoke_only"], "known_good must be full validation, not smoke-only")
        self.assertTrue(result["signature_found"])
        self.assertTrue(result["transaction_validation"]["fully_valid"])
        self.assertIsInstance(result.get("stdout_tail"), str)

    def test_known_failing_compile(self) -> None:
        """Invalid SystemVerilog fails Verilator compilation -> compile_error."""
        result = validate_wrapper_simulation(
            cpu_name="known_failing_compile",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("known_failing_compile"),
            build_dir=self._build_dir("known_failing_compile"),
        )
        self.assertEqual(result["status"], "compile_error", result["reason"])
        self.assertEqual(result["stage"], "compile")
        self.assertTrue(result["reason"], "expected a non-empty compile diagnostic")
        self.assertIsInstance(result.get("command"), list)

    def test_known_failing_signature_missing(self) -> None:
        """A valid wrapper that simulates but never signs -> signature_missing."""
        result = validate_wrapper_simulation(
            cpu_name="known_failing_signature",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("known_failing_signature"),
            build_dir=self._build_dir("known_failing_signature"),
        )
        self.assertEqual(result["status"], "signature_missing", result["reason"])
        self.assertEqual(result["stage"], "signature")
        self.assertIn("expected signature not found", result["reason"].lower())
        self.assertFalse(result["signature_found"])

    def test_signature_pass_but_behavior_fail(self) -> None:
        """Address matches target but data is wrong -> real validation fails.

        This processorci_top writes to the target address (0x3C) after reset,
        but with the WRONG data (0x9 instead of the expected 0x5). A naive
        signature-only certification that scans output for the address 0x3C
        would report this as passing. The real validation logic, _parse_signature,
        requires BOTH the address (0x3C) AND the data (0x5) to match
        EXPECTED_SIGNATURE, so signature_found is False and the result is
        signature_missing.

        This guards against regressions where a wrapper appears to pass a
        superficial signature-only check but fails the actual validation -- it
        exercises actual validation logic, not signature-only certification.
        """
        result = validate_wrapper_simulation(
            cpu_name="signature_pass_behavior_fail",
            files_list=[],
            include_flags=[],
            wrapper_path=fixture_path("signature_pass_behavior_fail"),
            build_dir=self._build_dir("signature_pass_behavior_fail"),
        )
        # The address 0x3C IS written (so a naive signature-only check would
        # pass), but the data is 0x9 not 0x5, so the real validation fails.
        self.assertEqual(result["status"], "signature_missing", result["reason"])
        self.assertEqual(result["stage"], "signature")
        self.assertFalse(result["signature_found"])
        self.assertIn("expected signature not found", result["reason"].lower())
        # Confirm the harness actually emitted the (wrong-data) write, proving
        # this is a behavior failure rather than a silent/non-running design.
        stdout = (result.get("stdout_tail") or "") + "\n" + (result.get("stdout") or "")
        self.assertIn("0000003C", stdout)
        self.assertIn("00000009", stdout)
        self.assertNotIn("00000005", stdout)


if __name__ == "__main__":
    unittest.main()
