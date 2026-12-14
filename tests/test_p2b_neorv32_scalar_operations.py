"""One pinned positive and mutant control for selected NEORV32 scalar edges."""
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
