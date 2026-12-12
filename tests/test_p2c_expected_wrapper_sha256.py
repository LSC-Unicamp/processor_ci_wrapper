"""Pure public-route checks for an opt-in legacy wrapper output digest."""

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


if __name__ == '__main__':
    unittest.main()
