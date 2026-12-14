"""Finite tool-observed admission for the named AXI4-Lite Dual CPU profile."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

from core.axi4lite_selected_observation import _EXPECTED as _CORE_EXPECTED
from core.interface_topology import TopologyEvidence
from core.observed_protocol import SelectedInterfaceAdmission, detect_observed_protocol
from core.verilator_port_evidence import PortEvidence as SvPortEvidence, observe_sv_top
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence, observe_vhdl_top


_BUS_EXPECTED = {name: shape for name, shape in _CORE_EXPECTED.items()
                 if name not in ('clk_i', 'rst_ni')}
_EXPECTED = {**_CORE_EXPECTED,
             **{'DATA_' + name: shape for name, shape in _BUS_EXPECTED.items()}}


def admit_axi4lite_dual_observation(
    observation: SvPortEvidence | VhdlPortEvidence, *, legacy_two_memory: object,
) -> SelectedInterfaceAdmission:
    """Classify the original full tool record, then require both exact roles."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    if legacy_two_memory is not None and type(legacy_two_memory) is not bool:
        return reject('Legacy two_memory must be Boolean or absent.')
    detected = detect_observed_protocol(observation)
    if (detected.status, detected.protocol, detected.profile) != (
            'identified', 'axi4-lite', 'axi4lite-master32'):
        return reject(f'Selected AXI4-Lite core protocol is {detected.status}: {detected.reason}')
    if isinstance(observation, SvPortEvidence) and observation.resolved_parameters is None:
        return reject('Selected AXI4-Lite Dual SV top has no resolved parameter evidence.')
    spec = observation.interface
    if spec is None or len(spec.ports) != len(_EXPECTED):
        return reject('Selected AXI4-Lite Dual top requires exactly 40 observed CPU ports.')
    actual = {port.name: (port.direction, port.width) for port in spec.ports}
    expected = ({name.casefold(): shape for name, shape in _EXPECTED.items()}
                if isinstance(observation, VhdlPortEvidence) else _EXPECTED)
    if len(actual) != len(expected) or actual != expected:
        return reject('Selected AXI4-Lite Dual names, directions or widths differ.')
    core = tuple(sorted(name for name in actual if name not in ('clk_i', 'rst_ni')
                        and not name.casefold().startswith('data_')))
    data = tuple(sorted(name for name in actual if name.casefold().startswith('data_')))
    if len(core) != 19 or len(data) != 19:
        return reject('Selected AXI4-Lite Dual core/data role counts differ.')
    # The primary/core endpoint is not proved instruction-only. DATA_ is the
    # selected data-adapter endpoint by the exact generated Dual wiring.
    groups = {'clock': ('clk_i',), 'reset': ('rst_ni',),
              'other': core, 'data': data}
    topology = TopologyEvidence(
        'observed_distinct_cpu_endpoints',
        'Exact source-pinned primary/core and DATA_ CPU endpoints are distinct; primary traffic is unclassified.',
        tuple((role, groups.get(role, ())) for role in
              ('clock', 'data', 'instruction', 'other', 'reset', 'unified')),
        legacy_two_memory, physical_storage='unknown',
        observation_kind=('verilator_json' if isinstance(observation, SvPortEvidence)
                          else 'ghdl_xml_synth_json'),
        legacy_role_disagreement=(not legacy_two_memory if legacy_two_memory is not None else None),
    )
    return SelectedInterfaceAdmission('admitted', 'Exact selected AXI4-Lite Dual top admitted.',
                                      detected.protocol, topology)


def observe_selected_axi4lite_dual(
    config: Mapping[str, object], source_root: Path, *, is_vhdl: bool,
) -> SelectedInterfaceAdmission:
    """Observe one unprepared full selected source before public rendering."""
    def reject(reason: str) -> SelectedInterfaceAdmission:
        return SelectedInterfaceAdmission('unsupported', reason, None, None)

    files = config.get('files')
    top = config.get('top_module')
    if any(config.get(key) for key in (
            'patch', 'pre_script', 'sim_files', 'include_dirs',
            'extra_flags', 'simulation_extra_flags')):
        return reject('Selected AXI4-Lite Dual observation requires unprepared source bytes and no extra flags.')
    if (not isinstance(files, list) or len(files) != 1 or
            any(not isinstance(name, str) or not name or Path(name).is_absolute()
                or '..' in Path(name).parts for name in files) or
            not isinstance(top, str) or not top):
        return reject('Selected AXI4-Lite Dual sources or top are malformed.')
    if config.get('generic_map') is not None or config.get('parameter_overrides') is not None:
        return reject('Selected AXI4-Lite Dual generic or parameter overrides are unsupported.')
    root = Path(source_root).resolve()
    try:
        paths = [root / name for name in files]
        if any(path.is_symlink() or not path.is_file() or
               not path.resolve().is_relative_to(root) for path in paths):
            return reject('Selected AXI4-Lite Dual source is missing, symlinked or outside source root.')
        if not is_vhdl and b'`include' in paths[0].read_bytes():
            return reject('Selected AXI4-Lite Dual SV source includes are unsupported.')
        observed = (observe_vhdl_top(paths, top, protocol='unclassified', generic_overrides={})
                    if is_vhdl else observe_sv_top(paths, top, protocol='unclassified',
                                                      require_resolved_parameters=True))
    except (OSError, ValueError, TypeError) as error:
        return reject(f'Selected AXI4-Lite Dual observation input failed: {error}')
    return admit_axi4lite_dual_observation(observed, legacy_two_memory=config.get('two_memory'))
