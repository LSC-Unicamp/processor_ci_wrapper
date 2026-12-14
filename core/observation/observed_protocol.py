"""Finite protocol recognition over selected-top HDL tool port evidence.

This module does not select connections, infer roles, or infer backing memory.
Names are recognized only with a complete direction and width signature.
"""

from dataclasses import dataclass, replace
from pathlib import Path
import re
from typing import Mapping

from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence
from core.interface_plan import InterfaceSpec, PortSpec
from core.interface_topology import TopologyEvidence, assess_tool_observed_roles
from core.neorv32_saved_record_admission import (
    SavedRecordAdmission,
    _ROLE_ASSOCIATIONS as _NEORV32_RECORD_ROLES,
    admit_saved_neorv32_records,
)
from core.verilator_port_evidence import PortEvidence as SvPortEvidence, _hash_regular_source


@dataclass(frozen=True)
class ProtocolDetection:
    status: str
    protocol: str | None
    profile: str | None
    reason: str


@dataclass(frozen=True)
class SelectedInterfaceAdmission:
    status: str
    reason: str
    protocol: str | None
    topology: TopologyEvidence | None
    physical_storage: str = "unknown"


def _pins(rows: tuple[tuple[str, str, int], ...]) -> dict[str, tuple[str, int]]:
    return {name.casefold(): (direction, width) for name, direction, width in rows}


# These are bounded 32-bit *core-master* signatures. They are not claims about
# the opposite adapter-slave direction or arbitrary vendor naming conventions.
_PROFILES = {
    "wishbone-classic-master32": ("wishbone-classic", _pins((
        ("cyc_o", "output", 1), ("stb_o", "output", 1),
        ("we_o", "output", 1), ("sel_o", "output", 4),
        ("addr_o", "output", 32), ("wdata_o", "output", 32),
        ("ack_i", "input", 1), ("rdata_i", "input", 32),
    ))),
    "picorv32-wishbone-master32": ("wishbone-classic", _pins((
        ("wbm_cyc_o", "output", 1), ("wbm_stb_o", "output", 1),
        ("wbm_we_o", "output", 1), ("wbm_sel_o", "output", 4),
        ("wbm_adr_o", "output", 32), ("wbm_dat_o", "output", 32),
        ("wbm_ack_i", "input", 1), ("wbm_dat_i", "input", 32),
    ))),
    "axi4lite-master32": ("axi4-lite", _pins((
        ("AWADDR", "output", 32), ("AWPROT", "output", 3),
        ("AWVALID", "output", 1), ("AWREADY", "input", 1),
        ("WDATA", "output", 32), ("WSTRB", "output", 4),
        ("WVALID", "output", 1), ("WREADY", "input", 1),
        ("BRESP", "input", 2), ("BVALID", "input", 1),
        ("BREADY", "output", 1), ("ARADDR", "output", 32),
        ("ARPROT", "output", 3), ("ARVALID", "output", 1),
        ("ARREADY", "input", 1), ("RDATA", "input", 32),
        ("RRESP", "input", 2), ("RVALID", "input", 1),
        ("RREADY", "output", 1),
    ))),
    "ahblite-master32": ("ahb-lite", _pins((
        ("HADDR", "output", 32), ("HTRANS", "output", 2),
        ("HWRITE", "output", 1), ("HSIZE", "output", 3),
        ("HWDATA", "output", 32), ("HRDATA", "input", 32),
        ("HREADY", "input", 1), ("HRESP", "input", 2),
    ))),
}
_AXI_BURST_NAMES = frozenset(name.casefold() for name in
                             ("AWLEN", "AWSIZE", "AWBURST", "WLAST",
                              "ARLEN", "ARSIZE", "ARBURST", "RLAST"))
_PINNED_PICO_WB_SHA256 = "0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622"


