"""Bounded, private wrapper-candidate repairs after a saved failed attempt."""

from __future__ import annotations

import difflib
import hashlib
import os
import stat
from pathlib import Path

from core.workflow.initial import WorkflowInputError, _read_state, _save_state, _source, _state_dir
from core.workflow.validation import (
    _candidate_context, _run_once, compile_wrapper, validate_wrapper,
)
from core.workflow.repair_policy import guard_repair_surface


MAX_EDIT = 16 * 1024
MAX_EDITS = 8
MAX_CANDIDATE = 2 * 1024 * 1024


def _failed_candidate(state: Path, kind: str, identifier: str) -> tuple[dict, dict]:
    if kind not in {"compile", "validation"}:
        raise WorkflowInputError("repair requires a failed compile or validation result")
    result = _read_state(state, kind, identifier)
    expected = "compile_failed" if kind == "compile" else "behavior_failed"
    if result.get("status") != expected:
        raise WorkflowInputError("repair parent is not a failed executable result")
    candidate, _, _, _, _ = _candidate_context(state, result["candidate_id"])
    if kind == "validation":
        compiled = _read_state(state, "compile", result["compile_id"])
        if compiled.get("status") != "compiled" or compiled.get("candidate_id") != candidate["id"]:
            raise WorkflowInputError("failed validation has no matching compile receipt")
    return result, candidate


def inspect_trace(*, state_dir: str | Path, failure_kind: str, failure_id: str) -> dict:
    state = _state_dir(state_dir)
    failed, candidate = _failed_candidate(state, failure_kind, failure_id)
    if failure_kind == "compile":
        steps = failed.get("steps", [])
        first = next((row for row in steps if row.get("returncode") != 0 or row.get("timed_out")), {})
        diagnostic = (first.get("stderr_tail") or first.get("stdout_tail") or "")[-2048:]
    else:
        diagnostic = (failed.get("reason") or "")[-2048:]
        if not diagnostic:
            diagnostic = str(failed.get("verdict", ""))[-2048:]
    return {"schema_version": "wrapper-workflow-trace/v1", "status": "failed",
            "failure_kind": failure_kind, "failure_id": failure_id,
            "candidate_id": candidate["id"], "candidate_sha256": candidate["sha256"],
            "first_mismatch": diagnostic}


def propose_patch(*, state_dir: str | Path, failure_kind: str, failure_id: str,
                  edits: list[dict[str, str]]) -> dict:
    """Apply exact, single-occurrence text replacements to the private wrapper only.

    This first repair surface cannot modify selected source, adapter, bench,
    expected values, or a canonical output. Adapter and template proposals
    use the separate paired state-machine validation path.
    """
    state = _state_dir(state_dir)
    failed, base = _failed_candidate(state, failure_kind, failure_id)
    if (not isinstance(edits, list) or not 1 <= len(edits) <= MAX_EDITS or
            any(not isinstance(row, dict) or set(row) != {"old", "new"} or
                not all(isinstance(value, str) for value in row.values()) or
                not row["old"] or row["old"] == row["new"] or
                len(row["old"].encode()) > MAX_EDIT or len(row["new"].encode()) > MAX_EDIT
                for row in edits)):
        raise WorkflowInputError("patch requires one to eight bounded exact text edits")
    _, _, _, _, artifact = _candidate_context(state, base["id"])
    try:
        original = artifact.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise WorkflowInputError("candidate is not UTF-8") from exc
    changed = original
    for row in edits:
        if changed.count(row["old"]) != 1:
            raise WorkflowInputError("patch old text must occur exactly once")
        changed = changed.replace(row["old"], row["new"], 1)
    guard_repair_surface(original, changed)
    contents = changed.encode("utf-8")
    if not 0 < len(contents) <= MAX_CANDIDATE:
        raise WorkflowInputError("patched candidate exceeds byte limit")
    suffix = Path(base["artifact"]).suffix
    digest = hashlib.sha256(contents).hexdigest()
    if digest == base["sha256"]:
        raise WorkflowInputError("patch does not change the candidate")
    destination = state / "artifacts" / f"{digest}{suffix}"
    parent = destination.parent
    info = parent.stat()
    if parent.is_symlink() or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise WorkflowInputError("candidate artifact directory must be owner-only")
    try:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if _source(state, f"artifacts/{destination.name}")[1] != digest:
            raise WorkflowInputError("existing patched artifact differs")
    else:
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
    _candidate_context(state, base["id"])
    candidate = _save_state(state, "candidate", {
        "schema_version": "wrapper-workflow-candidate/v1",
        "status": "rendered_unvalidated", "project_id": base["project_id"],
        "binding_id": base["binding_id"], "selection_id": base["selection_id"],
        "request_path_count": base["request_path_count"],
        "second_request_path": base["second_request_path"],
        "second_memory_define": base["second_memory_define"],
        "artifact": f"artifacts/{destination.name}", "sha256": digest,
        "size": len(contents), "renderer_hashes": base["renderer_hashes"],
        "repair_base_candidate_id": base["id"], "repair_failure_kind": failure_kind,
        "repair_failure_id": failed["id"],
        "qualification": "none; isolated compile and fixed behavioral validation required",
    })
    diff = "".join(difflib.unified_diff(original.splitlines(keepends=True),
                                        changed.splitlines(keepends=True),
                                        fromfile=f"base/{base['sha256']}{suffix}",
                                        tofile=f"proposal/{digest}{suffix}"))
    if len(diff.encode()) > 64 * 1024:
        raise WorkflowInputError("review diff exceeds byte limit")
    return _save_state(state, "proposal", {
        "schema_version": "wrapper-workflow-proposal/v1", "status": "pending",
        "failure_kind": failure_kind, "failure_id": failed["id"],
        "base_candidate_id": base["id"], "base_sha256": base["sha256"],
        "candidate_id": candidate["id"], "candidate_sha256": digest,
        "edits": edits, "diff": diff,
        "scope": "private wrapper artifact only; no production promotion",
    })


