"""Focused checks for the provisional typed-vhdl-binding/v1 manifest loader.

These cover the frozen P2-B prerequisite only: the committed F03x sidecar
must project to exactly the accepted interim checked map, pins and selected
generic, its reviewed 17-port critical subset must match the accepted ack
manifest, and malformed/duplicate/mutated plans must fail closed. No
simulator, CLI or production consumer is exercised here.
"""
import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import MappingProxyType

from core.checked_vhdl_binding import Binding, BindingError, Port, checked_port_map
from core.f03x_checked_binding import (
    CONFIG_SHA,
    OVERLAY_SHA,
    PATCH_SHA,
    PREFIX,
    ROWS,
    SOURCE_HASHES,
    SOURCE_REVISION,
    check_binding,
    check_identity,
)
from core.typed_vhdl_binding_manifest import (
    FORMAT,
    IdentityPins,
    ManifestError,
    SelectedSource,
    load_typed_vhdl_binding_manifest,
    parse_typed_vhdl_binding_manifest,
    project_checked_port_map,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'
ACK = ROOT / 'docs/f03x-ack-response-2026-12-10.json'
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV / 'cores/F03x'
TOP = SOURCE / PREFIX / 'STR-Klessydra_top.vhd'
OVERLAY = RV / 'overlay/F03x/wrappers/F03x.vhd'
CONFIG = RV / 'config/cores/F03x.json'
PATCH = RV / 'overlay/_repos/F03x/patches/F03x.patch'
SELECTED_GENERICS = {'PIPELINED_WISHBONE': True}
EXPECTED_PINS = IdentityPins(
    CONFIG_SHA, PATCH_SHA, OVERLAY_SHA, SOURCE_REVISION,
    tuple(SelectedSource(PREFIX + name, sha) for name, sha in SOURCE_HASHES.items()),
)
ROWS_PORTS = tuple(Port(n, d, w, r) for n, d, w, r, _, _ in ROWS)
ROWS_BINDINGS = tuple(Binding(n, k, e, w, r) for n, _, w, r, k, e in ROWS)


def load_fixture():
    return load_typed_vhdl_binding_manifest(FIXTURE)


def fixture_document():
    return json.loads(FIXTURE.read_text(encoding='utf-8'))


class TypedBindingManifestTest(unittest.TestCase):
    def test_fixture_is_strict_ordered_and_pinned(self):
        manifest = load_fixture()
        self.assertEqual(json.loads(FIXTURE.read_text(encoding='utf-8'))['format'], FORMAT)
        self.assertEqual(tuple(p.name for p in manifest.ports), tuple(row[0] for row in ROWS))
        self.assertEqual(len(manifest.ports), 40)
        self.assertEqual(
            tuple((b.port, b.kind, b.expression, b.width, b.role) for b in manifest.bindings),
            tuple((n, k, e, w, r) for n, _, w, r, k, e in ROWS),
        )
        self.assertEqual(len(manifest.bindings), 40)
        self.assertEqual(dict(manifest.generics), SELECTED_GENERICS)
        self.assertIsInstance(manifest.generics, MappingProxyType)
        self.assertEqual(manifest.identity, EXPECTED_PINS)
        self.assertIsInstance(manifest.ports, tuple)
        self.assertIsInstance(manifest.bindings, tuple)
        self.assertIsInstance(manifest.identity.selected_sources, tuple)

    def test_records_are_immutable_and_do_not_alias_the_document(self):
        document = fixture_document()
        manifest = parse_typed_vhdl_binding_manifest(document)
        document['ports'][0]['width'] = 999
        document['bindings'][0]['expression'] = 'tampered'
        document['generics'][0]['value'] = False
        document['identity']['config_sha256'] = '0' * 64
        del document['identity']['selected_sources'][-1]
        self.assertEqual(manifest.ports[0].width, 1)
        self.assertEqual(manifest.bindings[0].expression, 'clk_core')
        self.assertEqual(dict(manifest.generics), SELECTED_GENERICS)
        self.assertEqual(manifest.identity, EXPECTED_PINS)
        with self.assertRaises(FrozenInstanceError):
            manifest.identity = None
        with self.assertRaises(TypeError):
            manifest.generics['PIPELINED_WISHBONE'] = False
        with self.assertRaises(TypeError):
            project_checked_port_map(manifest)['clk_i'] = 'other'

    def test_projection_equals_rows_checked_map(self):
        projection = project_checked_port_map(load_fixture())
        expected = checked_port_map(list(ROWS_PORTS), list(ROWS_BINDINGS))
        self.assertEqual(len(projection), 40)
        self.assertEqual(dict(projection), expected)
        self.assertEqual(list(projection), [row[0] for row in ROWS])
        self.assertEqual(projection['instr_rvalid_i'], 'core_ack_mux')

    def test_projection_equals_interim_check_binding(self):
        check_identity(CONFIG, PATCH, SOURCE, OVERLAY, [PREFIX + n for n in SOURCE_HASHES])
        interim = check_binding(TOP, OVERLAY, dict(SELECTED_GENERICS))
        manifest = load_fixture()
        self.assertEqual(dict(project_checked_port_map(manifest)), interim)
        self.assertEqual(dict(manifest.generics), SELECTED_GENERICS)
        self.assertEqual(len(interim), 40)

    def test_critical_17_port_subset_matches_accepted_manifest(self):
        critical = json.loads(ACK.read_text(encoding='utf-8'))['checked_binding']
        self.assertEqual(len(critical['ports']), 17)
        self.assertEqual(len(critical['bindings']), 17)
        manifest = load_fixture()
        ports = {p.name: p for p in manifest.ports}
        bindings = {b.port: b for b in manifest.bindings}
        names = []
        for port, binding in zip(critical['ports'], critical['bindings'], strict=True):
            name = port['name']
            names.append(name)
            self.assertEqual((ports[name].name, ports[name].direction,
                              ports[name].width, ports[name].role),
                             (name, port['direction'], port['width'], port['role']))
            self.assertEqual((bindings[name].kind, bindings[name].expression,
                              bindings[name].width, bindings[name].role),
                             (binding['kind'], binding['expression'],
                              binding['width'], binding['role']))
        self.assertEqual(len(set(names)), 17)
        self.assertEqual(sum(1 for n in names if n in ports), 17)

    def test_binding_mutations_fail_closed(self):
        cases = (
            ('role', lambda d: d['bindings'][8].update(role='clock'), 'width/role mismatch'),
            ('width', lambda d: d['bindings'][16].update(width=8), 'width/role mismatch'),
            ('omitted', lambda d: d['bindings'].__delitem__(8), 'missing required binding'),
            ('unknown', lambda d: d['bindings'][8].update(port='alien'), 'unknown port'),
            ('duplicate', lambda d: d['bindings'].append(dict(d['bindings'][8])),
             'duplicate binding'),
            ('duplicate port', lambda d: d['ports'].append(dict(d['ports'][0])),
             'duplicate port declaration'),
            ('direction', lambda d: d['ports'][20].update(direction='out'), 'constant on output'),
        )
        for label, mutate, diagnostic in cases:
            document = fixture_document()
            mutate(document)
            manifest = parse_typed_vhdl_binding_manifest(document)
            with self.subTest(case=label), self.assertRaisesRegex(BindingError, diagnostic):
                project_checked_port_map(manifest)

    def test_malformed_format_digest_and_keys_rejected(self):
        def bad(document, diagnostic):
            with self.assertRaisesRegex(ManifestError, diagnostic):
                parse_typed_vhdl_binding_manifest(document)

        document = fixture_document()
        document['format'] = 'typed-vhdl-binding/v2'
        bad(document, 'unsupported format')
        document = fixture_document()
        document['format'] = 'Typed-VHDL-Binding/V1'
        bad(document, 'unsupported format')
        for field in ('config_sha256', 'patch_sha256', 'overlay_sha256'):
            for value in ('3' * 63, 'G' * 64, 'A' * 64, 123):
                document = fixture_document()
                document['identity'][field] = value
                bad(document, 'SHA-256 digest')
        for value in ('c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a8', 'C' * 40):
            document = fixture_document()
            document['identity']['source_revision'] = value
            bad(document, '40-digit lowercase hex revision')
        document = fixture_document()
        document['extra'] = True
        bad(document, r"missing=\[\], extra=\['extra'\]")
        document = fixture_document()
        del document['generics']
        bad(document, r"missing=\['generics'\]")
        document = fixture_document()
        document['ports'][0]['depth'] = 1
        bad(document, 'keys: missing=')
        document = fixture_document()
        document['ports'][0]['width'] = True
        bad(document, 'positive integer')
        document = fixture_document()
        document['ports'][0]['width'] = '1'
        bad(document, 'positive integer')
        document = fixture_document()
        document['identity']['selected_sources'][0]['path'] = '/absolute/x.vhd'
        bad(document, 'relative path')
        for label, mutate, diagnostic in (
            ('duplicate generic', lambda d: d['generics'].append(
                {'name': 'pipelined_wishbone', 'value': True}), 'duplicate generic'),
            ('duplicate source', lambda d: d['identity']['selected_sources'].append(
                dict(d['identity']['selected_sources'][0])), 'duplicate selected source path'),
            ('empty ports', lambda d: d.update(ports=[]), 'non-empty JSON array'),
            ('float generic', lambda d: d['generics'][0].update(value=1.5),
             'boolean, integer or non-empty string'),
        ):
            document = fixture_document()
            mutate(document)
            with self.subTest(case=label):
                with self.assertRaisesRegex(ManifestError, diagnostic):
                    parse_typed_vhdl_binding_manifest(document)
        bad([], 'JSON object')

    def test_missing_binding_is_never_filled(self):
        document = fixture_document()
        document['bindings'] = document['bindings'][:39]
        manifest = parse_typed_vhdl_binding_manifest(document)
        self.assertEqual(len(manifest.bindings), 39)
        with self.assertRaisesRegex(BindingError, 'missing required binding: ext_perf_counters_i'):
            project_checked_port_map(manifest)


if __name__ == '__main__':
    unittest.main()