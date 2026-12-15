"""Tool-observed admission for one named AXI4-Lite Single CPU profile."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

from core.interface_topology import TopologyEvidence
from core.make_wrapper import AXI4LITE_CORE_FEEDBACK_WIDTHS, AXI4LITE_FORWARD_WIDTHS
from core.observed_protocol import SelectedInterfaceAdmission, detect_observed_protocol
from core.verilator_port_evidence import PortEvidence as SvPortEvidence, observe_sv_top
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence, observe_vhdl_top


_EXPECTED = {
    'clk_i': ('input', 1), 'rst_ni': ('input', 1),
    **{name: ('output', width) for name, width in AXI4LITE_FORWARD_WIDTHS.items()},
    **{name: ('input', width) for name, width in AXI4LITE_CORE_FEEDBACK_WIDTHS.items()},
}


def admit_axi4lite_single_observation(
    observation: SvPortEvidence | VhdlPortEvidence, *, legacy_two_memory: object,
) -> SelectedInterfaceAdmission:
    """Require the exact fresh CPU-side pins, then issue a unified-role receipt."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    if legacy_two_memory is not None and type(legacy_two_memory) is not bool:
        return reject('Legacy two_memory must be Boolean or absent.')
    if legacy_two_memory is True:
        return reject('AXI4-Lite Single unified CPU role conflicts with two_memory=true.')
    detected = detect_observed_protocol(observation)
    if (detected.status, detected.protocol, detected.profile) != (
            'identified', 'axi4-lite', 'axi4lite-master32'):
        return reject(f'Selected AXI4-Lite protocol is {detected.status}: {detected.reason}')
    if isinstance(observation, SvPortEvidence) and observation.resolved_parameters is None:
        return reject('Selected AXI4-Lite SV top has no resolved parameter evidence.')
    spec = observation.interface
    if spec is None or len(spec.ports) != len(_EXPECTED):
        return reject('Selected AXI4-Lite top requires exactly 21 observed CPU ports.')
    actual = {port.name: (port.direction, port.width) for port in spec.ports}
    expected = ({name.casefold(): shape for name, shape in _EXPECTED.items()}
                if isinstance(observation, VhdlPortEvidence) else _EXPECTED)
    if len(actual) != len(expected) or actual != expected:
        return reject('Selected AXI4-Lite top port names, directions or widths differ.')
    groups = {
        'clock': ('clk_i',), 'reset': ('rst_ni',),
        'unified': tuple(sorted(set(actual) - {'clk_i', 'rst_ni'})),
    }
    topology = TopologyEvidence(
        'observed_unified_role', 'Exact source-pinned AXI4-Lite CPU ports have one unified bus role.',
        tuple((role, groups.get(role, ())) for role in
              ('clock', 'data', 'instruction', 'other', 'reset', 'unified')),
        legacy_two_memory, physical_storage='unknown',
        observation_kind=('verilator_json' if isinstance(observation, SvPortEvidence)
                          else 'ghdl_xml_synth_json'),
        legacy_role_disagreement=False if legacy_two_memory is False else None,
    )
    return SelectedInterfaceAdmission('admitted', 'Exact AXI4-Lite Single selected top admitted.',
                                      detected.protocol, topology)


def observe_selected_axi4lite_single(
    config: Mapping[str, object], source_root: Path, *, is_vhdl: bool,
) -> SelectedInterfaceAdmission:
    """Observe one authored, unprepared source before selected rendering."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    files = config.get('files')
    top = config.get('top_module')
    if any(config.get(key) for key in (
            'patch', 'pre_script', 'sim_files', 'include_dirs',
            'extra_flags', 'simulation_extra_flags')):
        return reject('Selected AXI4-Lite observation requires unprepared source bytes and no extra flags.')
    if (not isinstance(files, list) or len(files) != 1 or
            any(not isinstance(name, str) or not name or Path(name).is_absolute()
                or '..' in Path(name).parts for name in files) or
            not isinstance(top, str) or not top):
        return reject('Selected AXI4-Lite sources or top are malformed.')
    if config.get('generic_map') is not None or config.get('parameter_overrides') is not None:
        return reject('Selected AXI4-Lite generic or parameter overrides are unsupported.')
    root = Path(source_root).resolve()
    try:
        paths = [root / name for name in files]
        if any(path.is_symlink() or not path.is_file() or
               not path.resolve().is_relative_to(root) for path in paths):
            return reject('Selected AXI4-Lite source is missing, symlinked or outside source root.')
        if not is_vhdl and b'`include' in paths[0].read_bytes():
            return reject('Selected AXI4-Lite SV source includes are unsupported.')
        observed = (observe_vhdl_top(paths, top, protocol='unclassified', generic_overrides={})
                    if is_vhdl else observe_sv_top(paths, top, protocol='unclassified',
                                                      require_resolved_parameters=True))
    except (OSError, ValueError, TypeError) as error:
        return reject(f'Selected AXI4-Lite observation input failed: {error}')
    return admit_axi4lite_single_observation(observed, legacy_two_memory=config.get('two_memory'))
