"""Frozen per-case VHDL ACK plan against a real synthetic RTL address mutant."""

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import hdl_process
from core.per_test_validation import TestCase, run_per_test_validation
from core.vhdl_response_oracle import VhdlAckEvent


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/vhdl_response_parity/processorci_top.vhd"
IMAGE = ROOT / "internal/memory.hex"
FIXTURE_SHA256 = "167a167327618feb215a604933595739a0da1dd1278d4179d8949986897b91ab"
IMAGE_SHA256 = "5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec"
PLAN = (
    VhdlAckEvent(True, 0x20, 0xA1B2C3D4, 0, 0),
    VhdlAckEvent(False, 0x20, 0, 0xA1B2C3D4, 0),
    VhdlAckEvent(True, 0x3C, 5, 0, 0),
    VhdlAckEvent(True, 0xFC, 0xC0DEF00D, 0, 0),
)
FINAL = (0xFC, 0xC0DEF00D)


@unittest.skipUnless(shutil.which("ghdl"), "GHDL unavailable")
class PerTestVhdlRtlMutantTest(unittest.TestCase):
    def test_frozen_plan_detects_real_load_address_mutant(self):
        self.assertEqual(hashlib.sha256(FIXTURE.read_bytes()).hexdigest(), FIXTURE_SHA256)
        self.assertEqual(hashlib.sha256(IMAGE.read_bytes()).hexdigest(), IMAGE_SHA256)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original_capture = hdl_process._run_capture
            calls = []

            def capture(cmd, cwd, env=None, timeout=None):
                calls.append((tuple(cmd), Path(cwd), timeout))
                return original_capture(cmd, cwd, env=env, timeout=timeout)

            results = {}
            with mock.patch("core.hdl_process._run_capture", side_effect=capture):
                for test_id, bad, timeout, cycles in (
                    ("positive", False, 90, 20),
                    ("rtl_mutant", True, 120, 24),
                ):
                    image = root / f"{test_id}.hex"
                    image.write_bytes(IMAGE.read_bytes())
                    case = TestCase(test_id, image, cycles, timeout,
                                    vhdl_expected_ack_events=PLAN, vhdl_final_write=FINAL)
                    build_root = root / f"{test_id}-builds"
                    result = run_per_test_validation(
                        (case,), cpu_name="synthetic", files_list=[], include_flags=[],
                        wrapper_path=FIXTURE, build_dir=build_root, is_vhdl=True,
                        vhdl_standard="08", vhdl_generics={"BAD_LOAD_ADDRESS": bad},
                    )
                    self.assertEqual(set(result), {test_id})
                    results[test_id] = result[test_id]
                    build = build_root / test_id
                    self.assertTrue((build / "verification_tb.vhd").is_file())
                    self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), IMAGE_SHA256)
                    top = (build / "verification_top.vhd").read_text()
                    self.assertIn(f"BAD_LOAD_ADDRESS => {str(bad).lower()}", top)
                    self.assertIn(str(build / "instruction.hex"), top)
                    self.assertEqual((build / "instruction.hex").read_bytes(), image.read_bytes())
                    self.assertIn(f"if cycle_count > {cycles} then", (build / "verification_tb.vhd").read_text())
                    self.assertEqual(result[test_id]["vcd_path"], str(build / "build/top.vcd"))
                    self.assertEqual(result[test_id]["command"][1], "-r")

            self.assertEqual(len(calls), 6, calls)
            for index, (test_id, timeout) in enumerate((("positive", 90), ("rtl_mutant", 120))):
                group = calls[index * 3:(index + 1) * 3]
                build = root / f"{test_id}-builds" / test_id
                common = ("--std=08", "--work=work", f"--workdir={build}", f"-P{build}")
                self.assertEqual([cmd for cmd, _, _ in group], [
                    ("ghdl", "-i", *common, str(FIXTURE), str(ROOT / "internal/memory.vhd"),
                     str(build / "verification_top.vhd"), str(build / "verification_tb.vhd")),
                    ("ghdl", "-m", *common, "verification_tb"),
                    ("ghdl", "-r", *common, "verification_tb",
                     f"--vcd={build / 'build/top.vcd'}"),
                ])
                self.assertTrue(all(cwd == build and limit == timeout for _, cwd, limit in group))
                self.assertEqual(results[test_id]["command"], list(group[-1][0]))
                self.assertEqual(results[test_id]["directed_validation"]["report_path"],
                                 str(build / "vhdl_directed_ack_report.txt"))

            positive = results["positive"]
            mutant = results["rtl_mutant"]
            self.assertEqual((positive["status"], positive["stage"], positive["smoke_only"]),
                             ("pass", "directed", False), positive)
            self.assertEqual((mutant["status"], mutant["stage"], mutant["smoke_only"]),
                             ("directed_failed", "directed", True), mutant)
            for result, expected_status, mismatch, address, read_data in (
                (positive, "passed", None, 0x20, 0xA1B2C3D4),
                (mutant, "failed", 1, 0x24, 0),
            ):
                directed = result["directed_validation"]
                self.assertEqual(directed["status"], expected_status, result)
                self.assertEqual(directed["first_mismatch"], mismatch)
                self.assertEqual((directed["observed_count"], directed["expected_count"]), (4, 4))
                self.assertEqual((directed["signature_count"], directed["completion_count"]), (1, 1))
                self.assertTrue(result["signature_found"])
                self.assertEqual(directed["expected_events"], [
                    {"we": event.we, "addr": event.addr, "wdata": event.wdata, "rdata": event.rdata}
                    for event in PLAN
                ])
                observed = directed["observed_events"]
                self.assertEqual([event["addr"] for event in observed], [0x20, address, 0x3C, 0xFC])
                self.assertEqual(observed[1]["rdata"], read_data)
                self.assertEqual((observed[2]["wdata"], observed[3]["wdata"]), (5, 0xC0DEF00D))
                self.assertEqual((observed[3]["addr"], observed[3]["wdata"]), FINAL)
            self.assertEqual(mutant["directed_validation"]["comparison_status"], "fail")
            self.assertIn("index 1", mutant["directed_validation"]["reason"])


if __name__ == "__main__":
    unittest.main()
