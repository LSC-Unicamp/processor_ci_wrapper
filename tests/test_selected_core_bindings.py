"""Selected real-core and typed binding checks."""

from __future__ import annotations

# test_p2b_neorv32_scalar_operations.py

import hashlib

from pathlib import Path

import pytest

from core.make_wrapper import generate_instance_vhdl

from core.neorv32_record_binding import (
    CONNECTIONS, CPU_SHA256, GENERIC_VALUES,
)

from core.neorv32_scalar_operations import SCALAR_EDGES, admit_rendered_scalar_operations

from core.typed_operation_plan import OperationError

CPU = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32/rtl/core/neorv32_cpu.vhd')

def test_selected_neorv32_pure_scalar_edges_and_mutants():
    assert hashlib.sha256(CPU.read_bytes()).hexdigest() == CPU_SHA256
    assert len(GENERIC_VALUES) == 47 and len(SCALAR_EDGES) == 8
    instance, *_ = generate_instance_vhdl(
        CPU.read_text(), CONNECTIONS, second_memory=True,
        source_library='neorv32', generic_overrides=GENERIC_VALUES,
        neorv32_record_binding_opt_in=True)
    admit_rendered_scalar_operations(instance)
    for old, new in (
        ('rstn_i     => not rst_core', 'rstn_i     => rst_core'),
        ("firq_i     => (others => '0')", "firq_i     => (others => '1')"),
        ('sleep_o    => open', "sleep_o    => '0'"),
        ('ibus_req_o => ibus_req', 'ibus_req_o => dbus_req'),
    ):
        changed = instance.replace(old, new)
        assert changed != instance
        with pytest.raises(OperationError):
            admit_rendered_scalar_operations(changed)

# test_p2b_t02x_typed_operations.py

import hashlib

import json

from pathlib import Path

import pytest

from core.hdl_process import process_vhdl

from core.make_wrapper import generate_instance_vhdl

from core.t02x_typed_operations import admit_selected_t02x_pure_operations

from core.typed_operation_plan import OperationError

ROOT = Path(__file__).resolve().parents[1]

CONFIG = ROOT / 'tests/fixtures/t02x_original_known_bad.json'

SOURCE = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x')

def test_selected_t02x_pure_render_and_expression_mutants():
    assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == (
        'b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d')
    config = json.loads(CONFIG.read_text())
    header, *_ = process_vhdl('T02x', config['top_module'], config['files'],
                              config['include_dirs'], config['extra_flags'], SOURCE)
    assert hashlib.sha256(header.encode()).hexdigest() == (
        'df976a89dbe81d1ef3aed9efd1e64430e59bc047c52bf80b084bca50b0a0ef92')
    instance, assignments, *_ = generate_instance_vhdl(
        header, config['connections'], second_memory=True,
        t02x_readonly_instruction_opt_in=True)
    admit_selected_t02x_pure_operations(instance, assignments)

    for changed_instance, changed_assignments in (
        (instance.replace("clock_en_i          => '1'", "clock_en_i          => '0'"), assignments),
        (instance.replace('instr_addr_o        => t02x_addr',
                          'instr_addr_o        => t02x_data_addr'), assignments),
        (instance, assignments.replace("core_sel <= (others => '1');",
                                        "core_sel <= (others => '0');")),
    ):
        assert (changed_instance, changed_assignments) != (instance, assignments)
        with pytest.raises(OperationError):
            admit_selected_t02x_pure_operations(changed_instance, changed_assignments)

# test_p2b_typed_operation_plan.py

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
