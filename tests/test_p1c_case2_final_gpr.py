"""Pinned decision and adversarial controls for the second P1-C final state."""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from scripts.qualification.oracles.case2_final_gpr import qualify_case2_terminal_gpr  # noqa: E402


def _load(name: str, digest: str) -> dict:
    path = ROOT / name
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest
    return json.loads(gzip.decompress(data)) if path.suffix == '.gz' else json.loads(data)


def _receipts() -> tuple[dict, dict, dict]:
    c = _load('docs/p1c-cv32-mapped-C-2026-12-13.json.gz',
              '2fdd2e3483b624a44a17f65be330ccbe75413b8130ee3c732d7cd09677382529')
    case = _load('docs/p1c-cv32-mapped-case2-2026-12-13.json.gz',
                 '3d569e2133761e37b11e58bfd98408bdbdf36ff673d24304b920cacbe0efbac6')
    smoke = _load('docs/p1c-cv32-write-byte-signature-smoke-2026-12-13.json',
                  '559f3445b2797f6666071fa44cbfc65726e75afdabd6346dee0c342d16b5ee0d')
    return c, case, smoke


def test_pinned_completed_wrong_terminal_registers() -> None:
    c, case, smoke = _receipts()
    result = qualify_case2_terminal_gpr(c, case, smoke)
    assert result['qualified_final_gpr_difference']
    assert result['terminal_tohost'] == '00000001'
    assert result['differences'] == {
        'x14': {'rvfi_order': 2530, 'reference_low32': '1123e1ad', 'case2_low32': '0023e1ad'},
        'x15': {'rvfi_order': 2531, 'reference_low32': 'db25ed37', 'case2_low32': '0025ed37'},
    }


@pytest.mark.parametrize('mutation', (
    'unchanged_x14', 'missing_x15', 'corrupt_x14_snapshot', 'corrupt_x15_rvfi',
    'wrong_tohost', 'unpaired_data', 'uncompleted_cutoff', 'wrong_mutant_smoke',
))
def test_fail_closed_terminal_mutations(mutation: str) -> None:
    c, case, smoke = copy.deepcopy(_receipts())
    if mutation == 'unchanged_x14':
        case['rvfi']['terminal_bound_snapshot']['gpr']['14'] = c['rvfi']['terminal_bound_snapshot']['gpr']['14']
        next(row for row in reversed(case['rvfi']['retired']) if row['rd'] == 14)['value'] = '1123e1ad'
    elif mutation == 'missing_x15':
        case['rvfi']['terminal_bound_snapshot']['gpr'].pop('15')
    elif mutation == 'corrupt_x14_snapshot':
        case['rvfi']['terminal_bound_snapshot']['gpr']['14'] = 'zzzzzzzz'
    elif mutation == 'corrupt_x15_rvfi':
        next(row for row in reversed(case['rvfi']['retired']) if row['rd'] == 15)['value'] = '00000000'
    elif mutation == 'wrong_tohost':
        case['rvfi']['terminal_bound_snapshot']['tohost_word'] = '00000003'
    elif mutation == 'unpaired_data':
        case['edge_monitor']['totals']['data_response'] -= 1
    elif mutation == 'uncompleted_cutoff':
        case['edge_monitor']['terminal_cutoff_accounted'] = False
    elif mutation == 'wrong_mutant_smoke':
        smoke['mutant_wrapper_sha256'] = '0' * 64
    with pytest.raises((ValueError, KeyError)):
        qualify_case2_terminal_gpr(c, case, smoke)
