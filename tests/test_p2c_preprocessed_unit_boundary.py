"""Pure public-route check of generated preprocessed validation-unit drift."""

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


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PreprocessedUnitBoundaryTests(unittest.TestCase):
    def test_generated_unit_must_survive_validation_unchanged(self) -> None:
        processed_before = b'module chip(input clk); endmodule\n'
        processed_after = b'module chip(input clk); wire changed; endmodule\n'
        candidate_bytes = b'synthetic staged wrapper\n'
        known_good = b'known-good wrapper\n'
        for change in ('unchanged', 'mutated', 'removed', 'symlink'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as root_name:
                root = Path(root_name)
                config_dir = root / 'config'
                source_dir = root / 'source'
                output_dir = root / 'output'
                build_dir = root / 'build'
                for directory in (config_dir, source_dir, output_dir, build_dir):
                    directory.mkdir()

                config = config_dir / 'chip.json'
                config.write_text(json.dumps({
                    'files': ['chip.sv'], 'top_module': 'chip',
                    'simulation_use_preprocessed': True,
                    'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                    'connections': {},
                }), encoding='utf-8')
                selected = source_dir / 'chip.sv'
                selected.write_bytes(b'module chip(input clk); endmodule\n')
                canonical_bytes = {path: path.read_bytes() for path in (config, selected)}
                self.assertEqual(set(selected_input_hashes(
                    config, json.loads(canonical_bytes[config]), source_dir,
                )), {config, selected})

                destination = output_dir / 'chip.sv'
                destination.write_bytes(known_good)
                generated = build_dir / 'chip_processed.sv'
                self.assertFalse(generated.exists())
                validation_files = []
                validation_digests = []
                candidates_at_validation = []

                def preprocess(processor, top, files, _includes, _flags, source_root, **_kwargs):
                    self.assertEqual((processor, top, files, source_root),
                                     ('chip', 'chip', ['chip.sv'], str(source_dir)))
                    generated.write_bytes(processed_before)
                    return (selected.read_text(), [], [], [str(selected)])

                def render(processor, _instance, _bus, _second_memory, output,
                           _assign_list, _create_signals, **_kwargs):
                    self.assertEqual(processor, 'chip')
                    Path(output, 'chip.sv').write_bytes(candidate_bytes)

                def validate(processor, files, _flags, output, **_kwargs):
                    self.assertEqual(processor, 'chip')
                    validation_files.append(list(files))
                    validation_digests.append(digest(generated.read_bytes()))
                    candidates_at_validation.append(Path(output, 'chip.sv').read_bytes())
                    if change == 'mutated':
                        generated.write_bytes(processed_after)
                    elif change == 'removed':
                        generated.unlink()
                    elif change == 'symlink':
                        generated.unlink()
                        generated.symlink_to(selected)

                with mock.patch.object(main, 'BUILD_DIR', str(build_dir)), \
                        mock.patch.object(main, 'process_verilog', side_effect=preprocess), \
                        mock.patch.object(main, 'generate_instance', return_value=('', [], [])), \
                        mock.patch.object(main, 'generate_wrapper', side_effect=render), \
                        mock.patch.object(main, 'simulate_to_check', side_effect=validate), \
                        mock.patch.object(main, '_build_wrapper', wraps=main._build_wrapper) as build:
                    if change == 'unchanged':
                        main.build_wrapper(
                            config=str(config_dir), processor='chip', context=10,
                            model='unused', processor_path=str(source_dir), output=str(output_dir),
                            convert=False, format=False,
                        )
                    else:
                        with self.assertRaisesRegex(RuntimeError, 'Resolved validation RTL source'):
                            main.build_wrapper(
                                config=str(config_dir), processor='chip', context=10,
                                model='unused', processor_path=str(source_dir), output=str(output_dir),
                                convert=False, format=False,
                            )

                self.assertEqual(build.call_count, 1)
                self.assertEqual(build.call_args.kwargs['resolved_source_hashes'],
                                 {generated: digest(processed_before)})
                self.assertEqual(build.call_args.kwargs['generated_validation_sources'], {generated})
                self.assertEqual(validation_files, [[str(generated)]])
                self.assertEqual(validation_digests, [digest(processed_before)])
                self.assertEqual(candidates_at_validation, [candidate_bytes])
                if change in ('unchanged', 'mutated'):
                    self.assertEqual(digest(generated.read_bytes()),
                                     digest(processed_after if change == 'mutated' else processed_before))
                elif change == 'removed':
                    self.assertFalse(generated.exists())
                else:
                    self.assertTrue(generated.is_symlink())
                self.assertEqual(destination.read_bytes(),
                                 candidate_bytes if change == 'unchanged' else known_good)
                self.assertEqual({path: path.read_bytes() for path in canonical_bytes},
                                 canonical_bytes)
                self.assertEqual(set(source_dir.iterdir()), {selected})
                self.assertEqual(set(config_dir.iterdir()), {config})
                self.assertEqual(set(output_dir.iterdir()), {destination})
                self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])
                if change == 'mutated':
                    self.assertNotEqual(digest(generated.read_bytes()), validation_digests[0])

    def test_missing_or_nonregular_generated_unit_fails_before_validation(self) -> None:
        for kind in ('missing', 'directory', 'symlink'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as root_name:
                root = Path(root_name)
                for name in ('config', 'source', 'output', 'build'):
                    (root / name).mkdir()
                (root / 'config' / 'chip.json').write_text(json.dumps({
                    'files': ['chip.sv'], 'top_module': 'chip',
                    'simulation_use_preprocessed': True,
                    'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                    'connections': {},
                }), encoding='utf-8')
                selected = root / 'source' / 'chip.sv'
                selected.write_bytes(b'module chip; endmodule\n')
                destination = root / 'output' / 'chip.sv'
                destination.write_bytes(b'known-good wrapper\n')
                generated = root / 'build' / 'chip_processed.sv'

                def preprocess(*_args, **_kwargs):
                    if kind == 'directory':
                        generated.mkdir()
                    elif kind == 'symlink':
                        generated.symlink_to(selected)
                    return (selected.read_text(), [], [], [str(selected)])

                with mock.patch.object(main, 'BUILD_DIR', str(root / 'build')), \
                        mock.patch.object(main, 'process_verilog', side_effect=preprocess), \
                        mock.patch.object(main, 'simulate_to_check') as validate, \
                        mock.patch.object(main, 'generate_instance') as render:
                    with self.assertRaisesRegex(RuntimeError, 'Resolved validation RTL source'):
                        main.build_wrapper(
                            config=str(root / 'config'), processor='chip', context=10,
                            model='unused', processor_path=str(root / 'source'),
                            output=str(root / 'output'), convert=False, format=False,
                        )
                validate.assert_not_called()
                render.assert_not_called()
                self.assertEqual(destination.read_bytes(), b'known-good wrapper\n')


if __name__ == '__main__':
    unittest.main()
