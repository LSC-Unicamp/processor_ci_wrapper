"""Public candidate promotion integrity: source, path, and output pins."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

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


class ExpectedWrapperSha256Tests(unittest.TestCase):
    def test_exact_digest_promotes_and_mismatch_preserves_known_good(self) -> None:
        candidate_bytes = b'synthetic validated wrapper\n'
        expected = hashlib.sha256(candidate_bytes).hexdigest()
        for supplied in (None, expected, '0' * 64):
            with self.subTest(supplied=supplied), tempfile.TemporaryDirectory() as root_name:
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
                source = source_dir / 'chip.sv'
                source.write_bytes(b'module chip; endmodule\n')
                original = (config.read_bytes(), source.read_bytes())
                destination = output_dir / 'chip.sv'
                destination.write_bytes(b'known-good wrapper\n')

                def render(_processor, _instance, _bus, _second_memory, output,
                           _assign_list, _create_signals, **_kwargs):
                    Path(output, 'chip.sv').write_bytes(candidate_bytes)

                def validate(_processor, files, _flags, output, **_kwargs):
                    self.assertEqual(files, [str(source)])
                    self.assertEqual(Path(output, 'chip.sv').read_bytes(), candidate_bytes)

                with mock.patch.object(main, 'process_verilog',
                                       return_value=(source.read_text(), [], [], [str(source)])), \
                        mock.patch.object(main, 'generate_instance', return_value=('', [], [])), \
                        mock.patch.object(main, 'generate_wrapper', side_effect=render), \
                        mock.patch.object(main, 'simulate_to_check', side_effect=validate) as simulation:
                    def run() -> None:
                        main.build_wrapper(
                            config=str(config_dir), processor='chip', context=10,
                            model='unused', processor_path=str(source_dir),
                            output=str(output_dir), convert=False, format=False,
                            expected_wrapper_sha256=supplied,
                        )

                    if supplied == '0' * 64:
                        with self.assertRaisesRegex(ValueError, 'Expected wrapper SHA-256 mismatch'):
                            run()
                    else:
                        run()

                simulation.assert_called_once()
                self.assertEqual((config.read_bytes(), source.read_bytes()), original)
                self.assertEqual(destination.read_bytes(),
                                 b'known-good wrapper\n' if supplied == '0' * 64
                                 else candidate_bytes)
                self.assertEqual(set(output_dir.iterdir()), {destination})
                self.assertEqual(list(root.glob('.wrapper-candidate-*')), [])

    def test_invalid_or_inapplicable_digest_rejects_before_staging(self) -> None:
        common = dict(config='/missing-config', processor='chip', context=10,
                      model='unused', processor_path='/missing-source',
                      output='/missing-output', convert=False, format=False)
        for value in (42, True, '', 'a' * 63, 'a' * 65, 'g' * 64, 'A' * 64):
            with self.subTest(value=value), self.assertRaisesRegex(
                    ValueError, '64 lowercase hexadecimal'):
                main.build_wrapper(**common, expected_wrapper_sha256=value)
        for option in ({'vhdl_overlay': '/unused'}, {'sv_overlay': '/unused'},
                       {'typed_vhdl_binding': '/unused'}, {'f03x_checked_binding': True}):
            with self.subTest(option=option), self.assertRaisesRegex(
                    ValueError, 'legacy generated candidates'):
                main.build_wrapper(**common, expected_wrapper_sha256='a' * 64, **option)

    def test_cli_forwards_valid_pin_and_rejects_validate_or_bad_syntax(self) -> None:
        pin = 'a' * 64
        with mock.patch.object(sys, 'argv', ['main.py', '-p', 'chip', '-P', '/source',
                                             '--expected-wrapper-sha256', pin]), \
                mock.patch.object(main, 'build_wrapper') as build:
            main.main()
        self.assertEqual(build.call_args.kwargs['expected_wrapper_sha256'], pin)
        for argv in (
            ['main.py', '-p', 'chip', '-P', '/source', '--expected-wrapper-sha256', 'A' * 64],
            ['main.py', '-p', 'chip', '--validate', '--expected-wrapper-sha256', pin],
        ):
            with self.subTest(argv=argv), mock.patch.object(sys, 'argv', argv), \
                    mock.patch.object(main, 'build_wrapper') as build, \
                    self.assertRaises(SystemExit) as raised:
                main.main()
            self.assertEqual(raised.exception.code, 2)
            build.assert_not_called()


@pytest.mark.parametrize('swap', (False, True))
def test_selected_rtl_symlink_target_swap_keeps_known_good(tmp_path, swap):
    config, source, output = (tmp_path / name for name in ('config', 'source', 'output'))
    for directory in (config, source, output):
        directory.mkdir()
    (config / 'chip.json').write_text(json.dumps({
        'files': ['chip.sv'], 'top_module': 'chip',
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
        'connections': {},
    }))
    original = source / 'original.sv'
    replacement = source / 'replacement.sv'
    original.write_bytes(b'module chip; wire original; endmodule\n')
    replacement.write_bytes(b'module chip; wire replacement; endmodule\n')
    selected = source / 'chip.sv'
    selected.symlink_to('original.sv')
    known_good = output / 'chip.sv'
    known_good.write_bytes(b'known-good\n')

    def render(**kwargs):
        if swap:
            selected.unlink()
            selected.symlink_to('replacement.sv')
        Path(kwargs['output'], 'chip.sv').write_bytes(selected.read_bytes())

    with mock.patch.object(main, '_build_wrapper', side_effect=render):
        if swap:
            with pytest.raises(RuntimeError, match='Selected input path identity changed'):
                main.build_wrapper(str(config), 'chip', 0, 'unused', str(source),
                                   str(output), False, False)
        else:
            main.build_wrapper(str(config), 'chip', 0, 'unused', str(source),
                               str(output), False, False)
    assert known_good.read_bytes() == (b'known-good\n' if swap else original.read_bytes())
    assert original.read_bytes() == b'module chip; wire original; endmodule\n'
