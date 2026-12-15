"""Exact split-role receipts for two saved-GHDL-admitted VHDL CPU profiles."""

from core.interface_topology import TopologyEvidence


_INSTRUCTION = (
    'instr_req_o', 'instr_gnt_i', 'instr_rvalid_i', 'instr_addr_o', 'instr_rdata_i',
)
_DATA = (
    'data_req_o', 'data_gnt_i', 'data_rvalid_i', 'data_we_o', 'data_be_o',
    'data_addr_o', 'data_wdata_o', 'data_rdata_i', 'data_err_i',
)
_PROFILES = frozenset(('F03x', 'T02x'))


def admit_selected_split_roles(
    profile: str, semantic_protocol: str,
    instruction_ports: tuple[str, ...], data_ports: tuple[str, ...],
    legacy_two_memory: object,
) -> TopologyEvidence:
    """Report roles only after the caller's exact saved semantic admission.

    The two pinned source profiles share these port names. The receipt never
    says how many physical memories back the separate external role groups.
    """
    groups = (
        ('clock', ('clk_i',)), ('data', tuple(sorted(_DATA))),
        ('instruction', tuple(sorted(_INSTRUCTION))), ('other', ()),
        ('reset', ('rst_ni',)), ('unified', ()),
    )
    if (profile not in _PROFILES or semantic_protocol != 'native/custom' or
            type(legacy_two_memory) is not bool or legacy_two_memory is not False or
            tuple(instruction_ports) != _INSTRUCTION or tuple(data_ports) != _DATA):
        return TopologyEvidence(
            'unsupported', 'Selected saved-GHDL split roles or legacy two_memory differ.',
            (), legacy_two_memory, observation_kind='ghdl_saved_xml',
        )
    return TopologyEvidence(
        'observed_split_roles',
        f'{profile} selected instruction/data CPU roles are distinct; backing storage is unknown.',
        groups, False, physical_storage='unknown',
        observation_kind='ghdl_saved_xml', legacy_role_disagreement=True,
    )
