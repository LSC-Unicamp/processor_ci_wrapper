"""Bounded observation of original fixed VHDL record top ports from GHDL 6 XML."""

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


def _member_type(member: ET.Element, ids: dict[str, ET.Element]) -> tuple[str, int]:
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
        return name, 1
    if name not in _VECTORS or subtype.get("kind") != "array_subtype_definition":
        raise ValueError("member type is not a supported IEEE scalar or vector")
    ranges = subtype.findall("./index_constraint_list/el/range_constraint")
    if len(ranges) != 1 or ranges[0].get("kind") != "range_expression":
        raise ValueError("vector range is not a single explicit range")
    range_node = ranges[0]
    left = range_node.find("left_limit_expr")
    right = range_node.find("right_limit_expr")
    if (left is None or right is None or left.get("kind") != "integer_literal"
            or right.get("kind") != "integer_literal"):
        raise ValueError("vector bounds are not static integer literals in XML")
    try:
        lo, hi = int(left.get("value", "")), int(right.get("value", ""))
    except ValueError as exc:
        raise ValueError("vector bounds are not integer values") from exc
    direction = range_node.get("direction")
    if direction not in ("to", "downto") or (direction == "to" and lo > hi) or (direction == "downto" and lo < hi):
        raise ValueError("vector range direction or width is unsupported")
    return name, abs(hi - lo) + 1


def observe_vhdl_record_top(
    sources: Sequence[str | os.PathLike[str]], top: str, *,
    protocol: str | None = None, roles: Mapping[str, str] | None = None,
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
    if entity.find("generic_chain/el") is not None:
        return RecordPortEvidence("unsupported", "Generic dependent record widths are outside this fixed-record slice.", protocol=protocol, argv=argv, sources=paths)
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
        for member in record.findall("./elements_declaration_list/el"):
            member_name = member.get("identifier")
            if member.get("kind") != "element_declaration" or not member_name or not _IDENTIFIER.fullmatch(member_name):
                return RecordPortEvidence("unsupported", f"Port {name}: unsupported record member.", protocol=protocol, argv=argv, sources=paths)
            try:
                member_type, width = _member_type(member, ids)
            except ValueError as exc:
                return RecordPortEvidence("unsupported", f"Port {name}.{member_name}: {exc}.", protocol=protocol, argv=argv, sources=paths)
            members.append(RecordMember(member_name, member_type, width))
        if not members:
            return RecordPortEvidence("unsupported", f"Port {name}: empty record is unsupported.", protocol=protocol, argv=argv, sources=paths)
        ports.append(RecordPort(name, mode, type_name, role, tuple(members)))
    if not ports:
        return RecordPortEvidence("unknown", "Entity has no top ports.", protocol=protocol, argv=argv, sources=paths)
    return RecordPortEvidence("ok", "Original fixed record declarations observed from GHDL semantic XML.", tuple(ports), protocol, argv, paths)
