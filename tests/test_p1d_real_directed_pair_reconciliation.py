"""Reconcile the two accepted real-core jobs without another HDL run."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PAIR = ROOT / 'docs/p1d-real-core-load-store-pair-2026-12-13.json'
NEO = ROOT / 'docs/p1d-neorv32-directed-five-word-2026-12-13.json'
EXPECTED = (('read', 0x100, 5), ('write', 0x104, 5), ('write', 0x3C, 5))


def _events(records):
    return tuple((entry['kind'], entry['address'], entry['value']) for entry in records)


def _neo_directed(records):
    return tuple(('write' if entry['we'] else 'read', entry['addr'],
                  entry['wdata'] if entry['we'] else entry['rdata']) for entry in records)


def test_real_pair_has_same_response_values_and_directed_completion():
    old = json.loads(PAIR.read_text())
    new = json.loads(NEO.read_text())
    assert old['schema'] == 'p1d-real-core-load-store-pair-receipt/v1'
    pair = old['attempts'][-1]
    assert pair['label'] == 'corrected_retry'
    assert pair['pair']['equal_outcomes'] is True
    cv, previous_neo = pair['cases']['cv'], pair['cases']['neo']
    assert (cv['status'], cv['completion'], cv['first_mismatch']) == ('pass', True, None)
    assert _events(cv['events']) == EXPECTED
    assert _events(previous_neo['events']) == EXPECTED
    assert previous_neo['image_sha256'] == new['image_sha256']
    assert previous_neo['data_image_sha256'] == new['data_image_sha256']
    old_pins, new_pins = previous_neo['pins'], new['pins']
    assert (old_pins['source_revision'], old_pins['generic_actuals'], old_pins['connections']) == (
        new_pins['source_revision'], new_pins['generic_actuals'], new_pins['connections'])
    assert sorted(old_pins['input_hashes'].values()) == sorted(new_pins['input_hashes'].values())
    result = new['result']
    directed = result['directed_validation']
    assert (result['status'], result['stage'], result['smoke_only']) == ('pass', 'directed', False)
    assert (directed['status'], directed['first_mismatch'], directed['observed_count'],
            directed['expected_count'], directed['response_count'],
            directed['completion_count']) == ('passed', None, 3, 3, 3, 1)
    assert _neo_directed(directed['observed_events']) == EXPECTED
    assert tuple(row['rdata'] for row in directed['response_events']) == (5, 0, 0)
    assert _neo_directed([{**directed['observed_events'][1], 'wdata': 6}]) != EXPECTED[1:2]
