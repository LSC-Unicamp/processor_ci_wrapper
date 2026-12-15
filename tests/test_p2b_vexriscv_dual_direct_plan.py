"""Pure complete-plan and stale-evidence checks for one pinned VexRiscv top."""

from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path

import pytest

from core import vexriscv_dual_admission as pin
from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual
from core.vexriscv_dual_direct_plan import build_pinned_vexriscv_dual_direct_plan


SAVED = Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json'
POLICIES = dict(interrupt_policy='interrupts-low-v1',
                error_policy='error-free-sink-v1',
                burst_policy='linear-cti-bte-per-beat-v1')


def test_complete_immutable_plan_and_fail_closed_boundaries(tmp_path):
    top = pin.admit_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT, SAVED, pin.pinned_vexriscv_roles())
    protocol = classify_pinned_vexriscv_dual(pin._CONFIG, pin._CHECKOUT, SAVED)
    plan = build_pinned_vexriscv_dual_direct_plan(top, protocol, **POLICIES)
    assert plan.status == 'plan_only'
    assert plan.schema_version == 'vexriscv-dual-direct-plan/v1'
    assert plan.protocol_profile == 'vexriscv-dual-word30-v1'
    assert plan.legacy_two_memory is True and plan.physical_storage == 'unknown'
    assert len(plan.bindings) == 27
    assert tuple(row.port for row in plan.bindings) == tuple(row[0] for row in pin._PORTS)
    by_port = {row.port: row for row in plan.bindings}
    assert len({row.target for row in plan.bindings if row.target is not None}) == 21
    assert len(plan.wrapper_defaults) == 1
    assert (plan.wrapper_defaults[0].target,
            plan.wrapper_defaults[0].width,
            plan.wrapper_defaults[0].operation,
            plan.wrapper_defaults[0].value,
            plan.wrapper_defaults[0].policy) == (
        'core_data_out', 32, 'constant_zero', 0, 'read-only-ibus-write-data-v1')
    assert (by_port['iBusWishbone_ADR'].width,
            by_port['iBusWishbone_ADR'].target,
            by_port['iBusWishbone_ADR'].target_width,
            by_port['iBusWishbone_ADR'].operation) == (
        30, 'core_addr', 32, 'word30_shift_left_2_byte32')
    assert (by_port['dBusWishbone_ADR'].target,
            by_port['dBusWishbone_ADR'].operation) == (
        'data_mem_addr', 'word30_shift_left_2_byte32')
    for prefix, target in (('iBusWishbone', 'core'), ('dBusWishbone', 'data_mem')):
        assert by_port[f'{prefix}_DAT_MISO'].direction == 'input'
        assert by_port[f'{prefix}_DAT_MISO'].target == f'{target}_data_in'
        assert by_port[f'{prefix}_SEL'].width == 4
        assert by_port[f'{prefix}_ACK'].target == f'{target}_ack'
        assert by_port[f'{prefix}_ERR'].operation == 'constant_zero'
        assert by_port[f'{prefix}_ERR'].policy == 'error-free-sink-v1'
        assert by_port[f'{prefix}_CTI'].width == 3
        assert by_port[f'{prefix}_BTE'].width == 2
        assert by_port[f'{prefix}_CTI'].policy == by_port[f'{prefix}_BTE'].policy
    assert (by_port['iBusWishbone_DAT_MOSI'].direction,
            by_port['iBusWishbone_DAT_MOSI'].width,
            by_port['iBusWishbone_DAT_MOSI'].operation,
            by_port['iBusWishbone_DAT_MOSI'].target,
            by_port['iBusWishbone_DAT_MOSI'].policy) == (
        'output', 32, 'unused_read_only_x', None, 'read-only-ibus-write-data-v1')
    assert (by_port['dBusWishbone_DAT_MOSI'].direction,
            by_port['dBusWishbone_DAT_MOSI'].width,
            by_port['dBusWishbone_DAT_MOSI'].operation,
            by_port['dBusWishbone_DAT_MOSI'].target) == (
        'output', 32, 'identity', 'data_mem_data_out')
    assert by_port['reset'].operation == 'identity_active_high'
    assert all(by_port[name].policy == 'interrupts-low-v1'
               for name in ('timerInterrupt', 'externalInterrupt', 'softwareInterrupt'))
    with pytest.raises(TypeError):
        plan.bindings[0] = by_port['clk']
    with pytest.raises(FrozenInstanceError):
        plan.wrapper_defaults[0].target = 'data_mem_data_out'

    with pytest.raises(ValueError, match='Explicit interrupt'):
        build_pinned_vexriscv_dual_direct_plan(top, protocol,
                                                **{**POLICIES, 'error_policy': None})
    changed_roles = replace(top, topology=replace(
        top.topology, port_names_by_role=(('instruction', ('dBusWishbone_CYC',)),)))
    with pytest.raises(ValueError, match='source or role admission'):
        build_pinned_vexriscv_dual_direct_plan(changed_roles, protocol, **POLICIES)
    changed_protocol = replace(protocol, protocol='wishbone-classic')
    with pytest.raises(ValueError, match='protocol classification'):
        build_pinned_vexriscv_dual_direct_plan(top, changed_protocol, **POLICIES)
    changed_endpoints = replace(protocol, endpoints=protocol.endpoints[:-1])
    with pytest.raises(ValueError, match='protocol classification'):
        build_pinned_vexriscv_dual_direct_plan(top, changed_endpoints, **POLICIES)
    stale = json.loads(SAVED.read_text())
    stale['selected_sources'][0]['sha256'] = '0' * 64
    stale_file = tmp_path / 'stale.json'
    stale_file.write_text(json.dumps(stale))
    with pytest.raises(ValueError, match='source or role admission'):
        build_pinned_vexriscv_dual_direct_plan(
            top, protocol, saved_path=stale_file, **POLICIES)
