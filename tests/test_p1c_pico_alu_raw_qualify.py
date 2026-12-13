"""Pure preflight and independent-oracle controls for fresh Pico qualification."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_pico_alu_raw_qualify as qualify  # noqa: E402


CANDIDATE = ROOT / 'tests/fixtures/p1b_picorv32_native_single.sv'
CANDIDATE_SHA256 = '64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f'
RAW = ROOT / 'docs/p1c-pico-alu-raw-2026-12-13.stdout.gz'
RAW_SHA256 = 'e5de9b4efc7a0859c16ec41d5f17ba8879485f7a27daeab9922da56bae190397'
REPORT = ROOT / 'docs/p1c-pico-alu-raw-live-2026-12-13.json'
REPORT_SHA256 = '1a0a48e8c14d16ac29683ee573537886a4fde02d42256bd4cf391fc655472d1d'
SIGNED_REPORT = ROOT / 'docs/p1c-pico-signed-srai-2026-12-13.json'
SIGNED_REPORT_SHA256 = '35c04824476b0987871ea36798f62bcfce4a770a9a1d599afd8956bfc11f06b2'
SIGNED_RAW = ROOT / 'docs/p1c-pico-signed-srai-2026-12-13.stdout.gz'
SIGNED_RAW_SHA256 = 'd53f394df2fb5f361ae761f49a8c23079668ef67476e72657506bf3323cc247e'
FIXED2_REPORT = ROOT / 'docs/p1c-pico-small-fixed2-2026-12-13.json'
FIXED2_REPORT_SHA256 = '656b7ebf740964a9c341df0e37cfe8537015e6a239dd51207326b727fab17c48'
FIXED2_RAW = ROOT / 'docs/p1c-pico-small-fixed2-2026-12-13.stdout.gz'
FIXED2_RAW_SHA256 = 'db31a98ac646f44dd6253634397866878176dd286c85f9a35e086d68097f80ef'


def test_candidate_pins_and_fresh_oracle_reject_changed_terminal_register():
    pins, observed = qualify.preflight(CANDIDATE, CANDIDATE_SHA256)
    assert pins == qualify.SOURCE_PINS
    assert observed.count('P1C_GPR:') == 1
    assert hashlib.sha256(RAW.read_bytes()).hexdigest() == RAW_SHA256
    stdout = gzip.decompress(RAW.read_bytes()).decode()
    outcome = {'status': 'pass', 'smoke_only': True}
    calls = [{'returncode': 0}, {'returncode': 0}]
    assert qualify.assess(stdout, outcome, calls) is None
    changed = stdout.replace('P1C_GPR:00000012', 'P1C_GPR:00000013', 1)
    assert qualify.assess(changed, outcome, calls) == {
        'path': 'terminal.gprs', 'index': 0, 'expected': 18, 'observed': 19}


def test_new_candidate_receipt_replays_under_final_exact_count_oracle():
    assert hashlib.sha256(REPORT.read_bytes()).hexdigest() == REPORT_SHA256
    report = json.loads(REPORT.read_text())
    assert report['status'] == 'directed' and report['first_mismatch'] is None
    assert report['candidate_sha256'] == CANDIDATE_SHA256
    assert report['accepted_count'] == report['completion_count'] == qualify.EXPECTED_ACCEPTED
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(
        gzip.decompress(RAW.read_bytes())).hexdigest()
    assert qualify.assess(gzip.decompress(RAW.read_bytes()).decode(),
                          report['smoke_result'], report['calls']) is None


def test_signed_srai_profile_changes_only_operands_and_distinguishes_shifts():
    pins, _ = qualify.preflight(CANDIDATE, CANDIDATE_SHA256, 'signed_srai')
    assert pins['tests/fixtures/p1c_pico_alu_raw_signed.hex'] == (
        '22309d2963dc345cf7bb22fef50336bf93947c7d1290db7bce767d5faad314ce')
    old = (ROOT / 'tests/fixtures/p1c_pico_alu_raw.hex').read_text().splitlines()
    new = qualify.SIGNED_IMAGE.read_text().splitlines()
    assert [index for index, pair in enumerate(zip(old, new)) if pair[0] != pair[1]] == [1, 2]
    assert qualify.SIGNED_GPRS[3] == 0x7FFFFFEA  # SRLI clears the sign
    assert qualify.SIGNED_GPRS[4] == 0xFFFFFFEA  # SRAI retains it
    stdout = gzip.decompress(RAW.read_bytes()).decode()
    mismatch = qualify.assess(stdout, {'status': 'pass', 'smoke_only': True},
                              [{'returncode': 0}, {'returncode': 0}], 'signed_srai')
    assert mismatch['path'] == 'data_events' and mismatch['index'] == 5


def test_signed_srai_real_receipt_replays_distinct_logical_arithmetic_results():
    assert hashlib.sha256(SIGNED_REPORT.read_bytes()).hexdigest() == SIGNED_REPORT_SHA256
    assert hashlib.sha256(SIGNED_RAW.read_bytes()).hexdigest() == SIGNED_RAW_SHA256
    report = json.loads(SIGNED_REPORT.read_text())
    stdout = gzip.decompress(SIGNED_RAW.read_bytes()).decode()
    assert report['status'] == 'directed' and report['first_mismatch'] is None
    assert report['profile'] == 'signed_srai'
    assert report['accepted_count'] == report['completion_count'] == 70
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
    assert qualify.assess(stdout, report['smoke_result'], report['calls'], 'signed_srai') is None
    assert 'P1C_GPR:00000012,fffffff5,ffffffd4,7fffffea,ffffffea,' in stdout


def test_fixed2_wait_parser_requires_two_full_edges_and_stable_completion():
    def edge(cycle, request, ack, address=0):
        return (f'WB_EDGE:core,1,{request},{request},{ack},0,0x{address:08X},'
                f'0xF,0x00000000,0x00000000,{cycle}')

    raw = '\n'.join((edge(10, 1, 0), edge(12, 1, 0), edge(14, 1, 1),
                     edge(16, 0, 0), edge(18, 1, 0, 0x54))) + '\n'
    prefix, mismatch = qualify.fixed2_trace(raw)
    assert mismatch is None
    assert 'WB_EDGE:core' in prefix and ',18\n' not in prefix
    assert qualify.fixed2_trace(raw.replace(edge(14, 1, 1), edge(12, 1, 1)))[1][
        'path'] == 'fixed2.delay'
    assert qualify.fixed2_trace(raw.replace(edge(12, 1, 0), edge(12, 0, 0)))[1][
        'path'] == 'fixed2.request'


def test_fresh_fixed2_small_program_replays_exact_count_and_final_state():
    assert hashlib.sha256(FIXED2_REPORT.read_bytes()).hexdigest() == FIXED2_REPORT_SHA256
    assert hashlib.sha256(FIXED2_RAW.read_bytes()).hexdigest() == FIXED2_RAW_SHA256
    report = json.loads(FIXED2_REPORT.read_text())
    stdout = gzip.decompress(FIXED2_RAW.read_bytes()).decode()
    assert report['status'] == 'directed' and report['first_mismatch'] is None
    assert report['profile'] == 'signed_srai' and report['wait_profile'] == 'fixed2'
    assert report['accepted_count'] == report['completion_count'] == qualify.EXPECTED_FIXED2_ACCEPTED
    assert qualify.FIXED2_FLAG in report['calls'][0]['argv']
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
    assert qualify.assess(stdout, report['smoke_result'], report['calls'],
                          'signed_srai', 'fixed2') is None
    changed = stdout.replace('WB_EDGE:core,1,1,1,0,0,',
                             'WB_EDGE:core,1,1,1,1,0,', 1)
    assert qualify.assess(changed, report['smoke_result'], report['calls'],
                          'signed_srai', 'fixed2')['path'] == 'fixed2.delay'


def test_candidate_hash_and_selected_structure_fail_before_build(tmp_path):
    with pytest.raises(ValueError, match='SHA-256 differs'):
        qualify.preflight(CANDIDATE, '0' * 64)
    copied = tmp_path / 'candidate.sv'
    copied.write_bytes(CANDIDATE.read_bytes().replace(b'picorv32_wb u_core (',
                                                    b'picorv32_wb other ('))
    with pytest.raises(ValueError, match='unsupported selected'):
        qualify.preflight(copied, hashlib.sha256(copied.read_bytes()).hexdigest())
    rejected = qualify.qualify(copied, hashlib.sha256(copied.read_bytes()).hexdigest(),
                               tmp_path / 'no_build')
    assert rejected['status'] == 'unsupported' and not (tmp_path / 'no_build').exists()
    link = tmp_path / 'link.sv'
    link.symlink_to(CANDIDATE)
    with pytest.raises(ValueError, match='regular file'):
        qualify.preflight(link, CANDIDATE_SHA256)
