"""Finite P4-B generation receipt for the pinned PicoRV32 Single route.

The receipt binds a generated candidate to a selected source, config, checked
plan and explicit validation harness. Unknown CPU properties stay unknown.
"""

from __future__ import annotations

import re
import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Mapping


PICO_SINGLE = 'pico32-single-harness-v1'
VEX_DUAL = 'vex32-dual-independent-sinks-v1'
_PICO_STARTUP_SHA256 = '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d'
_SINGLE_IDS = {
    ('ahb_single', False): 'ahb32-single-sv-v1',
    ('ahb_single', True): 'ahb32-single-vhdl-v1',
    ('axi4lite_single', False): 'axi4lite32-single-sv-v1',
    ('axi4lite_single', True): 'axi4lite32-single-vhdl-v1',
    ('simple_axi4_single', False): 'simple-axi4-32-single-sv-v1',
    ('simple_axi4_single', True): 'simple-axi4-32-single-vhdl-v1',
}
_SINGLE_STARTUP = {
    ('ahb_single', False): 'rst_n_low_2_rising_edges_then_release',
    ('ahb_single', True): 'rst_n_low_1_rising_edge_release_at_12ns',
    ('axi4lite_single', False): 'rst_n_low_3_rising_edges_then_release',
    ('axi4lite_single', True): 'rst_n_low_1_rising_edge_release_at_12ns',
    ('simple_axi4_single', False): 'rst_n_low_2_rising_edges_then_release',
    ('simple_axi4_single', True): 'rst_n_low_1_rising_edge_release_at_12ns',
}
_SHA256 = re.compile(r'[0-9a-f]{64}\Z')


@dataclass(frozen=True, slots=True)
class GenerationMachineProfile:
    schema_version: str
    profile_id: str
    evidence_level: str
    source_sha256: str
    config_sha256: str
    plan_sha256: str
    candidate_sha256: str
    external_roles: tuple[tuple[str, str], ...]
    verified_harness_backing: str
    cpu_physical_backing: str
    endpoint_data_bits: int
    backing_data_bits: int
    width_conversion: str
    endpoint_address_unit: str
    harness_address_unit: str
    harness_address_base_bytes: int | str
    endpoint_address_base: str
    endpoint_alignment: str
    mask_lanes: int
    harness_write_mask: str
    system_endianness: str
    memory_clock_edge: str
    cpu_reset_polarity: str
    memory_reset: str
    clock_enable: str
    startup_sequence: str
    harness_source_sha256: tuple[tuple[str, str], ...]

    def projection(self) -> dict:
        return asdict(self)


