"""Pure selected-case dispatch controls; no HDL process is launched."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_selected_candidate_matrix as matrix


class MatrixControls(unittest.TestCase):
    def test_existing_pico_split_and_small_sv_routes_are_isolated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            candidate = root / 'candidate.sv'
            candidate.write_text('selected bytes')
            digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
            cases = [{'id': key, 'profile': profile, 'candidate': str(candidate),
                      'candidate_sha256': digest} for key, profile in
                     [('split', 'neo_t09_split'), ('alu', 'pico_alu_raw'),
                      ('bus', 'synthetic_sv_bus')]]
            manifest = root / 'manifest.json'
            manifest.write_text(json.dumps({'schema': matrix.SCHEMA, 'cases': cases}))
            paths = []

            def split(candidate_path, candidate_sha, output, *, build_dir):
                paths.append(output.parent)
                output.write_text('receipt')
                return {'decision': {'status_level': 'failed',
                                     'first_mismatch': {'stage': 'ACK', 'index': 1}}}

            def pico(candidate_path, candidate_sha, build, profile, wait_profile):
                paths.append(build.parent)
                return {'status': 'directed', 'first_mismatch': None,
                        'profile': profile, 'wait_profile': wait_profile,
                        'legacy_signature_status': 'smoke_only'}

            def bus(profile, candidate_path, case_root):
                paths.append(case_root)
                return {'status_level': 'directed', 'first_mismatch': None}

            with (mock.patch.object(matrix.t09, 'execute', side_effect=split),
                  mock.patch.object(matrix.pico, 'qualify', side_effect=pico),
                  mock.patch.object(matrix, 'run_synthetic', side_effect=bus)):
                result = matrix.run_matrix(manifest, root / 'runs')
            self.assertEqual([row['status_level'] for row in result['cases']],
                             ['failed', 'directed', 'directed'])
            self.assertEqual(result['first_failure']['first_mismatch'], {'stage': 'ACK', 'index': 1})
            self.assertEqual(len(set(paths)), 3)
            self.assertTrue((root / 'runs/matrix.json').is_file())
            with self.assertRaisesRegex(ValueError, 'reuse'):
                matrix.run_matrix(manifest, root / 'runs')

    def test_synthetic_plan_uses_existing_classic_oracle_and_rejects_smoke(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            candidate = root / 'candidate.vhd'
            candidate.write_text('selected bytes')

            def validate(cases, **kwargs):
                self.assertTrue(kwargs['is_vhdl'])
                self.assertEqual(len(cases[0].vhdl_expected_ack_events), 4)
                self.assertEqual(cases[0].vhdl_final_write, (0xFC, 0xC0DEF00D))
                (root / 'per_case_report.json').write_text(json.dumps({'first_failure': None}))
                return {'directed': {'status': 'pass', 'stage': 'directed', 'smoke_only': False,
                                     'directed_validation': {'status': 'passed', 'first_mismatch': None,
                                                             'accepted_count': 4, 'response_count': 4}}}

            with (mock.patch.object(matrix, 'run_per_test_validation', side_effect=validate),
                  mock.patch.object(matrix, 'check_argv', return_value=None)):
                self.assertEqual(matrix.run_synthetic('synthetic_vhdl_bus', candidate, root)
                                 ['status_level'], 'directed')
            def smoke(cases, **kwargs):
                (root / 'per_case_report.json').write_text(json.dumps({'first_failure': None}))
                return {'directed': {'status': 'pass', 'stage': 'signature', 'smoke_only': True,
                                     'reason': 'signature only'}}
            with (mock.patch.object(matrix, 'run_per_test_validation', side_effect=smoke),
                  mock.patch.object(matrix, 'check_argv', return_value=None)):
                self.assertEqual(matrix.run_synthetic('synthetic_sv_bus', candidate, root)
                                 ['status_level'], 'failed')

    def test_missing_tool_calls_fail_before_directed_status(self):
        candidate = ROOT / 'tests/fixtures/directed_workload/processorci_top.sv'
        self.assertEqual(matrix.check_argv('synthetic_sv_bus', [], candidate, Path('/tmp/unused'))
                         ['stage'], 'argv')

    def test_bad_candidate_and_unknown_profile_do_not_dispatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            candidate = root / 'candidate.vhd'
            candidate.write_text('abc')
            base = {'id': 'case', 'candidate': str(candidate), 'candidate_sha256': '0' * 64}
            with mock.patch.object(matrix, 'run_synthetic', side_effect=AssertionError('launched')):
                bad = matrix.run_case(dict(base, profile='synthetic_vhdl_bus'), root)
            self.assertEqual(bad['first_mismatch']['stage'], 'candidate')
            actual = hashlib.sha256(candidate.read_bytes()).hexdigest()
            unknown = matrix.run_case(dict(base, profile='cv_act', candidate_sha256=actual), root)
            self.assertEqual(unknown['status_level'], 'unsupported')

    def test_signed_fixed2_profile_forwards_without_inference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            candidate = root / 'candidate.sv'
            candidate.write_text('selected bytes')
            case = {'id': 'signed', 'profile': 'pico_alu_raw',
                    'pico_profile': 'signed_srai', 'pico_wait_profile': 'fixed2',
                    'candidate': str(candidate),
                    'candidate_sha256': hashlib.sha256(candidate.read_bytes()).hexdigest()}
            with mock.patch.object(matrix.pico, 'qualify', return_value={
                    'status': 'directed', 'profile': 'signed_srai',
                    'wait_profile': 'fixed2', 'first_mismatch': None}) as delegated:
                result = matrix.run_case(case, root)
            self.assertEqual(result['status_level'], 'directed')
            self.assertEqual(result['selected_wait_profile'], 'fixed2')
            delegated.assert_called_once_with(candidate, case['candidate_sha256'],
                                              root / 'signed/build', 'signed_srai', 'fixed2')
            with mock.patch.object(matrix.pico, 'qualify', side_effect=AssertionError('launched')):
                unsupported = matrix.run_case(dict(case, id='unknown', pico_wait_profile='fixed9'), root)
            self.assertEqual(unsupported['status_level'], 'unsupported')

    def test_small_fetch_subword_control_routes_keep_modes_and_first_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            candidate = root / 'candidate.sv'
            candidate.write_text('selected bytes')
            digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
            base = {'candidate': str(candidate), 'candidate_sha256': digest}
            cases = [dict(base, id='fetch0', profile='pico_fetch'),
                     dict(base, id='fetch80', profile='pico_fetch',
                          pico_fetch_mode='nonzero_0x80'),
                     dict(base, id='reset', profile='pico_fetch',
                          pico_fetch_mode='reset_reassert'),
                     dict(base, id='subword', profile='pico_subword'),
                     dict(base, id='control', profile='pico_control')]
            manifest = root / 'manifest.json'
            manifest.write_text(json.dumps({'schema': matrix.SCHEMA, 'cases': cases}))

            def fetch(path, sha, run_root, profile, reset):
                return {'status': 'directed', 'first_mismatch': None,
                        'profile': profile, 'reset_reassert': reset}

            def subword(path, sha, run_root):
                return {'status': 'failed', 'first_mismatch':
                        {'path': 'terminal.gprs', 'index': 2}}

            with (mock.patch.object(matrix.pico_fetch, 'qualify', side_effect=fetch) as fetch_run,
                  mock.patch.object(matrix.pico_subword, 'qualify', side_effect=subword) as subword_run,
                  mock.patch.object(matrix.pico_control, 'qualify', return_value={
                      'status': 'directed', 'first_mismatch': None}) as control_run):
                result = matrix.run_matrix(manifest, root / 'runs')
            self.assertEqual([row['status_level'] for row in result['cases']],
                             ['directed', 'directed', 'directed', 'failed', 'directed'])
            self.assertEqual(result['first_failure']['first_mismatch'],
                             {'path': 'terminal.gprs', 'index': 2})
            self.assertEqual([row['selected_fetch_mode'] for row in result['cases'][:3]],
                             ['zero', 'nonzero_0x80', 'reset_reassert'])
            self.assertEqual([call.args[2:] for call in fetch_run.call_args_list], [
                (root / 'runs/fetch0/build', 'zero', False),
                (root / 'runs/fetch80/build', 'nonzero_0x80', False),
                (root / 'runs/reset/build', 'zero', True)])
            subword_run.assert_called_once_with(candidate, digest, root / 'runs/subword/build')
            control_run.assert_called_once_with(candidate, digest, root / 'runs/control/build')
            for case in cases:
                self.assertTrue((root / 'runs' / case['id'] / 'receipt.json').is_file())
            with mock.patch.object(matrix.pico_fetch, 'qualify', side_effect=AssertionError('launched')):
                bad = matrix.run_case(dict(cases[1], id='bad', pico_fetch_mode='unknown'), root)
            self.assertEqual(bad['status_level'], 'unsupported')
            self.assertFalse((root / 'bad').exists())

    def test_manifest_rejects_unsafe_ids_and_unpinned_paths_before_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / 'manifest.json'
            candidate = {'id': '../escape', 'profile': 'neo_t09_split',
                         'candidate': '/tmp/candidate', 'candidate_sha256': '0' * 64}
            manifest.write_text(json.dumps({'schema': matrix.SCHEMA, 'cases': [candidate]}))
            with self.assertRaisesRegex(ValueError, 'unsafe'):
                matrix.run_matrix(manifest, root / 'runs')
            self.assertFalse((root / 'runs').exists())
            candidate['id'] = 'good'
            candidate['candidate'] = 'relative.sv'
            manifest.write_text(json.dumps({'schema': matrix.SCHEMA, 'cases': [candidate]}))
            with self.assertRaisesRegex(ValueError, 'absolute path'):
                matrix.run_matrix(manifest, root / 'runs')


if __name__ == '__main__':
    unittest.main()
