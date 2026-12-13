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
