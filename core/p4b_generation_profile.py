"""Finite P4-B generation receipt for the pinned PicoRV32 Single route.

The receipt binds a generated candidate to a selected source, config, checked
plan and explicit validation harness. Unknown CPU properties stay unknown.
"""

from __future__ import annotations

import re
import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Mapping


PICO_SINGLE = 'pico32-single-harness-v1'
VEX_DUAL = 'vex32-dual-independent-sinks-v1'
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
    return GenerationMachineProfile(
        'p4b-generation-machine-profile/v1', PICO_SINGLE,
        'source-and-harness-receipt', source_sha256, config_sha256,
        plan_sha256, candidate_sha256, (('core', 'unified'),),
        'single_shared', 'unknown', 32, 32, 'identity', 'byte', 'byte', 0,
        'unknown', 'unknown', 4, 'byte_select', 'unknown', 'rising',
        'unknown', 'unknown', 'unknown', 'unknown', pins,
    )


def admit_vex_dual_profile(
    profile_id: str, *, source_sha256: str, config_sha256: str,
    plan_sha256: str, candidate_sha256: str, plan: object,
    staged_verdict: Mapping[str, object],
) -> GenerationMachineProfile:
    """Bind the exact Vex plan and independent-sink verdict, without RAM claims."""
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
            staged_verdict.get('status') != 'pass'):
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
        'source-and-independent-sink-receipt', source_sha256,
        config_sha256, plan_sha256, candidate_sha256,
        (('core', 'instruction'), ('data_mem', 'data')),
        'unknown', 'unknown', 32, 32, 'identity', 'word30_shift_left_2_byte32',
        'byte', 'unknown', 'unknown', 'unknown', 4, 'unknown', 'unknown',
        'unknown', 'active_high', 'unknown', 'unknown', 'unknown', pins,
    )
