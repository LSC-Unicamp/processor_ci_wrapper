"""One executable staged adapter repair with a paired template control."""

from __future__ import annotations

import hashlib
import json
import shutil
import asyncio
import importlib.util
from pathlib import Path

import pytest
from jinja2.exceptions import SecurityError

from core.generation.make_wrapper import generate_wrapper
from core.workflow.binding import propose_connections, render_wrapper
from core.workflow.initial import WorkflowInputError, _save_state
from core.workflow.repair import propose_patch, validate_patch
from core.workflow.state_machine import (
    repair_contract, propose_state_machine_patch, validate_state_machine_patch,
    compare_state_machine_candidates,
)
from core.workflow.validation import compile_wrapper, read_result
from test_p3_workflow_initial import _selected_case, _cli


def test_staged_template_blocks_python_access(tmp_path: Path):
    template_dir = tmp_path / "templates"
    template_dir.mkdir()
    original = (Path(__file__).resolve().parents[1] / "templates/wrapper_vhdl.j2").read_text()
    (template_dir / "wrapper_vhdl.j2").write_text(
        "{{ cycler.__init__.__globals__.os.system('true') }}\n" + original)
    with pytest.raises(SecurityError):
        generate_wrapper("fixture_core", "", "AHB", False,
                         output_dir=str(tmp_path / "out"), is_vhdl=True,
                         template_dir=template_dir)


@pytest.mark.skipif(shutil.which("ghdl") is None or shutil.which("verilator") is None,
                    reason="GHDL and Verilator required")
