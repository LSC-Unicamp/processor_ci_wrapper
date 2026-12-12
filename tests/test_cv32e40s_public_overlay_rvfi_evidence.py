"""Pure review of the one public-selected CV32E40S ACT run."""

import gzip
import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def load(name):
    return json.loads(gzip.decompress((DOCS / name).read_bytes()))


class PublicOverlayEvidenceTest(unittest.TestCase):
    def test_selected_c_has_completed_architectural_reference_state(self):
        report = load("p0a-cv32e40s-public-overlay-rvfi-checkpoint.json.gz")
        post = load("p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz")
        fence = load("p0a-cv32e40s-fence-control-checkpoint.json.gz")
        selected = report["public_C"]
        reference = post["variants"]["C"]
        self.assertEqual(report["status"], "captured")
        self.assertEqual(report["p0_a"], "open")
        self.assertEqual(report["p1_c"], "open")
        self.assertEqual(report["selected_wrapper_sha256"], report["expected_wrapper_sha256"])
        self.assertEqual(report["public_generation"]["returncode"], 0)
        self.assertEqual(report["public_generation"]["timeout_seconds"], 120)
        self.assertEqual(selected["status"], "pass")
        self.assertEqual(len(selected["commands"]), 2)
        self.assertTrue(all(command["returncode"] == 0 and command["timeout_seconds"] == 120
                            for command in selected["commands"]))
        self.assertEqual(len(selected["retired"]), 2982)
        self.assertEqual(selected["retired"], reference["retired"])
        self.assertEqual(selected["retired"], fence["D"]["retired"])
        self.assertEqual(selected["retired_mem_writes"], reference["retired_mem_writes"])
        self.assertEqual(selected["prior_parser"], reference["prior_parser"])
        self.assertEqual(selected["terminal_bound_snapshot"], reference["terminal_bound_snapshot"])
        self.assertEqual(selected["terminal_bound_snapshot"]["tohost_word"], "00000001")
        self.assertEqual(selected["prior_parser"]["final_state"]["tohost_value"], "0x00000001")
        # The run-time flag used int GPR keys versus saved JSON string keys.
        # Normalized saved artifacts themselves match exactly.
        self.assertFalse(report["comparison"]["terminal_snapshot_equals_C"])
        self.assertEqual(report["comparison"]["public_C_vs_saved_C"]["kind"],
                         "no_mismatch_in_captured_reference_prefix")
        self.assertTrue(report["comparison"]["accepted_bus_equals_C"])
        self.assertEqual(report["script_sha256"], hashlib.sha256(
            (ROOT / "scripts/p0_cv32e40s_public_overlay_rvfi.py").read_bytes()).hexdigest())
        self.assertEqual(report["generator_script_sha256"], hashlib.sha256(
            (ROOT / "scripts/p0_cv32e40s_public_overlay_generate.py").read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
