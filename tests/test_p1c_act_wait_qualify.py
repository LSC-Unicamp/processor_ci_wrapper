"""Saved T07/T08 public qualification and fail-closed evidence controls."""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_act_wait_qualify as wait_qualify  # noqa: E402


def test_six_pinned_wait_receipts_are_directed_against_one_sail_body():
    result = wait_qualify.qualify()
    assert result['status'] == 'directed', result['first_mismatch']
    assert result['qualification_mode'] == 'saved'
    assert result['receipts_checked'] == 6
    assert [(row['gate'], row['profile']) for row in result['runs']] == [
        ('T07', 'fixed1'), ('T07', 'fixed2'), ('T07', 'fixed5'),
        ('T08', 'seeded'), ('T08', 'seeded'), ('T08', 'seeded_alt')]
    assert result['body_instructions'] == 1087 and result['body_stores'] == 97
    assert all(row['data_responses'] == 530 for row in result['runs'])
    assert wait_qualify.qualify(selected='seeded-alternate')['runs'][0]['gate'] == 'T08'


def test_unknown_run_is_unsupported_and_saved_bytes_fail_closed(monkeypatch):
    assert wait_qualify.qualify(selected='random-unknown')['status'] == 'unsupported'
    original = Path.read_bytes

    def changed(path):
        if path.name.endswith('seeded-alternate-2026-12-13.json.stdout.gz'):
            return original(path) + b'altered'
        return original(path)

    monkeypatch.setattr(Path, 'read_bytes', changed)
    result = wait_qualify.qualify()
    assert result['status'] == 'failed'
    assert result['first_mismatch']['path'] == 'seeded-alternate'


def test_manifest_byte_drift_fails_before_any_receipt(monkeypatch):
    original = Path.read_bytes

    def changed(path):
        if path.name == 'p1c_act_wait_receipts.json':
            return original(path) + b' '
        return original(path)

    monkeypatch.setattr(Path, 'read_bytes', changed)
    result = wait_qualify.qualify()
    assert result['status'] == 'failed'
    assert result['first_mismatch']['path'] == 'manifest'
