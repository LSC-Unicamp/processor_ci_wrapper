"""Finite tool-observed admission for selected simple AXI4 Single CPU ports."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Mapping

from core.interface_plan import InterfaceSpec, PortSpec
from core.interface_topology import TopologyEvidence
from core.make_wrapper import AXI4_CORE_FEEDBACK_WIDTHS, AXI4_SV_FORWARD_WIDTHS
from core.observed_protocol import ProtocolDetection, SelectedInterfaceAdmission
from core.verilator_port_evidence import (
    PortEvidence as SvPortEvidence, _hash_regular_source, observe_sv_top,
)
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence, observe_vhdl_top


_EXPECTED = {
    'clk_i': ('input', 1), 'rst_ni': ('input', 1),
    **{name: ('output', width) for name, width in AXI4_SV_FORWARD_WIDTHS.items()},
    **{name: ('input', width) for name, width in AXI4_CORE_FEEDBACK_WIDTHS.items()},
}


def detect_selected_simple_axi4(
    observation: SvPortEvidence | VhdlPortEvidence,
) -> ProtocolDetection:
    """Classify exactly one fresh 32-bit, four-bit-ID, one-beat CPU interface."""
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
    for port in spec.ports:
        if (not isinstance(port, PortSpec) or not isinstance(port.name, str)
                or port.name in actual or port.direction not in ('input', 'output')
                or type(port.width) is not int or port.width <= 0):
            return reject('Selected top port evidence is malformed or duplicated.')
        actual[port.name] = (port.direction, port.width)
    expected = ({name.casefold(): shape for name, shape in _EXPECTED.items()}
                if isinstance(observation, VhdlPortEvidence) else _EXPECTED)
    if len(actual) != len(expected) or actual != expected:
        return reject('Selected simple AXI4 CPU ports differ in name, direction or width.')
    return ProtocolDetection('identified', 'simple-axi4', 'simple32-id4-onebeat-okay-v1',
                             'Exact source-pinned simple AXI4 master ports observed.')


def admit_selected_simple_axi4(
    observation: SvPortEvidence | VhdlPortEvidence, *, legacy_two_memory: object,
) -> SelectedInterfaceAdmission:
    """Attach an explicit unified CPU role without inferring backing storage."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    if legacy_two_memory is not None and type(legacy_two_memory) is not bool:
        return reject('Legacy two_memory must be Boolean or absent.')
    if legacy_two_memory is True:
        return reject('Simple AXI4 Single unified CPU role conflicts with two_memory=true.')
    detected = detect_selected_simple_axi4(observation)
    if detected.status != 'identified':
        return reject(detected.reason)
    if isinstance(observation, SvPortEvidence) and observation.resolved_parameters is None:
        return reject('Selected simple AXI4 SV top has no resolved parameter evidence.')
    actual = {port.name for port in observation.interface.ports}
    groups = {'clock': ('clk_i',), 'reset': ('rst_ni',),
              'unified': tuple(sorted(actual - {'clk_i', 'rst_ni'}))}
    topology = TopologyEvidence(
        'observed_unified_role', 'Exact source-pinned simple AXI4 CPU ports have one unified role.',
        tuple((role, groups.get(role, ())) for role in
              ('clock', 'data', 'instruction', 'other', 'reset', 'unified')),
        legacy_two_memory, physical_storage='unknown',
        observation_kind=('verilator_json' if isinstance(observation, SvPortEvidence)
                          else 'ghdl_xml_synth_json'),
        legacy_role_disagreement=False if legacy_two_memory is False else None,
    )
    return SelectedInterfaceAdmission('admitted', 'Exact selected simple AXI4 Single top admitted.',
                                      detected.protocol, topology)


def observe_selected_simple_axi4(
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
        return reject('Selected simple AXI4 observation requires unprepared source bytes and no extra flags.')
    if (not isinstance(files, list) or len(files) != 1 or
            any(not isinstance(name, str) or not name or Path(name).is_absolute()
                or '..' in Path(name).parts for name in files) or
            not isinstance(top, str) or not top):
        return reject('Selected simple AXI4 sources or top are malformed.')
    if config.get('generic_map') is not None or config.get('parameter_overrides') is not None:
        return reject('Selected simple AXI4 generic or parameter overrides are unsupported.')
    root = Path(source_root).resolve()
    try:
        paths = [root / name for name in files]
        if any(path.is_symlink() or not path.is_file() or
               not path.resolve().is_relative_to(root) for path in paths):
            return reject('Selected simple AXI4 source is missing, symlinked or outside source root.')
        if not is_vhdl and b'`include' in paths[0].read_bytes():
            return reject('Selected simple AXI4 SV source includes are unsupported.')
        observed = (observe_vhdl_top(paths, top, protocol='unclassified', generic_overrides={})
                    if is_vhdl else observe_sv_top(paths, top, protocol='unclassified',
                                                      require_resolved_parameters=True))
    except (OSError, ValueError, TypeError) as error:
        return reject(f'Selected simple AXI4 observation input failed: {error}')
    return admit_selected_simple_axi4(observed, legacy_two_memory=config.get('two_memory'))
