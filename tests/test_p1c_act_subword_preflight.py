"""Source-only pins for the four ACT subword load packages."""

import hashlib
import gzip
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cv32e40s_act_breadth as breadth
from scripts.qualification.oracles.act_subword_oracle import compare_subword_loads, parse_retload


def test_subword_extension_preserves_seven_case_receipt_and_pins_four_inputs():
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    base, seven, *_ = breadth.preflight(bench)
    extended, eleven, *_ = breadth.preflight(bench, subword_loads=True)
    assert set(seven) <= set(eleven)
    assert len(seven) == 7 and len(eleven) == 11
    assert set(extended['cases']) == set(eleven)
    for name in ('I-lb-00', 'I-lbu-00', 'I-lh-00', 'I-lhu-00'):
        item = extended['cases'][name]
        assert item['gate'] == 'T04'
        assert hashlib.sha256((breadth.PACKAGE_ROOT / f'{name}.json').read_bytes()).hexdigest() == (
            item['package_sha256'])
        assert eleven[name]['signature_start'] == item['signature_start']
        assert eleven[name]['tohost'] == item['signature_end']
    assert base['cases'] == {name: extended['cases'][name] for name in seven}
    expected_tops = {
        'I-lb-00': 'dea89575836c68ccf3578d58ec387827c9a2e093a13578229ba45a63fffcbaad',
        'I-lbu-00': '38a2cd91fda9f31d5d7ec7c8e795d8e1eae4479ce63202eccf13d7185543b856',
        'I-lh-00': '8b79856a970236e7df1970106f6a4917f99f90f522c2bb71d784874e4ea020ab',
        'I-lhu-00': '9c8ab37a52f2b28868af53ee4856b16e9399928e5d9a3e2b20d1c2faac9269b6',
    }
    _, _, base_top, *_ = breadth.preflight(bench, subword_loads=True)
    for name, expected in expected_tops.items():
        top = breadth.observed_top(base_top, eleven[name]['tohost'],
                                   capture_subword_loads=True)
        assert breadth.sha(top.encode()) == expected
        assert top.count('RETLOAD:') == 1


def test_subword_extension_rejects_byte_drift_before_hdl(tmp_path, monkeypatch):
    changed = tmp_path / 'manifest.json'
    changed.write_bytes(breadth.SUBWORD_MANIFEST.read_bytes() + b'\n')
    monkeypatch.setattr(breadth, 'SUBWORD_MANIFEST', changed)
    with pytest.raises(RuntimeError, match='extension changed'):
        breadth.preflight(Path('/tmp/rv-bench-p1c-act-breadth'), subword_loads=True)


def test_subword_result_oracle_sign_extends_accepted_response_and_rejects_mutations():
    cases = [(0, 1, 0x00000080, 0xffffff80),
             (4, 1, 0x00000080, 0x00000080),
             (1, 2, 0x00008000, 0xffff8000),
             (5, 2, 0x00008000, 0x00008000)]
    for funct3, size, word, expected in cases:
        insn = (funct3 << 12) | 0x03
        retired = [dict(order=1, insn=f'{insn:08x}', trap=0, rd=3,
                        value=f'{expected:08x}')]
        rows = parse_retload(f'RETLOAD:1,0,00000000,{(1 << size) - 1:x},{word:08x}\n')
        edges = [dict(address=0, mask=(1 << size) - 1, rdata=word, write=0)]
        assert compare_subword_loads(retired, rows, edges)['first_mismatch'] is None
        mutated = [dict(edges[0], rdata=word ^ 0x80)]
        assert compare_subword_loads(retired, rows, mutated)['first_mismatch']['kind'] == (
            'load_result')
        shifted = [dict(rows[0], mask=8)]
        assert compare_subword_loads(retired, shifted, edges)['first_mismatch']['kind'] == (
            'load_address_or_mask')
        assert compare_subword_loads(retired, [], edges)['first_mismatch']['kind'] == (
            'load_response_count')
    retired = [dict(order=984, insn='001d0f83', trap=0, rd=31,
                    value='ffffffe1')]
    row = parse_retload('RETLOAD:984,0,00008001,1,ffffffe1\n')
    edge = [dict(address=0x8001, mask=2, rdata=0xa448e18a, write=0)]
    assert compare_subword_loads(retired, row, edge)['first_mismatch'] is None
    assert compare_subword_loads(retired, row,
                                 [dict(edge[0], address=0x8000)])[
                                     'first_mismatch']['kind'] == 'load_address_or_mask'


def test_saved_lb_run_replays_all_loads_and_final_state_without_hdl():
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    parsed = ROOT / 'docs/p1c-act-I-lb-00-subword-2026-12-13.json.gz'
    stdout = ROOT / 'docs/p1c-act-I-lb-00-subword-2026-12-13.json.stdout.gz'
    assert hashlib.sha256(parsed.read_bytes()).hexdigest() == (
        'd4d61986836a19f0e960079567041ac14a317531120bff0fe3ef4e602247f222')
    assert hashlib.sha256(stdout.read_bytes()).hexdigest() == (
        '589a25d0c25eaf1fa955a844e93da8374da6fa3d6b4facf3b386f7bccd56e031')
    saved = json.loads(gzip.decompress(parsed.read_bytes()))
    raw = gzip.decompress(stdout.read_bytes()).decode()
    _, cases, *_ = breadth.preflight(bench, subword_loads=True)
    item = cases['I-lb-00']
    assert saved['status'] == 'captured_nonpass'  # historical oracle interpretation
    check = compare_subword_loads(saved['retired'], parse_retload(raw),
                                  saved['response_edges']['data'])
    assert check['first_mismatch'] is None
    assert check['loads'] == check['read_edges'] == check['rvfi_load_rows'] == 334
    assert check['counts'] == {'lb': 127, 'lbu': 53, 'lh': 0, 'lhu': 0, 'lw': 154}
    assert breadth.compare_retired_writes(
        saved['response_edges']['data'], saved['retired_mem_writes']) == {
            'bus_write_count': 83, 'retired_write_count': 83, 'first_mismatch': None}
    reference = breadth.compare_reference_image(
        item['image'], saved['response_edges'], item['signature_start'],
        item['reference_words'])
    assert all(reference[key] is None for key in
               ('first_invalid', 'first_response_mismatch', 'first_signature_mismatch'))
    final = breadth.replay_data_writes(
        item['image'], saved['response_edges']['data'], saved['final_written_words'])
    assert final['first_invalid'] is final['first_final_mismatch'] is None
    assert final['printer_count'] == 52
