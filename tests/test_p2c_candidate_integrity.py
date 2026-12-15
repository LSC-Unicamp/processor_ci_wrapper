"""Public validation must use the same staged wrapper bytes that are promoted."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class CandidateIntegrityTests(unittest.TestCase):
    def test_config_change_between_parse_and_snapshot_preserves_known_good(self) -> None:
        for change in (False, True):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as root_name:
                root = Path(root_name)
                config_dir, source_dir, output_dir = (
                    root / name for name in ('config', 'source', 'output')
                )
                for directory in (config_dir, source_dir, output_dir):
                    directory.mkdir()
                config = config_dir / 'chip.json'
                config.write_text(json.dumps({
                    'files': ['chip.sv'], 'top_module': 'chip',
                    'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                    'connections': {},
                }))
                (source_dir / 'chip.sv').write_text('module chip; endmodule\n')
                destination = output_dir / 'chip.sv'
                destination.write_bytes(b'known-good\n')
                preflight = main._preflight_decoupled_write_opt_in

                def change_after_parse(config_data, *args):
                    if change:
                        config.write_bytes(config.read_bytes() + b'\n')
                    return preflight(config_data, *args)

                def stage(**kwargs):
                    Path(kwargs['output'], 'chip.sv').write_bytes(b'candidate\n')

                with mock.patch.object(main, '_preflight_decoupled_write_opt_in',
                                       side_effect=change_after_parse), \
                        mock.patch.object(main, '_build_wrapper', side_effect=stage) as build:
                    if change:
                        with self.assertRaisesRegex(RuntimeError,
                                                    'Parsed config changed before input snapshot'):
                            main.build_wrapper(str(config_dir), 'chip', 0, 'unused',
                                               str(source_dir), str(output_dir), False, False)
                        build.assert_not_called()
                    else:
                        main.build_wrapper(str(config_dir), 'chip', 0, 'unused',
                                           str(source_dir), str(output_dir), False, False)
                        build.assert_called_once()
                self.assertEqual(destination.read_bytes(),
                                 b'known-good\n' if change else b'candidate\n')

    def test_all_public_render_paths_bind_validator_candidate_bytes(self) -> None:
        for route in ('generated_sv', 'generated_vhdl', 'sv_overlay', 'vhdl_overlay'):
            for change in ('unchanged', 'mutated', 'removed', 'symlink', 'late_mutated'):
                with self.subTest(route=route, change=change), \
                        tempfile.TemporaryDirectory() as root_name:
                    root = Path(root_name)
                    config_dir = root / 'config'
                    source_dir = root / 'source'
                    output_dir = root / 'output'
                    for directory in (config_dir, source_dir, output_dir):
                        directory.mkdir()
                    vhdl = route in ('generated_vhdl', 'vhdl_overlay')
                    extension = 'vhd' if vhdl else 'sv'
                    source = source_dir / f'chip.{extension}'
                    source.write_bytes((
                        b'entity chip is end entity; architecture rtl of chip is begin end;\n'
                        if vhdl else b'module chip; endmodule\n'
                    ))
                    config = config_dir / 'chip.json'
                    config.write_text(json.dumps({
                        'files': [source.name], 'top_module': 'chip',
                        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
                        'connections': {},
                    }), encoding='utf-8')
                    original_config = config.read_bytes()
                    original_source = source.read_bytes()
                    destination = output_dir / f'chip.{extension}'
                    destination.write_bytes(b'known-good wrapper\n')
                    rendered_bytes = (b'entity processorci_top is end entity;\n'
                                      if vhdl else b'module processorci_top; endmodule\n')
                    overlay = root / f'overlay.{extension}'
                    overlay.write_bytes(rendered_bytes)
                    staged = None
                    validation_calls = []
                    input_check_calls = 0
                    real_assert_input_hashes = main.assert_input_hashes

                    def process_hdl(_processor, _top, files, _includes, _flags, _root,
                                    **_kwargs):
                        self.assertEqual(files, [source.name])
                        return (source.read_text(), [], [], [str(source)])

                    def render(_processor, _instance, _bus, _second_memory, output,
                               _assign_list, _create_signals, **_kwargs):
                        Path(output, f'chip.{extension}').write_bytes(rendered_bytes)

                    def validate(_processor, files, _flags, output, **_kwargs):
                        nonlocal staged
                        self.assertEqual(files, [str(source)])
                        staged = Path(output, f'chip.{extension}')
                        self.assertEqual(staged.read_bytes(), rendered_bytes)
                        validation_calls.append(staged)
                        if change == 'mutated':
                            staged.write_bytes(b'changed by validator\n')
                        elif change == 'removed':
                            staged.unlink()
                        elif change == 'symlink':
                            staged.unlink()
                            staged.symlink_to(source)

                    def check_inputs(expected):
                        nonlocal input_check_calls
                        real_assert_input_hashes(expected)
                        input_check_calls += 1
                        if change == 'late_mutated' and input_check_calls == 2:
                            self.assertIsNotNone(staged)
                            staged.write_bytes(b'changed after validation\n')

                    with ExitStack() as patches:
                        patches.enter_context(mock.patch.object(
                            main, 'process_vhdl' if vhdl else 'process_verilog',
                            side_effect=process_hdl))
                        patches.enter_context(mock.patch.object(
                            main, 'generate_instance', return_value=('', [], [])))
                        patches.enter_context(mock.patch.object(
                            main, 'generate_instance_vhdl', return_value=('', [], [], [], [])))
                        wrapper = patches.enter_context(mock.patch.object(
                            main, 'generate_wrapper', side_effect=render))
                        patches.enter_context(mock.patch.object(
                            main, 'simulate_to_check', side_effect=validate))
                        patches.enter_context(mock.patch.object(
                            main, 'assert_input_hashes', side_effect=check_inputs))
                        build = patches.enter_context(mock.patch.object(
                            main, '_build_wrapper', wraps=main._build_wrapper))
                        kwargs = {}
                        if route == 'sv_overlay':
                            patches.enter_context(mock.patch.dict(
                                main.PINNED_SV_OVERLAYS,
                                {'chip': ('chip', digest(rendered_bytes))}))
                            kwargs['sv_overlay'] = str(overlay)
                        elif route == 'vhdl_overlay':
                            patches.enter_context(mock.patch.dict(
                                main.PINNED_VHDL_OVERLAYS,
                                {'chip': ('chip', digest(rendered_bytes))}))
                            kwargs['vhdl_overlay'] = str(overlay)

                        def run() -> None:
                            main.build_wrapper(
                                config=str(config_dir), processor='chip', context=10,
                                model='unused', processor_path=str(source_dir),
                                output=str(output_dir), convert=False, format=False,
                                **kwargs,
                            )

                        if change == 'unchanged':
                            run()
                        else:
                            with self.assertRaisesRegex(RuntimeError,
                                                        'Staged wrapper candidate'):
                                run()

                    self.assertEqual(len(validation_calls), 1)
                    self.assertEqual(config.read_bytes(), original_config)
                    self.assertEqual(source.read_bytes(), original_source)
                    self.assertEqual(destination.read_bytes(),
                                     rendered_bytes if change == 'unchanged'
                                     else b'known-good wrapper\n')
                    self.assertEqual(set(output_dir.iterdir()), {destination})
                    self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])
                    self.assertEqual(wrapper.call_count, int(route.startswith('generated_')))
                    snapshots = build.call_args.kwargs['candidate_validation_hashes']
                    if change in ('unchanged', 'late_mutated'):
                        self.assertEqual(snapshots, {staged: digest(rendered_bytes)})
                    else:
                        self.assertEqual(snapshots, {})


if __name__ == '__main__':
    unittest.main()
