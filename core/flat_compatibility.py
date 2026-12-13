"""Opt-in, model-free projection of legacy Wrapper input states.

No production command calls this module. Missing core port evidence never becomes
an inferred InterfaceSpec or a successful ValidationReport.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import re
from typing import Mapping

from core.contract_json import contract_to_json
from core.interface_plan import (
    ConnectionPlan, DirectBinding, InterfaceSpec, validate_direct_plan,
)
from core.validation_report import ReportIssue, ValidationReport


SCHEMA_VERSION = "wrapper-flat-compatibility/v1"
_FIELDS = (
    "bus_type", "two_memory", "interface", "interface_sv", "connections",
    "connections_sv", "clock", "reset", "address", "address_unit",
    "endianness", "mask", "byte_enable", "files", "sim_files",
    "language_version", "work_library", "extra_flags", "simulation_extra_flags",
)
_ELECTRICAL_FIELDS = ("clock", "reset", "address", "address_unit", "endianness", "mask", "byte_enable")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")

# This is a responder/fixture profile, not a default for arbitrary core RTL.
CLASSIC_SV_PROFILE = {
    "id": "synthetic-classic32-sv-direct-v1",
    "responder_ports": {
        "clk": "input:1", "cyc_i": "input:1", "stb_i": "input:1",
        "we_i": "input:1", "sel_i": "input:4", "addr_i": "input:32",
        "data_i": "input:32", "data_o": "output:32", "ack_o": "output:1",
        "cancel_n": "optional_input:1; not_a_reset_port",
    },
    "clock": "rising_edge_responder_write; one_bit_input_if_declared",
    "reset": "unsupported_memory_responder_has_no_reset_port",
    "address_unit": "byte",
    "address_base_byte": 0,
    "address_alignment": "four_bytes_only_when_strict_address_checks_enabled",
    "default_out_of_range": "legacy_truncated_word_index",
    "endianness": "general_core_endianness_unsupported",
    "mask": "four_byte_lanes; select_bit_j_enables_data_bits_8j_through_8j_plus_7",
    "controller": "core_request_master; responder_ACK_on_cyc_and_stb; default_combinational_ACK_and_edge_write",
    "physical_storage": "unknown",
}


@dataclass(frozen=True)
class FieldState:
    presence: str  # absent, null, value
    value: object


@dataclass(frozen=True)
class FlatCompatibilityProjection:
    schema_version: str
    status: str
    fields: Mapping[str, FieldState]
    selected_interface_key: str
    selected_connections_key: str
    legacy_two_memory: bool | None
    selected_second_interface: bool | None
    physical_storage: str
    electrical: Mapping[str, object]
    route_defaults: Mapping[str, object]
    core_interface: InterfaceSpec | None
    wrapper_interface: InterfaceSpec | None
    connection_plan: ConnectionPlan | None
    validation_report: ValidationReport

    def to_record(self) -> dict[str, object]:
        """Expose all omission/null/default decisions in stable JSON shape."""
        def typed(value: object) -> object:
            return None if value is None else json.loads(contract_to_json(value))

        return {
            "schema_version": self.schema_version,
            "status": self.status,
            "fields": {name: {"presence": state.presence, "value": deepcopy(state.value)}
                       for name, state in self.fields.items()},
            "selected_interface_key": self.selected_interface_key,
            "selected_connections_key": self.selected_connections_key,
            "legacy_two_memory": self.legacy_two_memory,
            "selected_second_interface": self.selected_second_interface,
            "physical_storage": self.physical_storage,
            "electrical": deepcopy(dict(self.electrical)),
            "route_defaults": deepcopy(dict(self.route_defaults)),
            "core_interface": typed(self.core_interface),
            "wrapper_interface": typed(self.wrapper_interface),
            "connection_plan": typed(self.connection_plan),
            "validation_report": typed(self.validation_report),
        }


def project_flat_config(
    config: Mapping[str, object], *, is_vhdl: bool,
    core_interface: InterfaceSpec | None = None,
    wrapper_interface: InterfaceSpec | None = None,
) -> FlatCompatibilityProjection:
    """Classify old flat input without model inference or fabricated wiring.

    A direct plan requires authored Wishbone metadata, authored plain-name
    connections, and independently supplied typed core/wrapper port evidence.
    All outcomes carry an unknown v1 report because no validation ran.
    """
    if not isinstance(config, Mapping) or any(not isinstance(k, str) for k in config):
        raise ValueError("flat config must be an object with string keys")
    if type(is_vhdl) is not bool:
        raise ValueError("is_vhdl must be boolean")
    try:
        detached = json.loads(json.dumps(dict(config), allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ValueError("flat config must contain JSON values") from exc

    fields = {name: FieldState(
        "absent" if name not in detached else "null" if detached[name] is None else "value",
        deepcopy(detached.get(name))) for name in _FIELDS}
    interface_key = "interface" if is_vhdl or "interface_sv" not in detached else "interface_sv"
    connections_key = "connections" if is_vhdl or "connections_sv" not in detached else "connections_sv"
    issues: list[ReportIssue] = []

    def issue(code: str, path: str, message: str) -> None:
        issues.append(ReportIssue(code, path, message))

    legacy_two_memory = detached.get("two_memory")
    if "two_memory" in detached and type(legacy_two_memory) is not bool:
        issue("invalid_legacy_field", "two_memory", "Expected a boolean legacy metadata value.")
        legacy_two_memory = None
    selected_interface = detached.get(interface_key)
    selected_connections = detached.get(connections_key)
    second_interface: bool | None = None
    status = "requires_inference"
    selected_entries = detached.get("files") or detached.get("sim_files") or []
    source_key = ("files" if detached.get("files") else
                  "sim_files" if detached.get("sim_files") else None)
    tagged_vhdl_sources = (isinstance(selected_entries, list) and
                           any(isinstance(entry, dict) for entry in selected_entries))
    vhdl_standard = None
    vhdl_standard_source = "not_applicable"
    if is_vhdl:
        if tagged_vhdl_sources and detached.get("language_version"):
            vhdl_standard = detached["language_version"]
            vhdl_standard_source = "authored_language_version_with_tagged_sources"
        else:
            vhdl_standard = "08"
            vhdl_standard_source = "validator_default"
    route_defaults: dict[str, object] = {
        "schema_version": "wrapper-flat-route-defaults/v1",
        "generation": {
            "source_list": {
                "selected_key": source_key,
                "selection_rule": "truthy_files_else_truthy_sim_files_else_empty_list",
            },
            "selected_interface": {
                "key": interface_key,
                "missing": "model_inference_up_to_three_attempts",
                "present_null": "field_error",
            },
            "selected_connections": {
                "key": connections_key,
                "missing_or_null": "model_inference_up_to_three_attempts",
                "explicit_null_map_entry": "preserved_no_automatic_tie_off",
            },
            "second_interface": {
                "value": None,
                "source": "selected_interface.memory_interface_or_unresolved_inference",
                "root_two_memory_used": False,
            },
            "simulation_mode": {
                "value": "compatibility",
                "source": "validator_default_not_forwarded_by_generation",
            },
            "vhdl_standard": {
                "value": vhdl_standard,
                "source": vhdl_standard_source,
                "authored_language_version_forwarded": bool(
                    is_vhdl and tagged_vhdl_sources and detached.get("language_version")),
            },
        },
        "model_free_validate_cli": {
            "reads_flat_core_config": False,
            "simulation_mode_if_omitted": "compatibility",
            "second_memory_if_omitted": False,
            "vhdl_standard_if_omitted": "08_if_vhdl",
        },
        "bundled_responder": {
            "scope": "SV_or_VHDL_harness_defaults_not_core_electrical_defaults",
            "effective_status": "conditional_on_selected_harness_and_compile_flags",
            "parameters": ({
                "MEMORY_SIZE": 4096,
                "DATA_WIDTH": 32,
                "ACK_DELAY_CYCLES": 0,
                "STRICT_ADDRESS_CHECKS": False,
                "ACK_DELAY_SEED": 0,
                "CANCEL_ON_RESET": False,
            } if not is_vhdl else {
                "MEMORY_SIZE": 4096,
                "DATA_WIDTH_FIXED_BITS": 32,
                "ACK_DELAY_CYCLES": "unsupported_no_VHDL_parameter",
                "STRICT_ADDRESS_CHECKS": "unsupported_no_VHDL_parameter",
                "ACK_DELAY_SEED": "unsupported_no_VHDL_parameter",
                "CANCEL_ON_RESET": "unsupported_no_VHDL_parameter",
            }),
        },
    }
    electrical: dict[str, object] = {
        "schema_version": "wrapper-electrical-decision/v1",
        "profile_status": "unavailable",
        "profile": None,
        "authored_fields": {name: fields[name].presence for name in _ELECTRICAL_FIELDS},
    }
    for name in _ELECTRICAL_FIELDS:
        if fields[name].presence != "absent":
            issue("unqualified_electrical_field", name,
                  "No flat electrical field is admitted without a profile-specific contract.")

    bus: str | None = None
    if interface_key not in detached:
        issue("requires_inference", interface_key, "No authored selected interface exists.")
    elif not isinstance(selected_interface, dict):
        issue("invalid_selected_interface", interface_key, "Authored interface must be an object.")
        status = "unsupported"
    else:
        for field in ("bus_type", "memory_interface"):
            value = selected_interface.get(field)
            if not isinstance(value, str) or not value.strip():
                issue("invalid_selected_interface", f"{interface_key}.{field}",
                      "Expected a nonempty string.")
                status = "unsupported"
        if status != "unsupported":
            bus = selected_interface["bus_type"]
            memory_interface = selected_interface["memory_interface"]
            if memory_interface not in ("Single", "Dual"):
                issue("unsupported_topology", f"{interface_key}.memory_interface",
                      "Only Single or Dual interface labels are classified.")
                status = "unsupported"
            else:
                second_interface = memory_interface == "Dual"
                route_defaults["generation"]["second_interface"]["value"] = second_interface
            if bus != "Wishbone":
                issue("unsupported_protocol", f"{interface_key}.bus_type",
                      "Only selected Wishbone can enter the direct v1 plan.")
                status = "unsupported"
            elif not is_vhdl:
                electrical["profile_status"] = "synthetic_sv_candidate_requires_port_evidence"
                electrical["profile"] = deepcopy(CLASSIC_SV_PROFILE)
            else:
                issue("unsupported_electrical_profile", interface_key,
                      "The bounded classic electrical defaults are SV-only.")
                status = "unsupported"

    plan: ConnectionPlan | None = None
    admitted_core: InterfaceSpec | None = None
    admitted_wrapper: InterfaceSpec | None = None
    if status != "unsupported" and bus == "Wishbone":
        if selected_connections is None:
            issue("requires_inference", connections_key, "No authored selected connections exist.")
            status = "requires_inference"
        elif not isinstance(selected_connections, dict):
            issue("invalid_selected_connections", connections_key, "Connections must be an object.")
            status = "unsupported"
        else:
            bindings: list[DirectBinding] = []
            for signal, port in selected_connections.items():
                if (not isinstance(signal, str) or not _IDENTIFIER.fullmatch(signal)
                        or not isinstance(port, str) or not _IDENTIFIER.fullmatch(port)):
                    issue("unsupported_connection", f"{connections_key}.{signal}",
                          "Direct v1 requires a plain signal and port name; null is not a tie-off.")
                    status = "unsupported"
                    continue
                bindings.append(DirectBinding(signal, port))
            if not bindings:
                issue("unsupported_connection", connections_key,
                      "A direct plan requires at least one authored binding.")
                status = "unsupported"
            if status != "unsupported" and (
                    core_interface is None or wrapper_interface is None):
                issue("requires_port_evidence", connections_key,
                      "Both independently observed typed port sets are required.")
                status = "requires_port_evidence"
            elif status != "unsupported" and (
                    not isinstance(core_interface, InterfaceSpec)
                    or not isinstance(wrapper_interface, InterfaceSpec)):
                issue("invalid_port_evidence", connections_key,
                      "Port evidence must use both typed v1 interface objects.")
                status = "unsupported"
            elif status != "unsupported":
                candidate = ConnectionPlan("connection-plan/v1", tuple(bindings))
                problems = validate_direct_plan(core_interface, wrapper_interface, candidate)
                if problems:
                    for problem in problems:
                        issue(problem.code, problem.path, problem.message)
                    status = "unsupported"
                else:
                    plan = candidate
                    admitted_core = core_interface
                    admitted_wrapper = wrapper_interface
                    status = "ready_direct_plan"
                    electrical["profile_status"] = "bounded_synthetic_sv_classic"

    if issues and status == "ready_direct_plan":
        status = "unsupported"
        plan = admitted_core = admitted_wrapper = None
    if issues and status not in ("unsupported", "requires_port_evidence"):
        status = "requires_inference" if all(i.code == "requires_inference" for i in issues) else "unsupported"
    if status == "unsupported":
        electrical["profile_status"] = "unavailable_due_to_unsupported_input"
    report = ValidationReport(
        schema_version="validation-report/v1", status_level="unknown",
        legacy_status=None, stage="compatibility_projection", reason=status,
        processor=None, wrapper_path=None, config_path=None,
        stdout_tail=None, stderr_tail=None, command=None, vcd_path=None,
        smoke_only=None, signature_found=None, directed_status=None,
        transaction_validation=None, directed_validation=None, seed=None,
        tool_version=None, per_test_results=None, issues=tuple(issues),
    )
    return FlatCompatibilityProjection(
        SCHEMA_VERSION, status, fields, interface_key, connections_key,
        legacy_two_memory, second_interface, "unknown", electrical, route_defaults,
        admitted_core, admitted_wrapper, plan, report,
    )
