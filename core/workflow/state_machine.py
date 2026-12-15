"""Isolated adapter/template proposals against paired fixed protocol oracles."""

from __future__ import annotations

import difflib
import hashlib
import os
import shutil
import stat
import tempfile
from pathlib import Path

from core.workflow.binding import _PROFILES, _TIMING, _render_profile
from core.workflow.initial import ROOT, WorkflowInputError, _REQUEST_PATH_COUNTS, _read_state, _save_state, _source, _state_dir, _tool_version
from core.workflow.validation import _candidate_context, _run_once, _worktree_copy
from core.workflow.repair_policy import guard_repair_surface


_CASES = {
    "ahblite-master32-single": {
        "fixture": "ahb_single_staged_core", "adapter": "ahblite_to_wishbone",
        "capability": "ahb32-nonseq-single-okay-v1",
        "request_events": "NONSEQ_SINGLE", "response_events": "HREADYOUT_HRESP",
        "aw_w_ar_ordering": "not_applicable", "delayed_ack": "hold_request",
        "backpressure": "hold_response", "arbitration": "single_outstanding",
        "byte_lanes": "four_select_lanes", "alignment": "word_addressed_fixture",
        "error_response": "OKAY_only", "reset_recovery": "unqualified_by_this_fixture",
        "bounded_progress": "fixed_oracle_window",
    },
    "axi4lite-master32-single": {
        "fixture": "axi4lite_single_core", "adapter": "axi4lite_to_wishbone",
        "capability": "lite32-serial-okay-cancel-v1",
        "request_events": "AW_W_AR", "response_events": "B_R",
        "aw_w_ar_ordering": "decoupled_write_then_read", "delayed_ack": "hold_request",
        "backpressure": "hold_B_R", "arbitration": "single_outstanding",
        "byte_lanes": "four_write_strobes", "alignment": "word_aligned_fixture",
        "error_response": "OKAY_only", "reset_recovery": "unqualified_by_this_fixture",
        "bounded_progress": "fixed_oracle_window",
    },
    "simple-axi4-single": {
        "fixture": "p3_simple_axi4_single_core", "adapter": "axi4_to_wishbone",
        "capability": "simple32-id4-onebeat-okay-v1",
        "request_events": "AW_W_AR_one_beat", "response_events": "B_R_with_ID_and_LAST",
        "aw_w_ar_ordering": "accepted_handshake_write_then_read",
        "delayed_ack": "hold_request", "backpressure": "hold_B_R",
        "arbitration": "single_outstanding", "byte_lanes": "four_write_strobes",
        "alignment": "word_aligned_fixture", "error_response": "OKAY_only",
        "reset_recovery": "unqualified_by_this_fixture",
        "bounded_progress": "fixed_oracle_window",
    },
    "vexriscv-wishbone-dual": {
        "real_core": True, "adapter": "vexriscv_wb_word30_endpoint",
        "capability": "vexriscv-dual-word30-v1",
        "request_events": "instruction_line_and_data_classic",
        "response_events": "ordered_instruction_beats_and_data_store_load",
        "aw_w_ar_ordering": "not_applicable", "delayed_ack": "hold_request",
        "backpressure": "one_outstanding_per_port", "arbitration": "split_instruction_data",
        "byte_lanes": "four_select_lanes", "alignment": "word30_to_byte32",
        "error_response": "unqualified_by_this_fixture",
        "reset_recovery": "unqualified_by_this_fixture",
        "bounded_progress": "fixed_vex_store_load_window",
    },
}
_MAX_EDIT = 24 * 1024
_MAX_ASSET = 2 * 1024 * 1024
_VEX_ENDPOINT = "internal/vexriscv_wb_word30_endpoint.sv"
_VEX_OLD_TRANSITION = "response_from_sink && saved_cti == 3'b010"
_VEX_FAULT_TRANSITION = "response_from_sink && saved_cti == 3'b111"
_VEX_FAULT_SHA256 = "62a9b4dbeca909c1798a7fc2cf305fb95d70c8677ed49ba8eac8634760694dbd"


