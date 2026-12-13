"""Finite source and oracle controls for the small wrapper-only fetch case."""

import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_pico_fetch_candidate as case

CANDIDATE = ROOT / 'tests/fixtures/p1b_picorv32_native_single.sv'
CANDIDATE_SHA = '64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f'
NONZERO_REPORT = ROOT / 'docs/p1c-pico-fetch-nonzero-2026-12-13.json'
NONZERO_REPORT_SHA = '964ef0a842ea63d03aabbdb54aa8c3b70d37ec9ff37a427638e5820d32aa9e97'
NONZERO_RAW = ROOT / 'docs/p1c-pico-fetch-nonzero-2026-12-13.stdout.gz'
NONZERO_RAW_SHA = 'afc5a1d549d6d762ae7a448b4f7032b928a8fb90706ae4c2329db20eb87c4bd8'
RESET_REPORT = ROOT / 'docs/p1c-small-matrix-reset-case-2026-12-13.json'
RESET_REPORT_SHA = '656d1bf9695b68c6c60567b1206dba71e5998839b31995095a34c4d80807319e'
RESET_RAW = ROOT / 'docs/p1c-pico-fetch-reset-guard-first-attempt-2026-12-13.stdout.gz'
RESET_RAW_SHA = '43369e8c9d96a2b0f225dadcacaf5e0f26d1a8f7d161631ce5cbe42b2ace1b33'


def test_selected_candidate_and_explicit_image():
    pins, instrumented = case.preflight(CANDIDATE, CANDIDATE_SHA)
    assert pins[str(case.CORE)] == case.PINS[case.CORE]
    assert instrumented.count('P1C_FETCH_GPR:') == 1
    assert case.image_text().splitlines()[64:66] == ['00000005', '00000000']
    assert case.PROGRAM[0] == 0x10000093


def test_nonzero_reset_base_moves_program_and_rejects_zero_base_fetch():
    pins, instrumented = case.preflight(CANDIDATE, CANDIDATE_SHA, 'nonzero_0x80')
    assert pins[str(case.CORE)] == case.PINS[case.CORE]
    assert "#(.PROGADDR_RESET(32'h00000080)) u_core" in instrumented
    assert case.image_text(0x80).splitlines()[32:38] == [
        f'{word:08x}' for word in case.PROGRAM]
    assert case.image_text(0x80).splitlines()[64] == '00000005'
    assert case.core_plan(0x80)[0][1] == 0x80


def test_nonzero_base_real_run_replays_exact_relocated_fetch_and_state():
    assert hashlib.sha256(NONZERO_REPORT.read_bytes()).hexdigest() == NONZERO_REPORT_SHA
    assert hashlib.sha256(NONZERO_RAW.read_bytes()).hexdigest() == NONZERO_RAW_SHA
    report = json.loads(NONZERO_REPORT.read_text())
    stdout = gzip.decompress(NONZERO_RAW.read_bytes()).decode()
    assert report['profile'] == 'nonzero_0x80'
    assert report['status'] == 'directed' and report['first_mismatch'] is None
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
    assert case.assess(stdout, report['smoke_result'], report['calls'], 'nonzero_0x80') is None
    assert case.assess(stdout, report['smoke_result'], report['calls'], 'zero')['path'] == 'post_terminal'


def test_reset_reassertion_replays_two_completed_epochs_and_rejects_missing_hold():
    _, guarded = case.preflight(CANDIDATE, CANDIDATE_SHA, reset_guard=True)
    assert 'P1C_RESET_EDGE:' in guarded and '$fatal(1, "P1C reset-time write")' in guarded
    assert hashlib.sha256(RESET_REPORT.read_bytes()).hexdigest() == RESET_REPORT_SHA
    assert hashlib.sha256(RESET_RAW.read_bytes()).hexdigest() == RESET_RAW_SHA
    report = json.loads(RESET_REPORT.read_text())
    stdout = gzip.decompress(RESET_RAW.read_bytes()).decode()
    assert report['status'] == 'directed' and report['first_mismatch'] is None
    assert report['reset_reassert'] is True
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
    assert case.assess_reset_reassert(stdout, report['smoke_result'], report['calls']) is None
    changed = '\n'.join(line for line in stdout.splitlines()
                        if not line.startswith('WB_EDGE:core,0,0,0,0,0,0x00000000,')) + '\n'
    assert case.assess_reset_reassert(changed, report['smoke_result'],
                                     report['calls'])['path'] == 'reset.held_edges'


