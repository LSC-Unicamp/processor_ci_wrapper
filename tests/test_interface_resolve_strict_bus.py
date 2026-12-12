"""Focused pure-mocked tests for connect_interfaces strict_bus_type.

These tests never touch the network, a simulator, or an Ollama service:
core.interface_resolve.send_prompt is patched in every case. They pin three
contracts of the strict_bus_type keyword-only flag at the prompt-routing
boundary:

1. With strict_bus_type=True, unsupported bus_type values (Avalon, Custom,
   AXI4-Lite, unknown, empty, missing, non-string) and malformed
   interface_info shapes raise ValueError before send_prompt is called.
2. With strict_bus_type=True, the exact families Wishbone, AHB and AXI each
   select their own prompt, in both Verilog and VHDL variants.
3. With strict_bus_type omitted, the historical behavior is preserved:
   Avalon/Custom/unknown/empty still reach the Wishbone prompt with the
   default model, in both HDL prompt choices.

This is a prompt-selection preflight only; it does not qualify the prompt
families as bus protocols.
"""

import unittest
import re
from pathlib import Path
from unittest import mock

from core.interface_resolve import connect_interfaces, _strict_adapter_prompt
from core.prompts import (
    wishbone_prompt_verilog,
    ahb_prompt_verilog,
    axi_prompt_verilog,
    wishbone_prompt_vhdl,
    ahb_prompt_vhdl,
    axi_prompt_vhdl,
)

DEFAULT_MODEL = 'qwen2.5:32b'
PROCESSOR_INTERFACE = 'module picorv32_stub(input clk); endmodule'
OK_RESPONSE = 'Connections: {"processor_clk": "clk"}'
OK_CONNECTIONS = {'processor_clk': 'clk'}


class _Missing:
    """Sentinel meaning: do not include the 'bus_type' key at all."""


def _info(bus_type, memory_interface='Single'):
    info = {'memory_interface': memory_interface}
    if bus_type is not _Missing:
        info['bus_type'] = bus_type
    return info


def _expected_prompt(family, is_vhdl, strict=False):
    prompts = {
        'Wishbone': (wishbone_prompt_verilog, wishbone_prompt_vhdl),
        'AHB': (ahb_prompt_verilog, ahb_prompt_vhdl),
        'AXI': (axi_prompt_verilog, axi_prompt_vhdl),
    }
    verilog, vhdl = prompts[family]
    template = vhdl if is_vhdl else verilog
    if strict and family in ('AHB', 'AXI'):
        template = _strict_adapter_prompt(template, family)
    return template.format(
        processor_interface=PROCESSOR_INTERFACE,
        memory_interface='Single',
    )


class StrictBusTypeUnsupportedTests(unittest.TestCase):
    """strict_bus_type=True must reject unsupported inputs before any prompt."""

    def _assert_rejected(self, interface_info, expected_in_message=()):
        with mock.patch('core.interface_resolve.send_prompt') as send:
            with self.assertRaises(ValueError) as ctx:
                connect_interfaces(
                    interface_info,
                    PROCESSOR_INTERFACE,
                    strict_bus_type=True,
                )
            send.assert_not_called()
        message = str(ctx.exception)
        for fragment in expected_in_message:
            self.assertIn(fragment, message)
        return message

    def test_rejects_avalon(self):
        self._assert_rejected(_info('Avalon'), expected_in_message=("'Avalon'",))

    def test_rejects_custom(self):
        self._assert_rejected(_info('Custom'), expected_in_message=("'Custom'",))

    def test_rejects_axi4_lite_variant(self):
        # 'AXI4-Lite' is not the exact 'AXI' prompt family key.
        self._assert_rejected(
            _info('AXI4-Lite'), expected_in_message=("'AXI4-Lite'",)
        )

    def test_rejects_unknown_family(self):
        self._assert_rejected(
            _info('I2C'), expected_in_message=("'I2C'",)
        )

    def test_rejects_empty_bus_type(self):
        self._assert_rejected(_info(''), expected_in_message=("''",))

    def test_rejects_missing_bus_type(self):
        self._assert_rejected(_info(_Missing))

    def test_rejects_non_string_bus_type(self):
        for value in (None, 42, ['AXI'], {'bus': 'AXI'}):
            with self.subTest(bus_type=value):
                self._assert_rejected(
                    _info(value), expected_in_message=(repr(value),)
                )

    def test_rejects_missing_memory_interface(self):
        self._assert_rejected({'bus_type': 'AHB'})

    def test_rejects_non_dict_interface_info(self):
        self._assert_rejected([('bus_type', 'AHB')])

    def test_strict_bus_type_is_keyword_only(self):
        with mock.patch('core.interface_resolve.send_prompt') as send:
            with self.assertRaises(TypeError):
                # Positional strict_bus_type must not be accepted.
                connect_interfaces(
                    _info('Avalon'), PROCESSOR_INTERFACE, DEFAULT_MODEL, False,
                    True,
                )
            send.assert_not_called()


