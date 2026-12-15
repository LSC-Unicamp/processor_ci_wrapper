"""Ordered SV dependencies for the opt-in checked instance bridge."""

import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from unittest import mock
import unittest

from core.checked_sv_instance import render_checked_sv_instance
from core.interface_plan import ConnectionPlan, DirectBinding, InterfaceSpec, PortSpec
from core.verilator_port_evidence import PortEvidence


TOP_SV = """module top (
    input logic clk_i,
    input logic rst_ni,
    output logic cyc_o,
    output logic stb_o,
    output logic we_o,
    output logic [3:0] sel_o,
    output logic [31:0] addr_o,
    output logic [31:0] wdata_o,
    input logic ack_i,
    input logic [31:0] rdata_i
);
    helper u_helper (.clk_i(clk_i), .cyc_o(cyc_o));
    assign stb_o = cyc_o;
    assign we_o = 1'b0;
    assign sel_o = '0;
    assign addr_o = '0;
    assign wdata_o = '0;
endmodule
"""
HELPER_SV = """module helper (
    input logic clk_i,
    output logic cyc_o
);
    assign cyc_o = clk_i;
endmodule
"""

PAIRS = (
    ("sys_clk", "clk_i", "input", 1, "clock"),
    ("rst_n", "rst_ni", "input", 1, "reset"),
    ("core_cyc", "cyc_o", "output", 1, "unified"),
    ("core_stb", "stb_o", "output", 1, "unified"),
    ("core_we", "we_o", "output", 1, "unified"),
    ("core_sel", "sel_o", "output", 4, "unified"),
    ("core_addr", "addr_o", "output", 32, "unified"),
    ("core_data_out", "wdata_o", "output", 32, "unified"),
    ("core_ack", "ack_i", "input", 1, "unified"),
    ("core_data_in", "rdata_i", "input", 32, "unified"),
)


class CheckedSVSupportSourcesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.top = root / "top.sv"
        self.helper = root / "helper.sv"
        self.top.write_text(TOP_SV, encoding="utf-8")
        self.helper.write_text(HELPER_SV, encoding="utf-8")
        self.roles = {core: role for _, core, _, _, role in PAIRS}
        self.wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", tuple(
            PortSpec(wrapper, direction, width, role)
            for wrapper, _, direction, width, role in PAIRS
        ))
        self.plan = ConnectionPlan("connection-plan/v1", tuple(
            DirectBinding(wrapper, core) for wrapper, core, _, _, _ in PAIRS
        ))
        self.root = root

    def render(self, support_sources=(), expected_support_sha256=None):
        return render_checked_sv_instance(
            self.top, "top", roles=self.roles,
            wrapper_spec=self.wrapper, plan=self.plan,
            expected_source_sha256=hashlib.sha256(self.top.read_bytes()).hexdigest(),
            support_sources=support_sources,
            expected_support_sha256=expected_support_sha256,
        )

    def lint_wrapper(self, instance):
        wrapper = self.root / "wrapper.sv"
        ports = []
        for wrapper_signal, _, direction, width, _ in PAIRS:
            packed = f" [{width - 1}:0]" if width > 1 else ""
            ports.append(f"    {direction} logic{packed} {wrapper_signal}")
        wrapper.write_text(
            "module wrapper (\n" + ",\n".join(ports) + "\n);\n"
            + instance + "\nendmodule\n", encoding="utf-8",
        )
        completed = subprocess.run(
            ["verilator", "--lint-only", "--top-module", "wrapper",
             str(self.top), str(self.helper), str(wrapper)],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)

    @unittest.skipUnless(shutil.which("verilator"), "Verilator is unavailable")
    def test_ordered_dependency_renders_and_lints_actual_instance(self):
        result = self.render((self.helper,))
        self.assertEqual(result.evidence.status, "ok", result.evidence.reason)
        self.assertEqual(result.evidence.argv[-2:], (str(self.top), str(self.helper)))
        self.assertIn("top", result.instance)
        self.assertIn(".clk_i (sys_clk)", result.instance)
        self.assertIn(".cyc_o (core_cyc)", result.instance)
        self.assertEqual((result.assignments, result.declarations), ("", ""))
        self.lint_wrapper(result.instance)

    @unittest.skipUnless(shutil.which("verilator"), "Verilator is unavailable")
    def test_exact_support_pin_renders_and_lints_actual_instance(self):
        digest = hashlib.sha256(self.helper.read_bytes()).hexdigest()
        pinned = self.render((self.helper,), expected_support_sha256=(digest.upper(),))
        unpinned = self.render((self.helper,))
        self.assertEqual(pinned.evidence.status, "ok", pinned.evidence.reason)
        self.assertEqual(pinned.instance, unpinned.instance)
        self.assertEqual((pinned.assignments, pinned.declarations), ("", ""))
        self.lint_wrapper(pinned.instance)

    @unittest.skipUnless(shutil.which("verilator"), "Verilator is unavailable")
    def test_missing_helper_fails_without_candidate(self):
        with self.assertRaisesRegex(ValueError, "Port evidence error: Verilator exited"):
            self.render()

    def test_duplicate_path_rejected_before_observation(self):
        with mock.patch("core.checked_sv_instance.observe_sv_top") as observe:
            with self.assertRaisesRegex(ValueError, "Duplicate SystemVerilog source path"):
                self.render((self.helper, self.helper))
            with self.assertRaisesRegex(ValueError, "Duplicate SystemVerilog source path"):
                self.render((self.top,))
        observe.assert_not_called()

    def assert_support_pins_rejected_before_observation(self, support_sources, pins, pattern):
        before = sorted(path.name for path in self.root.iterdir())
        with mock.patch("core.checked_sv_instance.observe_sv_top") as observe:
            with self.assertRaisesRegex(ValueError, pattern):
                self.render(support_sources, expected_support_sha256=pins)
        observe.assert_not_called()
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), before)

    def test_wrong_length_support_pins_rejected_before_observation(self):
        digest = hashlib.sha256(self.helper.read_bytes()).hexdigest()
        other = self.root / "other.sv"
        other.write_text("module other(input logic x); endmodule\n", encoding="utf-8")
        self.assert_support_pins_rejected_before_observation(
            (self.helper,), (),
            r"expected_support_sha256 has 0 entries for 1 support sources",
        )
        self.assert_support_pins_rejected_before_observation(
            (self.helper,), (digest, digest),
            r"expected_support_sha256 has 2 entries for 1 support sources",
        )
        self.assert_support_pins_rejected_before_observation(
            (self.helper, other), (digest,),
            r"expected_support_sha256 has 1 entries for 2 support sources",
        )

    def test_malformed_support_pins_rejected_before_observation(self):
        valid = hashlib.sha256(self.helper.read_bytes()).hexdigest()
        other = self.root / "other.sv"
        other.write_text("module other(input logic x); endmodule\n", encoding="utf-8")
        malformed = (
            1234,
            "",
            "deadbeef",
            "a" * 63,
            "a" * 65,
            "g" * 64,
            "0x" + "0" * 62,
            "a" * 64 + "\n",
        )
        for entry in malformed:
            with self.subTest(entry=repr(entry)):
                self.assert_support_pins_rejected_before_observation(
                    (self.helper, other), (valid, entry),
                    "(?i)Malformed expected_support_sha256 entry 1 "
                    + re.escape(repr(entry)),
                )

    def test_stale_support_pin_is_rejected_before_observation(self):
        actual = hashlib.sha256(self.helper.read_bytes()).hexdigest()
        stale = actual[:-1] + ("1" if actual[-1] != "1" else "2")
        self.assert_support_pins_rejected_before_observation(
            (self.helper,), (stale,),
            rf"Support SHA-256 pin mismatch for {re.escape(str(self.helper))} "
            rf"at support index 0: expected {stale}, actual {actual}",
        )

    def test_support_mutation_during_observation_is_rejected(self):
        def mutate(*args, **kwargs):
            self.helper.write_text(HELPER_SV + "\n", encoding="utf-8")
            return PortEvidence("error", "mock observation stopped")

        with mock.patch("core.checked_sv_instance.observe_sv_top", side_effect=mutate):
            with self.assertRaisesRegex(ValueError, "Source changed during port evidence extraction"):
                self.render((self.helper,))


if __name__ == "__main__":
    unittest.main()
