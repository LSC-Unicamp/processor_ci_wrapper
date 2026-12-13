"""Finite P0-B flat-input projection checks; no model or HDL work."""

import json
from pathlib import Path

from jsonschema import validate

from core.flat_compatibility import SCHEMA_VERSION, project_flat_config
from core.interface_plan import InterfaceSpec, PortSpec


ROOT = Path(__file__).resolve().parents[1]


def _typed_ports():
    core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
        PortSpec("addr_o", "output", 32, "instruction"),
        PortSpec("ack_i", "input", 1, "instruction"),
    ))
    wrapper = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
        PortSpec("core_addr", "output", 32, "instruction"),
        PortSpec("core_ack", "input", 1, "instruction"),
    ))
    return core, wrapper


def test_five_historical_flat_states_load_without_inferred_electrical_contract():
    audit = json.loads((ROOT / "docs/p0b-old-config-compatibility-2026-12-13.json").read_text())
    expected = {"ibex": "requires_inference", "vexriscv_minimal": "requires_inference",
                "neorv32": "unsupported", "F03x": "unsupported", "T02x": "unsupported"}
    for row in audit["cases"]:
        flat = {name: field["value"] for name, field in row["root_fields"].items()
                if field["presence"] == "present"}
        projection = project_flat_config(flat, is_vhdl=row["id"] in ("neorv32", "F03x", "T02x"))
        record = projection.to_record()
        assert record["schema_version"] == SCHEMA_VERSION
        assert record["status"] == expected[row["id"]]
        assert record["fields"]["two_memory"]["value"] == row["root_fields"]["two_memory"]["value"]
        assert record["fields"]["interface"]["presence"] == (
            "value" if row["root_fields"]["interface"]["presence"] == "present" else "absent")
        assert all(record["fields"][name]["presence"] == "absent" for name in (
            "clock", "reset", "address_unit", "endianness", "mask"))
        assert record["electrical"]["profile"] is None
        assert record["physical_storage"] == "unknown"
        assert record["core_interface"] is None and record["connection_plan"] is None
        assert record["validation_report"]["status_level"] == "unknown"
        route = record["route_defaults"]
        assert route["schema_version"] == "wrapper-flat-route-defaults/v1"
        assert route["generation"]["simulation_mode"]["value"] == "compatibility"
        assert route["generation"]["second_interface"]["value"] == record[
            "selected_second_interface"]
        assert route["generation"]["second_interface"]["root_two_memory_used"] is False
        assert route["model_free_validate_cli"]["reads_flat_core_config"] is False
        assert route["bundled_responder"]["parameters"]["MEMORY_SIZE"] == 4096
        assert route["generation"]["vhdl_standard"]["value"] == (
            "08" if row["id"] in ("neorv32", "F03x", "T02x") else None)
        if row["id"] in ("neorv32", "F03x", "T02x"):
            assert record["selected_second_interface"] is True
            assert record["legacy_two_memory"] is False
        if row["id"] == "T02x":
            authored = record["fields"]["connections"]["value"]
            assert authored["core_we"] is None and authored["core_sel"] is None
            assert authored["core_data_out"] is None


def test_selected_classic_direct_plan_requires_supplied_port_evidence_and_stays_unvalidated():
    core, wrapper = _typed_ports()
    flat = {"interface": {"bus_type": "Wishbone", "memory_interface": "Dual"},
            "connections": {"core_addr": "addr_o", "core_ack": "ack_i"},
            "two_memory": False}
    missing = project_flat_config(flat, is_vhdl=False)
    assert missing.status == "requires_port_evidence" and missing.connection_plan is None
    selected = project_flat_config(flat, is_vhdl=False,
                                   core_interface=core, wrapper_interface=wrapper)
    record = selected.to_record()
    assert record["status"] == "ready_direct_plan"
    assert record["selected_second_interface"] is True
    assert record["legacy_two_memory"] is False
    assert record["physical_storage"] == "unknown"
    assert record["electrical"]["profile"]["address_unit"] == "byte"
    assert record["electrical"]["profile"]["reset"].startswith("unsupported")
    assert record["validation_report"]["status_level"] == "unknown"
    assert record["validation_report"]["signature_found"] is None
    for key, schema_name in (("core_interface", "interface-spec"),
                             ("wrapper_interface", "interface-spec"),
                             ("connection_plan", "connection-plan"),
                             ("validation_report", "validation-report")):
        schema = json.loads((ROOT / "schema" / f"{schema_name}-v1.schema.json").read_text())
        validate(record[key], schema)
    assert project_flat_config(flat, is_vhdl=False,
        core_interface=core, wrapper_interface=wrapper).to_record() == record


