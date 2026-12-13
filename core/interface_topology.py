"""Summarize explicit interface roles without inferring physical topology."""

from dataclasses import dataclass
import re

from core.interface_plan import InterfaceSpec, PortSpec


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_ROLES = ("clock", "data", "instruction", "other", "reset", "unified")


@dataclass(frozen=True)
class TopologyEvidence:
    status: str
    reason: str
    port_names_by_role: tuple[tuple[str, tuple[str, ...]], ...]
    legacy_two_memory: bool | None
    physical_storage: str = "unknown"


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