def _vex_fault_asset(state: Path, base: dict) -> tuple[Path, str]:
    """Admit only the pinned private CTI transition mutant as failed parent."""
    from core import vexriscv_dual_staged_validation as staged

    relative = base.get("endpoint_override_artifact")
    digest = base.get("endpoint_override_sha256")
    if (not isinstance(relative, str) or not relative.startswith("repair_assets/")
            or digest != _VEX_FAULT_SHA256):
        raise WorkflowInputError("real-core failed endpoint is not the curated private mutant")
    source, source_sha = _source(ROOT, _VEX_ENDPOINT)
    if source_sha != staged._ENDPOINT_SHA256:
        raise WorkflowInputError("pinned real-core endpoint changed")
    original = source.read_text(encoding="utf-8")
    if original.count(_VEX_OLD_TRANSITION) != 1:
        raise WorkflowInputError("pinned real-core transition is not unique")
    expected = original.replace(_VEX_OLD_TRANSITION, _VEX_FAULT_TRANSITION, 1).encode()
    if hashlib.sha256(expected).hexdigest() != digest:
        raise WorkflowInputError("curated real-core mutant pin differs")
    path, actual = _source(state, relative)
    info = path.stat()
    if (info.st_uid != os.getuid() or info.st_mode & 0o077
            or actual != digest or path.read_bytes() != expected):
        raise WorkflowInputError("real-core failed endpoint bytes differ")
    return path, digest


def _case_context(state: Path, failure_kind: str, failure_id: str):
    from core.workflow.repair import _failed_candidate

    failed, base = _failed_candidate(state, failure_kind, failure_id)
    _, detection, project, _, _ = _candidate_context(state, base["id"])
    profile = detection["profile"]
    case = _CASES.get(profile)
    if case is None:
        raise WorkflowInputError("paired state-machine oracle is unavailable for this profile")
    selection = _read_state(state, "selection", base["selection_id"])
    if selection["adapter"]["capability_profile"] != case["capability"]:
        raise WorkflowInputError("adapter capability differs from fixed repair contract")
    if case.get("real_core"):
        from core import vexriscv_dual_admission as pin
        from core import vexriscv_dual_staged_validation as staged

        if (failure_kind != "validation" or project["frontend"] != "verilator"
                or project["top"] != "VexRiscv"
                or Path(project["source_root"]) != pin._CHECKOUT
                or project["source_hashes"] != [["VexRiscv.v", pin._SOURCE_SHA256]]
                or base["sha256"] != staged._CANDIDATE_SHA256
                or failed.get("oracle_id") != "vex-wishbone-split-image-v1"
                or not str(failed.get("reason", "")).startswith("Vex staged validation run failed:")):
            raise WorkflowInputError("state-machine repair requires pinned failed VexRiscv job")
        _vex_fault_asset(state, base)
        return failed, base, project, profile, case
    if project["top"] != "fixture_core":
        raise WorkflowInputError("paired state-machine oracle is unavailable for this profile")
    suffix = "vhd" if project["frontend"] == "ghdl" else "sv"
    from core import ahb_single_staged_validation as ahb
    from core import axi4lite_single_staged_validation as lite
    from core import simple_axi4_single_staged_validation as simple
    if profile == "ahblite-master32-single":
        pins = ahb._PINS[project["frontend"] == "ghdl"]
    elif profile == "axi4lite-master32-single":
        pins = {"source": lite._VHDL_CORE_SHA256 if suffix == "vhd" else lite._CORE_SHA256}
    else:
        pins = simple._FIXTURES[project["frontend"] == "ghdl"]
    if len(project["source_hashes"]) != 1 or project["source_hashes"][0][1] != pins["source"]:
        raise WorkflowInputError("state-machine repair requires the pinned selected fixture source")
    return failed, base, project, profile, case


