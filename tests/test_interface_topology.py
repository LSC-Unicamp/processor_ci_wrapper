import unittest

from core.interface_plan import InterfaceSpec, PortSpec
from core.interface_topology import assess_interface_roles


def interface(*ports: PortSpec) -> InterfaceSpec:
    return InterfaceSpec("interface-spec/v1", "wishbone-classic", ports)


class InterfaceTopologyTests(unittest.TestCase):
    def test_split_roles_do_not_claim_storage_even_with_legacy_false(self):
        spec = interface(
            PortSpec("reset_i", "input", 1, "reset"),
            PortSpec("data_z", "output", 32, "data"),
            PortSpec("instruction_z", "output", 32, "instruction"),
            PortSpec("clock_i", "input", 1, "clock"),
            PortSpec("instruction_a", "input", 1, "instruction"),
            PortSpec("data_a", "input", 1, "data"),
        )
        false_evidence = assess_interface_roles(spec, legacy_two_memory=False)
        true_evidence = assess_interface_roles(spec, legacy_two_memory=True)

        self.assertEqual(false_evidence.status, "observed_split_roles")
        self.assertEqual(true_evidence.status, false_evidence.status)
        self.assertEqual(false_evidence.physical_storage, "unknown")
        self.assertEqual(true_evidence.physical_storage, "unknown")
        self.assertIs(false_evidence.legacy_two_memory, False)
        self.assertIs(true_evidence.legacy_two_memory, True)
        self.assertEqual(dict(false_evidence.port_names_by_role)["instruction"],
                         ("instruction_a", "instruction_z"))
        self.assertEqual(dict(false_evidence.port_names_by_role)["data"],
                         ("data_a", "data_z"))
        self.assertEqual(false_evidence.port_names_by_role,
                         true_evidence.port_names_by_role)

    def test_unified_only(self):
        evidence = assess_interface_roles(interface(PortSpec("bus", "output", 32, "unified")))
        self.assertEqual(evidence.status, "observed_unified_role")
        self.assertEqual(evidence.physical_storage, "unknown")

    def test_partial_instruction_only(self):
        evidence = assess_interface_roles(interface(PortSpec("ibus", "output", 32, "instruction")))
        self.assertEqual(evidence.status, "unknown")

    def test_mixed_unified_and_data(self):
        evidence = assess_interface_roles(interface(
            PortSpec("bus", "output", 32, "unified"),
            PortSpec("dbus", "output", 32, "data"),
        ))
        self.assertEqual(evidence.status, "unsupported")

    def test_clock_reset_roles_require_one_scalar_input_each(self):
        bus = PortSpec("bus", "output", 32, "unified")
        cases = (
            (PortSpec("clk", "output", 1, "clock"),),
            (PortSpec("clk", "input", 2, "clock"),),
            (PortSpec("rst", "output", 1, "reset"),),
            (PortSpec("rst", "input", 2, "reset"),),
            (PortSpec("clk_a", "input", 1, "clock"),
             PortSpec("clk_b", "input", 1, "clock")),
            (PortSpec("rst_a", "input", 1, "reset"),
             PortSpec("rst_b", "input", 1, "reset")),
        )
        for roles in cases:
            with self.subTest(roles=roles):
                evidence = assess_interface_roles(interface(bus, *roles))
                self.assertEqual(evidence.status, "unsupported")
                self.assertEqual(evidence.physical_storage, "unknown")

        valid = assess_interface_roles(interface(
            bus, PortSpec("clk", "input", 1, "clock"),
            PortSpec("rst", "input", 1, "reset"),
        ))
        self.assertEqual(valid.status, "observed_unified_role")
        self.assertEqual(valid.physical_storage, "unknown")

    def test_missing_spec_and_invalid_metadata(self):
        self.assertEqual(assess_interface_roles(None).status, "unknown")
        self.assertEqual(assess_interface_roles(None, legacy_two_memory=0).status,
                         "unsupported")
        cases = (
            interface(PortSpec("x", "input", 1, "data"), PortSpec("x", "output", 1, "instruction")),
            interface(PortSpec("bad-name", "input", 1, "data")),
            interface(PortSpec("x", "inout", 1, "data")),
            interface(PortSpec("x", "input", True, "data")),
            interface(PortSpec("x", "input", 1, "invalid")),
            interface(PortSpec("x", "input", 1, "data", required=1)),
            InterfaceSpec("interface-spec/v2", "wishbone-classic", ()),
            InterfaceSpec("interface-spec/v1", "wishbone-pipelined", ()),
        )
        for spec in cases:
            with self.subTest(spec=spec):
                evidence = assess_interface_roles(spec)
                self.assertEqual(evidence.status, "unsupported")
                self.assertEqual(evidence.physical_storage, "unknown")


if __name__ == "__main__":
    unittest.main()
