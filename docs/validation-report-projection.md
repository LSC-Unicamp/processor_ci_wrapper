# Wrapper-local ValidationReport projection (v1)

`core.validation_report.from_legacy_result` projects the existing unversioned
`core.hdl_process._result` dictionary into an immutable typed `ValidationReport`
with `schema_version = "validation-report/v1"`. It is a pure, optional adapter:
the validator and CLI still return their existing result. Nested transaction
and directed evidence are copied into read-only containers, so later changes
to the source record cannot alter the report.

## Status meaning

| `status_level` | Required legacy evidence | Meaning |
| --- | --- | --- |
| `smoke` | `status = pass`, `signature_found = true`, `smoke_only = true`, directed status absent, `unknown`, or `unsupported` | Signature success only. Trace consistency is evidence, not protocol or behavioral qualification. |
| `directed` | `status = pass`, `stage = directed`, `signature_found = true`, `smoke_only = false`, `directed_validation.status = passed` | Named directed workload passed its own validator. It does not certify a real core or all ISA tests. |
| `failed` | Recognized `_result` failure status with valid record fields | `missing_wrapper`, `missing_memory_file`, `compile_error`, `build_error`, `runtime_error`, `timeout`, `signature_missing`, or `directed_failed`. |
| `unknown` | Missing, malformed, contradictory, or unrecognized fields/status/version | No success claim. `issues` identifies the problem. |

The projection carries legacy `status`, `stage`, `reason`, command, output tails,
paths, signature flags, and complete transaction and directed evidence. The
legacy result has no seed, simulator version, or per-test provenance fields;
`seed`, `tool_version`, and `per_test_results` are therefore `None`. The
projection does not infer these from commands, workload IDs, trace lines, or
filesystem state.

## Compatibility rules

The adapter accepts only unversioned legacy mappings. A record with any
`schema_version`, including a future version, returns `unknown` with an
`unsupported_version` issue. `status`, `stage`, and `reason` must be nonempty
strings. Optional legacy identity, path, output, command, transaction, and
directed fields may be omitted; the corresponding report field is `None`.
An omitted command is distinct from an explicitly empty command. An omitted
directed record can still support signature smoke, but can never support a
directed pass. Omitted signature or smoke flags can never support any pass.
Malformed fields and contradictory success evidence return `unknown` with
issues. Recognized failures stay `failed` when valid; malformed failures
become `unknown`, never success. Unknown legacy statuses also become `unknown`.
The CLI's exceptional `error` record is produced outside `_result`; this
projection leaves it `unknown` with an `unknown_status` issue.
No compatibility default turns a missing or failed proof into success.

## Scope

This is one local P0-B prerequisite. Shared report approval, port/controller
semantics, and explicit old-config compatibility remain open under the original
P0-B ledger row. No new mandatory gate, production call-site switch, global
schema publication, P0-B closure, or CFG-02 equality claim follows from this
projection.
