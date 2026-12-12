"""Pure public typed-route checks for input drift at promotion."""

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
LEGACY = RV / 'config/cores/F03x.json'
PATCH = RV / 'overlay/_repos/F03x/patches/F03x.patch'
OVERLAY = RV / 'overlay/F03x/wrappers/F03x.vhd'
MANIFEST = ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'


class TypedInputRehashTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='p2c-typed-input-rehash-')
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
        self.neutral = self.root / 'f03x_shadow.json'
        self.neutral.write_text(json.dumps({
            'kind': 'core-config', 'schema_version': '1.2.0',
            'config_key': 'f03x_shadow', 'name': 'F03x shadow',
            'folder': 'F03x', 'repository': 'https://example.invalid/F03x',
            'source_revision': manifest.identity.source_revision,
            'source_sets': {'files': [item.path for item in manifest.identity.selected_sources]},
            'elaboration': {'top': 'processorci_top'},
            'integration': {'wrapper': {'vhdl_generics': {'PIPELINED_WISHBONE': True}}},
        }), encoding='utf-8')
        self.manifest = self.root / 'binding.json'
        self.overlay = self.root / 'F03x-overlay.vhd'
        shutil.copyfile(MANIFEST, self.manifest)
        shutil.copyfile(OVERLAY, self.overlay)
        self.inputs = {'neutral': self.neutral, 'manifest': self.manifest,
                       'overlay': self.overlay}
        self.original = {name: path.read_bytes() for name, path in self.inputs.items()}
        self.output = self.root / 'output'
        self.output.mkdir()
        self.known_good = self.output / 'F03x.vhd'
        self.known_good.write_bytes(b'known-good wrapper\n')
        self.kwargs = dict(
            config=str(self.config), processor='F03x', context=10, model='unused',
            processor_path=str(SOURCE), output=str(self.output), convert=False,
            format=False, vhdl_overlay=str(self.overlay),
            ghdl_omit_verilator_latches=True, typed_vhdl_binding=str(self.manifest),
            neutral_core_config=str(self.neutral),
        )

    def _build_with_stage(self, stage):
        with mock.patch.object(main, '_build_wrapper', side_effect=stage) as build, \
                mock.patch.object(main, 'simulate_to_check',
                                  side_effect=AssertionError('simulation reached')):
            main.build_wrapper(**self.kwargs)
        self.assertEqual(build.call_count, 1)
        self.assertEqual(list(self.root.glob('.wrapper-candidate-*')), [])

    def test_changed_or_missing_typed_input_rejects_promotion(self):
        config_bytes = (self.config / 'F03x.json').read_bytes()
        for name, path in self.inputs.items():
            for mutation in ('changed', 'missing'):
                with self.subTest(name=name, mutation=mutation):
                    def stage(**kwargs):
                        if mutation == 'changed':
                            path.write_bytes(self.original[name] + b'\n')
                        else:
                            path.unlink()
                        Path(kwargs['output'], 'F03x.vhd').write_bytes(
                            self.original['overlay'])

                    with mock.patch.object(main.os, 'replace',
                                           side_effect=AssertionError('promotion reached')) as promote:
                        with self.assertRaisesRegex(RuntimeError,
                                                    'Canonical preparation input changed'):
                            self._build_with_stage(stage)
                    promote.assert_not_called()
                    self.assertEqual(self.known_good.read_bytes(), b'known-good wrapper\n')
                    self.assertEqual((self.config / 'F03x.json').read_bytes(), config_bytes)
                    for other_name, other_path in self.inputs.items():
                        if other_name != name:
                            self.assertEqual(other_path.read_bytes(), self.original[other_name])
                    self.assertEqual(OVERLAY.read_bytes(), self.original['overlay'])
                    path.write_bytes(self.original[name])

    def test_preflight_drift_rejects_before_staging(self):
        real_consume = main.consume_typed_vhdl_binding
        for name, path in self.inputs.items():
            with self.subTest(name=name):
                def consume_then_mutate(*args, **kwargs):
                    receipt = real_consume(*args, **kwargs)
                    path.write_bytes(self.original[name] + b'\n')
                    return receipt

                with mock.patch.object(main, 'consume_typed_vhdl_binding',
                                       side_effect=consume_then_mutate), \
                        mock.patch.object(main, '_build_wrapper') as build, \
                        mock.patch.object(main.os, 'replace') as promote:
                    with self.assertRaisesRegex(RuntimeError,
                                                'Canonical preparation input changed'):
                        main.build_wrapper(**self.kwargs)
                build.assert_not_called()
                promote.assert_not_called()
                self.assertEqual(self.known_good.read_bytes(), b'known-good wrapper\n')
                self.assertEqual(list(self.root.glob('.wrapper-candidate-*')), [])
                path.write_bytes(self.original[name])

    def test_unchanged_inputs_promote_exact_overlay(self):
        def stage(**kwargs):
            self.assertIsNotNone(kwargs['typed_receipt'])
            self.assertEqual(kwargs['typed_receipt'].ghdl_generic_argv,
                             ('-gPIPELINED_WISHBONE=true',))
            Path(kwargs['output'], 'F03x.vhd').write_bytes(self.original['overlay'])

        self._build_with_stage(stage)
        self.assertEqual(self.known_good.read_bytes(), self.original['overlay'])
        self.assertEqual(hashlib.sha256(self.known_good.read_bytes()).hexdigest(),
                         hashlib.sha256(OVERLAY.read_bytes()).hexdigest())
        for name, path in self.inputs.items():
            self.assertEqual(path.read_bytes(), self.original[name])


if __name__ == '__main__':
    unittest.main()
