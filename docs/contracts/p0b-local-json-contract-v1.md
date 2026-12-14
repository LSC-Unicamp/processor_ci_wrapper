# Wrapper-local typed JSON contract v1

Foundation `49e574e3404ff108b63dd2303c9fbb37fdd106ec`. This opt-in
prerequisite gives the existing `InterfaceSpec`, `ConnectionPlan`, and
`ValidationReport` dataclasses explicit machine-readable JSON shapes:

- `schema/interface-spec-v1.schema.json`
- `schema/connection-plan-v1.schema.json`
- `schema/validation-report-v1.schema.json`

`core.contract_json.contract_to_json` emits one UTF-8 JSON record with sorted
keys, compact separators, and a final newline. It emits the dataclass's
`required` and `operation` defaults explicitly. `contract_from_json` accepts
only exact v1 version strings, rejects extra fields, duplicate JSON keys,
nonfinite numbers, invalid names/widths/roles, and malformed report fields.
The codec copies nested report evidence into immutable containers. Unknown or
inconsistent report status cannot become `smoke` or `directed` through JSON
deserialization.

For compatibility with the existing direct dataclasses, an input v1 port may
omit `required` and receives `true`; an input v1 binding may omit `operation`
and receives `identity`. Serialized output always states both values. The
existing `from_legacy_result` projection remains the only adapter for
unversioned validator results. Missing legacy proof stays `unknown` and its
issues remain visible after a JSON round trip. The existing CLI/default
output paths do not call this codec, so their bytes and status behavior are
unchanged.

This contract represents only fields already present in the local typed
objects. `validate_direct_plan` still decides duplicate drivers, role/width
agreement, and whether an operation or protocol is supported in a particular
binding. The JSON codec requires a syntactically valid versioned object; it
does not infer clock/reset polarity, address units, endian, mask, physical
memory or completion semantics. The three local JSON Schemas describe the
wire shapes; the codec additionally checks duplicate port names and report
evidence consistency. These schemas have no shared CFG approval or production
call site.

The focused command passed 20 tests and eight subtests:

```bash
python -m pytest -q tests/test_contract_json.py tests/test_interface_plan.py tests/test_validation_report.py
```

The tests cover stable round trips, explicit v1 defaults, existing smoke,
directed, failed and unknown legacy projections, immutable evidence, JSON
Schema validity, and fail-closed malformed/future records. No simulator or
model was run. P0-B remains Open for reviewed electrical semantics, broader
legacy configuration compatibility, and shared contract decisions.
