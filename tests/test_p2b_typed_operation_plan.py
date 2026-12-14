"""One focused pure check for selected F03x typed operation admission."""
from dataclasses import replace
from pathlib import Path

import pytest

from core.f03x_checked_binding import check_binding
from core.typed_operation_plan import (
    Net, Operation, OperationError, OperationPlan, Target, admit_typed_operations,
)


BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
TOP = BENCH / 'cores/F03x/klessydra-f0-3th/STR-Klessydra_top.vhd'
OVERLAY = BENCH / 'overlay/F03x/wrappers/F03x.vhd'


def test_pure_operations_and_selected_f03x_address_mutant(tmp_path: Path):
    plan = OperationPlan(
        'typed-operation-plan/v1',
        (Target('reset_n', 'core_port', 'in', 1, 'reset_active_low'),
         Target('address', 'assignment', 'out', 32, 'instruction_address'),
         Target('optional_status', 'core_port', 'out', 1, 'other', False)),
        (Net('rst_core', 1), Net('raw_address', 32)),
        (Operation('reset_n', 'invert1', 'rst_core'),
         Operation('address', 'u32_sub_const', 'raw_address', 0x80),
         Operation('optional_status', 'open_optional_output')),
    )
    actual = {
        'reset_n': 'not rst_core',
        'address': 'std_logic_vector(unsigned(raw_address) - 16#80#)',
        'optional_status': 'open',
    }
    assert dict(admit_typed_operations(plan, actual)) == actual
    for changed in (
        replace(plan, schema_version='typed-operation-plan/v2'),
        replace(plan, nets=(Net('rst_core', 2), Net('raw_address', 32))),
        replace(plan, operations=(Operation('reset_n', 'identity', 'rst_core'),
                                  *plan.operations[1:])),
        replace(plan, operations=(*plan.operations, plan.operations[0])),
        replace(plan, operations=plan.operations[:-1]),
        replace(plan, targets=(*plan.targets[:-1],
                               replace(plan.targets[-1], required=True))),
    ):
        with pytest.raises(OperationError):
            admit_typed_operations(changed, actual)
    with pytest.raises(OperationError, match='expression differs'):
        admit_typed_operations(plan, {**actual, 'address': 'raw_address'})

    assert len(check_binding(TOP, OVERLAY, {'PIPELINED_WISHBONE': True},
                             legacy_two_memory=False)) == 40
    changed_overlay = tmp_path / 'F03x.vhd'
    changed_overlay.write_text(OVERLAY.read_text().replace(
        'unsigned(core_addr_raw) - 16#80#',
        'unsigned(core_addr_raw) - 16#84#',
    ))
    with pytest.raises(OperationError, match='operation expression differs: core_addr'):
        check_binding(TOP, changed_overlay, {'PIPELINED_WISHBONE': True},
                      legacy_two_memory=False)
