"""Opt-in VHDL top-port evidence from GHDL semantic XML and synthesized RTL.

GHDL XML identifies the original entity and IEEE port types. GHDL synthesis
resolves generics; Verilator JSON reads widths from that generated RTL. The
two independent port lists must agree exactly before an interface is returned.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from typing import Mapping, Sequence
import xml.etree.ElementTree as ET

from core.interface_plan import InterfaceSpec, PortSpec
from core.verilator_port_evidence import observe_sv_top, _hash_regular_source


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_ROLES = frozenset({"instruction", "data", "unified", "clock", "reset", "other"})
_SCALARS = frozenset({"std_logic", "std_ulogic"})
_VECTORS = frozenset({"std_logic_vector", "std_ulogic_vector"})


@dataclass(frozen=True)
class PortEvidence:
    status: str
    reason: str
    interface: InterfaceSpec | None = None
    argv: tuple[tuple[str, ...], ...] = ()
    sources: tuple[str, ...] = ()
    source_hashes: tuple[tuple[str, str], ...] = ()


def _run(argv: tuple[str, ...], cwd: str, timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def _selected_port_subtype(port: ET.Element, prior: dict[str, tuple[ET.Element, ET.Element]]) -> ET.Element:
    """Resolve only GHDL's same-line grouped-port subtype reference."""
    subtype = port.find('subtype_indication')
    if subtype is None:
        raise ValueError('missing original port subtype')
    reference = subtype.get('ref')
    if reference is None:
        if subtype.get('id'):
            prior[subtype.get('id')] = (port, subtype)
        return subtype
    selected = prior.get(reference)
    if selected is None:
        raise ValueError('grouped port subtype reference is missing or forward')
    owner, target = selected
    port_type = port.find('type')
    target_type = owner.find('type')
    if (port.get('is_ref') != 'true' or port.get('has_identifier_list') != 'false' or
            owner.get('has_identifier_list') != 'true' or
            (port.get('file'), port.get('line'), port.get('mode')) !=
            (owner.get('file'), owner.get('line'), owner.get('mode')) or
            port_type is None or target_type is None or
            port_type.get('ref') != target_type.get('ref')):
        raise ValueError('grouped port subtype reference differs from its declaration')
    return target


