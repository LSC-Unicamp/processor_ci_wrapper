"""Source-pinned check for generated dual-memory Controller byte enables."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from core.make_wrapper import generate_wrapper


ROOT = Path(__file__).resolve().parents[1]
CONTROLLER = Path("/home/gabcro/Code/Processor_CI/RV-Bench/tools/controller/rtl/controller.sv")
CONTROLLER_SHA256 = "d16587cb7d8d680fb743cf4ae2f96459a364ac18e4b8b0dac831286291f70469"


class DualControllerByteSelectTest(unittest.TestCase):
    def test_pinned_controller_consumes_selected_byte_enables(self):
        text = CONTROLLER.read_text()
        self.assertEqual(hashlib.sha256(CONTROLLER.read_bytes()).hexdigest(), CONTROLLER_SHA256)
        self.assertIn("parameter DATA_MEM_WIDTH     = 32,", text)
        self.assertIn("input  logic [DATA_MEM_WIDTH/8-1:0] data_mem_sel_i", text)
        self.assertIn("? data_mem_sel_i :", text)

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


if __name__ == "__main__":
    unittest.main()