def test_candidate_bytes_and_structure_fail_closed(tmp_path):
    try:
        case.preflight(CANDIDATE, '0' * 64)
    except ValueError as error:
        assert 'SHA-256 differs' in str(error)
    else:
        assert False, 'changed candidate hash accepted'
    changed = tmp_path / 'changed.sv'
    changed.write_text(CANDIDATE.read_text().replace('picorv32_wb u_core (',
                                                    'picorv32_wb wrong ('))
    try:
        case.preflight(changed, case.sha(changed))
    except ValueError as error:
        assert 'unsupported selected' in str(error)
    else:
        assert False, 'changed bridge structure accepted'


def _assess(rows, snapshot='00000100,00000005,00000005'):
    events = [SimpleNamespace(we=we, addr=addr, wdata=value if we else 0,
                              rdata=0 if we else value, sel=0xF if we else 0)
              for we, addr, value in rows]
    response = SimpleNamespace(status='pass', reason='', completions=events)
    accepted = SimpleNamespace(status='pass', reason='')
    with mock.patch.object(case, 'monitor', return_value=response), \
            mock.patch.object(case, 'reconcile_accepted', return_value=accepted):
        return case.assess('P1C_FETCH_GPR:' + snapshot,
                           {'status': 'pass', 'smoke_only': True},
                           [{'returncode': 0}, {'returncode': 0}])


def test_independent_fetch_and_final_state_oracle():
    # Pico may fetch the next instruction before the preceding DATA completes.
    interleaved = [case.CORE_PLAN[0], case.CORE_PLAN[1], case.CORE_PLAN[2],
                   case.DATA_PLAN[0], case.CORE_PLAN[3], case.DATA_PLAN[1],
                   case.CORE_PLAN[4], case.DATA_PLAN[2], case.CORE_PLAN[5],
                   case.DATA_PLAN[3]]
    assert _assess(interleaved) is None
    wrong_fetch = list(interleaved)
    wrong_fetch[1] = (False, 4, 0x00000013)
    assert _assess(wrong_fetch)['path'] == 'core_fetch'
    assert _assess(interleaved[:-1])['path'] == 'data_events'
    assert _assess(interleaved, '00000100,00000005,00000006')['path'] == 'terminal.gprs'
    wrong_data = list(interleaved)
    wrong_data[5] = (True, 0x104, 6)
    assert _assess(wrong_data)['path'] == 'data_events'
    assert _assess(interleaved + [(True, 0x108, 5)])['path'] == 'post_terminal'


def test_pinned_failed_first_attempt_replays_after_interleaving_correction():
    receipt_path = ROOT / 'docs/p1c-pico-fetch-small-first-attempt-2026-12-13.json'
    raw_path = ROOT / 'docs/p1c-pico-fetch-small-first-attempt-2026-12-13.stdout.gz'
    assert case.sha(receipt_path) == 'd3570d97a01e35c8e4cb02023d9ed10127a08c9c76c3b57152c2de34e0bfcdd5'
    assert case.sha(raw_path) == '160f2f9854628a44226bb04b181752390586fb0a18271addfab37b97bf2259a5'
    receipt = json.loads(receipt_path.read_text())
    raw = gzip.decompress(raw_path.read_bytes())
    assert hashlib.sha256(raw).hexdigest() == receipt['calls'][1]['stdout_sha256']
    assert receipt['status'] == 'failed'
    assert receipt['first_mismatch']['path'] == 'accepted_plan'
    assert receipt['first_mismatch']['index'] == 2
    assert case.assess(raw.decode(), receipt['smoke_result'], receipt['calls']) is None
    # A changed instruction response must fail while the other accepted edges
    # and the terminal store remain intact.
    mutated = raw.decode().replace('0x0020A223,36', '0x00000013,36')
    assert mutated != raw.decode()
    assert case.assess(mutated, receipt['smoke_result'], receipt['calls'])['path'] in (
        'wb.accepted', 'core_fetch')
