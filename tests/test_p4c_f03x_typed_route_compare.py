"""Saved two-job evidence checks; these tests do not launch GHDL."""
import hashlib
import json
import subprocess
import unittest
from pathlib import Path

from scripts.p4c_f03x_typed_route_compare import differences

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/p4c-f03x-typed-route-compare-2026-12-10.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class F03xTypedRouteCompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(REPORT.read_text())

    def test_saved_pins_and_two_executed_jobs(self):
        report = self.report
        pins = report['pins']
        self.assertEqual(pins['wrapper_base'], '4c3cb7fc9fa88a7cdbe8c33d166f0449c2430640')
        self.assertEqual(pins['revision'], 'c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81')
        archived_main = subprocess.check_output(
            ['git', 'show', f"{pins['wrapper_base']}:main.py"], cwd=ROOT)
        self.assertEqual(pins['main_py'], hashlib.sha256(archived_main).hexdigest())
        for key in ('config', 'patch', 'overlay'):
            self.assertEqual(pins[key], digest(pins[key + '_path']))
        self.assertEqual(pins['manifest'], digest(ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'))
        self.assertEqual(pins['neutral_shadow']['schema_version'], '1.2.0')
        self.assertEqual(pins['neutral_shadow_sha256'], hashlib.sha256(
            json.dumps(pins['neutral_shadow']).encode()).hexdigest())
        self.assertEqual(pins['neutral_shadow']['integration']['wrapper']['vhdl_generics'],
                         {'PIPELINED_WISHBONE': True})
        self.assertEqual(len(pins['selected_source_sha256']), 9)
        for entry in pins['selected_source_sha256']:
            self.assertEqual(entry['sha256'], digest(Path(pins['source_path']) / entry['path']))
        self.assertEqual(report['limits'], {'ghdl_builds': 2, 'serial': True,
                                            'seconds_per_job': 120})
        self.assertEqual(set(report['cases']), {'interim', 'typed'})
        self.assertEqual(report['cases']['interim']['route_controls'],
                         {'f03x_checked_binding': True,
                          'ghdl_omit_verilator_latches': True,
                          'ghdl_pipelined_wishbone_generic': True})
        self.assertEqual(report['cases']['typed']['route_controls'],
                         {'typed_vhdl_binding': 'pinned manifest',
                          'neutral_core_config': 'authored 1.2 shadow',
                          'ghdl_omit_verilator_latches': True})
        for case in report['cases'].values():
            self.assertIsNone(case['exception'])
            self.assertEqual(case['validator']['status'], 'pass')
            self.assertEqual(case['validator']['stage'], 'signature')
            self.assertTrue(case['validator']['smoke_only'])
            self.assertTrue(case['artifact'])
            self.assertEqual(case['wrapper_sha256'], pins['overlay'])
            self.assertEqual(case['generic'], {'PIPELINED_WISHBONE': True})
            self.assertEqual(case['generic_types'], {'PIPELINED_WISHBONE': 'bool'})
            self.assertTrue(case['harness_generic'])
            self.assertEqual(case['source_libraries'], None)
            self.assertEqual(len(case['selected_sources']), 9)
            self.assertEqual([path.removeprefix('{SOURCE_ROOT}/')
                              for path in case['selected_sources']],
                             [entry['path'] for entry in pins['selected_source_sha256']])
            self.assertEqual([call['argv'][1] for call in case['calls']], ['-i', '-m', '-r'])
            self.assertEqual([call['returncode'] for call in case['calls']], [0, 0, 0])
        self.assertEqual(report['comparison'], {'availability': 'available',
                                                 'equal': True, 'differences': []})
        self.assertEqual(report['cases']['interim']['calls'], report['cases']['typed']['calls'])

    def test_changed_runtime_argv_is_classified(self):
        before = {'calls': [{'argv': ['ghdl', '-r', 'verification_tb']}]}
        after = {'calls': [{'argv': ['ghdl', '-r', 'different_tb']}]}
        diff = differences(before, after)
        self.assertEqual(len(diff), 1)
        self.assertEqual(diff[0]['path'], 'calls')
        self.assertEqual(diff[0]['classification'], 'executed_ghdl_argv_or_result')
        self.assertNotEqual(diff[0]['interim'], diff[0]['typed'])


if __name__ == '__main__':
    unittest.main()
