"""Executable library and generic gates for the pinned neorv32 source set."""

import hashlib
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import main
from core import hdl_process
from core.hdl_process import validate_wrapper_simulation


BASELINE = Path(__file__).resolve().parents[1] / 'docs' / 'legacy-wrapper-effective-input-baseline.json'


class PinnedNeorv32LibraryGateTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ghdl'), 'GHDL is unavailable')
    def test_effective_work_library_then_missing_cpu_generic_actuals(self):
        pinned = json.loads(BASELINE.read_text(encoding='utf-8'))['configs']['neorv32']
        config_path = Path(pinned['config_path'])
        source_root = Path(pinned['source_root'])
        self.assertEqual(
            hashlib.sha256(config_path.read_bytes()).hexdigest(),
            pinned['config_sha256'],
        )
        revision = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=source_root, capture_output=True,
            text=True, timeout=10, check=True,
        ).stdout.strip()
        self.assertEqual(revision, pinned['source_git_revision'])
        selected = [str(source_root / path) for path in pinned['wrapper_selected_rtl']]
        self.assertEqual(len(selected), 20)
        self.assertEqual(pinned['vhdl_work_library_declared'], 'neorv32')
        self.assertIsNone(pinned['vhdl_generic_map'])

        with TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'output'
            # The pinned config omits connections and would otherwise call a
            # model. This empty map isolates compiler library/generic gates;
            # it does not establish bus wiring or behavior.
            with mock.patch.object(main, 'connect_interfaces', return_value={}), \
                    mock.patch.object(main, 'simulate_to_check') as simulation:
                main._build_wrapper(
                    str(config_path.parent), 'neorv32', 10, 'unused',
                    str(source_root), str(output), False, False,
                )

            simulation.assert_called_once()
            args, kwargs = simulation.call_args
            self.assertEqual(args[1], selected)
            self.assertEqual(kwargs, {
                'second_memory': True, 'is_vhdl': True, 'extra_flags': [],
                'vhdl_work_library': 'neorv32',
            })
            wrapper = output / 'neorv32.vhd'
            self.assertTrue(wrapper.is_file())

            def compile_with(work_library, build_name):
                return validate_wrapper_simulation(
                    'neorv32', selected, args[2], wrapper_path=wrapper,
                    build_dir=root / build_name, second_memory=True,
                    is_vhdl=True, timeout=15,
                    vhdl_work_library=work_library,
                )

            legacy = compile_with(None, 'legacy_work')
            self.assertEqual((legacy['status'], legacy['stage']),
                             ('compile_error', 'compile'))
            self.assertIn('cannot find resource library "neorv32"', legacy['reason'])
            self.assertIn('--work=work', legacy['command'])

            with mock.patch.object(main, 'connect_interfaces', return_value={}), \
                    mock.patch.object(hdl_process, 'BUILD_DIR', root / 'effective_build'), \
                    mock.patch.object(hdl_process, '_run_capture',
                                      wraps=hdl_process._run_capture) as capture, \
                    mock.patch.object(hdl_process.logger, 'error'):
                with self.assertRaises(subprocess.CalledProcessError) as raised:
                    main._build_wrapper(
                        str(config_path.parent), 'neorv32', 10, 'unused',
                        str(source_root), str(output), False, False,
                    )
            commands = [call.args[0] for call in capture.call_args_list]
            self.assertEqual(len(commands), 3)
            self.assertEqual(commands[0][-20:], selected)
            self.assertIn('--work=neorv32', commands[0])
            self.assertIn('--work=work', commands[1])
            self.assertEqual(commands[2][1], '-m')
            self.assertNotIn('cannot find resource library "neorv32"',
                             raised.exception.stderr)
            self.assertIn('no actual for constant interface "NUM_HW_TRIGGERS"',
                          raised.exception.stderr)
            self.assertEqual(
                hashlib.sha256(config_path.read_bytes()).hexdigest(),
                pinned['config_sha256'],
            )


if __name__ == '__main__':
    unittest.main()
