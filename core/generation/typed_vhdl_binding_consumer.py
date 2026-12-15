"""Pinned, callable typed VHDL binding check before HDL execution.

The receipt is evidence for a caller to apply the returned GHDL arguments;
this module does not launch a simulator or switch the production CLI.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from processor_ci_configuration_contracts import EffectiveJob, load_core

from core.typed_vhdl_binding_manifest import TypedBindingManifest, project_checked_port_map


class TypedBindingError(ValueError):
    """A selected binding, identity pin, or wrapper declaration did not match."""


@dataclass(frozen=True)
class TypedBindingReceipt:
    port_map: Mapping[str, str]
    generic_map: Mapping[str, bool | int | str]
    ghdl_generic_argv: tuple[str, ...]
    wrapper_sha256: str
    effective_job_digest: str
    wrapper_generic_provenance: Mapping[str, object]
    legacy_config_sha256: str
    neutral_config_sha256: str
    patch_sha256: str
    source_revision: str
    selected_source_hashes: tuple[tuple[str, str], ...]


def _freeze(value: object) -> object:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _hash(path: Path, label: str) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise TypedBindingError(f'unavailable {label}: {path}') from exc


def _pinned_hash(path: Path, label: str, expected: str) -> str:
    actual = _hash(path, label)
    if actual != expected:
        raise TypedBindingError(f'{label} SHA-256 drift: {actual}; expected {expected}')
    return actual


def _generic_types(wrapper: bytes) -> dict[str, str]:
    try:
        text = wrapper.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise TypedBindingError('wrapper is not UTF-8 VHDL') from exc
    text = re.sub(r'--[^\n]*', '', text)
    entities = list(re.finditer(r'\bentity\s+processorci_top\s+is\b', text, re.I))
    if len(entities) != 1:
        raise TypedBindingError('wrapper must declare processorci_top exactly once')
    tail = text[entities[0].end():]
    end = re.search(r'\bend\s+(?:entity\s+)?(?:processorci_top\s*)?;', tail, re.I)
    if not end:
        raise TypedBindingError('wrapper processorci_top entity is unterminated')
    entity = tail[:end.start()]
    clauses = list(re.finditer(r'\bgeneric\s*\(', entity, re.I))
    if len(clauses) != 1:
        raise TypedBindingError('wrapper must have exactly one generic clause')
    start = clauses[0].end()
    depth = 1
    stop = None
    for index in range(start, len(entity)):
        if entity[index] == '(':
            depth += 1
        elif entity[index] == ')':
            depth -= 1
            if depth == 0:
                stop = index
                break
    if stop is None or not re.match(r'\s*;', entity[stop + 1:]):
        raise TypedBindingError('malformed wrapper generic clause')
    result: dict[str, str] = {}
    for declaration in entity[start:stop].split(';'):
        declaration = declaration.strip()
        if not declaration:
            continue
        match = re.fullmatch(r'([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*)\s*(?::=\s*.+)?',
                             declaration, re.S)
        if not match:
            raise TypedBindingError(f'unsupported wrapper generic declaration: {declaration[:80]}')
        name = match[1].lower()
        if name in result:
            raise TypedBindingError(f'duplicate wrapper generic: {name}')
        result[name] = match[2].lower()
    return result


def consume_typed_vhdl_binding(
    manifest: TypedBindingManifest, effective_job: EffectiveJob, wrapper: Path,
    *, source_root: Path, legacy_config: Path, neutral_config: Path, patch: Path,
) -> TypedBindingReceipt:
    """Verify exact pins and selected wrapper generics, then return immutable inputs.

    The manifest config pin identifies the legacy flat config. The neutral
    config is checked against the effective job's core digest independently.
    """
    if not isinstance(manifest, TypedBindingManifest) or not isinstance(effective_job, EffectiveJob):
        raise TypedBindingError('typed manifest and immutable EffectiveJob are required')
    raw = effective_job.raw
    identity = manifest.identity
    if raw.get('source_revision') != identity.source_revision:
        raise TypedBindingError('effective-job source revision drift')
    try:
        revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=source_root,
                                  capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise TypedBindingError('source revision unavailable') from exc
    if revision != identity.source_revision:
        raise TypedBindingError('source revision drift')
    _pinned_hash(legacy_config, 'legacy config', identity.config_sha256)
    patch_sha = _pinned_hash(patch, 'patch', identity.patch_sha256)
    neutral_sha = _hash(neutral_config, 'neutral config')
    try:
        neutral_core = load_core(json.loads(neutral_config.read_bytes()),
                                 config_key=neutral_config.stem)
    except (OSError, ValueError) as exc:
        raise TypedBindingError('neutral config is unavailable or invalid') from exc
    if neutral_core.core_digest != raw.get('core_digest'):
        raise TypedBindingError('neutral config core digest drift')
    selected = tuple(identity.selected_sources)
    if tuple(raw.get('rtl_files', ())) != tuple(item.path for item in selected):
        raise TypedBindingError('ordered selected source list drift')
    for item in selected:
        _pinned_hash(source_root / item.path, f'source {item.path}', item.sha256)
    wrapper_sha = _pinned_hash(wrapper, 'wrapper', identity.overlay_sha256)
    chosen = raw.get('integration_wrapper_vhdl_generics')
    if not isinstance(chosen, dict) or not chosen:
        raise TypedBindingError('explicit integration wrapper generic selection required')
    expected = dict(manifest.generics)
    if chosen != expected or any(type(chosen[name]) is not type(value)
                                 for name, value in expected.items() if name in chosen):
        raise TypedBindingError('integration wrapper generic selection conflicts with manifest')
    core_names = {name.lower() for name in raw.get('design', {}).get('vhdl_generics', {})}
    if core_names.intersection(name.lower() for name in chosen):
        raise TypedBindingError('wrapper generic collides with core generic')
    flags = raw.get('tool_options', {}).get('flags', ())
    if any(re.fullmatch(r'-D' + re.escape(name) + r'(?:=.*)?', flag, re.I)
           for flag in flags for name in chosen):
        raise TypedBindingError('wrapper generic also supplied as a preprocessor define')
    provenance = raw.get('provenance', {}).get('integration.wrapper.vhdl_generics')
    if (not isinstance(provenance, dict) or provenance.get('value') != chosen
            or provenance.get('origin') != 'core.integration.wrapper.vhdl_generics'):
        raise TypedBindingError('wrapper generic authored provenance missing or conflicting')
    try:
        declarations = _generic_types(wrapper.read_bytes())
    except OSError as exc:
        raise TypedBindingError('wrapper artifact unavailable') from exc
    for name, value in chosen.items():
        declared = declarations.get(name.lower())
        required = ('boolean' if type(value) is bool else
                    'integer' if type(value) is int else 'string')
        if declared != required:
            raise TypedBindingError(f'wrapper generic {name} type mismatch: {declared!r}; expected {required}')
    if raw.get('frontend') != 'ghdl':
        raise TypedBindingError('typed GHDL argument receipt requires GHDL frontend')
    argv = tuple(f'-g{name}={str(value).lower() if type(value) is bool else value}'
                 for name, value in chosen.items())
    return TypedBindingReceipt(
        MappingProxyType(dict(project_checked_port_map(manifest))),
        MappingProxyType(dict(chosen)), argv, wrapper_sha, effective_job.digest,
        _freeze(provenance), identity.config_sha256, neutral_sha,
        patch_sha, revision, tuple((item.path, item.sha256) for item in selected),
    )
