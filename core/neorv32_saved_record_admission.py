"""Admission of the pinned NEORV32 native records from saved GHDL evidence.

This is a fixture-specific replay of an accepted XML excerpt, not a fresh GHDL
observation or a general VHDL record parser. Physical backing is not inferred.
"""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Mapping

from core.neorv32_record_binding import SOURCES


_ARTIFACT = Path(__file__).resolve().parents[1] / "core/data/p2a-neorv32-xml-ports-2026-12-10.json"
_ARTIFACT_SHA256 = "e1174f0ee6cc6a8967baa041631888a91beba70a654d9e1b503158919989b137"
_CONFIG_SHA256 = "ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87"
_SOURCE_REVISION = "352535060d629fe2d268020e85b7959b83774581"
_ROLE_ASSOCIATIONS = {
    "ibus_req_o": "ibus_req", "ibus_rsp_i": "ibus_rsp",
    "dbus_req_o": "dbus_req", "dbus_rsp_i": "dbus_rsp",
}
_EXPECTED = {
    "ibus_req_o": ("out", "bus_req_t", "instruction_request"),
    "ibus_rsp_i": ("in", "bus_rsp_t", "instruction_response"),
    "dbus_req_o": ("out", "bus_req_t", "data_request"),
    "dbus_rsp_i": ("in", "bus_rsp_t", "data_response"),
}
_REQ_MEMBERS = (
    ("meta", "std_ulogic_vector", 5),
    ("addr", "std_ulogic_vector", 32),
    ("data", "std_ulogic_vector", 32),
    ("ben", "std_ulogic_vector", 4),
    ("stb", "std_ulogic", 1),
    ("rw", "std_ulogic", 1),
    ("amo", "std_ulogic", 1),
    ("amoop", "std_ulogic_vector", 4),
    ("burst", "std_ulogic", 1),
    ("lock", "std_ulogic", 1),
    ("fence", "std_ulogic", 1),
)
_RSP_MEMBERS = (
    ("ack", "std_ulogic", 1),
    ("err", "std_ulogic", 1),
    ("data", "std_ulogic_vector", 32),
)


@dataclass(frozen=True)
class NativeRecordPort:
    name: str
    mode: str
    record_type: str
    role: str
    members: tuple[tuple[str, str, int], ...]


@dataclass(frozen=True)
class SavedRecordAdmission:
    status: str
    reason: str
    ports: tuple[NativeRecordPort, ...] = ()
    source_hashes: tuple[tuple[str, str], ...] = ()
    legacy_role_disagreement: bool | None = None
    physical_storage: str = "unknown"


def admit_saved_neorv32_records(
    source_root: Path,
    role_associations: Mapping[str, str],
    *,
    selected_memory_interface: str | None,
    legacy_two_memory: bool | None,
    artifact_path: Path = _ARTIFACT,
) -> SavedRecordAdmission:
    """Admit one exact split record interface under an explicit Dual selection.

    A false legacy flag is reported as a disagreement, but the explicit Dual
    interface resolves the external role selection. It says nothing about RAMs.
    """
    def fail(reason: str) -> SavedRecordAdmission:
        return SavedRecordAdmission("unsupported", reason)

    if type(legacy_two_memory) not in (bool, type(None)):
        return fail("Legacy two_memory must be a Boolean or None.")
    if selected_memory_interface != "Dual":
        return fail("NEORV32 native instruction/data records require explicit Dual interface selection.")
    if not isinstance(role_associations, Mapping) or dict(role_associations) != _ROLE_ASSOCIATIONS:
        return fail("NEORV32 record associations must be complete, distinct and unswapped.")
    try:
        artifact_bytes = Path(artifact_path).read_bytes()
        if hashlib.sha256(artifact_bytes).hexdigest() != _ARTIFACT_SHA256:
            return fail("Saved GHDL record artifact SHA-256 changed.")
        artifact = json.loads(artifact_bytes)
        if (artifact.get("tool_exit_code") != 0 or artifact.get("pin_status") != "verified"
                or artifact.get("cross_check") != {"status": "match", "discrepancies": []}
                or artifact.get("entity", {}).get("name") != "neorv32_cpu"
                or artifact.get("protocol") != "native/custom"
                or artifact.get("source_revision") != _SOURCE_REVISION
                or artifact.get("config_sha256") != _CONFIG_SHA256):
            return fail("Saved GHDL record provenance is incomplete.")
        rows = artifact["source_order_and_hashes"]
        if len(rows) != len(SOURCES):
            return fail("Saved GHDL source inventory differs from selected sources.")
        paths = [row["path"] for row in rows]
        if artifact.get("tool_argv") != [
                "ghdl", "file-to-xml", "--std=08", "--work=neorv32", *paths]:
            return fail("Saved GHDL command differs from selected source order.")
        if artifact.get("entity", {}).get("source") != paths[-1]:
            return fail("Saved GHDL entity source differs from selected top.")
        pins = []
        for row, (relative, expected) in zip(rows, SOURCES):
            if (row["sha256"] != expected or
                    not row["path"].endswith("/" + relative)):
                return fail("Saved GHDL source inventory differs from selected sources.")
            path = Path(source_root) / relative
            if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                return fail(f"Selected NEORV32 source changed: {relative}.")
            pins.append((relative, expected))
        rows_by_name = {row["name"]: row for row in artifact["ports"]}
        if len(rows_by_name) != len(artifact["ports"]):
            return fail("Saved GHDL port names are duplicated.")
        if any(rows_by_name[name].get("status") != "observed" for name in _EXPECTED):
            return fail("Saved GHDL native record declaration is unresolved.")
        for name, mode in (("clk_i", "in"), ("rstn_i", "in")):
            row = rows_by_name[name]
            if (row.get("mode"), row.get("type"), row.get("width"), row.get("status")) != (
                    mode, "std_ulogic", 1, "observed"):
                return fail("Saved GHDL clock/reset declaration differs.")
        ports = []
        for name, (mode, record_type, role) in _EXPECTED.items():
            row = rows_by_name[name]
            members = tuple((member["name"], member["type"], member["width"])
                            for member in row["members"])
            expected_members = _REQ_MEMBERS if record_type == "bus_req_t" else _RSP_MEMBERS
            if ((row.get("mode"), row.get("type"), row.get("role")) !=
                    (mode, record_type, role) or members != expected_members):
                return fail(f"Saved GHDL native record differs: {name}.")
            ports.append(NativeRecordPort(name, mode, record_type, role, members))
        return SavedRecordAdmission(
            "admitted", "Pinned GHDL native record roles agree with explicit Dual selection.",
            tuple(ports), tuple(pins), legacy_two_memory is False,
        )
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        return fail(f"Saved NEORV32 record evidence is unavailable or malformed: {exc}.")
