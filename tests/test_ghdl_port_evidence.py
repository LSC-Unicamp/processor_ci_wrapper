"""Small real-tool checks for VHDL top-port observation."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.ghdl_port_evidence import observe_vhdl_top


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


if __name__ == "__main__":
    unittest.main()
