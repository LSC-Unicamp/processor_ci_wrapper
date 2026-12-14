"""Tool-grounded admission for the selected 32-bit AHB Single CPU port profile."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

from core.interface_topology import TopologyEvidence
from core.make_wrapper import AHB_SINGLE_PORTS
from core.observed_protocol import SelectedInterfaceAdmission, detect_observed_protocol
from core.verilator_port_evidence import PortEvidence as SvPortEvidence, observe_sv_top
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence, observe_vhdl_top


def admit_ahb_single_observation(
    observation: SvPortEvidence | VhdlPortEvidence,
    *, legacy_two_memory: object,
) -> SelectedInterfaceAdmission:
    """Require one fresh exact selected top and explicit unified CPU bus roles."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    if legacy_two_memory is not None and type(legacy_two_memory) is not bool:
        return reject('Legacy two_memory must be Boolean or absent.')
    if legacy_two_memory is True:
        return reject('AHB Single unified CPU role conflicts with legacy two_memory=true.')
    detected = detect_observed_protocol(observation)
    if (detected.status, detected.protocol, detected.profile) != (
            'identified', 'ahb-lite', 'ahblite-master32'):
        return reject(f'Selected AHB protocol is {detected.status}: {detected.reason}')
    if isinstance(observation, SvPortEvidence) and observation.resolved_parameters is None:
        return reject('Selected AHB SV top has no resolved parameter evidence.')
    spec = observation.interface
    if spec is None or len(spec.ports) != len(AHB_SINGLE_PORTS):
        return reject('Selected AHB top requires exactly 13 observed CPU ports.')
    actual = {port.name: (port.direction, port.width) for port in spec.ports}
    # VHDL identifiers are case-insensitive, and observe_vhdl_top emits them
    # lowercase. SV identifiers retain their exact case.
    expected = ({name.casefold(): shape for name, shape in AHB_SINGLE_PORTS.items()}
                if isinstance(observation, VhdlPortEvidence) else AHB_SINGLE_PORTS)
    if len(actual) != len(expected) or actual != expected:
        return reject('Selected AHB top port names, directions or widths differ.')
    roles = {
        'clock': ('clk_i',), 'reset': ('rst_ni',),
        'unified': tuple(sorted(set(actual) - {'clk_i', 'rst_ni'})),
    }
    topology = TopologyEvidence(
        'observed_unified_role', 'Exact source-pinned AHB CPU ports have one unified bus role.',
        tuple((role, roles.get(role, ())) for role in
              ('clock', 'data', 'instruction', 'other', 'reset', 'unified')),
        legacy_two_memory, physical_storage='unknown',
        observation_kind=('verilator_json' if isinstance(observation, SvPortEvidence)
                          else 'ghdl_xml_synth_json'),
        legacy_role_disagreement=False if legacy_two_memory is False else None,
    )
    return SelectedInterfaceAdmission('admitted', 'Exact AHB Single selected top admitted.',
                                      detected.protocol, topology)


def observe_selected_ahb_single(
    config: Mapping[str, object], source_root: Path, *, is_vhdl: bool,
) -> SelectedInterfaceAdmission:
    """Observe the authored selected source set before any generated rendering."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    files = config.get('files')
    top = config.get('top_module')
    if any(config.get(key) for key in (
            'patch', 'pre_script', 'sim_files', 'include_dirs',
            'extra_flags', 'simulation_extra_flags')):
        return reject('Selected AHB observation requires unprepared source bytes and no extra flags.')
    if (not isinstance(files, list) or len(files) != 1 or
            any(not isinstance(name, str) or not name or Path(name).is_absolute()
                or '..' in Path(name).parts for name in files) or
            not isinstance(top, str) or not top):
        return reject('Selected AHB sources or top are malformed.')
    if config.get('generic_map') is not None or config.get('parameter_overrides') is not None:
        return reject('Selected AHB generic or parameter overrides are unsupported.')
    root = Path(source_root).resolve()
    try:
        paths = [root / name for name in files]
        if any(path.is_symlink() or not path.is_file() or
               not path.resolve().is_relative_to(root) for path in paths):
            return reject('Selected AHB source is missing, symlinked or outside source root.')
        if not is_vhdl and b'`include' in paths[0].read_bytes():
            return reject('Selected AHB SV source includes are unsupported.')
        if is_vhdl:
            observed = observe_vhdl_top(paths, top, protocol='unclassified', generic_overrides={})
        else:
            observed = observe_sv_top(paths, top, protocol='unclassified',
                                                      require_resolved_parameters=True)
    except (OSError, ValueError, TypeError) as error:
        return reject(f'Selected AHB observation input failed: {error}')
    return admit_ahb_single_observation(
        observed, legacy_two_memory=config.get('two_memory'),
    )
