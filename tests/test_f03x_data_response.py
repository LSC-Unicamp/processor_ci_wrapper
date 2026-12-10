"""Focused structure and classification check for the finite pinned data probe."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/f03x-data-response-2026-12-10.json'


class DataResponseReportTest(unittest.TestCase):
    def test_pinned_report_and_classification(self):
        report = json.loads(REPORT.read_text())
        self.assertEqual(report['kind'], 'f03x-pinned-custom-data-response')
        self.assertEqual(report['pins'], {
            'source_revision': 'c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81',
            'config_sha256': '35a38a22094b2b1afae40c0203d4d2bb8cdce721ffe8f63e416e5163f8ec436f',
            'patch_sha256': '4298791209a68b4aa4b2287d4b37c827a44eb690cfcdd4b2d833736c643f52cf',
            'overlay_sha256': 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575',
            'image_sha256': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
        })
        self.assertEqual(report['reviewed_translation'], {'PIPELINED_WISHBONE': True})
        self.assertEqual(len(report['selected_source_sha256']), 9)
        self.assertEqual(len(report['private_patched_source_sha256']), 9)
        self.assertEqual(report['compile']['returncode'], 0)
        self.assertEqual(report['elaborate']['returncode'], 0)
        self.assertEqual([x['scenario'] for x in report['runs']], ['single_ack', 'held_low_then_release'])
        states = []
        for run in report['runs']:
            self.assertEqual(run['pins'], report['pins'])
            self.assertEqual(run['private_patched_source_sha256'], report['private_patched_source_sha256'])
            self.assertEqual(run['command']['returncode'], 0)
            self.assertIn('--stop-time=450ns', run['command']['argv'])
            self.assertEqual(len(run['vcd_sha256']), 64)
            self.assertTrue(all(name in run['vcd_paths'] for name in
                                ('data_req_o', 'data_gnt_i', 'data_rvalid_i', 'data_rdata_i')))
            edge = run['edge_result']
            self.assertIn(edge['status'], ('passed', 'failed', 'unavailable'))
            if 'first_store_edge' in edge:
                self.assertEqual(edge['accepted_grant_edge'], edge['first_store_edge'] + 1)
                self.assertIn('accepted_grant_edge', edge['checks'])
            if edge['status'] == 'passed':
                self.assertTrue(all(edge['checks'].values()))
            if edge['status'] == 'failed':
                self.assertIn(False, edge['checks'].values())
            states.append(edge['status'])
        expected = 'passed' if states == ['passed', 'passed'] else 'failed' if 'failed' in states else 'unavailable'
        self.assertEqual(report['status'], expected)
        self.assertEqual(states, ['passed', 'passed'])


if __name__ == '__main__':
    unittest.main()