def _tool_pins(frontends: tuple[str, ...] = ("verilator", "ghdl")) -> dict:
    pins = {}
    for frontend in frontends:
        executable = shutil.which(frontend)
        if executable is None:
            raise WorkflowInputError("paired state-machine frontend is unavailable")
        path = Path(executable).resolve(strict=True)
        pins[frontend] = {"path": str(path), "version": _tool_version(frontend),
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return pins


def repair_contract(*, state_dir: str | Path, failure_kind: str, failure_id: str) -> dict:
    state = _state_dir(state_dir)
    failed, base, project, profile, case = _case_context(state, failure_kind, failure_id)
    return {"schema_version": "wrapper-workflow-state-machine-contract/v1",
            "failure_id": failed["id"], "base_candidate_id": base["id"],
            "profile": profile, "capability_profile": case["capability"],
            "behavior": {key: value for key, value in case.items()
                         if key not in {"fixture", "adapter", "capability", "real_core"}},
            "required_frontends": ["verilator"] if case.get("real_core") else ["verilator", "ghdl"],
            "tools": _tool_pins(("verilator",) if case.get("real_core") else ("verilator", "ghdl")),
            "unknowns": (["other real cores", "reset and error behavior", "other topology and capability profiles"]
                         if case.get("real_core") else
                         ["real-core repair effect", "broader reset and error behavior",
                          "other topology and capability profiles"]),
            "qualification": "none; fixed real-core oracle and independent review required"
            if case.get("real_core") else "none; fixed paired oracles and independent review required"}


def read_state_machine_asset(*, state_dir: str | Path, failure_kind: str,
                             failure_id: str, start: int = 0, length: int = 8192) -> dict:
    """Read a bounded window of an admitted private failed endpoint."""
    if type(start) is not int or type(length) is not int or start < 0 or not 1 <= length <= 16384:
        raise WorkflowInputError("state-machine asset read window is invalid")
    state = _state_dir(state_dir)
    _, base, _, _, case = _case_context(state, failure_kind, failure_id)
    if not case.get("real_core"):
        raise WorkflowInputError("no private state-machine asset belongs to this failed fixture")
    path, digest = _vex_fault_asset(state, base)
    contents = path.read_text(encoding="utf-8")
    if start > len(contents):
        raise WorkflowInputError("state-machine asset read starts past the end")
    window = contents[start:start + length]
    return {"schema_version": "wrapper-workflow-state-machine-asset-read/v1",
            "path": _VEX_ENDPOINT, "sha256": digest, "size_bytes": path.stat().st_size,
            "start": start,
            "next": start + len(window), "complete": start + len(window) == len(contents),
            "text": window}


def _asset_dir(state: Path) -> Path:
    directory = state / "repair_assets"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.stat()
    if directory.is_symlink() or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise WorkflowInputError("repair asset directory must be owner-only")
    return directory


def _save_asset(state: Path, path: str, contents: bytes) -> tuple[str, str]:
    digest = hashlib.sha256(contents).hexdigest()
    relative = f"repair_assets/{digest}-{Path(path).name}"
    destination = state / relative
    try:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if _source(state, relative)[1] != digest:
            raise WorkflowInputError("existing repair asset differs")
    else:
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
    return relative, digest


def _allowed(case: dict) -> set[str]:
    if case.get("real_core"):
        return {_VEX_ENDPOINT}
    return {f"internal/{case['adapter']}.{suffix}" for suffix in ("sv", "vhd")} | {
        "templates/wrapper_sv.j2", "templates/wrapper_vhdl.j2"}


def propose_state_machine_patch(*, state_dir: str | Path, failure_kind: str,
                                failure_id: str, asset_edits: list[dict[str, str]],
                                behavior_contract: dict) -> dict:
    state = _state_dir(state_dir)
    failed, base, project, profile, case = _case_context(state, failure_kind, failure_id)
    expected = repair_contract(state_dir=state, failure_kind=failure_kind, failure_id=failure_id)
    if behavior_contract != expected:
        raise WorkflowInputError("proposed behavior differs from selected adapter capability")
    if (not isinstance(asset_edits, list) or not 1 <= len(asset_edits) <= 8 or
            len(str(asset_edits).encode()) > 65536 or
            any(not isinstance(row, dict) or set(row) != {"path", "old", "new"} or
                not all(isinstance(value, str) for value in row.values()) or
                row["path"] not in _allowed(case) or not row["old"] or
                row["old"] == row["new"] or
                max(len(row["old"].encode()), len(row["new"].encode())) > _MAX_EDIT
                for row in asset_edits)):
        raise WorkflowInputError("asset repair requires bounded edits to selected adapter or templates")
    grouped: dict[str, list[dict]] = {}
    for row in asset_edits:
        grouped.setdefault(row["path"], []).append(row)
    _asset_dir(state)
    assets = []
    for path, edits in sorted(grouped.items()):
        if case.get("real_core"):
            source, original_sha = _vex_fault_asset(state, base)
        else:
            source, original_sha = _source(ROOT, path)
        try:
            original = source.read_text(encoding="utf-8")
        except UnicodeError as exc:
            raise WorkflowInputError("repair asset is not UTF-8") from exc
        changed = original
        for row in edits:
            if changed.count(row["old"]) != 1:
                raise WorkflowInputError("asset patch old text must occur exactly once")
            changed = changed.replace(row["old"], row["new"], 1)
        guard_repair_surface(original, changed)
        contents = changed.encode("utf-8")
        if not 0 < len(contents) <= _MAX_ASSET or hashlib.sha256(contents).hexdigest() == original_sha:
            raise WorkflowInputError("asset patch is empty or exceeds byte limit")
        diff = "".join(difflib.unified_diff(original.splitlines(keepends=True),
                                            changed.splitlines(keepends=True),
                                            fromfile=f"base/{path}", tofile=f"proposal/{path}"))
        if len(diff.encode()) > 64 * 1024:
            raise WorkflowInputError("asset review diff exceeds byte limit")
        artifact, digest = _save_asset(state, path, contents)
        assets.append({"path": path, "base_sha256": original_sha, "artifact": artifact,
                       "sha256": digest, "size": len(contents), "diff": diff,
                       **({"base_artifact": base["endpoint_override_artifact"]}
                          if case.get("real_core") else {})})
    _case_context(state, failure_kind, failure_id)
    return _save_state(state, "state_machine_proposal", {
        "schema_version": "wrapper-workflow-state-machine-proposal/v1",
        "status": "pending", "failure_kind": failure_kind, "failure_id": failed["id"],
        "base_candidate_id": base["id"], "base_sha256": base["sha256"],
        "project_id": project["id"], "profile": profile,
        "effective_job_digest": project["effective_job_digest"],
        "source_revision": project["source_revision"],
        "behavior_contract": expected, "assets": assets,
        "scope": "private adapter/template assets; no checkout or canonical output edit",
    })


def _verify_proposal(state: Path, proposal: dict) -> tuple[dict, dict]:
    failed, base, project, profile, case = _case_context(
        state, proposal["failure_kind"], proposal["failure_id"])
    if (proposal.get("status") != "pending" or proposal["base_candidate_id"] != base["id"]
            or proposal["base_sha256"] != base["sha256"] or
            proposal["project_id"] != project["id"] or proposal["profile"] != profile or
            proposal["effective_job_digest"] != project["effective_job_digest"] or
            proposal["source_revision"] != project["source_revision"] or
            proposal["behavior_contract"] != repair_contract(
                state_dir=state, failure_kind=proposal["failure_kind"], failure_id=failed["id"])):
        raise WorkflowInputError("state-machine proposal lineage or contract differs")
    paths = set()
    for row in proposal["assets"]:
        if row["path"] in paths or row["path"] not in _allowed(case):
            raise WorkflowInputError("repair asset path is repeated or unsupported")
        paths.add(row["path"])
        if case.get("real_core"):
            base_asset, base_sha = _vex_fault_asset(state, base)
            if (row.get("base_artifact") != base["endpoint_override_artifact"]
                    or base_asset != state / row["base_artifact"]
                    or row["base_sha256"] != base_sha):
                raise WorkflowInputError("private real-core repair input changed")
        elif _source(ROOT, row["path"])[1] != row["base_sha256"]:
            raise WorkflowInputError("production repair input changed")
        artifact, digest = _source(state, row["artifact"])
        if digest != row["sha256"] or artifact.stat().st_size != row["size"]:
            raise WorkflowInputError("private repair asset changed")
    return project, case


def _oracle(profile: str):
    if profile == "ahblite-master32-single":
        from core import ahb_single_staged_validation as module
        return module.validate_staged_ahb_single, module._PINS
    if profile == "simple-axi4-single":
        from core import simple_axi4_single_staged_validation as module
        return module.validate_staged_simple_axi4_single, module._FIXTURES
    from core import axi4lite_single_staged_validation as module
    pins = {
        False: {"source": module._CORE_SHA256, "candidate": module._CANDIDATE_SHA256},
        True: {"source": module._VHDL_CORE_SHA256, "candidate": module._VHDL_CANDIDATE_SHA256},
    }
    return module.validate_staged_axi4lite_single, pins


def _vex_oracle_result(candidate: Path, build_root: Path, *, endpoint: Path,
                       endpoint_sha256: str, candidate_sha256: str) -> tuple[dict | None, str, str | None, list[dict]]:
    from core import vexriscv_dual_staged_validation as staged

    try:
        verdict = staged.validate_staged_vexriscv_dual(
            candidate, build_root, candidate_sha256=candidate_sha256,
            endpoint_path=endpoint, endpoint_sha256=endpoint_sha256)
        status, reason = ("pass", None) if verdict.get("status") == "pass" else (
            "failed", str(verdict.get("reason", "fixed oracle did not pass"))[-2048:])
    except (OSError, RuntimeError, ValueError) as exc:
        verdict, status, reason = None, "failed", str(exc)[-2048:]
    logs = []
    if build_root.exists():
        for log in sorted(build_root.rglob("*")):
            if log.is_file() and log.suffix in {".stdout", ".stderr", ".argv", ".time", ".json"}:
                raw = log.read_bytes()
                logs.append({"path": str(log.relative_to(build_root)),
                             "sha256": hashlib.sha256(raw).hexdigest(),
                             "tail": raw[-1024:].decode("utf-8", errors="replace")})
                if len(logs) == 16:
                    break
    return verdict, status, reason, logs


def _validate_vex_state_machine_patch(state: Path, proposal: dict, project: dict) -> dict:
    """Replay the real failed endpoint, then compare fixed control and repair."""
    from core import vexriscv_dual_staged_validation as staged

    base = _read_state(state, "candidate", proposal["base_candidate_id"])
    failed_endpoint, fault_sha = _vex_fault_asset(state, base)
    if len(proposal["assets"]) != 1 or proposal["assets"][0]["path"] != _VEX_ENDPOINT:
        raise WorkflowInputError("real-core proposal must repair one endpoint asset")
    asset = proposal["assets"][0]
    repaired_endpoint, repaired_sha = _source(state, asset["artifact"])
    candidate = state / base["artifact"]
    with tempfile.TemporaryDirectory(prefix="wrapper-workflow-vex-state-machine-", dir=state.parent) as scratch:
        root = Path(scratch)
        worktree = root / "worktree"
        worktree.mkdir(mode=0o700)
        staged_candidate = _worktree_copy(worktree, "candidate", candidate, base["sha256"])
        staged_failed = _worktree_copy(worktree, "failed-endpoint", failed_endpoint, fault_sha)
        staged_control = _worktree_copy(worktree, "control-endpoint", staged._ENDPOINT,
                                        staged._ENDPOINT_SHA256)
        staged_repaired = _worktree_copy(worktree, "proposed-endpoint", repaired_endpoint,
                                         repaired_sha)
        replay_verdict, replay_status, replay_reason, replay_logs = _vex_oracle_result(
            staged_candidate, root / "failed-base-replay", endpoint=staged_failed,
            endpoint_sha256=fault_sha, candidate_sha256=base["sha256"])
        control_verdict, control_status, control_reason, control_logs = _vex_oracle_result(
            staged_candidate, root / "known-good-control", endpoint=staged_control,
            endpoint_sha256=staged._ENDPOINT_SHA256, candidate_sha256=base["sha256"])
        repaired_verdict, repaired_status, repaired_reason, repaired_logs = _vex_oracle_result(
            staged_candidate, root / "proposed-endpoint", endpoint=staged_repaired,
            endpoint_sha256=repaired_sha, candidate_sha256=base["sha256"])
        scratch_bytes = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
    _verify_proposal(state, proposal)
    # This curated repair may establish only restoration of the exact pinned
    # endpoint. An alternate passing design needs a separate capability matrix.
    restored = repaired_sha == staged._ENDPOINT_SHA256
    runtime_failed = replay_status == "failed" and any(
        log["path"] == "run.argv" for log in replay_logs)
    status = ("validated" if runtime_failed and control_status == "pass"
              and repaired_status == "pass" and restored else "unresolved"
              if control_status == "pass" and repaired_status == "pass" else "rejected")
    replay = {"frontend": "verilator", "status": replay_status, "reason": replay_reason,
              "candidate_sha256": base["sha256"], "adapter_sha256": fault_sha,
              "verdict": replay_verdict, "logs": replay_logs}
    controls = [{"frontend": "verilator", "status": control_status,
                 "reason": control_reason, "candidate_sha256": base["sha256"],
                 "adapter_sha256": staged._ENDPOINT_SHA256,
                 "verdict": control_verdict, "logs": control_logs}]
    matrix = [{"frontend": "verilator", "status": repaired_status,
               "reason": repaired_reason, "source_sha256": project["source_hashes"][0][1],
               "candidate_sha256": base["sha256"], "adapter_sha256": repaired_sha,
               "patched_assets": [_VEX_ENDPOINT], "candidate_origin": "failed_base",
               "reused_control": False, "verdict": repaired_verdict, "logs": repaired_logs}]
    return {"status": status, "proposal_id": proposal["id"],
            "profile": proposal["profile"], "failed_base_replay": replay,
            "controls": controls, "matrix": matrix, "scratch_bytes": scratch_bytes,
            "attribution": "same_failed_candidate" if runtime_failed else "failure_not_reproduced",
            "restored_pinned_endpoint": restored,
            "qualification": "one pinned real-core fixture; independent review required"
            if status == "validated" else "none"}


def validate_state_machine_patch(*, state_dir: str | Path, proposal_id: str) -> dict:
    state = _state_dir(state_dir)
    proposal = _read_state(state, "state_machine_proposal", proposal_id)
    project, case = _verify_proposal(state, proposal)
    if case.get("real_core"):
        return _run_once(state, "state_machine_validation", proposal_id,
                         lambda: _validate_vex_state_machine_patch(state, proposal, project))
    oracle, pins = _oracle(proposal["profile"])
    asset_map = {row["path"]: row for row in proposal["assets"]}

    def work() -> dict:
        matrix = []
        controls = []
        with tempfile.TemporaryDirectory(prefix="wrapper-workflow-state-machine-", dir=state.parent) as scratch:
            root = Path(scratch)
            selected_vhdl = project["frontend"] == "ghdl"
            selected_suffix = "vhd" if selected_vhdl else "sv"
            selected_source = ROOT / "core/fixtures" / f"{case['fixture']}.{selected_suffix}"
            base = _read_state(state, "candidate", proposal["base_candidate_id"])
            try:
                replay_verdict = oracle(
                    state / base["artifact"], root / "failed-base-replay",
                    is_vhdl=selected_vhdl, source_files=(selected_source,),
                    candidate_sha256=base["sha256"])
                replay_status, replay_reason = ("pass", None) if replay_verdict.get("status") == "pass" else (
                    "failed", str(replay_verdict.get("reason", "fixed oracle did not pass"))[-2048:])
            except (OSError, RuntimeError, ValueError) as exc:
                replay_verdict, replay_status, replay_reason = None, "failed", str(exc)[-2048:]
            replay = {"frontend": project["frontend"], "status": replay_status,
                      "reason": replay_reason, "candidate_sha256": base["sha256"],
                      "verdict": replay_verdict}
            for is_vhdl in (False, True):
                suffix = "vhd" if is_vhdl else "sv"
                frontend = "ghdl" if is_vhdl else "verilator"
                source = ROOT / "core/fixtures" / f"{case['fixture']}.{suffix}"
                if _source(ROOT, str(source.relative_to(ROOT)))[1] != pins[is_vhdl]["source"]:
                    raise WorkflowInputError("paired fixed source fixture changed")
                template_path = f"templates/wrapper_{'vhdl' if is_vhdl else 'sv'}.j2"
                template_asset = asset_map.get(template_path)
                template_dir = None
                if template_asset:
                    template_dir = root / f"template-{suffix}"
                    template_dir.mkdir(mode=0o700)
                    (template_dir / Path(template_path).name).write_bytes(
                        (state / template_asset["artifact"]).read_bytes())
                adapter_path = f"internal/{case['adapter']}.{suffix}"
                adapter_asset = asset_map.get(adapter_path)
                adapter = state / adapter_asset["artifact"] if adapter_asset else ROOT / adapter_path
                adapter_sha = adapter_asset["sha256"] if adapter_asset else None
                bindings = [{"core_port": name,
                             "wrapper_signal": _TIMING.get(name, (name, "identity"))[0],
                             "operation": _TIMING.get(name, (name, "identity"))[1]}
                            for name in _PROFILES[proposal["profile"]]]
                render_project = {"frontend": frontend, "verilog_params": {},
                                  "vhdl_generics": {}, "source_hashes": [["fixture", pins[is_vhdl]["source"]]],
                                  "top": "fixture_core"}
                control_candidate = _render_profile(
                    source.read_text(encoding="utf-8"), render_project,
                    proposal["profile"], bindings, _REQUEST_PATH_COUNTS[proposal["profile"]],
                    root / f"control-render-{suffix}")
                if hashlib.sha256(control_candidate.read_bytes()).hexdigest() != pins[is_vhdl]["candidate"]:
                    raise WorkflowInputError("known-good paired candidate no longer reproduces")
                try:
                    control_verdict = oracle(
                        control_candidate, root / f"control-oracle-{suffix}",
                        is_vhdl=is_vhdl, source_files=(source,))
                    control_status, control_reason = ("pass", None) if control_verdict.get("status") == "pass" else (
                        "failed", str(control_verdict.get("reason", "fixed control did not pass"))[-2048:])
                except (OSError, RuntimeError, ValueError) as exc:
                    control_verdict, control_status, control_reason = None, "failed", str(exc)[-2048:]
                controls.append({"frontend": frontend, "status": control_status,
                                 "reason": control_reason, "candidate_sha256": pins[is_vhdl]["candidate"],
                                 "verdict": control_verdict})
                selected = frontend == project["frontend"]
                if selected and template_asset is None:
                    base = _read_state(state, "candidate", proposal["base_candidate_id"])
                    rendered = state / base["artifact"]
                    candidate_sha = base["sha256"]
                else:
                    rendered = _render_profile(source.read_text(encoding="utf-8"), render_project,
                                               proposal["profile"], bindings,
                                               _REQUEST_PATH_COUNTS[proposal["profile"]],
                                               root / f"render-{suffix}", template_dir=template_dir)
                    candidate_sha = hashlib.sha256(rendered.read_bytes()).hexdigest()
                if not selected and not template_asset and candidate_sha != pins[is_vhdl]["candidate"]:
                    raise WorkflowInputError("unmodified paired candidate no longer reproduces")
                validation_root = root / f"oracle-{suffix}"
                reused_control = not selected and template_asset is None and adapter_asset is None
                if reused_control:
                    verdict, status, reason = control_verdict, control_status, control_reason
                else:
                    try:
                        verdict = oracle(rendered, validation_root, is_vhdl=is_vhdl,
                                         source_files=(source,), candidate_sha256=candidate_sha,
                                         adapter_path=adapter, adapter_sha256=adapter_sha)
                        status, reason = ("pass", None) if verdict.get("status") == "pass" else (
                            "failed", str(verdict.get("reason", "fixed oracle did not pass"))[-2048:])
                    except (OSError, RuntimeError, ValueError) as exc:
                        verdict, status, reason = None, "failed", str(exc)[-2048:]
                logs = []
                if validation_root.exists():
                    for log in sorted(validation_root.rglob("*")):
                        if log.is_file() and log.suffix in {".stdout", ".stderr", ".argv", ".json"}:
                            raw = log.read_bytes()
                            logs.append({"path": str(log.relative_to(validation_root)),
                                         "sha256": hashlib.sha256(raw).hexdigest(),
                                         "tail": raw[-1024:].decode("utf-8", errors="replace")})
                            if len(logs) == 16:
                                break
                matrix.append({"frontend": frontend, "status": status, "reason": reason,
                               "source_sha256": pins[is_vhdl]["source"],
                               "candidate_sha256": candidate_sha,
                               "adapter_sha256": adapter_sha or _source(ROOT, adapter_path)[1],
                               "template_sha256": template_asset["sha256"] if template_asset
                               else _source(ROOT, template_path)[1],
                               "patched_assets": [name for name in (template_path, adapter_path)
                                                  if name in asset_map],
                               "candidate_origin": "failed_base" if selected and not template_asset
                               else "isolated_rerender",
                               "reused_control": reused_control,
                               "verdict": verdict, "logs": logs})
            scratch_bytes = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
        _verify_proposal(state, proposal)
        passed = all(row["status"] == "pass" for row in (*controls, *matrix))
        selected_template = f"templates/wrapper_{'vhdl' if selected_vhdl else 'sv'}.j2"
        rebased = (selected_template in asset_map and
                   base["sha256"] != pins[selected_vhdl]["candidate"])
        status = ("rejected" if not passed else "unresolved" if replay_status != "failed"
                  else "validated_rebased" if rebased else "validated")
        return {"status": status, "proposal_id": proposal_id,
                "profile": proposal["profile"], "failed_base_replay": replay,
                "controls": controls, "matrix": matrix, "scratch_bytes": scratch_bytes,
                "attribution": "template_rebase_unproved" if rebased else
                "same_failed_candidate" if replay_status == "failed" else "failure_not_reproduced",
                "qualification": "paired fixed fixtures only; independent review required"
                if status == "validated" else "none"}

    return _run_once(state, "state_machine_validation", proposal_id, work)


def compare_state_machine_candidates(*, state_dir: str | Path, proposal_id: str,
                                     validation_id: str) -> dict:
    state = _state_dir(state_dir)
    proposal = _read_state(state, "state_machine_proposal", proposal_id)
    result = _read_state(state, "state_machine_validation", validation_id)
    if proposal.get("status") != "pending" or result.get("proposal_id") != proposal_id:
        raise WorkflowInputError("paired repair result does not belong to proposal")
    original = _read_state(state, proposal["failure_kind"], proposal["failure_id"])
    return _save_state(state, "state_machine_comparison", {
        "schema_version": "wrapper-workflow-state-machine-comparison/v1",
        "status": "improved" if result["status"] == "validated" else "unresolved",
        "proposal_id": proposal_id, "validation_id": validation_id,
        "original_result_id": original["id"], "original_status": original["status"],
        "original_candidate_sha256": proposal["base_sha256"],
        "paired_candidates": [{"frontend": row["frontend"],
                               "candidate_sha256": row["candidate_sha256"],
                               "adapter_sha256": row["adapter_sha256"],
                               "status": row["status"]} for row in result.get("matrix", [])],
        "qualification": "none; comparison is not production promotion",
    })
