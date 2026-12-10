"""Pure argv/pin/preflight/report boundary checks; no simulator is invoked."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/p0c_f03x_model_free_validate.py'
spec = importlib.util.spec_from_file_location('p0c_f03x_model_free_validate', SCRIPT)
validate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validate)

PINNED_ORDER = [
    'klessydra-f0-3th/PKG_RiscV_Klessydra_thread_parameters.vhd',
    'klessydra-f0-3th/PKG_RiscV_Klessydra.vhd',
    'klessydra-f0-3th/TMR_REG_PKG.vhd',
    'klessydra-f0-3th/STR-Klessydra_top.vhd',
    'klessydra-f0-3th/RTL-Processing_Pipeline_TMR.vhd',
    'klessydra-f0-3th/CMP-TMR_REG.vhd',
    'klessydra-f0-3th/RTL-Debug_Unit.vhd',
    'klessydra-f0-3th/RTL-Program_Counter_unit_TMR.vhd',
    'klessydra-f0-3th/RTL-CSR_Unit_TMR.vhd',
]

# The accepted report is historical: it records the Wrapper HEAD that existed
# at acceptance. The script no longer gates on this base; current HEAD is only
# execution identity for a future run.
HISTORICAL_WRAPPER_BASE = 'af9e911fa6836917a6b78b526d80bfcdb59f23be'


class FrozenCliArgvTests(unittest.TestCase):
    def test_exact_cli_argv_is_frozen(self):
        self.assertEqual(validate.selected_order(), PINNED_ORDER)
        source = Path('/var/tmp/disposable-f03x/source')
        expected = [sys.executable, str(validate.ROOT / 'main.py'), '--validate',
                    '-p', 'F03x', '--wrapper-path', str(validate.OVERLAY)]
        for relative in PINNED_ORDER:
            expected += ['--rtl-file', str(source / relative)]
        expected += ['--vhdl-standard', '08', '--vhdl-work-library', 'work',
                     '--vhdl-generic', 'PIPELINED_WISHBONE=true', '--second-memory',
                     '--memory-file', str(validate.MEMORY),
                     '--simulation-cycles', '2000', '--timeout', '110']
        argv = validate.build_validation_argv(source)
        self.assertEqual(argv, expected)
        # The authored -DPIPELINED_WISHBONE is never forwarded to GHDL, and no
        # extra flags, source libraries, data memory or other programs appear.
        self.assertNotIn('-DPIPELINED_WISHBONE', argv)
        self.assertFalse(any(token.startswith('--extra-flag') for token in argv))
        self.assertNotIn('--vhdl-source-library', argv)
        self.assertNotIn('--data-memory-file', argv)
        self.assertNotIn('--simulation-mode', argv)
        self.assertEqual(argv.count('--rtl-file'), 9)
        order = [argv.index(flag) for flag in ('--wrapper-path', '--rtl-file',
                                               '--vhdl-standard', '--vhdl-work-library',
                                               '--vhdl-generic', '--second-memory',
                                               '--memory-file', '--simulation-cycles',
                                               '--timeout')]
        self.assertEqual(order, sorted(order))


class PreflightPinLogicTests(unittest.TestCase):
    def test_expect_hash_accepts_only_pinned_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'fixture'
            path.write_bytes(b'pinned\n')
            good = hashlib.sha256(b'pinned\n').hexdigest()
            self.assertEqual(validate.expect_hash('fixture', path, good), good)
            with self.assertRaises(ValueError):
                validate.expect_hash('fixture', path, '0' * 64)

    def test_config_profile_and_patch_targets_are_strict(self):
        config = json.loads(validate.CONFIG.read_text())
        validate.verify_config_profile(config)
        mutations = [
            {'top_module': 'other_core'},
            {'files': [config['files'][1], config['files'][0], *config['files'][2:]]},
            {'patch': 'overlay/_repos/F03x/patches/other.patch'},
            {'simulation_extra_flags': []},
            {'simulation_extra_flags': ['-DPIPELINED_WISHBONE', '-DPIPELINED_WISHBONE']},
            {'language_version': '93c'},
            {'interface': {'bus_type': 'Custom', 'memory_interface': 'Single'}},
            {'work_library': 'f03x_lib'},
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                with self.assertRaises(ValueError):
                    validate.verify_config_profile({**config, **mutation})
        targets = validate.patch_targets(validate.PATCH)
        self.assertEqual(targets, {'klessydra-f0-3th/RTL-Processing_Pipeline_TMR.vhd',
                                   'klessydra-f0-3th/RTL-Program_Counter_unit_TMR.vhd'})
        self.assertTrue(targets <= set(PINNED_ORDER))


@unittest.skipUnless(validate.REPORT.exists(),
                     'one-shot report not produced yet')
class RecordedReportTests(unittest.TestCase):
    def test_report_records_one_bounded_job_without_promotion(self):
        report = json.loads(validate.REPORT.read_text())
        self.assertEqual(report['kind'], 'p0c-f03x-model-free-validate')
        self.assertTrue(report['one_real_cli_job'])
        self.assertEqual(report['limits']['real_cli_jobs'], 1)
        self.assertEqual(report['limits']['subprocess_timeout_seconds'], 150)
        for flag in ('promoted', 'p0c_closed', 'm1_closed', 'm2_closed',
                     'p4c_closed', 'cfg02_closed', 'isa_claimed'):
            self.assertFalse(report[flag], flag)
        self.assertEqual(report['status'], validate.classify(report))
        pins = report['pins']
        self.assertEqual(pins['rv_bench_revision'], validate.RV_BENCH_REVISION)
        self.assertEqual(pins['source_revision'], validate.SOURCE_REVISION)
        self.assertEqual(pins['wrapper_base_revision'], HISTORICAL_WRAPPER_BASE)
        self.assertEqual(pins['config_sha256'], validate.CONFIG_SHA)
        self.assertEqual(pins['patch_sha256'], validate.PATCH_SHA)
        self.assertEqual(pins['overlay_sha256'], validate.OVERLAY_SHA)
        self.assertEqual(pins['memory_image_sha256'], validate.MEMORY_PIN)
        self.assertEqual(pins['selected_source_order'], PINNED_ORDER)
        for relative, expected in validate.pinned_sources().items():
            self.assertEqual(pins['selected_source_sha256'][relative], expected)
        self.assertTrue(report['canonical_bytes_unchanged'])
        self.assertEqual(report['pre_hashes'], report['post_hashes'])
        self.assertEqual(report['post_revisions']['rv_bench_revision'],
                         validate.RV_BENCH_REVISION)
        self.assertEqual(report['post_revisions']['source_revision'],
                         validate.SOURCE_REVISION)
        self.assertEqual(report['post_revisions']['wrapper_base_revision'],
                         pins['wrapper_base_revision'])
        cli = report['cli']
        argv = cli['argv']
        source_root = Path(report['disposable']['source'])
        expected = validate.build_validation_argv(source_root)
        # Normalize only the recorded Python executable and worktree main.py
        # path, which differ between the saved run and the reviewing
        # interpreter; the recorded executable must still be a Python
        # interpreter, the recorded script must still be main.py, and every
        # remaining argv element (source order, flags, image, generic) must
        # match exactly.
        self.assertRegex(Path(argv[0]).name, r'^python[0-9.]*$')
        self.assertEqual(Path(argv[1]).name, 'main.py')
        self.assertEqual([expected[0], expected[1], *argv[2:]], expected)
        rtl_paths = [argv[i + 1] for i, token in enumerate(argv)
                     if token == '--rtl-file']
        self.assertEqual(rtl_paths,
                         [str(source_root / rel) for rel in PINNED_ORDER])
        self.assertEqual(report['disposable']['forwarded_source_paths'],
                         rtl_paths)
        self.assertEqual(Path(argv[argv.index('--wrapper-path') + 1]), validate.OVERLAY)
        self.assertEqual(Path(argv[argv.index('--memory-file') + 1]), validate.MEMORY)
        self.assertNotIn('-DPIPELINED_WISHBONE', argv)
        self.assertFalse(any(token.startswith('--extra-flag') for token in argv))
        self.assertEqual(cli['stdout_line_count'], 1)
        self.assertTrue(report['caller_artifacts']['absent'])
        self.assertEqual(report['caller_artifacts']['before'], [])
        self.assertEqual(report['caller_artifacts']['after'], [])
        provenance = report['patch_provenance']
        self.assertEqual(provenance['patch_targets'],
                         sorted(validate.patch_targets(validate.PATCH)))
        self.assertTrue(provenance['changed_matches_patch_targets'])
        self.assertEqual(provenance['changed_private_files'],
                         provenance['patch_targets'])
        self.assertTrue(provenance['restored_matches_pinned_hashes'])
        pinned = validate.pinned_sources()
        for entry in provenance['per_file']:
            self.assertEqual(entry['canonical_sha256'], pinned[entry['path']])
            self.assertEqual(entry['restored_sha256'], pinned[entry['path']])
        result = cli.get('result')
        if isinstance(result, dict):
            self.assertEqual(report['ghdl']['exposed_status'], result['status'])
            self.assertEqual(report['ghdl']['exposed_stage'], result['stage'])
            self.assertEqual(report['ghdl']['exposed_final_command'], result['command'])
            self.assertEqual(cli['returncode'], 0 if result['status'] == 'pass' else 1)
            self.assertEqual(report['interpretation']['isa_correctness'],
                             'not established')
            if result['status'] == 'pass':
                self.assertTrue(result['signature_found'])
                self.assertTrue(result['smoke_only'])
                self.assertEqual(report['interpretation']['signature'], 'smoke_only')
        else:
            self.assertIsNone(result)


if __name__ == '__main__':
    unittest.main()