def test_state_machine_repair_keeps_failed_case_and_runs_paired_oracles(tmp_path: Path):
    source_root, config, state, selected = _selected_case(tmp_path, "ghdl", "ahb_single_staged_core")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    canonical = render_wrapper(state_dir=state, binding_id=binding["id"])
    broken_bytes = b"THIS_IS_BROKEN\n" + (state / canonical["artifact"]).read_bytes()
    broken_sha = hashlib.sha256(broken_bytes).hexdigest()
    broken_path = state / "artifacts" / f"{broken_sha}.vhd"
    broken_path.write_bytes(broken_bytes)
    broken_path.chmod(0o600)
    broken = _save_state(state, "candidate", {
        **{key: value for key, value in canonical.items() if key not in {"id", "kind"}},
        "artifact": f"artifacts/{broken_sha}.vhd", "sha256": broken_sha,
        "size": len(broken_bytes),
    })
    compile_failure = compile_wrapper(state_dir=state, candidate_id=broken["id"])
    assert compile_failure["status"] == "compile_failed"
    faulty = propose_patch(state_dir=state, failure_kind="compile",
                           failure_id=compile_failure["id"], edits=[
                               {"old": "THIS_IS_BROKEN", "new": "-- stage a faulty hold setting"},
                               {"old": "HOLD_SINGLE_REQUEST => true",
                                "new": "HOLD_SINGLE_REQUEST => false"},
                           ])
    faulty_run = validate_patch(state_dir=state, proposal_id=faulty["id"])
    assert faulty_run["status"] == "rejected", faulty_run
    failed = read_result(state_dir=state, result_kind="validation",
                         result_id=faulty_run["validation_id"])
    assert failed["status"] == "behavior_failed", failed

    contract = repair_contract(state_dir=state, failure_kind="validation", failure_id=failed["id"])
    assert contract["profile"] == "ahblite-master32-single"
    adapter_edit = {
        "path": "internal/ahblite_to_wishbone.vhd",
        "old": "if HOLD_SINGLE_REQUEST and ahb_active = '1'",
        "new": "if (HOLD_SINGLE_REQUEST or SINGLE_ONLY_RUNTIME_GUARD) and ahb_active = '1'",
    }
    template_edit = {
        "path": "templates/wrapper_sv.j2",
        "old": "// Bus type: {{ bus_type }}",
        "new": "// isolated template control\n// Bus type: {{ bus_type }}",
    }
    with pytest.raises(WorkflowInputError, match="bounded edits"):
        propose_state_machine_patch(
            state_dir=state, failure_kind="validation", failure_id=failed["id"],
            asset_edits=[{"path": "core/fixtures/ahb_single_staged_tb.vhd",
                          "old": "tb", "new": "tampered"}], behavior_contract=contract)
    weakened = json.loads(json.dumps(contract))
    weakened["behavior"]["delayed_ack"] = "ignored"
    with pytest.raises(WorkflowInputError, match="behavior differs"):
        propose_state_machine_patch(state_dir=state, failure_kind="validation",
                                    failure_id=failed["id"], asset_edits=[adapter_edit],
                                    behavior_contract=weakened)
    proposal = propose_state_machine_patch(
        state_dir=state, failure_kind="validation", failure_id=failed["id"],
        asset_edits=[adapter_edit, template_edit], behavior_contract=contract)
    assert proposal["status"] == "pending" and len(proposal["assets"]) == 2
    result = validate_state_machine_patch(state_dir=state, proposal_id=proposal["id"])
    assert result["status"] == "validated", result
    assert result["failed_base_replay"]["status"] == "failed"
    assert result["attribution"] == "same_failed_candidate"
    assert [row["frontend"] for row in result["matrix"]] == ["verilator", "ghdl"]
    assert [row["status"] for row in result["matrix"]] == ["pass", "pass"]
    assert result["matrix"][1]["candidate_origin"] == "failed_base"
    assert result["matrix"][1]["candidate_sha256"] == faulty["candidate_sha256"]
    assert validate_state_machine_patch(state_dir=state, proposal_id=proposal["id"])["id"] == result["id"]
    compared = compare_state_machine_candidates(state_dir=state, proposal_id=proposal["id"],
                                                validation_id=result["id"])
    assert compared["status"] == "improved"
    assert compared["original_result_id"] == failed["id"]
    bad = propose_state_machine_patch(
        state_dir=state, failure_kind="validation", failure_id=failed["id"],
        asset_edits=[{"path": "internal/ahblite_to_wishbone.vhd",
                      "old": "library ieee;", "new": "THIS_IS_NOT_VHDL"}],
        behavior_contract=contract)
    bad_result = validate_state_machine_patch(state_dir=state, proposal_id=bad["id"])
    assert bad_result["status"] == "rejected"
    assert bad_result["matrix"][1]["status"] == "failed"
    assert bad_result["controls"][1]["status"] == "pass"
    code, via_cli = _cli("compare-state-machine-candidates", "--state-dir", str(state),
                         "--state-machine-proposal-id", proposal["id"],
                         "--state-machine-validation-id", result["id"])
    assert code == 0 and via_cli == compared

    if importlib.util.find_spec("fastmcp") is not None:
        from fastmcp import Client
        from core.workflow_mcp import create_server

        async def check_facade():
            server = create_server(config=str(config), source_root=str(source_root),
                                   state_dir=str(state), frontend="ghdl")
            async with Client(server) as client:
                calls = (
                    ("repair_contract", {"failure_kind": "validation", "failure_id": failed["id"]}, None),
                    ("propose_state_machine_patch", {
                        "failure_kind": "validation", "failure_id": failed["id"],
                        "asset_edits": [adapter_edit, template_edit],
                        "behavior_contract": contract}, proposal["id"]),
                    ("validate_state_machine_patch", {
                        "state_machine_proposal_id": proposal["id"]}, result["id"]),
                    ("compare_state_machine_candidates", {
                        "state_machine_proposal_id": proposal["id"],
                        "state_machine_validation_id": result["id"]}, compared["id"]),
                )
                for name, arguments, wanted in calls:
                    reply = await client.call_tool(name, arguments)
                    assert not reply.is_error
                    record = json.loads(reply.content[0].text)
                    if wanted:
                        assert record["id"] == wanted
                    else:
                        assert record == contract

        asyncio.run(check_facade())


@pytest.mark.skipif(shutil.which("ghdl") is None or shutil.which("verilator") is None,
                    reason="GHDL and Verilator required")
