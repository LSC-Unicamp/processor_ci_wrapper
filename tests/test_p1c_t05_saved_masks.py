"""Execution-sensitive T05 selected and preserved byte oracles on saved ACT runs."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_cv32e40s_act_breadth as breadth
from p1c_act_execution_oracle_audit import selected_signature_write_bytes


CASES = {
    'I-sb-00': ('7b78be18a9edd5ae4bde509c290c863d0d5e1ca60e90bdbace44562d9fd0bb8d',
                {1, 2, 4, 8}, 103, 170, 1),
    'I-sh-00': ('3f1d498a3f9041be30f9ee661b27cf378ef1f0bf45cc4e056d6476cb67151ae3',
                {3, 12}, 198, 166, 2),
}


@pytest.mark.parametrize('name', CASES)
def test_saved_t05_masks_selected_bytes_and_preserve_other_lanes(name):
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    _, cases, *_ = breadth.preflight(bench)
    item = cases[name]
    digest, required_masks, selected_count, write_count, omitted_lane = CASES[name]
    path = ROOT / f'docs/p1c-act-{name}-corrected-map-2026-12-13.json.gz'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    saved = json.loads(gzip.decompress(path.read_bytes()))
    assert saved['terminal_bound_snapshot']['tohost_word'] == '00000001'
    edges = saved['response_edges']['data']
    masks = {edge['mask'] for edge in edges if edge['write'] and edge['mask'] != 15}
    assert masks == required_masks
    assert breadth.compare_retired_writes(edges, saved['retired_mem_writes']) == {
        'bus_write_count': write_count, 'retired_write_count': write_count,
        'first_mismatch': None}
    selected = selected_signature_write_bytes(
        edges, item['signature_start'], item['reference_words'])
    assert selected['selected_write_bytes'] == selected_count
    assert selected['first_mismatch'] is None
    final = breadth.replay_data_writes(item['image'], edges, saved['final_written_words'])
    assert final['first_invalid'] is final['first_final_mismatch'] is None

    changed_edge = copy.deepcopy(edges)
    next(edge for edge in changed_edge if edge['write'] and edge['mask'] != 15 and
         item['signature_start'] <= edge['address'] < item['signature_end'])['wdata'] ^= 1
    assert selected_signature_write_bytes(
        changed_edge, item['signature_start'], item['reference_words'])[
            'first_mismatch'] is not None

    masked = next(edge for edge in edges if edge['write'] and edge['mask'] != 15 and
                  item['signature_start'] <= edge['address'] < item['signature_end'])
    assert not masked['mask'] & (1 << omitted_lane)
    changed_final = copy.deepcopy(saved['final_written_words'])
    next(word for word in changed_final if word['address'] == masked['address'] & ~3)[
        'value'] ^= 1 << (8 * omitted_lane)
    assert breadth.replay_data_writes(item['image'], edges, changed_final)[
        'first_final_mismatch'] is not None
