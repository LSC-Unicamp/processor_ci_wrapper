"""Exact named-adapter and pinned direct binding and private rendering."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile
from pathlib import Path

from core.axi4lite_dual_selected_observation import _EXPECTED as LITE_DUAL_EXPECTED
from core.axi4lite_selected_observation import _EXPECTED as LITE_SINGLE_EXPECTED
from core.axi_vhdl_scalar_operations import admit_selected_vhdl_axi_scalars
from core.make_wrapper import AHB_SINGLE_PORTS, generate_instance, generate_instance_vhdl, generate_wrapper
from core.simple_axi4_dual_selected_observation import _EXPECTED as AXI_DUAL_EXPECTED
from core.simple_axi4_selected_observation import _EXPECTED as AXI_SINGLE_EXPECTED
from core.workflow.initial import (
    ROOT, WorkflowInputError, _check_project, _read_state, _save_state,
    _source, _state_dir, list_adapters, _REQUEST_PATH_COUNTS,
)


_PROFILES = {
    "axi4lite-master32-single": LITE_SINGLE_EXPECTED,
    "axi4lite-master32-dual": LITE_DUAL_EXPECTED,
    "simple-axi4-single": AXI_SINGLE_EXPECTED,
    "simple-axi4-dual": AXI_DUAL_EXPECTED,
    "ahblite-master32-single": AHB_SINGLE_PORTS,
}
_TIMING = {"clk_i": ("clk_core", "identity"),
           "rst_ni": ("rst_core", "invert")}
_MAX_CANDIDATE = 2 * 1024 * 1024


def _selection_context(state: Path, selection_id: str) -> tuple[dict, dict, dict, dict]:
    selection = _read_state(state, "selection", selection_id)
    detection = _read_state(state, "detection", selection["detection_id"])
    interface = _read_state(state, "interface", detection["interface_id"])
    project = _read_state(state, "project", detection["project_id"])
    if (selection["status"] != "selected_for_binding"
            or detection["status"] != "identified"
            or detection.get("request_path_count") != _REQUEST_PATH_COUNTS.get(detection["profile"])
            or detection.get("second_request_path") != (
                detection.get("request_path_count") == 2)
            or detection.get("second_memory_define") != (
                detection.get("request_path_count") == 2 and project["frontend"] == "verilator")
            or interface["project_id"] != project["id"]
            or selection["adapter"] not in list_adapters(
                state_dir=state, detection_id=detection["id"])["adapters"]):
        raise WorkflowInputError("selected adapter or evidence is no longer admitted")
    _check_project(project)
    return selection, detection, interface, project


def _exact_bindings(detection: dict, interface: dict, project: dict) -> list[dict]:
    if detection['profile'] == 'picorv32-wishbone-master32':
        from core.workflow.direct import pico_bindings
        return pico_bindings(project, interface)
    if detection['profile'] == 'vexriscv-wishbone-dual':
        from core.workflow.direct import vex_bindings
        return vex_bindings(project, interface)
    expected = _PROFILES.get(detection["profile"])
    if expected is None:
        raise WorkflowInputError("binding is not implemented for this detected profile")
    if interface["status"] != "ok" or not isinstance(interface.get("interface"), dict):
        raise WorkflowInputError("selected top has no accepted port observation")
    ports = interface["interface"]["ports"]
    observed = {row["name"].casefold(): row for row in ports}
    canonical = {name.casefold(): (name, shape) for name, shape in expected.items()}
    if len(ports) != len(observed) or set(observed) != set(canonical):
        raise WorkflowInputError("observed top does not have the exact selected adapter endpoints")
    bindings = []
    for folded, row in observed.items():
        name, (direction, width) = canonical[folded]
        if row["direction"] != direction or row["width"] != width:
            raise WorkflowInputError(f"selected port shape differs: {row['name']}")
        signal, operation = _TIMING.get(name, (name, "identity"))
        bindings.append({"core_port": row["name"], "wrapper_signal": signal,
                         "operation": operation})
    return bindings


def propose_connections(*, state_dir: str | Path, selection_id: str,
                        connections: list[dict[str, str]] | None = None) -> dict:
    """Admit one complete exact named or pinned direct binding.

    A client can submit a full proposal or request the deterministic exact
    proposal. Other expressions and omitted endpoints are rejected.
    """
    state = _state_dir(state_dir)
    selection, detection, interface, project = _selection_context(state, selection_id)
    expected = _exact_bindings(detection, interface, project)
    if connections is not None:
        if (not isinstance(connections, list) or len(connections) != len(expected)
                or any(not isinstance(row, dict)
                       or set(row) != {"core_port", "wrapper_signal", "operation"}
                       or any(not isinstance(value, str) for value in row.values())
                       for row in connections)):
            raise WorkflowInputError("connections must cover every selected port with typed fields")
        by_port = {row["core_port"].casefold(): row for row in connections}
        if len(by_port) != len(connections) or any(
                by_port.get(row["core_port"].casefold()) != row for row in expected):
            raise WorkflowInputError("connections differ from the exact selected binding")
    _check_project(project)
    return _save_state(state, "binding", {
        "schema_version": "wrapper-workflow-binding/v1", "status": "admitted_for_render",
        "project_id": project["id"], "selection_id": selection_id,
        "interface_id": interface["id"], "connections": expected,
        "request_path_count": detection["request_path_count"],
        "scope": ("pinned_direct_wishbone" if detection['profile'] in {
            'picorv32-wishbone-master32', 'vexriscv-wishbone-dual'}
                  else "exact_named_adapter_endpoints_only"),
    })


def _render_profile(code: str, project: dict, profile: str, bindings: list[dict],
                    request_path_count: int,
                    output_dir: Path, *, template_dir: Path | None = None) -> Path:
    is_vhdl = project["frontend"] == "ghdl"
    if project["verilog_params"] or project["vhdl_generics"]:
        raise WorkflowInputError("parameterized rendering is outside this first binding slice")
    if len(project["source_hashes"]) != 1:
        raise WorkflowInputError("rendering requires one selected source file")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", project["top"]):
        raise WorkflowInputError("selected top is not a simple HDL identifier")
    family = ("AXI-Lite" if profile.startswith("axi4lite-") else
              "AXI" if profile.startswith("simple-axi4-") else "AHB")
    dual = request_path_count == 2
    if dual != profile.endswith("-dual"):
        raise WorkflowInputError("selected request path count differs from admitted profile")
    mapping = {row["wrapper_signal"]: row["wrapper_signal"] for row in bindings
               if row["core_port"].casefold() not in _TIMING}
    options = {
        "axi4lite_core_feedback": family == "AXI-Lite",
        "axi4_core_feedback": family == "AXI",
        "ahb_single_selected": family == "AHB",
        "axi4lite_single_complete": profile == "axi4lite-master32-single",
        "axi4lite_dual_complete": profile == "axi4lite-master32-dual",
        "simple_axi4_single_complete": profile == "simple-axi4-single",
        "simple_axi4_dual_complete": profile == "simple-axi4-dual",
    }
    if is_vhdl:
        instance, assignments, declarations, components, clauses = generate_instance_vhdl(
            code, dict(mapping), second_memory=dual, instance_name="u_processor",
            use_adapter=True, **options)
        if family in {"AXI-Lite", "AXI"}:
            admit_selected_vhdl_axi_scalars(instance)
        payload = (instance, assignments, declarations, components, clauses)
    else:
        instance, assignments, declarations = generate_instance(
            code, dict(mapping), second_memory=dual, instance_name="Processor",
            use_adapter=True, **options)
        if family == "AHB":
            for port in ("HRDATA", "HREADY", "HRESP"):
                replaced, count = re.subn(rf"(\.{port}\s*\()0(\))",
                                          rf"\g<1>{port}\g<2>", instance)
                if count != 1:
                    raise WorkflowInputError(f"AHB feedback binding changed: {port}")
                instance = replaced
        payload = instance
    for row in bindings:
        name, signal, operation = (row["core_port"], row["wrapper_signal"], row["operation"])
        expression = ("not\\s+rst_core" if is_vhdl else "~rst_core") if operation == "invert" else re.escape(signal)
        pattern = (rf"\b{re.escape(name)}\s*=>\s*{expression}\s*(?:,|$)" if is_vhdl else
                   rf"\.{re.escape(name)}\s*\(\s*{expression}\s*\)")
        if len(re.findall(pattern, instance, re.IGNORECASE | re.MULTILINE)) != 1:
            raise WorkflowInputError(f"rendered binding differs from admitted endpoint: {name}")
    if assignments or declarations:
        raise WorkflowInputError("selected named adapter produced unexpected extra expressions")
    wrapper_options = ({"decoupled_write_opt_in": True,
                        **({"axi4lite_single_alignment_guard": True} if not dual else {})}
                       if family == "AXI-Lite" else
                       {"accepted_handshake_opt_in": True,
                        **({"simple_axi4_single_alignment_guard": True} if not dual else {})}
                       if family == "AXI" else
                       {"ahb_single_opt_in": True, "ahb_single_only_runtime_guard": True})
    generate_wrapper(project["top"], payload, family, dual, str(output_dir),
                     assignments, declarations, is_vhdl=is_vhdl,
                     template_dir=template_dir, **wrapper_options)
    return output_dir / (project["top"] + (".vhd" if is_vhdl else ".sv"))


def render_wrapper(*, state_dir: str | Path, binding_id: str) -> dict:
    """Save an immutable private candidate; compilation is a later operation."""
    state = _state_dir(state_dir)
    binding = _read_state(state, "binding", binding_id)
    selection, detection, interface, project = _selection_context(state, binding["selection_id"])
    if (binding["status"] != "admitted_for_render" or binding["project_id"] != project["id"]
            or binding["interface_id"] != interface["id"]
            or binding.get("request_path_count") != detection["request_path_count"]
            or binding["connections"] != _exact_bindings(detection, interface, project)):
        raise WorkflowInputError("binding record is stale or differs from admitted endpoints")
    relative, _ = project["source_hashes"][0]
    source, _ = _source(Path(project["source_root"]), relative)
    suffix = ".vhd" if project["frontend"] == "ghdl" else ".sv"
    if source.suffix.lower() not in ({".vhd", ".vhdl"} if suffix == ".vhd" else {".sv", ".v"}):
        raise WorkflowInputError("selected source language differs from the frontend")
    template = "templates/wrapper_vhdl.j2" if suffix == ".vhd" else "templates/wrapper_sv.j2"
    profile = detection['profile']
    direct_pico = profile == 'picorv32-wishbone-master32'
    direct_vex = profile == 'vexriscv-wishbone-dual'
    inputs = [template, "core/generation/make_wrapper.py", "core/generation/bus_defines.py"]
    if direct_pico:
        inputs += ['core/workflow/direct.py', 'core/generation/checked_sv_instance.py',
                   'core/contracts/interface_plan.py']
    elif direct_vex:
        inputs += ['core/workflow/direct.py', 'core/vexriscv_dual_selected_renderer.py',
                   'core/vexriscv_dual_direct_plan.py',
                   'internal/vexriscv_wb_word30_endpoint.sv',
                   'core/data/p2a-vex-top-observation-2026-12-14.json']
    elif selection["adapter"]["source"]:
        inputs.append(selection["adapter"]["source"])
    renderer_hashes = [[name, _source(ROOT, name)[1]] for name in inputs]
    try:
        code = source.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise WorkflowInputError("selected source is not UTF-8") from exc
    with tempfile.TemporaryDirectory(prefix="wrapper-workflow-render-", dir=state.parent) as scratch:
        if direct_pico:
            from core.workflow.direct import render_pico
            candidate = render_pico(source, Path(scratch))
        elif direct_vex:
            from core.workflow.direct import render_vex
            candidate = render_vex(
                Path(scratch), source_sha256=(project['source_hashes'][0][1]
                                            if project.get('discovery_report_path') else None))
        else:
            candidate = _render_profile(code, project, profile,
                                        binding["connections"],
                                        binding["request_path_count"], Path(scratch))
        try:
            info = candidate.stat()
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _MAX_CANDIDATE:
                raise WorkflowInputError("rendered candidate is not a bounded regular file")
            contents = candidate.read_bytes()
        except OSError as exc:
            raise WorkflowInputError("rendered candidate is unavailable") from exc
    has_data_path = (b"data_mem_cyc" in contents and b"data_mem_ack" in contents
                     if direct_vex or suffix == ".vhd" else
                     b"`define ENABLE_SECOND_MEMORY" in contents)
    if has_data_path != detection["second_request_path"]:
        raise WorkflowInputError("rendered second request path differs from selected top")
    _check_project(project)
    if any(_source(ROOT, name)[1] != digest for name, digest in renderer_hashes):
        raise WorkflowInputError("renderer or adapter source changed during rendering")
    digest = hashlib.sha256(contents).hexdigest()
    artifacts = state / "artifacts"
    artifacts.mkdir(mode=0o700, exist_ok=True)
    artifact_info = artifacts.stat()
    if (artifacts.is_symlink() or not stat.S_ISDIR(artifact_info.st_mode)
            or artifact_info.st_uid != os.getuid() or artifact_info.st_mode & 0o077):
        raise WorkflowInputError("candidate artifact directory must be owner-only")
    name = f"{digest}{suffix}"
    destination = artifacts / name
    try:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if _source(state, f"artifacts/{name}")[1] != digest:
            raise WorkflowInputError("existing candidate artifact differs")
    else:
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
    return _save_state(state, "candidate", {
        "schema_version": "wrapper-workflow-candidate/v1",
        "status": "rendered_unvalidated", "project_id": project["id"],
        "binding_id": binding_id, "selection_id": selection["id"],
        "request_path_count": detection["request_path_count"],
        "second_request_path": detection["second_request_path"],
        "second_memory_define": detection["second_memory_define"],
        "artifact": f"artifacts/{name}", "sha256": digest, "size": len(contents),
        "renderer_hashes": renderer_hashes,
        "qualification": "none; compile and behavioral validation remain required",
    })
