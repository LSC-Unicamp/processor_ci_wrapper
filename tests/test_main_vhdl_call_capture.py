"""Read-only capture of one final main.py validation call boundary."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import main
from core import INTERNAL_DIR
from core import hdl_process


class MainVhdlCallCaptureTests(unittest.TestCase):
    def test_neorv32_library_reaches_validation_arguments(self):
        config_path = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/neorv32.json')
        config = json.loads(config_path.read_text())
        source_root = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32')
        selected = [str(source_root / item) for item in config['files']]
        before = config_path.read_bytes()

        with mock.patch.object(main, 'run_config_pre_script'), \
                mock.patch.object(main, 'process_vhdl',
                                  return_value=('entity header', selected, [], selected)), \
                mock.patch.object(main, 'connect_interfaces', return_value={}), \
                mock.patch.object(main, 'generate_instance_vhdl',
                                  return_value=('instance', [], [], [], [])), \
                mock.patch.object(main, 'generate_wrapper'), \
                mock.patch.object(main, 'simulate_to_check') as simulation:
            main._build_wrapper(
                config=str(config_path.parent), processor='neorv32', context=10,
                model='unused', processor_path=str(source_root), output='outputs',
                convert=False, format=False,
            )

        self.assertEqual(config_path.read_bytes(), before)
        simulation.assert_called_once()
        args, kwargs = simulation.call_args
        self.assertEqual(args[:3], ('neorv32', selected, []))
        self.assertEqual(kwargs, {
            'second_memory': True, 'is_vhdl': True, 'extra_flags': [],
            'vhdl_work_library': 'neorv32',
        })
        self.assertEqual(config['work_library'], 'neorv32')
        self.assertNotIn('vhdl_generics', kwargs)

    def test_neorv32_split_library_ghdl_argv_after_main_call(self):
        config_path = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/neorv32.json')
        config = json.loads(config_path.read_text())
        source_root = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32')
        selected = [str(source_root / item) for item in config['files']]
        before = config_path.read_bytes()
        commands = []

        def capture(cmd, cwd, env=None, timeout=None):
            commands.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 0, 'Expected output reached', '')

        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            output = temp / 'outputs'
            output.mkdir()
            build = temp / 'build'
            wrapper = output / 'neorv32.vhd'

            def write_wrapper(*args, **kwargs):
                wrapper.write_text('-- generated wrapper placeholder\n')

            with mock.patch.object(main, 'run_config_pre_script'), \
                    mock.patch.object(main, 'process_vhdl',
                                      return_value=('entity header', selected, [], selected)), \
                    mock.patch.object(main, 'connect_interfaces', return_value={}), \
                    mock.patch.object(main, 'generate_instance_vhdl',
                                      return_value=('instance', [], [], [], [])), \
                    mock.patch.object(main, 'generate_wrapper', side_effect=write_wrapper), \
                    mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
                    mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
                main._build_wrapper(
                    config=str(config_path.parent), processor='neorv32', context=10,
                    model='unused', processor_path=str(source_root), output=str(output),
                    convert=False, format=False,
                )

            source_prefix = ['ghdl', '-i', '--std=08', '--work=neorv32',
                             f'--workdir={build}', f'-P{build}']
            harness_prefix = ['ghdl', '-i', '--std=08', '--work=work',
                              f'--workdir={build}', f'-P{build}']
            self.assertEqual(commands, [
                source_prefix + selected,
                harness_prefix + [
                    str(wrapper), str(Path(INTERNAL_DIR) / 'memory.vhd'),
                    str(build / 'verification_top.vhd'),
                    str(build / 'verification_tb.vhd'),
                ],
                ['ghdl', '-m', '--std=08', '--work=work',
                 f'--workdir={build}', f'-P{build}', 'verification_tb'],
                ['ghdl', '-r', '--std=08', '--work=work',
                 f'--workdir={build}', f'-P{build}', 'verification_tb',
                 f'--vcd={build / "build" / "top.vcd"}'],
            ])

        self.assertEqual(config_path.read_bytes(), before)
        self.assertEqual(config['work_library'], 'neorv32')

    def test_generic_cpu_vhdl_generics_flow_to_ghdl_argv(self):
        """A generic-bearing VHDL source flows through real main.py preparation
        into the generated wrapper and the final mocked GHDL argv boundary."""
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            src = temp / 'src'
            src.mkdir()
            config_dir = temp / 'config'
            config_dir.mkdir()
            output = temp / 'outputs'
            build = temp / 'build'

            (src / 'core.vhd').write_text(
                'library ieee;\n'
                'use ieee.std_logic_1164.all;\n'
                '\n'
                'entity generic_cpu is\n'
                '  generic (WIDTH : integer := 8; ENABLE : boolean := false);\n'
                '  port (clk_i : in std_logic; rst_i : in std_logic;\n'
                '          data_i : in std_logic_vector(7 downto 0));\n'
                'end entity;\n',
                encoding='utf-8',
            )
            config_path = config_dir / 'generic_cpu.json'
            config_path.write_text(json.dumps({
                'top_module': 'generic_cpu',
                'files': ['core.vhd'],
                'generic_map': {'WIDTH': 16, 'ENABLE': True},
                'work_library': 'fixture_lib',
                'extra_flags': ['-frelaxed-rules'],
                'interface': {'bus_type': 'Custom', 'memory_interface': 'Single'},
                'connections': {},
            }), encoding='utf-8')
            before = config_path.read_bytes()
            commands = []

            def capture(cmd, cwd, env=None, timeout=None):
                commands.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, 'Expected output reached', '')

            with mock.patch.object(main, 'run_config_pre_script'), \
                    mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
                    mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
                main._build_wrapper(
                    config=str(config_dir), processor='generic_cpu', context=10,
                    model='unused', processor_path=str(src), output=str(output),
                    convert=False, format=False,
                )

            wrapper = output / 'generic_cpu.vhd'
            wrapper_text = wrapper.read_text(encoding='utf-8')
            self.assertIn('library fixture_lib;', wrapper_text)
            self.assertNotIn('component generic_cpu is', wrapper_text)
            instance = wrapper_text.split(
                'u_processor : entity fixture_lib.generic_cpu', 1
            )[1].split('port map', 1)[0]
            self.assertIn('generic map (', instance)
            self.assertIn('WIDTH => 16', instance)
            self.assertIn('ENABLE => true', instance)

            harness = (build / 'verification_top.vhd').read_text(encoding='utf-8')
            ptop = harness.split('ptop : entity work.processorci_top', 1)[1].split('port map', 1)[0]
            self.assertNotIn('generic map', ptop)

            source_prefix = ['ghdl', '-i', '--std=08', '--work=fixture_lib',
                             f'--workdir={build}', f'-P{build}', '-frelaxed-rules']
            harness_prefix = ['ghdl', '-i', '--std=08', '--work=work',
                              f'--workdir={build}', f'-P{build}', '-frelaxed-rules']
            self.assertEqual(commands, [
                source_prefix + [str(src / 'core.vhd')],
                harness_prefix + [str(wrapper), str(Path(INTERNAL_DIR) / 'memory.vhd'),
                                  str(build / 'verification_top.vhd'),
                                  str(build / 'verification_tb.vhd')],
                ['ghdl', '-m', '--std=08', '--work=work',
                 f'--workdir={build}', f'-P{build}', '-frelaxed-rules',
                 'verification_tb'],
                ['ghdl', '-r', '--std=08', '--work=work',
                 f'--workdir={build}', f'-P{build}', '-frelaxed-rules',
                 'verification_tb', f'--vcd={build / "build" / "top.vcd"}'],
            ])
            self.assertEqual(config_path.read_bytes(), before)
