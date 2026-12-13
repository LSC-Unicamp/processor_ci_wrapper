"""Extract finite top-port evidence from Verilator's elaborated JSON netlist."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from tempfile import TemporaryDirectory
from typing import Mapping, Sequence

from core.interface_plan import InterfaceSpec, PortSpec


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_RANGE = re.compile(r"([0-9]+):([0-9]+)\Z")
_ROLES = frozenset({"instruction", "data", "unified", "clock", "reset", "other"})


@dataclass(frozen=True)
class PortEvidence:
    status: str
    reason: str
    interface: InterfaceSpec | None = None
    argv: tuple[str, ...] = ()
    source_hashes: tuple[tuple[str, str], ...] = ()


def _hash_regular_source(path: Path) -> str:
    """Hash a selected file through a descriptor that cannot follow its final symlink."""
    if path.is_symlink():
        raise ValueError(f"{path} is a symlink")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{path} is not a regular file")
        digest = hashlib.sha256()
        while block := os.read(fd, 1024 * 1024):
            digest.update(block)
        return digest.hexdigest()
    finally:
        os.close(fd)


def observe_sv_top(
    sources: Sequence[str | os.PathLike[str]],
    top: str,
    *,
    protocol: str | None = None,
    roles: Mapping[str, str] | None = None,
    parameter_overrides: Mapping[str, int] | None = None,
    timeout: float = 30,
) -> PortEvidence:
    """Observe the named SystemVerilog top; never infer protocol or port roles.

    ``unclassified`` is a port-only observation for a separate detector. It
    cannot enter the direct Wishbone connection-plan validator.
    """
    if protocol is None:
        return PortEvidence("unknown", "Caller must select a protocol.")
    if protocol not in ("wishbone-classic", "unclassified"):
        return PortEvidence("unsupported", f"Protocol {protocol!r} is unsupported.")
    if not isinstance(top, str) or not _IDENTIFIER.fullmatch(top):
        return PortEvidence("unsupported", "Top must be an HDL identifier.")
    if not sources:
        return PortEvidence("error", "No SystemVerilog sources supplied.")

    if roles is not None:
        if not isinstance(roles, Mapping):
            return PortEvidence("unsupported", "Port roles must be a mapping.")
        for name in roles:
            if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name):
                return PortEvidence("unsupported", f"Unsafe port role name {name!r}.")

    overrides = parameter_overrides or {}
    for name, value in overrides.items():
        if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name):
            return PortEvidence("unsupported", f"Unsafe parameter name {name!r}.")
        if type(value) is not int:
            return PortEvidence("unsupported", f"Parameter {name!r} requires an integer override.")

    try:
        source_inputs = tuple(Path(source).absolute() for source in sources)
        if any(path.is_symlink() for path in source_inputs):
            raise ValueError("selected source has a final symlink")
        source_paths = tuple(str(path.resolve(strict=True)) for path in source_inputs)
        source_hashes = tuple((path, _hash_regular_source(Path(path))) for path in source_paths)
    except (TypeError, ValueError, OSError, RuntimeError) as exc:
        return PortEvidence("error", f"Invalid source path: {exc}.")

    with TemporaryDirectory(prefix="verilator-port-evidence-") as directory:
        netlist = str(Path(directory) / "netlist.json")
        meta = str(Path(directory) / "meta.json")
        argv = (
            "verilator", "--json-only", "--json-only-output", netlist,
            "--json-only-meta-output", meta, "--top-module", top,
            *(f"-G{name}={overrides[name]}" for name in sorted(overrides)),
            *source_paths,
        )
        try:
            completed = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:
            return PortEvidence("error", "Verilator executable was not found.", argv=argv)
        except subprocess.TimeoutExpired:
            return PortEvidence("error", f"Verilator timed out after {timeout} seconds.", argv=argv)
        except OSError as exc:
            return PortEvidence("error", f"Verilator could not run: {exc}.", argv=argv)
        try:
            for source_input, (path, before) in zip(source_inputs, source_hashes):
                if source_input.is_symlink() or str(source_input.resolve(strict=True)) != path:
                    raise ValueError(f"selected source path changed: {source_input}")
                if _hash_regular_source(Path(path)) != before:
                    raise ValueError(f"selected source bytes changed: {path}")
        except (ValueError, OSError, RuntimeError) as exc:
            return PortEvidence("error", f"Selected source changed during Verilator observation: {exc}.", argv=argv)
        if completed.returncode:
            detail = (completed.stderr or completed.stdout).strip()
            return PortEvidence("error", f"Verilator exited {completed.returncode}: {detail}", argv=argv)
        try:
            tree = json.loads(Path(netlist).read_text(encoding="utf-8"))
            modules = tree["modulesp"]
            tables = [item for item in tree["miscsp"] if item.get("type") == "TYPETABLE"]
            if not isinstance(modules, list) or len(tables) != 1:
                raise ValueError("missing modules or unique type table")
            types = {item["addr"]: item for item in tables[0]["typesp"]}
            matches = [item for item in modules if item.get("type") == "MODULE" and item.get("name") == top]
            if len(matches) != 1:
                raise ValueError(f"expected exactly one MODULE named {top!r}")
            statements = matches[0]["stmtsp"]
            if not isinstance(statements, list):
                raise ValueError("top stmtsp is not a list")
        except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError, ValueError) as exc:
            return PortEvidence("error", f"Malformed Verilator JSON: {exc}.", argv=argv)

        ports: list[PortSpec] = []
        seen: set[str] = set()
        for statement in statements:
            if not isinstance(statement, dict):
                return PortEvidence("error", "Malformed Verilator JSON: top statement is not an object.", argv=argv)
            if statement.get("type") != "VAR" or statement.get("isPrimaryIO") is not True:
                continue
            name = statement.get("name")
            if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name):
                return PortEvidence("error", f"Malformed Verilator JSON: invalid port name {name!r}.", argv=argv)
            if name in seen:
                return PortEvidence("unsupported", f"Port {name!r}: duplicate name.", argv=argv)
            seen.add(name)
            direction = {"INPUT": "input", "OUTPUT": "output"}.get(statement.get("direction"))
            if direction is None:
                return PortEvidence("unsupported", f"Port {name!r}: direction {statement.get('direction')!r} is unsupported.", argv=argv)
            dtype_pointer = statement.get("dtypep")
            if not isinstance(dtype_pointer, str):
                return PortEvidence("error", f"Malformed Verilator JSON: port {name!r} has invalid dtypep.", argv=argv)
            dtype = types.get(dtype_pointer)
            if not isinstance(dtype, dict) or dtype.get("type") != "BASICDTYPE" or dtype.get("name") not in ("logic", "bit"):
                return PortEvidence("unsupported", f"Port {name!r}: dtype is not scalar or packed logic/bit.", argv=argv)
            packed_range = dtype.get("range")
            if packed_range is None:
                width = 1
            elif isinstance(packed_range, str) and (match := _RANGE.fullmatch(packed_range)):
                try:
                    width = abs(int(match[1]) - int(match[2])) + 1
                except ValueError:
                    return PortEvidence("unsupported", f"Port {name!r}: packed range is too large.", argv=argv)
            else:
                return PortEvidence("unsupported", f"Port {name!r}: unresolved packed range {packed_range!r}.", argv=argv)
            role = roles.get(name) if roles is not None else None
            if role is None and protocol == "unclassified":
                role = "other"
            if role is None:
                return PortEvidence("unknown", f"Port {name!r}: explicit role is missing.", argv=argv)
            if not isinstance(role, str) or role not in _ROLES:
                return PortEvidence("unsupported", f"Port {name!r}: role {role!r} is unsupported.", argv=argv)
            ports.append(PortSpec(name, direction, width, role, True))
        unused_roles = set(roles or ()) - seen
        if unused_roles:
            return PortEvidence("unsupported", f"Role map names no selected top port: {sorted(unused_roles)!r}.", argv=argv)
        interface = InterfaceSpec("interface-spec/v1", protocol, tuple(ports))
        return PortEvidence("ok", "Observed named top ports from Verilator JSON.", interface, argv,
                            source_hashes)
