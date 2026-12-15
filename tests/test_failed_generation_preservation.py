"""Public generation preserves a known-good wrapper until validation succeeds."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402


class FailedGenerationPreservationTests(unittest.TestCase):
    def test_failed_simulation_preserves_inputs_then_success_promotes_rendered_wrapper(self) -> None:
        with tempfile.TemporaryDirectory() as root_name:
            root = Path(root_name)
            config_dir = root / 'config'
            source_dir = root / 'source'
            output_dir = root / 'output'
            config_dir.mkdir()
            source_dir.mkdir()
            output_dir.mkdir()
            config = config_dir / 'chip.json'
            config.write_text(json.dumps({'files': ['chip.sv'], 'top_module': 'chip'}), encoding='utf-8')
            source = source_dir / 'chip.sv'
            source.write_bytes(b'module chip; endmodule\n')
            wrapper = output_dir / 'chip.sv'
            wrapper.write_bytes(b'known-good wrapper\n')
            original = (config.read_bytes(), source.read_bytes(), wrapper.read_bytes())
            rendered = []

            def simulate(_processor, _files, _flags, candidate_output, **_kwargs):
                candidate = Path(candidate_output) / 'chip.sv'
                self.assertTrue(candidate.is_file())
                self.assertNotEqual(candidate.read_bytes(), original[2])
                rendered.append(candidate.read_bytes())
                if len(rendered) == 1:
                    raise RuntimeError('injected simulation failure')

            def run() -> None:
                main.build_wrapper(
                    config=str(config_dir), processor='chip', context=10,
                    model='unused', processor_path=str(source_dir), output=str(output_dir),
                    convert=False, format=False,
                )

            with mock.patch.object(
                main, 'process_verilog',
                return_value=('module chip; endmodule', [], [], [str(source)]),
            ), mock.patch.object(
                main, '_order_sv_files', side_effect=lambda files, repo_root=None: list(files),
            ), mock.patch.object(
                main, 'extract_interface_and_memory_ports',
                return_value=(True, {'bus_type': 'Wishbone', 'memory_interface': 'Single'}),
            ), mock.patch.object(main, 'connect_interfaces', return_value={'dummy': 'mapping'}), \
                    mock.patch.object(main, 'generate_instance', return_value=('chip u_chip();', '', '')), \
                    mock.patch.object(main, 'simulate_to_check', side_effect=simulate):
                with self.assertRaisesRegex(RuntimeError, 'injected simulation failure'):
                    run()
                self.assertEqual((config.read_bytes(), source.read_bytes(), wrapper.read_bytes()), original)
                self.assertEqual(list(output_dir.iterdir()), [wrapper])
                self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])

                run()

            self.assertEqual(len(rendered), 2)
            self.assertEqual(rendered[0], rendered[1])
            self.assertEqual(wrapper.read_bytes(), rendered[1])
            self.assertEqual((config.read_bytes(), source.read_bytes()), original[:2])
            self.assertEqual(list(output_dir.iterdir()), [wrapper])
            self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])

    def test_missing_or_ambiguous_candidate_does_not_replace_wrapper(self) -> None:
        with tempfile.TemporaryDirectory() as root_name:
            root = Path(root_name)
            config_dir = root / 'config'
            config_dir.mkdir()
            (config_dir / 'chip.json').write_text('{}', encoding='utf-8')
            output_dir = root / 'output'
            output_dir.mkdir()
            wrapper = output_dir / 'chip.sv'
            wrapper.write_bytes(b'known-good\n')

            for extensions in ((), ('sv', 'vhd')):
                with self.subTest(extensions=extensions):
                    def generate(**kwargs):
                        for extension in extensions:
                            (Path(kwargs['output']) / f'chip.{extension}').write_bytes(b'candidate\n')

                    with mock.patch.object(main, '_build_wrapper', side_effect=generate):
                        with self.assertRaisesRegex(RuntimeError, 'exactly one validated wrapper artifact'):
                            main.build_wrapper(
                                config=str(config_dir), processor='chip', context=10,
                                model='unused', processor_path=str(root), output=str(output_dir),
                                convert=False, format=False,
                            )
                    self.assertEqual(wrapper.read_bytes(), b'known-good\n')
                    self.assertEqual(list(output_dir.iterdir()), [wrapper])
                    self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])


if __name__ == '__main__':
    unittest.main()
