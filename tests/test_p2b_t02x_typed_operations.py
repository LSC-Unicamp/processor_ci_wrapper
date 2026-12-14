"""One source-pinned selected T02x typed-operation admission control."""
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
