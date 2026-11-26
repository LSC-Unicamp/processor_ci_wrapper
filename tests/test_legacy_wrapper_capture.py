"""Pinned capture of the legacy wrapper validation API command shape."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.legacy_wrapper_capture import capture_api_argv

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
