"""Opt-in JSON shape and compatibility checks for the local v1 contracts."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from core.contract_json import contract_from_json, contract_to_json
from core.hdl_process import _result
from core.interface_plan import (
    ConnectionPlan, DirectBinding, InterfaceSpec, PortSpec, validate_direct_plan,
)
from core.validation_report import from_legacy_result


ROOT = Path(__file__).resolve().parents[1]


def test_interface_and_plan_round_trip_with_explicit_defaults():
    core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
        PortSpec("addr_o", "output", 32, "instruction"),
        PortSpec("ack_i", "input", 1, "instruction"),
    ))
    wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
        PortSpec("core_addr", "output", 32, "instruction"),
        PortSpec("core_ack", "input", 1, "instruction"),
    ))
    plan = ConnectionPlan("connection-plan/v1", (
        DirectBinding("core_addr", "addr_o"),
        DirectBinding("core_ack", "ack_i"),
    ))
    assert validate_direct_plan(core, wrapper, plan) == ()
    for value in (core, wrapper, plan):
        encoded = contract_to_json(value)
        assert encoded.endswith(b"\n") and not encoded.endswith(b"\n\n")
        assert contract_from_json(encoded) == value
        assert contract_to_json(contract_from_json(encoded)) == encoded

    old_spec = {"schema_version": "interface-spec/v1", "protocol": "wishbone-classic",
                "ports": [{"name": "ack_i", "direction": "input", "width": 1,
                           "role": "instruction"}]}
    old_plan = {"schema_version": "connection-plan/v1", "bindings": [
        {"wrapper_signal": "core_ack", "core_port": "ack_i"}]}
    assert contract_from_json(json.dumps(old_spec)).ports[0].required is True
    assert contract_from_json(json.dumps(old_plan)).bindings[0].operation == "identity"
    assert b'"required":true' in contract_to_json(contract_from_json(json.dumps(old_spec)))
    assert b'"operation":"identity"' in contract_to_json(contract_from_json(json.dumps(old_plan)))


@pytest.mark.parametrize("value", [
    {"schema_version": "interface-spec/v2", "protocol": "wishbone-classic", "ports": []},
    {"schema_version": "interface-spec/v1", "protocol": "wishbone-classic",
     "ports": [{"name": "a", "direction": "input", "width": True, "role": "data"}]},
    {"schema_version": "interface-spec/v1", "protocol": "wishbone-classic",
     "ports": [{"name": "a", "direction": "input", "width": 1, "role": "data"},
               {"name": "a", "direction": "input", "width": 1, "role": "data"}]},
    {"schema_version": "connection-plan/v1", "bindings": [], "unexpected": 0},
    {"schema_version": "connection-plan/v2", "bindings": []},
])
def test_invalid_or_future_typed_shape_fails_closed(value):
    with pytest.raises(ValueError):
        contract_from_json(json.dumps(value))


def test_duplicate_json_keys_and_nonfinite_evidence_fail_closed():
    with pytest.raises(ValueError, match="duplicate JSON key"):
        contract_from_json('{"schema_version":"connection-plan/v1",'
                           '"bindings":[],"bindings":[]}')
    with pytest.raises(ValueError, match="nonfinite"):
        contract_from_json('{"schema_version":"interface-spec/v1",'
                           '"protocol":"x","ports":NaN}')


def test_legacy_report_projection_round_trips_without_success_upgrade():
    legacy = _result(
        "synthetic", "wrapper.sv", "config.json", "pass", "runtime",
        "Signature found", "", command=["sim", ""], smoke_only=True,
        signature_found=True,
        transaction_validation={"b": [1, {"a": True}], "a": "same"},
    )
    report = from_legacy_result(legacy)
    assert report.status_level == "smoke"
    encoded = contract_to_json(report)
    restored = contract_from_json(encoded)
    assert restored == report
    assert contract_to_json(restored) == encoded
    legacy["transaction_validation"]["b"][1]["a"] = False
    assert restored.transaction_validation["b"][1]["a"] is True
    with pytest.raises(TypeError):
        restored.transaction_validation["b"][1]["a"] = False

    unknown = from_legacy_result({"status": "pass", "stage": "runtime",
                                  "reason": "missing proof"})
    assert contract_from_json(contract_to_json(unknown)).status_level == "unknown"
    forged = json.loads(encoded)
    forged["status_level"] = "directed"
    with pytest.raises(ValueError, match="directed report"):
        contract_from_json(json.dumps(forged))


def test_failed_report_and_nonfinite_serialization():
    failure = from_legacy_result(_result(
        "synthetic", "wrapper.sv", "config.json", "compile_error", "compile",
        "compiler failed", signature_found=False))
    assert contract_from_json(contract_to_json(failure)) == failure
    with pytest.raises(ValueError, match="finite JSON value"):
        contract_to_json(replace(failure, transaction_validation={"bad": float("nan")}))


def test_directed_report_preserves_proof_and_rejects_forged_status():
    directed = from_legacy_result(_result(
        "synthetic", "wrapper.sv", "config.json", "pass", "directed",
        "named workload passed", smoke_only=False, signature_found=True,
        directed_validation={"status": "passed", "observed_events": [{"addr": 4}]}))
    assert directed.status_level == "directed"
    assert contract_from_json(contract_to_json(directed)) == directed
    forged = json.loads(contract_to_json(directed))
    forged["directed_validation"]["status"] = "failed"
    with pytest.raises(ValueError, match="disagrees"):
        contract_from_json(json.dumps(forged))


def test_machine_readable_schemas_match_all_three_wire_shapes():
    jsonschema = pytest.importorskip("jsonschema")
    values = (
        InterfaceSpec("interface-spec/v1", "wishbone-classic", (
            PortSpec("ack_i", "input", 1, "instruction"),)),
        ConnectionPlan("connection-plan/v1", (DirectBinding("core_ack", "ack_i"),)),
        from_legacy_result(_result("p", "w", "c", "pass", "runtime", "ok",
                                   smoke_only=True, signature_found=True)),
    )
    names = ("interface-spec", "connection-plan", "validation-report")
    for value, name in zip(values, names):
        schema = json.loads((ROOT / "schema" / f"{name}-v1.schema.json").read_text())
        jsonschema.Draft202012Validator.check_schema(schema)
        document = json.loads(contract_to_json(value))
        jsonschema.validate(document, schema)
        document["extra"] = 1
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(document, schema)
