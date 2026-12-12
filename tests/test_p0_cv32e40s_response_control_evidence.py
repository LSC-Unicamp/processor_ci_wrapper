"""Pure checks on the bounded A-plus-store-response control evidence."""

import gzip
import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p0_cv32e40s_response_control as control  # noqa: E402


def load(name):
    return json.loads(gzip.decompress((ROOT / "docs" / name).read_bytes()))


class ResponseControlEvidenceTest(unittest.TestCase):
    def test_one_line_e_is_exactly_b(self):
        _, a, b, c, e, image, top, cpp, _, files, includes, line, baseline, post, d = control.derive()
        self.assertEqual(line, 199)
        self.assertEqual(e, b)
        self.assertNotEqual(a, e)
        self.assertEqual(control.passive.sha(e), "a2f5c65d16837c352d3afa9313c2234713ba7605c0a3f4e172445450c16c1b82")
        self.assertEqual(control.passive.sha(image), post["image_sha256"])
        self.assertEqual(control.passive.sha(top.encode()), post["private_top_sha256"])
        self.assertEqual(control.passive.sha(cpp.encode()), post["private_cpp_sha256"])
        self.assertEqual(files, post["selected_files"])
        self.assertEqual(includes, post["includes"])
        self.assertEqual(d["D"]["retired"], post["variants"]["C"]["retired"])
        self.assertEqual(baseline["variants"]["A"]["retired"][-1]["order"], 28)

    def test_saved_run_matches_b_and_preserves_final_state_distinction(self):
        report = load("p0a-cv32e40s-response-control-checkpoint.json.gz")
        baseline = load("p0a-cv32e40s-passive-rvfi-checkpoint.json.gz")
        post = load("p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz")
        fence = load("p0a-cv32e40s-fence-control-checkpoint.json.gz")
        self.assertEqual(report["status"], "captured")
        self.assertEqual(report["script_sha256"], control.passive.sha(Path(control.__file__).read_bytes()))
        self.assertEqual(report["wrapper"]["E_sha256"], report["wrapper"]["B_sha256"])
        self.assertEqual(report["wrapper"]["changed_line_1based"], 199)
        self.assertEqual(report["E"]["status"], "signature_missing")
        self.assertEqual(len(report["E"]["commands"]), 2)
        self.assertTrue(all(command["returncode"] == 0 and command["timeout_seconds"] == 120
                            for command in report["E"]["commands"]))
        a = baseline["variants"]["A"]
        b = baseline["variants"]["B"]
        e = report["E"]
        c = post["variants"]["C"]
        d = fence["D"]
        self.assertEqual(e["retired"], b["retired"])
        self.assertEqual(e["retired"][:len(a["retired"])], a["retired"])
        self.assertEqual(e["retired_mem_writes"], b["retired_mem_writes"])
        self.assertEqual(e["prior_parser"], b["prior_parser"])
        self.assertEqual(e["terminal_bound_snapshot"], b["terminal_bound_snapshot"])
        self.assertEqual(e["terminal_bound_snapshot"]["tohost_word"], "00000000")
        self.assertIsNone(e["prior_parser"]["final_state"])
        self.assertEqual(d["retired"], c["retired"])
        self.assertEqual(d["terminal_bound_snapshot"]["tohost_word"], "00000001")
        self.assertEqual(d["prior_parser"]["final_state"], c["prior_parser"]["final_state"])
        self.assertEqual(report["comparison"]["E_vs_D"]["ordinal"], 2546)
        self.assertEqual(report["comparison"]["E_vs_C"]["ordinal"], 2546)
        self.assertEqual(report["p0_a"], "open")
        self.assertEqual(report["p1_c"], "open")


if __name__ == "__main__":
    unittest.main()
