"""Public strict SV warning review forwards one exact per-run reason map."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import main


def invoke(wrapper: Path, *options: str):
    stdout, stderr = io.StringIO(), io.StringIO()
    argv = ["main.py", "--validate", "-p", "synthetic",
            "--wrapper-path", str(wrapper), *options]
    with mock.patch.object(sys, "argv", argv), redirect_stdout(stdout), redirect_stderr(stderr):
        with unittest.TestCase().assertRaises(SystemExit) as caught:
            main.main()
    return caught.exception.code, stdout.getvalue(), stderr.getvalue()


class StrictWarningWaiverCliTests(unittest.TestCase):
    def test_exact_reviewed_define_routes_to_validator(self):
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / 'wrapper.sv'
            wrapper.write_text('module processorci_top; endmodule\n')
            with mock.patch.object(main, 'validate_wrapper_simulation',
                                   return_value={'status': 'pass'}) as validator:
                code, _, _ = invoke(wrapper, '--simulation-mode', 'strict',
                                    '--extra-flag=-DTEST_MODE=1',
                                    '--strict-define-review=-DTEST_MODE=1=selected fixture mode')
                self.assertEqual(code, 0)
                self.assertEqual(validator.call_args.kwargs['strict_define_reviews'],
                                 {'-DTEST_MODE=1': 'selected fixture mode'})
                validator.reset_mock()
                for options in (
                    ('--simulation-mode', 'strict', '--extra-flag=-DTEST_MODE=1'),
                    ('--simulation-mode', 'strict', '--strict-define-review=-DTEST_MODE=1=unused'),
                    ('--simulation-mode', 'strict', '--extra-flag=-DTEST_MODE=1',
                     '--strict-define-review=-DTEST_MODE=1= '),
                ):
                    with self.subTest(options=options):
                        code, _, error = invoke(wrapper, *options)
                        self.assertEqual(code, 2)
                        self.assertIn('strict-define-review', error)
                validator.assert_not_called()

    def test_generation_strict_label_rejected_before_build(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(main, "build_wrapper") as build:
                stdout, stderr = io.StringIO(), io.StringIO()
                argv = ["main.py", "-p", "synthetic", "-P", directory,
                        "--simulation-mode", "strict"]
                with mock.patch.object(sys, "argv", argv), \
                        redirect_stdout(stdout), redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as caught:
                        main.main()
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("requires --validate", stderr.getvalue())
                build.assert_not_called()

                argv = ["main.py", "-p", "synthetic", "-P", directory,
                        "--simulation-mode", "compatibility"]
                with mock.patch.object(sys, "argv", argv), \
                        redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    main.main()
                build.assert_called_once()

    def test_exact_reviewed_warning_routes_to_validator(self):
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / "wrapper.sv"
            wrapper.write_text("module processorci_top; endmodule\n")
            with mock.patch.object(main, "validate_wrapper_simulation",
                                   return_value={"status": "pass"}) as validator:
                code, stdout, _ = invoke(
                    wrapper, "--simulation-mode", "strict",
                    "--extra-flag=-Wno-UNUSEDSIGNAL",
                    "--strict-warning-waiver=UNUSEDSIGNAL=reviewed fixture input",
                )
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(stdout)["status"], "pass")
                self.assertEqual(validator.call_args.kwargs["extra_flags"],
                                 ["-Wno-UNUSEDSIGNAL"])
                self.assertEqual(validator.call_args.kwargs["strict_warning_waivers"],
                                 {"-Wno-UNUSEDSIGNAL": "reviewed fixture input"})

                validator.reset_mock()
                code, _, _ = invoke(wrapper, "--simulation-mode", "strict")
                self.assertEqual(code, 0)
                self.assertNotIn("strict_warning_waivers", validator.call_args.kwargs)

    def test_malformed_or_unmatched_reviews_fail_before_validator(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / "wrapper.sv"
            wrapper.write_text("module processorci_top; endmodule\n")
            cases = (
                ("--simulation-mode", "strict", "--strict-warning-waiver=UNUSED=unused"),
                ("--simulation-mode", "strict", "--extra-flag=-Wno-WIDTH",
                 "--strict-warning-waiver=UNUSED=wrong warning"),
                ("--simulation-mode", "strict", "--extra-flag=-Wno-WIDTH",
                 "--strict-warning-waiver=WIDTH= "),
                ("--simulation-mode", "strict", "--extra-flag=-Wno-WIDTH",
                 "--strict-warning-waiver=WIDTH=one",
                 "--strict-warning-waiver=WIDTH=two"),
                ("--extra-flag=-Wno-WIDTH", "--strict-warning-waiver=WIDTH=reason"),
            )
            with mock.patch.object(main, "validate_wrapper_simulation") as validator:
                for options in cases:
                    with self.subTest(options=options):
                        code, stdout, stderr = invoke(wrapper, *options)
                        self.assertEqual(code, 2)
                        self.assertEqual(stdout, "")
                        self.assertIn("strict-warning-waiver", stderr)
                vhdl = root / "wrapper.vhd"
                vhdl.write_text("entity processorci_top is end entity;\n")
                code, _, stderr = invoke(
                    vhdl, "--simulation-mode", "strict",
                    "--extra-flag=-Wno-WIDTH",
                    "--strict-warning-waiver=WIDTH=reviewed warning",
                )
                self.assertEqual(code, 2)
                self.assertIn("strict-warning-waiver", stderr)
                validator.assert_not_called()


if __name__ == "__main__":
    unittest.main()
