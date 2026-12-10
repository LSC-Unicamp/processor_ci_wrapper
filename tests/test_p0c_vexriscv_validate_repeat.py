"""Pure report-boundary checks; no generator or simulator is invoked."""
from __future__ import annotations

import importlib.util
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/p0c_vexriscv_validate_repeat.py'
spec = importlib.util.spec_from_file_location('p0c_vexriscv_validate_repeat', SCRIPT)
import sys
sys.path.insert(0, str(SCRIPT.parent))
repeat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repeat)


class RepeatReportTests(unittest.TestCase):
    def test_classification_is_stage_specific(self):
        self.assertEqual(repeat.classify(None, None, None), 'unsupported_preflight')
        self.assertEqual(repeat.classify({'returncode': 1, 'diagnostic': 'Unsupported preparation: probe'}, None, None),
                         'unsupported_preparation')
        self.assertEqual(repeat.classify({'returncode': -9, 'timed_out': True}, None, None),
                         'preparation_timeout')
        self.assertEqual(repeat.classify({'returncode': 0, 'diagnostic': None},
                                         {'VexRiscv.v': 'x', 'cpu0.yaml': 'y'}, None),
                         'validation_not_run')
        self.assertEqual(repeat.classify({'returncode': 0, 'diagnostic': None},
                                         {'VexRiscv.v': 'x', 'cpu0.yaml': 'y'}, {'result': None}),
                         'validation_cli_failed')
        self.assertEqual(repeat.classify({'returncode': 0}, {'VexRiscv.v': 'x', 'cpu0.yaml': 'y'},
                                         {'result': {'status': 'fail', 'stage': 'compile'}}), 'validation_fail')
        self.assertEqual(repeat.classify({'returncode': 0}, {'VexRiscv.v': 'x', 'cpu0.yaml': 'y'},
                                         {'result': {'status': 'pass', 'smoke_only': True}}), 'validation_pass')

    def test_report_has_explicit_pins_and_no_promotion(self):
        report = json.loads(repeat.REPORT.read_text())
        self.assertEqual(hashlib.sha256(repeat.FIRST_FAILURE.read_bytes()).hexdigest(),
                         repeat.FIRST_FAILURE_SHA256)
        self.assertEqual(report['accepted_output_sha256'], repeat.EXPECTED)
        hashes = report.get('post_hashes') or report['post_run_canonical_hashes']
        self.assertEqual(hashes['validation_overlay'], repeat.OVERLAY_PIN)
        self.assertEqual(hashes['memory_image'], repeat.MEMORY_PIN)
        self.assertFalse(report['promoted'])
        self.assertFalse(report['p0c_closed'])
        self.assertFalse(report['m1_closed'])
        self.assertEqual(report['status'], repeat.classify(report.get('generator'),
                         report.get('fresh_output_sha256'), report.get('validation')))
        self.assertEqual(report['generator']['returncode'], 0)
        self.assertEqual([call['stage'] for call in report['generator']['calls']], ['probe', 'generator'])
        self.assertEqual(report['fresh_output_sha256'], repeat.EXPECTED)
        self.assertTrue(all(report['repeat_matches_accepted'].values()))
        self.assertTrue(report['canonical_byte_identical'])
        self.assertEqual(report['pre_hashes'], report['post_hashes'])
        if isinstance(report.get('validation'), dict) and isinstance(report['validation'].get('result'), dict):
            argv = report['validation']['argv']
            self.assertEqual(Path(argv[1]).name, 'main.py')
            expected = repeat.validation_argv(Path(argv[argv.index('--rtl-file') + 1]).parent)
            expected[1] = argv[1]  # The saved run used an isolated child worktree.
            self.assertEqual(argv, expected)
            self.assertEqual(report['validation_stage'], report['validation']['result']['stage'])
            self.assertEqual(report['validation_command'], report['validation']['result']['command'])
            self.assertEqual(report['smoke_only'], report['validation']['result']['smoke_only'])

    def test_exact_validation_argv(self):
        source = Path('/var/tmp/disposable/source')
        self.assertEqual(repeat.validation_argv(source), [
            repeat.sys.executable, str(repeat.ROOT / 'main.py'), '--validate',
            '--processor', 'vexriscv_minimal', '--rtl-file', str(source / 'VexRiscv.v'),
            '--wrapper-path', str(repeat.OVERLAY), '--second-memory',
            '--memory-file', str(repeat.MEMORY), '--simulation-cycles', '4000', '--timeout', '110'])

    def test_persist_records_output_before_later_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            original = repeat.REPORT
            repeat.REPORT = Path(temporary) / 'report.json'
            try:
                report = {'generator_worker': {'returncode': 0, 'stdout': 'raw'},
                          'fresh_output_sha256': repeat.EXPECTED.copy(), 'validation': None}
                repeat.persist(report)
                self.assertEqual(json.loads(repeat.REPORT.read_text()), report)
                self.assertFalse(repeat.REPORT.with_suffix('.json.tmp').exists())
            finally:
                repeat.REPORT = original


if __name__ == '__main__':
    unittest.main()
