"""Neutral Wrapper input projection over the shared configuration contract.

This is a pure projection increment for WRAP-02/CFG-02: load one authored
core document, resolve it through the shared neutral resolver, and return the
immutable ``EffectiveJob`` plus a detached Wrapper-facing projection. The
projection carries the resolved execution policy with its job digest so a
future consumer can bind timeout, program and backend choices to the same
source selection. The legacy flat ``files``/``sim_files`` shape is rejected by ``load_core`` rather
than fallen back to. Generation still reads the flat shape; the opt-in
existing-wrapper validation route consumes the neutral job. Nothing here invents legacy ``work_library`` or
interface/connections fields, and defines stay distinct from flags until the
final frontend argv capture.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from processor_ci_configuration_contracts import (
    ContractError,
    EffectiveJob,
    load_core,
    resolve_job,
)


def wrapper_validation_stage(config_path: Path) -> str:
    """Prefer the authored Wrapper stage without changing older neutral jobs."""
    document = json.loads(config_path.read_bytes())
    if not isinstance(document, dict):
        raise ContractError("type", "$", "expected a JSON object")
    source_sets = document.get("source_sets")
    if not isinstance(source_sets, dict):
        raise ContractError("type", "$.source_sets", "expected a JSON object")
    stages = source_sets.get("stages", {})
    if not isinstance(stages, dict):
        raise ContractError("type", "$.source_sets.stages", "expected a JSON object")
    return "wrapper_validation" if "wrapper_validation" in stages else "validation"


def resolve_wrapper_inputs(
    config_path: Path,
    *,
    stage: str,
    source_root: Path,
    source_revision: str,
    catalog: Mapping[str, Any] | None,
    defaults: Mapping[str, Any],
    frontend: str,
    frontend_version: str,
    execution: Mapping[str, Any] | None = None,
) -> tuple[EffectiveJob, dict[str, Any]]:
    """Resolve one authored core document into neutral Wrapper inputs.

    Returns the shared immutable ``EffectiveJob`` and a detached projection
    holding exactly the Wrapper-facing keys. Authored source order and
    explicit library pairings are preserved. ``ContractError`` from the
    shared resolver propagates unchanged; source, config, catalog and
    defaults are never mutated.
    """
    try:
        document = json.loads(config_path.read_bytes())
    except OSError as exc:
        raise ContractError("unavailable", "$.config",
                            f"cannot read core config: {exc}") from exc
    except ValueError as exc:
        raise ContractError("invalid_json", "$",
                            f"core config is not valid JSON: {exc}") from exc
    if not isinstance(document, dict):
        raise ContractError("type", "$", "expected a JSON object")

    core = load_core(document, config_key=config_path.stem)
    request: dict[str, Any] = {
        "frontend": frontend,
        "frontend_version": frontend_version,
    }
    if execution is not None:
        request["execution"] = execution
    job = resolve_job(
        core,
        stage=stage,
        source_revision=source_revision,
        source_root=source_root,
        catalog=catalog,
        defaults=defaults,
        request=request,
        consumer="wrapper",
    )

    raw = job.raw
    libraries = raw.get("vhdl_libraries") or {}
    tool_options = raw.get("tool_options") or {}
    design = raw["design"]
    # Keep the resolved order: only VHDL paths whose resolved library entry
    # is non-null travel as {file, library} records; every other path stays
    # a plain string. No library value is invented for bare paths.
    files = [
        {"file": path, "library": libraries[path]}
        if libraries.get(path) is not None else path
        for path in raw["rtl_files"]
    ]
    projection = {
        "files": files,
        "include_dirs": raw["include_dirs"],
        "top_module": raw["top"],
        "source_files": raw.get("source_files"),
        "selected_values": design["selected_values"],
        "verilog_params": design["verilog_params"],
        "vhdl_generics": design["vhdl_generics"],
        "generator_inputs": design["generator_inputs"],
        "defines": tool_options.get("defines", []),
        "flags": tool_options.get("flags", []),
        "vhdl_libraries": libraries,
        "source_list_digest": raw["source_list_digest"],
        "core_digest": raw["core_digest"],
        "effective_job_digest": job.digest,
        "source_revision": raw["source_revision"],
        "stage": raw["stage"],
        "frontend": raw["frontend"],
        "frontend_version": raw["frontend_version"],
        "execution": raw["execution"],
    }
    if "integration_wrapper_vhdl_generics" in raw:
        # A detached copy keeps callers from changing the effective job or
        # its provenance through the Wrapper-facing projection.
        projection["integration_wrapper_vhdl_generics"] = dict(
            raw["integration_wrapper_vhdl_generics"])
        projection["integration_wrapper_vhdl_generics_provenance"] = dict(
            raw["provenance"]["integration.wrapper.vhdl_generics"])
    return job, projection
