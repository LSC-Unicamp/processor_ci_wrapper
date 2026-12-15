"""Focused CLI tests for the P0-C `main.py --validate` route.

These tests exercise the explicit SystemVerilog-only validation route that
hands an already-existing wrapper to the structured
``core.hdl_process.validate_wrapper_simulation`` validator without any
generation, source preparation, patching, model inference or config access.

Coverage:
* one real Verilator run through the CLI on the synthetic ``known_good``
  .sv fixture: exit 0, exactly one JSON result with status ``pass`` at the
  signature-smoke level (smoke_only, signature_found), wrapper bytes
  unchanged, no generated wrapper in caller output, and no build directory
  at the caller's repository-default BUILD_DIR location;
* one real Verilator run through the CLI on the synthetic
  ``known_failing_signature`` .sv fixture: nonzero exit with structured
  ``signature_missing`` JSON, same preservation guarantees;
* one mocked check: generation is never called, the validator receives the
  caller-ordered inputs with a fresh temporary build directory, and a
  missing wrapper or unsupported wrapper suffix is rejected before any validator/build
  activity.

The two real runs are the only Verilator builds in this focused test file
(at most two small builds per focused test command). No broad corpus and no
VHDL runtime are used. Signature results remain smoke-only; no directed
promotion is introduced.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import main  # noqa: E402

MAIN_PY = REPO_ROOT / 'main.py'
FIXTURES_DIR = Path(__file__).resolve().parent / 'fixtures'

# Every generation/source-preparation/patching/model-inference entry point
# main.py exposes. None of them may run on the --validate route.
GENERATION_TARGETS = (
    'build_wrapper',
    'process_verilog',
    'process_vhdl',
    'simulate_to_check',
    'generate_instance',
    'generate_instance_vhdl',
    'generate_wrapper',
    'run_config_pre_script',
    'temporary_config_patch',
)


def fixture_wrapper(name: str) -> Path:
    return FIXTURES_DIR / name / 'processorci_top.sv'


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _start_generation_guards(stack: ExitStack) -> dict:
    """Enter one mock per generation entry point; return the patchers."""
    return {
        name: stack.enter_context(mock.patch.object(main, name))
        for name in GENERATION_TARGETS
    }


def _json_line(text: str) -> dict:
    lines = [line for line in text.splitlines() if line.strip()]
    assert len(lines) == 1, f'expected exactly one JSON line, got: {text!r}'
    return json.loads(lines[0])


class ValidateExistingCliTests(unittest.TestCase):
    """The bounded existing-wrapper --validate CLI slice (P0-C increment)."""

    def _run_validate_cli(self, cwd: Path, *args: str) -> subprocess.CompletedProcess:
        cmd = [sys.executable, str(MAIN_PY), '--validate', *args]
        return subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True,
            timeout=900, check=False,
        )

    def _prepare_caller_dir(self) -> tuple[tempfile.TemporaryDirectory, Path]:
        """A caller directory with a pre-existing output directory."""
        holder = tempfile.TemporaryDirectory(prefix='wrapper-validate-cli-')
        cwd = Path(holder.name)
        outputs = cwd / 'outputs'
        outputs.mkdir()
        (outputs / 'sentinel').write_text('caller artifact\n', encoding='utf-8')
        return holder, cwd

    def _assert_caller_inputs_untouched(self, cwd: Path) -> None:
        # The repository-default BUILD_DIR for this cwd must never appear.
        self.assertFalse((cwd / 'build').exists(),
                         'validator build must not use the default BUILD_DIR')
        # Caller output directory keeps only its sentinel: no generated
        # wrapper was written there.
        self.assertEqual(
            sorted(p.name for p in (cwd / 'outputs').iterdir()), ['sentinel'],
        )
        # No wrapper-like artifact anywhere under the caller directory.
        self.assertEqual(list(cwd.rglob('*.sv')), [])

    def test_known_good_passes_through_cli_as_signature_smoke(self) -> None:
        """Real Verilator CLI run: known_good fixture -> pass, smoke-only."""
        wrapper = fixture_wrapper('known_good')
        before = _sha256(wrapper)
        holder, cwd = self._prepare_caller_dir()
        try:
            proc = self._run_validate_cli(
                cwd, '-p', 'synthetic_known_good', '--wrapper-path', str(wrapper),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = _json_line(proc.stdout)
            self.assertEqual(result['processor'], 'synthetic_known_good')
            self.assertEqual(result['status'], 'pass', result['reason'])
            self.assertEqual(result['stage'], 'runtime')
            # Signature success stays smoke-only: no directed promotion.
            self.assertTrue(result['smoke_only'])
            self.assertTrue(result['signature_found'])
            self.assertIn('Signature found (smoke-only/signature-only)', result['reason'])
            self.assertIn('not protocol validation', result['reason'])
            self.assertEqual(result['directed_validation']['status'], 'unknown')
            self._assert_caller_inputs_untouched(cwd)
        finally:
            holder.cleanup()
        # Wrapper bytes are untouched.
        self.assertEqual(_sha256(wrapper), before)

    def test_known_failing_signature_cli_returns_structured_nonzero(self) -> None:
        """Real Verilator CLI run: idle fixture -> nonzero signature_missing JSON."""
        wrapper = fixture_wrapper('known_failing_signature')
        before = _sha256(wrapper)
        holder, cwd = self._prepare_caller_dir()
        try:
            proc = self._run_validate_cli(
                cwd, '-p', 'synthetic_known_failing', '--wrapper-path', str(wrapper),
            )
            self.assertNotEqual(proc.returncode, 0,
                                'signature_missing must exit nonzero')
            result = _json_line(proc.stdout)
            self.assertEqual(result['status'], 'signature_missing', result['reason'])
            self.assertEqual(result['stage'], 'signature')
            self.assertFalse(result['signature_found'])
            self.assertFalse(result['smoke_only'])
            self.assertIn('expected signature not found', result['reason'].lower())
            # Ordinary validator failure is structured JSON, not a traceback.
            self.assertNotIn('Traceback', proc.stdout + proc.stderr)
            self._assert_caller_inputs_untouched(cwd)
        finally:
            holder.cleanup()
        self.assertEqual(_sha256(wrapper), before)


class ValidateRouteMockedTests(unittest.TestCase):
    """Mocked check: no generation, fresh build dir, early input rejection."""

    def test_opt_in_local_report_contract_keeps_result_level_and_exit(self) -> None:
        with tempfile.TemporaryDirectory(prefix='wrapper-report-contract-') as temp:
            wrapper = Path(temp) / 'wrapper.sv'
            wrapper.write_text('module processorci_top; endmodule\n', encoding='utf-8')
            cases = (
                ({'status': 'pass', 'stage': 'runtime', 'reason': 'signature only',
                  'smoke_only': True, 'signature_found': True}, 'smoke', 0),
                ({'status': 'signature_missing', 'stage': 'signature',
                  'reason': 'expected signature absent', 'smoke_only': False,
                  'signature_found': False}, 'failed', 1),
                ({'status': 'pass', 'stage': 'runtime', 'reason': 'contradictory pass',
                  'smoke_only': False, 'signature_found': True}, 'unknown', 1),
            )
            for legacy, level, exit_code in cases:
                with self.subTest(level=level), ExitStack() as stack:
                    guards = _start_generation_guards(stack)
                    stack.enter_context(mock.patch.object(
                        main, 'validate_wrapper_simulation', return_value=legacy))
                    stack.enter_context(mock.patch.object(sys, 'argv', [
                        'main.py', '--validate', '--report-contract-v1',
                        '-p', 'synthetic_report', '--wrapper-path', str(wrapper),
                    ]))
                    stdout = io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit) as exit_info:
                            main.main()
                self.assertEqual(exit_info.exception.code, exit_code)
                report = _json_line(stdout.getvalue())
                self.assertEqual(report['schema_version'], 'validation-report/v1')
                self.assertEqual(report['status_level'], level)
                self.assertEqual(report['legacy_status'], legacy['status'])
                self.assertEqual(report['smoke_only'], legacy['smoke_only'])
                for patched in guards.values():
                    patched.assert_not_called()

            with ExitStack() as stack:
                stack.enter_context(mock.patch.object(
                    main, 'validate_wrapper_simulation', side_effect=RuntimeError('bounded failure')))
                stack.enter_context(mock.patch.object(sys, 'argv', [
                    'main.py', '--validate', '--report-contract-v1',
                    '-p', 'synthetic_report', '--wrapper-path', str(wrapper),
                ]))
                stdout = io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as exit_info:
                        main.main()
            self.assertEqual(exit_info.exception.code, 1)
            report = _json_line(stdout.getvalue())
            self.assertEqual(report['schema_version'], 'validation-report/v1')
            self.assertEqual(report['status_level'], 'unknown')
            self.assertEqual(report['legacy_status'], 'error')

            stderr = io.StringIO()
            with mock.patch.object(sys, 'argv', [
                    'main.py', '--report-contract-v1', '-p', 'synthetic_report']), \
                    redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as exit_info:
                    main.main()
            self.assertEqual(exit_info.exception.code, 2)
            self.assertIn('applies only to --validate', stderr.getvalue())

    def test_validate_route_never_generates_and_rejects_bad_inputs_early(self) -> None:
        # --- (1) Mocked successful pass-through: inputs reach the validator
        # unchanged, the build directory is a fresh temporary directory, and
        # no generation/preparation/model entry point is called. ---
        with tempfile.TemporaryDirectory(prefix='wrapper-validate-mock-') as temp:
            temp_path = Path(temp)
            wrapper = temp_path / 'wrapper.sv'
            wrapper.write_text('module processorci_top; endmodule\n', encoding='utf-8')
            rtl_a = temp_path / 'dep_a.sv'
            rtl_a.write_text('// a\n', encoding='utf-8')
            rtl_b = temp_path / 'dep_b.sv'
            rtl_b.write_text('// b\n', encoding='utf-8')
            inc_dir = temp_path / 'inc'
            inc_dir.mkdir()
            memory_file = temp_path / 'memory.hex'
            memory_file.write_text('0\n', encoding='utf-8')
            data_file = temp_path / 'data.hex'
            data_file.write_text('0\n', encoding='utf-8')

            observed_build_dirs = []

            def fake_validate(**kwargs):
                observed_build_dirs.append(kwargs['build_dir'])
                return {
                    'processor': kwargs['cpu_name'],
                    'status': 'pass',
                    'stage': 'runtime',
                    'reason': 'mocked pass',
                    'smoke_only': True,
                    'signature_found': True,
                }

            with ExitStack() as stack:
                guards = _start_generation_guards(stack)
                validator = stack.enter_context(
                    mock.patch.object(main, 'validate_wrapper_simulation',
                                      side_effect=fake_validate))
                stack.enter_context(mock.patch.object(sys, 'argv', [
                    'main.py', '--validate',
                    '-p', 'synthetic_mock',
                    '--wrapper-path', str(wrapper),
                    '--rtl-file', str(rtl_a),
                    '--rtl-file', str(rtl_b),
                    '--include-dir', str(inc_dir),
                    # Verilator-style flags start with '-'; argparse requires
                    # the --flag=value form for such values.
                    '--extra-flag=-DA',
                    '--extra-flag=-DB',
                    '--strict-define-review=-DA=selected test macro A',
                    '--strict-define-review=-DB=selected test macro B',
                    '--second-memory',
                    '--memory-file', str(memory_file),
                    '--data-memory-file', str(data_file),
                    '--simulation-cycles', '40',
                    '--timeout', '120',
                    '--simulation-mode', 'strict',
                ]))
                # No -P/--processor-path: not required in validation mode.
                stdout = io.StringIO()
                stderr = io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as exit_info:
                        main.main()
            self.assertEqual(exit_info.exception.code, 0)

            validator.assert_called_once()
            kwargs = validator.call_args.kwargs
            # Caller order preserved for repeatable --rtl-file.
            self.assertEqual(kwargs['files_list'],
                             [os.path.abspath(str(rtl_a)), os.path.abspath(str(rtl_b))])
            # Repeatable --include-dir converted to existing -I flags.
            self.assertEqual(kwargs['include_flags'],
                             [f'-I{os.path.abspath(str(inc_dir))}'])
            self.assertEqual(kwargs['extra_flags'], ['-DA', '-DB'])
            self.assertEqual(kwargs['strict_define_reviews'],
                             {'-DA': 'selected test macro A', '-DB': 'selected test macro B'})
            self.assertEqual(kwargs['wrapper_path'], os.path.abspath(str(wrapper)))
            self.assertEqual(kwargs['cpu_name'], 'synthetic_mock')
            self.assertIs(kwargs['is_vhdl'], False)
            self.assertIs(kwargs['second_memory'], True)
            self.assertEqual(kwargs['simulation_mode'], 'strict')
            self.assertEqual(kwargs['simulation_cycles'], 40)
            self.assertEqual(kwargs['timeout'], 120)
            self.assertEqual(kwargs['memory_file'], str(memory_file))
            self.assertEqual(kwargs['data_memory_file'], str(data_file))
            # Fresh temporary build directory: never the repo BUILD_DIR and
            # never a caller build/output directory.
            self.assertEqual(len(observed_build_dirs), 1)
            build_dir = observed_build_dirs[0]
            self.assertNotEqual(build_dir, main.BUILD_DIR)
            self.assertNotEqual(build_dir, os.path.join(os.getcwd(), 'outputs'))
            self.assertEqual(
                os.path.commonpath([build_dir, tempfile.gettempdir()]),
                tempfile.gettempdir(),
                f'build directory must be a fresh TemporaryDirectory: {build_dir}',
            )
            # Exactly one JSON result on stdout, no new report schema: the
            # existing validator status/stage/reason fields are echoed.
            echoed = _json_line(stdout.getvalue())
            self.assertEqual(echoed['status'], 'pass')
            self.assertEqual(echoed['stage'], 'runtime')
            self.assertEqual(echoed['reason'], 'mocked pass')
            # No generation, source preparation, patching or simulation.
            for patched in guards.values():
                patched.assert_not_called()

        # --- (2) Missing wrapper path: rejected before validator/build
        # activity, with a clear parser error. ---
        stderr = io.StringIO()
        with ExitStack() as stack:
            guards = _start_generation_guards(stack)
            validator = stack.enter_context(
                mock.patch.object(main, 'validate_wrapper_simulation'))
            stack.enter_context(mock.patch.object(sys, 'argv', [
                'main.py', '--validate', '-p', 'synthetic_missing',
                '--wrapper-path', '/nonexistent/missing-wrapper.sv',
            ]))
            with redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as exit_info:
                    main.main()
        self.assertEqual(exit_info.exception.code, 2)
        validator.assert_not_called()
        for patched in guards.values():
            patched.assert_not_called()
        self.assertIn('existing wrapper file', stderr.getvalue())

        # --- (3) Unsupported wrapper suffix: rejected before validator/build activity. ---
        with tempfile.TemporaryDirectory(prefix='wrapper-validate-suffix-') as temp:
            unsupported = Path(temp) / 'wrapper.txt'
            unsupported.write_text('unsupported wrapper\n', encoding='utf-8')
            stderr = io.StringIO()
            with ExitStack() as stack:
                guards = _start_generation_guards(stack)
                validator = stack.enter_context(
                    mock.patch.object(main, 'validate_wrapper_simulation'))
                stack.enter_context(mock.patch.object(sys, 'argv', [
                    'main.py', '--validate', '-p', 'synthetic_unsupported',
                    '--wrapper-path', str(unsupported),
                ]))
                with redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as exit_info:
                        main.main()
            self.assertEqual(exit_info.exception.code, 2)
            validator.assert_not_called()
            for patched in guards.values():
                patched.assert_not_called()
        self.assertIn('requires a .sv, .vhd or .vhdl wrapper', stderr.getvalue())

    def test_generation_route_still_requires_processor_path(self) -> None:
        """Legacy behavior: without --validate, -P/--processor-path stays required."""
        stderr = io.StringIO()
        with ExitStack() as stack:
            guards = _start_generation_guards(stack)
            stack.enter_context(mock.patch.object(sys, 'argv', ['main.py', '-p', 'legacy_core']))
            with redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as exit_info:
                    main.main()
        self.assertEqual(exit_info.exception.code, 2)
        self.assertIn('--processor-path', stderr.getvalue())
        for patched in guards.values():
            patched.assert_not_called()


if __name__ == '__main__':
    unittest.main()
