"""Focused pinned F03x/T02x GHDL compatibility and actual-job checks."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import main


ROOT = Path(__file__).resolve().parents[1]
PROCESSOR_CI = Path('/home/gabcro/Code/Processor_CI')


class KlessydraMainJobTests(unittest.TestCase):
    def test_only_reviewed_latches_token_is_omitted_per_run(self):
        flags = ['-frelaxed', '-Wno-hide', '-fsynopsys', '--latches']
        self.assertEqual(main._ghdl_compatible_flags(
            flags, 'F03x', 'klessydra_f0_3th_core', True,
        ), flags[:-1])
        self.assertEqual(flags[-1], '--latches')
        self.assertEqual(main._ghdl_compatible_flags(
            flags, 'F03x', 'klessydra_f0_3th_core', False,
        ), flags)
        self.assertEqual(main._ghdl_compatible_flags(
            ['--latches'], 'T02x', 'klessydra_t0_2th_core', True,
        ), [])
        for processor, top, values in (
            ('ibex', 'ibex_top', ['--latches']),
            ('F03x', 'wrong', ['--latches']),
            ('F03x', 'klessydra_f0_3th_core', []),
            ('T02x', 'klessydra_t0_2th_core', ['--latches', '--latches']),
        ):
            with self.subTest(processor=processor, top=top, values=values):
                with self.assertRaises(ValueError):
                    main._ghdl_compatible_flags(values, processor, top, True)

    def test_pipelined_flag_becomes_typed_generic_only_for_reviewed_pairs(self):
        flags = ['-DPIPELINED_WISHBONE', '-Wno-hide']
        self.assertEqual(main._ghdl_pipelined_generic(
            flags, 'F03x', 'klessydra_f0_3th_core', True,
        ), (['-Wno-hide'], {'PIPELINED_WISHBONE': True}))
        self.assertEqual(flags, ['-DPIPELINED_WISHBONE', '-Wno-hide'])
        self.assertEqual(main._ghdl_pipelined_generic(
            flags, 'F03x', 'klessydra_f0_3th_core', False,
        ), (flags, None))
        self.assertEqual(main._ghdl_pipelined_generic(
            ['-DPIPELINED_WISHBONE'], 'T02x', 'klessydra_t0_2th_core', True,
        ), ([], {'PIPELINED_WISHBONE': True}))
        for processor, top, values in (
            ('ibex', 'ibex_top', ['-DPIPELINED_WISHBONE']),
            ('T02x', 'wrong', ['-DPIPELINED_WISHBONE']),
            ('F03x', 'klessydra_f0_3th_core', []),
            ('T02x', 'klessydra_t0_2th_core', ['-DPIPELINED_WISHBONE'] * 2),
        ):
            with self.subTest(processor=processor, top=top, values=values):
                with self.assertRaises(ValueError):
                    main._ghdl_pipelined_generic(values, processor, top, True)
        with TemporaryDirectory() as directory:
            missing = Path(directory) / 'missing.vhd'
            missing.write_text('entity processorci_top is end entity;')
            with self.assertRaisesRegex(ValueError, 'lacks boolean'):
                main._require_pipelined_vhdl_generic(missing)

    @unittest.skipUnless(shutil.which('ghdl') and PROCESSOR_CI.is_dir(),
                         'Pinned sources or GHDL unavailable')
    def test_real_main_jobs_forward_generic_and_report_outcomes(self):
        with TemporaryDirectory() as directory:
            report_path = Path(directory) / 'jobs.json'
            subprocess.run([
                sys.executable, str(ROOT / 'scripts/cfg02_klessydra_main_job_probe.py'),
                '--processor-ci-root', str(PROCESSOR_CI),
                '--output', str(report_path),
            ], cwd=ROOT, check=True, capture_output=True, text=True, timeout=120)
            report = json.loads(report_path.read_text())
        baseline = json.loads((ROOT / 'docs' /
                               'legacy-wrapper-effective-input-baseline.json').read_text())['configs']
        old_t02x = json.loads((ROOT / 'docs' /
                               'cfg02-wrapper-t02x-actual-job.json').read_text())
        for name, count in (('F03x', 9), ('T02x', 7)):
            with self.subTest(name=name):
                case = report['cases'][name]
                self.assertEqual(case['config_sha256'], baseline[name]['config_sha256'])
                self.assertEqual(case['source_revision'], baseline[name]['source_git_revision'])
                self.assertEqual(len(case['selected_files']), count)
                self.assertEqual(case['selected_files'], baseline[name]['wrapper_selected_rtl'])
                self.assertEqual(case['authored_extra_flags'].count('--latches'), 1)
                self.assertEqual(case['effective_extra_flags'],
                                 [flag for flag in case['authored_extra_flags']
                                  if flag != '--latches'])
                self.assertEqual(case['simulation_extra_flags'], ['-DPIPELINED_WISHBONE'])
                self.assertEqual(case['effective_simulation_extra_flags'], [])
                self.assertEqual(case['selected_vhdl_generic_map'],
                                 {'PIPELINED_WISHBONE': True})
                self.assertTrue(case['wrapper_declares_pipelined_generic'])
                self.assertTrue(case['harness_forwards_pipelined_true'])
                self.assertTrue(case['harness_has_dual_memory_ports'])
                self.assertEqual(len(case['calls']), 3)
                self.assertTrue(all(call['cwd'] == '{BUILD_DIR}'
                                    for call in case['calls']))
                self.assertTrue(all('--latches' not in call['argv'] and
                                    '-DPIPELINED_WISHBONE' not in call['argv']
                                    for call in case['calls']))
                for flag in case['effective_extra_flags']:
                    self.assertIn(flag, case['calls'][0]['argv'])
        self.assertEqual(report['cases']['F03x']['wrapper_selection'], 'pinned_overlay')
        self.assertEqual(report['cases']['F03x']['rendered_wrapper_sha256'],
                         report['cases']['F03x']['overlay_sha256'])
        self.assertEqual((report['cases']['F03x']['status'],
                          report['cases']['F03x']['stage']), ('pass', 'signature'))
        self.assertEqual([call['returncode'] for call in report['cases']['F03x']['calls']],
                         [0, 0, 0])
        self.assertTrue(report['cases']['F03x']['signature_found'])
        self.assertTrue(report['cases']['F03x']['smoke_only'])
        self.assertEqual(report['cases']['T02x']['wrapper_selection'], 'generated')
        self.assertEqual(report['cases']['T02x']['prior_current_wrapper_diff'],
                         "fetch_enable_i: 1'b1 -> '1' only")
        self.assertTrue(report['cases']['T02x']['prior_current_argv_equal_except_selected_flags'])
        self.assertNotEqual(report['cases']['T02x']['rendered_wrapper_sha256'],
                            old_t02x['current']['wrapper_sha256'])
        self.assertEqual((report['cases']['T02x']['status'],
                          report['cases']['T02x']['stage']), ('runtime_error', 'runtime'))
        self.assertEqual([call['returncode'] for call in report['cases']['T02x']['calls']],
                         [0, 0, 1])
        self.assertIn('Timeout waiting for expected output',
                      report['cases']['T02x']['calls'][-1]['stdout_tail'])
        self.assertFalse(report['cases']['T02x']['signature_found'])
        self.assertEqual(report['cases']['T02x']['authored_connections']['fetch_enable_i'],
                         "1'b1")
        self.assertEqual(report['cases']['T02x']['effective_connections']['fetch_enable_i'],
                         "'1'")
        self.assertEqual(report['cases']['T02x']['clock_en_binding_observation'], {
            'authored': "1'b1", 'generated': 'clk_core', 'pinned_overlay': "'1'",
        })


if __name__ == '__main__':
    unittest.main()
