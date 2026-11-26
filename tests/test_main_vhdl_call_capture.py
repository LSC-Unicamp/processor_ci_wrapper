"""Read-only capture of one final main.py validation call boundary."""

import json
import unittest
from pathlib import Path
from unittest import mock

import main


class MainVhdlCallCaptureTests(unittest.TestCase):
    def test_neorv32_legacy_validation_arguments(self):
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
        })
        self.assertEqual(config['work_library'], 'neorv32')
        self.assertNotIn('vhdl_work_library', kwargs)
        self.assertNotIn('vhdl_generics', kwargs)
