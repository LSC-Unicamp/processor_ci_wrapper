"""Pinned capture of the legacy wrapper validation API command shape."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.legacy_wrapper_capture import capture_api_argv, compare_capture, compare_input_fields

BASELINE = json.loads((Path(__file__).resolve().parents[1] / "docs/legacy-wrapper-effective-input-baseline.json").read_text())
CASES = ["ibex", "neorv32", "F03x", "T02x"]


def _normalize(cmds, build_dir):
    out = []
    for cmd in cmds:
        row = []
        for token in cmd:
            text = str(token)
            text = text.replace(str(build_dir), "{BUILD_DIR}")
            row.append(text)
        out.append(row)
    return out


class TestCaptureApiArgv(TestCase):
    def test_five_case_regeneration_and_command_drift(self):
        baseline_path = Path(__file__).resolve().parents[1] / 'docs/legacy-wrapper-effective-input-baseline.json'
        rv_root = Path(BASELINE['configs']['ibex']['config_path']).parents[2]
        original = baseline_path.read_bytes()
        self.assertEqual(compare_capture(baseline_path, rv_root), [])
        self.assertEqual(baseline_path.read_bytes(), original)
        changed = json.loads(original)
        changed['configs']['ibex']['commands_normalized'][0][5] = '--assert'
        with TemporaryDirectory() as temp_dir:
            changed_path = Path(temp_dir) / 'baseline.json'
            changed_path.write_text(json.dumps(changed))
            self.assertIn('ibex: commands_normalized differs',
                          compare_capture(changed_path, rv_root))

    def test_legacy_fields_preserve_selection_and_nulls(self):
        for case, block in BASELINE['configs'].items():
            raw = json.loads(Path(block['config_path']).read_text())
            with self.subTest(case=case):
                self.assertEqual(compare_input_fields(case, block, raw), [])
            if case == 'ibex':
                changed = dict(raw, source_files=None)
                self.assertTrue(any('source_files.state' in difference for difference
                                    in compare_input_fields(case, block, changed)))
            if case == 'T02x':
                changed = dict(raw, connections=dict(raw['connections'], core_we='we_o'))
                self.assertTrue(any('connections:' in difference for difference
                                    in compare_input_fields(case, block, changed)))

    def test_capture_api_argv_matches_baseline(self):
        for case in CASES:
            with self.subTest(case=case):
                block = BASELINE["configs"][case]
                source_root = Path(block["source_root"])
                wrapper_path = Path(block["wrapper_artifact"])
                ordered_rtl = block["ordered_wrapper_rtl_before_discovery"]
                include_dirs = block.get("include_dirs") or []
                flags = block["wrapper_simulation_flags"]
                is_vhdl = wrapper_path.suffix == ".vhd"
                with TemporaryDirectory() as td:
                    build_dir = Path(td)
                    commands = capture_api_argv(
                        case,
                        source_root,
                        wrapper_path,
                        ordered_rtl,
                        include_dirs,
                        flags,
                        build_dir,
                        is_vhdl=is_vhdl,
                    )
                actual = _normalize(commands, build_dir)
                expected = block["commands_normalized"]
                self.assertEqual(
                    actual,
                    expected,
                    msg=f"{case}: captured argv does not match pinned baseline",
                )
                expected_count = 2 if case == "ibex" else 3
                self.assertEqual(
                    len(commands),
                    expected_count,
                    msg=f"{case}: expected {expected_count} captures, got {len(commands)}",
                )


if __name__ == "__main__":
    import unittest

    unittest.main()
