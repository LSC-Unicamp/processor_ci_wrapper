"""Public legacy promotion boundary for a distinct included Verilog header."""

from __future__ import annotations

import hashlib
import json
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
    def test_legacy_public_route_accepts_distinct_include_drift(self) -> None:
        control_candidate = None
        for drift in (False, True):
            with self.subTest(drift=drift), tempfile.TemporaryDirectory() as root_name:
                root = Path(root_name)
                config_dir = root / 'config'
                source_dir = root / 'source'
                include_dir = source_dir / 'include'
                output_dir = root / 'output'
                for directory in (config_dir, include_dir, output_dir):
                    directory.mkdir(parents=True)

                config = config_dir / 'chip.json'
                config.write_text(json.dumps({
                    'files': ['chip.sv'], 'top_module': 'chip',
                    'include_dirs': ['include'],
                    'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                    'connections': {},
                }), encoding='utf-8')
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
                self.assertEqual(set(selected_hashes), {config, selected})
                self.assertNotIn(header, selected_hashes)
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
                self.assertEqual(destination.read_bytes(), candidates[0])
                self.assertNotEqual(destination.read_bytes(), known_good)
                self.assertEqual(list(output_dir.iterdir()), [destination])
                self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])
                if drift:
                    self.assertNotEqual(
                        hashlib.sha256(header.read_bytes()).hexdigest(),
                        hashlib.sha256(original_header).hexdigest(),
                    )
                    self.assertEqual(destination.read_bytes(), control_candidate)
                else:
                    self.assertEqual(header.read_bytes(), original_header)
                    control_candidate = destination.read_bytes()


if __name__ == '__main__':
    unittest.main()
