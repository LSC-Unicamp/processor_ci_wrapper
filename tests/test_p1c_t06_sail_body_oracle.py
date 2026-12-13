"""Pinned Sail test-body control flow against saved CV32E40S RVFI."""

import gzip
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from p1c_t06_sail_body_oracle import assess, CASES  # noqa: E402


TESTS = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
ACT = TESTS / 'third_party_repositories/riscv-arch-test'
BASE = TESTS / 'build/act4-cv32e40s/upstream_work/processorci-cv32e40s-rv32imc'


def inputs(name):
    fixture = json.loads(gzip.decompress(
        (ROOT / 'tests/fixtures/p1c_t06_sail_body_pcs.json.gz').read_bytes()))
    manifest = json.loads((ROOT / 'docs/p1c-act-breadth-manifest-2026-12-13.json').read_bytes())
    return (name, fixture, manifest,
            (TESTS / f'build/act4-cv32e40s/packages/{name}.json').read_bytes(),
            (ACT / f'tests/rv32i/I/{name}.S').read_bytes(),
            (BASE / f'elfs/rv32i/I/{name}.elf.objdump').read_bytes(),
            (BASE / f'elfs/rv32i/I/{name}.elf').read_bytes(),
            (BASE / f'build/rv32i/I/{name}.sig').read_bytes(),
            (ROOT / f'docs/p1c-act-{name}-corrected-map-2026-12-13.json.gz').read_bytes())


def change_receipt(data, edit):
    record = json.loads(gzip.decompress(data[-1]))
    edit(record)
    return (*data[:-1], gzip.compress((json.dumps(record, sort_keys=True) + '\n').encode(), mtime=0))


def test_three_source_bounded_sail_bodies_match_saved_rvfi_and_results():
    expected = {'I-beq-00': 3528, 'I-jal-00': 16052, 'I-jalr-00': 2970}
    fixture = inputs('I-beq-00')[1]
    tool = Path('/home/gabcro/.local/processorci-sail-0.13.1/bin/sail_riscv_sim')
    config = TESTS / 'build/act4-cv32e40s/dut_config/sail.json'
    assert hashlib.sha256(tool.read_bytes()).hexdigest() == fixture['tool_sha256']
    assert hashlib.sha256(config.read_bytes()).hexdigest() == fixture['config_sha256']
    for name in CASES:
        result = assess(*inputs(name))
        assert result['status'] == 'directed_saved', (name, result)
        assert result['body_retirements'] == expected[name]
        assert result['legacy_signature_status'] == 'smoke_only'
        assert result['excluded_prefix_retirements'] > 0
        assert result['excluded_tail_retirements'] > 0


def test_wrong_self_consistent_branch_path_trap_and_result_fail_at_first_boundary():
    base = inputs('I-beq-00')
    first = base[1]['cases']['I-beq-00']['first_label_pc']

    def wrong_path(record):
        rows = record['retired']
        index = next(i for i, row in enumerate(rows)
                     if int(row['pc'], 16) == first and not row['trap'])
        # The source BEQ target is 0x1020; a taken branch is locally legal,
        # with the package's target instruction, but Sail requires 0x101c.
        rows[index + 1]['pc'] = '00001020'
        rows[index + 1]['insn'] = rows[index + 2]['insn']

    result = assess(*change_receipt(base, wrong_path))
    assert result['status'] == 'failed'
    assert result['first_mismatch']['path'].endswith('body[1]')

    def body_trap(record):
        rows = record['retired']
        index = next(i for i, row in enumerate(rows)
                     if int(row['pc'], 16) == first and not row['trap'])
        rows[index + 1]['trap'] = 1

    result = assess(*change_receipt(base, body_trap))
    assert result['status'] == 'failed'
    assert result['first_mismatch']['path'].endswith('body[1]')

    def wrong_response(record):
        next(edge for edge in record['response_edges']['data'] if not edge['write'])['rdata'] ^= 1

    result = assess(*change_receipt(base, wrong_response))
    assert result['status'] == 'failed'
    assert result['first_mismatch']['path'] == 'receipt.first_response_mismatch'

    def wrong_final_state(record):
        record['terminal_bound_snapshot']['tohost_word'] = '00000003'

    result = assess(*change_receipt(base, wrong_final_state))
    assert result['status'] == 'failed'
    assert result['first_mismatch']['path'] == 'receipt.terminal_bound_snapshot'

    broken = assess(*(*base[:-1], b'not gzip'))
    assert broken['status'] == 'failed'
    assert broken['first_mismatch']['path'] == 'inputs_or_receipt'
