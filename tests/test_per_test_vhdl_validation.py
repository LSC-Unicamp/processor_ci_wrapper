"""Per-case trusted ACK expectations through the bounded synthetic VHDL job."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.per_test_validation import TestCase, run_per_test_validation
from core.vhdl_response_oracle import VhdlAckEvent


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/vhdl_response_parity/processorci_top.vhd"
MEMORY = ROOT / "internal/memory.hex"
PLAN = (
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
)
FINAL = (0xFC, 0xC0DEF00D)


def run_cases(cases, build_dir, **kwargs):
    return run_per_test_validation(
        cases, cpu_name="synthetic", files_list=[], include_flags=[],
        wrapper_path=FIXTURE, build_dir=build_dir, is_vhdl=True,
        **kwargs,
    )


class PerTestVhdlValidationTests(unittest.TestCase):
    def test_batch_preflight_rejects_invalid_later_case_without_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "image.hex"
            image.write_bytes(MEMORY.read_bytes())
            first = TestCase("first", image, 20, 120, vhdl_expected_ack_events=PLAN,
                             vhdl_final_write=FINAL)
            bad_cases = (
                (TestCase("second", image, 20, 120, vhdl_expected_ack_events=PLAN), {}),
                (TestCase("second", image, 20, 120, vhdl_final_write=FINAL), {}),
                (TestCase("second", image, 20, 120, vhdl_expected_ack_events=(),
                          vhdl_final_write=FINAL), {}),
                (TestCase("second", image, 20, 120, vhdl_expected_ack_events=list(PLAN),
                          vhdl_final_write=FINAL), {}),
                (TestCase("second", image, 20, 120,
                          vhdl_expected_ack_events=(VhdlAckEvent(True, 0x20, 1 << 32, 0, 0),)
                          + PLAN[2:], vhdl_final_write=FINAL), {}),
                (TestCase("second", image, 20, 120, vhdl_expected_ack_events=PLAN,
                          vhdl_final_write=(0xFC, 1)), {}),
                (TestCase("second", image, 20, 120, vhdl_expected_ack_events=PLAN,
                          vhdl_final_write=(0x3C, 5)), {}),
                (TestCase("second", image, 20, 120, vhdl_expected_ack_events=PLAN,
                          vhdl_final_write=FINAL), {"vhdl_standard": "93c"}),
                (TestCase("second", image, 20, 120, vhdl_expected_ack_events=PLAN,
                          vhdl_final_write=FINAL), {"is_vhdl": False}),
            )
            with mock.patch("core.per_test_validation.validate_wrapper_simulation") as validator:
                for index, (later, overrides) in enumerate(bad_cases):
                    with self.subTest(index=index):
                        build = root / f"build-{index}"
                        options = {"is_vhdl": True, **overrides}
                        with self.assertRaises(ValueError):
                            run_per_test_validation(
                                (first, later), cpu_name="synthetic", files_list=[],
                                include_flags=[], wrapper_path=FIXTURE,
                                build_dir=build, **options,
                            )
                        self.assertFalse(build.exists())
                validator.assert_not_called()

    def test_per_case_forwarding_and_result_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "image.hex"
            image.write_bytes(MEMORY.read_bytes())
            results = ({"status": "pass"}, {"status": "directed_failed"})
            cases = (TestCase("one", image, 20, 120, vhdl_expected_ack_events=PLAN,
                              vhdl_final_write=FINAL),
                     TestCase("two", image, 20, 120))
            with mock.patch("core.per_test_validation.validate_wrapper_simulation",
                            side_effect=results) as validator:
                observed = run_cases(cases, root / "builds", vhdl_standard="08",
                                     vhdl_work_library="worklib",
                                     vhdl_generics={"BAD_LOAD_ADDRESS": False})
            self.assertIs(observed["one"], results[0])
            self.assertIs(observed["two"], results[1])
            first, second = (call.kwargs for call in validator.call_args_list)
            self.assertIs(first["vhdl_expected_ack_events"], PLAN)
            self.assertEqual(first["vhdl_final_write"], FINAL)
            self.assertIsNone(second["vhdl_expected_ack_events"])
            self.assertIsNone(second["vhdl_final_write"])
            self.assertEqual([first["build_dir"], second["build_dir"]],
                             [root / "builds/one", root / "builds/two"])
            self.assertEqual(first["vhdl_standard"], "08")
            self.assertEqual(first["vhdl_work_library"], "worklib")
            self.assertEqual(first["vhdl_generics"], {"BAD_LOAD_ADDRESS": False})

    @unittest.skipUnless(shutil.which("ghdl"), "GHDL unavailable")
    def test_real_synthetic_per_case_expectations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            images = [root / "good.hex", root / "bad.hex"]
            for image in images:
                image.write_bytes(MEMORY.read_bytes())
            wrong_plan = (PLAN[0], VhdlAckEvent(False, 0x24, 0, 0, 0), *PLAN[2:])
            cases = (
                TestCase("good", images[0], 20, 120,
                         vhdl_expected_ack_events=PLAN, vhdl_final_write=FINAL),
                TestCase("bad", images[1], 20, 120,
                         vhdl_expected_ack_events=wrong_plan, vhdl_final_write=FINAL),
            )
            result = run_cases(cases, root / "builds", vhdl_standard="08")
            self.assertEqual(set(result), {"good", "bad"})
            self.assertEqual(result["good"]["status"], "pass", result["good"])
            self.assertEqual(result["bad"]["status"], "directed_failed", result["bad"])
            for test_id, status in (("good", "passed"), ("bad", "failed")):
                with self.subTest(test_id=test_id):
                    directed = result[test_id]["directed_validation"]
                    self.assertEqual(directed["status"], status)
                    self.assertEqual((directed["signature_count"],
                                      directed["completion_count"]), (1, 1))
                    self.assertEqual((directed["observed_count"],
                                      directed["expected_count"]), (4, 4))
                    self.assertEqual(directed["first_mismatch"],
                                     None if test_id == "good" else 1)
                    self.assertEqual(directed["observed_events"][1]["addr"], 0x20)
                    self.assertTrue((root / "builds" / test_id / "verification_tb.vhd").is_file())
            self.assertFalse(result["good"]["smoke_only"])
            self.assertTrue(result["bad"]["smoke_only"])


if __name__ == "__main__":
    unittest.main()
