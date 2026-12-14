"""Independent finite Aquila protocol classification and admission coupling."""

from copy import deepcopy
import json
from pathlib import Path

from core.aquila_native_protocol import detect_pinned_aquila_native_protocol
from core.aquila_native_top_admission import admit_saved_aquila_native_top
from core.aquila_source_association import AquilaSourceReceipt, _ASSOCIATIONS


SAVED = (Path(__file__).resolve().parents[1] /
         'docs/p2a-aquila-json-observation-2026-12-14.json')


def test_exact_native_protocol_and_fail_closed_mutations():
    saved = json.loads(SAVED.read_text())
    source = AquilaSourceReceipt(
        'source_associated', 'Pinned SIMULATION source.',
        tuple((item['relative'], item['sha256']) for item in saved['source_order']),
        _ASSOCIATIONS,
    )
    detected = detect_pinned_aquila_native_protocol(source, saved)
    assert (detected.status, detected.protocol, detected.profile) == (
        'identified', 'native/custom', 'aquila-native-imem-dmem-device-v1')
    admitted = admit_saved_aquila_native_top(source, saved)
    assert admitted.status == 'admitted'
    assert admitted.protocol == detected
    assert admitted.topology is not None
    assert admitted.topology.physical_storage == 'unknown'

    mutations = (
        (lambda r: r.__setitem__('tool_sha256', '0' * 64), 'provenance'),
        (lambda r: r['source_order'][1].__setitem__('sha256', '0' * 64), 'source list'),
        (lambda r: r['argv'].__setitem__(8, '-DOTHER'), 'argv'),
        (lambda r: r['raw_files']['aquila_top.json'].__setitem__('sha256', '0' * 64),
         'raw JSON'),
        (lambda r: r['selected_child'].__setitem__('module', 'other_top'), 'provenance'),
        (lambda r: r['top_ports'][0].__setitem__('width', 2), 'port signature'),
        (lambda r: r['top_ports'][1].__setitem__('direction', 'OUTPUT'),
         'port signature'),
        (lambda r: r['top_ports'][6].__setitem__('width', 32), 'port signature'),
        (lambda r: r['top_parameters'][2].__setitem__('resolved_literal', "32'sh20"),
         'resolved parameters'),
    )
    for change, reason in mutations:
        mutated = deepcopy(saved)
        change(mutated)
        rejected = detect_pinned_aquila_native_protocol(source, mutated)
        assert rejected.status == 'unsupported'
        assert rejected.protocol is None and rejected.profile is None
        assert reason in rejected.reason
        assert admit_saved_aquila_native_top(source, mutated).status == 'unsupported'

    stale = AquilaSourceReceipt('source_associated', source.reason,
                                source.source_hashes[:-1], source.associations)
    assert detect_pinned_aquila_native_protocol(stale, saved).status == 'unsupported'
    malformed = AquilaSourceReceipt('source_associated', source.reason, None,
                                    source.associations)
    assert detect_pinned_aquila_native_protocol(malformed, saved).status == 'unsupported'
    # Protocol identification does not depend on the separate role associations.
    wrong_roles = AquilaSourceReceipt(source.status, source.reason,
                                       source.source_hashes, source.associations[:-1])
    assert detect_pinned_aquila_native_protocol(wrong_roles, saved) == detected
    assert admit_saved_aquila_native_top(wrong_roles, saved).status == 'unsupported'
