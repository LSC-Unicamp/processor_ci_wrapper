"""Opt-in model-free validation inputs from a shared neutral EffectiveJob.

The legacy flat route never calls this module. The small policy vocabulary is
Wrapper-local: unsupported neutral execution fields fail before HDL work.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from processor_ci_configuration_contracts import EffectiveJob


_POLICY_KEYS = frozenset({
    "backend", "timeout_seconds", "program_image", "data_program_image",
    "simulation_cycles", "second_memory", "simulation_mode",
    "vhdl_standard", "vhdl_work_library", "frontend",
})


def _regular_file(path: Path, label: str) -> tuple[str, str]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be an existing regular file: {path}")
    return str(path.resolve(strict=True)), hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot_include_dirs(directories: list[str]) -> dict[str, int | str]:
    """Pin the complete regular-file set of selected include directories."""
    files: dict[str, str] = {}
    for directory in directories:
        candidate = Path(directory)
        if candidate.is_symlink() or not candidate.is_dir():
            raise ValueError(f"neutral include directory is unavailable: {candidate}")
        for child in sorted(candidate.rglob("*")):
            if child.is_symlink():
                raise ValueError(f"neutral include tree contains a symlink: {child}")
            if child.is_file():
                path, sha = _regular_file(child, "neutral include file")
                files[path] = sha
    entries = [{"path": path, "sha256": files[path]} for path in sorted(files)]
    digest = hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()
    return {"file_count": len(entries), "sha256": digest}


def plan_neutral_validation(
    job: EffectiveJob, *, source_root: Path, wrapper: Path,
    prepared_ibex_files: list[str] | None = None,
) -> tuple[dict, dict]:
    """Return existing --validate inputs and a source-bound neutral receipt.

    This resolves no source or policy itself; the shared resolver must have
    produced the job. Caller verifies the source checkout revision and tool
    version before calling. The existing validator rechecks all pinned bytes
    on both sides of its subprocesses.
    """
    if not isinstance(job, EffectiveJob):
        raise TypeError("neutral validation requires an EffectiveJob")
    raw = job.raw
    if raw.get("consumer") != "wrapper" or raw.get("stage") not in {"validation", "wrapper_validation"}:
        raise ValueError("neutral validation requires a Wrapper validation-stage job")
    suffix = wrapper.suffix.lower()
    backend = "ghdl" if suffix in {".vhd", ".vhdl"} else "verilator" if suffix == ".sv" else None
    if backend is None or raw.get("frontend") != backend:
        raise ValueError("neutral frontend must match the wrapper HDL language")
    declared_policy = raw["execution"]
    if not isinstance(declared_policy, dict) or set(declared_policy) - _POLICY_KEYS:
        raise ValueError("unsupported neutral Wrapper execution policy field")
    frontend_policy = declared_policy.get("frontend", {})
    if not isinstance(frontend_policy, dict) or set(frontend_policy) - (_POLICY_KEYS - {"frontend"}):
        raise ValueError("unsupported neutral frontend execution policy field")
    if set(frontend_policy) & (set(declared_policy) - {"frontend"}):
        raise ValueError("neutral frontend and common execution policy conflict")
    policy = {key: value for key, value in declared_policy.items() if key != "frontend"} | frontend_policy
    if policy.get("backend") != backend:
        raise ValueError("neutral backend must match the resolved frontend")
    timeout = policy.get("timeout_seconds")
    cycles = policy.get("simulation_cycles", 4000)
    if type(timeout) is not int or timeout <= 0 or type(cycles) is not int or cycles <= 0:
        raise ValueError("neutral timeout_seconds and simulation_cycles must be positive integers")
    mode = policy.get("simulation_mode", "compatibility")
    if mode not in {"compatibility", "strict"}:
        raise ValueError("unsupported neutral simulation_mode")
    second_memory = policy.get("second_memory", False)
    if type(second_memory) is not bool:
        raise ValueError("neutral second_memory must be boolean")
    if ("data_program_image" in policy) != second_memory:
        raise ValueError("neutral data_program_image requires second_memory and vice versa")
    if backend != "ghdl" and ("vhdl_standard" in policy or "vhdl_work_library" in policy):
        raise ValueError("VHDL policy requires a VHDL wrapper")
    if backend == "ghdl" and policy.get("vhdl_standard", "08") not in {"08", "93c"}:
        raise ValueError("unsupported neutral VHDL standard")
    if backend == "ghdl" and mode == "strict" and (raw.get("vhdl_libraries") or raw.get("tool_options", {}).get("flags") or raw.get("integration_wrapper_vhdl_generics")):
        raise ValueError("strict VHDL cannot carry libraries, flags or generics")

    root = source_root.resolve(strict=True)
    def selected(path: str | dict, label: str) -> tuple[str, str]:
        if isinstance(path, dict):
            if set(path) != {"root", "path"} or path["root"] != "wrapper":
                raise ValueError(f"{label} has an unsupported rooted path")
            relative = Path(path["path"])
            wrapper_root = Path(__file__).resolve().parents[1]
            candidate = (wrapper_root / relative).resolve()
            if (relative.is_absolute() or ".." in relative.parts or
                    not candidate.is_relative_to(wrapper_root)):
                raise ValueError(f"{label} escapes the Wrapper root")
        else:
            if not isinstance(path, str) or not path:
                raise ValueError(f"{label} must name a file")
            relative = Path(path)
            candidate = relative if relative.is_absolute() else root / relative
        return _regular_file(candidate, label)

    rtl_files = raw["rtl_files"]
    if prepared_ibex_files is not None:
        from core.neutral_generation import check_neutral_ibex_prepared_sources
        check_neutral_ibex_prepared_sources(job, prepared_ibex_files)
        rtl_files = prepared_ibex_files
    rtl = [selected(path, "neutral RTL") for path in rtl_files]
    include_dirs: list[str] = []
    selected_includes = list(raw["include_dirs"])
    if prepared_ibex_files is not None:
        # process_verilog always appends the checkout root to its -I argv.
        # The consumer receipt must pin that effective include tree too.
        if '.' in selected_includes:
            raise ValueError('prepared Ibex base job must not duplicate root include')
        selected_includes.append('.')
    for path in selected_includes:
        candidate = Path(path)
        candidate = candidate if candidate.is_absolute() else root / candidate
        if candidate.is_symlink() or not candidate.is_dir():
            raise ValueError(f"neutral include directory is unavailable: {candidate}")
        include_dirs.append(str(candidate.resolve(strict=True)))
    include_tree = snapshot_include_dirs(include_dirs)
    wrapper_path, wrapper_sha = _regular_file(wrapper, "neutral wrapper")
    program_path, program_sha = selected(policy.get("program_image"), "neutral program image")
    data_image = selected(policy["data_program_image"], "neutral data image") if second_memory else None
    options = raw.get("tool_options") or {}
    flags = options.get("flags", [])
    defines = options.get("defines", [])
    if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
        raise ValueError("neutral frontend flags must be strings")
    if not isinstance(defines, list) or not all(isinstance(item, str) for item in defines):
        raise ValueError("neutral defines must be strings")
    if backend == "ghdl" and defines:
        raise ValueError("neutral VHDL defines have no reviewed GHDL mapping")
    if backend == "ghdl" and any(flag.startswith(("--work", "--std", "-g")) for flag in flags):
        raise ValueError("neutral GHDL work, standard and generics use typed policy fields")
    extra_flags = [*flags, *([f"-D{item}" for item in defines] if backend == "verilator" else [])]
    libraries = raw.get("vhdl_libraries") or {}
    source_libraries = [libraries.get(path) or policy.get("vhdl_work_library", "work")
                        for path in raw["rtl_files"]] if backend == "ghdl" else None
    generics = raw.get("integration_wrapper_vhdl_generics") or {}
    if generics and backend != "ghdl":
        raise ValueError("neutral wrapper VHDL generics require GHDL")
    generic_args = [f"{name}={str(value).lower() if type(value) is bool else value}"
                    for name, value in generics.items()] if generics else None
    inputs = {
        "rtl_file": [path for path, _ in rtl],
        "validate_rtl_sha256": [sha for _, sha in rtl],
        "include_dir": include_dirs or None,
        "extra_flag": extra_flags or None,
        "validate_wrapper_sha256": wrapper_sha,
        "memory_file": program_path,
        "validate_memory_sha256": program_sha,
        "data_memory_file": data_image[0] if data_image else None,
        "validate_data_memory_sha256": data_image[1] if data_image else None,
        "timeout": timeout,
        "simulation_cycles": cycles,
        "simulation_mode": mode,
        "second_memory": second_memory,
        "vhdl_standard": policy.get("vhdl_standard", "08") if backend == "ghdl" else None,
        "vhdl_work_library": policy.get("vhdl_work_library", "work") if backend == "ghdl" else None,
        "vhdl_source_library": source_libraries,
        "vhdl_generic": generic_args,
    }
    receipt = {
        "schema": "wrapper-neutral-validation/v1",
        "effective_job_digest": job.digest,
        "core_digest": raw["core_digest"],
        "source_list_digest": raw["source_list_digest"],
        "source_revision": raw["source_revision"],
        "stage": raw["stage"],
        "frontend": backend,
        "frontend_version": raw["frontend_version"],
        "wrapper": {"path": wrapper_path, "sha256": wrapper_sha},
        "rtl": [{"path": path, "sha256": sha} for path, sha in rtl],
        "include_tree": include_tree,
        "include_dirs": include_dirs,
        "program": {"path": program_path, "sha256": program_sha},
        "data_program": {"path": data_image[0], "sha256": data_image[1]} if data_image else None,
        "execution": declared_policy,
        "applied_execution": policy,
    }
    if prepared_ibex_files is not None:
        receipt["prepared_source_list_digest"] = hashlib.sha256(
            json.dumps(rtl_files, separators=(",", ":")).encode()
        ).hexdigest()
    return inputs, receipt