def validate_patch(*, state_dir: str | Path, proposal_id: str) -> dict:
    state = _state_dir(state_dir)
    proposal = _read_state(state, "proposal", proposal_id)
    if proposal.get("status") != "pending":
        raise WorkflowInputError("repair proposal is not pending")
    failed, base = _failed_candidate(state, proposal["failure_kind"], proposal["failure_id"])
    candidate, _, _, _, _ = _candidate_context(state, proposal["candidate_id"])
    if (proposal["base_candidate_id"] != base["id"] or
            proposal["base_sha256"] != base["sha256"] or
            proposal["candidate_sha256"] != candidate["sha256"] or
            candidate.get("repair_base_candidate_id") != base["id"] or
            candidate.get("repair_failure_id") != failed["id"]):
        raise WorkflowInputError("repair proposal lineage differs")

    def work() -> dict:
        compiled = compile_wrapper(state_dir=state, candidate_id=candidate["id"])
        if compiled["status"] != "compiled":
            return {"status": "rejected", "proposal_id": proposal_id,
                    "compile_id": compiled["id"], "reason": compiled["status"],
                    "qualification": "none"}
        validated = validate_wrapper(state_dir=state, compile_id=compiled["id"])
        return {"status": "validated" if validated["status"] == "behavior_pass" else "rejected",
                "proposal_id": proposal_id, "compile_id": compiled["id"],
                "validation_id": validated["id"], "reason": validated["status"],
                "qualification": "fixed-fixture-only; independent review required"
                if validated["status"] == "behavior_pass" else "none"}

    return _run_once(state, "patch_validation", proposal_id, work)


def compare_candidates(*, state_dir: str | Path, proposal_id: str,
                       patch_validation_id: str) -> dict:
    state = _state_dir(state_dir)
    proposal = _read_state(state, "proposal", proposal_id)
    result = _read_state(state, "patch_validation", patch_validation_id)
    if result.get("proposal_id") != proposal_id:
        raise WorkflowInputError("comparison does not belong to this proposal")
    original = _read_state(state, proposal["failure_kind"], proposal["failure_id"])
    return _save_state(state, "comparison", {
        "schema_version": "wrapper-workflow-comparison/v1",
        "status": "improved" if result["status"] == "validated" else "unresolved",
        "proposal_id": proposal_id, "patch_validation_id": patch_validation_id,
        "original_result_id": original["id"], "original_status": original["status"],
        "original_candidate_sha256": proposal["base_sha256"],
        "patched_candidate_sha256": proposal["candidate_sha256"],
        "patched_status": result["status"],
        "qualification": "none; comparison is not production promotion",
    })
