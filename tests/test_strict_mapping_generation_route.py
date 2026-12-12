"""Pure public-route checks for the optional SV controller mapping guard."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main as unittest_main, mock

import main


HEADER = "module stub_top(input logic clk, output logic req_o); endmodule"


class StrictMappingRouteTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="strict-mapping-route-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "config"
        self.config.mkdir()
        self.source = self.root / "source"
        self.source.mkdir()
        self.output = self.root / "output"

    def _write_config(self, mapping, *, vhdl=False, family="Wishbone"):
        filename = "core.vhd" if vhdl else "core.sv"
        source = self.source / filename
        source.write_text(
            "entity stub_top is end entity;\n" if vhdl else HEADER + "\n"
        )
        (self.config / "stub.json").write_text(json.dumps({
            "files": [filename],
            "top_module": "stub_top",
            "interface": {"bus_type": family, "memory_interface": "Single"},
            "connections": mapping,
        }))
        return source

    def _build(self, *, strict_mapping=False, vhdl=False):
        source = self.source / ("core.vhd" if vhdl else "core.sv")

        def write_candidate(processor, artifact, bus_type, second_memory,
                            output, assign_list, create_signals, is_vhdl=False):
            suffix = ".vhd" if is_vhdl else ".sv"
            Path(output, processor + suffix).write_text("candidate\n")

        with mock.patch.object(main, "run_config_pre_script") as prepare, \
             mock.patch.object(main, "process_verilog",
                               return_value=(HEADER, [], [], [str(source)])) as process, \
             mock.patch.object(main, "generate_wrapper", side_effect=write_candidate) as wrapper, \
             mock.patch.object(main, "simulate_to_check") as simulate, \
             mock.patch.object(main, "connect_interfaces") as connect:
            call = lambda: main.build_wrapper(
                config=str(self.config), processor="stub", context=10,
                model="unused", processor_path=str(self.source),
                output=str(self.output), convert=False, format=False,
                strict_mapping=strict_mapping,
            )
            if vhdl:
                with self.assertRaisesRegex(ValueError, "VHDL"):
                    call()
            else:
                call()
            connect.assert_not_called()
            if vhdl:
                prepare.assert_not_called()
                process.assert_not_called()
                wrapper.assert_not_called()
                simulate.assert_not_called()
            return wrapper, simulate

    def test_strict_unknown_port_fails_before_candidate_and_preserves_output(self):
        self._write_config({"core_cyc": "ghost_o"})
        self.output.mkdir()
        known_good = self.output / "stub.sv"
        known_good.write_text("known good\n")
        with mock.patch.object(main, "process_verilog",
                               return_value=(HEADER, [], [], [str(self.source / "core.sv")])), \
             mock.patch.object(main, "generate_wrapper") as wrapper, \
             mock.patch.object(main, "simulate_to_check") as simulate, \
             mock.patch.object(main, "connect_interfaces") as connect:
            with self.assertRaisesRegex(ValueError, "ghost_o") as raised:
                main.build_wrapper(
                    config=str(self.config), processor="stub", context=10,
                    model="unused", processor_path=str(self.source),
                    output=str(self.output), convert=False, format=False,
                    strict_mapping=True,
                )
        self.assertIn("core_cyc", str(raised.exception))
        self.assertEqual(known_good.read_text(), "known good\n")
        wrapper.assert_not_called()
        simulate.assert_not_called()
        connect.assert_not_called()

    def test_default_and_strict_valid_binding_promote_candidate(self):
        for strict_mapping, mapping in (
            (False, {"core_cyc": "ghost_o"}),
            (True, {"core_cyc": "req_o"}),
        ):
            with self.subTest(strict_mapping=strict_mapping):
                self._write_config(mapping)
                wrapper, simulate = self._build(strict_mapping=strict_mapping)
                wrapper.assert_called_once()
                simulate.assert_called_once()
                self.assertEqual((self.output / "stub.sv").read_text(),
                                 "candidate\n")

    def test_inapplicable_vhdl_and_overlay_fail_before_preparation(self):
        self._write_config({"core_cyc": "ghost_o"}, vhdl=True)
        self._build(strict_mapping=True, vhdl=True)
        with self.assertRaisesRegex(ValueError, "nonadapter"):
            main.build_wrapper(
                config=str(self.root / "missing-config"), processor="stub",
                context=10, model="unused", processor_path=str(self.source),
                output=str(self.output), convert=False, format=False,
                sv_overlay=str(self.root / "missing-overlay"),
                strict_mapping=True,
            )
        self.assertFalse(self.output.exists())

    def test_adapter_route_fails_before_instance_or_candidate(self):
        self._write_config({"core_cyc": "ghost_o"}, family="AHB")
        source = self.source / "core.sv"
        with mock.patch.object(main, "process_verilog",
                               return_value=(HEADER, [], [], [str(source)])), \
             mock.patch.object(main, "generate_instance") as instance, \
             mock.patch.object(main, "generate_wrapper") as wrapper, \
             mock.patch.object(main, "simulate_to_check") as simulate:
            with self.assertRaisesRegex(ValueError, "adapter-based"):
                main.build_wrapper(
                    config=str(self.config), processor="stub", context=10,
                    model="unused", processor_path=str(self.source),
                    output=str(self.output), convert=False, format=False,
                    strict_mapping=True,
                )
        instance.assert_not_called()
        wrapper.assert_not_called()
        simulate.assert_not_called()
        self.assertFalse((self.output / "stub.sv").exists())

    def test_cli_forwards_optin_and_rejects_validate_combination(self):
        argv = ["main.py", "-p", "stub", "-P", str(self.source),
                "--strict-mapping"]
        with mock.patch.object(sys, "argv", argv), \
             mock.patch.object(main, "build_wrapper") as build:
            main.main()
        self.assertTrue(build.call_args.kwargs["strict_mapping"])
        argv = ["main.py", "-p", "stub", "--validate", "--strict-mapping"]
        with mock.patch.object(sys, "argv", argv), \
             mock.patch.object(main, "build_wrapper") as build:
            with self.assertRaises(SystemExit) as raised:
                main.main()
        self.assertEqual(raised.exception.code, 2)
        build.assert_not_called()


if __name__ == "__main__":
    unittest_main()
