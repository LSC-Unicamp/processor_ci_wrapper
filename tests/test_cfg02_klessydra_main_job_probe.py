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

    @unittest.skipUnless(shutil.which('ghdl') and PROCESSOR_CI.is_dir(),
                         'Pinned sources or GHDL unavailable')
    def test_real_main_jobs_preserve_remaining_flags_and_report_failure(self):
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
                self.assertEqual((case['status'], case['stage']),
                                 ('compile_error', 'compile'))
                self.assertFalse(case['signature_found'])
                self.assertEqual(len(case['calls']), 1)
                command = case['calls'][0]
                self.assertEqual(command['cwd'], '{BUILD_DIR}')
                self.assertEqual(command['returncode'], 1)
                self.assertNotIn('--latches', command['argv'])
                self.assertIn('-DPIPELINED_WISHBONE', command['argv'])
                self.assertIn("unknown command option '-DPIPELINED_WISHBONE'",
                              command['stderr_tail'])
                for flag in case['effective_extra_flags']:
                    self.assertIn(flag, command['argv'])
        self.assertEqual(report['cases']['F03x']['wrapper_selection'], 'pinned_overlay')
        self.assertEqual(report['cases']['F03x']['rendered_wrapper_sha256'],
                         report['cases']['F03x']['overlay_sha256'])
        self.assertEqual(report['cases']['T02x']['wrapper_selection'], 'generated')
        self.assertEqual(report['cases']['T02x']['rendered_wrapper_sha256'],
                         old_t02x['current']['wrapper_sha256'])


if __name__ == '__main__':
    unittest.main()
