"""Pure, Wrapper-local projection of the legacy validator result."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, Mapping


SCHEMA_VERSION = "validation-report/v1"
StatusLevel = Literal["unknown", "failed", "smoke", "directed"]


@dataclass(frozen=True)
class ReportIssue:
    code: str
    path: str
    message: str


@dataclass(frozen=True)
class ValidationReport:
    schema_version: str
    status_level: StatusLevel
    legacy_status: str | None
    stage: str | None
    reason: str | None
    processor: str | None
    wrapper_path: str | None
    config_path: str | None
    stdout_tail: str | None
    stderr_tail: str | None
    command: tuple[str, ...] | None
    vcd_path: str | None
    smoke_only: bool | None
    signature_found: bool | None
    directed_status: str | None
    transaction_validation: Mapping[str, object] | None
    directed_validation: Mapping[str, object] | None
    seed: int | None
    tool_version: str | None
    per_test_results: tuple[object, ...] | None
    issues: tuple[ReportIssue, ...]


def _freeze(value: object) -> object:
    """Detach JSON-shaped evidence and make all nested containers read-only."""
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("Evidence mappings require string keys.")
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ValueError("Evidence must contain JSON-shaped values.")


def from_legacy_result(result: object) -> ValidationReport:
    """Project an unversioned ``hdl_process._result`` record, failing closed."""
    issues: list[ReportIssue] = []

    def add(code: str, path: str, message: str) -> None:
        issues.append(ReportIssue(code, path, message))

    if not isinstance(result, Mapping):
        add("invalid_result", "$", "Legacy result must be a mapping.")
        result = {}

    if "schema_version" in result:
        add("unsupported_version", "schema_version",
            "Adapter accepts only unversioned legacy results.")

    def string(key: str, *, required: bool = False) -> str | None:
        value = result.get(key)
        if value is None and not required and key not in result:
            return None
        if not isinstance(value, str) or (required and not value):
            add("invalid_field", key, "Expected a nonempty string." if required else "Expected a string.")
            return None
        return value

    def boolean(key: str) -> bool | None:
        if key not in result:
            return None
        value = result[key]
        if type(value) is not bool:
            add("invalid_field", key, "Expected a boolean.")
            return None
        return value

    status = string("status", required=True)
    stage = string("stage", required=True)
    reason = string("reason", required=True)
    smoke = boolean("smoke_only")
    signature = boolean("signature_found")

    command: tuple[str, ...] | None = None
    if "command" in result:
        value = result["command"]
        if isinstance(value, (list, tuple)) and all(isinstance(part, str) for part in value):
            command = tuple(value)
        else:
            add("invalid_field", "command", "Expected a sequence of command strings.")

    def evidence(key: str) -> Mapping[str, object] | None:
        if key not in result:
            return None
        value = result[key]
        if not isinstance(value, Mapping) or not all(isinstance(k, str) for k in value):
            add("invalid_field", key, "Expected a mapping with string keys.")
            return None
        try:
            return _freeze(value)  # type: ignore[return-value]
        except ValueError as exc:
            add("invalid_field", key, str(exc))
            return None

    transaction = evidence("transaction_validation")
    directed = evidence("directed_validation")
    directed_status: str | None = None
    if directed is not None:
        candidate = directed.get("status")
        if candidate not in ("passed", "failed", "unknown", "unsupported"):
            add("invalid_directed_status", "directed_validation.status",
                "Expected passed, failed, unknown, or unsupported.")
        else:
            directed_status = candidate

    failures = {
        "missing_wrapper", "missing_memory_file", "compile_error", "build_error",
        "runtime_error", "timeout", "signature_missing", "directed_failed",
    }
    level: StatusLevel = "unknown"
    if status == "pass":
        if signature is not True:
            add("inconsistent_pass", "signature_found", "Pass requires a found signature.")
        elif directed_status == "passed" and smoke is False:
            if stage != "directed":
                add("inconsistent_pass", "stage", "Directed pass requires directed stage.")
            else:
                level = "directed"
        elif smoke is True and directed_status in (None, "unknown", "unsupported"):
            level = "smoke"
        else:
            add("inconsistent_pass", "smoke_only", "Pass lacks a consistent smoke or directed proof.")
    elif status in failures:
        level = "failed"
        if directed_status == "passed":
            add("inconsistent_failure", "directed_validation.status",
                "A failed result cannot carry directed passed evidence.")
    elif status is not None:
        add("unknown_status", "status", "Unrecognized legacy result status.")

    processor = string("processor")
    wrapper_path = string("wrapper_path")
    config_path = string("config_path")
    stdout_tail = string("stdout_tail")
    stderr_tail = string("stderr_tail")
    vcd_path = string("vcd_path")

    # Any malformed or contradictory record remains unknown, even if its
    # surface status says pass. A failure never acquires a success level.
    if issues:
        level = "unknown"

    return ValidationReport(
        schema_version=SCHEMA_VERSION, status_level=level,
        legacy_status=status, stage=stage, reason=reason,
        processor=processor, wrapper_path=wrapper_path,
        config_path=config_path, stdout_tail=stdout_tail,
        stderr_tail=stderr_tail, command=command,
        vcd_path=vcd_path, smoke_only=smoke, signature_found=signature,
        directed_status=directed_status, transaction_validation=transaction,
        directed_validation=directed, seed=None, tool_version=None,
        per_test_results=None, issues=tuple(issues),
    )
