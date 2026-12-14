"""Named VHDL simple AXI4 Dual rendered identity-edge controls."""

import re

import pytest

import core.simple_axi4_vhdl_dual_operations as operations
from core.make_wrapper import (
    AXI4_CORE_FEEDBACK_WIDTHS, AXI4_VHDL_SIMPLE_FORWARD_WIDTHS,
    generate_instance_vhdl,
)
from core.typed_operation_plan import OperationError
from test_p4a_simple_sv_dual_public_accepted import CORE_CHANNELS
from test_p4a_simple_vhdl_dual_public_accepted import _core


CORE = _core()
NAMES = (tuple('AXI_' + name for name in CORE_CHANNELS) +
         tuple('DATA_AXI_' + name for name in CORE_CHANNELS))
MAPPING = {name: name for name in NAMES}
OPTIONS = {'second_memory': True, 'use_adapter': True,
           'axi4_core_feedback': True}


def _admit(instance):
    operations.admit_selected_simple_axi4_vhdl_dual_operations(
        instance, AXI4_VHDL_SIMPLE_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)


def test_exact_primary_and_data_edges_reject_mutated_associations():
    instance, *_ = generate_instance_vhdl(
        CORE, MAPPING.copy(), simple_axi4_dual_complete=True, **OPTIONS)
    _admit(instance)
    for signal, replacement in (
        ('AXI_AWADDR', 'DATA_AXI_AWADDR'),
        ('DATA_AXI_AWREADY', 'AXI_AWREADY'),
        ('DATA_AXI_RDATA', "(others => '0')"),
        ('AXI_BVALID', 'open'),
    ):
        changed, count = re.subn(
            rf'(?m)^(\s*{signal}\s*=>\s*){signal}\b',
            lambda match: match[1] + replacement, instance, count=1)
        assert count == 1
        with pytest.raises(OperationError):
            _admit(changed)
    missing, count = re.subn(r'(?m)^\s*DATA_AXI_RVALID\s*=>[^\n]*\n',
                             '', instance, count=1)
    assert count == 1
    with pytest.raises(OperationError):
        _admit(missing)
    selected_line = re.search(r'(?m)^\s*AXI_AWADDR\s*=>[^\n]*\n', instance)
    assert selected_line is not None
    duplicated = instance.replace(selected_line[0], selected_line[0] * 2, 1)
    assert duplicated != instance
    with pytest.raises(OperationError):
        _admit(duplicated)


def test_casefolded_data_port_and_named_hook_only(monkeypatch):
    mixed = CORE.replace('DATA_AXI_AWREADY : in std_logic;',
                         'data_axi_awready : IN std_logic;')
    assert mixed != CORE
    casefolded, *_ = generate_instance_vhdl(
        mixed, MAPPING.copy(), simple_axi4_dual_complete=True, **OPTIONS)
    assert 'data_axi_awready => DATA_AXI_AWREADY' in casefolded
    _admit(casefolded)

    def reject(*_args):
        raise OperationError('named Dual expression rejected')

    monkeypatch.setattr(operations,
                        'admit_selected_simple_axi4_vhdl_dual_operations', reject)
    with pytest.raises(OperationError, match='named Dual expression rejected'):
        generate_instance_vhdl(CORE, MAPPING.copy(),
                               simple_axi4_dual_complete=True, **OPTIONS)
    generate_instance_vhdl(CORE, MAPPING.copy(), **OPTIONS)