def admit_pico_single_profile(
    profile_id: str, *, source_sha256: str, config_sha256: str,
    plan_sha256: str, candidate_sha256: str, harness: Mapping[str, object],
) -> GenerationMachineProfile:
    """Admit only 32-bit identity-width Pico plus the pinned Single harness."""
    if profile_id != PICO_SINGLE:
        raise ValueError('P4-B requested profile or width conversion is unsupported')
    if any(not isinstance(value, str) or _SHA256.fullmatch(value) is None
           for value in (source_sha256, config_sha256, plan_sha256,
                         candidate_sha256)):
        raise ValueError('P4-B source/config/plan/candidate SHA-256 is missing')
    if source_sha256 != '0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622':
        raise ValueError('P4-B Pico source pin differs')
    from core.hdl_process import _VALIDATION_HARNESS_SHA256
    pins = _VALIDATION_HARNESS_SHA256['sv']
    expected = {
        'schema_version': 'validation-harness-machine-profile/v1',
        'language': 'sv',
        'external_roles': (('core', 'unified'),),
        'validation_backing': 'single_shared',
        'cpu_physical_backing': 'unknown',
        'data_width_bits': 32,
        'address_unit': 'byte',
        'address_base_bytes': 0,
        'backing_word_bytes': 4,
        'capacity_bytes_per_instance': 4096,
        'strict_address_checks': False,
        'write_mask': 'byte_select',
        'system_endianness': 'unknown',
        'memory_clock_edge': 'rising',
        'wrapper_reset_wire': 'rst_n',
        'memory_reset': 'unknown',
        'startup_sequence': 'unknown',
        'harness_source_sha256': pins,
    }
    if not isinstance(harness, Mapping) or dict(harness) != expected:
        raise ValueError('P4-B selected Single validation harness receipt differs')
    from core import INTERNAL_DIR
    startup = Path(INTERNAL_DIR) / 'soc_main.cpp'
    if hashlib.sha256(startup.read_bytes()).hexdigest() != _PICO_STARTUP_SHA256:
        raise ValueError('P4-B Pico startup harness source differs')
    return GenerationMachineProfile(
        'p4b-generation-machine-profile/v1', PICO_SINGLE,
        'source-and-harness-receipt', source_sha256, config_sha256,
        plan_sha256, candidate_sha256, (('core', 'unified'),),
        'single_shared', 'unknown', 32, 32, 'identity', 'byte', 'byte', 0,
        'unknown', 'unknown', 4, 'byte_select', 'little', 'rising',
        'active_high', 'none', 'direct_sys_clk_no_enable',
        'rst_n_low_5_rising_edges_then_release',
        pins + (('soc_main.cpp', _PICO_STARTUP_SHA256),),
    )


def admit_vex_dual_profile(
    profile_id: str, *, source_sha256: str, config_sha256: str,
    plan_sha256: str, candidate_sha256: str, plan: object,
    staged_verdict: Mapping[str, object],
) -> GenerationMachineProfile:
    """Bind the exact Vex plan and two separately backed harness roles."""
    if profile_id != VEX_DUAL:
        raise ValueError('P4-B requested Vex profile or width conversion is unsupported')
    if any(not isinstance(value, str) or _SHA256.fullmatch(value) is None
           for value in (source_sha256, config_sha256, plan_sha256,
                         candidate_sha256)):
        raise ValueError('P4-B Vex source/config/plan/candidate SHA-256 is missing')
    from core import vexriscv_dual_admission as pin
    from core.vexriscv_dual_direct_plan import VexRiscvDualDirectPlan
    from core import vexriscv_dual_staged_validation as staged
    actual_plan_sha256 = hashlib.sha256(json.dumps(
        asdict(plan), sort_keys=True, separators=(',', ':')).encode()).hexdigest() \
        if isinstance(plan, VexRiscvDualDirectPlan) else None
    if (source_sha256 != pin._SOURCE_SHA256 or
            config_sha256 != pin._CONFIG_SHA256 or
            candidate_sha256 != staged._CANDIDATE_SHA256 or
            plan_sha256 != actual_plan_sha256 or
            not isinstance(plan, VexRiscvDualDirectPlan) or
            plan.schema_version != 'vexriscv-dual-direct-plan/v1' or
            plan.source_sha256 != source_sha256 or
            plan.physical_storage != 'unknown' or
            plan.protocol_profile != 'vexriscv-dual-word30-v1' or
            not isinstance(staged_verdict, Mapping) or
            staged_verdict.get('status') != 'pass' or
            staged_verdict.get('split_image') !=
            'VEX_PUBLIC_SPLIT_IMAGE_PASS addr=80000000 '
            'instruction=800000b7 data=12345678'):
        raise ValueError('P4-B Vex selected source, plan or staged verdict differs')
    for role in ('instruction', 'data'):
        address = next((row for row in plan.bindings
                        if row.role == role and row.port.endswith('_ADR')), None)
        if (address is None or address.width != 30 or
                address.operation != 'word30_shift_left_2_byte32' or
                address.target_width != 32):
            raise ValueError(f'P4-B Vex {role} address conversion differs')
        rows = [row for row in plan.bindings if row.role == role]
        if not any(row.port.endswith('_SEL') and row.width == 4 for row in rows):
            raise ValueError(f'P4-B Vex {role} mask width differs')
        if not any(row.port.endswith('_DAT_MISO') and row.width == 32 for row in rows):
            raise ValueError(f'P4-B Vex {role} data width differs')
    pins = (
        ('vexriscv_wb_word30_endpoint.sv', staged._ENDPOINT_SHA256),
        ('vexriscv_dual_store_load_tb.sv', staged._BENCH_SHA256),
    )
    return GenerationMachineProfile(
        'p4b-generation-machine-profile/v1', VEX_DUAL,
        'source-and-split-harness-receipt', source_sha256,
        config_sha256, plan_sha256, candidate_sha256,
        (('core', 'instruction'), ('data_mem', 'data')),
        'dual_separate', 'unknown', 32, 32, 'identity', 'byte',
        'byte', 'role_specific', 'no_base_offset', 'word_shift_4_byte_aligned', 4,
        'selected_byte_lane_1', 'little', 'falling', 'active_high',
        'initial_reset_images_retained',
        'direct_clk_no_enable', 'reset_high_8_rising_edges_then_release', pins,
    )


