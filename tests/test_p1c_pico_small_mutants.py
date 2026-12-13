"""Replay two completed small Wrapper defects that fooled signature smoke."""

import gzip
import hashlib
import json
import re
from pathlib import Path

from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted
from scripts import p1c_pico_subword_small_qualify as subword


ROOT = Path(__file__).resolve().parents[1]
CASES = {
    'mask': {
        'candidate': '371488eef3b8ca4dde737d7a4a6b0ae9abc3330063a4b2158caf643bf97250bf',
        'directed_report': '02c60a798df21c53db11c74c1d31c0028cd7d59df8e63a16b6d253068020972a',
        'directed_raw': 'ee220704983a2bc3b4a9ef8bdb28f81693da248af96e2f6ecf40366ef695431e',
        'smoke_report': 'b697b4cfab02fbcfb033a58ea0e1f318d139bfdc45d125765cf75df295680d60',
        'smoke_raw': '0cefc75187a8468e5ce154b57f063dd9a9ec55ddd6e6a5eed1f81ffe037b99ff',
        'invalid': 'c9b1da43fcbfe3d4c304c2aab79a11d4d729fd063ce8b8e7a6d4d5731dd87800',
        'first_index': 1,
        'wrong_word': 0x87658765,
    },
    'read': {
        'candidate': '58db335b499b63629632b55abd94fcd0343b938fcdf4427e222a1ab270d59216',
        'directed_report': '954e5148c425cbc344040e9da1b82493cd0b83322dd6472a338cc8780de4b98e',
        'directed_raw': 'c8ab9ad4bd56521641edebf079a01a05a46a4d9567ce4dd5658a2836ac3cbb1c',
        'smoke_report': '452c8bfd1450853783a39425c687b29f12a03d964cec4957bf5d749c1e830ceb',
        'smoke_raw': '0cefc75187a8468e5ce154b57f063dd9a9ec55ddd6e6a5eed1f81ffe037b99ff',
        'invalid': 'a33901bebea4c48d4aa3ca4821128edbcceab113b48e83b274d733abce41dcb2',
        'first_index': 10,
        'wrong_word': 0x8765FF45,
    },
}


def _pinned(path: Path, expected_sha256: str) -> bytes:
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected_sha256
    return data


def test_distinct_small_defects_pass_legacy_smoke_but_fail_completed_final_state():
    for name, pin in CASES.items():
        candidate = ROOT / f'tests/fixtures/p1c_pico_mutant_{name}.sv'
        _pinned(candidate, pin['candidate'])
        smoke_report = json.loads(_pinned(
            ROOT / f'docs/p1c-pico-mutant-{name}-legacy-smoke-2026-12-13.json',
            pin['smoke_report']))
        smoke = gzip.decompress(_pinned(
            ROOT / f'docs/p1c-pico-mutant-{name}-legacy-smoke-2026-12-13.stdout.gz',
            pin['smoke_raw'])).decode()
        assert smoke_report['candidate_sha256'] == pin['candidate']
        assert smoke_report['memory_sha256'] == hashlib.sha256(
            (ROOT / 'internal/memory.hex').read_bytes()).hexdigest()
        assert smoke_report['compiled_memory_file_occurrences'] == 1
        assert [call['returncode'] for call in smoke_report['calls']] == [0, 0]
        assert smoke_report['calls'][1]['stdout_sha256'] == hashlib.sha256(smoke.encode()).hexdigest()
        assert smoke_report['outcome'] == {
            'status': 'pass', 'stage': 'runtime', 'smoke_only': True,
            'signature_found': True}
        assert hdl_process._parse_signature(smoke)
        assert hdl_process._validate_transactions(smoke)['complete']
        assert monitor(smoke).status == reconcile_accepted(smoke).status == 'pass'
        assert reconcile_accepted(smoke).accepted_count == 11
        assert reconcile_accepted(smoke).completion_count == 11

        report = json.loads(_pinned(
            ROOT / f'docs/p1c-pico-mutant-{name}-directed-2026-12-13.json',
            pin['directed_report']))
        raw = gzip.decompress(_pinned(
            ROOT / f'docs/p1c-pico-mutant-{name}-directed-2026-12-13.stdout.gz',
            pin['directed_raw'])).decode()
        assert report['candidate_sha256'] == pin['candidate']
        assert report['status'] == 'failed'
        assert report['first_mismatch']['path'] == 'data_events'
        assert report['first_mismatch']['index'] == pin['first_index']
        assert report['accepted_count'] == report['completion_count'] == 71
        assert [call['returncode'] for call in report['calls']] == [0, 0]
        assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(raw.encode()).hexdigest()
        assert json.loads(json.dumps(subword.assess(
            raw, report['smoke_result'], report['calls']))) == report['first_mismatch']
        assert monitor(raw).status == reconcile_accepted(raw).status == 'pass'
        assert hdl_process._parse_signature(raw)
        assert re.search(r'^P1C_SUBWORD_GPR:([0-9a-f,]+)$', raw, re.M)
        snapshot = re.search(r'^P1C_SUBWORD_GPR:([0-9a-f,]+)$', raw, re.M).group(1)
        assert int(snapshot.split(',')[10], 16) == pin['wrong_word']
        assert pin['wrong_word'] != subword.GPRS[10]
        last_read = [event for event in monitor(raw).completions
                     if not event.we and event.addr == 0x104][-1]
        assert last_read.rdata == pin['wrong_word']
        assert any(event.we and event.addr == 0x3C and event.wdata == 5
                   for event in monitor(raw).completions)

        invalid = json.loads(_pinned(
            ROOT / f'docs/p1c-pico-mutant-{name}-invalid-switch-2026-12-13.json',
            pin['invalid']))
        assert invalid['classification'] == 'invalid_image_switch'
        assert invalid['same_as_directed_stdout'] is True
        assert invalid['counted_as_legacy_smoke'] is False
