"""Source and final-state controls for the small Wrapper T06 case."""

import gzip
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import p1c_pico_control_small as case
from core.wishbone_response_monitor import monitor, reconcile_accepted

CANDIDATE = ROOT / 'tests/fixtures/p1b_picorv32_native_single.sv'
CANDIDATE_SHA = '64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f'


def test_selected_program_and_source_bound_candidate():
    pins, instrumented = case.preflight(CANDIDATE, CANDIDATE_SHA)
    assert pins[str(case.IMAGE)] == case.IMAGE_SHA256
    assert pins[str(case.SOURCE)] == case.SOURCE_SHA256
    assert instrumented.count('P1C_CONTROL_GPR:') == 1
    words = [int(line, 16) for line in case.IMAGE.read_text().splitlines()]
    assert len(words) == 65 and words[64] == 0
    assert words[7:9] == [0x06300213, 0x0040A023]  # wrong-path store
    assert words[9] == 0x01C002EF  # JAL to subroutine
    assert words[17] == 0x00028067  # JALR to saved return address


def test_wrong_branch_fetch_or_terminal_register_fails_directed_oracle():
    def event(we, address, value):
        return SimpleNamespace(we=we, addr=address, wdata=value if we else 0,
                               rdata=0 if we else value, sel=0xF)

    words = [int(row, 16) for row in case.IMAGE.read_text().splitlines()]
    fetch = [event(False, address, words[address // 4]) for address in case.FETCH_PATH]
    data = [event(*item) for item in case.DATA_PATH]
    response = SimpleNamespace(status='pass', reason='', completions=fetch + data)
    accepted = SimpleNamespace(status='pass', reason='', accepted_count=len(fetch + data),
                               completion_count=len(fetch + data))
    good = 'P1C_CONTROL_GPR:' + ','.join(f'{value:08x}' for value in case.GPRS)
    calls = [{'returncode': 0}, {'returncode': 0}]
    with mock.patch.object(case, 'monitor', return_value=response), \
            mock.patch.object(case, 'reconcile_accepted', return_value=accepted):
        assert case.assess(good, {'status': 'pass', 'smoke_only': True}, calls) is None
        response.completions[11] = event(False, 0x1C, words[0x1C // 4])
        assert case.assess(good, {'status': 'pass', 'smoke_only': True}, calls)['path'] == 'fetch.path'
        response.completions[11] = fetch[11]
        wrong_gpr = good.replace('00000007', '00000008', 1)
        assert case.assess(wrong_gpr, {'status': 'pass', 'smoke_only': True}, calls)['path'] == 'terminal.gprs'


def test_candidate_change_fails_before_build(tmp_path):
    changed = tmp_path / 'candidate.sv'
    changed.write_bytes(CANDIDATE.read_bytes().replace(b'picorv32_wb u_core (',
                                                    b'picorv32_wb wrong ('))
    digest = hashlib.sha256(changed.read_bytes()).hexdigest()
    try:
        case.preflight(changed, digest)
    except ValueError as error:
        assert 'unsupported selected' in str(error)
    else:
        assert False, 'changed candidate structure was accepted'


def test_first_run_preserves_partial_control_evidence_without_promoting_t06():
    raw_file = ROOT / 'docs/p1c-pico-control-small-first-attempt-2026-12-13.stdout.gz'
    report_file = ROOT / 'docs/p1c-pico-control-small-first-attempt-2026-12-13.json'
    assert hashlib.sha256(raw_file.read_bytes()).hexdigest() == (
        'f6f6211613d76048d97dae2ea27104523c2f5078d8259da164c0734ce01e146d')
    assert hashlib.sha256(report_file.read_bytes()).hexdigest() == (
        'ff7fc187d9968f51f32098fad6a2de4e4ee7e06a2e681ee726ba8451b400019d')
    stdout = gzip.decompress(raw_file.read_bytes()).decode()
    report = json.loads(report_file.read_text())
    assert report['status'] == 'failed' and report['first_mismatch']['path'] == 'fetch.path'
    assert report['first_mismatch']['index'] == 5
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
    response, accepted = monitor(stdout), reconcile_accepted(stdout)
    assert response.status == accepted.status == 'pass'
    assert accepted.accepted_count == accepted.completion_count == 28
    assert [(event.we, event.addr, event.wdata if event.we else event.rdata)
            for event in response.completions if event.we or event.addr == 0x100] == list(case.DATA_PATH)
    assert 'P1C_CONTROL_GPR:00000100,00000003,00000003,00000028,' \
           '00000007,00000007,0000000b,00000005' in stdout


def test_corrected_fresh_result_replays_exact_path_data_and_final_state():
    raw_file = ROOT / 'docs/p1c-pico-control-small-corrected-2026-12-13.stdout.gz'
    report_file = ROOT / 'docs/p1c-pico-control-small-corrected-2026-12-13.json'
    assert hashlib.sha256(raw_file.read_bytes()).hexdigest() == (
        '98b7b5f793c12e76e1c2bc9af67c2cbe7abb77aeddd2e1732a5887b0c30c3c07')
    assert hashlib.sha256(report_file.read_bytes()).hexdigest() == (
        'a9b482278b9b4e6c5989b45cec65041d94511e424edf42982ace9c89c4f0df45')
    stdout = gzip.decompress(raw_file.read_bytes()).decode()
    report = json.loads(report_file.read_text())
    assert report['status'] == 'directed' and report['first_mismatch'] is None
    assert report['candidate_sha256'] == CANDIDATE_SHA
    assert report['accepted_count'] == report['completion_count'] == 31
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
    assert case.assess(stdout, report['smoke_result'], report['calls']) is None
    changed = stdout.replace('P1C_CONTROL_GPR:00000100,00000003',
                             'P1C_CONTROL_GPR:00000100,00000004', 1)
    assert case.assess(changed, report['smoke_result'], report['calls'])['path'] == 'terminal.gprs'