class StrictBusTypeSupportedFamilyTests(unittest.TestCase):
    """Exact families pick their own prompt, SV and VHDL, strict mode on."""

    def _assert_family_prompt(self, family, is_vhdl):
        with mock.patch(
            'core.interface_resolve.send_prompt', return_value=(1, OK_RESPONSE)
        ) as send:
            result = connect_interfaces(
                _info(family),
                PROCESSOR_INTERFACE,
                strict_bus_type=True,
                is_vhdl=is_vhdl,
            )
        send.assert_called_once_with(
            _expected_prompt(family, is_vhdl, strict=True), model=DEFAULT_MODEL
        )
        self.assertEqual(result, OK_CONNECTIONS)

        sent = send.call_args.args[0]
        if family in ('AHB', 'AXI'):
            self.assertTrue(sent.startswith(
                'Connect the processor to the declared '
                + ('AXI4-Lite' if family == 'AXI' else 'AHB') + ' adapter.'
            ))
            self.assertNotIn('"optional":', sent)
            self.assertNotIn('"required":', sent)
        if family == 'AXI':
            for unsupported in ('arburst', 'awburst', 'arlen', 'awlen', 'wlast', 'rlast'):
                self.assertNotIn(unsupported, sent.lower())

    def test_wishbone_uses_wishbone_prompt_verilog(self):
        self._assert_family_prompt('Wishbone', is_vhdl=False)

    def test_ahb_uses_ahb_prompt_verilog(self):
        self._assert_family_prompt('AHB', is_vhdl=False)

    def test_axi_uses_axi_prompt_verilog(self):
        self._assert_family_prompt('AXI', is_vhdl=False)

    def test_wishbone_uses_wishbone_prompt_vhdl(self):
        self._assert_family_prompt('Wishbone', is_vhdl=True)

    def test_ahb_uses_ahb_prompt_vhdl(self):
        self._assert_family_prompt('AHB', is_vhdl=True)

    def test_axi_uses_axi_prompt_vhdl(self):
        self._assert_family_prompt('AXI', is_vhdl=True)

    def test_strict_adapter_port_inventories_match_selected_sources(self):
        root = Path(__file__).resolve().parents[1]
        cases = (
            ('AHB', False, ahb_prompt_verilog, 'internal/ahblite_to_wishbone.sv'),
            ('AXI', False, axi_prompt_verilog, 'internal/axi4lite_to_wishbone.sv'),
            ('AHB', True, ahb_prompt_vhdl, 'internal/ahblite_to_wishbone.vhd'),
            ('AXI', True, axi_prompt_vhdl, 'internal/axi4lite_to_wishbone.vhd'),
        )
        for family, is_vhdl, template, source in cases:
            with self.subTest(family=family, is_vhdl=is_vhdl):
                declared = _strict_adapter_prompt(template, family).split(
                    'Adapter interface', 1)[1].split('Processor interface:', 1)[0]
                actual = (root / source).read_text()
                if is_vhdl:
                    pattern = r'(?mi)^\s*(\w+)\s*:\s*(?:in|out)\s+std_logic'
                    declared = declared.split('end entity', 1)[0]
                    actual = actual.split('end entity', 1)[0]
                else:
                    pattern = r'(?m)^\s*(?:input|output)\s+logic\s+(?:\[[^\]]+\]\s*)?(\w+)'
                    declared = declared.split(');', 1)[0]
                    actual = actual.split(');', 1)[0]
                self.assertEqual(set(re.findall(pattern, declared)),
                                 set(re.findall(pattern, actual)))


