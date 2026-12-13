"""Public promotion boundary for an explicitly pinned Verilog header."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from core import hdl_process  # noqa: E402
from core.preparation_isolation import selected_input_hashes  # noqa: E402


class IncludeClosureBoundaryTests(unittest.TestCase):
    def test_public_route_include_hash_promotion_boundary(self) -> None:
        control_candidate = None
        for explicit, drift in ((False, False), (False, True),
                                (True, False), (True, True)):
            with self.subTest(explicit=explicit, drift=drift), tempfile.TemporaryDirectory() as root_name:
                root = Path(root_name)
                config_dir = root / 'config'
                source_dir = root / 'source'
                include_dir = source_dir / 'include'
                output_dir = root / 'output'
                for directory in (config_dir, include_dir, output_dir):
                    directory.mkdir(parents=True)

                config = config_dir / 'chip.json'
                config_data = {
                    'files': ['chip.sv'], 'top_module': 'chip',
                    'include_dirs': ['include'],
                    'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                    'connections': {},
                }
                if explicit:
                    config_data['include_files'] = ['include/width.vh']
                config.write_text(json.dumps(config_data), encoding='utf-8')
                selected = source_dir / 'chip.sv'
                selected.write_bytes(
                    b'`include "width.vh"\nmodule chip(input wire [`CHIP_WIDTH-1:0] clk); endmodule\n'
                )
                header = include_dir / 'width.vh'
                header.write_bytes(b'`define CHIP_WIDTH 1\n')
                original_config = config.read_bytes()
                original_selected = selected.read_bytes()
                original_header = header.read_bytes()
                destination = output_dir / 'chip.sv'
                destination.write_bytes(b'known-good wrapper\n')
                known_good = destination.read_bytes()

                selected_hashes = selected_input_hashes(
                    config, json.loads(original_config), source_dir,
                )
                self.assertEqual(set(selected_hashes),
                                 {config, selected, header} if explicit else {config, selected})
                if explicit:
                    self.assertEqual(selected_hashes[header],
                                     hashlib.sha256(original_header).hexdigest())
                preprocessing_calls = []
                validation_calls = []
                candidates = []

                def preprocess(command, **kwargs):
                    # Execute process_verilog and its real discovery code, but
                    # replace only the external Verilator preprocessing process.
                    preprocessing_calls.append(list(command))
                    self.assertEqual(command[:2], ['verilator', '-E'])
                    self.assertIn(str(selected), command)
                    self.assertIn(f'-I{include_dir}', command)
                    self.assertEqual(selected.read_bytes(), original_selected)
                    self.assertEqual(header.read_bytes(), original_header)
                    return subprocess.CompletedProcess(
                        command, 0, stdout='module chip(input wire [0:0] clk); endmodule\n',
                        stderr='',
                    )

                def validate(_processor, files, include_flags, candidate_output, **_kwargs):
                    validation_calls.append(list(files))
                    self.assertEqual(files, [str(selected)])
                    self.assertIn(f'-I{include_dir}', include_flags)
                    self.assertEqual(header.read_bytes(), original_header)
                    candidate = Path(candidate_output) / 'chip.sv'
                    self.assertTrue(candidate.is_file())
                    candidates.append(candidate.read_bytes())
                    if drift:
                        header.write_bytes(b'`define CHIP_WIDTH 2\n')

                with mock.patch.object(hdl_process, 'BUILD_DIR', str(root / 'build')), \
                        mock.patch.object(hdl_process.subprocess, 'run', side_effect=preprocess), \
                        mock.patch.object(main, 'simulate_to_check', side_effect=validate):
                    if explicit and drift:
                        with self.assertRaisesRegex(RuntimeError,
                                                    'Canonical preparation input changed'):
                            main.build_wrapper(
                                config=str(config_dir), processor='chip', context=10,
                                model='unused', processor_path=str(source_dir), output=str(output_dir),
                                convert=False, format=False,
                            )
                    else:
                        main.build_wrapper(
                            config=str(config_dir), processor='chip', context=10,
                            model='unused', processor_path=str(source_dir), output=str(output_dir),
                            convert=False, format=False,
                        )

                self.assertEqual(len(preprocessing_calls), 1)
                self.assertEqual(validation_calls, [[str(selected)]])
                self.assertEqual(len(candidates), 1)
                self.assertEqual(config.read_bytes(), original_config)
                self.assertEqual(selected.read_bytes(), original_selected)
                if explicit and drift:
                    self.assertEqual(destination.read_bytes(), known_good)
                else:
                    self.assertEqual(destination.read_bytes(), candidates[0])
                    self.assertNotEqual(destination.read_bytes(), known_good)
                self.assertEqual(list(output_dir.iterdir()), [destination])
                self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])
                if drift:
                    self.assertNotEqual(
                        hashlib.sha256(header.read_bytes()).hexdigest(),
                        hashlib.sha256(original_header).hexdigest(),
                    )
                    if not explicit:
                        self.assertEqual(destination.read_bytes(), control_candidate)
                else:
                    self.assertEqual(header.read_bytes(), original_header)
                    if not explicit:
                        control_candidate = destination.read_bytes()

    def test_include_file_rejections_before_staging(self) -> None:
        with tempfile.TemporaryDirectory() as root_name:
            root = Path(root_name)
            source = root / 'source'
            source.mkdir()
            (source / 'chip.sv').write_bytes(b'module chip; endmodule\n')
            (source / 'width.vh').write_bytes(b'`define WIDTH 1\n')
            (source / 'folder').mkdir()
            os.mkfifo(source / 'pipe.vh')
            (source / 'link.vh').symlink_to('width.vh')
            (source / 'dirlink').symlink_to('folder', target_is_directory=True)
            config = root / 'chip.json'
            config.write_bytes(b'{}')
            cases = (
                None, 'width.vh', [1], [''], ['/tmp/width.vh'],
                ['../width.vh'], ['folder/../width.vh'], ['width.vh/'],
                ['width.vh', './width.vh'], ['width.vh', 'width.vh'],
                ['missing.vh'], ['folder'], ['pipe.vh'], ['link.vh'],
                ['dirlink/missing.vh'],
            )
            for value in cases:
                with self.subTest(value=value):
                    with self.assertRaisesRegex(RuntimeError, 'include_files'):
                        selected_input_hashes(
                            config, {'files': ['chip.sv'], 'include_files': value}, source,
                        )
            valid = selected_input_hashes(
                config, {'files': ['chip.sv'], 'include_files': ['width.vh']}, source,
            )
            self.assertEqual(set(valid), {config, source / 'chip.sv', source / 'width.vh'})

            config_dir = root / 'config'
            config_dir.mkdir()
            public_config = config_dir / 'chip.json'
            public_config.write_text(json.dumps({
                'files': ['chip.sv'], 'top_module': 'chip',
                'include_files': ['missing.vh'],
            }), encoding='utf-8')
            output = root / 'output'
            output.mkdir()
            known_good = output / 'chip.sv'
            known_good.write_bytes(b'known-good wrapper\n')
            with mock.patch.object(main.tempfile, 'TemporaryDirectory',
                                   side_effect=AssertionError('staging began')):
                with self.assertRaisesRegex(RuntimeError, 'include_files'):
                    main.build_wrapper(
                        config=str(config_dir), processor='chip', context=10,
                        model='unused', processor_path=str(source), output=str(output),
                        convert=False, format=False,
                    )
            self.assertEqual(known_good.read_bytes(), b'known-good wrapper\n')

    def test_public_promotion_rejects_same_bytes_header_symlink_swap(self) -> None:
        with tempfile.TemporaryDirectory() as root_name:
            root = Path(root_name)
            config_dir = root / 'config'
            source_dir = root / 'source'
            include_dir = source_dir / 'include'
            output_dir = root / 'output'
            for directory in (config_dir, include_dir, output_dir):
                directory.mkdir(parents=True)
            (config_dir / 'chip.json').write_text(json.dumps({
                'files': ['chip.sv'], 'top_module': 'chip',
                'include_dirs': ['include'],
                'include_files': ['include/width.vh'],
                'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                'connections': {},
            }), encoding='utf-8')
            selected = source_dir / 'chip.sv'
            selected.write_bytes(
                b'`include "width.vh"\nmodule chip(input wire [`CHIP_WIDTH-1:0] clk); endmodule\n'
            )
            header = include_dir / 'width.vh'
            original = b'`define CHIP_WIDTH 1\n'
            header.write_bytes(original)
            (include_dir / 'width-copy.vh').write_bytes(original)
            destination = output_dir / 'chip.sv'
            destination.write_bytes(b'known-good wrapper\n')

            def preprocess(command, **_kwargs):
                self.assertEqual(command[:2], ['verilator', '-E'])
                return subprocess.CompletedProcess(
                    command, 0, stdout='module chip(input wire [0:0] clk); endmodule\n',
                    stderr='',
                )

            def validate(*_args, **_kwargs):
                self.assertEqual(header.read_bytes(), original)
                header.unlink()
                header.symlink_to('width-copy.vh')
                self.assertEqual(header.read_bytes(), original)

            with mock.patch.object(hdl_process, 'BUILD_DIR', str(root / 'build')), \
                    mock.patch.object(hdl_process.subprocess, 'run', side_effect=preprocess), \
                    mock.patch.object(main, 'simulate_to_check', side_effect=validate):
                with self.assertRaisesRegex(RuntimeError,
                                            'Canonical preparation input changed'):
                    main.build_wrapper(
                        config=str(config_dir), processor='chip', context=10,
                        model='unused', processor_path=str(source_dir),
                        output=str(output_dir), convert=False, format=False,
                    )

            self.assertTrue(header.is_symlink())
            self.assertEqual(header.read_bytes(), original)
            self.assertEqual(destination.read_bytes(), b'known-good wrapper\n')
            self.assertEqual(list(output_dir.iterdir()), [destination])


if __name__ == '__main__':
    unittest.main()
