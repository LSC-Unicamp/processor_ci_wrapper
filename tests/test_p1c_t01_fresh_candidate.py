"""Focused pure controls for the pinned fresh T01 reset candidate route."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_t01_fresh_candidate as route

CANDIDATE_SHA = 'e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2'


def saved():
    report = json.loads(gzip.decompress(route.replay.REPORT.read_bytes()))
    report['private_wrapper_sha256'] = CANDIDATE_SHA
    raw = gzip.decompress(route.replay.STDOUT.read_bytes()).decode()
    baseline = json.loads(gzip.decompress(route.replay.BASELINE.read_bytes()))
    return report, raw, baseline


class FreshT01Controls(unittest.TestCase):
    def setUp(self):
        self.manifest, self.cases, *_ = route.breadth.preflight(route.BENCH)
        self.item = self.cases['I-sw-00']
        key = f'{self.manifest["rv_bench_revision"]}:{route.breadth.passive.prior.OLD_PATH}'
        self.candidate_bytes = route.breadth.passive.prior.git(route.BENCH, 'show', key)
        self.assertEqual(route.breadth.sha(self.candidate_bytes), CANDIDATE_SHA)

    def decision(self, report, raw, baseline):
        return route.classify(raw, report, baseline, self.item, runner_exit=1,
                              candidate_sha256=CANDIDATE_SHA)

    def test_saved_reset_specific_oracle_directs_only_full_response_and_state(self):
        report, raw, baseline = saved()
        decision = self.decision(report, raw, baseline)
        self.assertEqual(decision['status_level'], 'directed')
        self.assertIsNone(decision['first_mismatch'])
        self.assertEqual(decision['raw_runner_status'], 'capture_error')
        self.assertEqual(decision['oracle']['wb_epoch_accept_completion']['post_reset']['data']['completed'], 531)

    def test_candidate_and_reset_mutations_fail_closed(self):
        report, raw, baseline = saved()
        report['private_wrapper_sha256'] = '0' * 64
        self.assertEqual(self.decision(report, raw, baseline)['first_mismatch']['stage'], 'candidate')
        report['private_wrapper_sha256'] = CANDIDATE_SHA
        report['commands'][0]['returncode'] = 1
        self.assertEqual(self.decision(report, raw, baseline)['first_mismatch']['stage'], 'job')
        report, raw, baseline = saved()
        self.assertEqual(self.decision(report, raw.replace('RESET_MARK:41,0', 'RESET_MARK:41,1', 1), baseline)
                         ['first_mismatch']['stage'], 'reset_oracle')

    def test_effective_job_mutation_is_first_mismatch(self):
        report, raw, baseline = saved()
        self.assertIsNone(route.check_job(report))
        report['commands'][0]['argv'].append('--no-assert-again')
        decision = self.decision(report, raw, baseline)
        self.assertEqual(decision['status_level'], 'failed')
        self.assertEqual(decision['first_mismatch']['field'], 'argv_or_result')

    def test_fresh_candidate_selected_once_without_hdl(self):
        with tempfile.TemporaryDirectory() as temporary:
            candidate = Path(temporary) / 'candidate.sv'
            candidate.write_bytes(self.candidate_bytes)
            output = Path(temporary) / 'receipt.json.gz'

            def fake_run(_bench, name, path):
                self.assertEqual(name, 'I-sw-00')
                key = f'{self.manifest["rv_bench_revision"]}:{route.breadth.passive.prior.OLD_PATH}'
                self.assertEqual(route.breadth.passive.prior.git(route.BENCH, 'show', key),
                                 candidate.read_bytes())
                self.assertIs(route.breadth.observed_top, route.reset_top_compat)
                self.assertIs(route.breadth.passive.monitor_cpp_after_tohost, route.reset.reset_cpp)
                report, raw, _ = saved()
                path.write_bytes(gzip.compress(json.dumps(report).encode()))
                path.with_suffix('.stdout.gz').write_bytes(gzip.compress(raw.encode()))
                return 1

            with mock.patch.object(route.breadth, 'run_case', side_effect=fake_run):
                receipt = route.execute(candidate, CANDIDATE_SHA, output)
            self.assertEqual(receipt['decision']['status_level'], 'directed')
            self.assertEqual(receipt['selected_wrapper_count'], 1)
            self.assertTrue(output.with_suffix('.decision.json').is_file())
            with self.assertRaisesRegex(ValueError, 'refusing to replace'):
                route.execute(candidate, CANDIDATE_SHA, output)

    def test_bad_candidate_pin_rejects_before_runner(self):
        with tempfile.TemporaryDirectory() as temporary:
            candidate = Path(temporary) / 'candidate.sv'
            candidate.write_bytes(self.candidate_bytes)
            with self.assertRaisesRegex(ValueError, 'candidate SHA-256 mismatch'):
                route.preflight(candidate, '0' * 64)

    def test_current_runner_reset_top_signature_and_feature_rejection(self):
        base = route.breadth.preflight(route.BENCH)[2]
        top = route.reset_top_compat(base, self.item['tohost'], capture_jalr=False,
                                     wait_profile=None, diagnose_fixed2=False,
                                     drain_tohost=False, capture_subword_loads=False)
        self.assertIn('RESET_SAMPLE:', top)
        with self.assertRaisesRegex(ValueError, 'only zero-delay'):
            route.reset_top_compat(base, self.item['tohost'], wait_profile='fixed2')


if __name__ == '__main__':
    unittest.main()
