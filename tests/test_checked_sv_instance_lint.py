"""Synthetic generated-SV lint checkpoint for the checked instance bridge.

Render one synthetic fixed-width single-file SV CPU with explicit clock/reset
and a small classic Wishbone data path through render_checked_sv_instance with
explicit roles, a typed wrapper InterfaceSpec and a complete ConnectionPlan,
embed the actual emitted instance text verbatim into a minimal standalone SV
wrapper whose wrapper signals have matching declarations/ports, then lint
CPU+wrapper with real ``verilator --lint-only --top-module wrapper`` and
require exit 0.

Negative variants change only a required wrapper width or only one bound core
port and must fail the typed preflight (core.interface_plan.validate_direct_plan)
with width_mismatch / unknown_core_port before any generated wrapper is linted.
They are asserted without extra Verilator runs, so the whole module makes at
most two real Verilator invocations: top-port evidence inside the render plus
the single lint run.

This checks syntax/elaboration of emitted candidate HDL only: not runtime
behavior, production main.py, pinned cores, CFG-02 equivalence or M2 closure.
"""

from dataclasses import replace
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from core.checked_sv_instance import render_checked_sv_instance
from core.interface_plan import (
    ConnectionPlan,
    DirectBinding,
    InterfaceSpec,
    PortSpec,
    validate_direct_plan,
)


# (wrapper_signal, core_port, direction, width, role)
_PAIRS = (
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


_CPU_SV = """module tiny_wb_cpu (
    input  logic        clk_i,
    input  logic        rst_ni,
    output logic        cyc_o,
    output logic        stb_o,
    output logic        we_o,
    output logic [3:0]  sel_o,
    output logic [31:0] addr_o,
    output logic [31:0] wdata_o,
    input  logic        ack_i,
    input  logic [31:0] rdata_i
);
    logic busy_q;
    logic [31:0] addr_q;
    logic [31:0] rdata_q;

    always_ff @(posedge clk_i or negedge rst_ni) begin : seq
        if (!rst_ni) begin : reset_blk
            busy_q <= 1'b0;
            addr_q <= 32'h0000_0000;
            rdata_q <= 32'h0000_0000;
        end else if (busy_q) begin : wait_ack_blk
            if (ack_i) begin : ack_blk
                rdata_q <= rdata_i;
                addr_q <= addr_q + 32'd4;
                busy_q <= 1'b0;
            end
        end else begin : issue_blk
            busy_q <= 1'b1;
        end
    end

    assign cyc_o = busy_q;
    assign stb_o = busy_q;
    assign we_o = 1'b0;
    assign sel_o = 4'b1111;
    assign addr_o = addr_q;
    assign wdata_o = rdata_q;
endmodule
"""


def _build_wrapper(instance: str) -> str:
    """Minimal standalone wrapper: declared ports plus the emitted instance."""
    declarations = []
    for wrapper_signal, _, direction, width, _ in _PAIRS:
        packed = f" [{width - 1}:0]" if width > 1 else ""
        declarations.append(f"    {direction} logic{packed} {wrapper_signal}")
    return (
        "module wrapper (\n"
        + ",\n".join(declarations)
        + "\n);\n\n"
        + instance
        + "\nendmodule\n"
    )


class CheckedSVInstanceLintTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "tiny_wb_cpu.sv"
        self.source.write_text(_CPU_SV, encoding="utf-8")
        self.roles = {core: role for _, core, _, _, role in _PAIRS}
        self.core = InterfaceSpec("interface-spec/v1", "wishbone-classic", tuple(
            PortSpec(core, direction, width, role)
            for _, core, direction, width, role in _PAIRS
        ))
        self.wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", tuple(
            PortSpec(wrapper, direction, width, role)
            for wrapper, _, direction, width, role in _PAIRS
        ))
        self.plan = ConnectionPlan("connection-plan/v1", tuple(
            DirectBinding(wrapper, core) for wrapper, core, _, _, _ in _PAIRS
        ))

    @unittest.skipUnless(shutil.which("verilator"), "Verilator is unavailable")
    def test_emitted_instance_lints_in_minimal_standalone_wrapper(self):
        result = render_checked_sv_instance(
            self.source, "tiny_wb_cpu", roles=self.roles,
            wrapper_spec=self.wrapper, plan=self.plan,
        )
        self.assertEqual(result.evidence.status, "ok", result.evidence.reason)
        self.assertEqual(result.evidence.interface, self.core)
        self.assertEqual(result.assignments, "")
        self.assertEqual(result.declarations, "")
        for wrapper_signal, core_port, _, _, _ in _PAIRS:
            self.assertIn(f".{core_port} ({wrapper_signal})", result.instance)

        wrapper_file = self.root / "wrapper.sv"
        wrapper_file.write_text(_build_wrapper(result.instance), encoding="utf-8")
        completed = subprocess.run(
            ["verilator", "--lint-only", "--top-module", "wrapper",
             str(self.source), str(wrapper_file)],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(
            completed.returncode, 0,
            "Verilator lint failed:\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}",
        )

    def test_width_and_unknown_port_variants_fail_typed_preflight_before_lint(self):
        # Only the required wrapper width of core_addr changes; the plan stays
        # complete, so width_mismatch must be the sole typed-preflight issue
        # and no wrapper is ever rendered or linted for this variant.
        wide_wrapper = replace(self.wrapper, ports=tuple(
            replace(port, width=64) if port.name == "core_addr" else port
            for port in self.wrapper.ports
        ))
        issues = validate_direct_plan(self.core, wide_wrapper, self.plan)
        self.assertEqual(
            [(issue.code, issue.path) for issue in issues],
            [("width_mismatch", "bindings[6]")],
        )

        # Only one bound core port changes to an undeclared identifier; the
        # typed preflight reports unknown_core_port (plus the expected
        # unbound-required-input companion) before any rendering/linting.
        ghost_plan = replace(self.plan, bindings=tuple(
            replace(binding, core_port="ghost_o")
            if binding.core_port == "ack_i" else binding
            for binding in self.plan.bindings
        ))
        issues = validate_direct_plan(self.core, self.wrapper, ghost_plan)
        self.assertEqual(
            [(issue.code, issue.path) for issue in issues],
            [
                ("unknown_core_port", "bindings[8].core_port"),
                ("unbound_required_core_input", "core.ports[8].name"),
            ],
        )


if __name__ == "__main__":
    unittest.main()