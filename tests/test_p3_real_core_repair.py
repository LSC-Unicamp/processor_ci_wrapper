"""Real-core repair replay for the two pinned direct Wishbone routes."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from core.workflow.initial import (
    _save_state, detect_bus, inspect_interface, inspect_project,
    list_adapters, select_adapter,
)
from core.workflow.binding import propose_connections, render_wrapper
from core.workflow.repair import compare_candidates, inspect_trace, propose_patch, validate_patch
from core.workflow.validation import compile_wrapper, read_result
from test_p3_workflow_initial import _git


@pytest.mark.parametrize("case,top,source_name,ack_port,ack_good,oracle", (
    ("picorv32", "picorv32_wb", "picorv32.v", "wbm_ack_i", "core_ack",
     "pico-wishbone-masked-v1"),
    ("VexRiscv", "VexRiscv", "VexRiscv.v", "iBusWishbone_ACK", "i_cpu_ack",
     "vex-wishbone-split-image-v1"),
))
def test_pinned_real_core_ack_repair(tmp_path: Path, case: str, top: str,
                                     source_name: str, ack_port: str,
                                     ack_good: str, oracle: str):
    root = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores") / case
    if not root.is_dir() or shutil.which("verilator") is None:
        pytest.skip("pinned real-core source or Verilator unavailable")
    config = tmp_path / f"{case}.json"
    config.write_text(json.dumps({
        "kind": "core-config", "schema_version": "1.1.0",
        "config_key": case, "name": case, "folder": case, "repository": "pinned",
        "source_revision": _git(root, "rev-parse", "HEAD"),
        "source_sets": {"files": [source_name], "source_files": [], "include_dirs": []},
        "elaboration": {"top": top},
    }))
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    project = inspect_project(config_path=config, source_root=root, state_dir=state,
                              stage="validation", frontend="verilator")
    interface = inspect_interface(state_dir=state, project_id=project["id"])
    detected = detect_bus(state_dir=state, interface_id=interface["id"])
    adapters = list_adapters(state_dir=state, detection_id=detected["id"])
    assert len(adapters["adapters"]) == 1
    selected = select_adapter(state_dir=state, detection_id=detected["id"],
                              adapter_id=adapters["adapters"][0]["adapter_id"])
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    original = render_wrapper(state_dir=state, binding_id=binding["id"])
    broken_bytes = b"THIS_IS_BROKEN\n" + (state / original["artifact"]).read_bytes()
    broken_sha = hashlib.sha256(broken_bytes).hexdigest()
    broken_path = state / "artifacts" / f"{broken_sha}.sv"
    broken_path.write_bytes(broken_bytes)
    broken_path.chmod(0o600)
    broken = _save_state(state, "candidate", {
        **{key: value for key, value in original.items() if key not in {"id", "kind"}},
        "artifact": f"artifacts/{broken_sha}.sv", "sha256": broken_sha,
        "size": len(broken_bytes),
    })
    initial_failure = compile_wrapper(state_dir=state, candidate_id=broken["id"])
    assert initial_failure["status"] == "compile_failed"
    good_connection = (f".{ack_port} ({ack_good})" if case == "picorv32" else
                       f".{ack_port}({ack_good})")
    disconnected = (f".{ack_port} (1'b0)" if case == "picorv32" else
                    f".{ack_port}(1'b0)")
    faulty = propose_patch(state_dir=state, failure_kind="compile",
                           failure_id=initial_failure["id"], edits=[
                               {"old": "THIS_IS_BROKEN", "new": "// disconnected ACK diagnostic"},
                               {"old": good_connection, "new": disconnected},
                           ])
    faulty_result = validate_patch(state_dir=state, proposal_id=faulty["id"])
    assert faulty_result["status"] == "rejected", faulty_result
    failed = read_result(state_dir=state, result_kind="validation",
                         result_id=faulty_result["validation_id"])
    assert failed["status"] == "behavior_failed", failed
    trace = inspect_trace(state_dir=state, failure_kind="validation", failure_id=failed["id"])
    assert trace["first_mismatch"]
    repaired = propose_patch(state_dir=state, failure_kind="validation",
                             failure_id=failed["id"],
                             edits=[{"old": disconnected, "new": good_connection}])
    repaired_result = validate_patch(state_dir=state, proposal_id=repaired["id"])
    assert repaired_result["status"] == "validated", repaired_result
    validated = read_result(state_dir=state, result_kind="validation",
                            result_id=repaired_result["validation_id"])
    assert validated["status"] == "behavior_pass" and validated["oracle_id"] == oracle
    compared = compare_candidates(state_dir=state, proposal_id=repaired["id"],
                                  patch_validation_id=repaired_result["id"])
    assert compared["status"] == "improved"
    assert compared["original_result_id"] == failed["id"]
