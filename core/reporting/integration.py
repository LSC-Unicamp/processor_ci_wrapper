"""Immutable Phase 5 report from a saved neutral validation receipt.

This is a Wrapper-owned producer and handoff contract. It does not select
ProcessorCI Tests workloads or infer ISA support from a signature.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from core.neutral_validation import snapshot_include_dirs
from core.validation_report import from_legacy_result


REPORT_VERSION = "1.0.0"
REFERENCE_VERSION = "1.0.0"
MAX_RECEIPT_BYTES = 4 * 1024 * 1024
MAX_REPORT_BYTES = 4 * 1024 * 1024
_HEX = set("0123456789abcdef")
_FAILURE_BASIS = {
    "wrapper_mapping": {"source_binding", "paired_result"},
    "bus_protocol": {"paired_result"},
    "harness_or_environment": {"tool_diagnostic", "paired_result"},
    "core_behavior": {"paired_result"},
}


class IntegrationReportError(ValueError):
    """A saved result or typed consumer reference is incomplete or stale."""


@dataclass(frozen=True)
class IntegrationReference:
    report_id: str
    effective_job_digest: str
    core_config_sha256: str
    source_revision: str
    wrapper_sha256: str
    status_level: str
    consumer: str


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _digest(value: str, label: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(c not in _HEX for c in value):
        raise IntegrationReportError(f"{label} is not a SHA-256 digest")
    return value


def _revision(value: str) -> str:
    if not isinstance(value, str) or len(value) != 40 or any(c not in _HEX for c in value):
        raise IntegrationReportError("source revision is not a Git commit ID")
    return value


def _regular(path: Path, label: str, *, limit: int = MAX_REPORT_BYTES) -> bytes:
    if path.is_symlink():
        raise IntegrationReportError(f"{label} is a symlink")
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise IntegrationReportError(f"{label} is not a bounded regular file")
        return path.read_bytes()
    except OSError as exc:
        raise IntegrationReportError(f"{label} is unavailable") from exc


def _root(path: str | Path, label: str) -> Path:
    candidate = Path(path)
    if candidate.is_symlink() or not candidate.is_dir():
        raise IntegrationReportError(f"{label} is not a directory")
    return candidate.resolve(strict=True)


def _selected(item: object, root: Path, label: str) -> dict[str, str]:
    if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
        raise IntegrationReportError(f"{label} pin is malformed")
    if not isinstance(item["path"], str):
        raise IntegrationReportError(f"{label} path is malformed")
    expected = _digest(item["sha256"], label)
    path = Path(item["path"])
    try:
        actual_path = path.resolve(strict=True)
    except OSError as exc:
        raise IntegrationReportError(f"{label} is unavailable") from exc
    try:
        relative = actual_path.relative_to(root)
    except ValueError as exc:
        raise IntegrationReportError(f"{label} is outside its selected root") from exc
    if not relative.parts or ".." in relative.parts or _sha(_regular(path, label)) != expected:
        raise IntegrationReportError(f"{label} bytes differ from the saved run")
    return {"path": relative.as_posix(), "sha256": expected}


def _git_revision(root: Path) -> str:
    try:
        return subprocess.run(("git", "rev-parse", "HEAD"), cwd=root,
                              capture_output=True, text=True, timeout=10,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise IntegrationReportError("selected source revision is unavailable") from exc


def _write_immutable(path: Path, contents: bytes) -> None:
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if _regular(path, "existing report") != contents:
            raise IntegrationReportError("existing report bytes differ")
        return
    with os.fdopen(fd, "wb") as stream:
        stream.write(contents)
        stream.flush()
        os.fsync(stream.fileno())


def _read_record(path: Path, label: str) -> dict:
    try:
        value = json.loads(_regular(path, label, limit=MAX_RECEIPT_BYTES))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise IntegrationReportError(f"{label} is not JSON") from exc
    if not isinstance(value, dict):
        raise IntegrationReportError(f"{label} is not an object")
    return value


def publish_saved_validation(*, receipt_path: str | Path, source_root: str | Path,
                             wrapper_root: str | Path, output_dir: str | Path,
                             published_at: str | None = None,
                             config_root: str | Path | None = None) -> tuple[Path, Path]:
    """Publish one historical execution with exact present-day selected pins."""
    core_root = _root(source_root, "source root")
    wrapper = _root(wrapper_root, "Wrapper root")
    config_base = _root(config_root, "config root") if config_root is not None else wrapper
    receipt_file = Path(receipt_path)
    receipt_raw = _regular(receipt_file, "saved validation", limit=MAX_RECEIPT_BYTES)
    saved = _read_record(receipt_file, "saved validation")
    neutral = saved.get("neutral_job")
    if not isinstance(neutral, dict) or neutral.get("schema") != "wrapper-neutral-validation/v1":
        raise IntegrationReportError("saved result has no neutral validation receipt")
    if _revision(neutral.get("source_revision")) != _git_revision(core_root):
        raise IntegrationReportError("selected source revision changed")
    for field in ("effective_job_digest", "core_digest", "source_list_digest"):
        _digest(neutral.get(field), field)
    config = _selected(neutral.get("config"), config_base, "config")
    try:
        authored_config = json.loads((config_base / config["path"]).read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise IntegrationReportError("selected config is not readable JSON") from exc
    if not isinstance(authored_config, dict):
        raise IntegrationReportError("selected config is not an object")
    authored_isa = authored_config.get("isa")
    if authored_isa is not None and not isinstance(authored_isa, dict):
        raise IntegrationReportError("authored ISA claim is malformed")
    selected_wrapper = _selected(neutral.get("wrapper"), wrapper, "wrapper")
    program = _selected(neutral.get("program"), wrapper, "program")
    data_program = (_selected(neutral["data_program"], wrapper, "data program")
                    if neutral.get("data_program") is not None else None)
    rtl = neutral.get("rtl")
    if not isinstance(rtl, list) or not rtl or len(rtl) > 256:
        raise IntegrationReportError("selected RTL list is missing or unbounded")
    sources = [_selected(item, core_root, f"RTL {index}") for index, item in enumerate(rtl)]
    if len({item["path"] for item in sources}) != len(sources):
        raise IntegrationReportError("selected RTL contains duplicate paths")
    include_dirs = neutral.get("include_dirs")
    if not isinstance(include_dirs, list) or len(include_dirs) > 64:
        raise IntegrationReportError("include directories are malformed")
    selected_includes = []
    for index, directory in enumerate(include_dirs):
        if not isinstance(directory, str):
            raise IntegrationReportError(f"include directory {index} is malformed")
        try:
            selected = Path(directory).resolve(strict=True)
        except OSError as exc:
            raise IntegrationReportError(f"include directory {index} is unavailable") from exc
        try:
            selected_includes.append(selected.relative_to(core_root).as_posix())
        except ValueError as exc:
            raise IntegrationReportError(f"include directory {index} is outside source root") from exc
    try:
        current_include_tree = snapshot_include_dirs(
            [str(core_root / path) for path in selected_includes])
    except (OSError, ValueError) as exc:
        raise IntegrationReportError("selected include tree is unavailable") from exc
    if current_include_tree != neutral.get("include_tree"):
        raise IntegrationReportError("selected include tree changed")
    commands = neutral.get("commands")
    if not isinstance(commands, list) or not commands or any(
            not isinstance(row, dict) or not isinstance(row.get("argv"), list)
            or not all(isinstance(arg, str) for arg in row["argv"])
            or type(row.get("returncode")) is not int for row in commands):
        raise IntegrationReportError("saved command evidence is malformed")
    execution = neutral.get("applied_execution")
    if not isinstance(execution, dict) or execution.get("backend") not in {"verilator", "ghdl"}:
        raise IntegrationReportError("saved execution policy is malformed")
    projected = from_legacy_result(saved)
    if projected.issues:
        raise IntegrationReportError("saved validation result is internally inconsistent")
    if projected.status_level not in {"smoke", "directed", "failed"}:
        raise IntegrationReportError("saved validation has no interpretable status")
    if projected.status_level in {"smoke", "directed"} and any(
            row["returncode"] != 0 for row in commands):
        raise IntegrationReportError("passing result includes a failed command")
    if published_at is None:
        published_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        timestamp = datetime.fromisoformat(published_at)
    except (TypeError, ValueError) as exc:
        raise IntegrationReportError("publication timestamp is invalid") from exc
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise IntegrationReportError("publication timestamp requires a timezone")
    try:
        receipt_relative = receipt_file.resolve(strict=True).relative_to(wrapper)
    except ValueError as exc:
        raise IntegrationReportError("saved validation is outside Wrapper root") from exc
    first_failure = (None if projected.status_level in {"smoke", "directed"} else
                     {"stage": projected.stage, "reason": projected.reason,
                      "stdout_tail": projected.stdout_tail,
                      "stderr_tail": projected.stderr_tail})
    if first_failure is not None:
        mismatch = (saved.get("directed_validation") or {}).get("first_mismatch")
        if mismatch is not None:
            first_failure["first_mismatch"] = mismatch
    artifacts = {"receipt": {"root": "wrapper", "path": receipt_relative.as_posix(),
                              "sha256": _sha(receipt_raw)},
                 "waveform": {"path_at_execution": projected.vcd_path,
                              "status": "not_retained_in_saved_receipt"}}
    observed_interface = {"status": "unavailable_in_neutral_receipt",
                          "bindings": None, "explicit_nulls": None,
                          "topology_uncertainty": None}
    failure = {"cause": "none" if first_failure is None else "unknown",
               "first_failure": first_failure, "review": None}
    review_pin = saved.get("phase5_failure_review")
    if review_pin is not None:
        if first_failure is None:
            raise IntegrationReportError("passing execution cannot carry a failure review")
        artifacts["failure_review"] = {"root": "wrapper",
                                       **_selected(review_pin, wrapper, "failure review")}
        review = _read_record(wrapper / artifacts["failure_review"]["path"],
                              "failure review")
        cause = review.get("cause")
        if (review.get("kind") != "wrapper-failure-review" or
                review.get("schema_version") != "1.0.0" or
                cause not in _FAILURE_BASIS or
                review.get("basis") not in _FAILURE_BASIS[cause] or
                review.get("first_failure_sha256") != _sha(_canonical(first_failure)) or
                not isinstance(review.get("reviewer"), str) or
                not review["reviewer"].strip()):
            raise IntegrationReportError("failure classification lacks a matching review")
        failure = {"cause": cause, "first_failure": first_failure,
                   "review": artifacts["failure_review"]}
    profile = {"backend": execution["backend"],
               "frontend_version": neutral.get("frontend_version"),
               "completion_rule": "saved_signature_observation",
               "expected_transactions": (saved.get("directed_validation") or {}).get("expected_events", []),
               "expected_transactions_status": "unavailable_without_directed_workload"}
    per_test = [{"test_id": f"{saved.get('processor')}-saved-validation",
                 "tests_package_id": None, "program_sha256": program["sha256"],
                 "data_program_sha256": data_program["sha256"] if data_program else None,
                 "timeout_seconds": execution.get("timeout_seconds"),
                 "simulation_cycles": execution.get("simulation_cycles"),
                 "status_level": projected.status_level}]
    capture = saved.get("phase5_capture")
    if capture is not None and projected.status_level != "directed":
        raise IntegrationReportError("new capture has no directed result")
    if projected.status_level == "directed":
        selected_profile = saved.get("phase5_profile")
        batch = saved.get("per_test_validation")
        selected_artifacts = saved.get("phase5_artifacts")
        if (not isinstance(capture, dict) or
                type(capture.get("selected_pin_count")) is not int or
                capture["selected_pin_count"] <= 0 or
                not isinstance(capture.get("started_at"), str) or
                not isinstance(capture.get("completed_at"), str) or
                not isinstance(selected_profile, dict) or
                not isinstance(batch, dict) or batch.get("schema_version") != "per-test-validation/v1" or
                not isinstance(batch.get("cases"), list) or len(batch["cases"]) != 1 or
                batch.get("first_failure") is not None or
                not isinstance(selected_artifacts, dict) or
                set(selected_artifacts) != {"ack_report", "waveform", "per_test_report"}):
            raise IntegrationReportError("directed case lacks one complete per-test receipt")
        try:
            started = datetime.fromisoformat(capture["started_at"])
            completed = datetime.fromisoformat(capture["completed_at"])
        except ValueError as exc:
            raise IntegrationReportError("directed capture time is malformed") from exc
        if (started.tzinfo is None or completed.tzinfo is None or
                started > completed):
            raise IntegrationReportError("directed capture time is malformed")
        row = batch["cases"][0]
        if (not isinstance(row, dict) or row.get("test_id") != selected_profile.get("test_id") or
                row.get("instruction_sha256") != program["sha256"] or
                row.get("data_sha256") != (data_program["sha256"] if data_program else None) or
                row.get("timeout") != execution.get("timeout_seconds") or
                row.get("simulation_cycles") != execution.get("simulation_cycles") or
                not isinstance(row.get("report"), dict) or
                row["report"].get("status_level") != "directed" or
                not isinstance(selected_profile.get("completion_rule"), str) or
                selected_profile.get("expected_ack_events") !=
                (saved.get("directed_validation") or {}).get("expected_events")):
            raise IntegrationReportError("directed case disagrees with its neutral job or oracle")
        for label, pin in selected_artifacts.items():
            artifacts[label] = {"root": "wrapper", **_selected(pin, wrapper, label)}
        if _read_record(wrapper / artifacts["per_test_report"]["path"],
                        "per-test artifact") != batch:
            raise IntegrationReportError("retained per-test artifact differs from saved receipt")
        interface_pin = saved.get("phase5_interface")
        if interface_pin is not None:
            artifacts["interface_evidence"] = {"root": "wrapper",
                                               **_selected(interface_pin, wrapper, "interface evidence")}
            interface = _read_record(wrapper / artifacts["interface_evidence"]["path"],
                                     "interface evidence")
            if (interface.get("kind") != "wrapper-selected-interface-evidence" or
                    interface.get("schema_version") != "1.0.0" or
                    interface.get("profile") != selected_profile.get("source_profile") or
                    interface.get("wrapper_sha256") != selected_wrapper["sha256"] or
                    interface.get("source_revision") != neutral["source_revision"] or
                    interface.get("status") != "source_verified_selected_fixture" or
                    not isinstance(interface.get("processor_bindings"), dict) or
                    interface.get("physical_storage") != "unknown"):
                raise IntegrationReportError("interface evidence disagrees with selected job")
            if interface["profile"] == "p1c-neorv32-t09-split":
                from core.neorv32_record_binding import CONNECTIONS
                cpu_sources = [item for item in sources if
                               item["path"] == "rtl/core/neorv32_cpu.vhd"]
                if (interface["processor_bindings"] != CONNECTIONS or
                        len(cpu_sources) != 1 or
                        interface.get("processor_source_sha256") != cpu_sources[0]["sha256"]):
                    raise IntegrationReportError("selected NEORV32 binding evidence differs")
            binding_source = interface.get("binding_source")
            prior_checkpoint = interface.get("prior_checkpoint")
            if not isinstance(binding_source, dict) or not isinstance(prior_checkpoint, dict):
                raise IntegrationReportError("interface source pins are malformed")
            _selected({"path": str(wrapper / binding_source.get("path", "")),
                       "sha256": binding_source.get("sha256")}, wrapper, "binding source")
            _selected({"path": str(wrapper / prior_checkpoint.get("path", "")),
                       "sha256": prior_checkpoint.get("sha256")}, wrapper, "prior checkpoint")
            observed_interface = {
                "status": interface["status"], "protocol": "native/custom",
                "route_support": interface.get("route_support"),
                "bindings": interface["processor_bindings"],
                "explicit_nulls": interface.get("explicit_nulls"),
                "external_roles": interface.get("external_roles"),
                "topology_uncertainty": {"physical_storage": "unknown"},
                "unsupported": interface.get("unsupported"),
                "evidence": artifacts["interface_evidence"],
            }
        profile = {**profile, **selected_profile,
                   "expected_transactions_status": "selected_directed_oracle"}
        per_test = [{"test_id": row["test_id"], "tests_package_id": None,
                     "program_sha256": program["sha256"],
                     "data_program_sha256": data_program["sha256"] if data_program else None,
                     "timeout_seconds": row["timeout"],
                     "simulation_cycles": row["simulation_cycles"],
                     "status_level": "directed", "first_failure": None}]
    body = {
        "kind": "processorci-wrapper-integration",
        "schema_version": REPORT_VERSION,
        "producer": {"tool": "processor_ci_wrapper", "version": REPORT_VERSION},
        "published_at": published_at,
        "execution_time": capture["completed_at"] if capture else None,
        "status": projected.status_level,
        "effective_job_digest": neutral["effective_job_digest"],
        "core_digest": neutral["core_digest"],
        "source_list_digest": neutral["source_list_digest"],
        "source_revision": neutral["source_revision"],
        "authored_isa": {"claim": authored_isa.get("claim") if authored_isa else None,
                         "authored_status": authored_isa.get("status") if authored_isa else None,
                         "provenance": "selected_core_config" if authored_isa else "not_authored",
                         "wrapper_validated_isa": None},
        "selected_inputs": {"config": config,
                            "config_root": "external" if config_root is not None else "wrapper",
                            "wrapper": selected_wrapper,
                            "program": program, "data_program": data_program,
                            "rtl": sources, "include_dirs": selected_includes,
                            "include_tree": neutral["include_tree"]},
        "execution": execution, "commands": commands,
        "validation_profile": profile,
        "observed_interface": observed_interface,
        "artifacts": artifacts,
        "validation": {"status_level": projected.status_level,
                       "legacy_status": projected.legacy_status,
                       "stage": projected.stage, "reason": projected.reason,
                       "smoke_only": projected.smoke_only,
                       "signature_found": projected.signature_found,
                       "transaction_validation": saved.get("transaction_validation"),
                       "directed_validation": saved.get("directed_validation"),
                       "per_test": per_test},
        "failure": failure,
        "provenance": {"receipt": {"root": "wrapper", "path": receipt_relative.as_posix(),
                                   "sha256": _sha(receipt_raw)},
                       "implementation_at_execution": neutral.get("implementation"),
                       "fresh_execution": capture is not None},
    }
    report_id = _sha(_canonical(body))
    report = {"report_id": report_id, **body}
    report_bytes = _canonical(report) + b"\n"
    if len(report_bytes) > MAX_REPORT_BYTES:
        raise IntegrationReportError("integration report exceeds byte limit")
    reference_body = {
        "kind": "processorci-wrapper-reference", "schema_version": REFERENCE_VERSION,
        "report_id": report_id, "report_sha256": _sha(report_bytes),
        "report_file": f"report-{report_id}.json",
        "effective_job_digest": neutral["effective_job_digest"],
        "core_config_sha256": config["sha256"],
        "source_revision": neutral["source_revision"],
        "wrapper_sha256": selected_wrapper["sha256"],
        "status_level": projected.status_level,
    }
    reference_id = _sha(_canonical(reference_body))
    reference = {"reference_id": reference_id, **reference_body}
    destination = Path(output_dir)
    if destination.is_symlink():
        raise IntegrationReportError("output directory is a symlink")
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    report_path = destination / reference_body["report_file"]
    reference_path = destination / f"reference-{reference_id}.json"
    _write_immutable(report_path, report_bytes)
    _write_immutable(reference_path, _canonical(reference) + b"\n")
    return report_path, reference_path


def verify_reference(*, reference_path: str | Path, source_root: str | Path,
                     wrapper_root: str | Path, consumer: str,
                     expected_job_digest: str, expected_config_sha256: str,
                     expected_source_revision: str,
                     expected_wrapper_sha256: str,
                     config_root: str | Path | None = None) -> IntegrationReference:
    """Reject stale bytes and incompatible identity before a consumer uses a report."""
    if consumer not in {"ntv", "inspector", "tests"}:
        raise IntegrationReportError("consumer is unsupported")
    reference_file = Path(reference_path)
    ref = _read_record(reference_file, "integration reference")
    if (ref.get("kind") != "processorci-wrapper-reference" or
            ref.get("schema_version") != REFERENCE_VERSION):
        raise IntegrationReportError("integration reference version is unsupported")
    reference_id = _digest(ref.get("reference_id"), "reference ID")
    reference_body = dict(ref)
    reference_body.pop("reference_id")
    if _sha(_canonical(reference_body)) != reference_id:
        raise IntegrationReportError("integration reference ID differs")
    report_id = _digest(ref.get("report_id"), "report ID")
    if ref.get("report_file") != f"report-{report_id}.json":
        raise IntegrationReportError("integration report path differs")
    report_file = reference_file.parent / ref["report_file"]
    report_raw = _regular(report_file, "integration report")
    if _sha(report_raw) != _digest(ref.get("report_sha256"), "report SHA-256"):
        raise IntegrationReportError("integration report bytes differ")
    report = _read_record(report_file, "integration report")
    if (report.get("kind") != "processorci-wrapper-integration" or
            report.get("schema_version") != REPORT_VERSION or
            report.get("report_id") != report_id):
        raise IntegrationReportError("integration report identity differs")
    report_body = dict(report)
    report_body.pop("report_id")
    if _sha(_canonical(report_body)) != report_id:
        raise IntegrationReportError("integration report ID differs")
    identity = (("effective_job_digest", expected_job_digest),
                ("core_config_sha256", expected_config_sha256),
                ("source_revision", expected_source_revision),
                ("wrapper_sha256", expected_wrapper_sha256))
    if any(ref.get(key) != (_revision(expected) if key == "source_revision" else
                            _digest(expected, key)) for key, expected in identity):
        raise IntegrationReportError("consumer expected identity differs")
    try:
        inputs = report["selected_inputs"]
        config_pin = inputs["config"]["sha256"]
        wrapper_pin = inputs["wrapper"]["sha256"]
        status_level = report["validation"]["status_level"]
    except (KeyError, TypeError) as exc:
        raise IntegrationReportError("integration report structure is malformed") from exc
    if (report["effective_job_digest"] != ref["effective_job_digest"] or
            report["source_revision"] != ref["source_revision"] or
            config_pin != ref["core_config_sha256"] or
            wrapper_pin != ref["wrapper_sha256"] or
            status_level != ref["status_level"] or
            report.get("status") != status_level):
        raise IntegrationReportError("reference and report disagree")
    core_root = _root(source_root, "source root")
    wrapper = _root(wrapper_root, "Wrapper root")
    config_kind = inputs.get("config_root", "wrapper")
    if config_kind not in {"wrapper", "external"}:
        raise IntegrationReportError("selected config root is malformed")
    if config_kind == "external" and config_root is None:
        raise IntegrationReportError("external config root is required")
    if config_kind == "wrapper" and config_root is not None:
        raise IntegrationReportError("unexpected external config root")
    config_base = _root(config_root, "config root") if config_root is not None else wrapper
    try:
        receipt_pin = report["provenance"]["receipt"]
        receipt_rel = receipt_pin["path"]
        if receipt_pin["root"] != "wrapper" or not isinstance(receipt_rel, str):
            raise IntegrationReportError("saved receipt reference is malformed")
        receipt_file = (wrapper / receipt_rel).resolve(strict=True)
        receipt_file.relative_to(wrapper)
        receipt_raw = _regular(receipt_file, "saved receipt", limit=MAX_RECEIPT_BYTES)
        if _sha(receipt_raw) != _digest(receipt_pin["sha256"], "saved receipt"):
            raise IntegrationReportError("saved receipt bytes are stale")
        receipt = json.loads(receipt_raw)
        if receipt["neutral_job"]["effective_job_digest"] != ref["effective_job_digest"]:
            raise IntegrationReportError("saved receipt job differs")
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        if isinstance(exc, IntegrationReportError):
            raise
        raise IntegrationReportError("saved receipt is unavailable or malformed") from exc
    if _git_revision(core_root) != ref["source_revision"]:
        raise IntegrationReportError("selected source revision is stale")
    for label in ("config", "wrapper", "program", "data_program"):
        item = inputs[label]
        if item is not None:
            base = config_base if label == "config" else wrapper
            _selected({"path": str(base / item["path"]), "sha256": item["sha256"]},
                      base, label)
    for index, item in enumerate(inputs["rtl"]):
        _selected({"path": str(core_root / item["path"]), "sha256": item["sha256"]},
                  core_root, f"RTL {index}")
    try:
        current_include_tree = snapshot_include_dirs(
            [str(core_root / part) for part in inputs["include_dirs"]])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise IntegrationReportError("selected include tree is unavailable") from exc
    if current_include_tree != inputs["include_tree"]:
        raise IntegrationReportError("selected include tree is stale")
    for label in ("ack_report", "waveform", "per_test_report", "interface_evidence",
                  "failure_review"):
        artifact = report.get("artifacts", {}).get(label)
        if artifact is not None:
            if (label == "waveform" and isinstance(artifact, dict) and
                    artifact.get("status") == "not_retained_in_saved_receipt"):
                continue
            if not isinstance(artifact, dict) or artifact.get("root") != "wrapper":
                raise IntegrationReportError(f"{label} artifact is malformed")
            _selected({"path": str(wrapper / artifact["path"]),
                       "sha256": artifact["sha256"]}, wrapper, label)
    interface_artifact = report.get("artifacts", {}).get("interface_evidence")
    if interface_artifact is not None:
        interface = _read_record(wrapper / interface_artifact["path"],
                                 "interface evidence")
        for label in ("binding_source", "prior_checkpoint"):
            pin = interface.get(label)
            if not isinstance(pin, dict):
                raise IntegrationReportError(f"{label} pin is malformed")
            _selected({"path": str(wrapper / pin.get("path", "")),
                       "sha256": pin.get("sha256")}, wrapper, label)
    return IntegrationReference(report_id, ref["effective_job_digest"],
                                ref["core_config_sha256"], ref["source_revision"],
                                ref["wrapper_sha256"], ref["status_level"], consumer)
