"""Pure pin-gate and comparison checks for the P2-C typed-route repeat.

These tests never launch GHDL, never read the RV-Bench checkout and never run
the repeat job; they exercise only the pure gate/comparison functions of
scripts/p2c_f03x_typed_repeat.py with fabricated data.
"""
import unittest

import scripts.p4c_f03x_typed_route_compare as accepted
from scripts import p2c_f03x_typed_repeat as repeat


def saved_pins():
    return {'config': 'a' * 64, 'patch': 'b' * 64, 'overlay': 'c' * 64,
            'manifest': 'd' * 64, 'main_py': 'e' * 64, 'revision': 'f' * 40,
            'selected_source_sha256': [
                {'path': f'klessydra-f0-3th/S{i}.vhd', 'sha256': f'{i}' * 64}
                for i in range(9)]}


def live_values(pins):
    return {'config': pins['config'], 'patch': pins['patch'],
            'overlay': pins['overlay'], 'manifest': pins['manifest'],
            'main_py': pins['main_py'], 'revision': pins['revision'],
            'selected_sources': [{'path': item['path'], 'sha256': item['sha256']}
                                 for item in pins['selected_source_sha256']]}


def successful_case():
    return {'selected_sources': ['{SOURCE_ROOT}/klessydra-f0-3th/A.vhd'],
            'source_libraries': None, 'work_library': None, 'vhdl_standard': '08',
            'flags': ['-fsynopsys'], 'generic': {'PIPELINED_WISHBONE': True},
            'generic_types': {'PIPELINED_WISHBONE': 'bool'},
            'calls': [{'argv': ['ghdl', '-i', '{BUILD_DIR}/memory.vhd'],
                       'returncode': 0}],
            'validator': {'status': 'pass', 'smoke_only': True},
            'exception': None, 'artifact': True,
            'wrapper_sha256': repeat.ACCEPTED_WRAPPER_SHA256,
            'harness_generic': True, 'duration_seconds': 0.2,
            'route_controls': {'typed_vhdl_binding': 'pinned manifest'}}


class P2cTypedRepeatGateTests(unittest.TestCase):
    def test_gate_drifts_covers_only_boundary_pins(self):
        pins = saved_pins()
        self.assertEqual(repeat.gate_drifts(pins, live_values(pins)), [])
        for key in ('config', 'patch', 'overlay', 'manifest', 'main_py', 'revision'):
            live = live_values(pins)
            live[key] = '0' * len(live[key])
            drifts = repeat.gate_drifts(pins, live)
            self.assertEqual(len(drifts), 1, key)
            self.assertTrue(drifts[0].startswith(key + ':'), drifts[0])
        live = live_values(pins)
        live['selected_sources'][3]['sha256'] = '9' * 64
        drifts = repeat.gate_drifts(pins, live)
        self.assertEqual(len(drifts), 1)
        self.assertTrue(drifts[0].startswith('selected_sources[3]:'), drifts[0])
        live = live_values(pins)
        live['selected_sources'] = live['selected_sources'][:4]
        self.assertTrue(repeat.gate_drifts(pins, live)[0]
                        .startswith('selected_sources: live count 4 != saved count 9'))
        # Wrapper HEAD is execution identity, never a gate input.
        self.assertNotIn('wrapper_head', live_values(pins))


class P2cTypedRepeatComparisonTests(unittest.TestCase):
    def test_projection_and_success_criteria(self):
        case = successful_case()
        self.assertNotIn('duration_seconds', repeat.COMPARISON_FIELDS)
        projection = repeat.comparable(case)
        self.assertNotIn('duration_seconds', projection)
        self.assertNotIn('route_controls', projection)
        self.assertEqual(accepted.differences(projection, repeat.comparable(dict(case))), [])
        changed = dict(case, wrapper_sha256='0' * 64)
        diffs = accepted.differences(repeat.comparable(changed), projection)
        self.assertEqual([item['path'] for item in diffs], ['wrapper_sha256'])
        self.assertEqual(diffs[0]['classification'], 'wrapper_artifact')
        success = repeat.repeat_success(case)
        self.assertTrue(all(success.values()), success)
        for key, broken in (
                ('artifact', dict(case, artifact=False)),
                ('no_exception', dict(case, exception={'type': 'TimeoutError'})),
                ('validator_pass', dict(case, validator={'status': 'runtime_error',
                                                         'smoke_only': True})),
                ('smoke_only', dict(case, validator={'status': 'pass',
                                                     'smoke_only': False})),
                ('wrapper_sha256_exact', dict(case, wrapper_sha256='0' * 64))):
            self.assertFalse(all(repeat.repeat_success(broken).values()), key)
            self.assertFalse(repeat.repeat_success(broken)[key], key)


class P2cTypedRepeatLeafTests(unittest.TestCase):
    def test_leaf_differences_localize_argv_and_absent_tails(self):
        left = {'calls': [{'argv': ['ghdl', '-i', 'keep', 'same']},
                          {'argv': ['ghdl', '-m']}],
                'validator': {'status': 'pass'}}
        right = {'calls': [{'argv': ['ghdl', '-i', 'keep', 'different']},
                           {'argv': ['ghdl', '-m'], 'extra': 1}],
                 'validator': {'status': 'pass'}}
        leaves = repeat.leaf_differences(left, right)
        self.assertEqual([item['path'] for item in leaves],
                         ['calls[0].argv[3]', 'calls[1].extra'])
        self.assertEqual(leaves[0]['classification'], 'executed_ghdl_argv_or_result')
        self.assertEqual(leaves[0]['repeat'], 'same')
        self.assertEqual(leaves[0]['accepted_saved'], 'different')
        self.assertEqual(leaves[1]['repeat'], '<absent>')
        self.assertEqual(leaves[1]['accepted_saved'], 1)
        self.assertEqual(leaves[1]['classification'], 'executed_ghdl_argv_or_result')
        self.assertEqual(repeat.leaf_differences(left, left), [])
        nested = {'validator': {'status': 'pass', 'smoke_only': True}}
        other = {'validator': {'status': 'pass', 'smoke_only': False}}
        leaves = repeat.leaf_differences(nested, other)
        self.assertEqual(leaves[0]['path'], 'validator.smoke_only')
        self.assertEqual(leaves[0]['classification'], 'validator_outcome')


if __name__ == '__main__':
    unittest.main()
