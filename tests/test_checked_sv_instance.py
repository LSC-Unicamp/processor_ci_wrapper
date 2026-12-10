"""Real Verilator evidence through the opt-in checked instance bridge."""

from dataclasses import replace
from pathlib import Path
import shutil
import tempfile
import unittest

from core.checked_sv_instance import render_checked_sv_instance
from core.interface_plan import ConnectionPlan, DirectBinding, InterfaceSpec, PortSpec


@unittest.skipUnless(shutil.which("verilator"), "Verilator is unavailable")
class CheckedSVInstanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name) / "cpu.sv"
        self.source.write_text("""module cpu (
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
    assign cyc_o = 1'b0;
    assign stb_o = 1'b0;
    assign we_o = 1'b0;
    assign sel_o = '0;
    assign addr_o = '0;
    assign wdata_o = '0;
endmodule
""", encoding="utf-8")
        pairs = (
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
        self.roles = {core: role for _, core, _, _, role in pairs}
        self.wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", tuple(
            PortSpec(wrapper, direction, width, role)
            for wrapper, _, direction, width, role in pairs
        ))
        self.plan = ConnectionPlan("connection-plan/v1", tuple(
            DirectBinding(wrapper, core) for wrapper, core, _, _, _ in pairs
        ))

    def render(self, *, wrapper=None, plan=None):
        return render_checked_sv_instance(
            self.source, "cpu", roles=self.roles,
            wrapper_spec=wrapper or self.wrapper, plan=plan or self.plan,
        )

    def test_full_direct_plan_renders_only_explicit_connections(self):
        result = self.render()
        self.assertEqual(result.evidence.status, "ok", result.evidence.reason)
        self.assertIn(".addr_o (core_addr)", result.instance)
        self.assertIn(".ack_i (core_ack)", result.instance)
        self.assertIn(".clk_i (sys_clk)", result.instance)
        self.assertIn(".rst_ni (rst_n)", result.instance)
        self.assertEqual(result.assignments, "")
        self.assertEqual(result.declarations, "")

    def test_invalid_bindings_and_first_module_are_rejected(self):
        ports = tuple(replace(port, width=64) if port.name == "core_addr" else port
                      for port in self.wrapper.ports)
        wide = replace(self.wrapper, ports=ports)
        with self.assertRaisesRegex(ValueError, r"width_mismatch at bindings\[6\]"):
            self.render(wrapper=wide)

        bindings = tuple(replace(binding, core_port="ghost_o") if i == 6 else binding
                         for i, binding in enumerate(self.plan.bindings))
        unknown = replace(self.plan, bindings=bindings)
        with self.assertRaisesRegex(ValueError, r"unknown_core_port at bindings\[6\].core_port"):
            self.render(plan=unknown)

        original = self.source.read_text(encoding="utf-8")
        self.source.write_text("module helper(input logic x); endmodule\n" + original,
                               encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "First parsed module 'helper'.*requested top 'cpu'"):
            self.render()


if __name__ == "__main__":
    unittest.main()
