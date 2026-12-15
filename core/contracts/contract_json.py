"""Opt-in JSON codec for the existing Wrapper-local v1 typed contracts.

This module has no production call site. It preserves field meaning and
ordering; electrical and protocol validation remain with their existing
validators.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping

from core.interface_plan import ConnectionPlan, DirectBinding, InterfaceSpec, PortSpec
from core.validation_report import ReportIssue, ValidationReport, _freeze


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_ROLES = frozenset({"instruction", "data", "unified", "clock", "reset", "other"})
_LEVELS = frozenset({"unknown", "failed", "smoke", "directed"})
_DIRECTED_STATUSES = frozenset({"passed", "failed", "unknown", "unsupported"})
_FAILURES = frozenset({
    "missing_wrapper", "missing_memory_file", "compile_error", "build_error",
    "runtime_error", "timeout", "signature_missing", "directed_failed",
})
_REPORT_FIELDS = frozenset({
    "schema_version", "status_level", "legacy_status", "stage", "reason",
    "processor", "wrapper_path", "config_path", "stdout_tail", "stderr_tail",
    "command", "vcd_path", "smoke_only", "signature_found", "directed_status",
    "transaction_validation", "directed_validation", "seed", "tool_version",
    "per_test_results", "issues",
})


def _object(value: object, path: str, required: set[str], optional: set[str] | None = None) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{path} must be an object")
    missing = required - value.keys()
    extra = value.keys() - required - (optional or set())
    if missing or extra:
        raise ValueError(f"{path} has missing {sorted(missing)} or extra {sorted(extra)} fields")
    return value


def _string(value: object, path: str, *, nullable: bool = False,
            allow_empty: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or (not allow_empty and not value):
        raise ValueError(f"{path} must be a nonempty string")
    return value


def _identifier(value: object, path: str) -> str:
    text = _string(value, path)
    if not _IDENTIFIER.fullmatch(text):
        raise ValueError(f"{path} must be an HDL identifier")
    return text


def _array(value: object, path: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{path} must be an array")
    return value


def _json_value(value: object, path: str) -> object:
    """Copy JSON evidence, rejecting nonfinite numbers and nonstring keys."""
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError(f"{path} has a nonstring key")
        return {key: _json_value(item, f"{path}.{key}") for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item, f"{path}[{i}]") for i, item in enumerate(value)]
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    raise ValueError(f"{path} is not a finite JSON value")


def _port(value: object, path: str) -> PortSpec:
    row = _object(value, path, {"name", "direction", "width", "role"}, {"required"})
    name = _identifier(row["name"], f"{path}.name")
    direction = row["direction"]
    if direction not in ("input", "output"):
        raise ValueError(f"{path}.direction must be input or output")
    width = row["width"]
    if type(width) is not int or width <= 0:
        raise ValueError(f"{path}.width must be a positive integer")
    role = row["role"]
    if not isinstance(role, str) or role not in _ROLES:
        raise ValueError(f"{path}.role is unsupported")
    required = row.get("required", True)
    if type(required) is not bool:
        raise ValueError(f"{path}.required must be boolean")
    return PortSpec(name, direction, width, role, required)


def _interface(value: object) -> InterfaceSpec:
    row = _object(value, "$", {"schema_version", "protocol", "ports"})
    if row["schema_version"] != "interface-spec/v1":
        raise ValueError("unsupported InterfaceSpec version")
    protocol = _string(row["protocol"], "$.protocol")
    ports = tuple(_port(port, f"$.ports[{i}]") for i, port in enumerate(
        _array(row["ports"], "$.ports")))
    names = [port.name for port in ports]
    if len(names) != len(set(names)):
        raise ValueError("$.ports contains duplicate names")
    return InterfaceSpec("interface-spec/v1", protocol, ports)


def _plan(value: object) -> ConnectionPlan:
    row = _object(value, "$", {"schema_version", "bindings"})
    if row["schema_version"] != "connection-plan/v1":
        raise ValueError("unsupported ConnectionPlan version")
    bindings = []
    for index, value in enumerate(_array(row["bindings"], "$.bindings")):
        path = f"$.bindings[{index}]"
        item = _object(value, path, {"wrapper_signal", "core_port"}, {"operation"})
        bindings.append(DirectBinding(
            _identifier(item["wrapper_signal"], f"{path}.wrapper_signal"),
            _identifier(item["core_port"], f"{path}.core_port"),
            _string(item.get("operation", "identity"), f"{path}.operation"),
        ))
    # Duplicate drivers and unsupported operations are reported by
    # validate_direct_plan, which has both interface specifications.
    return ConnectionPlan("connection-plan/v1", tuple(bindings))


def _nullable_bool(value: object, path: str) -> bool | None:
    if value is not None and type(value) is not bool:
        raise ValueError(f"{path} must be boolean or null")
    return value


def _report(value: object) -> ValidationReport:
    row = _object(value, "$", set(_REPORT_FIELDS))
    if row["schema_version"] != "validation-report/v1":
        raise ValueError("unsupported ValidationReport version")
    level = row["status_level"]
    if not isinstance(level, str) or level not in _LEVELS:
        raise ValueError("$.status_level is unsupported")
    texts = {name: _string(row[name], f"$.{name}", nullable=True, allow_empty=True) for name in (
        "legacy_status", "stage", "reason", "processor", "wrapper_path",
        "config_path", "stdout_tail", "stderr_tail", "vcd_path",
        "directed_status", "tool_version")}
    if texts["directed_status"] is not None and texts["directed_status"] not in _DIRECTED_STATUSES:
        raise ValueError("$.directed_status is unsupported")
    command = row["command"]
    if command is not None:
        command = tuple(_string(part, f"$.command[{i}]", allow_empty=True) for i, part in enumerate(
            _array(command, "$.command")))
    smoke = _nullable_bool(row["smoke_only"], "$.smoke_only")
    signature = _nullable_bool(row["signature_found"], "$.signature_found")
    evidence = {}
    for name in ("transaction_validation", "directed_validation"):
        item = row[name]
        if item is not None and not isinstance(item, dict):
            raise ValueError(f"$.{name} must be an object or null")
        evidence[name] = _freeze(_json_value(item, f"$.{name}")) if item is not None else None
    directed = evidence["directed_validation"]
    if texts["directed_status"] is not None and (
            directed is None or directed.get("status") != texts["directed_status"]):
        raise ValueError("$.directed_status disagrees with directed evidence")
    seed = row["seed"]
    if seed is not None and type(seed) is not int:
        raise ValueError("$.seed must be an integer or null")
    per_test = row["per_test_results"]
    if per_test is not None:
        per_test = tuple(_freeze(_json_value(item, f"$.per_test_results[{i}]"))
                         for i, item in enumerate(_array(per_test, "$.per_test_results")))
    issues = []
    for index, value in enumerate(_array(row["issues"], "$.issues")):
        path = f"$.issues[{index}]"
        item = _object(value, path, {"code", "path", "message"})
        issues.append(ReportIssue(*(_string(item[name], f"{path}.{name}") for name in
                                    ("code", "path", "message"))))
    if level in ("smoke", "directed"):
        if (issues or texts["legacy_status"] != "pass" or signature is not True or
                not texts["stage"] or not texts["reason"]):
            raise ValueError("successful report lacks consistent legacy evidence")
        if level == "smoke" and (smoke is not True or
                                 texts["directed_status"] not in (None, "unknown", "unsupported")):
            raise ValueError("smoke report has inconsistent proof")
        if level == "directed" and (smoke is not False or texts["stage"] != "directed" or
                                    texts["directed_status"] != "passed"):
            raise ValueError("directed report has inconsistent proof")
    if level == "failed" and (issues or texts["legacy_status"] not in _FAILURES or
                               not texts["stage"] or not texts["reason"] or
                               texts["directed_status"] == "passed"):
        raise ValueError("failed report has inconsistent legacy evidence")
    return ValidationReport(
        schema_version="validation-report/v1", status_level=level,
        legacy_status=texts["legacy_status"], stage=texts["stage"],
        reason=texts["reason"], processor=texts["processor"],
        wrapper_path=texts["wrapper_path"], config_path=texts["config_path"],
        stdout_tail=texts["stdout_tail"], stderr_tail=texts["stderr_tail"],
        command=command, vcd_path=texts["vcd_path"], smoke_only=smoke,
        signature_found=signature, directed_status=texts["directed_status"],
        transaction_validation=evidence["transaction_validation"],
        directed_validation=evidence["directed_validation"], seed=seed,
        tool_version=texts["tool_version"], per_test_results=per_test,
        issues=tuple(issues),
    )


def _decode(value: object) -> InterfaceSpec | ConnectionPlan | ValidationReport:
    if not isinstance(value, dict):
        raise ValueError("contract must be a JSON object")
    version = value.get("schema_version")
    if version == "interface-spec/v1":
        return _interface(value)
    if version == "connection-plan/v1":
        return _plan(value)
    if version == "validation-report/v1":
        return _report(value)
    raise ValueError(f"unsupported contract version: {version!r}")


def _encode(value: InterfaceSpec | ConnectionPlan | ValidationReport) -> dict:
    if isinstance(value, InterfaceSpec):
        return {"schema_version": value.schema_version, "protocol": value.protocol,
                "ports": [vars(port).copy() for port in value.ports]}
    if isinstance(value, ConnectionPlan):
        return {"schema_version": value.schema_version,
                "bindings": [vars(binding).copy() for binding in value.bindings]}
    if isinstance(value, ValidationReport):
        result = {name: _json_value(getattr(value, name), f"$.{name}")
                  for name in _REPORT_FIELDS - {"issues"}}
        result["issues"] = [vars(issue).copy() for issue in value.issues]
        return result
    raise ValueError("expected InterfaceSpec, ConnectionPlan, or ValidationReport")


def contract_to_json(value: InterfaceSpec | ConnectionPlan | ValidationReport) -> bytes:
    """Return one stable UTF-8 JSON record with all dataclass defaults explicit."""
    raw = _encode(value)
    _decode(raw)
    return (json.dumps(raw, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def contract_from_json(payload: bytes | str) -> InterfaceSpec | ConnectionPlan | ValidationReport:
    """Parse only the three exact v1 objects; reject duplicate JSON keys."""
    if not isinstance(payload, (bytes, str)):
        raise ValueError("JSON contract payload must be bytes or string")

    def unique(pairs: list[tuple[str, object]]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def nonfinite(token: str) -> None:
        raise ValueError(f"nonfinite JSON number: {token}")

    try:
        return _decode(json.loads(payload, object_pairs_hook=unique,
                                  parse_constant=nonfinite))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON contract: {exc}") from exc
