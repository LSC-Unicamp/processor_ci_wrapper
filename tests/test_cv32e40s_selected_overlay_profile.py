"""Pure public-route controls for the pinned CV32E40S C overlay."""

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from core import cv32e40s_overlay_profile as profile  # noqa: E402


BENCH = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
CONFIG = BENCH / "config/cores/cv32e40s.json"
CORE = BENCH / "cores/cv32e40s"
OVERLAY = BENCH / "overlay/cv32e40s/wrappers/cv32e40s.sv"


class SelectedOverlayProfileTest(unittest.TestCase):
    def test_pinned_inputs_and_explicit_selection(self):
        profile.check_cv32e40s_overlay_profile(CONFIG, CORE, OVERLAY)
        self.assertEqual(main._checked_sv_overlay(str(OVERLAY), "cv32e40s", "cv32e40s_core"),
                         OVERLAY.resolve())
        self.assertIsNone(main._checked_sv_overlay(None, "cv32e40s", "cv32e40s_core"))
        self.assertEqual(hashlib.sha256(OVERLAY.read_bytes()).hexdigest(), profile.OVERLAY_SHA256)

    def test_public_route_promotes_only_explicit_selected_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "output" / "cv32e40s.sv"
            dest.parent.mkdir()
            dest.write_bytes(b"known-good")
            def render(**kwargs):
                self.assertEqual(kwargs["sv_overlay"], str(OVERLAY))
                (Path(kwargs["output"]) / "cv32e40s.sv").write_bytes(OVERLAY.read_bytes())
            with mock.patch.object(main, "_build_wrapper", side_effect=render):
                main.build_wrapper(str(CONFIG.parent), "cv32e40s", 0, "unused",
                                   str(CORE), str(dest.parent), False, False,
                                   sv_overlay=str(OVERLAY))
            self.assertEqual(dest.read_bytes(), OVERLAY.read_bytes())

    def test_omitted_selection_keeps_legacy_route(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "output" / "cv32e40s.sv"
            dest.parent.mkdir()
            def render(**kwargs):
                self.assertIsNone(kwargs["sv_overlay"])
                (Path(kwargs["output"]) / "cv32e40s.sv").write_bytes(b"legacy-rendered")
            with mock.patch.object(main, "check_cv32e40s_overlay_profile") as selected_check, \
                 mock.patch.object(main, "_build_wrapper", side_effect=render):
                main.build_wrapper(str(CONFIG.parent), "cv32e40s", 0, "unused",
                                   str(CORE), str(dest.parent), False, False)
            selected_check.assert_not_called()
            self.assertEqual(dest.read_bytes(), b"legacy-rendered")

    def test_drift_rejects_before_staging_and_preserves_known_good(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dest = root / "output" / "cv32e40s.sv"
            dest.parent.mkdir()
            dest.write_bytes(b"known-good")
            changed_overlay = root / "cv32e40s.sv"
            changed_overlay.write_bytes(OVERLAY.read_bytes() + b"\n")
            with mock.patch.object(main, "_build_wrapper") as render:
                with self.assertRaisesRegex(ValueError, "overlay SHA-256 mismatch"):
                    main.build_wrapper(str(CONFIG.parent), "cv32e40s", 0, "unused",
                                       str(CORE), str(dest.parent), False, False,
                                       sv_overlay=str(changed_overlay))
                render.assert_not_called()
            self.assertEqual(dest.read_bytes(), b"known-good")

    def test_config_and_selected_source_byte_drift_reject(self):
        with tempfile.TemporaryDirectory() as temp:
            changed_config = Path(temp) / "cv32e40s.json"
            changed_config.write_bytes(CONFIG.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "config SHA-256 drift"):
                profile.check_cv32e40s_overlay_profile(changed_config, CORE, OVERLAY)
            original_regular_bytes = profile._regular_bytes
            def changed_source(path):
                data = original_regular_bytes(path)
                return data + b"\n" if path.name == "cv32e40s_core.sv" else data
            with mock.patch.object(profile, "_regular_bytes", side_effect=changed_source):
                with self.assertRaisesRegex(ValueError, "selected RTL source SHA-256 drift"):
                    profile.check_cv32e40s_overlay_profile(CONFIG, CORE, OVERLAY)


if __name__ == "__main__":
    unittest.main()