def detect_admitted_neorv32_protocol(
    admission: SavedRecordAdmission,
    source_root: Path,
) -> ProtocolDetection:
    """Classify only the pinned, currently admitted native record profile.

    Saved XML is replayed by the admission helper; this is not a fresh GHDL
    observation or a claim about physical storage or transaction behavior.
    """
    rejected = ProtocolDetection(
        "unsupported", None, None,
        "NEORV32 native records require a current saved-artifact admission.",
    )
    if (not isinstance(admission, SavedRecordAdmission)
            or admission.status != "admitted"
            or type(admission.legacy_role_disagreement) not in (bool, type(None))
            or admission.physical_storage != "unknown"):
        return rejected
    # The receipt carries relative source pins. Replay its exact selected
    # artifact and rehash the current source tree before classifying it.
    legacy_two_memory = False if admission.legacy_role_disagreement else None
    current = admit_saved_neorv32_records(
        source_root, _NEORV32_RECORD_ROLES,
        selected_memory_interface="Dual",
        legacy_two_memory=legacy_two_memory,
    )
    if current != admission:
        return rejected
    return ProtocolDetection(
        "identified", "native/custom", "neorv32-native-record-dual",
        "Pinned NEORV32 instruction/data record roles match current saved-artifact admission.",
    )


def detect_observed_protocol(
    observation: SvPortEvidence | VhdlPortEvidence,
) -> ProtocolDetection:
    """Recognize only complete, fresh selected-top port signatures.

    The returned protocol is classification evidence, never a connection plan.
    A custom interface has no automatic supported-profile mapping.
    """
    def result(status: str, reason: str, protocol: str | None = None,
               profile: str | None = None) -> ProtocolDetection:
        return ProtocolDetection(status, protocol, profile, reason)

    if not isinstance(observation, (SvPortEvidence, VhdlPortEvidence)):
        return result("unsupported", "Expected selected Verilator or GHDL port evidence.")
    if observation.status != "ok":
        status = observation.status if observation.status in {"unknown", "unsupported", "error"} else "unsupported"
        return result(status, f"Selected-top observation: {observation.reason}")
    spec = observation.interface
    if not isinstance(spec, InterfaceSpec) or spec.protocol != "unclassified" or not isinstance(spec.ports, tuple):
        return result("unsupported", "Protocol detection requires port-only unclassified evidence.")
    hashes = observation.source_hashes
    if not observation.argv or not hashes:
        return result("unknown", "Selected-top tool command or source pins are missing.")
    if isinstance(observation, VhdlPortEvidence) and tuple(path for path, _ in hashes) != observation.sources:
        return result("unsupported", "VHDL selected sources differ from source pins.")
    try:
        for path, digest in hashes:
            command_has_path = (path in observation.argv if isinstance(observation, SvPortEvidence)
                                else any(path in command for command in observation.argv))
            if (not isinstance(path, str) or not Path(path).is_absolute()
                    or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or not command_has_path or _hash_regular_source(Path(path)) != digest):
                return result("unknown", "Selected-top source pin is stale or malformed.")
    except (OSError, TypeError, ValueError):
        return result("unknown", "Selected-top source pin is stale or malformed.")

    actual: dict[str, tuple[str, int]] = {}
    for port in spec.ports:
        if (not isinstance(port, PortSpec) or not isinstance(port.name, str)
                or port.name.casefold() in actual or port.direction not in {"input", "output"}
                or type(port.width) is not int or port.width <= 0):
            return result("unsupported", "Selected-top port metadata is malformed or duplicated.")
        actual[port.name.casefold()] = (port.direction, port.width)

    present = set(actual)
    families = [(name, protocol, pins) for name, (protocol, pins) in _PROFILES.items()
                if present & pins.keys()]
    if len(families) > 1:
        return result("ambiguous", "Selected top contains pins from multiple bus families.")
    if not families:
        return result("unknown", "No supported protocol signature is visible; custom remains unclassified.")
    name, protocol, pins = families[0]
    if name == "picorv32-wishbone-master32" and (
        not isinstance(observation, SvPortEvidence)
        or len(hashes) != 1 or hashes[0][1] != _PINNED_PICO_WB_SHA256
        or "--top-module" not in observation.argv
        or observation.argv.index("--top-module") + 1 >= len(observation.argv)
        or observation.argv[observation.argv.index("--top-module") + 1] != "picorv32_wb"
    ):
        return result("unknown", "PicoRV32 Wishbone aliases require the pinned selected top.")
    if not pins.keys() <= present:
        return result("unknown", f"Incomplete {name} signature; no protocol selected.")
    if any(actual[pin] != expected for pin, expected in pins.items()):
        return result("unsupported", f"{name} port direction or width differs from the selected profile.")
    if protocol == "axi4-lite" and present & _AXI_BURST_NAMES:
        return result("unsupported", "Burst/LAST ports are outside the selected AXI4-Lite profile.")
    return result("identified", f"Complete selected {name} port signature.", protocol, name)