def test_axi4lite_template_repair_runs_both_pinned_controls(tmp_path: Path):
    _, _, state, selected = _selected_case(tmp_path, "ghdl", "axi4lite_single_core")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    canonical = render_wrapper(state_dir=state, binding_id=binding["id"])
    broken_bytes = b"THIS_IS_BROKEN\n" + (state / canonical["artifact"]).read_bytes()
    digest = hashlib.sha256(broken_bytes).hexdigest()
    artifact = state / "artifacts" / f"{digest}.vhd"
    artifact.write_bytes(broken_bytes)
    artifact.chmod(0o600)
    broken = _save_state(state, "candidate", {
        **{key: value for key, value in canonical.items() if key not in {"id", "kind"}},
        "artifact": f"artifacts/{digest}.vhd", "sha256": digest,
        "size": len(broken_bytes),
    })
    failed = compile_wrapper(state_dir=state, candidate_id=broken["id"])
    assert failed["status"] == "compile_failed"
    contract = repair_contract(state_dir=state, failure_kind="compile", failure_id=failed["id"])
    proposal = propose_state_machine_patch(
        state_dir=state, failure_kind="compile", failure_id=failed["id"],
        asset_edits=[
            {"path": "templates/wrapper_vhdl.j2", "old": "-- Bus type: {{ bus_type }}",
             "new": "-- isolated VHDL template repair\n-- Bus type: {{ bus_type }}"},
            {"path": "internal/axi4lite_to_wishbone.sv",
             "old": "module AXI4Lite_to_Wishbone", "new": "// isolated adapter control\nmodule AXI4Lite_to_Wishbone"},
        ], behavior_contract=contract)
    result = validate_state_machine_patch(state_dir=state, proposal_id=proposal["id"])
    assert result["status"] == "validated_rebased", result
    assert result["failed_base_replay"]["status"] == "failed"
    assert result["attribution"] == "template_rebase_unproved"
    assert [row["status"] for row in result["controls"]] == ["pass", "pass"]
    assert [row["status"] for row in result["matrix"]] == ["pass", "pass"]
    assert [row["candidate_origin"] for row in result["matrix"]] == [
        "isolated_rerender", "isolated_rerender"]


@pytest.mark.skipif(shutil.which("ghdl") is None or shutil.which("verilator") is None,
                    reason="GHDL and Verilator required")
def test_simple_axi4_paired_adapter_repair_preserves_failed_wrapper(tmp_path: Path):
    _, _, state, selected = _selected_case(tmp_path, "ghdl", "p3_simple_axi4_single_core")
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    canonical = render_wrapper(state_dir=state, binding_id=binding["id"])
    broken_bytes = b"THIS_IS_BROKEN\n" + (state / canonical["artifact"]).read_bytes()
    digest = hashlib.sha256(broken_bytes).hexdigest()
    artifact = state / "artifacts" / f"{digest}.vhd"
    artifact.write_bytes(broken_bytes)
    artifact.chmod(0o600)
    broken = _save_state(state, "candidate", {
        **{key: value for key, value in canonical.items() if key not in {"id", "kind"}},
        "artifact": f"artifacts/{digest}.vhd", "sha256": digest,
        "size": len(broken_bytes),
    })
    compile_failure = compile_wrapper(state_dir=state, candidate_id=broken["id"])
    assert compile_failure["status"] == "compile_failed"
    faulty = propose_patch(state_dir=state, failure_kind="compile",
                           failure_id=compile_failure["id"], edits=[
                               {"old": "THIS_IS_BROKEN", "new": "-- faulty handshake selection"},
                               {"old": "ACCEPTED_HANDSHAKE_OPT_IN => true",
                                "new": "ACCEPTED_HANDSHAKE_OPT_IN => false"},
                           ])
    faulty_run = validate_patch(state_dir=state, proposal_id=faulty["id"])
    assert faulty_run["status"] == "rejected", faulty_run
    failed = read_result(state_dir=state, result_kind="validation",
                         result_id=faulty_run["validation_id"])
    assert failed["status"] == "behavior_failed", failed
    contract = repair_contract(state_dir=state, failure_kind="validation", failure_id=failed["id"])
    proposal = propose_state_machine_patch(
        state_dir=state, failure_kind="validation", failure_id=failed["id"],
        asset_edits=[
            {"path": "internal/axi4_to_wishbone.vhd",
             "old": "legacy : if not ACCEPTED_HANDSHAKE_OPT_IN generate",
             "new": "legacy : if false generate"},
            {"path": "internal/axi4_to_wishbone.vhd",
             "old": "accepted_handshake : if ACCEPTED_HANDSHAKE_OPT_IN generate",
             "new": "accepted_handshake : if true generate"},
        ], behavior_contract=contract)
    result = validate_state_machine_patch(state_dir=state, proposal_id=proposal["id"])
    assert result["status"] == "validated", result
    assert result["failed_base_replay"]["status"] == "failed"
    assert [row["status"] for row in result["controls"]] == ["pass", "pass"]
    assert [row["status"] for row in result["matrix"]] == ["pass", "pass"]
    assert result["matrix"][1]["candidate_origin"] == "failed_base"
    assert result["matrix"][1]["candidate_sha256"] == faulty["candidate_sha256"]


