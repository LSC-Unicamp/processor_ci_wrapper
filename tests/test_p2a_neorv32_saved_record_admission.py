"""Selected NEORV32 native record admission from the pinned GHDL excerpt."""

from dataclasses import replace
from pathlib import Path

from core.neorv32_saved_record_admission import admit_saved_neorv32_records
from core.observed_protocol import detect_admitted_neorv32_protocol, detect_observed_protocol


SOURCE = Path("/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32")
ASSOCIATIONS = {
    "ibus_req_o": "ibus_req", "ibus_rsp_i": "ibus_rsp",
    "dbus_req_o": "dbus_req", "dbus_rsp_i": "dbus_rsp",
}


def test_pinned_native_records_require_distinct_dual_roles(tmp_path):
    accepted = admit_saved_neorv32_records(
        SOURCE, ASSOCIATIONS, selected_memory_interface="Dual",
        legacy_two_memory=False,
    )
    assert accepted.status == "admitted", accepted.reason
    assert accepted.legacy_role_disagreement is True
    assert accepted.physical_storage == "unknown"
    assert len(accepted.source_hashes) == 20
    assert [(port.name, port.mode, port.record_type, port.role) for port in accepted.ports] == [
        ("ibus_req_o", "out", "bus_req_t", "instruction_request"),
        ("ibus_rsp_i", "in", "bus_rsp_t", "instruction_response"),
        ("dbus_req_o", "out", "bus_req_t", "data_request"),
        ("dbus_rsp_i", "in", "bus_rsp_t", "data_response"),
    ]
    assert dict((name, width) for name, _, width in accepted.ports[0].members)["addr"] == 32
    assert dict((name, width) for name, _, width in accepted.ports[1].members)["ack"] == 1

    swapped = dict(ASSOCIATIONS, ibus_req_o="dbus_req", dbus_req_o="ibus_req")
    assert admit_saved_neorv32_records(
        SOURCE, swapped, selected_memory_interface="Dual",
        legacy_two_memory=False).status == "unsupported"
    assert admit_saved_neorv32_records(
        SOURCE, {k: v for k, v in ASSOCIATIONS.items() if k != "ibus_rsp_i"},
        selected_memory_interface="Dual", legacy_two_memory=False).status == "unsupported"
    assert admit_saved_neorv32_records(
        SOURCE, ASSOCIATIONS, selected_memory_interface="Single",
        legacy_two_memory=False).status == "unsupported"

    evidence = Path(__file__).resolve().parents[1] / "core/data/p2a-neorv32-xml-ports-2026-12-10.json"
    changed = tmp_path / "changed.json"
    changed.write_bytes(evidence.read_bytes() + b"\n")
    assert admit_saved_neorv32_records(
        SOURCE, ASSOCIATIONS, selected_memory_interface="Dual",
        legacy_two_memory=False, artifact_path=changed).status == "unsupported"
    assert admit_saved_neorv32_records(
        tmp_path, ASSOCIATIONS, selected_memory_interface="Dual",
        legacy_two_memory=False).status == "unsupported"


def test_only_current_admitted_native_records_classify_as_custom(tmp_path):
    admitted = admit_saved_neorv32_records(
        SOURCE, ASSOCIATIONS, selected_memory_interface="Dual",
        legacy_two_memory=False,
    )
    assert admitted.status == "admitted", admitted.reason
    detected = detect_admitted_neorv32_protocol(admitted, SOURCE)
    assert (detected.status, detected.protocol, detected.profile) == (
        "identified", "native/custom", "neorv32-native-record-dual",
    )
    for rejected in (
        replace(admitted, status="unsupported"),
        replace(admitted, ports=tuple(reversed(admitted.ports))),
        replace(admitted, source_hashes=admitted.source_hashes[:-1]),
        replace(admitted, physical_storage="two RAMs"),
    ):
        result = detect_admitted_neorv32_protocol(rejected, SOURCE)
        assert (result.status, result.protocol) == ("unsupported", None)
    assert detect_admitted_neorv32_protocol(admitted, tmp_path).protocol is None
    assert detect_observed_protocol(admitted).protocol is None
