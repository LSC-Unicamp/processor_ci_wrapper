"""Pure public-route check of the typed VHDL candidate promotion boundary."""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import main
from core.typed_vhdl_binding_manifest import load_typed_vhdl_binding_manifest


ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV / 'cores/F03x'
SOURCE_TOP = SOURCE / 'klessydra-f0-3th/STR-Klessydra_top.vhd'
LEGACY = RV / 'config/cores/F03x.json'
PATCH = RV / 'overlay/_repos/F03x/patches/F03x.patch'
OVERLAY = RV / 'overlay/F03x/wrappers/F03x.vhd'
MANIFEST = ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'
PINS = {
    SOURCE_TOP: '446834e8f051b617c59e2a857b21bfde5f02976d6bf735100f394c9265d7305e',
    LEGACY: '35a38a22094b2b1afae40c0203d4d2bb8cdce721ffe8f63e416e5163f8ec436f',
    PATCH: '4298791209a68b4aa4b2287d4b37c827a44eb690cfcdd4b2d833736c643f52cf',
    OVERLAY: 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575',
    MANIFEST: '16dbc960a184aacb48f19a59bbb3ea9af80997c18fb5a78425ae782aa36c63a4',
}


class TypedCandidateDriftTests(unittest.TestCase):
    def setUp(self):
        for path, digest in PINS.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        self.temp = tempfile.TemporaryDirectory(prefix='p2c-typed-candidate-drift-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'config/cores'
        self.config.mkdir(parents=True)
        shutil.copyfile(LEGACY, self.config / 'F03x.json')
        flat = json.loads(LEGACY.read_text())
        patch_name = Path(flat['patch'])
        if not patch_name.is_absolute():
            link = self.config.parent / 'comments' / patch_name
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(PATCH)
        manifest = load_typed_vhdl_binding_manifest(MANIFEST)
        neutral = self.root / 'f03x_shadow.json'
        neutral.write_text(json.dumps({
            'kind': 'core-config', 'schema_version': '1.2.0',
            'config_key': 'f03x_shadow', 'name': 'F03x shadow',
            'folder': 'F03x', 'repository': 'https://example.invalid/F03x',
            'source_revision': manifest.identity.source_revision,
            'source_sets': {'files': [item.path for item in manifest.identity.selected_sources]},
            'elaboration': {'top': 'processorci_top'},
            'integration': {'wrapper': {'vhdl_generics': {'PIPELINED_WISHBONE': True}}},
        }), encoding='utf-8')
        self.output = self.root / 'output'
        self.output.mkdir()
        self.known_good = self.output / 'F03x.vhd'
        self.known_good.write_bytes(b'known-good wrapper\n')
        self.kwargs = dict(
            config=str(self.config), processor='F03x', context=10, model='unused',
            processor_path=str(SOURCE), output=str(self.output), convert=False,
            format=False, vhdl_overlay=str(OVERLAY),
            ghdl_omit_verilator_latches=True, typed_vhdl_binding=str(MANIFEST),
            neutral_core_config=str(neutral),
        )

    def _run_with_staged_bytes(self, candidate_bytes):
        def stage(**kwargs):
            Path(kwargs['output'], 'F03x.vhd').write_bytes(candidate_bytes)

        with mock.patch.object(main, '_build_wrapper', side_effect=stage) as build, \
                mock.patch.object(main, 'simulate_to_check',
                                  side_effect=AssertionError('simulation reached')):
            main.build_wrapper(**self.kwargs)
        self.assertEqual(build.call_count, 1)
        self.assertEqual(list(self.output.iterdir()), [self.known_good])
        self.assertEqual(list(self.root.glob('.wrapper-candidate-*')), [])

    def test_wrong_digest_candidate_cannot_replace_known_good(self):
        config_bytes = (self.config / 'F03x.json').read_bytes()
        source_bytes = SOURCE_TOP.read_bytes()
        overlay_bytes = OVERLAY.read_bytes()
        with mock.patch.object(main.os, 'replace',
                               side_effect=AssertionError('promotion reached')) as promote:
            with self.assertRaisesRegex(ValueError, 'candidate wrapper SHA-256 drift'):
                self._run_with_staged_bytes(overlay_bytes + b'\n')
        promote.assert_not_called()
        self.assertEqual(self.known_good.read_bytes(), b'known-good wrapper\n')
        self.assertEqual((self.config / 'F03x.json').read_bytes(), config_bytes)
        self.assertEqual(SOURCE_TOP.read_bytes(), source_bytes)
        self.assertEqual(OVERLAY.read_bytes(), overlay_bytes)
        self.assertEqual(list(self.root.glob('.wrapper-candidate-*')), [])

    def test_matching_digest_candidate_promotes_exact_overlay(self):
        overlay_bytes = OVERLAY.read_bytes()
        self._run_with_staged_bytes(overlay_bytes)
        self.assertEqual(self.known_good.read_bytes(), overlay_bytes)
        self.assertEqual(hashlib.sha256(overlay_bytes).hexdigest(), PINS[OVERLAY])


if __name__ == '__main__':
    unittest.main()
