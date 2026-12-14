"""Named AXI Dual port admission cannot silently certify instruction roles."""

from dataclasses import replace

from core.axi4lite_dual_selected_observation import _EXPECTED as _LITE
from core.interface_topology import TopologyEvidence
from core.named_axi_dual_role_scope import assess_named_axi_dual_role_scope
from core.observed_protocol import SelectedInterfaceAdmission
from core.simple_axi4_dual_selected_observation import _EXPECTED as _SIMPLE


def _admission(protocol: str) -> SelectedInterfaceAdmission:
    names = _LITE if protocol == 'axi4-lite' else _SIMPLE
    data = tuple(sorted(name for name in names if name.startswith('DATA_')))
    primary = tuple(sorted(name for name in names
                           if name not in ('clk_i', 'rst_ni') and not name.startswith('DATA_')))
    groups = (('clock', ('clk_i',)), ('data', data),
              ('instruction', ()), ('other', primary),
              ('reset', ('rst_ni',)), ('unified', ()))
    topology = TopologyEvidence('observed_distinct_cpu_endpoints',
                                'Exact endpoints, primary traffic unclassified.',
                                groups, False, physical_storage='unknown')
    return SelectedInterfaceAdmission('admitted', 'Exact selected top.',
                                      protocol, topology)


def test_both_named_dual_public_capabilities_keep_role_unproved():
    for protocol in ('axi4-lite', 'simple-axi4'):
        result = assess_named_axi_dual_role_scope(_admission(protocol))
        assert (result.status, result.public_capability_admitted,
                result.p2a_role_certified) == ('role_unproved', True, False)
        assert 'source-bound' in result.reason


def test_role_label_or_non_named_admission_cannot_certify():
    admitted = _admission('simple-axi4')
    changed_groups = tuple((name, ('ARADDR',) if name == 'instruction' else ports)
                           for name, ports in admitted.topology.port_names_by_role)
    mislabeled = replace(admitted, topology=replace(
        admitted.topology, port_names_by_role=changed_groups))
    assert assess_named_axi_dual_role_scope(mislabeled).status == 'unsupported'
    assert not assess_named_axi_dual_role_scope(mislabeled).p2a_role_certified
    assert assess_named_axi_dual_role_scope(
        replace(admitted, protocol='wishbone-classic')).status == 'unsupported'
    assert assess_named_axi_dual_role_scope(None).status == 'unsupported'


def test_same_size_renamed_endpoint_cannot_claim_named_capability():
    admitted = _admission('axi4-lite')
    changed_groups = tuple((name, ('DATA_UNKNOWN',) + ports[1:]
                            if name == 'data' else ports)
                           for name, ports in admitted.topology.port_names_by_role)
    renamed = replace(admitted, topology=replace(
        admitted.topology, port_names_by_role=changed_groups))
    result = assess_named_axi_dual_role_scope(renamed)
    assert (result.status, result.public_capability_admitted,
            result.p2a_role_certified) == ('unsupported', False, False)
