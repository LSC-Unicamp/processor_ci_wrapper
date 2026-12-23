"""Pinned inspect, protocol detection, and provisional adapter selection.

The MCP facade calls the same operations through the CLI process boundary.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
from dataclasses import asdict
from pathlib import Path

from core.ahb_selected_observation import admit_ahb_single_observation
from core.axi4lite_dual_selected_observation import admit_axi4lite_dual_observation
from core.axi4lite_selected_observation import admit_axi4lite_single_observation
from core.ghdl_port_evidence import PortEvidence as VhdlEvidence, observe_vhdl_top
from core.interface_plan import InterfaceSpec, PortSpec
from core.neutral_input import resolve_wrapper_inputs
from core.observed_protocol import detect_observed_protocol
from core.simple_axi4_dual_selected_observation import detect_selected_simple_axi4_dual
from core.simple_axi4_selected_observation import detect_selected_simple_axi4
from core.verilator_port_evidence import (
    PortEvidence as SvEvidence, ResolvedParameter, observe_sv_top,
)


ROOT = Path(__file__).resolve().parents[2]
SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_STATE = 256 * 1024
MAX_CONFIG = 4 * 1024 * 1024
MAX_SOURCES = 128
MAX_SOURCE = 16 * 1024 * 1024


class WorkflowInputError(ValueError):
    """A pinned input or requested workflow operation is invalid."""


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _digest(value: dict) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _state_dir(raw: str | Path) -> Path:
    path = Path(raw)
    if path.is_symlink():
        raise WorkflowInputError("state directory must not be a symlink")
    path = path.resolve(strict=True)
    info = path.stat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or info.st_mode & 0o700 != 0o700):
        raise WorkflowInputError("state directory must be owner-only")
    return path


def _read_state(state: Path, kind: str, identifier: str) -> dict:
    if not SHA.fullmatch(identifier):
        raise WorkflowInputError("invalid workflow record ID")
    path = state / f"{kind}-{identifier}.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_STATE:
                raise WorkflowInputError("invalid bounded workflow record")
            raw = stream.read(MAX_STATE + 1)
        if len(raw) > MAX_STATE:
            raise WorkflowInputError("workflow record exceeds byte limit")
        record = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise WorkflowInputError(f"workflow record unavailable: {kind}") from exc
    if not isinstance(record, dict) or record.get("kind") != kind or record.get("id") != identifier:
        raise WorkflowInputError("workflow record kind or ID differs")
    payload = dict(record)
    payload.pop("id")
    if _digest(payload) != identifier:
        raise WorkflowInputError("workflow record digest differs")
    return record


def _save_state(state: Path, kind: str, payload: dict) -> dict:
    body = {"kind": kind, **payload}
    identifier = _digest(body)
    record = {"id": identifier, **body}
    encoded = _canonical(record) + b"\n"
    if len(encoded) > MAX_STATE:
        raise WorkflowInputError("workflow record exceeds byte limit")
    path = state / f"{kind}-{identifier}.json"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if _read_state(state, kind, identifier) != record:
            raise WorkflowInputError("existing workflow record differs")
        return record
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return record


def _git(root: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    try:
        result = subprocess.run(("git", *args), cwd=root, env=env,
                                capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise WorkflowInputError("selected source Git pin is unavailable") from exc
    return result.stdout.strip()


def _tool_version(frontend: str) -> str:
    if frontend not in {"verilator", "ghdl"}:
        raise WorkflowInputError("frontend must be verilator or ghdl")
    try:
        result = subprocess.run((frontend, "--version"), capture_output=True,
                                text=True, timeout=10, check=True)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise WorkflowInputError(f"{frontend} version is unavailable") from exc
    match = re.search(r"\b[0-9]+\.[0-9]+(?:\.[0-9]+)?\b", result.stdout)
    if match is None:
        raise WorkflowInputError(f"{frontend} version cannot be parsed")
    return match.group()


def _source(root: Path, relative: str) -> tuple[Path, str]:
    if (not isinstance(relative, str) or not relative or len(relative) > 512
            or Path(relative).is_absolute() or "\\" in relative
            or any(part in {"", ".", ".."} for part in relative.split("/"))):
        raise WorkflowInputError("selected source path is not a clean relative path")
    path = root
    for part in relative.split("/"):
        path = path / part
        if path.is_symlink():
            raise WorkflowInputError("selected source path contains a symlink")
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SOURCE:
            raise WorkflowInputError("selected source is not a bounded regular file")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise WorkflowInputError("selected source is unavailable") from exc
    return path, digest


def _check_project(project: dict) -> None:
    root = Path(project["source_root"])
    config = Path(project["config_path"])
    if root.is_symlink() or config.is_symlink() or not root.is_dir():
        raise WorkflowInputError("pinned source or config path changed")
    if _git(root, "rev-parse", "--show-toplevel") != str(root):
        raise WorkflowInputError("source root is not the selected Git root")
    if _git(root, "rev-parse", "HEAD") != project["source_revision"]:
        raise WorkflowInputError("source revision changed")
    try:
        if (config.stat().st_size > MAX_CONFIG or
                hashlib.sha256(config.read_bytes()).hexdigest() != project["config_sha256"]):
            raise WorkflowInputError("config digest changed")
    except OSError as exc:
        raise WorkflowInputError("config is unavailable") from exc
    for relative, expected in project["source_hashes"]:
        _, actual = _source(root, relative)
        if actual != expected:
            raise WorkflowInputError(f"selected source changed: {relative}")
    if project.get('discovery_report_path'):
        from core.workflow.vex_publication import verify_publication
        report = Path(project['discovery_report_path'])
        if (_git(root, 'status', '--porcelain', '--untracked-files=no')
                or hashlib.sha256(report.read_bytes()).hexdigest() != project['discovery_report_sha256']
                or not verify_publication(config, root, report)):
            raise WorkflowInputError('selected Discover publication changed')
    if _tool_version(project["frontend"]) != project["frontend_version"]:
        raise WorkflowInputError("frontend version changed")


def inspect_project(*, config_path: str | Path, source_root: str | Path,
                    state_dir: str | Path, stage: str, frontend: str,
                    discovery_report_path: str | Path | None = None) -> dict:
    state = _state_dir(state_dir)
    root_arg, config_arg = Path(source_root), Path(config_path)
    if root_arg.is_symlink() or config_arg.is_symlink():
        raise WorkflowInputError("source root and config must not be symlinks")
    root, config = root_arg.resolve(strict=True), config_arg.resolve(strict=True)
    if state == root or state in root.parents or root in state.parents:
        raise WorkflowInputError("state must be separate from the selected source root")
    if _git(root, "rev-parse", "--show-toplevel") != str(root):
        raise WorkflowInputError("source root is not the selected Git root")
    revision = _git(root, "rev-parse", "HEAD")
    version = _tool_version(frontend)
    try:
        if config.stat().st_size > MAX_CONFIG:
            raise WorkflowInputError("config exceeds byte limit")
        config_sha = hashlib.sha256(config.read_bytes()).hexdigest()
        job, projection = resolve_wrapper_inputs(
            config, stage=stage, source_root=root, source_revision=revision,
            catalog=None, defaults={}, frontend=frontend, frontend_version=version)
    except (OSError, ValueError) as exc:
        raise WorkflowInputError(f"neutral job cannot be resolved: {exc}") from exc
    files = job.raw.get("rtl_files")
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_SOURCES or len(set(files)) != len(files):
        raise WorkflowInputError("selected source list is empty, repeated or too large")
    from core import vexriscv_dual_admission as vex_pin
    legacy_vex = (root == vex_pin._CHECKOUT and files == ['VexRiscv.v']
                     and projection['top_module'] == 'VexRiscv'
                     and _source(root, files[0])[1] == vex_pin._SOURCE_SHA256
                     and revision == vex_pin._CHECKOUT_HEAD)
    from core.workflow.vex_publication import VARIANTS, verify_publication
    report = (Path(discovery_report_path).resolve(strict=True)
              if discovery_report_path is not None else None)
    published_vex = (report is not None and files == ['VexRiscv.v']
                     and projection['top_module'] == 'VexRiscv'
                     and revision in VARIANTS
                     and verify_publication(config, root, report))
    if report is not None and not published_vex:
        raise WorkflowInputError('Discover publication is unavailable or differs')
    generated_vex = legacy_vex or published_vex
    if not generated_vex:
        _git(root, "ls-files", "--error-unmatch", "--", *files)
    if _git(root, "status", "--porcelain", "--untracked-files=no", "--", *files):
        raise WorkflowInputError("selected source has uncommitted changes")
    if published_vex and _git(root, 'status', '--porcelain', '--untracked-files=no'):
        raise WorkflowInputError('published generator sources have uncommitted changes')
    hashes = [[relative, _source(root, relative)[1]] for relative in files]
    project = _save_state(state, "project", {
        "schema_version": "wrapper-workflow-project/v1", "status": "inspected",
        "source_root": str(root), "config_path": str(config), "config_sha256": config_sha,
        "source_revision": revision, "effective_job_digest": job.digest,
        "source_list_digest": projection["source_list_digest"],
        "stage": stage, "frontend": frontend, "frontend_version": version,
        "top": projection["top_module"], "source_hashes": hashes,
        "include_dirs": projection["include_dirs"], "source_files": projection["source_files"],
        "defines": projection["defines"], "flags": projection["flags"],
        "vhdl_libraries": projection["vhdl_libraries"],
        "verilog_params": projection["verilog_params"],
        "vhdl_generics": projection["vhdl_generics"],
        "generator_inputs": projection["generator_inputs"],
        **({'discovery_report_path': str(report),
            'discovery_report_sha256': hashlib.sha256(report.read_bytes()).hexdigest()}
           if published_vex else {}),
    })
    _check_project(project)
    return project


def inspect_interface(*, state_dir: str | Path, project_id: str) -> dict:
    state = _state_dir(state_dir)
    project = _read_state(state, "project", project_id)
    _check_project(project)
    libraries = project["vhdl_libraries"]
    nondefault_libraries = (libraries and
                            libraries != {relative: "work" for relative, _ in project["source_hashes"]})
    selected_sources = {relative for relative, _ in project["source_hashes"]}
    repeated_source_files = (isinstance(project["source_files"], list) and
                             len(set(project["source_files"])) == len(project["source_files"]) and
                             set(project["source_files"]) <= selected_sources)
    unsupported = any((project["include_dirs"],
                       project["source_files"] and not repeated_source_files
                       and not project.get('discovery_report_path'),
                       project["generator_inputs"] and not project.get('discovery_report_path'),
                       nondefault_libraries,
                       set(project["defines"]) & {"SIMULATION", "ENABLE_SECOND_MEMORY"},
                       project["frontend"] == "ghdl" and (project["defines"] or project["flags"])))
    root = Path(project["source_root"])
    sources = [str(root / relative) for relative, _ in project["source_hashes"]]
    if unsupported:
        record = {"status": "unsupported", "reason":
                  "port observer does not consume selected includes, distinct generated sources, generators or these frontend options",
                  "interface": None, "argv": [], "sources": [], "source_hashes": []}
    elif project["frontend"] == "verilator":
        if project["vhdl_generics"]:
            raise WorkflowInputError("VHDL generics conflict with Verilator observation")
        from core import vexriscv_dual_admission as vex_pin
        from core.workflow.vex_publication import VARIANTS
        pinned_vex = ((root == vex_pin._CHECKOUT or project.get('discovery_report_path'))
                      and project['top'] == 'VexRiscv'
                      and project['source_hashes'] == [[
                          'VexRiscv.v', VARIANTS[project['source_revision']][0]]]
                      if project['source_revision'] in VARIANTS else False)
        observed = observe_sv_top(sources, project["top"], protocol="unclassified",
                                  parameter_overrides=project["verilog_params"],
                                  defines=project["defines"],
                                  warning_flags=project["flags"],
                                  require_resolved_parameters=True,
                                  warnings_nonfatal=pinned_vex)
        record = asdict(observed)
    else:
        if project["verilog_params"]:
            raise WorkflowInputError("Verilog parameters conflict with GHDL observation")
        observed = observe_vhdl_top(sources, project["top"], protocol="unclassified",
                                    generic_overrides=project["vhdl_generics"])
        record = asdict(observed)
    _check_project(project)
    return _save_state(state, "interface", {
        "schema_version": "wrapper-workflow-interface/v1",
        "project_id": project_id, **record,
    })


def detect_bus(*, state_dir: str | Path, interface_id: str) -> dict:
    state = _state_dir(state_dir)
    record = _read_state(state, "interface", interface_id)
    project = _read_state(state, "project", record["project_id"])
    _check_project(project)
    spec = record.get("interface")
    interface = InterfaceSpec(spec["schema_version"], spec["protocol"],
                              tuple(PortSpec(**port) for port in spec["ports"])) if spec else None
    if project["frontend"] == "verilator":
        parameters = record.get("resolved_parameters")
        resolved = (tuple(ResolvedParameter(**item) for item in parameters)
                    if parameters is not None else None)
        observed = SvEvidence(record["status"], record["reason"], interface,
                              tuple(record["argv"]),
                              tuple(tuple(row) for row in record["source_hashes"]),
                              resolved)
    else:
        observed = VhdlEvidence(record["status"], record["reason"], interface,
                                tuple(tuple(row) for row in record["argv"]),
                                tuple(record["sources"]),
                                tuple(tuple(row) for row in record["source_hashes"]))
    detection = detect_observed_protocol(observed)
    if detection.status == "identified" and detection.profile == "axi4lite-master32":
        names = {port.name.casefold() for port in interface.ports}
        dual = any(name.startswith("data_") for name in names)
        admitted = (admit_axi4lite_dual_observation(observed, legacy_two_memory=None)
                    if dual else
                    admit_axi4lite_single_observation(observed, legacy_two_memory=None))
        if admitted.status == "admitted":
            detection = type(detection)("identified", "axi4-lite",
                                        "axi4lite-master32-dual" if dual else "axi4lite-master32-single",
                                        admitted.reason)
        else:
            detection = type(detection)("unsupported", None, None, admitted.reason)
    elif detection.status == "identified" and detection.profile == "ahblite-master32":
        admitted = admit_ahb_single_observation(observed, legacy_two_memory=None)
        detection = (type(detection)("identified", "ahb-lite", "ahblite-master32-single", admitted.reason)
                     if admitted.status == "admitted" else
                     type(detection)("unsupported", None, None, admitted.reason))
    elif detection.status in {"unknown", "unsupported"} and record["status"] == "ok":
        for detector, profile in ((detect_selected_simple_axi4_dual, "simple-axi4-dual"),
                                  (detect_selected_simple_axi4, "simple-axi4-single")):
            selected = detector(observed)
            if selected.status == "identified":
                detection = type(detection)("identified", selected.protocol, profile, selected.reason)
                break
    if detection.status == 'unknown' and record['status'] == 'ok':
        from core import vexriscv_dual_admission as vex_pin
        ports = record['interface']['ports']
        from core.workflow.vex_publication import VARIANTS
        if (project['frontend'] == 'verilator' and project['top'] == 'VexRiscv'
                and (Path(project['source_root']) == vex_pin._CHECKOUT
                     or project.get('discovery_report_path'))
                and project['source_revision'] in VARIANTS
                and project['source_hashes'] == [['VexRiscv.v', VARIANTS[project['source_revision']][0]]]
                and len(ports) == len(vex_pin._PORTS)
                and {row['name']: (row['direction'], row['width']) for row in ports}
                == {name: (direction, width) for name, direction, width, *_ in vex_pin._PORTS}):
            if project.get('discovery_report_path'):
                from core.vexriscv_dual_direct_plan import portable_vexriscv_dual_plan
                portable_vexriscv_dual_plan(project['source_hashes'][0][1])
            else:
                from core.vexriscv_dual_selected_renderer import _current_plan
                _current_plan()
            detection = type(detection)(
                'identified', 'wishbone-with-cti-bte-err',
                'vexriscv-wishbone-dual', 'Pinned generated VexRiscv Dual source and plan match.')
    _check_project(project)
    request_paths = (_REQUEST_PATH_COUNTS.get(detection.profile)
                     if detection.status == "identified" else None)
    return _save_state(state, "detection", {
        "schema_version": "wrapper-workflow-detection/v1", "project_id": project["id"],
        "interface_id": interface_id, **asdict(detection),
        "request_path_count": request_paths,
        "second_request_path": request_paths == 2 if request_paths is not None else None,
        "second_memory_define": (request_paths == 2 and project["frontend"] == "verilator"
                                 if request_paths is not None else None),
    })


_CATALOG = (
    ("wishbone-direct-sv-v1", "wishbone-classic-master32", "verilator", "wishbone-classic", None, "direct"),
    ("wishbone-direct-vhdl-v1", "wishbone-classic-master32", "ghdl", "wishbone-classic", None, "direct"),
    ("pico-wishbone-direct-sv-v1", "picorv32-wishbone-master32", "verilator", "wishbone-classic", None, "direct"),
    ("vex-wishbone-direct-sv-v1", "vexriscv-wishbone-dual", "verilator", "vexriscv-dual-word30-v1", None, "direct"),
    ("axi4lite-single-sv-v1", "axi4lite-master32-single", "verilator", "lite32-serial-okay-cancel-v1", "internal/axi4lite_to_wishbone.sv", "adapter"),
    ("axi4lite-single-vhdl-v1", "axi4lite-master32-single", "ghdl", "lite32-serial-okay-cancel-v1", "internal/axi4lite_to_wishbone.vhd", "adapter"),
    ("axi4lite-dual-sv-v1", "axi4lite-master32-dual", "verilator", "lite32-serial-okay-cancel-v1", "internal/axi4lite_to_wishbone.sv", "adapter"),
    ("axi4lite-dual-vhdl-v1", "axi4lite-master32-dual", "ghdl", "lite32-serial-okay-cancel-v1", "internal/axi4lite_to_wishbone.vhd", "adapter"),
    ("simple-axi4-single-sv-v1", "simple-axi4-single", "verilator", "simple32-id4-onebeat-okay-v1", "internal/axi4_to_wishbone.sv", "adapter"),
    ("simple-axi4-single-vhdl-v1", "simple-axi4-single", "ghdl", "simple32-id4-onebeat-okay-v1", "internal/axi4_to_wishbone.vhd", "adapter"),
    ("simple-axi4-dual-sv-v1", "simple-axi4-dual", "verilator", "simple32-id4-onebeat-okay-v1", "internal/axi4_to_wishbone.sv", "adapter"),
    ("simple-axi4-dual-vhdl-v1", "simple-axi4-dual", "ghdl", "simple32-id4-onebeat-okay-v1", "internal/axi4_to_wishbone.vhd", "adapter"),
    ("ahb-single-sv-v1", "ahblite-master32-single", "verilator", "ahb32-nonseq-single-okay-v1", "internal/ahblite_to_wishbone.sv", "adapter"),
    ("ahb-single-vhdl-v1", "ahblite-master32-single", "ghdl", "ahb32-nonseq-single-okay-v1", "internal/ahblite_to_wishbone.vhd", "adapter"),
)


_REQUEST_PATH_COUNTS = {
    "wishbone-classic-master32": 1,
    "picorv32-wishbone-master32": 1,
    "vexriscv-wishbone-dual": 2,
    "axi4lite-master32-single": 1,
    "axi4lite-master32-dual": 2,
    "simple-axi4-single": 1,
    "simple-axi4-dual": 2,
    "ahblite-master32-single": 1,
}


def list_adapters(*, state_dir: str | Path, detection_id: str) -> dict:
    state = _state_dir(state_dir)
    detection = _read_state(state, "detection", detection_id)
    project = _read_state(state, "project", detection["project_id"])
    _check_project(project)
    entries = []
    if detection["status"] == "identified":
        for name, profile, frontend, capability, source, kind in _CATALOG:
            if profile != detection["profile"] or frontend != project["frontend"]:
                continue
            entries.append({"adapter_id": name, "kind": kind,
                            "detected_profile": profile, "capability_profile": capability,
                            "frontend": frontend, "source": source,
                            "source_sha256": _source(ROOT, source)[1] if source else None,
                            "selection_scope": "candidate_for_binding_only"})
            if name == 'pico-wishbone-direct-sv-v1':
                from core.workflow.direct import PICO_PARAMETERS
                entries[-1]['fixed_parameters'] = dict(PICO_PARAMETERS)
                entries[-1]['endpoint_policy'] = 'pcpi-and-irq-zero-unused-outputs-v1'
            elif name == 'vex-wishbone-direct-sv-v1':
                entries[-1]['policies'] = [
                    'interrupts-low-v1', 'error-free-sink-v1',
                    'linear-cti-bte-per-beat-v1',
                ]
    return {"schema_version": "wrapper-workflow-adapter-list/v1",
            "detection_id": detection_id, "status": "available" if entries else "unsupported",
            "adapters": entries}


def select_adapter(*, state_dir: str | Path, detection_id: str, adapter_id: str) -> dict:
    state = _state_dir(state_dir)
    listed = list_adapters(state_dir=state, detection_id=detection_id)
    matches = [row for row in listed["adapters"] if row["adapter_id"] == adapter_id]
    if len(matches) != 1:
        raise WorkflowInputError("adapter is not admitted for the detected bus and frontend")
    return _save_state(state, "selection", {
        "schema_version": "wrapper-workflow-adapter-selection/v1",
        "status": "selected_for_binding", "detection_id": detection_id,
        "adapter": matches[0],
        "qualification": "none; binding, compile and protocol validation remain required",
    })
