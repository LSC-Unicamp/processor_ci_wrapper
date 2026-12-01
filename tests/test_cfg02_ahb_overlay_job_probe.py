"""Pinned real GHDL comparison for the existing GRLIB AHB overlay wrappers."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
PROCESSOR_CI = Path('/home/gabcro/Code/Processor_CI')


class AhbOverlayJobProbeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ghdl') and PROCESSOR_CI.is_dir(),
                         'Pinned sources or GHDL unavailable')
    def test_pinned_overlay_final_ghdl_jobs(self):
        with TemporaryDirectory() as directory:
            report_path = Path(directory) / 'jobs.json'
            subprocess.run([
                sys.executable, str(ROOT / 'scripts/cfg02_ahb_overlay_job_probe.py'),
                '--processor-ci-root', str(PROCESSOR_CI),
                '--output', str(report_path),
            ], cwd=ROOT, capture_output=True, text=True, check=True, timeout=180)
            report = json.loads(report_path.read_text())

        baseline = json.loads((PROCESSOR_CI / 'coordination' /
                               'cfg02-legacy-baseline-v1.json').read_text())['cases']
        self.assertEqual(report['kind'], 'cfg02-ahb-overlay-final-ghdl-comparison')
        for name, total, count in (('NOEL-V', 108, 15), ('ReonV', 109, 17)):
            with self.subTest(name=name):
                case = report['cases'][name]
                self.assertEqual(case['config_sha256'], baseline[name]['file_sha256'])
                self.assertEqual(case['frozen']['wrapper_sha256'],
                                 case['current']['wrapper_sha256'])
                self.assertEqual(case['frozen']['status'], 'compile_error')
                self.assertEqual(case['current']['status'], 'runtime_error')
                self.assertFalse(case['current']['signature_found'])
                self.assertEqual(len(case['current']['calls']), count)
                current = case['current']['calls']
                self.assertTrue(all(call['returncode'] == 0 for call in current[:-1]))
                self.assertEqual(current[-1]['returncode'], 1)
                self.assertIn('Timeout waiting for expected output',
                              current[-1]['stdout_tail'])
                observed = []
                for call in current:
                    command = call['argv']
                    self.assertEqual(call['cwd'], '{BUILD_DIR}')
                    self.assertIn('--std=93c', command)
                    self.assertIn('-Wno-hide', command)
                    if command[:2] != ['ghdl', '-i']:
                        continue
                    library = next(token.removeprefix('--work=') for token in command
                                   if token.startswith('--work='))
                    observed.extend({'file': token.removeprefix('{SOURCE_ROOT}/'),
                                     'library': library}
                                    for token in command
                                    if token.startswith('{SOURCE_ROOT}/'))
                self.assertEqual(len(observed), total)
                self.assertEqual(observed, baseline[name]['present']['files'])
                self.assertIn('--std=08', case['frozen']['calls'][0]['argv'])
                self.assertIn('--work=work', case['frozen']['calls'][0]['argv'])
                frozen_sources = [
                    token.removeprefix('{SOURCE_ROOT}/')
                    for token in case['frozen']['calls'][0]['argv']
                    if token.startswith('{SOURCE_ROOT}/')
                ]
                self.assertEqual(
                    frozen_sources,
                    [item['file'] for item in baseline[name]['present']['files']],
                )


if __name__ == '__main__':
    unittest.main()
