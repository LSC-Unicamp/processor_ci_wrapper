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


def test_selected_fixed_and_seeded_waits_reject_early_ack():
    def edge(cycle, request, ack, address=0):
        return (f'WB_EDGE:core,1,{request},{request},{ack},0,0x{address:08X},'
                f'0xF,0x00000000,0x00000000,{cycle}')

    assert qualify._next_seed(2) == 540738
    assert qualify._next_seed(23) == 6218454
    for profile, wait in (('fixed1', 1), ('fixed5', 5),
                          ('seed2', 9), ('seed23', 5)):
        raw = '\n'.join((edge(10, 1, 0), edge(10 + 2 * wait, 1, 1),
                         edge(12 + 2 * wait, 0, 0))) + '\n'
        assert qualify.wait_trace(raw, profile)[1] is None
        changed = raw.replace(edge(10 + 2 * wait, 1, 1), edge(10 + 2 * wait - 2, 1, 1))
        assert qualify.wait_trace(changed, profile)[1]['path'] == f'{profile}.delay'
        assert qualify.wait_trace(raw.replace('WB_EDGE:core,1', 'WB_EDGE:core,X', 1),
                                  profile)[1]['path'] == f'{profile}.trace'
        assert qualify.WAIT_FLAGS[profile]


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


def test_saved_fixed_and_seeded_small_programs_replay_independent_final_state():
    observed = {}
    pins = {
        'fixed1': (59, 'b80d16671f9ce19aea0c15a8aefbbf9253e5a1da17c2f78a6bf663ef135aa562',
                   'a4b6d49095e79e985e3fb3efbfef5a6ef22f51b357c3623f1453809461ef6183'),
        'fixed5': (35, '63c20e51af8d6c4cf92dbaaf4940cb8f400fee353ffe866f0e45d0bb838f8773',
                   '10cca9e76d269e39f110fbb2054d591a6f32dfddd1f63f19caa117eee0e3d31e'),
        'seed2': (32, 'e462a700095b16ed0c8544840a9a9abae137994ecf3799a1a50589bdc3493ece',
                  'ade13c57ca592a0f7fcebba4d53718df423bc1ae5c3cab5477ae45b9f4967275'),
        'seed23': (35, 'ebe1245cf168c7d6db935d01c50868dfb8a7c9171b86dd0548217f790583c447',
                   '5f561d1649837cf4c9f1bc03ede1846fbbd9518d1e7165441f87ba62ef16bbfa'),
    }
    for name, (expected_count, report_sha, archive_sha) in pins.items():
        report_bytes = (ROOT / f'docs/p1c-pico-waits-{name}-2026-12-13.json').read_bytes()
        archived = (ROOT / f'docs/p1c-pico-waits-{name}-run2-2026-12-13.stdout.gz').read_bytes()
        assert hashlib.sha256(report_bytes).hexdigest() == report_sha
        assert hashlib.sha256(archived).hexdigest() == archive_sha
        report = json.loads(report_bytes)
        stdout = gzip.decompress(archived).decode()
        assert report['status'] == 'directed' and report['first_mismatch'] is None
        assert report['profile'] == 'signed_srai' and report['wait_profile'] == name
        assert report['accepted_count'] == report['completion_count'] == expected_count
        assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
        assert all(flag in report['calls'][0]['argv'] for flag in qualify.WAIT_FLAGS[name])
        assert qualify.assess(stdout, report['smoke_result'], report['calls'][:2],
                              'signed_srai', name) is None
        observed[name] = stdout
    assert observed['seed2'] != observed['seed23']
    assert json.loads((ROOT / 'docs/p1c-pico-waits-seed2-2026-12-13.json').read_text())[
        'calls'][2]['stdout_sha256'] == hashlib.sha256(observed['seed2'].encode()).hexdigest()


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
