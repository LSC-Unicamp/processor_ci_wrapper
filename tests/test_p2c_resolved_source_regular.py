"""Public promotion requires every resolved validation RTL path to be pinned."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402


class ResolvedSourceRegularTests(unittest.TestCase):
    def test_discovered_source_must_exist_as_a_regular_file(self) -> None:
        for kind in ('regular', 'missing', 'directory', 'symlink',
                     'symlink_after_validation'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as root_name:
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
                selected.write_bytes(b'module chip; helper u_helper(); endmodule\n')
                discovered = source_dir / 'helper.sv'
                if kind in ('regular', 'symlink_after_validation'):
                    discovered.write_bytes(b'module helper; endmodule\n')
                elif kind == 'directory':
                    discovered.mkdir()
                elif kind == 'symlink':
                    discovered.symlink_to(selected)
                destination = output_dir / 'chip.sv'
                destination.write_bytes(b'known-good wrapper\n')
                original_config = config.read_bytes()
                original_selected = selected.read_bytes()
                validation_files = []

                def process_hdl(_processor, _top, _files, _includes, _flags, _root, **_kwargs):
                    self.assertEqual(_files, ['chip.sv'])
                    return (selected.read_text(), [], [], [str(selected), str(discovered)])

                def render(_processor, _instance, _bus, _second_memory, output,
                           _assign_list, _create_signals, **_kwargs):
                    Path(output, 'chip.sv').write_bytes(b'validated candidate\n')

                def validate(_processor, files, _flags, output, **_kwargs):
                    validation_files.append(list(files))
                    self.assertEqual(set(files), {str(selected), str(discovered)})
                    self.assertEqual(discovered.read_bytes(), b'module helper; endmodule\n')
                    self.assertEqual(Path(output, 'chip.sv').read_bytes(),
                                     b'validated candidate\n')
                    if kind == 'symlink_after_validation':
                        discovered.unlink()
                        discovered.symlink_to(selected)

                with mock.patch.object(main, 'process_verilog', side_effect=process_hdl), \
                        mock.patch.object(main, 'generate_instance', return_value=('', [], [])) as instance, \
                        mock.patch.object(main, 'generate_wrapper', side_effect=render) as wrapper, \
                        mock.patch.object(main, 'simulate_to_check', side_effect=validate) as simulate:
                    def build() -> None:
                        main.build_wrapper(
                            config=str(config_dir), processor='chip', context=10,
                            model='unused', processor_path=str(source_dir),
                            output=str(output_dir), convert=False, format=False,
                        )

                    if kind == 'regular':
                        build()
                    else:
                        with self.assertRaisesRegex(RuntimeError, 'Resolved validation RTL source'):
                            build()

                self.assertEqual(config.read_bytes(), original_config)
                self.assertEqual(selected.read_bytes(), original_selected)
                self.assertEqual(destination.read_bytes(),
                                 b'validated candidate\n' if kind == 'regular'
                                 else b'known-good wrapper\n')
                reached_validation = kind in ('regular', 'symlink_after_validation')
                self.assertEqual(len(validation_files), int(reached_validation))
                self.assertEqual(simulate.call_count, int(reached_validation))
                self.assertEqual(instance.call_count, int(reached_validation))
                self.assertEqual(wrapper.call_count, int(reached_validation))
                self.assertEqual(set(output_dir.iterdir()), {destination})


if __name__ == '__main__':
    unittest.main()
