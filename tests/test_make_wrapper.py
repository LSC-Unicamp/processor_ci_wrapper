from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.make_wrapper import generate_instance, generate_instance_vhdl, generate_wrapper


class SystemVerilogExpressionMappingTests(unittest.TestCase):
    def test_processorci_output_can_be_driven_by_expression(self) -> None:
        header = """module cpu(
          output logic [1:0] bus_width,
          input logic bus_busy
        );"""
        mapping = {
            "core_cyc": "(1'b1)",
            "core_sel": "(bus_width == 2'b00) ? 4'b0001 : 4'b1111",
            "bus_busy": "(~core_ack)",
        }

        instance, assignments, declarations = generate_instance(header, mapping)

        self.assertIn(".bus_busy  ((~core_ack))", instance)
        self.assertIn(".bus_width (bus_width)", instance)
        self.assertIn("assign core_cyc = (1'b1);", assignments)
        self.assertIn("assign core_sel = (bus_width == 2'b00)", assignments)
        self.assertIn("logic [1:0] bus_width;", declarations)
        self.assertNotIn("logic core_ack;", declarations)


class StrictMappingCheckTests(unittest.TestCase):
    HEADER = """module cpu(
      input logic clk,
      output logic req_o
    );"""

    def test_strict_mapping_rejects_unknown_bare_identifier_and_accepts_valid_bindings(self) -> None:
        mapping = {'core_cyc': 'ghost_o'}
        with self.assertRaisesRegex(ValueError, 'core_cyc') as raised:
            generate_instance(self.HEADER, mapping, strict_mapping=True)
        self.assertIn('ghost_o', str(raised.exception))
        self.assertEqual(mapping, {'core_cyc': 'ghost_o'})

        instance, assignments, _ = generate_instance(
            self.HEADER, {'core_cyc': 'req_o'}, strict_mapping=True,
        )
        self.assertIn('.req_o (core_cyc)', instance)
        self.assertNotIn('assign core_cyc', assignments)

        _, assignments, _ = generate_instance(
            self.HEADER, {"core_cyc": "(1'b1)"}, strict_mapping=True,
        )
        self.assertIn("assign core_cyc = (1'b1);", assignments)

    def test_default_mapping_path_keeps_historical_fallback_for_unknown_identifier(self) -> None:
        mapping = {'core_cyc': 'ghost_o'}
        _, assignments, _ = generate_instance(self.HEADER, mapping)

        self.assertIsNone(mapping['core_cyc'])
        self.assertIn('assign core_cyc = 1;', assignments)


class VhdlGenericMappingTests(unittest.TestCase):
    def test_nested_generic_type_keeps_later_declarations_and_override(self) -> None:
        header = """entity cpu is
          generic (
            DATA : std_logic_vector(7 downto 0); -- nested type parentheses
            ENABLE : boolean := false
          );
          port (clk_i : in std_logic);
        end entity;"""

        with self.assertRaisesRegex(ValueError, 'Missing required VHDL generic values for cpu: DATA'):
            generate_instance_vhdl(header, {}, generic_overrides={'ENABLE': True})
        with self.assertRaisesRegex(ValueError, 'Missing required VHDL generic values for cpu: DATA'):
            generate_instance_vhdl(header, {}, generic_overrides={'DATA': None, 'ENABLE': True})

        instance, _, _, component, _ = generate_instance_vhdl(
            header, {}, generic_overrides={'DATA': 'x"00"', 'ENABLE': True},
        )

        self.assertIn('DATA : std_logic_vector(7 downto 0);', component)
        self.assertIn('ENABLE : boolean := false', component)
        self.assertIn('ENABLE => true', instance)
        self.assertIn('DATA => x"00"', instance)

    def test_generated_wrapper_keeps_source_library_before_use(self) -> None:
        header = """library ieee;
        use ieee.std_logic_1164.all;
        library custom_lib;
        use custom_lib.pkg.all;
        entity cpu is
          port (clk_i : in std_logic);
        end entity;"""

        generated = generate_instance_vhdl(header, {})
        with TemporaryDirectory() as output:
            generate_wrapper('cpu', generated, 'Custom', False, output, is_vhdl=True)
            wrapper = (Path(output) / 'cpu.vhd').read_text(encoding='utf-8')

        library_at = wrapper.index('library custom_lib;')
        use_at = wrapper.index('use custom_lib.pkg.all;')
        entity_at = wrapper.index('entity processorci_top is')
        self.assertLess(library_at, use_at)
        self.assertLess(use_at, entity_at)

    def test_record_input_requires_explicit_connection(self) -> None:
        header = """library custom_lib;
        use custom_lib.bus_pkg.all;
        entity cpu is
          port (clk_i : in std_logic;
                ibus_rsp_i : in bus_rsp_t;
                ibus_req_o : out bus_req_t);
        end entity;"""

        with self.assertRaisesRegex(
            ValueError, 'Unsupported unmapped VHDL input ibus_rsp_i : bus_rsp_t'
        ):
            generate_instance_vhdl(header, {})

        instance, *_ = generate_instance_vhdl(
            header, {'ibus_rsp_i': 'rsp_terminate_c'},
        )
        self.assertIn('ibus_rsp_i => rsp_terminate_c', instance)
        self.assertIn('ibus_req_o => open', instance)

    def test_record_input_accepts_named_member_connections(self) -> None:
        header = """library custom_lib;
        use custom_lib.bus_pkg.all;
        entity cpu is
          port (clk_i : in std_logic;
                ibus_rsp_i : in bus_rsp_t);
        end entity;"""
        instance, *_ = generate_instance_vhdl(header, {
            'ibus_rsp_i': {
                'ack': 'core_ack_mux', 'err': "'0'",
                'data': 'core_data_in_mux',
            },
        })
        self.assertIn(
            "ibus_rsp_i => (ack => core_ack_mux, err => '0', data => core_data_in_mux)",
            instance,
        )
        with self.assertRaisesRegex(ValueError, 'Empty VHDL record connection'):
            generate_instance_vhdl(header, {'ibus_rsp_i': {}})

    def test_named_source_library_uses_direct_entity_binding(self) -> None:
        header = """library ieee;
        use ieee.std_logic_1164.all;
        entity cpu is
          port (clk_i : in std_logic);
        end entity;"""

        instance, _, _, component, clauses = generate_instance_vhdl(
            header, {}, source_library='fixture_lib',
        )
        self.assertIn('u_processor : entity fixture_lib.cpu', instance)
        self.assertEqual(component, '')
        self.assertIn('library fixture_lib;', clauses)

        default_instance, _, _, default_component, _ = generate_instance_vhdl(header, {})
        self.assertIn('u_processor : cpu', default_instance)
        self.assertIn('component cpu is', default_component)
        work_instance, _, _, work_component, _ = generate_instance_vhdl(
            header, {}, source_library='work',
        )
        self.assertIn('u_processor : cpu', work_instance)
        self.assertIn('component cpu is', work_component)

        with self.assertRaisesRegex(ValueError, 'Invalid VHDL source library'):
            generate_instance_vhdl(header, {}, source_library='bad;library')


if __name__ == "__main__":
    unittest.main()
