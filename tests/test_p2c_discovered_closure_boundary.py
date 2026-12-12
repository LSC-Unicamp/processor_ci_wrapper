"""Adversarial public-route check for a discovered dependency's byte drift."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from core.preparation_isolation import selected_input_hashes  # noqa: E402


class DiscoveredClosureBoundaryTests(unittest.TestCase):
    def test_legacy_public_route_rejects_discovered_dependency_drift(self) -> None:
        control_candidate = None
        for drift in (False, True):
            with self.subTest(drift=drift), tempfile.TemporaryDirectory() as root_name:
                root = Path(root_name)
                config_dir = root / 'config'
                source_dir = root / 'source'
                output_dir = root / 'output'
                for directory in (config_dir, source_dir, output_dir):
                    directory.mkdir()

                config = config_dir / 'chip.json'
                config.write_text(json.dumps({
                    'files': ['chip.sv'], 'top_module': 'chip',
                    'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                    'connections': {},
                }), encoding='utf-8')
                selected = source_dir / 'chip.sv'
                selected.write_bytes(b'module chip(input clk); helper u_helper(); endmodule\n')
                discovered = source_dir / 'helper.sv'
                discovered.write_bytes(b'module helper; endmodule\n')
                original_config = config.read_bytes()
                original_selected = selected.read_bytes()
                original_discovered = discovered.read_bytes()
                original_discovered_hash = hashlib.sha256(original_discovered).hexdigest()
                selected_hashes = selected_input_hashes(
                    config, json.loads(original_config), source_dir,
                )
                self.assertEqual(set(selected_hashes), {config, selected})
                self.assertNotIn(discovered, selected_hashes)
                destination = output_dir / 'chip.sv'
                destination.write_bytes(b'known-good wrapper\n')
                known_good = destination.read_bytes()
                validation_calls = []
                candidate_at_validation = []

                def process_hdl(_processor, _top, _files, _includes, _flags, _root, **_kwargs):
                    # Synthetic HDL discovery boundary: selected top plus a distinct
                    # source absent from authored files and sim_files.
                    self.assertEqual(_files, ['chip.sv'])
                    return (original_selected.decode(), [], [], [str(selected), str(discovered)])

                def validate(_processor, files, _flags, candidate_output, **_kwargs):
                    validation_calls.append(list(files))
                    self.assertEqual(set(files), {str(selected), str(discovered)})
                    candidate = Path(candidate_output) / 'chip.sv'
                    self.assertTrue(candidate.is_file())
                    candidate_at_validation.append(candidate.read_bytes())
                    self.assertEqual(discovered.read_bytes(), original_discovered)
                    if drift:
                        discovered.write_bytes(b'module helper; wire changed; endmodule\n')

                with mock.patch.object(main, 'process_verilog', side_effect=process_hdl), \
                        mock.patch.object(main, 'simulate_to_check', side_effect=validate):
                    def build() -> None:
                        main.build_wrapper(
                            config=str(config_dir), processor='chip', context=10,
                            model='unused', processor_path=str(source_dir), output=str(output_dir),
                            convert=False, format=False,
                        )

                    if drift:
                        with self.assertRaisesRegex(RuntimeError, 'Resolved validation RTL source changed'):
                            build()
                    else:
                        build()

                self.assertEqual(len(validation_calls), 1)
                self.assertEqual(len(candidate_at_validation), 1)
                self.assertEqual(config.read_bytes(), original_config)
                self.assertEqual(selected.read_bytes(), original_selected)
                if drift:
                    self.assertEqual(destination.read_bytes(), known_good)
                else:
                    self.assertEqual(destination.read_bytes(), candidate_at_validation[0])
                    self.assertNotEqual(destination.read_bytes(), known_good)
                self.assertEqual(list(output_dir.iterdir()), [destination])
                self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])
                actual_discovered_hash = hashlib.sha256(discovered.read_bytes()).hexdigest()
                if drift:
                    self.assertNotEqual(actual_discovered_hash, original_discovered_hash)
                    self.assertNotEqual(destination.read_bytes(), control_candidate)
                else:
                    self.assertEqual(actual_discovered_hash, original_discovered_hash)
                    control_candidate = destination.read_bytes()


if __name__ == '__main__':
    unittest.main()