@pytest.mark.parametrize("frontend,fixture,parameter,adapter,asset_edits", (
    ("verilator", "ahb_single_staged_core", ".HOLD_SINGLE_REQUEST(1'b1)",
     "ahblite_to_wishbone", (
         ("wb_cyc <= HOLD_SINGLE_REQUEST && ahb_active",
          "wb_cyc <= (HOLD_SINGLE_REQUEST || SINGLE_ONLY_RUNTIME_GUARD) && ahb_active"),
         ("wb_stb <= HOLD_SINGLE_REQUEST && ahb_active",
          "wb_stb <= (HOLD_SINGLE_REQUEST || SINGLE_ONLY_RUNTIME_GUARD) && ahb_active"),
     )),
    ("verilator", "axi4lite_single_core", ".DECOUPLED_WRITE_OPT_IN (1)",
     "axi4lite_to_wishbone", (
         ("if (!DECOUPLED_WRITE_OPT_IN) begin : legacy", "if (0) begin : legacy"),
     )),
    ("ghdl", "axi4lite_single_core", "DECOUPLED_WRITE_OPT_IN => true",
     "axi4lite_to_wishbone", (
         ("legacy : if not DECOUPLED_WRITE_OPT_IN generate", "legacy : if false generate"),
         ("decoupled : if DECOUPLED_WRITE_OPT_IN generate", "decoupled : if true generate"),
     )),
    ("verilator", "p3_simple_axi4_single_core", ".ACCEPTED_HANDSHAKE_OPT_IN (1)",
     "axi4_to_wishbone", (
         ("if (!ACCEPTED_HANDSHAKE_OPT_IN) begin : gen_legacy",
          "if (0) begin : gen_legacy"),
     )),
))
def test_remaining_single_profile_adapter_repairs(tmp_path: Path, frontend: str,
                                                  fixture: str, parameter: str,
                                                  adapter: str,
                                                  asset_edits: tuple[tuple[str, str], ...]):
    if shutil.which("ghdl") is None or shutil.which("verilator") is None:
        pytest.skip("GHDL and Verilator required")
    _, _, state, selected = _selected_case(tmp_path, frontend, fixture)
    binding = propose_connections(state_dir=state, selection_id=selected["id"])
    canonical = render_wrapper(state_dir=state, binding_id=binding["id"])
    suffix = "vhd" if frontend == "ghdl" else "sv"
    broken_bytes = b"THIS_IS_BROKEN\n" + (state / canonical["artifact"]).read_bytes()
    digest = hashlib.sha256(broken_bytes).hexdigest()
    artifact = state / "artifacts" / f"{digest}.{suffix}"
    artifact.write_bytes(broken_bytes)
    artifact.chmod(0o600)
    broken = _save_state(state, "candidate", {
        **{key: value for key, value in canonical.items() if key not in {"id", "kind"}},
        "artifact": f"artifacts/{digest}.{suffix}", "sha256": digest,
        "size": len(broken_bytes),
    })
    compile_failure = compile_wrapper(state_dir=state, candidate_id=broken["id"])
    assert compile_failure["status"] == "compile_failed"
    disabled = parameter.replace("1'b1", "1'b0").replace(" (1)", " (0)").replace("=> true", "=> false")
    faulty = propose_patch(state_dir=state, failure_kind="compile",
                           failure_id=compile_failure["id"], edits=[
                               {"old": "THIS_IS_BROKEN", "new": "-- disabled adapter profile" if suffix == "vhd" else "// disabled adapter profile"},
                               {"old": parameter, "new": disabled},
                           ])
    faulty_run = validate_patch(state_dir=state, proposal_id=faulty["id"])
    assert faulty_run["status"] == "rejected", faulty_run
    failed = read_result(state_dir=state, result_kind="validation",
                         result_id=faulty_run["validation_id"])
    assert failed["status"] == "behavior_failed", failed
    contract = repair_contract(state_dir=state, failure_kind="validation", failure_id=failed["id"])
    proposed = propose_state_machine_patch(
        state_dir=state, failure_kind="validation", failure_id=failed["id"],
        asset_edits=[{"path": f"internal/{adapter}.{suffix}", "old": old, "new": new}
                     for old, new in asset_edits], behavior_contract=contract)
    result = validate_state_machine_patch(state_dir=state, proposal_id=proposed["id"])
    assert result["status"] == "validated", result
    assert result["failed_base_replay"]["status"] == "failed"
    assert [row["status"] for row in result["controls"]] == ["pass", "pass"]
    assert [row["status"] for row in result["matrix"]] == ["pass", "pass"]
    selected_row = result["matrix"][0 if frontend == "verilator" else 1]
    assert selected_row["candidate_origin"] == "failed_base"
    assert selected_row["candidate_sha256"] == faulty["candidate_sha256"]
