"""Wrapper-local provisional typed VHDL binding manifest (typed-vhdl-binding/v1).

This is a pure, local JSON sidecar loader/projection for an explicit, reviewed
typed binding plan: ordered ports, ordered bindings, explicit selected VHDL
generic values, and opaque identity pins (config/patch/overlay SHA-256, source
revision, ordered selected source path + SHA-256). It is a frozen P2-B
prerequisite consumer only: not a production activation, not a new mandatory
gate, and not the neutral ``core-config/v1`` contract.

Strictness rules:

* ``format`` must be exactly ``typed-vhdl-binding/v1``; every document and
  nested object must carry exactly its declared keys (no missing, no extra).
* Field types are strict: widths are positive non-boolean integers, digests
  are lowercase hex, selected source paths are relative, and generic values
  are booleans, integers or non-empty strings only.
* Nothing is ever inferred or defaulted: absent ports, bindings or generic
  entries are errors, never filled. Duplicate/unknown/unbound and
  width/role/direction binding cases are rejected by
  :mod:`core.checked_vhdl_binding`, which also validates the projected map.
* Generic identity labels (names/values) are carried as-is; there is no
  core-specific field logic, no protocol switch and no fallback to any bus.
* Returned records are immutable (frozen dataclasses, tuples and a read-only
  mapping) and never alias the parsed document, so mutating the input JSON
  after loading cannot change a loaded manifest.

This format is deliberately local and provisional until the generic typed
binding interface replaces the interim core-named checked path.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from core.checked_vhdl_binding import Binding, Port, checked_port_map

FORMAT = 'typed-vhdl-binding/v1'

_SHA256 = re.compile(r'[0-9a-f]{64}')
_REVISION = re.compile(r'[0-9a-f]{40}')
_IDENTIFIER = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')

_TOP_KEYS = frozenset({'format', 'ports', 'bindings', 'generics', 'identity'})
_PORT_KEYS = frozenset({'name', 'direction', 'width', 'role'})
_BINDING_KEYS = frozenset({'port', 'kind', 'expression', 'width', 'role'})
_GENERIC_KEYS = frozenset({'name', 'value'})
_IDENTITY_KEYS = frozenset({'config_sha256', 'patch_sha256', 'overlay_sha256',
                            'source_revision', 'selected_sources'})
_SOURCE_KEYS = frozenset({'path', 'sha256'})

_DIRECTIONS = ('in', 'out')
_KINDS = ('signal', 'constant', 'open')


class ManifestError(ValueError):
    """Raised for any malformed or unsupported typed-vhdl-binding/v1 document."""


@dataclass(frozen=True)
class SelectedSource:
    path: str
    sha256: str


@dataclass(frozen=True)
class IdentityPins:
    config_sha256: str
    patch_sha256: str
    overlay_sha256: str
    source_revision: str
    selected_sources: tuple[SelectedSource, ...]


@dataclass(frozen=True)
class TypedBindingManifest:
    ports: tuple[Port, ...]
    bindings: tuple[Binding, ...]
    generics: Mapping[str, bool | int | str]
    identity: IdentityPins


def load_typed_vhdl_binding_manifest(path: str | Path) -> TypedBindingManifest:
    """Read, parse and strictly validate the JSON sidecar at ``path``."""
    document = json.loads(Path(path).read_text(encoding='utf-8'))
    return parse_typed_vhdl_binding_manifest(document)


def parse_typed_vhdl_binding_manifest(document: object) -> TypedBindingManifest:
    """Validate an already-decoded JSON document into an immutable manifest."""
    if not isinstance(document, dict):
        raise ManifestError(f'{FORMAT} document must be a JSON object')
    _reject_unexpected_keys(document, _TOP_KEYS, 'document')
    if document['format'] != FORMAT:
        raise ManifestError(
            f"{FORMAT} unsupported format {document['format']!r}; expected {FORMAT!r}")
    ports = _parse_ports(document['ports'])
    bindings = _parse_bindings(document['bindings'])
    generics = _parse_generics(document['generics'])
    identity = _parse_identity(document['identity'])
    return TypedBindingManifest(tuple(ports), tuple(bindings), generics, identity)


def project_checked_port_map(manifest: TypedBindingManifest) -> Mapping[str, str]:
    """Project the manifest through core.checked_vhdl_binding, in manifest order.

    Duplicate/unknown/unbound/width/role/direction cases raise
    :class:`core.checked_vhdl_binding.BindingError`. The returned mapping is a
    read-only, order-preserving view; no port or binding is ever added here.
    """
    return MappingProxyType(checked_port_map(list(manifest.ports), list(manifest.bindings)))


def _reject_unexpected_keys(document: Mapping, expected: frozenset[str], label: str) -> None:
    keys = frozenset(document)
    missing = sorted(expected - keys)
    extra = sorted(keys - expected)
    if missing or extra:
        raise ManifestError(f'{FORMAT} {label} keys: missing={missing}, extra={extra}')


def _identifier(value: object, label: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ManifestError(f'{FORMAT} {label} must be an identifier-shaped string')
    return value


def _positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ManifestError(f'{FORMAT} {label} must be a positive integer')
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f'{FORMAT} {label} must be a non-empty string')
    return value


def _sha256(value: object, label: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ManifestError(f'{FORMAT} {label} must be a 64-digit lowercase hex SHA-256 digest')
    return value


def _relative_path(value: object, label: str) -> str:
    if (not isinstance(value, str) or not value or value.startswith('/')
            or any(part in ('', '.', '..') for part in value.split('/'))):
        raise ManifestError(f'{FORMAT} {label} must be a non-empty relative path')
    return value


def _parse_ports(value: object) -> list[Port]:
    if not isinstance(value, list) or not value:
        raise ManifestError(f'{FORMAT} ports must be a non-empty JSON array')
    ports = []
    for index, item in enumerate(value):
        label = f'ports[{index}]'
        if not isinstance(item, dict):
            raise ManifestError(f'{FORMAT} {label} must be a JSON object')
        _reject_unexpected_keys(item, _PORT_KEYS, label)
        direction = item['direction']
        if not isinstance(direction, str) or direction not in _DIRECTIONS:
            raise ManifestError(f'{FORMAT} {label}.direction must be "in" or "out"')
        ports.append(Port(
            _identifier(item['name'], f'{label}.name'),
            direction,
            _positive_int(item['width'], f'{label}.width'),
            _text(item['role'], f'{label}.role'),
        ))
    return ports


def _parse_bindings(value: object) -> list[Binding]:
    if not isinstance(value, list) or not value:
        raise ManifestError(f'{FORMAT} bindings must be a non-empty JSON array')
    bindings = []
    for index, item in enumerate(value):
        label = f'bindings[{index}]'
        if not isinstance(item, dict):
            raise ManifestError(f'{FORMAT} {label} must be a JSON object')
        _reject_unexpected_keys(item, _BINDING_KEYS, label)
        kind = item['kind']
        if not isinstance(kind, str) or kind not in _KINDS:
            raise ManifestError(f'{FORMAT} {label}.kind must be "signal", "constant" or "open"')
        bindings.append(Binding(
            _identifier(item['port'], f'{label}.port'),
            kind,
            _text(item['expression'], f'{label}.expression'),
            _positive_int(item['width'], f'{label}.width'),
            _text(item['role'], f'{label}.role'),
        ))
    return bindings


def _parse_generics(value: object) -> Mapping[str, bool | int | str]:
    if not isinstance(value, list) or not value:
        raise ManifestError(f'{FORMAT} generics must be a non-empty JSON array')
    generics: dict[str, bool | int | str] = {}
    for index, item in enumerate(value):
        label = f'generics[{index}]'
        if not isinstance(item, dict):
            raise ManifestError(f'{FORMAT} {label} must be a JSON object')
        _reject_unexpected_keys(item, _GENERIC_KEYS, label)
        name = _identifier(item['name'], f'{label}.name')
        entry = item['value']
        if (not isinstance(entry, bool) and not isinstance(entry, int)
                and not (isinstance(entry, str) and entry.strip())):
            raise ManifestError(
                f'{FORMAT} {label}.value must be a boolean, integer or non-empty string')
        if name.lower() in {existing.lower() for existing in generics}:
            raise ManifestError(f'{FORMAT} duplicate generic {name!r}')
        generics[name] = entry
    return MappingProxyType(generics)


def _parse_identity(value: object) -> IdentityPins:
    if not isinstance(value, dict):
        raise ManifestError(f'{FORMAT} identity must be a JSON object')
    _reject_unexpected_keys(value, _IDENTITY_KEYS, 'identity')
    revision = value['source_revision']
    if not isinstance(revision, str) or not _REVISION.fullmatch(revision):
        raise ManifestError(
            f'{FORMAT} identity.source_revision must be a full 40-digit lowercase hex revision')
    sources = value['selected_sources']
    if not isinstance(sources, list) or not sources:
        raise ManifestError(f'{FORMAT} identity.selected_sources must be a non-empty JSON array')
    selected = []
    seen: set[str] = set()
    for index, item in enumerate(sources):
        label = f'identity.selected_sources[{index}]'
        if not isinstance(item, dict):
            raise ManifestError(f'{FORMAT} {label} must be a JSON object')
        _reject_unexpected_keys(item, _SOURCE_KEYS, label)
        path = _relative_path(item['path'], f'{label}.path')
        if path in seen:
            raise ManifestError(f'{FORMAT} duplicate selected source path {path!r}')
        seen.add(path)
        selected.append(SelectedSource(path, _sha256(item['sha256'], f'{label}.sha256')))
    return IdentityPins(
        _sha256(value['config_sha256'], 'identity.config_sha256'),
        _sha256(value['patch_sha256'], 'identity.patch_sha256'),
        _sha256(value['overlay_sha256'], 'identity.overlay_sha256'),
        revision,
        tuple(selected),
    )