"""Real Verilator checks for finite top-port evidence."""

from pathlib import Path
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from core.verilator_port_evidence import observe_sv_top


@unittest.skipUnless(shutil.which("verilator"), "Verilator is unavailable")
class VerilatorPortEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "top.sv"

    def test_parameterized_top_preserves_ports_and_command(self):
        self.source.write_text("""
module helper(input logic ignored); endmodule
module top #(parameter int WIDTH = 8) (
    input logic clk,
    input logic rst,
    output logic [WIDTH-1:0] instruction,
    input bit [3:0] data
);
    assign instruction = {{(WIDTH-1){1'b0}}, data[0] ^ clk ^ rst};
endmodule
""", encoding="utf-8")
        roles = {"clk": "clock", "rst": "reset", "instruction": "instruction", "data": "data"}
        result = observe_sv_top([self.source], "top", protocol="wishbone-classic",
                                roles=roles, parameter_overrides={"WIDTH": 16})
        self.assertEqual(result.status, "ok", result.reason)
        self.assertEqual(result.interface.schema_version, "interface-spec/v1")
        self.assertEqual(result.interface.protocol, "wishbone-classic")
        self.assertEqual([(p.name, p.direction, p.width, p.role, p.required)
                          for p in result.interface.ports], [
            ("clk", "input", 1, "clock", True),
            ("rst", "input", 1, "reset", True),
            ("instruction", "output", 16, "instruction", True),
            ("data", "input", 4, "data", True),
        ])
        self.assertEqual(result.argv[0:2], ("verilator", "--json-only"))
        self.assertEqual(result.argv[6:9], ("--top-module", "top", "-GWIDTH=16"))
        self.assertEqual(result.argv[-1], str(self.source.resolve()))
        self.assertEqual(result.source_hashes, ((str(self.source.resolve()),
                          hashlib.sha256(self.source.read_bytes()).hexdigest()),))

        typo = observe_sv_top([self.source], "top", protocol="wishbone-classic",
                              roles={**roles, "datta": "data"},
                              parameter_overrides={"WIDTH": 16})
        self.assertEqual(typo.status, "unsupported", typo.reason)
        self.assertIsNone(typo.interface)
        self.assertIn("datta", typo.reason)
        self.assertEqual(typo.argv[0:2], ("verilator", "--json-only"))

    def test_source_change_after_tool_run_rejects_observation(self):
        self.source.write_text("module top(input logic clk); endmodule\n", encoding="utf-8")
        original_run = subprocess.run

        def change_after_run(*args, **kwargs):
            completed = original_run(*args, **kwargs)
            self.source.write_text("module top(input logic clk, input logic rst); endmodule\n",
                                   encoding="utf-8")
            return completed

        with patch("core.verilator_port_evidence.subprocess.run", side_effect=change_after_run):
            result = observe_sv_top([self.source], "top", protocol="wishbone-classic",
                                    roles={"clk": "clock"})
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.interface)
        self.assertIn("source bytes changed", result.reason)
        self.assertEqual(result.argv[0:2], ("verilator", "--json-only"))

    def test_missing_role_is_unknown(self):
        self.source.write_text("module top(input logic clk); endmodule\n", encoding="utf-8")
        result = observe_sv_top([self.source], "top", protocol="wishbone-classic")
        self.assertEqual(result.status, "unknown")
        self.assertIsNone(result.interface)
        self.assertIn("clk", result.reason)

    def test_unpacked_port_is_unsupported(self):
        self.source.write_text("module top(input logic [7:0] samples [0:1]); endmodule\n",
                               encoding="utf-8")
        result = observe_sv_top([self.source], "top", protocol="wishbone-classic",
                                roles={"samples": "data"})
        self.assertEqual(result.status, "unsupported", result.reason)
        self.assertIsNone(result.interface)
        self.assertIn("samples", result.reason)


class ValidationTests(unittest.TestCase):
    def test_missing_protocol_is_unknown(self):
        result = observe_sv_top([], "top")
        self.assertEqual(result.status, "unknown")
        self.assertIsNone(result.interface)

    def test_bad_override_is_rejected_before_invocation(self):
        result = observe_sv_top(["unused.sv"], "top", protocol="wishbone-classic",
                                parameter_overrides={"BAD-NAME": 3})
        self.assertEqual(result.status, "unsupported")
        self.assertEqual(result.argv, ())

    def test_malformed_role_keys_are_rejected_before_invocation(self):
        for roles in ({"bad-name": "data"}, {7: "data"}, ["data"]):
            with self.subTest(roles=roles):
                result = observe_sv_top(["unused.sv"], "top", protocol="wishbone-classic",
                                        roles=roles)
                self.assertEqual(result.status, "unsupported")
                self.assertIsNone(result.interface)
                self.assertEqual(result.argv, ())


if __name__ == "__main__":
    unittest.main()
