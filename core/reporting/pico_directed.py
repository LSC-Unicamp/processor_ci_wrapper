"""Exact PicoRV32 directed Wrapper receipt for the Perf hardware selection.

This is a separate contract from the historical Phase 5 report. Its directed
status comes from a real masked Wishbone response run, not from a smoke result
or from an inferred signature.
"""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess

from core.hdl_process import capture_validation_commands
from core.inputs.neutral_input import resolve_wrapper_inputs
from core.neutral_validation import plan_neutral_validation
from core.reporting.integration import (
    IntegrationReportError, _canonical, _git_revision, _regular,
    _root, _selected, _write_immutable,
)
from core.wishbone_response_monitor import monitor, reconcile_accepted
from core.workflow.pico_validation import (
    _DATA, _IMAGE_SHA, _SOURCE_SHA, _TOOL_SHA,
    masked_response_contract, validate_staged_pico,
)


KIND = "processorci-wrapper-pico-directed-integration"
VERSION = "1.0.0"
CONFIG_SHA = "71b671e2b0ababa573fcfc40dcabff08a7139ec567f0e9008acc76da7ed86867"
WRAPPER_SHA = "094d95ed676e5989dc1d28146ecb569b14baedd1f392e6d957bb40bcf7ff0d58"
SOURCE_REVISION = "87c89acc18994c8cf9a2311e871818e87d304568"
SOURCE_LIST_DIGEST = "926396509a098cdf094173e9921137da78cd8dc239085d784dbc26fcb1a60061"
DEFAULTS = "profiles/picorv32_perf_directed_defaults.json"
WRAPPER = "tests/fixtures/picorv32_rvbench_hardware_wrapper.sv"
PROGRAM = "tests/fixtures/pico_masked_response.hex"


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _pin(path: Path, root: Path, label: str) -> dict[str, str]:
    return _selected({"path": str(path), "sha256": _sha(_regular(path, label))}, root, label)


def _selection(config: Path, source_root: Path, wrapper_root: Path) -> tuple[dict, dict]:
    if (_sha(_regular(config, "Discover config")) != CONFIG_SHA
            or _git_revision(source_root) != SOURCE_REVISION):
        raise IntegrationReportError("Pico config or source revision changed")
    wrapper = wrapper_root / WRAPPER
    program = wrapper_root / PROGRAM
    source = source_root / "picorv32.v"
    if (_sha(_regular(wrapper, "selected wrapper")) != WRAPPER_SHA
            or _sha(_regular(program, "directed program")) != _IMAGE_SHA
            or _sha(_regular(source, "Pico source")) != _SOURCE_SHA):
        raise IntegrationReportError("Pico selected bytes changed")
    defaults_path = wrapper_root / DEFAULTS
    defaults = json.loads(_regular(defaults_path, "execution defaults"))
    executable = Path("/usr/bin/verilator")
    if _sha(_regular(executable, "Verilator")) != _TOOL_SHA:
        raise IntegrationReportError("selected Verilator changed")
    version = subprocess.run([str(executable), "--version"], capture_output=True,
                             text=True, timeout=5, check=True).stdout
    import re
    found = re.search(r"\b\d+\.\d+(?:\.\d+)?\b", version)
    if found is None:
        raise IntegrationReportError("Verilator version unavailable")
    job, _ = resolve_wrapper_inputs(
        config, stage="validation", source_root=source_root,
        source_revision=SOURCE_REVISION, catalog=None, defaults=defaults,
        frontend="verilator", frontend_version=found.group())
    inputs, neutral = plan_neutral_validation(job, source_root=source_root,
                                             wrapper=wrapper)
    if (neutral["source_list_digest"] != SOURCE_LIST_DIGEST
            or inputs["memory_file"] != str(program.resolve(strict=True))
            or inputs["rtl_file"] != [str(source.resolve(strict=True))]
            or neutral["applied_execution"].get("backend") != "verilator"
            or neutral["applied_execution"].get("simulation_cycles") != 500):
        raise IntegrationReportError("neutral directed selection changed")
    return {"config": _pin(config, config.parent, "Discover config"),
            "wrapper": _pin(wrapper, wrapper_root, "selected wrapper"),
            "program": _pin(program, wrapper_root, "directed program"),
            "source": _pin(source, source_root, "Pico source"),
            "defaults": _pin(defaults_path, wrapper_root, "execution defaults"),
            "verilator": {"path": str(executable), "sha256": _TOOL_SHA,
                           "version": version.strip()},
            "source_revision": SOURCE_REVISION,
            "source_list_digest": SOURCE_LIST_DIGEST,
            "effective_job_digest": job.digest}, neutral


