"""Keep named Dual capability admission separate from P2-A role certification."""

from dataclasses import dataclass

from core.axi4lite_dual_selected_observation import _EXPECTED as _LITE_PORTS
from core.observed_protocol import SelectedInterfaceAdmission
from core.simple_axi4_dual_selected_observation import _EXPECTED as _SIMPLE_PORTS


_NAMED_DUAL_PROTOCOLS = frozenset(('axi4-lite', 'simple-axi4'))


@dataclass(frozen=True)
class NamedDualRoleScope:
    status: str
    public_capability_admitted: bool
    p2a_role_certified: bool
    reason: str


def assess_named_axi_dual_role_scope(
    admission: SelectedInterfaceAdmission,
) -> NamedDualRoleScope:
    """Classify the existing exact port admission without inventing CPU roles.

    The named Dual routes remain selectable. A P2-A certificate requires a
    separate source-bound instruction/data origin receipt and, where needed,
    an accepted trace. Neither is present in the named port admission.
    """
    def unsupported(reason: str) -> NamedDualRoleScope:
        return NamedDualRoleScope('unsupported', False, False, reason)
    if not isinstance(admission, SelectedInterfaceAdmission):
        return unsupported('Named Dual admission is missing or malformed.')
    topology = admission.topology
    if (admission.status != 'admitted' or
            admission.protocol not in _NAMED_DUAL_PROTOCOLS or
            topology is None or topology.status != 'observed_distinct_cpu_endpoints' or
            topology.physical_storage != 'unknown'):
        return unsupported('Exact named Dual endpoint admission is unavailable.')
    try:
        groups = dict(topology.port_names_by_role)
        expected = (_LITE_PORTS if admission.protocol == 'axi4-lite'
                    else _SIMPLE_PORTS)
        observed_names = (groups['clock'] + groups['reset'] +
                          groups['other'] + groups['data'])
        expected_names = frozenset(expected)
        actual_names = frozenset(observed_names)
        expected_data = frozenset(name for name in expected_names
                                  if name.casefold().startswith('data_'))
        expected_primary = expected_names - expected_data - {'clk_i', 'rst_ni'}
        folded_data = frozenset(name.casefold() for name in expected_data)
        folded_primary = frozenset(name.casefold() for name in expected_primary)
        if (len(groups) != len(topology.port_names_by_role) or
                set(groups) != {'clock', 'reset', 'instruction', 'data', 'other', 'unified'} or
                groups['clock'] != ('clk_i',) or groups['reset'] != ('rst_ni',) or
                len(actual_names) != len(observed_names) or
                (actual_names != expected_names and
                 actual_names != frozenset(name.casefold() for name in expected_names)) or
                (frozenset(groups['data']) != expected_data and
                 frozenset(groups['data']) != folded_data) or
                (frozenset(groups['other']) != expected_primary and
                 frozenset(groups['other']) != folded_primary) or
                groups['instruction'] or groups['unified'] or
                set(groups['data']) & set(groups['other'])):
            return unsupported('Named Dual primary/data role boundary differs.')
    except (TypeError, ValueError):
        return unsupported('Named Dual role record is malformed.')
    return NamedDualRoleScope(
        'role_unproved', True, False,
        'Named Dual ports admit a public capability, but no source-bound '
        'instruction/data origin proves the primary CPU role.')