def test_null_malformed_and_conflicting_metadata_fail_closed_without_tieoffs():
    core, wrapper = _typed_ports()
    base = {"interface": {"bus_type": "Wishbone", "memory_interface": "Single"},
            "connections": {"core_addr": "addr_o", "core_ack": "ack_i"}}
    variants = (
        ({**base, "interface_sv": None}, "invalid_selected_interface"),
        ({**base, "connections_sv": {"core_addr": None}}, "unsupported_connection"),
        ({**base, "connections": {}}, "unsupported_connection"),
        ({**base, "clock": "rising"}, "unqualified_electrical_field"),
        ({**base, "two_memory": None}, "invalid_legacy_field"),
        ({**base, "interface": {"bus_type": "Wishbone"}}, "invalid_selected_interface"),
        ({**base, "interface": {"bus_type": "Custom", "memory_interface": "Dual"}},
         "unsupported_protocol"),
    )
    for flat, code in variants:
        result = project_flat_config(flat, is_vhdl=False,
                                     core_interface=core, wrapper_interface=wrapper)
        assert result.status == "unsupported"
        assert result.connection_plan is None
        assert result.validation_report.status_level == "unknown"
        assert code in {issue.code for issue in result.validation_report.issues}
    wrong_core = InterfaceSpec("interface-spec/v1", "wishbone-classic", (
        PortSpec("addr_o", "output", 64, "instruction"),
        PortSpec("ack_i", "input", 1, "instruction"),
    ))
    wrong = project_flat_config(base, is_vhdl=False,
                                core_interface=wrong_core, wrapper_interface=wrapper)
    assert wrong.status == "unsupported"
    assert "width_mismatch" in {issue.code for issue in wrong.validation_report.issues}


def test_route_defaults_respect_truthy_source_precedence_and_tagged_vhdl_standard():
    flat = {"files": [], "sim_files": ["selected.v"],
            "interface": {"bus_type": "Wishbone", "memory_interface": "Single"}}
    sv = project_flat_config(flat, is_vhdl=False).to_record()["route_defaults"]
    assert sv["generation"]["source_list"]["selected_key"] == "sim_files"
    assert sv["generation"]["selected_interface"]["key"] == "interface"
    assert sv["bundled_responder"]["parameters"]["ACK_DELAY_CYCLES"] == 0
    assert sv["bundled_responder"]["parameters"]["STRICT_ADDRESS_CHECKS"] is False

    flat["files"] = [{"path": "selected.vhd", "library": "work"}]
    flat["language_version"] = "93c"
    tagged = project_flat_config(flat, is_vhdl=True).to_record()["route_defaults"]
    assert tagged["generation"]["source_list"]["selected_key"] == "files"
    assert tagged["generation"]["vhdl_standard"] == {
        "value": "93c", "source": "authored_language_version_with_tagged_sources",
        "authored_language_version_forwarded": True,
    }
    assert tagged["bundled_responder"]["parameters"]["DATA_WIDTH_FIXED_BITS"] == 32
    flat["files"] = ["selected.vhd"]
    untagged = project_flat_config(flat, is_vhdl=True).to_record()["route_defaults"]
    assert untagged["generation"]["vhdl_standard"] == {
        "value": "08", "source": "validator_default",
        "authored_language_version_forwarded": False,
    }