def _checked_response(raw: bytes, verdict: dict) -> None:
    text = raw.decode("utf-8")
    response = monitor(text)
    accepted = reconcile_accepted(text)
    observed = tuple((row.we, row.addr, row.wdata if row.we else row.rdata, row.sel)
                     for row in response.completions if row.addr in {0x100, 0x104, 0x3c, 0xfc})
    if (not masked_response_contract(response, accepted, allow_pinned_loop_tail=True)
            or observed != _DATA
            or json.loads(json.dumps(asdict(response))) != verdict.get("response")
            or json.loads(json.dumps(asdict(accepted))) != verdict.get("accepted")
            or [list(row) for row in observed] != verdict.get("observed_data")):
        raise IntegrationReportError("retained Pico response evidence differs")


def publish_pico_directed(*, config_path: Path, source_root: Path,
                          wrapper_root: Path, output_dir: Path,
                          validation_root: Path) -> tuple[Path, Path]:
    """Run the real oracle once and publish immutable raw evidence and report."""
    source_root = _root(source_root, "source root")
    wrapper_root = _root(wrapper_root, "Wrapper root")
    config_path = config_path.resolve(strict=True)
    pins, neutral = _selection(config_path, source_root, wrapper_root)
    output_dir = Path(output_dir)
    if output_dir.is_symlink() or not output_dir.resolve().is_relative_to(wrapper_root):
        raise IntegrationReportError("report output must be inside Wrapper root")
    output_dir.mkdir(parents=True, exist_ok=True)
    validation_root = Path(validation_root)
    if validation_root.exists() or validation_root.is_symlink():
        raise IntegrationReportError("directed validation root already exists")
    with capture_validation_commands() as commands:
        verdict = validate_staged_pico(
            wrapper_root / WRAPPER, validation_root, is_vhdl=False,
            source_files=(source_root / "picorv32.v",), candidate_sha256=WRAPPER_SHA,
            allow_pinned_loop_tail=True)
    if (verdict.get("status") != "pass" or verdict.get("oracle") != "pico-masked-response-v1"
            or verdict.get("allow_pinned_loop_tail") is not True):
        raise IntegrationReportError("Pico directed oracle did not pass")
    raw_log = _regular(validation_root / "response.stdout", "response stdout")
    _checked_response(raw_log, verdict)
    raw_err = _regular(validation_root / "response.stderr", "response stderr")
    raw_argv = _regular(validation_root / "response.argv", "response argv")
    if (not isinstance(commands, list) or len(commands) != 2
            or any(row.get("returncode") != 0 for row in commands)
            or commands[0].get("argv", [None])[0] != "verilator"
            or str(source_root / "picorv32.v") not in commands[0].get("argv", [])
            or str(wrapper_root / WRAPPER) not in commands[0].get("argv", [])
            or "-DSIMULATION" not in commands[0].get("argv", [])
            or commands[1].get("argv") != verdict.get("response_run_argv")
            or raw_argv.decode().splitlines() != verdict.get("response_run_argv")):
        raise IntegrationReportError("Pico directed command evidence differs")
    artifacts = {}
    for label, raw in (("response_stdout", raw_log), ("response_stderr", raw_err),
                       ("response_argv", raw_argv)):
        name = f"{label}-{_sha(raw)}.txt"
        path = output_dir / name
        _write_immutable(path, raw)
        artifacts[label] = _pin(path, wrapper_root, label)
    body = {"kind": KIND, "schema_version": VERSION, "status": "directed",
            "producer": "processor_ci_wrapper", "pins": pins,
            "neutral_job": {"schema": neutral["schema"],
                            "effective_job_digest": neutral["effective_job_digest"],
                            "source_list_digest": neutral["source_list_digest"],
                            "stage": neutral["stage"],
                            "applied_execution": neutral["applied_execution"]},
            "oracle": verdict, "commands": commands, "artifacts": artifacts}
    report_id = _sha(_canonical(body))
    report = {"report_id": report_id, **body}
    report_path = output_dir / f"report-{report_id}.json"
    report_raw = _canonical(report) + b"\n"
    _write_immutable(report_path, report_raw)
    reference_body = {"kind": "processorci-wrapper-pico-directed-reference",
                      "schema_version": VERSION, "report_id": report_id,
                      "report_file": report_path.name, "report_sha256": _sha(report_raw),
                      "effective_job_digest": pins["effective_job_digest"],
                      "config_sha256": CONFIG_SHA, "wrapper_sha256": WRAPPER_SHA,
                      "source_revision": SOURCE_REVISION, "status": "directed"}
    reference_id = _sha(_canonical(reference_body))
    reference_path = output_dir / f"reference-{reference_id}.json"
    _write_immutable(reference_path,
                     _canonical({"reference_id": reference_id, **reference_body}) + b"\n")
    return report_path, reference_path


