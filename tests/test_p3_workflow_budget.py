"""The MCP process boundary cannot silently exceed its saved call budget."""

import json
import os
import time

import pytest

from core.workflow.budget import LIMITS, reserve_operation
from core.workflow.initial import WorkflowInputError


def test_budget_reservation_is_persistent_and_fails_closed(tmp_path):
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    reserve_operation(state, "inspect-project")
    reserve_operation(state, "propose-patch")
    record = json.loads((state / "workflow-budget.json").read_text())
    assert record["counts"] == {"read": 1, "proposal": 1,
                                "compile": 0, "simulation": 0}
    assert os.stat(state / "workflow-budget.json").st_mode & 0o077 == 0
    record["counts"]["proposal"] = LIMITS["proposal"]
    (state / "workflow-budget.json").write_text(json.dumps(record))
    with pytest.raises(WorkflowInputError, match="proposal budget exhausted"):
        reserve_operation(state, "propose-patch")
    record["started_at"] = int(time.time()) - 3601
    (state / "workflow-budget.json").write_text(json.dumps(record))
    with pytest.raises(WorkflowInputError, match="elapsed-time budget exhausted"):
        reserve_operation(state, "inspect-project")


def test_nested_repair_reserves_compiler_and_oracle_capacity(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    monkeypatch.setattr("core.workflow.budget.MIN_AVAILABLE_MEMORY", 0)
    monkeypatch.setattr("core.workflow.budget.MIN_SCRATCH_FREE", 0)
    reserve_operation(state, "validate-patch")
    record = json.loads((state / "workflow-budget.json").read_text())
    assert record["counts"]["compile"] == record["counts"]["simulation"] == 1
    reserve_operation(state, "validate-state-machine-patch")
    record = json.loads((state / "workflow-budget.json").read_text())
    assert record["counts"]["compile"] == record["counts"]["simulation"] == 9
    with pytest.raises(WorkflowInputError, match="compile budget exhausted"):
        reserve_operation(state, "validate-state-machine-patch")
