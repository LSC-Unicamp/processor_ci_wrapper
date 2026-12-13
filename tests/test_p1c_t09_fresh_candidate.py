"""Pure controls for a fresh, hash-pinned directed T09 candidate run."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_t09_fresh_candidate as route


class FreshT09Controls(unittest.TestCase):
    def test_selected_current_candidate_preflight(self):
        candidate = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'
        pins = route.preflight(candidate, route.digest(candidate))
        self.assertEqual(pins[str(candidate.resolve())], route.digest(candidate))
        self.assertEqual(len(pins), 26)

    def test_changed_candidate_and_nonregular_fail_before_build(self):
        candidate = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'
        with self.assertRaisesRegex(ValueError, 'candidate SHA-256 mismatch'):
            route.preflight(candidate, '0' * 64)
        with self.assertRaisesRegex(ValueError, 'regular pinned file'):
            route.preflight(Path('/tmp/does-not-exist-t09-candidate'), '0' * 64)

    def test_source_drift_fails_before_build(self):
        candidate = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'
        with mock.patch.dict(route.PINS, {route.CONFIG: '0' * 64}):
            with self.assertRaisesRegex(ValueError, 'pinned validation input changed'):
                route.preflight(candidate, route.digest(candidate))

    def test_directed_requires_all_qualified_fields(self):
        result = {'status': 'pass', 'stage': 'directed', 'smoke_only': False,
                  'directed_validation': {'status': 'passed', 'observed_count': 2,
                                          'first_mismatch': None}}
        batch = {'first_failure': None}
        self.assertEqual(route.classify(result, batch)['status_level'], 'directed')
        for change in ({'smoke_only': True}, {'status': 'fail'}, {'stage': 'smoke'}):
            self.assertEqual(route.classify(dict(result, **change), batch)['status_level'], 'failed')
        for change in ({'status': 'failed'}, {'observed_count': 1},
                       {'first_mismatch': {'index': 1, 'field': 'rdata'}}):
            mutated = dict(result, directed_validation=dict(result['directed_validation'], **change))
            self.assertEqual(route.classify(mutated, batch)['status_level'], 'failed')
        failure = {'test_id': 't09_split', 'status_level': 'failed', 'stage': 'sim'}
        self.assertEqual(route.classify(result, {'first_failure': failure})['first_mismatch'], failure)

    def test_missing_or_wrong_tool_sequence_fails_closed(self):
        candidate = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'
        build = Path('/tmp/p1c-test-fresh-build')
        self.assertEqual(route.check_calls([], candidate, build)['field'], 'call_count')
        wrong = [{'argv': ['ghdl', '-r'], 'returncode': 0}] * 4
        self.assertEqual(route.check_calls(wrong, candidate, build)['index'], 0)


if __name__ == '__main__':
    unittest.main()
