"""Focused real GHDL comparison of one pinned final Wrapper job."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
RV_ROOT = Path('/home/gabcro/Code/Processor_CI/RV-Bench')


class ActualJobProbeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ghdl') and RV_ROOT.is_dir(),
                         'Pinned RV-Bench checkout or GHDL unavailable')
    def test_t02x_frozen_and_current_final_argv(self):
        with TemporaryDirectory() as directory:
            report_path = Path(directory) / 'comparison.json'
            subprocess.run([
                sys.executable, str(ROOT / 'scripts/cfg02_actual_job_probe.py'),
                '--processor-ci-root', str(RV_ROOT.parent),
                '--output', str(report_path),
            ], cwd=ROOT, capture_output=True, text=True, timeout=60, check=True)
            report = json.loads(report_path.read_text())

        baseline = json.loads((ROOT / 'docs/legacy-wrapper-effective-input-baseline.json')
                              .read_text())['configs']['T02x']
        self.assertTrue(report['same_config_and_source'])
        self.assertTrue(report['same_argv'])
        self.assertTrue(report['same_outcome_status'])
        self.assertFalse(report['same_wrapper_bytes'])
        self.assertEqual(report['frozen']['config_sha256'], baseline['config_sha256'])
        self.assertEqual(report['current']['source_revision'], baseline['source_git_revision'])
        self.assertEqual(report['current']['authored_inputs']['generic_map_state'], 'omitted')
        self.assertIsNone(report['current']['authored_inputs']['selected_generic_map'])
        self.assertEqual(report['current']['authored_inputs']['work_library_state'], 'omitted')
        for label in ('frozen', 'current'):
            job = report[label]
            self.assertEqual(len(job['commands']), 1)
            command = job['commands'][0]
            self.assertEqual(command['cwd'], '{BUILD_DIR}')
            self.assertEqual(command['returncode'], 1)
            self.assertIn("unknown command option '--latches'", command['stderr_tail'])
            self.assertIn('--latches', command['argv'])
            self.assertIn('-DPIPELINED_WISHBONE', command['argv'])
            selected = [token.removeprefix('{SOURCE_ROOT}/') for token in command['argv']
                        if token.startswith('{SOURCE_ROOT}/')]
            self.assertEqual(selected, baseline['wrapper_selected_rtl'])
        self.assertEqual(report['wrapper_diff'][-4:], [
            '+library ieee;', ' use ieee.std_logic_1164.all;',
            ' use ieee.std_logic_misc.all;', ' use ieee.numeric_std.all;',
        ])


if __name__ == '__main__':
    unittest.main()
