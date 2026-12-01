"""Pinned ibex Wrapper stage and explicit overlay final-job regression."""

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


class IbexMainJobTests(unittest.TestCase):
    @unittest.skipUnless(PROCESSOR_CI.is_dir(), 'Pinned RV-Bench unavailable')
    def test_pinned_overlay_identity_fails_closed(self):
        overlay = (PROCESSOR_CI / 'RV-Bench' / 'overlay' / 'ibex' /
                   'wrappers' / 'ibex.sv')
        self.assertEqual(main._checked_sv_overlay(str(overlay), 'ibex',
                                                  'ibex_top'), overlay.resolve())
        for processor, top in (('ibex', 'wrong_top'),
                               ('ibex_min', 'ibex_top')):
            with self.subTest(processor=processor, top=top):
                with self.assertRaises(ValueError):
                    main._checked_sv_overlay(str(overlay), processor, top)
        with TemporaryDirectory() as directory:
            changed = Path(directory) / 'changed.sv'
            changed.write_bytes(overlay.read_bytes() + b'\n// changed\n')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                main._checked_sv_overlay(str(changed), 'ibex', 'ibex_top')
            with self.assertRaises(FileNotFoundError):
                main._checked_sv_overlay(str(changed.parent / 'absent.sv'),
                                         'ibex', 'ibex_top')
        self.assertIsNone(main._checked_sv_overlay(None, 'other', 'other_top'))

    @unittest.skipUnless(shutil.which('verilator') and PROCESSOR_CI.is_dir(),
                         'Pinned sources or Verilator unavailable')
    def test_actual_main_final_job_stage_and_signature_smoke(self):
        with TemporaryDirectory() as directory:
            report_path = Path(directory) / 'ibex.json'
            subprocess.run([
                sys.executable, str(ROOT / 'scripts/cfg02_ibex_main_job_probe.py'),
                '--processor-ci-root', str(PROCESSOR_CI),
                '--output', str(report_path),
            ], cwd=ROOT, check=True, capture_output=True, text=True, timeout=240)
            report = json.loads(report_path.read_text())
        baseline = json.loads((ROOT / 'docs' /
                               'legacy-wrapper-effective-input-baseline.json').read_text())['configs']['ibex']
        self.assertEqual(report['config_sha256'], baseline['config_sha256'])
        self.assertEqual(report['source_revision'], baseline['source_git_revision'])
        self.assertEqual(report['rendered_wrapper_sha256'], report['overlay_sha256'])
        self.assertEqual(report['selected_top'], 'ibex_top')
        self.assertEqual((report['base_files_count'], report['simulation_files_count']),
                         (58, 8))
        self.assertEqual(report['preprocess_selected_sources'], report['base_files'])
        self.assertEqual(len(report['selected_compile_sources']), 65)
        self.assertEqual(len(report['discovered_compile_sources']), 7)
        self.assertEqual(report['frozen_api_comparison']['first_base_order_difference_index'], 30)
        self.assertTrue(report['frozen_api_comparison']['final_argv_inequality_proven_by_source_count'])
        self.assertTrue(report['frozen_api_comparison']['simulation_extra_flag_shared'])
        self.assertTrue(report['frozen_api_comparison']['dual_memory_flag_added_at_main_path'])
        self.assertFalse(report['discover_comparison']['wrapper_preprocess_order_equal_to_discover'])
        self.assertTrue(report['discover_comparison']['tool_version_equal'])
        self.assertFalse(report['discover_comparison']['wrapper_has_explicit_language_flag'])
        self.assertTrue(report['discover_comparison']['discover_has_explicit_language_flag'])
        self.assertTrue(report['discover_comparison']['wrapper_has_simulation_extra_flag'])
        self.assertFalse(report['discover_comparison']['discover_has_simulation_extra_flag'])
        self.assertEqual(report['result']['status'], 'pass')
        self.assertTrue(report['result']['signature_found'])
        self.assertTrue(report['result']['smoke_only'])
        self.assertEqual([call['returncode'] for call in report['final_calls']], [0, 0])
        self.assertEqual(report['preprocess'][0]['returncode'], 0)
        self.assertEqual(report['final_calls'][0]['cwd'], '{BUILD_DIR}')
        self.assertEqual(report['final_calls'][1]['cwd'], '{BUILD_DIR}')
        self.assertIn('-DPIPELINED_WISHBONE', report['final_calls'][0]['argv'])
        self.assertIn('-DENABLE_SECOND_MEMORY', report['final_calls'][0]['argv'])


if __name__ == '__main__':
    unittest.main()
