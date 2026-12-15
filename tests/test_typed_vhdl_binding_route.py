"""One public typed binding GHDL smoke and pre-promotion rejection checks."""
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from core.f03x_checked_binding import check_binding
from core.typed_vhdl_binding_manifest import load_typed_vhdl_binding_manifest

ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV / 'cores/F03x'
LEGACY = RV / 'config/cores/F03x.json'
PATCH = RV / 'overlay/_repos/F03x/patches/F03x.patch'
OVERLAY = RV / 'overlay/F03x/wrappers/F03x.vhd'
MANIFEST = ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'
DIGEST = 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575'


class TypedRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='typed-vhdl-route-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'config' / 'cores'
        self.config.mkdir(parents=True)
        shutil.copyfile(LEGACY, self.config / 'F03x.json')
        flat = json.loads(LEGACY.read_text())
        patch_name = Path(flat['patch'])
        if not patch_name.is_absolute():
            link = self.config.parent / 'comments' / patch_name
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(PATCH)
        self.manifest = load_typed_vhdl_binding_manifest(MANIFEST)
        self.neutral = self.root / 'f03x_shadow.json'
        self.neutral_document = {
            'kind': 'core-config', 'schema_version': '1.2.0',
            'config_key': 'f03x_shadow', 'name': 'F03x shadow',
            'folder': 'F03x', 'repository': 'https://example.invalid/F03x',
            'source_revision': self.manifest.identity.source_revision,
            'source_sets': {'files': [item.path for item in self.manifest.identity.selected_sources]},
            'elaboration': {'top': 'processorci_top'},
            'integration': {'wrapper': {'vhdl_generics': {'PIPELINED_WISHBONE': True}}},
        }
        self._write_neutral()
        self.output = self.root / 'output'
        self.kwargs = dict(config=str(self.config), processor='F03x', context=10,
                           model='unused', processor_path=str(SOURCE),
                           output=str(self.output), convert=False, format=False,
                           vhdl_overlay=str(OVERLAY), ghdl_omit_verilator_latches=True,
                           typed_vhdl_binding=str(MANIFEST),
                           neutral_core_config=str(self.neutral))

    def _write_neutral(self):
        self.neutral.write_text(json.dumps(self.neutral_document), encoding='utf-8')

    def test_public_nine_source_ghdl_smoke(self):
        with patch.object(main, 'simulate_to_check', wraps=main.simulate_to_check) as simulate:
            main.build_wrapper(**self.kwargs)
        self.assertEqual(simulate.call_count, 1)
        args, kwargs = simulate.call_args
        self.assertEqual(len(args[1]), 9)
        self.assertEqual(kwargs['vhdl_generics'], {'PIPELINED_WISHBONE': True})
        self.assertNotIn('-DPIPELINED_WISHBONE', kwargs['extra_flags'])
        result = self.output / 'F03x.vhd'
        self.assertEqual(hashlib.sha256(result.read_bytes()).hexdigest(), DIGEST)
        self.assertEqual(result.read_bytes(), OVERLAY.read_bytes())
        self.assertEqual(len(check_binding(
            SOURCE / 'klessydra-f0-3th/STR-Klessydra_top.vhd',
            result, {'PIPELINED_WISHBONE': True})), 40)

    def test_rejections_preserve_known_good_output(self):
        self.output.mkdir()
        known_good = self.output / 'F03x.vhd'
        known_good.write_bytes(b'known-good')
        config_bytes = (self.config / 'F03x.json').read_bytes()
        overlay_bytes = OVERLAY.read_bytes()
        cases = []
        wrong = self.root / 'wrong.vhd'
        wrong.write_bytes(overlay_bytes + b'\n')
        cases.append(('overlay', {'vhdl_overlay': str(wrong)}, 'wrapper SHA-256 drift'))
        stale = json.loads(MANIFEST.read_text())
        stale['identity']['selected_sources'][0]['sha256'] = '0' * 64
        stale_path = self.root / 'stale.json'
        stale_path.write_text(json.dumps(stale))
        cases.append(('source', {'typed_vhdl_binding': str(stale_path)}, 'source .* SHA-256 drift'))
        stale_overlay = json.loads(MANIFEST.read_text())
        stale_overlay['identity']['overlay_sha256'] = '0' * 64
        stale_overlay_path = self.root / 'stale-overlay.json'
        stale_overlay_path.write_text(json.dumps(stale_overlay))
        cases.append(('manifest', {'typed_vhdl_binding': str(stale_overlay_path)},
                      'wrapper SHA-256 drift'))
        changed_binding = json.loads(MANIFEST.read_text())
        for binding in changed_binding['bindings']:
            if binding['port'] == 'instr_gnt_i':
                binding['expression'] = 'data_mem_cyc'
                break
        changed_path = self.root / 'changed-binding.json'
        changed_path.write_text(json.dumps(changed_binding))
        cases.append(('binding', {'typed_vhdl_binding': str(changed_path)},
                      'port association mismatch: instr_gnt_i'))
        for name, overrides, diagnostic in cases:
            with self.subTest(name=name), patch.object(main, 'process_vhdl',
                                                       side_effect=AssertionError('source preparation reached')):
                with self.assertRaisesRegex(ValueError, diagnostic):
                    main.build_wrapper(**{**self.kwargs, **overrides})
                self.assertEqual(known_good.read_bytes(), b'known-good')
        self.neutral_document['integration']['wrapper']['vhdl_generics'] = {
            'PIPELINED_WISHBONE': False}
        self._write_neutral()
        with patch.object(main, 'process_vhdl', side_effect=AssertionError('source preparation reached')):
            with self.assertRaisesRegex(ValueError, 'conflicts with manifest'):
                main.build_wrapper(**self.kwargs)
        self.neutral_document['integration']['wrapper']['vhdl_generics'] = {
            'PIPELINED_WISHBONE': True}
        self._write_neutral()
        with self.assertRaisesRegex(ValueError, 'conflicts with legacy binding'):
            main.build_wrapper(**self.kwargs, ghdl_pipelined_wishbone_generic=True)
        altered = json.loads(config_bytes)
        altered['simulation_extra_flags'].append('-DPIPELINED_WISHBONE=false')
        (self.config / 'F03x.json').write_text(json.dumps(altered))
        with patch.object(main, 'process_vhdl', side_effect=AssertionError('source preparation reached')):
            with self.assertRaisesRegex(ValueError, 'flat wrapper generic flag'):
                main.build_wrapper(**self.kwargs)
        (self.config / 'F03x.json').write_bytes(config_bytes)
        self.assertEqual(known_good.read_bytes(), b'known-good')
        self.assertEqual((self.config / 'F03x.json').read_bytes(), config_bytes)
        self.assertEqual(OVERLAY.read_bytes(), overlay_bytes)

    def test_unsupported_port_maps_fail_closed(self):
        candidate = self.root / 'port-map.vhd'
        for body, diagnostic in (
            ('clk_core', 'positional or ambiguous'),
            ('clk_i => clk_core, clk_i => clk_core', 'Duplicate'),
            ('clk_i => clk_core', 'one direct'),
        ):
            text = f'u_processor : selected_core port map ({body});'
            if diagnostic == 'one direct':
                text += '\nother_core : selected_core port map (clk_i => clk_core);'
            candidate.write_text(text)
            with self.subTest(diagnostic=diagnostic), self.assertRaisesRegex(ValueError, diagnostic):
                main._check_typed_overlay_port_map(candidate, {'clk_i': 'clk_core'})


if __name__ == '__main__':
    unittest.main()
