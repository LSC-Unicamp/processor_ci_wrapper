"""Saved real I-sw receipt against independent ACT and Sail inputs."""

import copy
import gzip
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from p1c_act_isw_case_oracle import assess  # noqa: E402


TESTS = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
ACT = TESTS / 'third_party_repositories/riscv-arch-test'


def inputs():
    expectation = json.loads((ROOT / 'tests/fixtures/p1c_act_isw_per_case_expectation.json').read_bytes())
    package = (TESTS / 'build/act4-cv32e40s/packages/I-sw-00.json').read_bytes()
    sail = (TESTS / 'build/act4-cv32e40s/upstream_work/processorci-cv32e40s-rv32imc/build/rv32i/I/I-sw-00.sig').read_bytes()
    assembly = (ACT / 'tests/rv32i/I/I-sw-00.S').read_bytes()
    manifest = (ROOT / 'docs/p1c-act-breadth-manifest-2026-12-13.json').read_bytes()
    receipt = (ROOT / expectation['receipt']).read_bytes()
    return expectation, package, sail, assembly, manifest, receipt


def run(data):
    return assess(*data, ROOT)


def mutated(receipt, change):
    record = json.loads(gzip.decompress(receipt))
    change(record)
    return gzip.compress((json.dumps(record, sort_keys=True) + '\n').encode(), mtime=0)


def test_pinned_isw_directed_saved_plan_and_fail_closed_mutations():
    base = inputs()
    accepted = run(base)
    assert accepted['status'] == 'directed_saved'
    assert accepted['legacy_signature_status'] == 'smoke_only'
    assert (accepted['core_responses'], accepted['data_responses'],
            accepted['anchored_stores'], accepted['sail_signature_words']) == (2030, 530, 3, 15220)

    def anchor(record):
        next(e for e in record['response_edges']['data']
             if e['write'] and e['address'] == 0xB5D4)['wdata'] ^= 1

    def read(record):
        next(e for e in record['response_edges']['data'] if not e['write'])['rdata'] ^= 1

    def final(record):
        next(e for e in record['final_written_words'] if e['address'] == 0xB5D4)['value'] ^= 1

    def duplicate_tohost(record):
        edge = copy.deepcopy(next(e for e in record['response_edges']['data']
                                  if e['write'] and e['address'] == 107424))
        edge['tick'] += 1
        record['response_edges']['data'].append(edge)

    for change, path in ((anchor, 'anchors'), (read, 'first_response_mismatch'),
                         (final, 'final_written_words'), (duplicate_tohost, 'tohost')):
        result = run((*base[:5], mutated(base[5], change)))
        assert result['status'] == 'failed'
        assert path in result['first_mismatch']['path']
        assert result['legacy_signature_status'] == 'smoke_only'

    changed_assembly = base[3].replace(b'0x85091f07', b'0x85091f06', 1)
    result = run((base[0], base[1], base[2], changed_assembly, base[4], base[5]))
    assert result['status'] == 'failed'
    assert result['first_mismatch']['path'] == 'inputs.assembly'

    broken = run((*base[:5], b'not a gzip receipt'))
    assert broken['status'] == 'failed'
    assert broken['first_mismatch']['path'] == 'inputs_or_receipt'
