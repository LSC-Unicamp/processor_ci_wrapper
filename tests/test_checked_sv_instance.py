"""Real Verilator evidence through the opt-in checked instance bridge."""

from dataclasses import replace
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest import mock
import unittest

from core.checked_sv_instance import render_checked_sv_instance
from core.interface_plan import (
    ConnectionPlan, DirectBinding, EndpointPolicy, InterfaceSpec,
    OptionalInputTieOff, PortSpec, UnusedOptionalOutput,
)
from core.make_wrapper import generate_wrapper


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

    def render(self, *, wrapper=None, plan=None, expected_source_sha256=None):
        return render_checked_sv_instance(
            self.source, "cpu", roles=self.roles,
            wrapper_spec=wrapper or self.wrapper, plan=plan or self.plan,
            expected_source_sha256=expected_source_sha256,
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

    def test_exact_source_pin_matches_unpinned_render(self):
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        pinned = self.render(expected_source_sha256=digest)
        unpinned = self.render()
        self.assertEqual(pinned.evidence.status, "ok", pinned.evidence.reason)
        self.assertEqual(pinned.instance, unpinned.instance)
        self.assertEqual(pinned.assignments, unpinned.assignments)
        self.assertEqual(pinned.declarations, unpinned.declarations)
        self.assertIn(".addr_o (core_addr)", pinned.instance)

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

    def test_explicit_optional_endpoints_render_and_lint(self):
        code = self.source.read_text(encoding="utf-8")
        self.source.write_text("`timescale 1ns / 1ps\n" + code.replace(
            "    input logic ack_i,\n",
            "    input logic pcpi_wr,\n    output logic pcpi_valid,\n    input logic ack_i,\n",
        ).replace("    assign cyc_o = 1'b0;", "    assign pcpi_valid = pcpi_wr;\n    assign cyc_o = 1'b0;"),
            encoding="utf-8")
        roles = {**self.roles, "pcpi_wr": "other", "pcpi_valid": "other"}
        policy = EndpointPolicy("endpoint-policy/v1",
                                (OptionalInputTieOff("pcpi_wr", 1, 0),),
                                (UnusedOptionalOutput("pcpi_valid", 1),))
        with self.assertRaisesRegex(ValueError, "unbound_required_core_input|Unbound core ports"):
            render_checked_sv_instance(self.source, "cpu", roles=roles,
                                       wrapper_spec=self.wrapper, plan=self.plan)
        result = render_checked_sv_instance(self.source, "cpu", roles=roles,
                                            wrapper_spec=self.wrapper, plan=self.plan,
                                            endpoint_policy=policy)
        self.assertIn(".pcpi_wr (1'd0)", result.instance)
        self.assertIn(".pcpi_valid ()", result.instance)
        self.assertEqual(result.assignments, "")
        self.assertEqual(result.declarations, "")
        self.assertTrue(all(port.required for port in result.evidence.interface.ports))
        original_source = self.source.parent / "source.sv"
        self.source.rename(original_source)
        generate_wrapper("cpu", result.instance, "Wishbone", False,
                         str(self.source.parent), "", "", is_vhdl=False)
        generated = self.source.parent / "cpu.sv"
        lint = subprocess.run(
            [shutil.which("verilator"), "--lint-only", "--top-module",
             "processorci_top", "-DSIMULATION", str(original_source),
             str(generated)], capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(lint.returncode, 0, lint.stderr)

        for bad in (replace(policy, input_tie_offs=(OptionalInputTieOff("pcpi_wr", 2, 0),)),
                    replace(policy, input_tie_offs=(OptionalInputTieOff("pcpi_wr", 1, 2),)),
                    replace(policy, unused_outputs=()),
                    replace(policy, unused_outputs=(UnusedOptionalOutput("pcpi_wr", 1),))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                render_checked_sv_instance(original_source, "cpu",
                                           roles=roles, wrapper_spec=self.wrapper,
                                           plan=self.plan, endpoint_policy=bad)

    def test_bounded_parameter_width_requires_explicit_pin_and_selection(self):
        code = self.source.read_text(encoding="utf-8")
        code = code.replace("module cpu (", "module cpu #(parameter int ADDR_WIDTH = 16) (")
        code = code.replace("output logic [31:0] addr_o", "output logic [ADDR_WIDTH-1:0] addr_o")
        self.source.write_text("`timescale 1ns / 1ps\n" + code, encoding="utf-8")
        pin = hashlib.sha256(self.source.read_bytes()).hexdigest()

        def checked(overrides, source_pin=pin):
            return render_checked_sv_instance(
                self.source, "cpu", roles=self.roles, wrapper_spec=self.wrapper,
                plan=self.plan, parameter_overrides=overrides,
                expected_source_sha256=source_pin,
            )

        selected = checked({"ADDR_WIDTH": 32})
        self.assertIn(".ADDR_WIDTH(32)", selected.instance)
        self.assertIn(".addr_o (core_addr)", selected.instance)
        self.assertEqual(
            next(port.width for port in selected.evidence.interface.ports
                 if port.name == "addr_o"), 32,
        )
        original_source = self.source.parent / "source.sv"
        self.source.rename(original_source)
        generate_wrapper("cpu", selected.instance, "Wishbone", False,
                         str(self.source.parent), "", "", is_vhdl=False)
        lint = subprocess.run(
            [shutil.which("verilator"), "--lint-only", "--top-module",
             "processorci_top", "-DSIMULATION", str(original_source),
             str(self.source)], capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(lint.returncode, 0, lint.stderr)

        self.source.rename(self.source.parent / "generated.sv")
        original_source.rename(self.source)
        with self.assertRaisesRegex(ValueError, "explicit parameter values"):
            checked(None)
        with self.assertRaisesRegex(ValueError, "source SHA-256 pin"):
            checked({"ADDR_WIDTH": 32}, source_pin=None)
        with self.assertRaisesRegex(ValueError, "width_mismatch"):
            checked({"ADDR_WIDTH": 16})

    def test_pinned_picorv32_wb_header_admits_exact_selected_ports(self):
        source = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/picorv32/picorv32.v")
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
                         "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622")
        parameters = {
            "ENABLE_COUNTERS": 1, "ENABLE_COUNTERS64": 1,
            "ENABLE_REGS_16_31": 1, "ENABLE_REGS_DUALPORT": 1,
            "TWO_STAGE_SHIFT": 1, "BARREL_SHIFTER": 0,
            "TWO_CYCLE_COMPARE": 0, "TWO_CYCLE_ALU": 0,
            "COMPRESSED_ISA": 0, "CATCH_MISALIGN": 1,
            "CATCH_ILLINSN": 1, "ENABLE_PCPI": 0,
            "ENABLE_MUL": 0, "ENABLE_FAST_MUL": 0,
            "ENABLE_DIV": 0, "ENABLE_IRQ": 0,
            "ENABLE_IRQ_QREGS": 1, "ENABLE_IRQ_TIMER": 1,
            "ENABLE_TRACE": 0, "REGS_INIT_ZERO": 0,
            "MASKED_IRQ": 0, "LATCHED_IRQ": 0xffffffff,
            "PROGADDR_RESET": 0, "PROGADDR_IRQ": 0x10,
            "STACKADDR": 0xffffffff,
        }
        bindings = (
            ("clk_core", "wb_clk_i", "input", 1, "clock"),
            ("rst_core", "wb_rst_i", "input", 1, "reset"),
            ("core_cyc", "wbm_cyc_o", "output", 1, "unified"),
            ("core_stb", "wbm_stb_o", "output", 1, "unified"),
            ("core_we", "wbm_we_o", "output", 1, "unified"),
            ("core_sel", "wbm_sel_o", "output", 4, "unified"),
            ("core_addr", "wbm_adr_o", "output", 32, "unified"),
            ("core_data_out", "wbm_dat_o", "output", 32, "unified"),
            ("core_ack", "wbm_ack_i", "input", 1, "unified"),
            ("core_data_in", "wbm_dat_i", "input", 32, "unified"),
        )
        extra_inputs = (("pcpi_wr", 1), ("pcpi_rd", 32),
                        ("pcpi_wait", 1), ("pcpi_ready", 1), ("irq", 32))
        extra_outputs = (("trap", 1), ("pcpi_valid", 1),
                         ("pcpi_insn", 32), ("pcpi_rs1", 32),
                         ("pcpi_rs2", 32), ("eoi", 32),
                         ("trace_valid", 1), ("trace_data", 36),
                         ("mem_instr", 1))
        roles = {port: role for _, port, _, _, role in bindings}
        roles.update({name: "other" for name, _ in (*extra_inputs, *extra_outputs)})
        wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", tuple(
            PortSpec(signal, direction, width, role)
            for signal, _, direction, width, role in bindings
        ))
        plan = ConnectionPlan("connection-plan/v1", tuple(
            DirectBinding(signal, port) for signal, port, _, _, _ in bindings
        ))
        policy = EndpointPolicy(
            "endpoint-policy/v1",
            tuple(OptionalInputTieOff(name, width, 0) for name, width in extra_inputs),
            tuple(UnusedOptionalOutput(name, width) for name, width in extra_outputs),
        )

        def render(selected=parameters, endpoints=policy, pin=None):
            return render_checked_sv_instance(
                source, "picorv32_wb", roles=roles, wrapper_spec=wrapper,
                plan=plan, parameter_overrides=selected,
                expected_source_sha256=pin or hashlib.sha256(source.read_bytes()).hexdigest(),
                endpoint_policy=endpoints,
            )

        result = render()
        self.assertEqual(result.evidence.status, "ok", result.evidence.reason)
        self.assertEqual(len(result.evidence.interface.ports), 24)
        self.assertEqual(len(result.evidence.argv), 34)  # 25 -G values, source and JSON argv.
        self.assertIn(".wbm_adr_o (core_addr)", result.instance)
        self.assertIn(".pcpi_wr (1'd0)", result.instance)
        self.assertIn(".pcpi_valid ()", result.instance)
        self.assertIn(".STACKADDR(4294967295)", result.instance)
        generate_wrapper("pico", result.instance, "Wishbone", False,
                         str(self.source.parent), "", "", is_vhdl=False)
        generated = self.source.parent / "pico.sv"
        lint = subprocess.run(
            [shutil.which("verilator"), "--lint-only", "--top-module",
             "processorci_top", "-DSIMULATION", "-Wno-fatal",
             str(source), str(generated)], capture_output=True, text=True,
             timeout=30,
        )
        self.assertEqual(lint.returncode, 0, lint.stderr[-1000:])

        with mock.patch("core.checked_sv_instance.observe_sv_top") as observe:
            with self.assertRaisesRegex(ValueError, "exactly 25 explicit"):
                render(selected={key: value for key, value in parameters.items()
                                 if key != "STACKADDR"})
            with self.assertRaisesRegex(ValueError, "explicit endpoint policy"):
                render(endpoints=None)
            with self.assertRaisesRegex(ValueError, "Source SHA-256"):
                render(pin="0" * 64)
            observe.assert_not_called()


class CheckedSVSourcePinTests(unittest.TestCase):
    """Malformed and stale source pins must fail before observe_sv_top runs."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name) / "cpu.sv"
        self.source.write_text("module cpu(input logic clk_i); endmodule\n",
                               encoding="utf-8")
        self.before = self.source.read_bytes()
        self.roles = {"clk_i": "clock"}
        self.wrapper = InterfaceSpec(
            "interface-spec/v1", "wishbone-classic",
            (PortSpec("sys_clk", "input", 1, "clock"),),
        )
        self.plan = ConnectionPlan(
            "connection-plan/v1", (DirectBinding("sys_clk", "clk_i"),),
        )

    def render(self, *, expected_source_sha256):
        return render_checked_sv_instance(
            self.source, "cpu", roles=self.roles,
            wrapper_spec=self.wrapper, plan=self.plan,
            expected_source_sha256=expected_source_sha256,
        )

    def assert_pin_rejected_before_observation(self, pin, pattern):
        with mock.patch("core.checked_sv_instance.observe_sv_top") as observe:
            with self.assertRaisesRegex(ValueError, pattern):
                self.render(expected_source_sha256=pin)
        observe.assert_not_called()
        self.assertEqual(self.source.read_bytes(), self.before)

    def test_malformed_pins_are_rejected_before_observation(self):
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
        for pin in malformed:
            with self.subTest(pin=repr(pin)):
                self.assert_pin_rejected_before_observation(pin, "(?i)malformed")

    def test_stale_pin_is_rejected_before_observation(self):
        actual = hashlib.sha256(self.before).hexdigest()
        stale = actual[:-1] + ("1" if actual[-1] != "1" else "2")
        self.assert_pin_rejected_before_observation(
            stale, rf"expected {stale}, actual {actual}",
        )


if __name__ == "__main__":
    unittest.main()
