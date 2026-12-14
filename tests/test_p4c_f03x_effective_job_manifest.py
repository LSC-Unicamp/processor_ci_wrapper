"""Focused historical manifest checks; no HDL command is launched."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import p4c_f03x_effective_job_manifest as manifest_builder


ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / 'docs/p4c-f03x-effective-job-manifest-2026-12-14.json'


def test_saved_manifest_rebuilds_from_executed_receipt_and_pinned_patch():
    actual = manifest_builder.build_manifest()
    assert actual == json.loads(SAVED.read_text())
    assert actual['schema'] == 'wrapper-effective-job/v1'
    assert len(actual['selected_inputs']['ordered_rtl_and_libraries']) == 13
    assert [stage['operation'] for stage in actual['stages']] == ['import', 'elaborate', 'run']
    assert [stage['returncode'] for stage in actual['stages']] == [0, 0, 0]
    assert actual['frozen_comparison']['reference_execution'] == 'captured_only_not_executed'
    assert actual['frozen_comparison']['historical_final_job_equality'] == 'unavailable'
    assert actual['selected_inputs']['typed_response_connection_receipt'] is None
    assert actual['outcome']['response_oracle'] is None


def test_unreviewed_executed_flag_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    receipt = json.loads(manifest_builder.RECEIPT.read_text())
    receipt['calls'][0]['argv'].insert(9, '-DUNREVIEWED')
    changed = tmp_path / 'changed.json'
    changed.write_text(json.dumps(receipt))
    monkeypatch.setattr(manifest_builder, 'RECEIPT', changed)
    with pytest.raises(ValueError, match='executed argv differs'):
        manifest_builder.build_manifest()
