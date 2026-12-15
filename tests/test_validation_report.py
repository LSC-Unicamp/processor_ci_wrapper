"""Focused contract tests for the read-only legacy report projection."""

import unittest
from dataclasses import FrozenInstanceError

from core.hdl_process import _result
from core.directed_workload import result as directed_result
from core.validation_report import SCHEMA_VERSION, from_legacy_result


class ValidationReportTests(unittest.TestCase):
    def test_signature_pass_is_smoke_and_detached(self) -> None:
        source = _result(
            "synthetic", "wrapper.sv", "config.json", "pass", "runtime",
            "Signature found", "BUS:W,0x0,0x0,0x0,1", command=["sim", "+MEMORY_HEX=x"],
            smoke_only=True, signature_found=True,
            transaction_validation={"transactions": [{"cycle": 1}], "trace_consistent": True},
        )
        report = from_legacy_result(source)
        self.assertEqual(report.schema_version, SCHEMA_VERSION)
        self.assertEqual(report.status_level, "smoke")
        self.assertEqual(report.stage, "runtime")
        self.assertEqual(report.reason, "Signature found")
        self.assertEqual(report.command, ("sim", "+MEMORY_HEX=x"))
        self.assertEqual(report.transaction_validation["transactions"][0]["cycle"], 1)
        self.assertEqual(report.directed_status, "unknown")
        self.assertIsNone(report.seed)
        self.assertIsNone(report.tool_version)
        self.assertIsNone(report.per_test_results)
        source["transaction_validation"]["transactions"][0]["cycle"] = 2
        self.assertEqual(report.transaction_validation["transactions"][0]["cycle"], 1)
        with self.assertRaises(TypeError):
            report.transaction_validation["transactions"][0]["cycle"] = 3
        with self.assertRaises(FrozenInstanceError):
            report.status_level = "directed"

    def test_real_directed_pass_requires_all_proofs(self) -> None:
        directed = directed_result(
            "passed", "exact events", workload_id="synthetic-plan",
            expected_events=[{"addr": 4}], observed_events=[{"addr": 4}],
        )
        source = _result(
            "synthetic", "wrapper.sv", "config.json", "pass", "directed",
            "Named synthetic workload passed", command=["sim"],
            smoke_only=False, signature_found=True, directed_validation=directed,
        )
        report = from_legacy_result(source)
        self.assertEqual(report.status_level, "directed")
        self.assertEqual(report.directed_status, "passed")
        self.assertEqual(report.directed_validation["observed_events"][0]["addr"], 4)
        self.assertEqual(report.issues, ())

    def test_inconsistent_passes_fail_closed(self) -> None:
        base = _result("p", "w", "c", "pass", "runtime", "claimed pass",
                       smoke_only=True, signature_found=True)
        missing_signature = dict(base, signature_found=False)
        report = from_legacy_result(missing_signature)
        self.assertEqual(report.status_level, "unknown")
        self.assertTrue(report.issues)

        contradicted = dict(base, directed_validation=directed_result("passed", "ok"))
        report = from_legacy_result(contradicted)
        self.assertEqual(report.status_level, "unknown")
        self.assertEqual(report.directed_status, "passed")
        self.assertTrue(report.issues)

    def test_failures_and_unsupported_versions_do_not_promote(self) -> None:
        for status, stage in (("missing_wrapper", "setup"),
                              ("missing_memory_file", "setup"),
                              ("compile_error", "compile"),
                              ("build_error", "build"),
                              ("runtime_error", "runtime"),
                              ("timeout", "runtime"),
                              ("signature_missing", "signature"),
                              ("directed_failed", "directed")):
            with self.subTest(status=status):
                source = _result("p", "w", "c", status, stage, "failed",
                                 signature_found=False)
                report = from_legacy_result(source)
                self.assertEqual(report.status_level, "failed")
                self.assertEqual(report.issues, ())

        unknown = _result("p", "w", "c", "future_failure", "setup", "failed")
        report = from_legacy_result(unknown)
        self.assertEqual(report.status_level, "unknown")
        self.assertIn("unknown_status", [issue.code for issue in report.issues])

        # This exceptional CLI record is not emitted by hdl_process._result.
        cli_error = {"status": "error", "stage": "validate", "reason": "exception"}
        self.assertEqual(from_legacy_result(cli_error).status_level, "unknown")

        future = _result("p", "w", "c", "pass", "runtime", "claimed",
                         smoke_only=True, signature_found=True)
        future["schema_version"] = "validation-report/v2"
        report = from_legacy_result(future)
        self.assertEqual(report.status_level, "unknown")
        self.assertIn("unsupported_version", [issue.code for issue in report.issues])

    def test_legacy_omissions_are_explicit_unknowns(self) -> None:
        source = {"status": "pass", "stage": "runtime", "reason": "claimed"}
        report = from_legacy_result(source)
        self.assertEqual(report.status_level, "unknown")
        self.assertIsNone(report.signature_found)
        self.assertIsNone(report.smoke_only)
        self.assertIsNone(report.command)
        self.assertIsNone(report.transaction_validation)
        self.assertTrue(report.issues)


if __name__ == "__main__":
    unittest.main()
