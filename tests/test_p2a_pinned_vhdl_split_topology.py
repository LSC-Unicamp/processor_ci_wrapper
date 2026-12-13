"""Pure selected F03x/T02x saved-role topology receipts."""

import json
from pathlib import Path

import pytest

import main
from core.f03x_checked_binding import check_binding
from core.pinned_vhdl_split_topology import admit_selected_split_roles
from core.t02x_semantic_admission import ROLE_GROUPS


RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
F03X_SOURCE = RV / 'cores/F03x/klessydra-f0-3th/STR-Klessydra_top.vhd'
F03X_OVERLAY = RV / 'overlay/F03x/wrappers/F03x.vhd'
T02X_SOURCE = RV / 'cores/T02x'
T02X_CONFIG = Path(__file__).resolve().parents[1] / 'tests/fixtures/t02x_original_known_bad.json'


def test_exact_saved_role_receipt_reports_legacy_conflict_without_storage_claim():
    instruction = tuple(ROLE_GROUPS['instruction'])
    data = tuple(ROLE_GROUPS['data'])
    for profile in ('F03x', 'T02x'):
        receipt = admit_selected_split_roles(profile, 'native/custom',
                                              instruction, data, False)
        assert receipt.status == 'observed_split_roles'
        assert receipt.legacy_two_memory is False
        assert receipt.legacy_role_disagreement is True
        assert receipt.physical_storage == 'unknown'
        assert dict(receipt.port_names_by_role)['instruction'] == tuple(sorted(instruction))
        assert dict(receipt.port_names_by_role)['data'] == tuple(sorted(data))
        assert admit_selected_split_roles(profile, 'native/custom', data, instruction,
                                          False).status == 'unsupported'
        assert admit_selected_split_roles(profile, 'native/custom', instruction, data,
                                          True).status == 'unsupported'


def test_selected_f03x_rejects_nonmatching_legacy_flag_after_semantic_admission():
    assert len(check_binding(F03X_SOURCE, F03X_OVERLAY,
                             {'PIPELINED_WISHBONE': True}, legacy_two_memory=False)) == 40
    with pytest.raises(ValueError, match='split-role topology unsupported'):
        check_binding(F03X_SOURCE, F03X_OVERLAY,
                      {'PIPELINED_WISHBONE': True}, legacy_two_memory=None)


def test_selected_t02x_rejects_legacy_conflict_mutation_before_render():
    selected = json.loads(T02X_CONFIG.read_text())
    selected['interface']['t02x_readonly_instruction_opt_in'] = True
    assert main._preflight_t02x_readonly_instruction_opt_in(
        selected, 'T02x', T02X_SOURCE, False, True)
    selected['two_memory'] = True
    with pytest.raises(ValueError, match='split-role topology'):
        main._preflight_t02x_readonly_instruction_opt_in(
            selected, 'T02x', T02X_SOURCE, False, True)
    selected['interface']['t02x_readonly_instruction_opt_in'] = False
    assert not main._preflight_t02x_readonly_instruction_opt_in(
        selected, 'T02x', T02X_SOURCE, False, True)
