"""Pinned source-only boundary for a real NEORV32 split-image attempt."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import unittest
from pathlib import Path

from core.make_wrapper import generate_instance_vhdl


ROOT = Path("/home/gabcro/Code/Processor_CI/RV-Bench")
CONFIG = Path(os.environ.get("NEORV32_KNOWN_BAD_CONFIG", ROOT / "tests/fixtures/neorv32-pre-selection-known-bad.json"))
SOURCE = ROOT / "cores/neorv32"
PACKAGE = SOURCE / "rtl/core/neorv32_package.vhd"
CPU = SOURCE / "rtl/core/neorv32_cpu.vhd"
EXPECTED_REVISION = "352535060d629fe2d268020e85b7959b83774581"
EXPECTED = {
    CONFIG: "ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87",
    PACKAGE: "16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c",
    CPU: "2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0",
}


class Neorv32SplitImageBoundaryTest(unittest.TestCase):
    def test_pinned_selection_and_distinct_image_plan(self):
        for path, digest in EXPECTED.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        revision = subprocess.check_output(
            ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(revision, EXPECTED_REVISION)
        config = json.loads(CONFIG.read_text())
        self.assertEqual(config["top_module"], "neorv32_cpu")
        self.assertEqual(config["work_library"], "neorv32")
        self.assertEqual(config["language_version"], "08")
        self.assertFalse(config["two_memory"])
        self.assertEqual(config["interface"],
                         {"bus_type": "Custom", "memory_interface": "Dual"})
        self.assertEqual(len(config["files"]), 20)
        self.assertEqual(config["files"][-1], "rtl/core/neorv32_cpu.vhd")
        for relative in config["files"]:
            actual = (SOURCE / relative).read_bytes()
            pinned = subprocess.check_output(
                ["git", "-C", str(SOURCE), "show", f"{EXPECTED_REVISION}:{relative}"])
            self.assertEqual(actual, pinned, relative)

        # The proposed VHDL memory.vhd format is one 32-bit word per line;
        # word 8 is byte address 0x20. These are inputs for a future job,
        # not a claim that the selected CPU can yet read either image.
        instruction = ("00000000\n" * 8 + "A1B2C3D4\n").encode("ascii")
        data = ("00000000\n" * 8 + "11223344\n").encode("ascii")
        self.assertNotEqual(instruction, data)
        self.assertEqual(instruction.splitlines()[8], b"A1B2C3D4")
        self.assertEqual(data.splitlines()[8], b"11223344")

    def test_current_selected_wrapper_route_lacks_required_actuals(self):
        config = json.loads(CONFIG.read_text())
        self.assertNotIn("generic_map", config)
        self.assertNotIn("connections", config)
        with self.assertRaisesRegex(
                ValueError, r"Missing required VHDL generic values for neorv32_cpu") as caught:
            generate_instance_vhdl(
                CPU.read_text(), {}, second_memory=True,
                source_library="neorv32", generic_overrides=config.get("generic_map", {}),
            )
        names = caught.exception.args[0].split(": ", 1)[1].split("; provide ", 1)[0]
        self.assertEqual(len(names.split(", ")), 47)
        self.assertTrue(names.startswith("HART_ID, VENDOR_ID, BOOT_ADDR,"))
        self.assertTrue(names.endswith("NUM_HW_TRIGGERS"))


if __name__ == "__main__":
    unittest.main()
