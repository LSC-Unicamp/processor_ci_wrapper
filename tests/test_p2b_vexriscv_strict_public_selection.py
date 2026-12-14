"""One pure strict selected-binding receipt for the pinned Vex Dual route."""

import pytest

import main
from core import vexriscv_dual_admission as pin
from core.vexriscv_dual_selected_renderer import verify_selected_vexriscv_dual_text


SELECTION = main.VexRiscvDualSimulationSelection(
    'SIMULATION', 'error-free-sink-v1',
    'core_sink_quiesced_i', 'data_mem_sink_quiesced_i')


def test_strict_certifies_only_exact_selected_binding(tmp_path, monkeypatch):
    output = tmp_path / 'parent' / 'wrapper'
    seen = []
    original = verify_selected_vexriscv_dual_text

    def record_receipt(text, plan, *, sink_policy):
        seen.append((len(plan.bindings), sink_policy))
        return original(text, plan, sink_policy=sink_policy)

    monkeypatch.setattr('core.vexriscv_dual_selected_renderer.verify_selected_vexriscv_dual_text',
                        record_receipt)
    args = (str(pin._CONFIG.parent), 'VexRiscv', 10, 'unused',
            str(pin._CHECKOUT), str(output), False, False)
    main.build_wrapper(*args, vexriscv_dual_simulation=SELECTION,
                       require_selected_p2b_binding=True)
    generated = (output / 'VexRiscv.sv').read_text()
    assert seen == [(27, 'error-free-sink-v1')] * 2
    assert generated.count('VexRiscv Processor (') == 1
    assert generated.count('vexriscv_wb_word30_endpoint #(') == 2

    with pytest.raises(ValueError):
        main.build_wrapper(*args,
                           vexriscv_dual_simulation=main.VexRiscvDualSimulationSelection(
                               'SYNTHESIS', 'error-free-sink-v1',
                               'core_sink_quiesced_i', 'data_mem_sink_quiesced_i'),
                           require_selected_p2b_binding=True)
    with pytest.raises(ValueError, match='must be a Boolean'):
        main.build_wrapper(*args, vexriscv_dual_simulation=SELECTION,
                           require_selected_p2b_binding='true')
    assert (output / 'VexRiscv.sv').read_text() == generated

    with pytest.raises(ValueError, match='requires an admitted named'):
        main.build_wrapper(*args, require_selected_p2b_binding=True)
    assert (output / 'VexRiscv.sv').read_text() == generated
