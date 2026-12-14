"""Opt-in pinned AHB wrapper identity and real main.py final-job checks."""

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


class PinnedAhbMainJobTests(unittest.TestCase):
    @unittest.skipUnless(PROCESSOR_CI.is_dir(), 'Pinned RV-Bench unavailable')
    def test_overlay_identity_and_top_fail_closed(self):
        overlay = (PROCESSOR_CI / 'RV-Bench' / 'overlay' / 'NOEL-V' /
                   'wrappers' / 'NOEL-V.vhd')
        self.assertEqual(main._checked_vhdl_overlay(str(overlay), 'NOEL-V',
                                                    'noelvcpu'), overlay.resolve())
        for processor, top in (('ReonV', 'noelvcpu'),
                               ('NOEL-V', 'leon3x'),
                               ('unknown', 'noelvcpu')):
            with self.subTest(processor=processor, top=top):
                with self.assertRaises(ValueError):
                    main._checked_vhdl_overlay(str(overlay), processor, top)
        with TemporaryDirectory() as directory:
            changed = Path(directory) / 'changed.vhd'
            changed.write_bytes(overlay.read_bytes() + b'\n-- changed\n')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                main._checked_vhdl_overlay(str(changed), 'NOEL-V', 'noelvcpu')
            with self.assertRaises(FileNotFoundError):
                main._checked_vhdl_overlay(str(changed.parent / 'absent.vhd'),
                                           'NOEL-V', 'noelvcpu')
            config_dir = Path(directory) / 'config'
            source_dir = Path(directory) / 'source'
            config_dir.mkdir()
            source_dir.mkdir()
            (config_dir / 'NOEL-V.json').write_text(json.dumps({
                'files': ['wrong.vhd'], 'top_module': 'noelvcpu',
            }))
            (source_dir / 'wrong.vhd').write_text(
                'entity wrong is end entity; architecture rtl of wrong is begin end;\n'
            )
            with self.assertRaisesRegex(ValueError, 'top .* not found'):
                main._build_wrapper(
                    str(config_dir), 'NOEL-V', 10, 'unused', str(source_dir),
                    str(Path(directory) / 'output'), False, False,
                    vhdl_overlay=str(overlay),
                )
        self.assertIsNone(main._checked_vhdl_overlay(None, 'neorv32', 'neorv32'))

    @unittest.skipUnless(shutil.which('ghdl') and PROCESSOR_CI.is_dir(),
                         'Pinned sources or GHDL unavailable')
    def test_main_final_jobs_match_direct_validator(self):
        with TemporaryDirectory() as directory:
            report_path = Path(directory) / 'jobs.json'
            subprocess.run([
                sys.executable, str(ROOT / 'scripts/cfg02_ahb_main_job_probe.py'),
                '--processor-ci-root', str(PROCESSOR_CI),
                '--output', str(report_path),
            ], cwd=ROOT, capture_output=True, text=True, check=True, timeout=180)
            report = json.loads(report_path.read_text())

        baseline = json.loads((PROCESSOR_CI / 'coordination' /
                               'cfg02-legacy-baseline-v1.json').read_text())['cases']
        for name, count in (('NOEL-V', 108), ('ReonV', 109)):
            with self.subTest(name=name):
                case = report['cases'][name]
                self.assertTrue(case['same_final_commands_and_returncodes_as_direct'])
                self.assertTrue(case['same_result_as_direct'])
                self.assertEqual(case['config_sha256'], baseline[name]['file_sha256'])
                self.assertEqual(case['main']['wrapper_sha256'],
                                 case['overlay_wrapper_sha256'])
                self.assertFalse(case['main']['published_wrapper'])
                self.assertEqual(case['main']['status'], 'runtime_error')
                self.assertFalse(case['main']['signature_found'])
                self.assertTrue(all(call['returncode'] == 0
                                    for call in case['main']['calls'][:-1]))
                self.assertEqual(case['main']['calls'][-1]['returncode'], 1)
                observed = []
                for call in case['main']['calls']:
                    argv = call['argv']
                    self.assertEqual(call['cwd'], '{BUILD_DIR}')
                    if argv[:2] != ['ghdl', '-i']:
                        continue
                    library = next(token.removeprefix('--work=') for token in argv
                                   if token.startswith('--work='))
                    observed.extend(
                        {'file': token.removeprefix('{SOURCE_ROOT}/'),
                         'library': library}
                        for token in argv if token.startswith('{SOURCE_ROOT}/')
                    )
                self.assertEqual(len(observed), count)
                self.assertEqual(observed, baseline[name]['present']['files'])


if __name__ == '__main__':
    unittest.main()