def verify_pico_directed_reference(*, reference_path: Path, config_path: Path,
                                   source_root: Path, wrapper_root: Path,
                                   consumer: str) -> dict[str, str]:
    """Recompute identity and raw Wishbone evidence for the Perf consumer."""
    if consumer != "perf":
        raise IntegrationReportError("unsupported Pico directed consumer")
    source_root = _root(source_root, "source root")
    wrapper_root = _root(wrapper_root, "Wrapper root")
    pins, neutral = _selection(Path(config_path).resolve(strict=True),
                               source_root, wrapper_root)
    reference_path = Path(reference_path)
    reference = json.loads(_regular(reference_path, "Pico reference"))
    reference_id = reference.pop("reference_id", None)
    if (reference.get("kind") != "processorci-wrapper-pico-directed-reference"
            or reference.get("schema_version") != VERSION
            or reference_id != _sha(_canonical(reference))
            or reference.get("config_sha256") != CONFIG_SHA
            or reference.get("wrapper_sha256") != WRAPPER_SHA
            or reference.get("source_revision") != SOURCE_REVISION
            or reference.get("effective_job_digest") != pins["effective_job_digest"]
            or reference.get("status") != "directed"):
        raise IntegrationReportError("Pico directed reference changed")
    report_path = reference_path.parent / f"report-{reference['report_id']}.json"
    if report_path.name != reference.get("report_file"):
        raise IntegrationReportError("Pico directed report path changed")
    report_raw = _regular(report_path, "Pico directed report")
    if _sha(report_raw) != reference.get("report_sha256"):
        raise IntegrationReportError("Pico directed report bytes changed")
    report = json.loads(report_raw)
    report_id = report.pop("report_id", None)
    if (report.get("kind") != KIND or report.get("schema_version") != VERSION
            or report.get("status") != "directed" or report_id != reference["report_id"]
            or report_id != _sha(_canonical(report)) or report.get("pins") != pins
            or report.get("neutral_job", {}).get("effective_job_digest") != neutral["effective_job_digest"]
            or report.get("neutral_job", {}).get("source_list_digest") != SOURCE_LIST_DIGEST):
        raise IntegrationReportError("Pico directed report identity changed")
    for label, item in report["artifacts"].items():
        _selected({"path": str(wrapper_root / item["path"]), "sha256": item["sha256"]},
                  wrapper_root, label)
    log = wrapper_root / report["artifacts"]["response_stdout"]["path"]
    _checked_response(_regular(log, "response stdout"), report["oracle"])
    raw_argv = _regular(wrapper_root / report["artifacts"]["response_argv"]["path"],
                        "response argv")
    commands = report.get("commands")
    if (report["oracle"].get("status") != "pass"
            or report["oracle"].get("oracle") != "pico-masked-response-v1"
            or report["oracle"].get("allow_pinned_loop_tail") is not True
            or not isinstance(commands, list) or len(commands) != 2
            or any(not isinstance(row, dict) or row.get("returncode") != 0
                   or not isinstance(row.get("argv"), list) or not row["argv"]
                   for row in commands)
            or commands[0]["argv"][0] != "verilator"
            or not any(Path(arg).name == "picorv32.v" for arg in commands[0]["argv"])
            or not any(Path(arg).name == Path(WRAPPER).name for arg in commands[0]["argv"])
            or "-DSIMULATION" not in commands[0]["argv"]
            or commands[1]["argv"] != report["oracle"].get("response_run_argv")
            or raw_argv.decode().splitlines() != report["oracle"].get("response_run_argv")):
        raise IntegrationReportError("Pico directed oracle changed")
    return {"report_id": report_id, "effective_job_digest": pins["effective_job_digest"],
            "source_list_digest": SOURCE_LIST_DIGEST, "config_sha256": CONFIG_SHA,
            "wrapper_sha256": WRAPPER_SHA, "source_revision": SOURCE_REVISION,
            "status_level": "directed", "consumer": consumer}
