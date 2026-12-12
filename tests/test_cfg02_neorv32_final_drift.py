"""Focused checks for the pinned neorv32 command comparison."""

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from scripts.cfg02_neorv32_final_drift import CURRENT, LEGACY, OUTPUT, build_artifact, classify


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

    def test_cli_rejects_selected_config_at_historical_path(self):
        with TemporaryDirectory() as directory:
            generated = Path(directory) / 'drift.json'
            result = subprocess.run(
                [sys.executable, str(LEGACY.parents[1] /
                                   'scripts/cfg02_neorv32_final_drift.py'),
                 '--output', str(generated)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('pinned config sha256: expected', result.stderr)
            self.assertFalse(generated.exists())

    def test_preserved_frozen_config_regenerates_artifact(self):
        historical_path = Path(self.legacy['configs']['neorv32']['config_path'])
        # The pinned historical bytes live in RV-Bench's immutable test fixture.
        frozen = Path('/home/gabcro/Code/Processor_CI/RV-Bench/tests/fixtures/neorv32-pre-selection-known-bad.json')
        frozen_bytes = frozen.read_bytes()
        original = Path.read_bytes

        def read_with_frozen_config(path: Path) -> bytes:
            return frozen_bytes if path == historical_path else original(path)

        with mock.patch.object(Path, 'read_bytes', read_with_frozen_config):
            self.assertEqual(build_artifact(), json.loads(OUTPUT.read_text()))


if __name__ == '__main__':
    unittest.main()
