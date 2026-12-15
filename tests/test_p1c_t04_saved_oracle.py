"""Five pinned ACT load receipts against independent Sail body plans."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scripts.qualification.oracles import act_t04_saved_oracle as oracle
from scripts.qualification.oracles import act_t05_sail_store_plan as stores
from scripts.qualification.oracles import act_t05_cv_trap_context as context
import cv32e40s_act_breadth as breadth
from scripts.qualification.oracles.act_subword_oracle import compare_subword_loads, parse_retload


PLAN = ROOT / 'tests/fixtures/p1c_act_t04_sail_body_plans.json'
PLAN_SHA = 'c40e5a8171e97aee9e6bb93a3a3081760c0ad506342f45df9839ee86fa17a3d3'
BUILD = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests/build/act4-cv32e40s')
ELF_DIR = BUILD / 'upstream_work/processorci-cv32e40s-rv32imc/elfs/rv32i/I'
SAIL = Path('/home/gabcro/.local/processorci-sail-0.13.1/bin/sail_riscv_sim')
REPORTS = {
    'I-lw-00': ('ad87ecf6659facf6dc2621317a9e96cb698bd752778497edb83b7e7ad8287c89',
                '1c4d36597e16d5ac90e9bd56ae7d7ac03ee79949a989b39d9da2c683e957a636'),
    'I-lb-00': ('d4d61986836a19f0e960079567041ac14a317531120bff0fe3ef4e602247f222',
                '589a25d0c25eaf1fa955a844e93da8374da6fa3d6b4facf3b386f7bccd56e031'),
    'I-lbu-00': ('d8ba918fa230e9283905a5cc75b1369d717a4f55d2fa1924c408f2e4ea7d2b1e',
                 'ebdb2d9c0eb71e6aecedef3a1d7573e3276a1435654b78ff28f1a9bb23c9e442'),
    'I-lh-00': ('92576f362c497e10a285d629924281a6327811d8013e42dfa141d2bad1d4e688',
                '1f83e0617bce7d76acb366985745af242db8065ea997d5927be596a949d06350'),
    'I-lhu-00': ('7cd88a92114b1b4cd9e7534f132ae1be720c98a2e2150617b4038f1a9fd0792d',
                 'cd761673c35e0942a9f04002367505f63560f902c3fd27e92253f78b8d08d244'),
}


@pytest.fixture(scope='module')
def pinned():
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    assert stores.sha(PLAN) == PLAN_SHA
    _, cases, *_ = breadth.preflight(bench, subword_loads=True)
    return json.loads(PLAN.read_text())['cases'], cases


def inputs(name, pinned):
    plans, cases = pinned
    plan = plans[name]
    elf = ELF_DIR / f'{name}.elf'
    objdump = Path(str(elf) + '.objdump')
    assert {key: stores.sha(path) for key, path in {
        'elf_sha256': elf, 'objdump_sha256': objdump,
        'sail_sha256': SAIL, 'config_sha256': BUILD / 'dut_config/sail.json',
    }.items()} == {key: value for key, value in plan['pins'].items()
                   if key != 'trace_sha256'}
    package = json.loads((breadth.PACKAGE_ROOT / f'{name}.json').read_text())
    segments = stores.elf_load_segments(elf.read_bytes())
    assert segments == [(row['address'], bytes.fromhex(row['hex']))
                        for row in package['segments']]
    trace = gzip.decompress((ROOT / 'tests/fixtures' /
        f'p1c_act_t04_{name}_sail_trace.txt.gz').read_bytes())
    assert hashlib.sha256(trace).hexdigest() == plan['pins']['trace_sha256']
    assert oracle.parse_body_loads(trace.decode(), objdump.read_text()) == plan['loads']
    assert stores.parse_trace(trace.decode(), objdump.read_text()) == plan['stores']
    prefix = ROOT / ('docs/p1c-act-' + name + '-' +
        ('corrected-map' if name == 'I-lw-00' else 'subword') +
        '-2026-12-13.json')
    report, stdout = Path(str(prefix) + '.gz'), Path(str(prefix) + '.stdout.gz')
    assert (stores.sha(report), stores.sha(stdout)) == REPORTS[name]
    return plan, json.loads(gzip.decompress(report.read_bytes())), \
        gzip.decompress(stdout.read_bytes()).decode(), cases[name], segments


@pytest.mark.parametrize('name', REPORTS)
def test_saved_load_result_response_store_and_final_state(name, pinned):
    plan, saved, raw, case, segments = inputs(name, pinned)
    assert oracle.compare_body_loads(plan['loads'], saved)['first_mismatch'] is None
    assert oracle.compare_all_load_results(
        saved['retired'], saved['response_edges']['data'])['first_mismatch'] is None
    if name != 'I-lw-00':
        rows = parse_retload(raw)
        assert compare_subword_loads(saved['retired'], rows,
                                     saved['response_edges']['data'])['first_mismatch'] is None
        if name == 'I-lb-00':
            assert saved['status'] == 'captured_nonpass'
            assert saved['subword_loads']['first_mismatch'] is not None
        else:
            assert saved['subword_loads']['first_mismatch'] is None
    assert stores.compare_saved(plan['stores'], saved)['first_mismatch'] is None
    assert context.compare_trap_context(saved, plan['stores'], segments)[
        'first_mismatch'] is None
    assert breadth.compare_retired_writes(
        saved['response_edges']['data'], saved['retired_mem_writes'])['first_mismatch'] is None
    memory = breadth.compare_reference_image(
        case['image'], saved['response_edges'], case['signature_start'],
        case['reference_words'])
    assert all(memory[key] is None for key in ('first_invalid',
               'first_response_mismatch', 'first_signature_mismatch'))
    final = breadth.replay_data_writes(
        case['image'], saved['response_edges']['data'], saved['final_written_words'])
    assert final['first_invalid'] is final['first_final_mismatch'] is None
    assert final['printer_count'] == (53 if name in {'I-lbu-00', 'I-lhu-00'} else 52)
    assert saved['terminal_bound_snapshot']['tohost_word'] == '00000001'
    assert oracle.compare_final_gpr(saved) == {'first_mismatch': None, 'registers': 32}


@pytest.mark.parametrize('name', REPORTS)
def test_first_load_and_response_mutations_fail_closed(name, pinned):
    plan, saved, raw, case, _ = inputs(name, pinned)
    begin, end = plan['loads']['body_range']
    retired_loads = [row for row in saved['retired'] if not row['trap'] and
                     int(row['insn'], 16) & 0x7f == 0x03]
    read_indexes = [i for i, row in enumerate(saved['response_edges']['data'])
                    if not row['write']]
    first = next(i for i, row in enumerate(retired_loads)
                 if begin <= int(row['pc'], 16) < end and row['rd'] != 0)
    edge_index = read_indexes[first]
    for field, change, expected in (('address', 4, 'address'),
                                    ('mask', 1, 'mask'),
                                    ('rdata', 1 << (8 * (saved['response_edges']['data'][
                                        edge_index]['address'] & 3)), 'response_result')):
        altered = copy.deepcopy(saved)
        altered['response_edges']['data'][edge_index][field] ^= change
        assert oracle.compare_body_loads(plan['loads'], altered)[
            'first_mismatch']['field'] == expected
    altered = copy.deepcopy(saved)
    changed = next(row for row in altered['retired']
                   if row['order'] == retired_loads[first]['order'])
    changed['value'] = f"{int(changed['value'], 16) ^ 1:08x}"
    assert oracle.compare_body_loads(plan['loads'], altered)[
        'first_mismatch']['field'] == 'result'
    altered = copy.deepcopy(saved)
    changed = next(row for row in altered['retired']
                   if row['order'] == retired_loads[first]['order'])
    changed['pc'] = f"{int(changed['pc'], 16) + 4:08x}"
    assert oracle.compare_body_loads(plan['loads'], altered)[
        'first_mismatch']['field'] == 'pc'
    altered = copy.deepcopy(saved)
    del altered['response_edges']['data'][edge_index]
    assert oracle.compare_body_loads(plan['loads'], altered)[
        'first_mismatch']['field'] == 'load_response_count'
    altered = copy.deepcopy(saved)
    altered['response_edges']['data'][edge_index]['rdata'] ^= 1
    assert breadth.compare_reference_image(
        case['image'], altered['response_edges'], case['signature_start'],
        case['reference_words'])['first_response_mismatch'] is not None
    if name != 'I-lw-00':
        rows = parse_retload(raw)
        rows[0]['mask'] ^= 1
        assert compare_subword_loads(saved['retired'], rows,
                                     saved['response_edges']['data'])['first_mismatch'] is not None
    altered = copy.deepcopy(saved)
    altered['final_written_words'][0]['value'] ^= 1
    assert breadth.replay_data_writes(case['image'], altered['response_edges']['data'],
        altered['final_written_words'])['first_final_mismatch'] is not None
    altered = copy.deepcopy(saved)
    altered['terminal_bound_snapshot']['gpr']['1'] = 'ffffffff'
    assert oracle.compare_final_gpr(altered)['first_mismatch']['field'] == 'terminal_gpr'
