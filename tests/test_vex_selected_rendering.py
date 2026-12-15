"""Selected VexRiscv rendering and strict public binding."""

from __future__ import annotations

# test_p2b_vexriscv_dual_selected_renderer.py

from dataclasses import replace

from pathlib import Path

import pytest

from core import vexriscv_dual_admission as pin

from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual

from core.vexriscv_dual_direct_plan import build_pinned_vexriscv_dual_direct_plan

from core.vexriscv_dual_selected_renderer import (
    render_selected_vexriscv_dual_simulation,
    verify_selected_vexriscv_dual_text,
)

SAVED = Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json'

POLICY = 'error-free-sink-v1'

def test_fixed_simulation_candidate_and_complete_receipt():
    admission = pin.admit_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT, SAVED, pin.pinned_vexriscv_roles())
    protocol = classify_pinned_vexriscv_dual(pin._CONFIG, pin._CHECKOUT, SAVED)
    plan = build_pinned_vexriscv_dual_direct_plan(
        admission, protocol, interrupt_policy='interrupts-low-v1',
        error_policy=POLICY, burst_policy='linear-cti-bte-per-beat-v1')
    text = render_selected_vexriscv_dual_simulation(plan, sink_policy=POLICY)
    assert text.startswith('// Fixed pinned VexRiscv simulation-only candidate.')
    assert text.count('module processorci_top (') == 1
    assert text.count('.iBusWishbone_DAT_MOSI()') == 1
    assert text.count(".cpu_dat_o_i(32'b0)") == 1
    assert text.count(".wb_err_i(1'b0)") == 2
    assert '.dBusWishbone_DAT_MOSI(d_cpu_wdata)' in text
    assert '.cpu_dat_o_i(d_cpu_wdata)' in text
    assert 'assign rst_core = ~rst_n;' in text
    assert 'PIPELINED_WISHBONE' not in text
    for row in plan.bindings:
        assert text.count(f'.{row.port}(') == (3 if row.port in ('clk', 'reset') else 1)
    verify_selected_vexriscv_dual_text(text, plan, sink_policy=POLICY)

    with pytest.raises(ValueError, match='Explicit error-free sink'):
        render_selected_vexriscv_dual_simulation(plan, sink_policy='unknown')
    with pytest.raises(ValueError, match='plan differs'):
        render_selected_vexriscv_dual_simulation(
            replace(plan, policies=plan.policies[:-1] + ('unknown',)),
            sink_policy=POLICY)
    for changed in (
            text.replace('.iBusWishbone_ACK(i_cpu_ack)',
                         '.iBusWishbone_ACK(d_cpu_ack)', 1),
            text.replace('.cpu_adr_i(d_cpu_adr)', '.cpu_adr_i(i_cpu_adr)', 1),
            text.replace('.wb_err_i(1\'b0)', '.wb_err_i(core_ack)', 1),
            text.replace('.cpu_dat_o_i(32\'b0)', '.cpu_dat_o_i(i_cpu_wdata)', 1),
            text.replace('.dBusWishbone_CTI(d_cpu_cti)', '', 1),
            text.replace("#(.READ_ONLY(1'b0)) data_endpoint",
                         "#(.READ_ONLY(1'b1)) data_endpoint", 1),
            text.replace('  );\nendmodule',
                         '    .wb_ack_i(data_mem_ack)\n  );\nendmodule', 1)):
        with pytest.raises(ValueError):
            verify_selected_vexriscv_dual_text(changed, plan, sink_policy=POLICY)

# test_p2b_vexriscv_strict_public_selection.py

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
