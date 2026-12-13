"""Summarize explicit interface roles without inferring physical topology."""

from dataclasses import dataclass
from pathlib import Path
import re

from core.interface_plan import InterfaceSpec, PortSpec
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence
from core.verilator_port_evidence import PortEvidence as SvPortEvidence, _hash_regular_source


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_ROLES = ("clock", "data", "instruction", "other", "reset", "unified")


@dataclass(frozen=True)
class TopologyEvidence:
    status: str
    reason: str
    port_names_by_role: tuple[tuple[str, tuple[str, ...]], ...]
    legacy_two_memory: bool | None
    physical_storage: str = "unknown"
    observation_kind: str | None = None
    legacy_role_disagreement: bool | None = None


def assess_interface_roles(
    spec: InterfaceSpec | None, *, legacy_two_memory: bool | None = None
) -> TopologyEvidence:
    """Classify assigned bus roles, independent of legacy memory configuration.

    A role says nothing about complete bus handshakes or backing storage.
    """
    groups: dict[str, list[str]] = {role: [] for role in _ROLES}

    def result(status: str, reason: str) -> TopologyEvidence:
        names = tuple((role, tuple(sorted(groups[role]))) for role in _ROLES)
        return TopologyEvidence(status, reason, names, legacy_two_memory)

    if legacy_two_memory is not None and type(legacy_two_memory) is not bool:
        return result("unsupported", "Legacy two_memory must be a boolean or None.")
    if spec is None:
        return result("unknown", "No interface specification was supplied.")
    if not isinstance(spec, InterfaceSpec):
        return result("unsupported", "Interface specification is malformed.")
    if not isinstance(spec.ports, tuple):
        return result("unsupported", "Interface ports must be a tuple.")

    seen: set[str] = set()
    for index, port in enumerate(spec.ports):
        if not isinstance(port, PortSpec):
            return result("unsupported", f"Port {index} has malformed metadata.")
        if not isinstance(port.name, str) or not _IDENTIFIER.fullmatch(port.name):
            return result("unsupported", f"Port {index} has an invalid name.")
        if port.name in seen:
            return result("unsupported", f"Port {port.name!r} is duplicated.")
        seen.add(port.name)
        if port.direction not in ("input", "output"):
            return result("unsupported", f"Port {port.name!r} has an invalid direction.")
        if type(port.width) is not int or port.width <= 0:
            return result("unsupported", f"Port {port.name!r} has an invalid width.")
        if not isinstance(port.role, str) or port.role not in groups:
            return result("unsupported", f"Port {port.name!r} has an invalid role.")
        if type(port.required) is not bool:
            return result("unsupported", f"Port {port.name!r} has an invalid required flag.")
        if port.role in ("clock", "reset") and (port.direction != "input" or port.width != 1):
            return result("unsupported", f"Port {port.name!r} has an invalid {port.role} direction or width.")
        groups[port.role].append(port.name)

    for role in ("clock", "reset"):
        if len(groups[role]) > 1:
            return result("unsupported", f"Multiple {role} ports have ambiguous roles.")

    if spec.schema_version != "interface-spec/v1":
        return result("unsupported", "Only interface-spec/v1 is supported.")
    if spec.protocol != "wishbone-classic":
        return result("unsupported", "Only wishbone-classic is supported.")

    instruction = bool(groups["instruction"])
    data = bool(groups["data"])
    unified = bool(groups["unified"])
    if unified and (instruction or data):
        return result("unsupported", "Unified and split bus roles are mixed.")
    if instruction and data:
        return result("observed_split_roles", "Distinct instruction and data roles were assigned.")
    if unified:
        return result("observed_unified_role", "A unified bus role was assigned.")
    return result("unknown", "Insufficient bus roles were assigned to classify the interface.")


def assess_tool_observed_roles(
    observation: SvPortEvidence | VhdlPortEvidence,
    *,
    legacy_two_memory: bool | None = None,
) -> TopologyEvidence:
    """Classify caller-assigned roles only after selected-top tool observation.

    The Verilator or GHDL observer resolves port names, directions and widths;
    callers still supply protocol and roles. A disagreement with the legacy
    switch concerns interface roles, not the number of backing memories.
    """
    if legacy_two_memory is not None and type(legacy_two_memory) is not bool:
        return TopologyEvidence("unsupported", "Legacy two_memory must be a boolean or None.",
                                (), legacy_two_memory)
    if isinstance(observation, SvPortEvidence):
        kind = "verilator_json"
        provenance = bool(observation.argv and observation.source_hashes)
    elif isinstance(observation, VhdlPortEvidence):
        kind = "ghdl_xml_synth_json"
        provenance = bool(observation.argv and observation.sources and observation.source_hashes)
    else:
        return TopologyEvidence("unsupported", "Expected Verilator or GHDL port evidence.",
                                (), legacy_two_memory)
    if observation.status != "ok":
        status = observation.status if observation.status in ("unknown", "unsupported", "error") else "unsupported"
        return TopologyEvidence(status, f"Selected-top observation: {observation.reason}",
                                (), legacy_two_memory, observation_kind=kind)
    if observation.interface is None or not provenance:
        return TopologyEvidence(
            "unknown", "Selected-top tool observation lacks interface or provenance.",
            (), legacy_two_memory, observation_kind=kind,
        )
    try:
        pinned_paths = tuple(path for path, _ in observation.source_hashes)
        if isinstance(observation, VhdlPortEvidence) and pinned_paths != observation.sources:
            raise ValueError("VHDL selected source list does not match source pins")
        for path, expected in observation.source_hashes:
            in_command = (path in observation.argv if isinstance(observation, SvPortEvidence)
                          else any(path in command for command in observation.argv))
            if (not isinstance(path, str) or not Path(path).is_absolute()
                    or not isinstance(expected, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", expected)
                    or not in_command
                    or _hash_regular_source(Path(path)) != expected):
                raise ValueError(f"selected source pin is stale or malformed: {path!r}")
    except (OSError, TypeError, ValueError) as exc:
        return TopologyEvidence(
            "unknown", f"Selected-top source freshness failed: {exc}.",
            (), legacy_two_memory, observation_kind=kind,
        )
    roles = assess_interface_roles(observation.interface, legacy_two_memory=legacy_two_memory)
    disagreement = None
    if legacy_two_memory is not None:
        if roles.status == "observed_split_roles":
            disagreement = not legacy_two_memory
        elif roles.status == "observed_unified_role":
            disagreement = legacy_two_memory
    return TopologyEvidence(
        roles.status, roles.reason, roles.port_names_by_role, roles.legacy_two_memory,
        observation_kind=kind, legacy_role_disagreement=disagreement,
    )
