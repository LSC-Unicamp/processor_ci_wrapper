"""Finite full-record selected-top admission for named simple AXI4 Dual."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import Mapping

from core.interface_plan import InterfaceSpec, PortSpec
from core.interface_topology import TopologyEvidence
from core.observed_protocol import ProtocolDetection, SelectedInterfaceAdmission
from core.simple_axi4_selected_observation import _EXPECTED as _CORE_EXPECTED
from core.verilator_port_evidence import (
    PortEvidence as SvPortEvidence, _hash_regular_source, observe_sv_top,
)
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence, observe_vhdl_top


_BUS_EXPECTED = {name: shape for name, shape in _CORE_EXPECTED.items()
                 if name not in ('clk_i', 'rst_ni')}
_EXPECTED = {**_CORE_EXPECTED,
             **{'DATA_' + name: shape for name, shape in _BUS_EXPECTED.items()}}
_VHDL_ADAPTER_SHA256 = '138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551'


def detect_selected_simple_axi4_dual(
    observation: SvPortEvidence | VhdlPortEvidence,
) -> ProtocolDetection:
    """Classify the original 44-port record, never a projected subset."""
    def reject(reason: str) -> ProtocolDetection:
        return ProtocolDetection('unsupported', None, None, reason)

    if not isinstance(observation, (SvPortEvidence, VhdlPortEvidence)) or observation.status != 'ok':
        return reject('Selected Verilator or GHDL top observation is unavailable.')
    spec = observation.interface
    if not isinstance(spec, InterfaceSpec) or spec.protocol != 'unclassified' or not isinstance(spec.ports, tuple):
        return reject('Selected port-only interface evidence is malformed.')
    hashes = observation.source_hashes
    if not observation.argv or len(hashes) != 1:
        return reject('Selected tool command or single-source pin is missing.')
    if isinstance(observation, VhdlPortEvidence) and tuple(path for path, _ in hashes) != observation.sources:
        return reject('Selected VHDL source list differs from its pins.')
    try:
        for path, digest in hashes:
            in_command = (path in observation.argv if isinstance(observation, SvPortEvidence)
                          else any(path in command for command in observation.argv))
            if (not isinstance(path, str) or not Path(path).is_absolute()
                    or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                    or not in_command or _hash_regular_source(Path(path)) != digest):
                return reject('Selected source pin is stale or malformed.')
    except (OSError, TypeError, ValueError):
        return reject('Selected source pin is stale or malformed.')
    actual = {}
    folded = set()
    for port in spec.ports:
        if (not isinstance(port, PortSpec) or not isinstance(port.name, str)
                or port.name.casefold() in folded or port.direction not in ('input', 'output')
                or type(port.width) is not int or port.width <= 0):
            return reject('Selected top port evidence is malformed or case-colliding.')
        folded.add(port.name.casefold())
        actual[port.name] = (port.direction, port.width)
    expected = ({name.casefold(): shape for name, shape in _EXPECTED.items()}
                if isinstance(observation, VhdlPortEvidence) else _EXPECTED)
    if len(actual) != 44 or actual != expected:
        return reject('Selected simple AXI4 Dual ports differ in name, direction or width.')
    return ProtocolDetection('identified', 'simple-axi4', 'simple32-id4-onebeat-okay-v1',
                             'Exact full source-pinned simple AXI4 Dual master ports observed.')


def admit_selected_simple_axi4_dual(
    observation: SvPortEvidence | VhdlPortEvidence, *, legacy_two_memory: object,
) -> SelectedInterfaceAdmission:
    """Record distinct primary/data CPU endpoints without storage inference."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    if legacy_two_memory is not None and type(legacy_two_memory) is not bool:
        return reject('Legacy two_memory must be Boolean or absent.')
    detected = detect_selected_simple_axi4_dual(observation)
    if detected.status != 'identified':
        return reject(detected.reason)
    if isinstance(observation, SvPortEvidence) and observation.resolved_parameters is None:
        return reject('Selected simple AXI4 Dual SV top has no resolved parameter evidence.')
    actual = {port.name for port in observation.interface.ports}
    primary = tuple(sorted(name for name in actual if name not in ('clk_i', 'rst_ni')
                           and not name.casefold().startswith('data_axi_')))
    data = tuple(sorted(name for name in actual if name.casefold().startswith('data_axi_')))
    if len(primary) != 21 or len(data) != 21:
        return reject('Selected simple AXI4 Dual primary/data endpoint counts differ.')
    groups = {'clock': ('clk_i',), 'reset': ('rst_ni',),
              'other': primary, 'data': data}
    topology = TopologyEvidence(
        'observed_distinct_cpu_endpoints',
        'Exact primary/core and DATA_AXI_ CPU endpoints differ; primary traffic is unclassified.',
        tuple((role, groups.get(role, ())) for role in
              ('clock', 'data', 'instruction', 'other', 'reset', 'unified')),
        legacy_two_memory, physical_storage='unknown',
        observation_kind=('verilator_json' if isinstance(observation, SvPortEvidence)
                          else 'ghdl_xml_synth_json'),
        legacy_role_disagreement=(not legacy_two_memory if legacy_two_memory is not None else None),
    )
    return SelectedInterfaceAdmission('admitted', 'Exact selected simple AXI4 Dual top admitted.',
                                      detected.protocol, topology)