def observe_vhdl_top(
    sources: Sequence[str | os.PathLike[str]],
    top: str,
    *,
    protocol: str | None = None,
    roles: Mapping[str, str] | None = None,
    generic_overrides: Mapping[str, int] | None = None,
    timeout: float = 30,
) -> PortEvidence:
    """Observe one named entity; every generic and role requires caller input."""
    if protocol is None:
        return PortEvidence("unknown", "Caller must select a protocol.")
    if protocol not in ("wishbone-classic", "unclassified"):
        return PortEvidence("unsupported", f"Protocol {protocol!r} is unsupported.")
    if not isinstance(top, str) or not _IDENTIFIER.fullmatch(top):
        return PortEvidence("unsupported", "Top must be a VHDL identifier.")
    if not sources:
        return PortEvidence("error", "No VHDL sources supplied.")
    if roles is not None and not isinstance(roles, Mapping):
        return PortEvidence("unsupported", "Port roles must be a mapping.")
    given_roles: dict[str, str] = {}
    for name, role in (roles or {}).items():
        if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name):
            return PortEvidence("unsupported", f"Unsafe port role name {name!r}.")
        folded = name.casefold()
        if folded in given_roles:
            return PortEvidence("unsupported", f"Duplicate case-insensitive port role name {name!r}.")
        given_roles[folded] = role
    overrides = generic_overrides or {}
    for name, value in overrides.items():
        if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name) or type(value) is not int:
            return PortEvidence("unsupported", f"Generic override {name!r} must have a safe name and integer value.")
    try:
        source_inputs = tuple(Path(source).absolute() for source in sources)
        if any(path.is_symlink() for path in source_inputs):
            raise ValueError("selected source has a final symlink")
        paths = tuple(str(path.resolve(strict=True)) for path in source_inputs)
        source_hashes = tuple((path, _hash_regular_source(Path(path))) for path in paths)
    except (TypeError, ValueError, OSError, RuntimeError) as exc:
        return PortEvidence("error", f"Invalid source path: {exc}.")
    commands: list[tuple[str, ...]] = []
    with TemporaryDirectory(prefix="ghdl-port-evidence-") as directory:
        xml_argv = ("ghdl", "file-to-xml", "--std=08", *paths)
        commands.append(xml_argv)
        try:
            xml_run = _run(xml_argv, directory, timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return PortEvidence("error", f"GHDL XML failed: {exc}", argv=tuple(commands), sources=paths)
        if xml_run.returncode:
            return PortEvidence("error", f"GHDL XML exited {xml_run.returncode}: {xml_run.stderr.strip()}", argv=tuple(commands), sources=paths)
        try:
            root = ET.fromstring(xml_run.stdout)
            ids = {node.get("id"): node for node in root.iter() if node.get("id")}
            entities = [node for node in root.iter() if node.get("kind") == "entity_declaration"
                        and node.get("identifier") == top.lower()
                        and str(Path(node.get("file", "")).resolve()) in paths]
            if len(entities) != 1:
                raise ValueError(f"expected one original entity {top!r}, found {len(entities)}")
            entity = entities[0]
            generic_names = {node.get("identifier") for node in entity.findall("./generic_chain/el")}
            supplied = {name.lower() for name in overrides}
            if supplied != generic_names or len(supplied) != len(overrides):
                return PortEvidence("error", f"Generic overrides must exactly match {sorted(generic_names)}.", argv=tuple(commands), sources=paths)
            original: list[tuple[str, str, str]] = []
            prior_subtypes: dict[str, tuple[ET.Element, ET.Element]] = {}
            for port in entity.findall("./port_chain/el"):
                name = port.get("identifier")
                mode = port.get("mode")
                if port.get("kind") != "interface_signal_declaration" or not name or not _IDENTIFIER.fullmatch(name):
                    return PortEvidence("unsupported", f"Unsupported original top port {name!r}.", argv=tuple(commands), sources=paths)
                if mode not in ("in", "out"):
                    return PortEvidence("unsupported", f"Port {name!r}: mode {mode!r} is unsupported.", argv=tuple(commands), sources=paths)
                subtype = _selected_port_subtype(port, prior_subtypes)
                mark = subtype.find("subtype_type_mark") if subtype is not None else None
                mark = mark if mark is not None else subtype
                ref = mark.find("named_entity") if mark is not None else None
                declaration = ids.get(ref.get("ref")) if ref is not None else None
                kind = mark.get("identifier") if mark is not None else None
                if (declaration is None or declaration.get("identifier") != kind
                        or "std_logic_1164.vhdl" not in declaration.get("file", "")
                        or kind not in _SCALARS | _VECTORS
                        or (kind in _VECTORS and subtype.get("kind") != "array_subtype_definition")):
                    return PortEvidence("unsupported", f"Port {name!r}: original type is not IEEE std_logic/std_ulogic scalar or vector.", argv=tuple(commands), sources=paths)
                original.append((name, {"in": "input", "out": "output"}[mode], kind))
            if not original:
                raise ValueError("entity has no supported top ports")
        except (ET.ParseError, ValueError, TypeError, AttributeError) as exc:
            return PortEvidence("error", f"GHDL semantic XML is unusable: {exc}", argv=tuple(commands), sources=paths)

        unused_roles = set(given_roles) - {name.casefold() for name, _, _ in original}
        if unused_roles:
            return PortEvidence("unsupported", f"Role map names no original top port: {sorted(unused_roles)!r}.",
                                argv=tuple(commands), sources=paths)

        verilog = Path(directory) / "elaborated.v"
        synth_argv = ("ghdl", "--synth", "--std=08", "--out=verilog",
                      *(f"-g{name}={value}" for name, value in sorted(overrides.items())),
                      *paths, "-e", top)
        commands.append(synth_argv)
        try:
            synth_run = _run(synth_argv, directory, timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return PortEvidence("error", f"GHDL synthesis failed: {exc}", argv=tuple(commands), sources=paths)
        if synth_run.returncode:
            return PortEvidence("error", f"GHDL synthesis exited {synth_run.returncode}: {synth_run.stderr.strip()}", argv=tuple(commands), sources=paths)
        verilog.write_text(synth_run.stdout, encoding="utf-8")
        # The intermediate SV view supplies widths only. GHDL may preserve
        # original VHDL casing in emitted Verilog; final VHDL roles are attached
        # after the case-insensitive original/synthesized comparison below.
        observed = observe_sv_top((verilog,), top.lower(), protocol="unclassified",
                                  timeout=timeout)
        commands.extend((observed.argv,))
        if observed.status != "ok" or observed.interface is None:
            return PortEvidence("error", f"Synthesized port observation failed: {observed.reason}", argv=tuple(commands), sources=paths)
        actual = observed.interface.ports
        if [(p.name.lower(), p.direction) for p in actual] != [(name, direction) for name, direction, _ in original]:
            return PortEvidence("error", "Original and synthesized top ports differ in name, order, or direction.", argv=tuple(commands), sources=paths)
        for port in actual:
            if type(port.width) is not int or port.width <= 0:
                return PortEvidence("unsupported", f"Port {port.name!r} has no positive resolved width.", argv=tuple(commands), sources=paths)
        ports: list[PortSpec] = []
        for port in actual:
            role = given_roles.get(port.name.casefold())
            if role is None and protocol == "unclassified":
                role = "other"
            if role is None:
                return PortEvidence("unknown", f"Port {port.name!r}: explicit role is missing.", argv=tuple(commands), sources=paths)
            if not isinstance(role, str) or role not in _ROLES:
                return PortEvidence("unsupported", f"Port {port.name!r}: role {role!r} is unsupported.", argv=tuple(commands), sources=paths)
            ports.append(PortSpec(port.name.lower(), port.direction, port.width, role))
        try:
            for source_input, (path, before) in zip(source_inputs, source_hashes):
                if source_input.is_symlink() or str(source_input.resolve(strict=True)) != path:
                    raise ValueError(f"selected source path changed: {source_input}")
                if _hash_regular_source(Path(path)) != before:
                    raise ValueError(f"selected source bytes changed: {path}")
        except (ValueError, OSError, RuntimeError) as exc:
            return PortEvidence("error", f"Selected source changed during GHDL observation: {exc}.",
                                argv=tuple(commands), sources=paths)
        return PortEvidence("ok", "Original GHDL types and synthesized resolved widths agree.",
                            InterfaceSpec("interface-spec/v1", protocol, tuple(ports)), tuple(commands),
                            paths, source_hashes)
