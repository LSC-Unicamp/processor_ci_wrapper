"""Focused checks for the pinned neorv32 command comparison."""

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.cfg02_neorv32_final_drift import CURRENT, LEGACY, OUTPUT, classify


class Neorv32FinalDriftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy = json.loads(LEGACY.read_text())
        cls.current = json.loads(CURRENT.read_text())

    def test_pinned_classification(self):
        result = classify(self.legacy, self.current)
        self.assertEqual(result['source_count'], 20)
        self.assertTrue(result['source_order_equal'])
        self.assertEqual(result['source_libraries'],
                         {'expected': 'neorv32', 'all_equal': True})
        self.assertEqual(result['final_command_drift']['classification'],
                         'known_intentional_library_import_split')
        self.assertEqual((result['final_command_drift']['historical_command_count'],
                          result['final_command_drift']['current_command_count']), (3, 4))
        self.assertEqual(result['executable_equality'], 'unavailable')
        self.assertFalse(result['overall_cfg02_equal'])

    def test_first_library_divergence(self):
        altered = copy.deepcopy(self.current)
        altered['cases']['neorv32']['selected_sources'][7]['library'] = 'work'
        with self.assertRaisesRegex(ValueError,
                                    r'selected_sources\[7\]\.library: expected'):
            classify(self.legacy, altered)

    def test_cli_regenerates_artifact(self):
        with TemporaryDirectory() as directory:
            generated = Path(directory) / 'drift.json'
            subprocess.run([sys.executable, str(LEGACY.parents[1] /
                                             'scripts/cfg02_neorv32_final_drift.py'),
                            '--output', str(generated)], check=True)
            self.assertEqual(generated.read_bytes(), OUTPUT.read_bytes())


if __name__ == '__main__':
    unittest.main()
