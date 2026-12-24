"""One-shot compilation and bounded validation of workflow candidates."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable

from core.workflow.binding import _exact_bindings, _selection_context
from core.workflow.budget import MAX_SCRATCH_BYTES
from core.workflow.initial import (
    ROOT, WorkflowInputError, _check_project, _read_state, _save_state,
    _source, _state_dir, _tool_version,
)


def _candidate_context(state: Path, candidate_id: str) -> tuple[dict, dict, dict, Path, Path]:
    candidate = _read_state(state, "candidate", candidate_id)
    binding = _read_state(state, "binding", candidate["binding_id"])
    selection, detection, interface, project = _selection_context(state, binding["selection_id"])
    if (candidate["status"] != "rendered_unvalidated"
            or candidate["project_id"] != project["id"]
            or candidate["selection_id"] != selection["id"]
            or candidate.get("request_path_count") != detection["request_path_count"]
            or candidate.get("second_request_path") != detection["second_request_path"]
            or candidate.get("second_memory_define") != detection["second_memory_define"]
            or binding["status"] != "admitted_for_render"
            or binding["project_id"] != project["id"]
            or binding["interface_id"] != interface["id"]
            or binding["connections"] != _exact_bindings(detection, interface, project)):
        raise WorkflowInputError("candidate lineage differs from its selected project")
    if not candidate["artifact"].startswith("artifacts/"):
        raise WorkflowInputError("candidate artifact is outside the private artifact store")
    if any(_source(ROOT, name)[1] != digest for name, digest in candidate["renderer_hashes"]):
        raise WorkflowInputError("candidate renderer inputs changed")
    artifact, digest = _source(state, candidate["artifact"])
    if digest != candidate["sha256"] or artifact.stat().st_size != candidate["size"]:
        raise WorkflowInputError("candidate artifact differs from its render receipt")
    relative, _ = project["source_hashes"][0]
    source, _ = _source(Path(project["source_root"]), relative)
    _check_project(project)
    _vex_endpoint_override(state, candidate, detection, project)
    return candidate, detection, project, source, artifact


def _vex_endpoint_override(state: Path, candidate: dict, detection: dict,
                           project: dict) -> tuple[Path, str] | None:
    """Resolve only a hash-pinned private Vex endpoint in a selected real job."""
    relative = candidate.get("endpoint_override_artifact")
    digest = candidate.get("endpoint_override_sha256")
    if relative is None and digest is None:
        return None
    from core import vexriscv_dual_admission as pin
    from core import vexriscv_dual_staged_validation as staged

    if (detection["profile"] != "vexriscv-wishbone-dual" or
            project["frontend"] != "verilator" or project["top"] != "VexRiscv" or
            project["source_hashes"] != [["VexRiscv.v", pin._SOURCE_SHA256]] or
            candidate["sha256"] != staged._CANDIDATE_SHA256 or
            digest != "62a9b4dbeca909c1798a7fc2cf305fb95d70c8677ed49ba8eac8634760694dbd" or
            not isinstance(digest, str) or len(digest) != 64 or
            not isinstance(relative, str) or
            relative != f"repair_assets/{digest}-vexriscv_wb_word30_endpoint.sv"):
        raise WorkflowInputError("candidate endpoint override is outside the pinned Vex job")
    endpoint, actual = _source(state, relative)
    if actual != digest or endpoint.stat().st_size > 2 * 1024 * 1024:
        raise WorkflowInputError("private Vex endpoint differs from its candidate pin")
    return endpoint, digest


def _attempts(state: Path) -> Path:
    directory = state / "attempts"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.stat()
    if (directory.is_symlink() or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise WorkflowInputError("attempt directory must be owner-only")
    return directory


def _read_marker(path: Path, stage: str, parent_id: str) -> dict:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > 1024:
                raise WorkflowInputError("attempt marker is invalid")
            marker = json.load(stream)
    except (OSError, ValueError) as exc:
        raise WorkflowInputError("attempt marker is unavailable") from exc
    if (not isinstance(marker, dict) or marker.get("stage") != stage
            or marker.get("parent_id") != parent_id):
        raise WorkflowInputError("attempt marker differs from requested work")
    return marker


def _run_once(state: Path, stage: str, parent_id: str,
              work: Callable[[], dict], *,
              failure_metadata: dict | None = None) -> dict:
    """Claim once; later calls read the saved result without rerunning a tool."""
    directory = _attempts(state)
    marker_path = directory / f"{stage}-{parent_id}.json"
    try:
        fd = os.open(marker_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        marker = _read_marker(marker_path, stage, parent_id)
        result_id = marker.get("result_id")
        if not isinstance(result_id, str):
            raise WorkflowInputError("prior attempt is incomplete; it will not rerun")
        return _read_state(state, stage, result_id)
    with os.fdopen(fd, "wb") as stream:
        stream.write(json.dumps({"stage": stage, "parent_id": parent_id,
                                 "status": "started"}).encode() + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    try:
        payload = work()
    except Exception as exc:
        payload = {"status": "execution_error", "reason": str(exc)[-2048:],
                   **(failure_metadata or {})}
    if payload.get("scratch_bytes", 0) > MAX_SCRATCH_BYTES:
        payload = {"status": "execution_error", "reason": "workflow scratch budget exceeded",
                   "scratch_bytes": payload["scratch_bytes"],
                   **(failure_metadata or {})}
    record = _save_state(state, stage, {"schema_version": f"wrapper-workflow-{stage}/v1",
                                        "parent_id": parent_id, **payload})
    next_marker = directory / f".{stage}-{parent_id}.tmp"
    try:
        fd = os.open(next_marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(json.dumps({"stage": stage, "parent_id": parent_id,
                                     "result_id": record["id"]}).encode() + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(next_marker, marker_path)
    finally:
        next_marker.unlink(missing_ok=True)
    return record


def _run(argv: list[str], cwd: Path, timeout: int) -> dict:
    started = time.monotonic()
    process = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, start_new_session=True)
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
    return {"argv": argv, "returncode": process.returncode,
            "timed_out": timed_out, "elapsed_s": round(time.monotonic() - started, 3),
            "stdout_tail": stdout[-4096:], "stderr_tail": stderr[-4096:]}


def _worktree_copy(root: Path, label: str, source: Path, expected_sha256: str) -> Path:
    """Use pinned bytes from a disposable execution tree, never a patch target."""
    if hashlib.sha256(source.read_bytes()).hexdigest() != expected_sha256:
        raise WorkflowInputError(f"{label} changed before worktree staging")
    directory = root / label
    directory.mkdir(mode=0o700)
    staged = directory / source.name
    shutil.copyfile(source, staged, follow_symlinks=False)
    if hashlib.sha256(staged.read_bytes()).hexdigest() != expected_sha256:
        raise WorkflowInputError(f"{label} changed while staging worktree")
    return staged


def compile_wrapper(*, state_dir: str | Path, candidate_id: str) -> dict:
    state = _state_dir(state_dir)
    candidate, detection, project, source, artifact = _candidate_context(state, candidate_id)

    def work() -> dict:
        frontend = project["frontend"]
        tool_name = "ghdl" if frontend == "ghdl" else "verilator"
        executable = shutil.which(tool_name)
        if executable is None or _tool_version(frontend) != project["frontend_version"]:
            raise WorkflowInputError("pinned HDL frontend is unavailable or changed")
        tool_path = Path(executable).resolve(strict=True)
        tool_sha = hashlib.sha256(tool_path.read_bytes()).hexdigest()
        adapter_relative = _read_state(state, "selection", candidate["selection_id"])["adapter"]["source"]
        direct = detection['profile'] in {'picorv32-wishbone-master32',
                                          'vexriscv-wishbone-dual'}
        if not direct and not adapter_relative:
            raise WorkflowInputError("selected binding has no fixed compile profile")
        additional = []
        if adapter_relative:
            additional.append(str(_source(ROOT, adapter_relative)[0]))
        elif detection['profile'] == 'vexriscv-wishbone-dual':
            override = _vex_endpoint_override(state, candidate, detection, project)
            additional.append(str(override[0] if override else
                                  _source(ROOT, 'internal/vexriscv_wb_word30_endpoint.sv')[0]))
        with tempfile.TemporaryDirectory(prefix="wrapper-workflow-compile-", dir=state.parent) as scratch:
            root = Path(scratch)
            worktree = root / "worktree"
            worktree.mkdir(mode=0o700)
            staged_source = _worktree_copy(worktree, "source", source,
                                           project["source_hashes"][0][1])
            staged_artifact = _worktree_copy(worktree, "candidate", artifact,
                                             candidate["sha256"])
            staged_additional = [str(_worktree_copy(
                worktree, f"dependency-{index}", Path(path),
                hashlib.sha256(Path(path).read_bytes()).hexdigest()))
                for index, path in enumerate(additional)]
            if frontend == "ghdl":
                steps = [
                    [executable, "-a", "--std=08", f"--workdir={root}",
                     *staged_additional, str(staged_source), str(staged_artifact)],
                    [executable, "-e", "--std=08", f"--workdir={root}", "processorci_top"],
                ]
                limits = (60, 30)
            else:
                # The selected neutral options were admitted by port observation.
                # Carry their exact order into candidate compilation; a wrapper
                # compiled with different macros is a different candidate job.
                defines = [f"-D{name}" for name in project["defines"]]
                warning_flags = list(project["flags"])
                steps = [[executable, "--binary", "-j", "1", "-DSIMULATION",
                          *(["-DENABLE_SECOND_MEMORY"] if candidate["second_memory_define"] else []),
                          *defines, *([] if "-Wno-fatal" in warning_flags else ["-Wno-fatal"]),
                          *warning_flags,
                          "--top-module", "processorci_top",
                          "--Mdir", str(root / "obj"), str(staged_source), *staged_additional,
                          str(staged_artifact)]]
                limits = (120,)
            results = []
            for argv, limit in zip(steps, limits):
                outcome = _run(argv, root, limit)
                results.append(outcome)
                if outcome["returncode"] != 0 or outcome["timed_out"]:
                    break
            scratch_bytes = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
        _candidate_context(state, candidate_id)
        if (hashlib.sha256(tool_path.read_bytes()).hexdigest() != tool_sha
                or _tool_version(frontend) != project["frontend_version"]):
            raise WorkflowInputError("HDL frontend changed during compilation")
        failed = len(results) != len(steps) or any(
            row["returncode"] != 0 or row["timed_out"] for row in results)
        return {"status": "compile_failed" if failed else "compiled",
                "candidate_id": candidate_id, "profile": detection["profile"],
                "request_path_count": candidate["request_path_count"],
                "second_request_path": candidate["second_request_path"],
                "second_memory_define": candidate["second_memory_define"],
                "frontend": frontend, "tool": executable,
                "tool_sha256": tool_sha,
                "steps": results, "scratch_bytes": scratch_bytes,
                "qualification": "none; behavioral validation remains required"}

    return _run_once(state, "compile", candidate_id, work)


def _oracle(detection: dict, project: dict, candidate: dict, *,
            repair: bool = False) -> tuple[Callable, str] | None:
    """Only exact selected fixtures enter fixed behavioral oracles."""
    # Staged fixture oracles compile their own pinned argv. They do not replay
    # neutral macros or waivers, so a selected job with those options cannot
    # be compared with the fixture run even when its source bytes match.
    if (project["defines"] or project["flags"]) and not _selected_url_pico(
            detection, project, candidate):
        return None
    profile = detection["profile"]
    is_vhdl = project["frontend"] == "ghdl"
    source_sha = project["source_hashes"][0][1]
    candidate_sha = candidate["sha256"]
    if profile == "axi4lite-master32-single":
        from core import axi4lite_single_staged_validation as module
        expected = ((module._VHDL_CORE_SHA256, module._VHDL_CANDIDATE_SHA256)
                    if is_vhdl else (module._CORE_SHA256, module._CANDIDATE_SHA256))
        if source_sha == expected[0] and (repair or candidate_sha == expected[1]):
            return module.validate_staged_axi4lite_single, "axi4lite-single-pinned-v1"
    if profile == "ahblite-master32-single":
        from core import ahb_single_staged_validation as module
        pins = module._PINS[is_vhdl]
        if source_sha == pins["source"] and (repair or candidate_sha == pins["candidate"]):
            return module.validate_staged_ahb_single, "ahb-single-pinned-v1"
    if profile == "simple-axi4-single":
        from core import simple_axi4_single_staged_validation as module
        pins = module._FIXTURES[is_vhdl]
        if source_sha == pins["source"] and (repair or candidate_sha == pins["candidate"]):
            return module.validate_staged_simple_axi4_single, "simple-axi4-single-pinned-v1"
    if profile == 'picorv32-wishbone-master32':
        from core.workflow import pico_validation as module
        if not is_vhdl and source_sha == module._SOURCE_SHA and (repair or candidate_sha == module._CANDIDATE_SHA):
            return module.validate_staged_pico, 'pico-wishbone-masked-v1'
    if profile == 'vexriscv-wishbone-dual':
        from core import vexriscv_dual_staged_validation as module
        from core.workflow.vex_publication import VARIANTS
        if (not is_vhdl and source_sha in {row[0] for row in VARIANTS.values()}
                and (repair or candidate_sha == module._CANDIDATE_SHA256)):
            return _validate_vex_direct, 'vex-wishbone-split-image-v1'
    return None


def _validate_vex_direct(candidate: Path, validation_root: Path, *,
                         is_vhdl: bool, source_files: tuple[Path, ...],
                         candidate_sha256: str | None = None,
                         endpoint_path: Path | None = None,
                         endpoint_sha256: str | None = None) -> dict:
    from core import vexriscv_dual_staged_validation as staged
    from core.workflow.vex_publication import VARIANTS

    if (is_vhdl or len(source_files) != 1 or
            hashlib.sha256(source_files[0].read_bytes()).hexdigest()
            not in {row[0] for row in VARIANTS.values()}):
        raise ValueError('VexRiscv oracle requires the pinned generated SV source')
    return staged.validate_staged_vexriscv_dual(candidate, validation_root,
                                                candidate_sha256=candidate_sha256,
                                                source_path=source_files[0],
                                                endpoint_path=endpoint_path,
                                                endpoint_sha256=endpoint_sha256)


_REQUIRED_VALIDATION_SUITE = (
    "selected_source_and_binding_integrity",
    "generated_candidate_compilation",
    "candidate_route_protocol_behavior",
    "selected_core_execution_behavior",
)

_URL_PICO_CONFIG_SHA256 = "1f2103078db821976b51b1920b1222e2da6b37143d31e71061f2c48cc6cb63de"
# The public Discover --top picorv32_wb job changes only config identity
# fields; source sets, elaboration and tool options match the reviewed job.
_URL_PICO_DISCOVER_CONFIG_SHA256 = "557596f21da4f1fb7488a59e0564b138457ed2e415ade09cead8bcee7b8920ae"
_URL_PICO_SOURCE_REVISION = "ef203c2b0a3fb793280f5114941416c425c5b461"
_URL_PICO_DEFINES = ["EN_EXCEPT", "EN_RVZICSR"]
_URL_PICO_FLAGS = [
    "-Wno-lint", "-Wno-fatal", "-Wno-style", "-Wno-UNOPTFLAT",
    "-Wno-UNDRIVEN", "-Wno-UNUSED", "-Wno-TIMESCALEMOD",
    "-Wno-PROTECTED", "-Wno-MODDUP", "-Wno-REDEFMACRO",
    "-Wno-BLKANDNBLK", "-Wno-SYMRSVDWORD", "-Wno-STMTDLY",
    "-Wno-SELRANGE",
]
_MACRO_CONDITION = re.compile(rb"`(?:ifdef|ifndef|elsif)\s+([A-Za-z_][A-Za-z0-9_]*)")


def _selected_url_pico(detection: dict, project: dict, candidate: dict) -> bool:
    """Identify the one byte-pinned neutral job with a directed Pico oracle."""
    from core.workflow import pico_validation as pico

    return (
        detection["profile"] == "picorv32-wishbone-master32"
        and project["frontend"] == "verilator"
        and project["config_sha256"] in {
            _URL_PICO_CONFIG_SHA256, _URL_PICO_DISCOVER_CONFIG_SHA256,
        }
        and project["source_revision"] == _URL_PICO_SOURCE_REVISION
        and project["top"] == "picorv32_wb"
        and project["source_hashes"] == [["picorv32.v", pico._SOURCE_SHA]]
        and project["include_dirs"] == []
        and project["source_files"] == ["picorv32.v"]
        and project["defines"] == _URL_PICO_DEFINES
        and project["flags"] == _URL_PICO_FLAGS
        and not project["verilog_params"]
        and not project["generator_inputs"]
        and candidate["sha256"] == pico._CANDIDATE_SHA
        and candidate["request_path_count"] == 1
        and candidate["second_memory_define"] is False
    )


def _selected_url_vex(detection: dict, project: dict, candidate: dict) -> bool:
    """The one current-HEAD generated Vex job with reviewed URL provenance."""
    from core import vexriscv_dual_staged_validation as staged
    from core.workflow.vex_publication import VARIANTS

    revision = 'baf7dc82f855eddaf5b0a20a6802c526f127e38a'
    return (
        detection['profile'] == 'vexriscv-wishbone-dual'
        and project['frontend'] == 'verilator'
        and bool(project.get('discovery_report_sha256'))
        and project['source_revision'] == revision
        and project['top'] == 'VexRiscv'
        and project['source_hashes'] == [['VexRiscv.v', VARIANTS[revision][0]]]
        and project['include_dirs'] == []
        and project['defines'] == [] and project['flags'] == []
        and not project['verilog_params'] and not project['generator_inputs']
        and candidate['sha256'] == staged._CANDIDATE_SHA256
        and candidate['request_path_count'] == 2
        and candidate['second_memory_define'] is True
    )


def _selected_vex_behavior_matches_job(
    compiled: dict, source: Path, artifact: Path, verdict: dict,
) -> bool:
    """Require the same conditional RTL and exact split-image behavior."""
    from core import vexriscv_dual_staged_validation as staged

    if (len(compiled['steps']) != 1 or compiled['steps'][0]['returncode'] != 0
            or verdict.get('status') != 'pass'
            or verdict.get('result') !=
            'VEX_PUBLIC_DATA_PASS i_req=11 i_ack=10 d_req=10 d_ack=10 cpu_d=10 wb=1 exec=1 stored=0000002a'
            or verdict.get('instruction_phase') !=
            'VEX_PUBLIC_I_LINE_PHASE_PASS beats=8 last_word=20000007 last_byte=8000001c cti=111 bte=00'
            or verdict.get('split_image') !=
            'VEX_PUBLIC_SPLIT_IMAGE_PASS addr=80000000 instruction=800000b7 data=12345678'):
        return False
    selected_argv = compiled['steps'][0]['argv']
    behavior_argv = verdict.get('compile_argv')
    if (not isinstance(behavior_argv, list) or
            not {'-DSIMULATION', '-DENABLE_SECOND_MEMORY'} <= set(selected_argv)
            or staged._BENCH_SHA256 != hashlib.sha256(staged._BENCH.read_bytes()).hexdigest()):
        return False
    names = set(_MACRO_CONDITION.findall(source.read_bytes() + b'\n' + artifact.read_bytes()))
    def options(argv: list[str]) -> dict[bytes, bytes | None]:
        defined = {arg[2:].split('=', 1)[0].encode():
                   arg[2:].split('=', 1)[1].encode() if '=' in arg[2:] else b''
                   for arg in argv if arg.startswith('-D') and len(arg) > 2}
        return {name: defined.get(name) for name in names}
    return options(selected_argv) == options(behavior_argv)


def _selected_pico_behavior_matches_job(
    compiled: dict, commands: list[dict], source: Path, artifact: Path,
    verdict: dict,
) -> bool:
    """Compare preprocessor decisions on the actual selected RTL bytes."""
    from core.workflow import pico_validation as pico

    if (len(compiled["steps"]) != 1 or len(commands) < 2
            or verdict.get("status") != "pass"
            or verdict.get("signature_smoke") != "pass"
            or verdict.get("image_sha256") != pico._IMAGE_SHA
            or verdict.get("response", {}).get("status") != "pass"
            or verdict.get("accepted", {}).get("status") != "pass"
            or len(verdict.get("response", {}).get("completions", [])) != 50
            or verdict.get("accepted", {}).get("completion_count") != 50
            or verdict.get("accepted", {}).get("accepted_count") != 50
            or verdict.get("observed_data") != [list(row) for row in pico._DATA]):
        return False
    selected_argv = compiled["steps"][0]["argv"]
    behavior = commands[0]
    behavior_argv = behavior["argv"]
    if (behavior["returncode"] != 0 or
            not {"-DEN_EXCEPT", "-DEN_RVZICSR", "-DSIMULATION"}.issubset(behavior_argv)
            or not {"-DEN_EXCEPT", "-DEN_RVZICSR", "-DSIMULATION"}.issubset(selected_argv)):
        return False
    input_hashes = {item["sha256"] for item in behavior["input_files"]}
    if {pico._SOURCE_SHA, pico._CANDIDATE_SHA} - input_hashes:
        return False
    names = set(_MACRO_CONDITION.findall(source.read_bytes() + b"\n" + artifact.read_bytes()))
    def options(argv: list[str]) -> dict[bytes, bytes | None]:
        defined = {arg[2:].split("=", 1)[0].encode():
                   arg[2:].split("=", 1)[1].encode() if "=" in arg[2:] else b""
                   for arg in argv if arg.startswith("-D") and len(arg) > 2}
        return {name: defined.get(name) for name in names}
    return options(selected_argv) == options(behavior_argv)


def _qualification_coverage(*, oracle_passed: bool, oracle_id: str | None) -> dict:
    """Describe candidate coverage without promoting fixture-only evidence.

    The existing staged oracles exercise exact, pinned source programs.  Their
    success is useful diagnostic evidence, but it does not run the applicable
    protocol suite against an arbitrary selected core or establish a reusable
    execution target for that core.  Keep those requirements visibly missing.
    """
    completed = list(_REQUIRED_VALIDATION_SUITE[:2])
    return {
        "qualification_status": "incomplete",
        "required_suite": list(_REQUIRED_VALIDATION_SUITE),
        "completed_suite": completed,
        "missing_suite": list(_REQUIRED_VALIDATION_SUITE[2:]),
        "fixture_oracle": {
            "status": "pass" if oracle_passed else "not_passed",
            "oracle_id": oracle_id,
            "scope": "exact_pinned_fixture_only",
        },
    }


def validate_wrapper(*, state_dir: str | Path, compile_id: str) -> dict:
    state = _state_dir(state_dir)
    compiled = _read_state(state, "compile", compile_id)
    if compiled["status"] != "compiled":
        raise WorkflowInputError("candidate must compile before behavioral validation")
    candidate_id = compiled["candidate_id"]
    candidate, detection, project, source, artifact = _candidate_context(state, candidate_id)
    tool_path = Path(compiled["tool"])
    if (not tool_path.is_file() or
            hashlib.sha256(tool_path.read_bytes()).hexdigest() != compiled["tool_sha256"]):
        raise WorkflowInputError("compiled frontend tool changed before validation")

    def work() -> dict:
        repair = "repair_base_candidate_id" in candidate
        if repair:
            from core.workflow.repair import _failed_candidate
            failed, base = _failed_candidate(
                state, candidate.get("repair_failure_kind"),
                candidate.get("repair_failure_id"))
            if (base["id"] != candidate["repair_base_candidate_id"] or
                    failed["candidate_id"] != base["id"]):
                raise WorkflowInputError("patched candidate has no failed base")
        selected_url_pico = not repair and _selected_url_pico(detection, project, candidate)
        selected_url_vex = not repair and _selected_url_vex(detection, project, candidate)
        chosen = _oracle(detection, project, candidate, repair=repair)
        if chosen is None:
            return {"status": "unsupported", "candidate_id": candidate_id,
                    "compile_id": compile_id,
                    "profile": detection["profile"],
                    "source_sha256": project["source_hashes"][0][1],
                    "candidate_sha256": candidate["sha256"],
                    "reason": "no fixed behavioral oracle matches this exact source and candidate",
                    "qualification": "none",
                    **_qualification_coverage(oracle_passed=False, oracle_id=None)}
        validator, oracle_id = chosen
        with tempfile.TemporaryDirectory(prefix="wrapper-workflow-validate-", dir=state.parent) as scratch:
            validation_root = Path(scratch) / "run"
            commands: list[dict] = []
            selected_behavior_pass = False
            try:
                override = _vex_endpoint_override(state, candidate, detection, project)
                worktree = Path(scratch) / "worktree"
                worktree.mkdir(mode=0o700)
                staged_source = _worktree_copy(worktree, "source", source,
                                               project["source_hashes"][0][1])
                staged_artifact = _worktree_copy(worktree, "candidate", artifact,
                                                 candidate["sha256"])
                staged_override = (_worktree_copy(worktree, "endpoint", override[0],
                                                  override[1]) if override else None)
                from core import hdl_process
                with hdl_process.capture_validation_commands() as commands:
                    verdict = validator(staged_artifact, validation_root,
                                        is_vhdl=project["frontend"] == "ghdl",
                                        source_files=(staged_source,),
                                        **({"candidate_sha256": candidate["sha256"]} if repair else {}),
                                        **({"endpoint_path": staged_override,
                                            "endpoint_sha256": override[1]} if override else {}))
                status, reason = ("behavior_pass", None) if verdict.get("status") == "pass" else (
                    "behavior_failed", "fixed oracle returned a non-pass verdict")
                if selected_url_pico and status == "behavior_pass":
                    selected_behavior_pass = _selected_pico_behavior_matches_job(
                        compiled, commands, staged_source, staged_artifact, verdict)
                    if not selected_behavior_pass:
                        reason = "pinned Pico response passed but selected job replay did not match"
                if selected_url_vex and status == 'behavior_pass':
                    selected_behavior_pass = _selected_vex_behavior_matches_job(
                        compiled, staged_source, staged_artifact, verdict)
                    if not selected_behavior_pass:
                        reason = 'pinned Vex response passed but selected job replay did not match'
            except (OSError, RuntimeError, ValueError) as exc:
                verdict, status, reason = None, "behavior_failed", str(exc)[-2048:]
            logs = []
            if validation_root.exists():
                for path in sorted(validation_root.rglob("*")):
                    if path.is_file() and path.suffix in {".stdout", ".stderr", ".argv", ".time", ".json"}:
                        contents = path.read_bytes()
                        logs.append({"path": str(path.relative_to(validation_root)),
                                     "sha256": hashlib.sha256(contents).hexdigest(),
                                     "tail": contents[-1024:].decode("utf-8", errors="replace")})
                        if len(logs) == 32:
                            break
            scratch_bytes = sum(path.stat().st_size for path in validation_root.rglob("*")
                                if path.is_file()) if validation_root.exists() else 0
        _candidate_context(state, candidate_id)
        if hashlib.sha256(tool_path.read_bytes()).hexdigest() != compiled["tool_sha256"]:
            raise WorkflowInputError("compiled frontend tool changed during validation")
        coverage = _qualification_coverage(oracle_passed=status == "behavior_pass",
                                           oracle_id=oracle_id)
        if selected_behavior_pass:
            from core import vexriscv_dual_staged_validation as staged
            coverage.update({
                "qualification_status": "fully_qualified",
                "completed_suite": list(_REQUIRED_VALIDATION_SUITE),
                "missing_suite": [],
                "qualification_scope": ({
                    "kind": "exact_url_picorv32_wishbone_single",
                    "config_sha256": project["config_sha256"],
                    "source_revision": project["source_revision"],
                    "source_sha256": project["source_hashes"][0][1],
                    "candidate_sha256": candidate["sha256"],
                    "profile": detection["profile"],
                    "program_sha256": verdict["image_sha256"],
                    "response_count": len(verdict["response"]["completions"]),
                    "accepted_count": verdict["accepted"]["accepted_count"],
                    "behavior_compile_argv": commands[0]["argv"],
                    "behavior_compile_inputs": commands[0]["input_files"],
                } if selected_url_pico else {
                    "kind": "exact_url_vexriscv_wishbone_dual",
                    "config_sha256": project["config_sha256"],
                    "discovery_report_sha256": project["discovery_report_sha256"],
                    "source_revision": project["source_revision"],
                    "source_sha256": project["source_hashes"][0][1],
                    "candidate_sha256": candidate["sha256"],
                    "profile": detection["profile"],
                    "fixture_sha256": staged._BENCH_SHA256,
                    "instruction_line_beats": 8,
                    "data_request_count": 10,
                    "data_ack_count": 10,
                    "behavior_compile_argv": verdict["compile_argv"],
                }),
            })
        return {"status": status, "candidate_id": candidate_id,
                "compile_id": compile_id, "oracle_id": oracle_id,
                "profile": detection["profile"],
                "source_sha256": project["source_hashes"][0][1],
                "candidate_sha256": candidate["sha256"],
                "verdict": verdict, "reason": reason, "logs": logs,
                "scratch_bytes": scratch_bytes,
                "qualification": ("fully-qualified" if selected_behavior_pass else
                                  "fixed-fixture-behavior-only" if status == "behavior_pass" else "none"),
                **coverage}

    return _run_once(state, "validation", compile_id, work,
                     failure_metadata={
                         "candidate_id": candidate_id,
                         "compile_id": compile_id,
                         "profile": detection["profile"],
                         "source_sha256": project["source_hashes"][0][1],
                         "candidate_sha256": candidate["sha256"],
                         "qualification": "none",
                         **_qualification_coverage(oracle_passed=False, oracle_id=None),
                     })


def read_result(*, state_dir: str | Path, result_kind: str, result_id: str) -> dict:
    """Read one immutable compile or validation result without a tool call."""
    if result_kind not in {"compile", "validation"}:
        raise WorkflowInputError("result kind must be compile or validation")
    return _read_state(_state_dir(state_dir), result_kind, result_id)


def read_candidate(*, state_dir: str | Path, candidate_id: str,
                   start: int = 0, length: int = 8192) -> dict:
    """Read a bounded UTF-8 candidate window by immutable workflow ID."""
    if type(start) is not int or type(length) is not int or start < 0 or not 1 <= length <= 16384:
        raise WorkflowInputError("candidate read window is invalid")
    state = _state_dir(state_dir)
    candidate, _, _, _, artifact = _candidate_context(state, candidate_id)
    try:
        contents = artifact.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise WorkflowInputError("candidate is not UTF-8") from exc
    if start > len(contents):
        raise WorkflowInputError("candidate read starts past the end")
    window = contents[start:start + length]
    return {"schema_version": "wrapper-workflow-candidate-read/v1",
            "candidate_id": candidate_id, "sha256": candidate["sha256"],
            "size_bytes": candidate["size"], "start": start,
            "next": start + len(window), "complete": start + len(window) == len(contents),
            "text": window}
