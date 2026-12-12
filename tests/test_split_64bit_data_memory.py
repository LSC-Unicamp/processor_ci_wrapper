"""Bounded P4-B split backing-store check with a 64-bit data bus."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.hdl_process import validate_wrapper_simulation
from core.wishbone_response_monitor import monitor


ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "tests/fixtures/separate_memory_64bit/processorci_top.sv"
PINS = {
    WRAPPER: "44207bbfa1038bbf92c7bdc0ea350c9e879258d42778081366f288aa140aa285",
    ROOT / "internal/memory.sv": "eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a",
    ROOT / "internal/verification_top.sv": "3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb",
}


class Split64BitDataMemoryTest(unittest.TestCase):
    def test_distinct_core_and_full_width_data_readbacks(self) -> None:
        for path, expected in PINS.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)
        with tempfile.TemporaryDirectory(prefix="split-64bit-data-") as directory:
            root = Path(directory)
            core_image = root / "core.hex"
            data_image = root / "data.hex"
            core_image.write_text("@08\nA1B2C3D4\n00000000\n", encoding="ascii")
            data_image.write_text("@08\n11223344\n55667788\n", encoding="ascii")
            with patch.dict(os.environ, {"TRACE_WB_EDGES": "1"}):
                result = validate_wrapper_simulation(
                    "split_64bit_data", [], [], wrapper_path=WRAPPER,
                    build_dir=root / "build", second_memory=True,
                    data_memory_width=64, memory_file=core_image,
                    data_memory_file=data_image, simulation_cycles=30,
                )
            self.assertEqual(result["status"], "pass", result)
            self.assertTrue(result["signature_found"])
            self.assertTrue(result["smoke_only"])
            self.assertEqual(result["directed_validation"]["status"], "unknown")
            self.assertEqual(result["stage"], "runtime")

            observed = monitor(result["stdout_tail"])
            self.assertEqual(observed.status, "pass", observed.reason)
            self.assertEqual(
                {(event.port, event.cycle, event.we, event.addr, event.rdata)
                 for event in observed.completions},
                {("core", 12, False, 0x20, 0xA1B2C3D4),
                 ("data_mem", 12, False, 0x20, 0x11223344),
                 ("core", 14, True, 0x3C, 0),
                 ("data_mem", 14, True, 0x3C, 0)},
            )
            # The 32-bit trace tap sees only the low half of data_mem. The
            # synthetic wrapper emits the signature only after comparing the
            # full 64-bit readback, including the distinct high word.
            self.assertEqual(len(observed.completions), 4)
        for path, expected in PINS.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)


if __name__ == "__main__":
    unittest.main()
