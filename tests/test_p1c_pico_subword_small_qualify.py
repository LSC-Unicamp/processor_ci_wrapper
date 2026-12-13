"""Pure replay of the one pinned PicoRV32 subword workload result."""

import gzip
import hashlib
import json
from pathlib import Path

from scripts import p1c_pico_subword_small_qualify as qualify


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/p1c-pico-subword-small-2026-12-13.json'
RAW = ROOT / 'docs/p1c-pico-subword-small-2026-12-13.stdout.gz'
REPORT_SHA = '3f614a53440e4170c7e7874a546d4fd20cb137abd728b85c3f1da2f49e3ae388'
RAW_SHA = 'f21b4460bc3a746fd15cac207d4c4cdb68d2103830776dddfab6e4af6ab8e1ae'


def test_pinned_subword_replay_and_wrong_signed_load():
    assert hashlib.sha256(REPORT.read_bytes()).hexdigest() == REPORT_SHA
    assert hashlib.sha256(RAW.read_bytes()).hexdigest() == RAW_SHA
    report = json.loads(REPORT.read_text())
    stdout = gzip.decompress(RAW.read_bytes()).decode()
    assert report['status'] == 'directed' and report['first_mismatch'] is None
    assert report['accepted_count'] == report['completion_count'] == 71
    assert report['calls'][1]['stdout_sha256'] == hashlib.sha256(stdout.encode()).hexdigest()
    assert report['candidate_sha256'] == hashlib.sha256(
        (ROOT / 'tests/fixtures/p1b_picorv32_native_single.sv').read_bytes()).hexdigest()
    assert qualify.assess(stdout, report['smoke_result'], report['calls']) is None
    assert 'P1C_SUBWORD_GPR:' in stdout
    broken = stdout.replace('P1C_SUBWORD_GPR:00000100,11223344,ffffffff,00008765,ffffffff,',
                            'P1C_SUBWORD_GPR:00000100,11223344,ffffffff,00008765,000000ff,', 1)
    assert broken != stdout
    assert qualify.assess(broken, report['smoke_result'], report['calls'])['path'] == 'terminal.gprs'
