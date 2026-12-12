"""Explicit VHDL dual-role image selection, with one bounded GHDL fixture."""

from __future__ import annotations

import hashlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main
from core.hdl_process import _render_vhdl_verification_top, validate_wrapper_simulation


ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "tests/fixtures/vhdl_split_image/processorci_top.vhd"


class VhdlSplitImageSelectionTest(unittest.TestCase):
    def test_omitted_image_keeps_both_rendered_harnesses_byte_identical(self):
        self.assertEqual(
            hashlib.sha256(_render_vhdl_verification_top(False).encode()).hexdigest(),
            "d5373e72c77b6fce8dc98dffeb626977b0ec5940db92bc333bd0fb7ee8ff5bb0",
        )
        self.assertEqual(
            hashlib.sha256(_render_vhdl_verification_top(True).encode()).hexdigest(),
            "29d80ca68f4ea24ee2e16a02c36cdb39cb0d57a2022f3ac8c933c3f6b0f2cafc",
        )

    def test_explicit_image_rejects_unsupported_modes_before_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "data.hex"
            image.write_text("00000000\n" * 8 + "11223344\n", encoding="ascii")
            base = dict(wrapper_path=WRAPPER, build_dir=root / "build",
                        memory_file=image, data_memory_file=image)
            with self.assertRaisesRegex(ValueError, "second_memory=True"):
                validate_wrapper_simulation("split", [], [], is_vhdl=True,
                                            second_memory=False, **base)
            with self.assertRaisesRegex(ValueError, "data_memory_width=32"):
                validate_wrapper_simulation("split", [], [], is_vhdl=True,
                                            second_memory=True,
                                            data_memory_width=64, **base)
            self.assertFalse((root / "build").exists())

    def test_explicit_image_changes_only_second_memory_generic(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            instruction = root / "instruction.hex"
            data = root / "data.hex"
            instruction.write_text("00000000\n" * 8 + "A1B2C3D4\n", encoding="ascii")
            data.write_text("00000000\n" * 8 + "11223344\n", encoding="ascii")
            with patch("core.hdl_process._run_capture", return_value=
                       subprocess.CompletedProcess([], 0, "Expected output reached", "")):
                result = validate_wrapper_simulation(
                    "split", [], [], is_vhdl=True, second_memory=True,
                    wrapper_path=WRAPPER, build_dir=root / "build",
                    memory_file=instruction, data_memory_file=data,
                )
            self.assertEqual(result["status"], "pass")
            rendered = (root / "build/verification_top.vhd").read_text()
            self.assertEqual(rendered.count(f'MEMORY_FILE => "{instruction.resolve()}"'), 1)
            self.assertEqual(rendered.count(f'MEMORY_FILE => "{data.resolve()}"'), 1)
            self.assertLess(rendered.index(str(instruction)), rendered.index(str(data)))

    def test_public_validate_route_forwards_explicit_vhdl_split_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            instruction = root / "instruction.hex"
            data = root / "data.hex"
            instruction.write_text("00000000\n", encoding="ascii")
            data.write_text("00000000\n", encoding="ascii")
            stdout = io.StringIO()
            with patch.object(sys, "argv", [
                    "main.py", "--validate", "-p", "synthetic",
                    "--wrapper-path", str(WRAPPER), "--second-memory",
                    "--memory-file", str(instruction),
                    "--data-memory-file", str(data)]), \
                    patch.object(main, "validate_wrapper_simulation", return_value={
                        "status": "pass", "stage": "signature", "reason": "mocked",
                        "smoke_only": True, "signature_found": True,
                    }) as validator, redirect_stdout(stdout):
                with self.assertRaises(SystemExit) as outcome:
                    main.main()
            self.assertEqual(outcome.exception.code, 0)
            self.assertTrue(validator.call_args.kwargs["is_vhdl"])
            self.assertTrue(validator.call_args.kwargs["second_memory"])
            self.assertEqual(validator.call_args.kwargs["data_memory_file"], str(data))

    @unittest.skipUnless(shutil.which("ghdl"), "GHDL is unavailable")
    def test_same_address_reads_distinct_images(self):
        with tempfile.TemporaryDirectory(prefix="vhdl-split-image-") as directory:
            root = Path(directory)
            instruction = root / "instruction.hex"
            data = root / "data.hex"
            instruction.write_text("00000000\n" * 8 + "A1B2C3D4\n", encoding="ascii")
            data.write_text("00000000\n" * 8 + "11223344\n", encoding="ascii")
            result = validate_wrapper_simulation(
                "split", [], [], is_vhdl=True, second_memory=True,
                wrapper_path=WRAPPER, build_dir=root / "build",
                memory_file=instruction, data_memory_file=data,
                simulation_cycles=12, timeout=60,
            )
            self.assertEqual((result["status"], result["stage"]),
                             ("pass", "signature"), result)
            self.assertTrue(result["smoke_only"])
            self.assertEqual(result["stdout_tail"].count(
                "SPLIT_IMAGE_READ core=A1B2C3D4 data=11223344"), 1)
            self.assertIn("Expected output reached", result["stdout_tail"])
            scratch_bytes = sum(path.stat().st_size for path in (root / "build").rglob("*")
                                if path.is_file())
            print(f"VHDL_SPLIT_IMAGE_SCRATCH_BYTES={scratch_bytes}")
            print(f"VHDL_SPLIT_IMAGE_RUN_ARGV={result['command']!r}")


if __name__ == "__main__":
    unittest.main()
