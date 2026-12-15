"""Bounded observation of original VHDL record top ports from GHDL 6 XML."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from typing import Mapping, Sequence
import xml.etree.ElementTree as ET


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_ROLES = frozenset({"instruction", "data", "unified", "clock", "reset", "other"})
_SCALARS = frozenset({"std_logic", "std_ulogic"})
_VECTORS = frozenset({"std_logic_vector", "std_ulogic_vector"})


@dataclass(frozen=True)
class RecordMember:
    name: str
    type_name: str
    width: int
    width_provenance: str | None = None


@dataclass(frozen=True)
class RecordPort:
    name: str
    mode: str
    record_type: str
    role: str
    members: tuple[RecordMember, ...]


@dataclass(frozen=True)
class RecordPortEvidence:
    status: str
    reason: str
    ports: tuple[RecordPort, ...] = ()
    protocol: str | None = None
    argv: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()


def _reference(node: ET.Element | None, ids: dict[str, ET.Element]) -> ET.Element | None:
    ref = node.find("named_entity") if node is not None else None
    return ids.get(ref.get("ref")) if ref is not None else None


def _member_type(
    member: ET.Element, ids: dict[str, ET.Element],
    package_generics: Mapping[str, tuple[str, int]],
) -> tuple[str, int, str | None]:
    subtype = member.find("subtype_indication")
    if subtype is None:
        raise ValueError("missing member subtype")
    mark = subtype.find("subtype_type_mark") if subtype.get("kind") == "array_subtype_definition" else subtype
    declaration = _reference(mark, ids)
    name = mark.get("identifier") if mark is not None else None
    if (declaration is None or declaration.get("identifier") != name
            or "std_logic_1164.vhdl" not in declaration.get("file", "")):
        raise ValueError("member is not an IEEE std_logic declaration")
    if name in _SCALARS and subtype.get("kind") == "simple_name":
        return name, 1, None
    if name not in _VECTORS or subtype.get("kind") != "array_subtype_definition":
        raise ValueError("member type is not a supported IEEE scalar or vector")
    ranges = subtype.findall("./index_constraint_list/el/range_constraint")
    if len(ranges) != 1 or ranges[0].get("kind") != "range_expression":
        raise ValueError("vector range is not a single explicit range")
    range_node = ranges[0]
    left = range_node.find("left_limit_expr")
    right = range_node.find("right_limit_expr")
    provenance = None
    if left is not None and left.get("kind") == "substraction_operator":
        generic = left.find("left")
        decrement = left.find("right")
        reference = generic.find("named_entity") if generic is not None else None
        selected = package_generics.get(reference.get("ref")) if reference is not None else None
        if (generic is None or generic.get("kind") != "simple_name"
                or decrement is None or decrement.get("kind") != "integer_literal"
                or decrement.get("value", "").strip() != "1" or selected is None):
            raise ValueError("vector bound is not the selected package generic minus one")
        generic_name, value = selected
        left_value = value - 1
        provenance = f"selected entity generic {generic_name}={value} through package formal {generic.get('identifier')}"
    elif left is not None and left.get("kind") == "integer_literal":
        try:
            left_value = int(left.get("value", ""))
        except (TypeError, ValueError) as exc:
            raise ValueError("vector bounds are not integer values") from exc
    else:
        raise ValueError("vector bounds are not static integer literals or a selected generic in XML")
    if right is None or right.get("kind") != "integer_literal":
        raise ValueError("vector right bound is not a static integer literal in XML")
    try:
        lo, hi = left_value, int(right.get("value", ""))
    except (TypeError, ValueError) as exc:
        raise ValueError("vector bounds are not integer values") from exc
    direction = range_node.get("direction")
    if direction not in ("to", "downto") or (direction == "to" and lo > hi) or (direction == "downto" and lo < hi):
        raise ValueError("vector range direction or width is unsupported")
    return name, abs(hi - lo) + 1, provenance


def _package_generics(
    package: ET.Element, entity_generics: Mapping[str, tuple[str, int]],
    ids: dict[str, ET.Element],
) -> dict[str, tuple[str, int]]:
    """Follow one explicit package formal association to an entity generic."""
    if package.get("kind") != "interface_package_declaration":
        raise ValueError("record is not from a selected generic package")
    formals = package.findall("./generic_chain/el")
    associations = package.findall("./generic_map_aspect_chain/el")
    if len(formals) != 1 or len(associations) != 1:
        raise ValueError("package generic association is unsupported")
    formal, association = formals[0], associations[0]
    formal_ref = association.find("./formal/named_entity")
    actual_ref = association.find("./actual/named_entity")
    selected = entity_generics.get(actual_ref.get("ref")) if actual_ref is not None else None
    if (formal.get("kind") != "interface_constant_declaration"
            or formal_ref is None or formal_ref.get("ref") != formal.get("id")
            or association.get("kind") != "association_element_by_expression"
            or association.find("actual") is None
            or association.find("actual").get("kind") != "simple_name"
            or selected is None):
        raise ValueError("package generic is not directly associated with a selected entity generic")
    type_ref = formal.find("./subtype_indication/named_entity")
    type_node = ids.get(type_ref.get("ref")) if type_ref is not None else None
    if (type_node is None or type_node.get("kind") != "subtype_declaration"
            or type_node.get("identifier") != "positive"
            or type_node.get("file") != "*std_standard*"):
        raise ValueError("package generic is not positive integer typed")
    return {formal.get("id"): selected}


def observe_vhdl_record_top(
    sources: Sequence[str | os.PathLike[str]], top: str, *,
    protocol: str | None = None, roles: Mapping[str, str] | None = None,
    generic_overrides: Mapping[str, int] | None = None,
    timeout: float = 30,
) -> RecordPortEvidence:
    """Observe one original entity; caller supplies protocol and every port role."""
    if not isinstance(protocol, str) or not protocol.strip():
        return RecordPortEvidence("unknown", "Caller must supply protocol metadata.")
    if not isinstance(top, str) or not _IDENTIFIER.fullmatch(top):
        return RecordPortEvidence("unsupported", "Top must be a VHDL identifier.", protocol=protocol)
    if roles is not None and not isinstance(roles, Mapping):
        return RecordPortEvidence("unsupported", "Roles must be a mapping from VHDL port names.", protocol=protocol)
    given_roles: dict[str, str] = {}
    if generic_overrides is not None and not isinstance(generic_overrides, Mapping):
        return RecordPortEvidence("unsupported", "Generic selections must be a mapping.", protocol=protocol)
    selections: dict[str, int] = {}
    for name, value in (generic_overrides or {}).items():
        if (not isinstance(name, str) or not _IDENTIFIER.fullmatch(name)
                or name.lower() in selections or type(value) is not int or value <= 0):
            return RecordPortEvidence("unsupported", f"Generic selection {name!r} must be a unique positive integer.", protocol=protocol)
        selections[name.lower()] = value
    for name, role in (roles or {}).items():
        if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name):
            return RecordPortEvidence("unsupported", f"Role key {name!r} is not a VHDL identifier.", protocol=protocol)
        lowered = name.lower()
        if lowered in given_roles:
            return RecordPortEvidence("unsupported", f"Role key {name!r} duplicates a port name ignoring case.", protocol=protocol)
        given_roles[lowered] = role
    if not sources:
        return RecordPortEvidence("unknown", "No VHDL source supplied.", protocol=protocol)
    try:
        paths = tuple(str(Path(source).resolve(strict=True)) for source in sources)
    except (TypeError, ValueError, OSError) as exc:
        return RecordPortEvidence("unknown", f"Invalid source path: {exc}", protocol=protocol)
    argv = ("ghdl", "file-to-xml", "--std=08", *paths)
    with TemporaryDirectory(prefix="ghdl-record-evidence-") as directory:
        try:
            run = subprocess.run(argv, cwd=directory, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return RecordPortEvidence("unknown", f"GHDL XML unavailable: {exc}", protocol=protocol, argv=argv, sources=paths)
    if run.returncode:
        return RecordPortEvidence("unknown", f"GHDL XML exited {run.returncode}: {run.stderr.strip()}", protocol=protocol, argv=argv, sources=paths)
    try:
        root = ET.fromstring(run.stdout)
    except ET.ParseError as exc:
        return RecordPortEvidence("unknown", f"GHDL XML is malformed: {exc}", protocol=protocol, argv=argv, sources=paths)
    ids = {node.get("id"): node for node in root.iter() if node.get("id")}
    entities = [node for node in root.iter() if node.get("kind") == "entity_declaration"
                and node.get("identifier") == top.lower()
                and node.get("file") in paths]
    if len(entities) != 1:
        return RecordPortEvidence("unknown", f"Expected one original entity {top!r}; found {len(entities)}.", protocol=protocol, argv=argv, sources=paths)
    entity = entities[0]
    generic_nodes = entity.findall("./generic_chain/el")
    constants = [node for node in generic_nodes if node.get("kind") == "interface_constant_declaration"]
    names = {node.get("identifier") for node in constants}
    if names != set(selections) or len(names) != len(constants):
        return RecordPortEvidence("unsupported", "Generic selections must exactly match entity integer generics.", protocol=protocol, argv=argv, sources=paths)
    entity_generics: dict[str, tuple[str, int]] = {}
    for node in constants:
        mark = node.find("./subtype_indication/named_entity")
        declaration = ids.get(mark.get("ref")) if mark is not None else None
        if (declaration is None or declaration.get("kind") != "subtype_declaration"
                or declaration.get("identifier") != "positive"
                or declaration.get("file") != "*std_standard*"):
            return RecordPortEvidence("unsupported", "Entity generic is not positive integer typed.", protocol=protocol, argv=argv, sources=paths)
        entity_generics[node.get("id")] = (node.get("identifier"), selections[node.get("identifier")])
    ports: list[RecordPort] = []
    for port in entity.findall("./port_chain/el"):
        name, mode = port.get("identifier"), port.get("mode")
        if not name or not _IDENTIFIER.fullmatch(name) or port.get("kind") != "interface_signal_declaration":
            return RecordPortEvidence("unsupported", "Original top has an unsupported port declaration.", protocol=protocol, argv=argv, sources=paths)
        if mode not in ("in", "out"):
            return RecordPortEvidence("unsupported", f"Port {name}: mode {mode!r} is unsupported.", protocol=protocol, argv=argv, sources=paths)
        role = given_roles.get(name.lower())
        if role is None:
            return RecordPortEvidence("unknown", f"Port {name}: explicit role is missing.", protocol=protocol, argv=argv, sources=paths)
        if role not in _ROLES:
            return RecordPortEvidence("unsupported", f"Port {name}: role {role!r} is unsupported.", protocol=protocol, argv=argv, sources=paths)
        subtype = port.find("subtype_indication")
        declaration = _reference(subtype, ids)
        record = declaration.find("type_definition") if declaration is not None else None
        type_name = subtype.get("identifier") if subtype is not None else None
        if (record is None or record.get("kind") != "record_type_definition"
                or declaration.get("identifier") != type_name
                or port.find("type") is None
                or port.find("type").get("ref") != record.get("id")):
            return RecordPortEvidence("unsupported", f"Port {name}: not a directly declared fixed record type.", protocol=protocol, argv=argv, sources=paths)
        members: list[RecordMember] = []
        package_generics: dict[str, tuple[str, int]] = {}
        if generic_nodes:
            parent = ids.get(declaration.find("parent").get("ref")) if declaration.find("parent") is not None else None
            try:
                package_generics = _package_generics(parent, entity_generics, ids) if parent is not None else {}
            except ValueError as exc:
                return RecordPortEvidence("unsupported", f"Port {name}: {exc}.", protocol=protocol, argv=argv, sources=paths)
        for member in record.findall("./elements_declaration_list/el"):
            member_name = member.get("identifier")
            if member.get("kind") != "element_declaration" or not member_name or not _IDENTIFIER.fullmatch(member_name):
                return RecordPortEvidence("unsupported", f"Port {name}: unsupported record member.", protocol=protocol, argv=argv, sources=paths)
            try:
                member_type, width, provenance = _member_type(member, ids, package_generics)
            except ValueError as exc:
                return RecordPortEvidence("unsupported", f"Port {name}.{member_name}: {exc}.", protocol=protocol, argv=argv, sources=paths)
            members.append(RecordMember(member_name, member_type, width, provenance))
        if not members:
            return RecordPortEvidence("unsupported", f"Port {name}: empty record is unsupported.", protocol=protocol, argv=argv, sources=paths)
        ports.append(RecordPort(name, mode, type_name, role, tuple(members)))
    if not ports:
        return RecordPortEvidence("unknown", "Entity has no top ports.", protocol=protocol, argv=argv, sources=paths)
    reason = ("Original selected generic record declarations observed from GHDL semantic XML."
              if generic_nodes else "Original fixed record declarations observed from GHDL semantic XML.")
    return RecordPortEvidence("ok", reason, tuple(ports), protocol, argv, paths)
