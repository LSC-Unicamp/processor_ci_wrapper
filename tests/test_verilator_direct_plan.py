"""Composition checkpoint: real Verilator top-port evidence into typed direct-plan preflight.

This assembles the accepted real-tool evidence (core/verilator_port_evidence.py) with the pure
typed direct-plan preflight (core/interface_plan.py) under the frozen M2 typed mapping
requirement. It is test-only assembled evidence, not a new phase gate: it neither infers
protocol or port roles nor renders HDL. A processor output port binds to a wrapper output
signal (core_addr) and a processor input port to a wrapper input signal (core_ack); the role
must match exactly.
"""

from pathlib import Path
import shutil
import tempfile
import unittest

from core.interface_plan import (
    ConnectionPlan,
    DirectBinding,
    InterfaceSpec,
    PortSpec,
    validate_direct_plan,
)
from core.verilator_port_evidence import observe_sv_top


@unittest.skipUnless(shutil.which("verilator"), "Verilator is unavailable")
class VerilatorDirectPlanCompositionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "cpu.sv"
        self.source.write_text("""
module cpu #(parameter int AW = 32) (
    output logic [AW-1:0] ibus_addr_o,
    input logic ibus_ack_i
);
    assign ibus_addr_o = '0;
endmodule
""", encoding="utf-8")

    def test_observed_top_ports_compose_into_a_clean_direct_plan(self):
        roles = {"ibus_addr_o": "instruction", "ibus_ack_i": "instruction"}
        observed = observe_sv_top([self.source], "cpu", protocol="wishbone-classic",
                                  roles=roles, parameter_overrides={"AW": 32})
        self.assertEqual(observed.status, "ok", observed.reason)
        core = observed.interface
        self.assertEqual(core.schema_version, "interface-spec/v1")
        self.assertEqual(core.protocol, "wishbone-classic")
        self.assertEqual(
            [(p.name, p.direction, p.width, p.role) for p in core.ports],
            [
                ("ibus_addr_o", "output", 32, "instruction"),
                ("ibus_ack_i", "input", 1, "instruction"),
            ],
        )

        wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("core_addr", "output", 32, "instruction"),
            PortSpec("core_ack", "input", 1, "instruction"),
        ))
        plan = ConnectionPlan("connection-plan/v1", (
            DirectBinding("core_addr", "ibus_addr_o"),
            DirectBinding("core_ack", "ibus_ack_i"),
        ))

        self.assertEqual(validate_direct_plan(core, wrapper, plan), ())

        width_variant = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("core_addr", "output", 64, "instruction"),
            PortSpec("core_ack", "input", 1, "instruction"),
        ))
        issues = validate_direct_plan(core, width_variant, plan)
        self.assertEqual(
            [(issue.code, issue.path) for issue in issues],
            [("width_mismatch", "bindings[0]")],
        )

        role_variant = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("core_addr", "output", 32, "data"),
            PortSpec("core_ack", "input", 1, "instruction"),
        ))
        issues = validate_direct_plan(core, role_variant, plan)
        self.assertEqual(
            [(issue.code, issue.path) for issue in issues],
            [("role_mismatch", "bindings[0]")],
        )

        missing_role = observe_sv_top([self.source], "cpu", protocol="wishbone-classic",
                                      roles={"ibus_addr_o": "instruction"})
        self.assertEqual(missing_role.status, "unknown")
        self.assertIsNone(missing_role.interface)
        self.assertIn("ibus_ack_i", missing_role.reason)


if __name__ == "__main__":
    unittest.main()
