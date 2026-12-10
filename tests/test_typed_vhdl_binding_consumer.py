"""Pinned generic typed consumer checks; no simulator is invoked."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.f03x_checked_binding import check_binding
from core.neutral_input import resolve_wrapper_inputs
from core.typed_vhdl_binding_consumer import TypedBindingError, consume_typed_vhdl_binding
from core.typed_vhdl_binding_manifest import load_typed_vhdl_binding_manifest, parse_typed_vhdl_binding_manifest

ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV / 'cores/F03x'
OVERLAY = RV / 'overlay/F03x/wrappers/F03x.vhd'
LEGACY = RV / 'config/cores/F03x.json'
PATCH = RV / 'overlay/_repos/F03x/patches/F03x.patch'
MANIFEST = ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'


class ConsumerTests(unittest.TestCase):
    def setUp(self):
        self.manifest = load_typed_vhdl_binding_manifest(MANIFEST)
        self.temp = TemporaryDirectory(prefix='typed-binding-consumer-')
        self.addCleanup(self.temp.cleanup)
        self.neutral = Path(self.temp.name) / 'f03x_shadow.json'
        self.document = {
            'kind': 'core-config', 'schema_version': '1.2.0',
            'config_key': 'f03x_shadow', 'name': 'F03x shadow',
            'folder': 'F03x', 'repository': 'https://example.invalid/F03x',
            'source_revision': self.manifest.identity.source_revision,
            'source_sets': {'files': [item.path for item in self.manifest.identity.selected_sources]},
            'elaboration': {'top': 'processorci_top'},
            'integration': {'wrapper': {'vhdl_generics': {'PIPELINED_WISHBONE': True}}},
        }
        self.job = self._resolve()

    def _resolve(self):
        self.neutral.write_text(json.dumps(self.document), encoding='utf-8')
        return resolve_wrapper_inputs(
            self.neutral, stage='simulation', source_root=SOURCE,
            source_revision=self.manifest.identity.source_revision,
            catalog=None, defaults={}, frontend='ghdl', frontend_version='5.0.0')[0]

    def _consume(self, **changes):
        arguments = dict(source_root=SOURCE, legacy_config=LEGACY,
                         neutral_config=self.neutral, patch=PATCH)
        arguments.update(changes)
        return consume_typed_vhdl_binding(self.manifest, self.job, OVERLAY, **arguments)

    def test_pinned_receipt_matches_interim_checked_map(self):
        receipt = self._consume()
        self.assertEqual(dict(receipt.port_map),
                         check_binding(SOURCE / 'klessydra-f0-3th/STR-Klessydra_top.vhd',
                                       OVERLAY, {'PIPELINED_WISHBONE': True}))
        self.assertEqual(dict(receipt.generic_map), {'PIPELINED_WISHBONE': True})
        self.assertEqual(receipt.ghdl_generic_argv, ('-gPIPELINED_WISHBONE=true',))
        self.assertEqual(receipt.wrapper_sha256, self.manifest.identity.overlay_sha256)
        self.assertEqual(receipt.effective_job_digest, self.job.digest)
        self.assertNotEqual(receipt.legacy_config_sha256, receipt.neutral_config_sha256)
        self.assertEqual(receipt.wrapper_generic_provenance['origin'],
                         'core.integration.wrapper.vhdl_generics')

    def test_absent_false_and_wrong_type_fail(self):
        for value in (None, False, 1):
            with self.subTest(value=value):
                self.document['integration']['wrapper']['vhdl_generics'] = (
                    {} if value is None else {'PIPELINED_WISHBONE': value})
                self.job = self._resolve()
                with self.assertRaises(TypedBindingError):
                    self._consume()
        self.document['integration']['wrapper']['vhdl_generics'] = {
            'PIPELINED_WISHBONE': True}
        self.job = self._resolve()

    def test_wrong_artifact_and_stale_source_pin_fail(self):
        wrong = Path(self.temp.name) / 'wrong.vhd'
        wrong.write_bytes(OVERLAY.read_bytes() + b'\n')
        with self.assertRaisesRegex(TypedBindingError, 'wrapper SHA-256 drift'):
            consume_typed_vhdl_binding(
                self.manifest, self.job, wrong, source_root=SOURCE,
                legacy_config=LEGACY, neutral_config=self.neutral, patch=PATCH)
        document = json.loads(MANIFEST.read_text())
        document['identity']['selected_sources'][0]['sha256'] = '0' * 64
        self.manifest = parse_typed_vhdl_binding_manifest(document)
        with self.assertRaisesRegex(TypedBindingError, 'source .* SHA-256 drift'):
            self._consume()

    def test_wrapper_type_mismatch_and_core_collision_fail(self):
        document = json.loads(MANIFEST.read_text())
        document['generics'][0]['value'] = 1
        self.manifest = parse_typed_vhdl_binding_manifest(document)
        self.document['integration']['wrapper']['vhdl_generics'] = {'PIPELINED_WISHBONE': 1}
        self.job = self._resolve()
        with self.assertRaisesRegex(TypedBindingError, 'type mismatch'):
            self._consume()
        self.manifest = load_typed_vhdl_binding_manifest(MANIFEST)
        self.document['integration']['wrapper']['vhdl_generics'] = {'PIPELINED_WISHBONE': True}
        self.job = self._resolve()
        raw = self.job.raw
        raw['design']['vhdl_generics'] = {'pipelined_wishbone': 'true'}
        from processor_ci_configuration_contracts import EffectiveJob
        self.job = EffectiveJob(json.dumps(raw))
        with self.assertRaisesRegex(TypedBindingError, 'collides'):
            self._consume()


if __name__ == '__main__':
    unittest.main()
