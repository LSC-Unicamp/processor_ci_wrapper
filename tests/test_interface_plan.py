import unittest

from core.interface_plan import (
    ConnectionPlan,
    DirectBinding,
    InterfaceSpec,
    PortSpec,
    validate_direct_plan,
)


class DirectPlanTests(unittest.TestCase):
    def test_timing_roles_and_required_flag_fail_closed(self):
        empty = InterfaceSpec("interface-spec/v1", "wishbone-classic", ())
        plan = ConnectionPlan("connection-plan/v1", ())
        cases = (
            (PortSpec("clk", "output", 1, "clock", False), "invalid_timing_port"),
            (PortSpec("rst", "input", 2, "reset", False), "invalid_timing_port"),
            (PortSpec("clk", "input", 1, "clock", 1), "invalid_required"),
        )
        for port, code in cases:
            with self.subTest(port=port):
                core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (port,))
                self.assertIn(code, {issue.code for issue in validate_direct_plan(core, empty, plan)})

        duplicate = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("clk_a", "input", 1, "clock", False),
            PortSpec("clk_b", "input", 1, "clock", False),
        ))
        self.assertIn("ambiguous_timing_role",
                      {issue.code for issue in validate_direct_plan(duplicate, empty, plan)})

    def test_valid_classic_instruction_address_and_ack(self):
        core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("addr_o", "output", 32, "instruction"),
            PortSpec("ack_i", "input", 1, "instruction"),
            PortSpec("debug_o", "output", 1, "other", required=False),
        ))
        wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("core_addr", "output", 32, "instruction"),
            PortSpec("core_ack", "input", 1, "instruction"),
        ))
        plan = ConnectionPlan("connection-plan/v1", (
            DirectBinding("core_addr", "addr_o"),
            DirectBinding("core_ack", "ack_i"),
        ))

        self.assertEqual(validate_direct_plan(core, wrapper, plan), ())

    def test_unknown_and_duplicate_bindings_fail_closed(self):
        core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("addr_o", "output", 32, "instruction"),
            PortSpec("ack_i", "input", 1, "instruction"),
        ))
        wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("core_addr", "output", 32, "instruction"),
            PortSpec("core_ack", "input", 1, "instruction"),
            PortSpec("core_data_out", "output", 32, "data"),
        ))
        plan = ConnectionPlan("connection-plan/v1", (
            DirectBinding("core_addr", "addr_o"),
            DirectBinding("core_addr", "missing_o"),
        ))

        self.assertEqual(
            [(issue.code, issue.path) for issue in validate_direct_plan(core, wrapper, plan)],
            [
                ("unknown_core_port", "bindings[1].core_port"),
                ("duplicate_wrapper_signal", "bindings[1].wrapper_signal"),
                ("unbound_required_core_input", "core.ports[1].name"),
                ("unbound_required_wrapper_output", "wrapper.ports[2].name"),
            ],
        )

    def test_mismatches_and_unsupported_metadata(self):
        core = InterfaceSpec("interface-spec/v2", "wishbone-pipelined", (
            PortSpec("ack_i", "input", 1, "instruction"),
        ))
        wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("core_ack", "output", 2, "data"),
        ))
        plan = ConnectionPlan("connection-plan/v2", (DirectBinding("core_ack", "ack_i"),))

        self.assertEqual(
            [(issue.code, issue.path) for issue in validate_direct_plan(core, wrapper, plan)],
            [
                ("unsupported_version", "core.schema_version"),
                ("unsupported_protocol", "core.protocol"),
                ("unsupported_version", "plan.schema_version"),
                ("direction_mismatch", "bindings[0]"),
                ("width_mismatch", "bindings[0]"),
                ("role_mismatch", "bindings[0]"),
            ],
        )

    def test_invalid_port_fields_and_nonidentity_operation(self):
        core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("bad-name", "inout", True, "bus"),
            PortSpec("dup", "output", 1, "other", required=False),
            PortSpec("dup", "output", 1, "other", required=False),
        ))
        wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", ())
        plan = ConnectionPlan("connection-plan/v1", (
            DirectBinding("not_declared", "also_missing", "invert"),
        ))

        self.assertEqual(
            [(issue.code, issue.path) for issue in validate_direct_plan(core, wrapper, plan)],
            [
                ("invalid_name", "core.ports[0].name"),
                ("invalid_direction", "core.ports[0].direction"),
                ("invalid_width", "core.ports[0].width"),
                ("invalid_role", "core.ports[0].role"),
                ("duplicate_name", "core.ports[2].name"),
                ("unknown_wrapper_signal", "bindings[0].wrapper_signal"),
                ("unknown_core_port", "bindings[0].core_port"),
                ("unsupported_operation", "bindings[0].operation"),
            ],
        )

    def test_malformed_binding_names_report_issues_before_lookup(self):
        core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("ack_i", "input", 1, "instruction"),
        ))
        wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("core_ack", "input", 1, "instruction"),
        ))
        for wrapper_name, core_name in (([], "ack_i"), ("core_ack", {}),
                                        ("core-ack", "ack_i"), ("core_ack", "")):
            with self.subTest(wrapper_name=wrapper_name, core_name=core_name):
                plan = ConnectionPlan("connection-plan/v1", (
                    DirectBinding(wrapper_name, core_name),
                ))
                issues = validate_direct_plan(core, wrapper, plan)
                codes = {issue.code for issue in issues}
                self.assertIn("invalid_wrapper_signal" if wrapper_name != "core_ack"
                              else "invalid_core_port", codes)
                self.assertNotIn("unknown_wrapper_signal", codes)
                self.assertNotIn("unknown_core_port", codes)

        valid = ConnectionPlan("connection-plan/v1", (
            DirectBinding("core_ack", "ack_i"),
        ))
        self.assertEqual(validate_direct_plan(core, wrapper, valid), ())


if __name__ == "__main__":
    unittest.main()
