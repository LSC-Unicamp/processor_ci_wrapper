"""Pure public-route controls for the opt-in existing-wrapper digest."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main  # noqa: E402


class ValidateWrapperSha256Tests(unittest.TestCase):
    def _run(self, wrapper: Path, *options: str) -> tuple[int, dict]:
        output = io.StringIO()
        argv = ['main.py', '-p', 'chip', '--validate', '--wrapper-path', str(wrapper), *options]
        with mock.patch.object(sys, 'argv', argv), redirect_stdout(output), \
                self.assertRaises(SystemExit) as exited:
            main.main()
        return exited.exception.code, json.loads(output.getvalue())

    def test_matching_pin_passes_for_sv_and_vhdl(self) -> None:
        for suffix in ('.sv', '.vhd'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as directory:
                wrapper = Path(directory) / f'wrapper{suffix}'
                wrapper.write_bytes(b'pinned wrapper bytes\n')
                digest = hashlib.sha256(wrapper.read_bytes()).hexdigest()
                with mock.patch.object(main, 'validate_wrapper_simulation',
                                       return_value={'status': 'pass'}) as validate, \
                        mock.patch.object(main, 'build_wrapper') as generate:
                    code, result = self._run(wrapper, '--validate-wrapper-sha256', digest)
                self.assertEqual((code, result['status']), (0, 'pass'))
                self.assertEqual(wrapper.read_bytes(), b'pinned wrapper bytes\n')
                validate.assert_called_once()
                generate.assert_not_called()

    def test_omitted_pin_keeps_existing_route(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / 'wrapper.sv'
            wrapper.write_bytes(b'legacy wrapper\n')
            with mock.patch.object(main, '_regular_existing_wrapper_digest') as digest, \
                    mock.patch.object(main, 'validate_wrapper_simulation',
                                      return_value={'status': 'pass'}) as validate:
                code, result = self._run(wrapper)
            self.assertEqual((code, result['status']), (0, 'pass'))
            digest.assert_not_called()
            validate.assert_called_once()

    def test_wrong_pin_rejects_before_validator_and_preserves_wrapper(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / 'wrapper.sv'
            wrapper.write_bytes(b'known-good\n')
            with mock.patch.object(main, 'validate_wrapper_simulation') as validate:
                code, result = self._run(wrapper, '--validate-wrapper-sha256', '0' * 64)
            self.assertEqual((code, result['status']), (1, 'error'))
            self.assertIn('before validation', result['reason'])
            self.assertEqual(wrapper.read_bytes(), b'known-good\n')
            validate.assert_not_called()

    def test_validator_mutation_rejects_pass_result(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / 'wrapper.sv'
            wrapper.write_bytes(b'original\n')
            digest = hashlib.sha256(wrapper.read_bytes()).hexdigest()

            def mutate(**_kwargs: object) -> dict:
                wrapper.write_bytes(b'changed\n')
                return {'status': 'pass'}

            with mock.patch.object(main, 'validate_wrapper_simulation', side_effect=mutate):
                code, result = self._run(wrapper, '--validate-wrapper-sha256', digest)
            self.assertEqual((code, result['status']), (1, 'error'))
            self.assertIn('after validation', result['reason'])

    def test_symlink_rejected_without_following(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'target.sv'
            target.write_bytes(b'target\n')
            wrapper = Path(directory) / 'wrapper.sv'
            wrapper.symlink_to(target)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            with mock.patch.object(main, 'validate_wrapper_simulation') as validate:
                code, result = self._run(wrapper, '--validate-wrapper-sha256', digest)
            self.assertEqual((code, result['status']), (1, 'error'))
            self.assertIn('not a regular file', result['reason'])
            validate.assert_not_called()

    def test_invalid_digest_and_generation_route_rejected(self) -> None:
        for options in (
            ('--validate', '--wrapper-path', '/missing.sv', '--validate-wrapper-sha256', 'A' * 64),
            ('--validate-wrapper-sha256', '0' * 64, '-P', '/missing'),
        ):
            with self.subTest(options=options), mock.patch.object(
                    sys, 'argv', ['main.py', '-p', 'chip', *options]), \
                    mock.patch.object(main, 'validate_wrapper_simulation') as validate, \
                    mock.patch.object(main, 'build_wrapper') as generate, \
                    self.assertRaises(SystemExit) as exited:
                main.main()
            self.assertEqual(exited.exception.code, 2)
            validate.assert_not_called()
            generate.assert_not_called()

    def test_ordered_rtl_pins_match_and_omission_keeps_legacy_route(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / 'wrapper.sv'
            first = root / 'first.sv'
            second = root / 'second.sv'
            wrapper.write_bytes(b'wrapper\n')
            first.write_bytes(b'first\n')
            second.write_bytes(b'second\n')
            pins = [hashlib.sha256(path.read_bytes()).hexdigest() for path in (first, second)]
            options = ('--rtl-file', str(first), '--rtl-file', str(second))
            with mock.patch.object(main, 'validate_wrapper_simulation',
                                   return_value={'status': 'pass'}) as validate:
                code, result = self._run(wrapper, *options,
                    '--validate-rtl-sha256', pins[0], '--validate-rtl-sha256', pins[1])
            self.assertEqual((code, result['status']), (0, 'pass'))
            self.assertEqual(validate.call_args.kwargs['files_list'], [str(first), str(second)])
            with mock.patch.object(main, '_regular_validation_source_digest') as digest, \
                    mock.patch.object(main, 'validate_wrapper_simulation',
                                      return_value={'status': 'pass'}) as validate:
                code, result = self._run(wrapper, *options)
            self.assertEqual((code, result['status']), (0, 'pass'))
            digest.assert_not_called()
            validate.assert_called_once()

    def test_rtl_pin_rejects_preflight_and_validator_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / 'wrapper.sv'
            source = root / 'core.sv'
            wrapper.write_bytes(b'wrapper\n')
            source.write_bytes(b'original\n')
            pin = hashlib.sha256(source.read_bytes()).hexdigest()
            with mock.patch.object(main, 'validate_wrapper_simulation') as validate:
                code, result = self._run(wrapper, '--rtl-file', str(source),
                    '--validate-rtl-sha256', '0' * 64)
            self.assertEqual((code, result['status']), (1, 'error'))
            self.assertIn('before validation', result['reason'])
            validate.assert_not_called()

            def mutate(**_kwargs: object) -> dict:
                source.write_bytes(b'changed\n')
                return {'status': 'pass'}

            with mock.patch.object(main, 'validate_wrapper_simulation', side_effect=mutate):
                code, result = self._run(wrapper, '--rtl-file', str(source),
                    '--validate-rtl-sha256', pin)
            self.assertEqual((code, result['status']), (1, 'error'))
            self.assertIn('after validation', result['reason'])

    def test_rtl_pin_count_and_generation_route_rejected_before_work(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / 'wrapper.sv'
            source = root / 'core.sv'
            wrapper.write_bytes(b'wrapper\n')
            source.write_bytes(b'core\n')
            invalid_options = (
                ('--validate', '--wrapper-path', str(wrapper),
                 '--rtl-file', str(source), '--validate-rtl-sha256', '0' * 64,
                 '--validate-rtl-sha256', '1' * 64),
                ('--validate-rtl-sha256', '0' * 64, '-P', str(root)),
            )
            for options in invalid_options:
                with self.subTest(options=options), mock.patch.object(
                        sys, 'argv', ['main.py', '-p', 'chip', *options]), \
                        mock.patch.object(main, 'validate_wrapper_simulation') as validate, \
                        mock.patch.object(main, 'build_wrapper') as generate, \
                        self.assertRaises(SystemExit) as exited:
                    main.main()
                self.assertEqual(exited.exception.code, 2)
                validate.assert_not_called()
                generate.assert_not_called()

    def test_memory_image_pins_match_and_omission_is_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / 'wrapper.sv'
            core_image = root / 'core.hex'
            data_image = root / 'data.hex'
            wrapper.write_bytes(b'wrapper\n')
            core_image.write_bytes(b'00112233\n')
            data_image.write_bytes(b'aabbccdd\n')
            core_pin = hashlib.sha256(core_image.read_bytes()).hexdigest()
            data_pin = hashlib.sha256(data_image.read_bytes()).hexdigest()
            options = ('--memory-file', str(core_image), '--second-memory',
                       '--data-memory-file', str(data_image))
            with mock.patch.object(main, 'validate_wrapper_simulation',
                                   return_value={'status': 'pass'}) as validate:
                code, result = self._run(wrapper, *options,
                    '--validate-memory-sha256', core_pin,
                    '--validate-data-memory-sha256', data_pin)
            self.assertEqual((code, result['status']), (0, 'pass'))
            self.assertEqual(validate.call_args.kwargs['memory_file'], str(core_image))
            self.assertEqual(validate.call_args.kwargs['data_memory_file'], str(data_image))
            with mock.patch.object(main, '_regular_validation_input_digest') as digest, \
                    mock.patch.object(main, 'validate_wrapper_simulation',
                                      return_value={'status': 'pass'}) as validate:
                code, result = self._run(wrapper, *options)
            self.assertEqual((code, result['status']), (0, 'pass'))
            digest.assert_not_called()
            validate.assert_called_once()

    def test_image_pin_preflight_and_post_validation_mutation_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / 'wrapper.sv'
            image = root / 'core.hex'
            wrapper.write_bytes(b'wrapper\n')
            image.write_bytes(b'original\n')
            pin = hashlib.sha256(image.read_bytes()).hexdigest()
            with mock.patch.object(main, 'validate_wrapper_simulation') as validate:
                code, result = self._run(wrapper, '--memory-file', str(image),
                    '--validate-memory-sha256', '0' * 64)
            self.assertEqual((code, result['status']), (1, 'error'))
            self.assertIn('before validation', result['reason'])
            validate.assert_not_called()

            def mutate(**_kwargs: object) -> dict:
                image.write_bytes(b'changed\n')
                return {'status': 'pass'}

            with mock.patch.object(main, 'validate_wrapper_simulation', side_effect=mutate):
                code, result = self._run(wrapper, '--memory-file', str(image),
                    '--validate-memory-sha256', pin)
            self.assertEqual((code, result['status']), (1, 'error'))
            self.assertIn('after validation', result['reason'])

    def test_image_pin_requires_file_and_validation_route(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / 'wrapper.sv'
            wrapper.write_bytes(b'wrapper\n')
            invalid_options = (
                ('--validate', '--wrapper-path', str(wrapper),
                 '--validate-memory-sha256', '0' * 64),
                ('--validate', '--wrapper-path', str(wrapper), '--second-memory',
                 '--validate-data-memory-sha256', '0' * 64),
                ('--validate-memory-sha256', '0' * 64, '-P', str(root)),
                ('--validate-data-memory-sha256', '0' * 64, '-P', str(root)),
            )
            for options in invalid_options:
                with self.subTest(options=options), mock.patch.object(
                        sys, 'argv', ['main.py', '-p', 'chip', *options]), \
                        mock.patch.object(main, 'validate_wrapper_simulation') as validate, \
                        mock.patch.object(main, 'build_wrapper') as generate, \
                        self.assertRaises(SystemExit) as exited:
                    main.main()
                self.assertEqual(exited.exception.code, 2)
                validate.assert_not_called()
                generate.assert_not_called()


if __name__ == '__main__':
    unittest.main()
