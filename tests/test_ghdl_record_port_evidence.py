"""Two bounded real GHDL XML runs for fixed native record observation."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main, mock

from core.ghdl_record_port_evidence import observe_vhdl_record_top


SOURCE = """library ieee;
use ieee.std_logic_1164.all;
package bus_types is
  type req_t is record
    addr : std_ulogic_vector(15 downto 0);
    stb : std_ulogic;
  end record;
  type rsp_t is record
    ack : std_logic;
    data : std_logic_vector(7 downto 0);
  end record;
end package;
library ieee;
use ieee.std_logic_1164.all;
use work.bus_types.all;
entity record_top is
  port (ibus_req_o : out req_t;
        ibus_rsp_i : in rsp_t;
        dbus_req_o : out req_t;
        dbus_rsp_i : in rsp_t);
end;
architecture rtl of record_top is begin
  ibus_req_o <= (addr => (others => '0'), stb => ibus_rsp_i.ack);
  dbus_req_o <= (addr => (others => '0'), stb => dbus_rsp_i.ack);
end;
"""
ROLES = {"ibus_req_o": "instruction", "ibus_rsp_i": "instruction",
         "dbus_req_o": "data", "dbus_rsp_i": "data"}


class GhdlRecordPortEvidenceTest(TestCase):
    def test_ordered_original_record_ports(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "record_top.vhd"
            source.write_text(SOURCE, encoding="utf-8")
            result = observe_vhdl_record_top((source,), "record_top", protocol="native-record", roles=ROLES)
        self.assertEqual(result.status, "ok", result.reason)
        self.assertEqual([(p.name, p.mode, p.record_type, p.role) for p in result.ports], [
            ("ibus_req_o", "out", "req_t", "instruction"),
            ("ibus_rsp_i", "in", "rsp_t", "instruction"),
            ("dbus_req_o", "out", "req_t", "data"),
            ("dbus_rsp_i", "in", "rsp_t", "data")])
        self.assertEqual([[(m.name, m.type_name, m.width) for m in p.members] for p in result.ports], [
            [("addr", "std_ulogic_vector", 16), ("stb", "std_ulogic", 1)],
            [("ack", "std_logic", 1), ("data", "std_logic_vector", 8)],
            [("addr", "std_ulogic_vector", 16), ("stb", "std_ulogic", 1)],
            [("ack", "std_logic", 1), ("data", "std_logic_vector", 8)]])
        self.assertEqual(result.sources, (str(source.resolve()),))
        self.assertEqual(result.argv[:3], ("ghdl", "file-to-xml", "--std=08"))

    def test_missing_role_is_unknown_after_real_xml(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "record_top.vhd"
            source.write_text(SOURCE, encoding="utf-8")
            result = observe_vhdl_record_top((source,), "record_top", protocol="native-record",
                                             roles={key: value for key, value in ROLES.items() if key != "dbus_rsp_i"})
        self.assertEqual(result.status, "unknown", result.reason)
        self.assertIn("dbus_rsp_i", result.reason)
        self.assertFalse(result.ports)
        self.assertEqual(result.argv[0], "ghdl")

    def test_missing_ghdl_is_unknown_without_tool_run(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "record_top.vhd"
            source.write_text(SOURCE, encoding="utf-8")
            with mock.patch("core.ghdl_record_port_evidence.subprocess.run", side_effect=FileNotFoundError("ghdl")):
                result = observe_vhdl_record_top((source,), "record_top", protocol="native-record", roles=ROLES)
        self.assertEqual(result.status, "unknown")
        self.assertIn("GHDL XML unavailable", result.reason)

    def test_invalid_role_keys_are_unsupported_before_ghdl(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "record_top.vhd"
            source.write_text(SOURCE, encoding="utf-8")
            for roles in ({42: "instruction"}, {"bad.port": "data"},
                          {"ibus_req_o": "instruction", "IBUS_REQ_O": "data"}):
                with self.subTest(roles=roles), mock.patch("core.ghdl_record_port_evidence.subprocess.run") as run:
                    result = observe_vhdl_record_top((source,), "record_top", protocol="native-record", roles=roles)
                    run.assert_not_called()
                self.assertEqual(result.status, "unsupported", result.reason)
                self.assertFalse(result.ports)
                self.assertFalse(result.argv)


if __name__ == "__main__":
    main()