def selected_single_profile_id(family: str, is_vhdl: bool) -> str:
    if type(is_vhdl) is not bool or (family, is_vhdl) not in _SINGLE_IDS:
        raise ValueError('P4-B selected Single family or language is unsupported')
    return _SINGLE_IDS[family, is_vhdl]


def reject_authored_single_machine_assumptions(
    config_data: Mapping[str, object], family: str,
) -> None:
    """Admit only the exact authored keys of the six selected Single jobs."""
    selected_keys = {
        'ahb_single': {'bus_type', 'memory_interface', 'ahb_single_opt_in',
                       'ahb_capability_profile'},
        'axi4lite_single': {'bus_type', 'memory_interface', 'decoupled_write_opt_in',
                            'axi4lite_capability_profile'},
        'simple_axi4_single': {'bus_type', 'memory_interface',
                               'accepted_handshake_opt_in', 'axi4_capability_profile'},
    }
    if family not in selected_keys:
        raise ValueError('P4-B selected Single machine family differs')
    for scope, values, expected in (
        ('config', config_data, {'files', 'top_module', 'interface', 'connections'}),
        ('interface', config_data.get('interface'), selected_keys[family]),
    ):
        if not isinstance(values, Mapping):
            raise ValueError(f'P4-B selected machine config shape differs: {scope}')
        extras = sorted(set(values) - expected)
        if extras:
            raise ValueError('P4-B unsupported authored machine assumption: '
                             f'{scope}.{extras[0]}')
        if set(values) != expected:
            raise ValueError(f'P4-B selected machine config shape differs: {scope}')


