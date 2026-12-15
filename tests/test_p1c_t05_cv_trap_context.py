"""Source-decoded trap-store payloads from prior RVFI GPR state."""

import copy
import gzip
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scripts.qualification.oracles import act_t05_cv_trap_context as context
from scripts.qualification.oracles import act_t05_sail_store_plan as plan_reader


PLAN = ROOT / 'tests/fixtures/p1c_act_t05_sail_store_plans.json'
PLAN_SHA = '5ddefbc4fe5ee5a1fcc9f5e2d96d53df6c36f71c87bc4cfabf865fc9a91b06d3'
REPORTS = {
    'I-sb-00': '7b78be18a9edd5ae4bde509c290c863d0d5e1ca60e90bdbace44562d9fd0bb8d',
    'I-sh-00': '3f1d498a3f9041be30f9ee661b27cf378ef1f0bf45cc4e056d6476cb67151ae3',
}
ELF_DIR = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests/build/'
               'act4-cv32e40s/upstream_work/processorci-cv32e40s-rv32imc/'
               'elfs/rv32i/I')


def inputs(name):
    assert plan_reader.sha(PLAN) == PLAN_SHA
    plan = json.loads(PLAN.read_text())['cases'][name]
    elf = ELF_DIR / f'{name}.elf'
    assert plan_reader.sha(elf) == plan['pins']['elf_sha256']
    segments = plan_reader.elf_load_segments(elf.read_bytes())
    report = ROOT / f'docs/p1c-act-{name}-corrected-map-2026-12-13.json.gz'
    assert plan_reader.sha(report) == REPORTS[name]
    saved = json.loads(gzip.decompress(report.read_bytes()))
    return plan, saved, segments


@pytest.mark.parametrize('name', REPORTS)
def test_all_eight_trap_bus_payloads_follow_source_and_prior_gpr(name):
    plan, saved, segments = inputs(name)
    assert plan_reader.compare_saved(plan, saved)['first_mismatch'] is None
    result = context.compare_trap_context(saved, plan, segments)
    assert result['first_mismatch'] is None
    assert len(result['trap_stores']) == 8
    assert result['bus_payload_oracle'] == 'source_instruction_plus_prior_rvfi_gpr'
    assert [entry['pc'] for entry in result['trap_stores']] == plan['trap_pc']
    assert [entry['address'] for entry in result['trap_stores']] == plan['trap_addresses']


@pytest.mark.parametrize('name', REPORTS)
def test_trap_first_mismatch_controls(name):
    plan, saved, segments = inputs(name)
    source = {entry['order']: entry for entry in saved['retired']}
    index = next(i for i, row in enumerate(saved['retired_mem_writes'])
                 if int(source[row['order']]['pc'], 16) == plan['trap_pc'][0])
    edge_index = [i for i, row in enumerate(saved['response_edges']['data'])
                  if row['write']][index]
    store_order = saved['retired_mem_writes'][index]['order']

    for field, changed, expected in (
        ('address', 4, 'address'), ('wdata', 1, 'data'), ('mask', 1, 'mask')):
        altered = copy.deepcopy(saved)
        altered['response_edges']['data'][edge_index][field] ^= changed
        assert context.compare_trap_context(altered, plan, segments)[
            'first_mismatch']['field'] == expected

    altered = copy.deepcopy(saved)
    altered['retired_mem_writes'][index]['value'] = '00000000'
    assert context.compare_trap_context(altered, plan, segments)[
        'first_mismatch']['field'] == 'retired_data'

    first_insn = next(row for row in saved['retired'] if row['order'] == store_order)
    rs2 = (int(first_insn['insn'], 16) >> 20) & 31
    prior = [i for i, row in enumerate(saved['retired'])
             if row['order'] < store_order and row['rd'] == rs2 and not row['trap']]
    assert prior
    altered = copy.deepcopy(saved)
    altered['retired'][prior[-1]]['value'] = (
        f"{int(altered['retired'][prior[-1]]['value'], 16) ^ 1:08x}")
    assert context.compare_trap_context(altered, plan, segments)[
        'first_mismatch']['field'] == 'data'

    altered = copy.deepcopy(saved)
    for prior_index in prior:
        altered['retired'][prior_index]['rd'] = 0
    assert context.compare_trap_context(altered, plan, segments)[
        'first_mismatch']['field'] == 'unknown_prior_register'

    altered = copy.deepcopy(saved)
    next(row for row in altered['retired'] if row['order'] == store_order)[
        'insn'] = '00000013'
    assert context.compare_trap_context(altered, plan, segments)[
        'first_mismatch']['field'] == 'source_instruction'

    altered = copy.deepcopy(saved)
    altered['retired'].append(copy.deepcopy(altered['retired'][-1]))
    assert context.compare_trap_context(altered, plan, segments)[
        'first_mismatch']['field'] == 'duplicate_retirement_order'
