"""Replay the pinned corrected ACT map receipts without another HDL run."""
from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scripts.qualification.support.act_memory_map import classify_data_address  # noqa: E402
from cv32e40s_response_edges import parse_edges  # noqa: E402


PINS = {
    'C': ('2fdd2e3483b624a44a17f65be330ccbe75413b8130ee3c732d7cd09677382529',
          'c82c002bb435b2830ca2d22d89842134818323525f9c5d431981aa9c621178d3', 54),
    'case1': ('f0c5e569c6ed82ca9937663ad447b208c5ee968198b0d8f19af5b5fbd8ea51cf',
              'b71e44c129f09f30077de327bc52fb64da77cf235f7647b317dd5a92d8f98548', 327),
    'case2': ('3d569e2133761e37b11e58bfd98408bdbdf36ff673d24304b920cacbe0efbac6',
              '61d460051b88d05c5f087e3b155762d0a11ce0d6eae2f4b3f2e0b6b3b135a911', 54),
}


@pytest.mark.parametrize('name', PINS)
def test_mapped_receipt_matches_legacy_edges_and_explicit_printer(name: str) -> None:
    report_path = ROOT / f'docs/p1c-cv32-mapped-{name}-2026-12-13.json.gz'
    stdout_path = ROOT / f'docs/p1c-cv32-mapped-{name}-2026-12-13.stdout.gz'
    report_sha, stdout_sha, count = PINS[name]
    assert hashlib.sha256(report_path.read_bytes()).hexdigest() == report_sha
    assert hashlib.sha256(stdout_path.read_bytes()).hexdigest() == stdout_sha
    report = json.loads(gzip.decompress(report_path.read_bytes()))
    legacy = json.loads(gzip.decompress(
        (ROOT / f'docs/p1c-cv32-edge-{name}-2026-12-13.json.gz').read_bytes()))
    parsed = parse_edges(gzip.decompress(stdout_path.read_bytes()).decode())
    assert report['status'] == 'measured'
    assert report['top_sha256'] == 'e004cda8cb4377b4e19b05adf514286aca5c40d3314b4bcf002e2ff7f12cf112'
    assert report['rvfi'] == legacy['rvfi']
    assert report['bus'] == legacy['bus']
    assert parsed['rows'] == legacy['edge_monitor']['rows']
    assert parsed['first_unmatched'] is None and parsed['terminal_cutoff_accounted']
    assert parsed['printer_count'] == count == len(parsed['printer_bytes'])
    assert all(classify_data_address(int(row['address'], 16), bool(row['write'])) != 'invalid'
               for row in parsed['rows'] if row['kind'] == 'accept' and row['port'] == 'D')


def test_missing_printer_event_fails_closed() -> None:
    raw = gzip.decompress((ROOT / 'docs/p1c-cv32-mapped-C-2026-12-13.stdout.gz').read_bytes()).decode()
    line = next(row for row in raw.splitlines() if row.startswith('PRINTER_BYTE:'))
    with pytest.raises(RuntimeError, match='printer byte index gap'):
        parse_edges(raw.replace(line + '\n', '', 1))
