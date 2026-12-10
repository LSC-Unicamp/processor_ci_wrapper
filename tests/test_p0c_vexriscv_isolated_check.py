"""Pure pin and result checks; never invokes the generator."""
from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/p0c_vexriscv_isolated_check.py'
spec = importlib.util.spec_from_file_location('p0c_vexriscv_isolated_check', SCRIPT)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class VexRiscvIsolatedCheckTests(unittest.TestCase):
    def test_frozen_pins_and_authored_script(self):
        config, paths = check.preflight()
        self.assertEqual(len(config['source_files']), 16)
        self.assertEqual(len(paths), 19)
        self.assertEqual(check.digest(check.CONFIG), check.PINS['config'])
        self.assertEqual(check.digest(check.MIRROR / 'sbt.repositories'), check.PINS['repositories'])
        self.assertEqual(check.digest(check.WRAPPER), check.PINS['wrapper'])
        manifest = json.loads((check.RV_ROOT / 'config/generators/artifacts/vexriscv.json').read_text())
        self.assertEqual(len(manifest['artifacts']), 274)
        self.assertIn('runMain vexriscv.demo.GenSmallest', config['pre_script'])

    def test_status_classification(self):
        self.assertEqual(check.classify('missing cache', attempted=False), 'unsupported_preflight')
        self.assertEqual(check.classify('RuntimeError: Unsupported preparation: bwrap failed', attempted=True),
                         'unsupported_preparation')
        self.assertEqual(check.classify('Configured pre-script failed', attempted=True), 'preparation_failed')
        self.assertEqual(check.classify(None, attempted=True, timed_out=True), 'preparation_timeout')
        self.assertEqual(check.classify('validator failed', attempted=True, generated=True,
                                        validator_reached=True), 'validation_failed')
        self.assertEqual(check.classify('failed to create lock file: Read-only file system', attempted=True),
                         'unsupported_preparation')

    def test_sbt_state_is_relative_to_inner_writable_source(self):
        options, coursier = check.sbt_disposable_options()
        self.assertEqual(coursier, '.p0c-coursier')
        self.assertIn('-Dsbt.boot.directory=.p0c-sbt-boot', options)
        self.assertNotIn('/var/tmp/', options)

    def test_wrapper_execution_identity_records_current_code(self):
        identity = check.wrapper_execution_identity()
        self.assertEqual(identity['script_sha256'], check.digest(SCRIPT))
        self.assertEqual(identity['main_sha256'], check.digest(check.WRAPPER_ROOT / 'main.py'))
        self.assertEqual(len(identity['head']), 40)


if __name__ == '__main__':
    unittest.main()
