"""Pinned independent Sail body-store plan against saved ACT DATA writes."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scripts.qualification.oracles import act_t05_sail_store_plan as oracle
import cv32e40s_act_breadth as breadth
from act_execution_oracle_audit import selected_signature_write_bytes


FIXTURE = ROOT / 'tests/fixtures/p1c_act_t05_sail_store_plans.json'
FIXTURE_SHA = '5ddefbc4fe5ee5a1fcc9f5e2d96d53df6c36f71c87bc4cfabf865fc9a91b06d3'
REPORT_SHAS = {
    'I-sb-00': '7b78be18a9edd5ae4bde509c290c863d0d5e1ca60e90bdbace44562d9fd0bb8d',
    'I-sh-00': '3f1d498a3f9041be30f9ee661b27cf378ef1f0bf45cc4e056d6476cb67151ae3',
}
ACT_BUILD = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests/build/act4-cv32e40s')
SAIL = Path('/home/gabcro/.local/processorci-sail-0.13.1/bin/sail_riscv_sim')


def prepared(name):
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    assert oracle.sha(FIXTURE) == FIXTURE_SHA
    fixture = json.loads(FIXTURE.read_text())
    assert fixture['schema'] == 'p1c-act-t05-sail-store-plan/v1'
    plan = fixture['cases'][name]
    elf = ACT_BUILD / f'upstream_work/processorci-cv32e40s-rv32imc/elfs/rv32i/I/{name}.elf'
    objdump = Path(str(elf) + '.objdump')
    assert {key: oracle.sha(path) for key, path in {
        'elf_sha256': elf, 'objdump_sha256': objdump,
        'sail_sha256': SAIL, 'config_sha256': ACT_BUILD / 'dut_config/sail.json',
    }.items()} == {key: value for key, value in plan['pins'].items()
                   if key != 'trace_sha256'}
    raw_trace = gzip.decompress((ROOT / 'tests/fixtures' /
        f'p1c_act_t05_{name}_sail_trace.txt.gz').read_bytes())
    assert hashlib.sha256(raw_trace).hexdigest() == plan['pins']['trace_sha256']
    assert oracle.parse_trace(raw_trace.decode(), objdump.read_text()) == {
        key: value for key, value in plan.items() if key != 'pins'}
    _, cases, *_ = breadth.preflight(bench)
    package = json.loads((breadth.PACKAGE_ROOT / f'{name}.json').read_text())
    assert oracle.elf_load_segments(elf.read_bytes()) == [
        (segment['address'], bytes.fromhex(segment['hex']))
        for segment in package['segments']]
    report = ROOT / f'docs/p1c-act-{name}-corrected-map-2026-12-13.json.gz'
    assert oracle.sha(report) == REPORT_SHAS[name]
    return plan, json.loads(gzip.decompress(report.read_bytes())), cases[name]


@pytest.mark.parametrize('name', REPORT_SHAS)
def test_pinned_sail_body_stores_and_saved_final_bytes(name):
    plan, saved, case = prepared(name)
    comparison = oracle.compare_saved(plan, saved)
    assert comparison['first_mismatch'] is None
    assert comparison['body_stores'] == {'I-sb-00': 162, 'I-sh-00': 158}[name]
    assert comparison['trap_stores_address_mask_only'] == 8
    assert comparison['trap_payload_status'] == 'unsupported_platform_context'
    edges = saved['response_edges']['data']
    selected = selected_signature_write_bytes(
        edges, case['signature_start'], case['reference_words'])
    assert selected['first_mismatch'] is None
    final = breadth.replay_data_writes(case['image'], edges, saved['final_written_words'])
    assert final['first_invalid'] is final['first_final_mismatch'] is None


@pytest.mark.parametrize('name', REPORT_SHAS)
def test_first_mismatch_controls(name):
    plan, saved, _ = prepared(name)
    source = {row['order']: row for row in saved['retired']}
    writes = saved['retired_mem_writes']
    edges = [row for row in saved['response_edges']['data'] if row['write']]
    body_index = next(index for index, row in enumerate(writes)
                      if int(source[row['order']]['pc'], 16) not in plan['trap_pc']
                      and edges[index]['mask'] != 15)
    edge_index = [index for index, row in enumerate(saved['response_edges']['data'])
                  if row['write']][body_index]
    for field, value in [('address', edges[body_index]['address'] + 4),
                         ('mask', edges[body_index]['mask'] ^ 1),
                         ('wdata', edges[body_index]['wdata'] ^
                          (1 << (8 * (edges[body_index]['address'] & 3))))]:
        altered = copy.deepcopy(saved)
        altered['response_edges']['data'][edge_index][field] = value
        assert oracle.compare_saved(plan, altered)['first_mismatch']['field'] == (
            'selected_value' if field == 'wdata' else field)
    altered = copy.deepcopy(saved)
    left = altered['response_edges']['data'][edge_index]
    next_index = next(index for index in range(edge_index + 1,
                       len(altered['response_edges']['data']))
                      if altered['response_edges']['data'][index]['write'])
    right = altered['response_edges']['data'][next_index]
    altered['response_edges']['data'][edge_index] = right
    altered['response_edges']['data'][next_index] = left
    assert oracle.compare_saved(plan, altered)['first_mismatch'] is not None
    trap_index = next(index for index, row in enumerate(writes)
                      if int(source[row['order']]['pc'], 16) in plan['trap_pc'])
    altered = copy.deepcopy(saved)
    actual_index = [index for index, row in enumerate(altered['response_edges']['data'])
                    if row['write']][trap_index]
    altered['response_edges']['data'][actual_index]['address'] += 4
    assert oracle.compare_saved(plan, altered)['first_mismatch']['field'] == 'trap_address_mask'
    altered = copy.deepcopy(saved)
    altered['response_edges']['data'].append(
        copy.deepcopy(altered['response_edges']['data'][actual_index]))
    assert oracle.compare_saved(plan, altered)['first_mismatch']['field'] == 'count'
