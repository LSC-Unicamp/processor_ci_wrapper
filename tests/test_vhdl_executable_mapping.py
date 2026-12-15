"""Executable evidence for a generated VHDL core generic map."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import main
from core.hdl_process import validate_wrapper_simulation


class VhdlExecutableMappingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ghdl'), 'GHDL is unavailable')
    def test_ordered_library_entries_reach_real_ghdl_harness(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, config, output = (root / name for name in ('src', 'config', 'output'))
            for path in (source, config, output):
                path.mkdir()
            (source / 'pkg.vhd').write_text(
                'package config_pkg is constant EXPECTED : integer := 16; end package;\n',
                encoding='utf-8',
            )
            (source / 'legacy.vhd').write_text(
                'package legacy_pkg is end package;\n', encoding='utf-8',
            )
            (source / 'null.vhd').write_text(
                'package null_pkg is end package;\n', encoding='utf-8',
            )
            (source / 'core.vhd').write_text(
                'library ieee; use ieee.std_logic_1164.all;\n'
                'library grlib; use grlib.config_pkg.all;\n'
                'entity generic_cpu is port (clk_i : in std_logic; rst_i : in std_logic); end;\n'
                'architecture rtl of generic_cpu is begin\n'
                '  assert EXPECTED = 16 report "wrong library binding" severity failure;\n'
                'end architecture;\n', encoding='utf-8',
            )
            authored = config / 'generic_cpu.json'
            authored.write_text(json.dumps({
                'top_module': 'generic_cpu',
                'files': [{'file': 'pkg.vhd', 'library': 'grlib'},
                          'legacy.vhd', {'file': 'null.vhd', 'library': None},
                          {'file': 'core.vhd', 'library': 'gaisler'}],
                'work_library': 'gaisler',
                'language_version': '93c',
                'interface': {'bus_type': 'Custom', 'memory_interface': 'Single'},
                'connections': {},
            }), encoding='utf-8')
            before = authored.read_bytes()
            with mock.patch.object(main, 'simulate_to_check') as simulation:
                main._build_wrapper(
                    str(config), 'generic_cpu', 10, 'unused', str(source),
                    str(output), False, False,
                )
            self.assertEqual(authored.read_bytes(), before)
            selected = [str(source / name) for name in
                        ('pkg.vhd', 'legacy.vhd', 'null.vhd', 'core.vhd')]
            self.assertEqual(simulation.call_args.args[1], selected)
            self.assertEqual(simulation.call_args.kwargs['vhdl_source_libraries'],
                             ['grlib', None, None, 'gaisler'])
            self.assertEqual(simulation.call_args.kwargs['vhdl_standard'], '93c')
            wrapper = output / 'generic_cpu.vhd'
            self.assertIn('entity gaisler.generic_cpu', wrapper.read_text())
            result = validate_wrapper_simulation(
                'generic_cpu', selected, [], wrapper_path=wrapper,
                build_dir=root / 'build', is_vhdl=True, simulation_cycles=10,
                vhdl_work_library='gaisler',
                vhdl_source_libraries=['grlib', None, None, 'gaisler'],
                vhdl_standard='93c',
            )
            # The synthetic CPU emits no signature; reaching the testbench's
            # runtime timeout proves both ordered library imports elaborated.
            self.assertEqual(result['status'], 'runtime_error', result['reason'])
            self.assertEqual(result['stage'], 'runtime')
            self.assertIn('Timeout waiting for expected output', result['reason'])
            self.assertNotIn('wrong library binding', result['reason'])
            self.assertTrue((root / 'build' / 'grlib-obj93.cf').is_file())
            self.assertTrue((root / 'build' / 'gaisler-obj93.cf').is_file())

    @unittest.skipUnless(shutil.which('ghdl'), 'GHDL is unavailable')
    def test_generated_wrapper_binds_later_generic_across_libraries(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'src'
            config = root / 'config'
            output = root / 'output'
            for path in (source, config, output):
                path.mkdir()

            core = source / 'core.vhd'
            core.write_text(
                'library ieee;\n'
                'use ieee.std_logic_1164.all;\n'
                'entity generic_cpu is\n'
                '  generic (\n'
                '    WIDTH : natural := 8;\n'
                '    VENDOR_ID : std_logic_vector(31 downto 0) := (others => \'0\');\n'
                '    ENABLE : boolean := false\n'
                '  );\n'
                '  port (clk_i : in std_logic; rst_i : in std_logic);\n'
                'end entity;\n'
                'architecture rtl of generic_cpu is\n'
                'begin\n'
                '  process\n'
                '  begin\n'
                '    assert WIDTH = 16 and ENABLE\n'
                '      report "generic binding wrong" severity failure;\n'
                '    report "GENERIC_BINDING_OK" severity note;\n'
                '    wait;\n'
                '  end process;\n'
                'end architecture;\n',
                encoding='utf-8',
            )
            authored = config / 'generic_cpu.json'
            authored.write_text(json.dumps({
                'top_module': 'generic_cpu',
                'files': ['core.vhd'],
                'generic_map': {'WIDTH': 16, 'ENABLE': True},
                'work_library': 'fixture_lib',
                'interface': {'bus_type': 'Custom', 'memory_interface': 'Single'},
                'connections': {},
            }), encoding='utf-8')
            authored_bytes = authored.read_bytes()

            with mock.patch.object(main, 'simulate_to_check') as simulation:
                main._build_wrapper(
                    str(config), 'generic_cpu', 10, 'unused', str(source),
                    str(output), False, False,
                )

            self.assertEqual(authored.read_bytes(), authored_bytes)
            simulation.assert_called_once()
            self.assertEqual(simulation.call_args.args[1], [str(core)])
            self.assertEqual(simulation.call_args.kwargs['vhdl_work_library'],
                             'fixture_lib')
            wrapper = output / 'generic_cpu.vhd'
            rendered = wrapper.read_text(encoding='utf-8')
            self.assertIn('ENABLE => true', rendered)
            self.assertIn('u_processor : entity fixture_lib.generic_cpu', rendered)

            def run_wrapper(wrapper_path: Path, build_dir: Path):
                build_dir.mkdir()
                common = ['--std=08', f'--workdir={build_dir}', f'-P{build_dir}']
                commands = [
                    ['ghdl', '-i', '--work=fixture_lib', *common, str(core)],
                    ['ghdl', '-i', '--work=work', *common, str(wrapper_path)],
                    ['ghdl', '-m', '--work=work', *common, 'processorci_top'],
                    ['ghdl', '-r', '--work=work', *common,
                     'processorci_top', '--stop-time=1ns'],
                ]
                results = []
                for command in commands:
                    result = subprocess.run(
                        command, cwd=root, capture_output=True, text=True,
                        timeout=10, check=False,
                    )
                    results.append(result)
                    if result.returncode:
                        break
                return results

            positive = run_wrapper(wrapper, root / 'positive_work')
            self.assertEqual([result.returncode for result in positive], [0, 0, 0, 0],
                             [result.stderr for result in positive])
            self.assertIn('GENERIC_BINDING_OK', positive[-1].stdout)
            self.assertNotIn('not bound', '\n'.join(result.stderr for result in positive))

            broken_wrapper = root / 'broken_generic.vhd'
            broken_wrapper.write_text(
                rendered.replace('ENABLE => true', 'ENABLE => false', 1),
                encoding='utf-8',
            )
            negative = run_wrapper(broken_wrapper, root / 'negative_work')
            self.assertEqual([result.returncode for result in negative[:3]], [0, 0, 0])
            self.assertNotEqual(negative[-1].returncode, 0)
            self.assertIn('generic binding wrong', negative[-1].stdout)


if __name__ == '__main__':
    unittest.main()
