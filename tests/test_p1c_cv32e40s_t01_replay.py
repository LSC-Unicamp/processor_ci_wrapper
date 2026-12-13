"""The saved reset run is classified by epochs without a second HDL run."""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_cv32e40s_t01_replay as replay  # noqa: E402


def test_saved_reset_epoch_and_first_real_divergence() -> None:
    result = replay.replay_saved(Path('/tmp/rv-bench-p1c-act-breadth'))
    assert result['classification'] == 'restart_completed_with_cold_reference_drift'
    assert result['original_report_status'] == 'capture_error'
    assert result['pre_reset_retirement_count'] == 7
    assert result['post_reset_retirement_count'] == 1824
    assert result['terminal_tohost'] == '00000001'
    assert result['terminal_gpr_low32_matches_cold']
    assert result['sail_signature_sha256'] == 'a0b3768f48876bff4f42f1a3999a1a115fed061dea24f400d2f6ecf493a638ec'
    assert result['first_aligned_architectural_difference']['cold'][4] == '00000000'
    assert result['first_aligned_architectural_difference']['restart'][4] == '00000001'
    assert result['first_data_edge_difference']['index'] == 2
    assert result['final_ram_differences'] == [(0x8358, 0, 1)]
    assert result['reset_specific_mtvec_mode'] == 1
    assert result['wb_epoch_accept_completion']['pre_reset']['core']['accepted'] == 11
    assert result['wb_epoch_accept_completion']['post_reset']['core']['completed'] == 2229
    assert result['wb_epoch_accept_completion']['post_reset']['data']['completed'] == 531
    assert result['wb_epoch_accept_completion']['held_reset']['data']['accepted'] == 0
    assert len(result['reset_specific_arch_differences']) == 3
    assert len(result['reset_specific_data_differences']) == 2


@pytest.mark.parametrize('injected', ('RESET_WRITE:22,00008358,f,00000001',
                                      'RESET_RESPONSE:1,0'))
def test_reset_boundary_mutations_fail_closed(injected: str) -> None:
    report = json.loads(gzip.decompress(replay.REPORT.read_bytes()))
    baseline = json.loads(gzip.decompress(replay.BASELINE.read_bytes()))
    raw = gzip.decompress(replay.STDOUT.read_bytes()).decode()
    raw = raw.replace('RESET_MARK:53,1\n', injected + '\nRESET_MARK:53,1\n', 1)
    manifest, cases, *_ = replay.breadth.preflight(Path('/tmp/rv-bench-p1c-act-breadth'))
    item = cases['I-sw-00']
    with pytest.raises(ValueError):
        replay.analyze(raw, report, baseline, item['image'], item['signature_start'],
                       item['reference_words'])


@pytest.mark.parametrize('before,after', (
    ('CORE_EDGE:27,0,00000000,f,00000000,0003b097\n', ''),
    ('RETIRE:36,0003b124,30502473,0,8,00000001,0',
     'RETIRE:36,0003b124,30502473,0,8,00000000,0'),
))
def test_epoch_completion_and_reset_oracle_mutations_fail_closed(before: str, after: str) -> None:
    report = json.loads(gzip.decompress(replay.REPORT.read_bytes()))
    baseline = json.loads(gzip.decompress(replay.BASELINE.read_bytes()))
    raw = gzip.decompress(replay.STDOUT.read_bytes()).decode()
    assert raw.count(before) == 1
    raw = raw.replace(before, after, 1)
    _, cases, *_ = replay.breadth.preflight(Path('/tmp/rv-bench-p1c-act-breadth'))
    item = cases['I-sw-00']
    with pytest.raises(ValueError):
        replay.analyze(raw, report, baseline, item['image'], item['signature_start'],
                       item['reference_words'])