class LegacyFallbackPreservedTests(unittest.TestCase):
    """Omitting strict_bus_type keeps the historical routing byte-compatible."""

    def _assert_legacy_wishbone(self, bus_type, is_vhdl):
        with mock.patch(
            'core.interface_resolve.send_prompt', return_value=(1, OK_RESPONSE)
        ) as send:
            result = connect_interfaces(
                _info(bus_type), PROCESSOR_INTERFACE, is_vhdl=is_vhdl
            )
        send.assert_called_once_with(
            _expected_prompt('Wishbone', is_vhdl), model=DEFAULT_MODEL
        )
        self.assertEqual(result, OK_CONNECTIONS)

    def test_default_avalon_still_reaches_wishbone_prompt_verilog(self):
        self._assert_legacy_wishbone('Avalon', is_vhdl=False)

    def test_default_avalon_still_reaches_wishbone_prompt_vhdl(self):
        self._assert_legacy_wishbone('Avalon', is_vhdl=True)

    def test_default_custom_still_reaches_wishbone_prompt_verilog(self):
        self._assert_legacy_wishbone('Custom', is_vhdl=False)

    def test_default_custom_still_reaches_wishbone_prompt_vhdl(self):
        self._assert_legacy_wishbone('Custom', is_vhdl=True)

    def test_default_unknown_and_empty_still_reach_wishbone_prompt(self):
        for bus_type in ('I2C', ''):
            with self.subTest(bus_type=bus_type):
                self._assert_legacy_wishbone(bus_type, is_vhdl=False)

    def test_explicit_false_matches_omitted(self):
        with mock.patch(
            'core.interface_resolve.send_prompt', return_value=(1, OK_RESPONSE)
        ) as send:
            connect_interfaces(
                _info('Avalon'), PROCESSOR_INTERFACE, strict_bus_type=False
            )
        send.assert_called_once_with(
            _expected_prompt('Wishbone', is_vhdl=False), model=DEFAULT_MODEL
        )

    def test_legacy_recognized_ahb_axi_prompt_bytes_unchanged(self):
        for family in ('AHB', 'AXI'):
            for is_vhdl in (False, True):
                with self.subTest(family=family, is_vhdl=is_vhdl):
                    with mock.patch(
                        'core.interface_resolve.send_prompt',
                        return_value=(1, OK_RESPONSE),
                    ) as send:
                        connect_interfaces(_info(family), PROCESSOR_INTERFACE,
                                           is_vhdl=is_vhdl)
                    send.assert_called_once_with(
                        _expected_prompt(family, is_vhdl), model=DEFAULT_MODEL
                    )

    def test_legacy_positional_call_signature_unchanged(self):
        # main.py calls connect_interfaces(info, header, model, is_vhdl=...);
        # the legacy positional signature and default model must keep working.
        with mock.patch(
            'core.interface_resolve.send_prompt', return_value=(1, OK_RESPONSE)
        ) as send:
            connect_interfaces(
                _info('AXI'), PROCESSOR_INTERFACE, 'custom-model:latest',
                is_vhdl=True,
            )
        send.assert_called_once_with(
            _expected_prompt('AXI', is_vhdl=True), model='custom-model:latest'
        )


if __name__ == '__main__':
    unittest.main()
