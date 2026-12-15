"""Split-memory image, width, and generated select behavior."""

from __future__ import annotations

# test_separate_memory_images.py

import os

import tempfile

import unittest

from pathlib import Path

from unittest.mock import patch

from core.hdl_process import validate_wrapper_simulation

from core.transaction_oracle import ExpectedEvent, compare, parse_accepted_events

from core.wishbone_response_monitor import monitor

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'separate_memory' / 'processorci_top.sv'

class SeparateMemoryImagesTest(unittest.TestCase):
    def test_distinct_same_address_reads_and_signature(self):
        with tempfile.TemporaryDirectory(prefix='separate-memory-images-') as tmp:
            root = Path(tmp)
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            core_image.write_text('@08\nA1B2C3D4\n', encoding='utf-8')
            data_image.write_text('@08\n11223344\n', encoding='utf-8')
            with patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
                result = validate_wrapper_simulation(
                    cpu_name='separate_memory', files_list=[], include_flags=[],
                    wrapper_path=FIXTURE, build_dir=root / 'build',
                    second_memory=True, memory_file=core_image,
                    data_memory_file=data_image, simulation_cycles=30,
                )
            self.assertEqual(result['status'], 'pass', result)
            self.assertTrue(result['signature_found'])
            self.assertTrue(result['smoke_only'])
            self.assertEqual(result['directed_validation']['status'], 'unknown')
            stdout = result['stdout_tail']
            observed = monitor(stdout)
            self.assertEqual(observed.status, 'pass', observed.reason)
            self.assertEqual(
                {(event.port, event.cycle, event.we, event.addr, event.sel,
                  event.wdata, event.rdata) for event in observed.completions},
                {('core', 12, False, 0x20, 0xF, 0, 0xA1B2C3D4),
                 ('data_mem', 12, False, 0x20, 0xF, 0, 0x11223344),
                 ('core', 14, True, 0x3C, 0xF, 5, 0),
                 ('data_mem', 14, True, 0x3C, 0xF, 5, 0)},
            )
            self.assertEqual(len(observed.completions), 4)
            selected = [event.raw_line for event in parse_accepted_events(stdout)[0]
                        if event.port == 'data_mem']
            oracle = compare([
                ExpectedEvent('data_mem', False, 0x20, 0xF, 0, 0x11223344, 12),
                ExpectedEvent('data_mem', True, 0x3C, 0xF, 5, 0, 14),
            ], '\n'.join(selected))
            self.assertEqual(oracle.status, 'pass', oracle.reason)
            self.assertEqual(oracle.event_count, 2)

    def test_invalid_data_image_setup(self):
        with tempfile.TemporaryDirectory(prefix='separate-memory-setup-') as tmp:
            root = Path(tmp)
            missing = root / 'missing-data.hex'
            for second_memory, is_vhdl in ((False, False), (False, True)):
                with self.subTest(second_memory=second_memory, is_vhdl=is_vhdl):
                    with self.assertRaisesRegex(ValueError, 'data_memory_file requires'):
                        validate_wrapper_simulation(
                            'separate_memory', [], [], wrapper_path=FIXTURE,
                            build_dir=root / 'build', second_memory=second_memory,
                            is_vhdl=is_vhdl, data_memory_file=missing,
                        )
            result = validate_wrapper_simulation(
                'separate_memory', [], [], wrapper_path=FIXTURE,
                build_dir=root / 'build', second_memory=True,
                data_memory_file=missing,
            )
            self.assertEqual(result['status'], 'missing_memory_file')
            self.assertEqual(result['stage'], 'setup')
            self.assertIn(str(missing), result['reason'])

# test_split_64bit_data_memory.py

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

# test_sv_dual_controller_byte_select.py

import tempfile

import unittest

from pathlib import Path

from core.make_wrapper import generate_wrapper

class DualControllerByteSelectTest(unittest.TestCase):
    def test_dual_generated_sv_connects_controller_select(self):
        with tempfile.TemporaryDirectory() as temp:
            generate_wrapper("selected", "processor core ();", "Custom", True,
                             temp, is_vhdl=False)
            text = (Path(temp) / "selected.sv").read_text()
        self.assertEqual(text.count(".data_mem_sel_i     (data_mem_sel),"), 1)
        self.assertIn("output logic [3:0]  data_mem_sel", text)
        self.assertIn(".data_mem_we_i      (data_mem_we),\n    .data_mem_sel_i     (data_mem_sel),\n"
                      "    .data_mem_addr_i    (data_mem_addr),", text)

    def test_single_generated_sv_keeps_data_connection_disabled(self):
        with tempfile.TemporaryDirectory() as temp:
            generate_wrapper("selected", "processor core ();", "Custom", False,
                             temp, is_vhdl=False)
            text = (Path(temp) / "selected.sv").read_text()
        self.assertNotIn("`define ENABLE_SECOND_MEMORY", text)
        # The shared template retains the guarded connection text, but the
        # single-memory preprocessor profile does not enable that block.
        self.assertIn("`ifdef ENABLE_SECOND_MEMORY", text)