def admit_typed_wishbone_single(
    observation: SvPortEvidence | VhdlPortEvidence,
    roles: Mapping[str, str],
    *,
    legacy_two_memory: bool,
) -> SelectedInterfaceAdmission:
    """Fail closed before a selected 32-bit direct Wishbone Single binding.

    This does not render a wrapper or infer how many backing memories exist.
    The public route must explicitly call it before using a connection plan.
    """
    def answer(status: str, reason: str, protocol: str | None = None,
               topology: TopologyEvidence | None = None) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission(status, reason, protocol, topology)

    if type(legacy_two_memory) is not bool:
        return answer("unsupported", "Legacy two_memory must be a Boolean.")
    detected = detect_observed_protocol(observation)
    if detected.status != "identified":
        return answer(detected.status, detected.reason)
    if detected.profile not in {"wishbone-classic-master32", "picorv32-wishbone-master32"}:
        return answer("unsupported", "Typed Wishbone Single selection conflicts with detected protocol.",
                      detected.protocol)
    if not isinstance(roles, Mapping):
        return answer("unsupported", "Explicit selected-top roles must be a mapping.", detected.protocol)
    spec = observation.interface
    expected_names = {port.name for port in spec.ports}
    if (not all(isinstance(name, str) and isinstance(role, str)
                for name, role in roles.items()) or set(roles) != expected_names):
        return answer("unsupported", "Explicit roles must name every selected-top port exactly once.",
                      detected.protocol)
    for timing_role in ("clock", "reset"):
        selected = [port for port in spec.ports if roles[port.name] == timing_role]
        if len(selected) != 1:
            return answer("unsupported", f"Typed Wishbone Single requires exactly one {timing_role} input.",
                          detected.protocol)
        if selected[0].direction != "input" or selected[0].width != 1:
            return answer("unsupported", f"Typed Wishbone Single {timing_role} must be a one-bit input.",
                          detected.protocol)
    bus_names = set(_PROFILES[detected.profile][1])
    classified_ports = []
    for port in spec.ports:
        role = roles[port.name]
        if port.name.casefold() in bus_names:
            if role != "unified":
                return answer("unsupported", f"Selected Wishbone bus pin {port.name!r} must have unified role.",
                              detected.protocol)
        elif role not in {"clock", "reset", "other"}:
            return answer("unsupported", f"Nonbus pin {port.name!r} has unsupported role {role!r}.",
                          detected.protocol)
        classified_ports.append(replace(port, role=role))
    classified = replace(observation, interface=replace(
        spec, protocol="wishbone-classic", ports=tuple(classified_ports)))
    topology = assess_tool_observed_roles(classified, legacy_two_memory=legacy_two_memory)
    if topology.status != "observed_unified_role":
        return answer("unsupported", f"Selected Wishbone role topology is {topology.status}: {topology.reason}",
                      detected.protocol, topology)
    if topology.legacy_role_disagreement is not False:
        return answer("conflict", "Observed unified role conflicts with legacy two_memory.",
                      detected.protocol, topology)
    return answer("admitted", "Selected protocol and unified roles agree with Wishbone Single.",
                  detected.protocol, topology)
