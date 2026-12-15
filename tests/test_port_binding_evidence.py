"""Port binding, tool evidence, and topology contracts."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from core.checked_vhdl_binding import Binding, BindingError, Port, checked_port_map
from core.ghdl_port_evidence import observe_vhdl_top
from core.interface_plan import InterfaceSpec, PortSpec
from core.interface_topology import assess_interface_roles


class CheckedBindingTest(unittest.TestCase):
    def setUp(self):
        self.ports = [Port('clk_i', 'in', 1, 'clock'), Port('req_o', 'out', 1, 'request'),
                      Port('gnt_i', 'in', 1, 'grant'), Port('rvalid_i', 'in', 1, 'response_valid')]
        self.bindings = [Binding('clk_i', 'signal', 'clk', 1, 'clock'),
                         Binding('req_o', 'signal', 'req', 1, 'request'),
                         Binding('gnt_i', 'signal', 'req', 1, 'grant'),
                         Binding('rvalid_i', 'signal', 'registered_ack', 1, 'response_valid')]

    def test_explicit_plan(self):
        self.assertEqual(checked_port_map(self.ports, self.bindings)['rvalid_i'], 'registered_ack')

    def test_missing_grant_rejected(self):
        with self.assertRaisesRegex(BindingError, 'missing required binding: gnt_i'):
            checked_port_map(self.ports, [b for b in self.bindings if b.port != 'gnt_i'])

    def test_swapped_response_rejected(self):
        wrong = self.bindings[:-1] + [Binding('rvalid_i', 'signal', 'other_ack', 1, 'data_response_valid')]
        with self.assertRaisesRegex(BindingError, 'width/role mismatch'):
            checked_port_map(self.ports, wrong)

    def test_unknown_and_default_rejected(self):
        with self.assertRaisesRegex(BindingError, 'unknown port'):
            checked_port_map(self.ports, self.bindings + [Binding('alien', 'signal', 'x', 1, 'clock')])
        wrong = self.bindings[:-1] + [Binding('rvalid_i', 'constant', "'0'", 1, 'response_valid')]
        with self.assertRaisesRegex(BindingError, 'active protocol port requires signal'):
            checked_port_map(self.ports, wrong)
        with self.assertRaisesRegex(BindingError, 'unsupported constant'):
            checked_port_map(
                self.ports + [Port('enable_i', 'in', 1, 'control')],
                self.bindings + [Binding('enable_i', 'constant', '0', 1, 'control')],
            )


GOOD = """library ieee;
use ieee.std_logic_1164.all;
entity bus_top is
  generic (AW : positive);
  port (clk : in std_logic;
        rst_n : in std_ulogic;
        addr_o : out std_logic_vector(AW-1 downto 0);
        ack_i : in std_logic);
end;
architecture rtl of bus_top is
begin
  addr_o <= (others => clk);
end;
"""


BAD = """library ieee;
use ieee.std_logic_1164.all;
entity bus_top is
  port (clk : in std_logic;
        data : inout std_logic);
end;
architecture rtl of bus_top is begin end;
"""


ROLES = {"clk": "clock", "rst_n": "reset", "addr_o": "instruction", "ack_i": "instruction"}


class GhdlPortEvidenceTest(unittest.TestCase):
    def test_resolved_ports_and_missing_role(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "top.vhd"
            source.write_text(GOOD, encoding="utf-8")
            result = observe_vhdl_top((source,), "bus_top", protocol="wishbone-classic",
                                      roles=ROLES, generic_overrides={"AW": 12})
            self.assertEqual(result.status, "ok", result.reason)
            self.assertEqual([(p.name, p.direction, p.width, p.role) for p in result.interface.ports], [
                ("clk", "input", 1, "clock"), ("rst_n", "input", 1, "reset"),
                ("addr_o", "output", 12, "instruction"), ("ack_i", "input", 1, "instruction")])
            self.assertEqual(result.interface.protocol, "wishbone-classic")
            self.assertEqual(len(result.argv), 3)
            self.assertIn("-gAW=12", result.argv[1])
            self.assertEqual(result.sources, (str(source.resolve()),))
            stray = observe_vhdl_top((source,), "bus_top", protocol="wishbone-classic",
                                      roles={**ROLES, "addrr_o": "instruction"},
                                      generic_overrides={"AW": 12})
            self.assertEqual(stray.status, "unsupported", stray.reason)
            self.assertIsNone(stray.interface)
            self.assertIn("addrr_o", stray.reason)
            self.assertEqual(len(stray.argv), 1)
            missing = observe_vhdl_top((source,), "bus_top", protocol="wishbone-classic",
                                       roles={"clk": "clock"}, generic_overrides={"AW": 12})
            self.assertEqual(missing.status, "unknown", missing.reason)
            self.assertIsNone(missing.interface)

    def test_inout_and_generic_fail_closed(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "top.vhd"
            source.write_text(BAD, encoding="utf-8")
            bad = observe_vhdl_top((source,), "bus_top", protocol="wishbone-classic",
                                   roles={"clk": "clock", "data": "data"})
            self.assertEqual(bad.status, "unsupported", bad.reason)
            self.assertIsNone(bad.interface)
            source.write_text(GOOD, encoding="utf-8")
            for overrides in ({}, {"WRONG": 12}):
                failed = observe_vhdl_top((source,), "bus_top", protocol="wishbone-classic",
                                          roles=ROLES, generic_overrides=overrides)
                self.assertEqual(failed.status, "error", failed.reason)
                self.assertIsNone(failed.interface)

    def test_role_map_keys_fail_before_ghdl(self):
        for roles in ({"clk": "clock", "CLK": "clock"},
                      {"bad-name": "clock"}, {7: "clock"}, ["clock"]):
            with self.subTest(roles=roles):
                failed = observe_vhdl_top(("unused.vhd",), "bus_top",
                                          protocol="wishbone-classic", roles=roles)
                self.assertEqual(failed.status, "unsupported", failed.reason)
                self.assertEqual(failed.argv, ())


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
