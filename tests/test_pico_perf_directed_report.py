"""Replay the retained exact response rather than trusting a report status."""

import json
from pathlib import Path

import pytest

from core.reporting.integration import IntegrationReportError
from core.reporting.pico_directed import _checked_response
from core.wishbone_response_monitor import monitor, reconcile_accepted
from core.workflow.pico_validation import masked_response_contract


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/evidence/picorv32_perf"


def test_selected_response_replay_and_one_data_mutation() -> None:
    report = json.loads(next(EVIDENCE.glob("report-*.json")).read_bytes())
    raw = (ROOT / report["artifacts"]["response_stdout"]["path"]).read_bytes()
    _checked_response(raw, report["oracle"])
    response, accepted = monitor(raw.decode()), reconcile_accepted(raw.decode())
    assert masked_response_contract(response, accepted, allow_pinned_loop_tail=True)
    assert not masked_response_contract(response, accepted, allow_pinned_loop_tail=False)
    changed = raw.replace(b"WB_EDGE:core,1,1,1,1,0,0x00000104,0x0,0x05050505,0xAABBCC05,50",
                          b"WB_EDGE:core,1,1,1,1,0,0x00000104,0x0,0x05050505,0xAABBCC04,50", 1)
    assert changed != raw
    with pytest.raises(IntegrationReportError):
        _checked_response(changed, report["oracle"])