def observe_selected_simple_axi4_dual(
    config: Mapping[str, object], source_root: Path, *, is_vhdl: bool,
) -> SelectedInterfaceAdmission:
    """Observe one unprepared source before public selected rendering."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    files = config.get('files')
    top = config.get('top_module')
    if any(config.get(key) for key in (
            'patch', 'pre_script', 'sim_files', 'include_dirs',
            'extra_flags', 'simulation_extra_flags')):
        return reject('Selected simple AXI4 Dual observation requires unprepared source bytes and no extra flags.')
    if (not isinstance(files, list) or len(files) != (2 if is_vhdl else 1) or
            not isinstance(files[0], str) or not files[0] or
            Path(files[0]).is_absolute() or '..' in Path(files[0]).parts or
            not isinstance(top, str) or not top):
        return reject('Selected simple AXI4 Dual sources or top are malformed.')
    if config.get('generic_map') is not None or config.get('parameter_overrides') is not None:
        return reject('Selected simple AXI4 Dual generic or parameter overrides are unsupported.')
    root = Path(source_root).resolve()
    try:
        paths = [root / files[0]]
        if (paths[0].is_symlink() or not paths[0].is_file() or
                not paths[0].resolve().is_relative_to(root)):
            return reject('Selected simple AXI4 Dual source is missing, symlinked or outside source root.')
        if is_vhdl:
            adapter = Path(__file__).resolve().parents[1] / 'internal/axi4_to_wishbone.vhd'
            if (not isinstance(files[1], str) or files[1] != str(adapter)
                    or adapter.is_symlink() or not adapter.is_file()
                    or hashlib.sha256(adapter.read_bytes()).hexdigest() != _VHDL_ADAPTER_SHA256):
                return reject('Selected simple AXI4 Dual VHDL adapter path or pin changed.')
        if not is_vhdl and b'`include' in paths[0].read_bytes():
            return reject('Selected simple AXI4 Dual SV source includes are unsupported.')
        observed = (observe_vhdl_top(paths, top, protocol='unclassified', generic_overrides={})
                    if is_vhdl else observe_sv_top(paths, top, protocol='unclassified',
                                                      require_resolved_parameters=True))
    except (OSError, ValueError, TypeError) as error:
        return reject(f'Selected simple AXI4 Dual observation input failed: {error}')
    return admit_selected_simple_axi4_dual(observed, legacy_two_memory=config.get('two_memory'))