def admit_single_adapter_profile(
    profile_id: str, *, family: str, is_vhdl: bool,
    source_sha256: str, config_sha256: str, candidate_sha256: str,
    staged_verdict: Mapping[str, object],
) -> GenerationMachineProfile:
    """Bind one named 32-bit Single candidate to its selected runtime verdict."""
    if profile_id != selected_single_profile_id(family, is_vhdl):
        raise ValueError('P4-B requested Single profile or width conversion is unsupported')
    if any(not isinstance(value, str) or _SHA256.fullmatch(value) is None
           for value in (source_sha256, config_sha256, candidate_sha256)):
        raise ValueError('P4-B Single source/config/candidate SHA-256 is missing')
    if family == 'ahb_single':
        from core import ahb_single_staged_validation as staged
        pins = staged._PINS[is_vhdl]
        source, candidate = pins['source'], pins['candidate']
        sink_pins = (('bench', pins['bench']), ('adapter', pins['adapter']))
    elif family == 'axi4lite_single':
        from core import axi4lite_single_staged_validation as staged
        if is_vhdl:
            source, candidate = staged._VHDL_CORE_SHA256, staged._VHDL_CANDIDATE_SHA256
            sink_pins = (('bench', staged._VHDL_BENCH_SHA256),
                         ('adapter', staged._VHDL_ADAPTER_SHA256))
        else:
            source, candidate = staged._CORE_SHA256, staged._CANDIDATE_SHA256
            sink_pins = (('bench', staged._BENCH_SHA256),
                         ('adapter', staged._ADAPTER_SHA256))
    else:
        from core import simple_axi4_single_staged_validation as staged
        pins = staged._FIXTURES[is_vhdl]
        source, candidate = pins['source'], pins['candidate']
        sink_pins = (('bench', pins['bench_sha']), ('adapter', pins['adapter_sha']))
    if (source_sha256 != source or candidate_sha256 != candidate or
            not isinstance(staged_verdict, Mapping) or
            staged_verdict.get('status') != 'pass'):
        raise ValueError('P4-B Single selected source, candidate or staged verdict differs')
    receipt = GenerationMachineProfile(
        'p4b-generation-machine-profile/v1', profile_id,
        'source-and-adapter-sink-receipt', source_sha256,
        config_sha256, 'unknown', candidate_sha256,
        (('core', 'unified'),), 'unknown', 'unknown', 32, 32,
        'identity', 'unknown', 'unknown', 'unknown', 'unknown',
        'unknown', 4, 'unknown', 'unknown', 'unknown', 'unknown',
        'unknown', 'unknown', 'unknown', sink_pins,
    )
    if family == 'axi4lite_single':
        expected_backing = staged.selected_memory_backing_receipt(is_vhdl)
        if staged_verdict.get('machine_backing') != expected_backing:
            raise ValueError('P4-B AXI4-Lite selected memory backing verdict differs')
        return replace(
            receipt, evidence_level='source-and-memory-backing-receipt',
            verified_harness_backing='single_shared',
            endpoint_address_unit='byte', harness_address_unit='byte',
            harness_address_base_bytes=0x1000,
            endpoint_alignment='selected_4_byte_aligned',
            harness_write_mask='byte_select', memory_clock_edge='falling',
            system_endianness='little',
            cpu_reset_polarity='active_low', memory_reset='none',
            clock_enable='direct_sys_clk_no_enable',
            startup_sequence=_SINGLE_STARTUP[family, is_vhdl],
        )
    if family == 'ahb_single':
        if staged_verdict.get('result') != pins['marker']:
            raise ValueError('P4-B AHB selected memory backing marker differs')
        return replace(
            receipt, evidence_level='source-and-memory-backing-receipt',
            verified_harness_backing='single_shared',
            endpoint_address_unit='byte', harness_address_unit='byte',
            harness_address_base_bytes=0x1040,
            endpoint_alignment='selected_byte_access_at_offset_1',
            harness_write_mask='selected_byte_lane_1',
            system_endianness='little',
            memory_clock_edge='rising', cpu_reset_polarity='active_low',
            memory_reset='none', clock_enable='direct_sys_clk_no_enable',
            startup_sequence=_SINGLE_STARTUP[family, is_vhdl],
        )
    if family == 'simple_axi4_single':
        if staged_verdict.get('result') != pins['backing_result']:
            raise ValueError('P4-B simple AXI4 selected memory backing marker differs')
        return replace(
            receipt, evidence_level='source-and-memory-backing-receipt',
            verified_harness_backing='single_shared',
            endpoint_address_unit='byte', harness_address_unit='byte',
            harness_address_base_bytes=0x1040,
            endpoint_alignment='selected_4_byte_aligned',
            harness_write_mask='byte_select', memory_clock_edge='falling',
            system_endianness='little',
            cpu_reset_polarity='active_low', memory_reset='none',
            clock_enable='direct_sys_clk_no_enable',
            startup_sequence=_SINGLE_STARTUP[family, is_vhdl],
        )
    return receipt
