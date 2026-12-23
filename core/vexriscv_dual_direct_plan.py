"""Immutable, source-pinned VexRiscv Dual direct-binding plan; no HDL rendering."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core import vexriscv_dual_admission as pin
from core.vexriscv_dual_protocol import (
    VexRiscvProtocolClassification, WishboneEndpoint,
    classify_pinned_vexriscv_dual,
)


_SAVED = Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json'
_INTERRUPTS = 'interrupts-low-v1'
_ERROR = 'error-free-sink-v1'
_BURSTS = 'linear-cti-bte-per-beat-v1'
_READ_ONLY_IBUS = 'read-only-ibus-write-data-v1'
_ENDPOINTS = (
    WishboneEndpoint('iBusWishbone', 'instruction-cache memory command',
                     30, '32-bit word', 32, 4, 3, 2, True, False),
    WishboneEndpoint('dBusWishbone', 'data-memory command',
                     30, '32-bit word', 32, 4, 3, 2, True, True),
)


@dataclass(frozen=True)
class PortBinding:
    port: str
    direction: str
    width: int
    role: str
    operation: str
    target: str | None
    target_width: int | None
    policy: str | None = None


@dataclass(frozen=True)
class WrapperDefault:
    target: str
    width: int
    operation: str
    value: int
    policy: str


@dataclass(frozen=True)
class VexRiscvDualDirectPlan:
    schema_version: str
    protocol_profile: str
    source_sha256: str
    saved_observation_sha256: str
    legacy_two_memory: bool
    physical_storage: str
    policies: tuple[str, str, str]
    bindings: tuple[PortBinding, ...]
    wrapper_defaults: tuple[WrapperDefault, ...]
    status: str = 'plan_only'


def _bindings() -> tuple[PortBinding, ...]:
    """Give every original top port one exact typed disposition in tool order."""
    rows: dict[str, PortBinding] = {}
    for name in ('timerInterrupt', 'externalInterrupt', 'softwareInterrupt'):
        rows[name] = PortBinding(name, 'input', 1, 'other', 'constant_zero',
                                 None, None, _INTERRUPTS)
    rows['clk'] = PortBinding('clk', 'input', 1, 'clock', 'identity', 'clk_core', 1)
    rows['reset'] = PortBinding('reset', 'input', 1, 'reset', 'identity_active_high',
                                'rst_core', 1)
    for prefix, target_prefix, role in (
            ('iBusWishbone', 'core', 'instruction'),
            ('dBusWishbone', 'data_mem', 'data')):
        for suffix, direction, width, operation, target, target_width, policy in (
                ('CYC', 'output', 1, 'identity', f'{target_prefix}_cyc', 1, None),
                ('STB', 'output', 1, 'identity', f'{target_prefix}_stb', 1, None),
                ('ACK', 'input', 1, 'identity', f'{target_prefix}_ack', 1, None),
                ('WE', 'output', 1, 'identity', f'{target_prefix}_we', 1, None),
                ('ADR', 'output', 30, 'word30_shift_left_2_byte32',
                 f'{target_prefix}_addr', 32, None),
                ('DAT_MISO', 'input', 32, 'identity', f'{target_prefix}_data_in', 32, None),
                ('DAT_MOSI', 'output', 32, 'identity', f'{target_prefix}_data_out', 32, None),
                ('SEL', 'output', 4, 'identity', f'{target_prefix}_sel', 4, None),
                ('ERR', 'input', 1, 'constant_zero', None, None, _ERROR),
                ('CTI', 'output', 3, 'preserve_linear_sideband',
                 f'{target_prefix}_cti', 3, _BURSTS),
                ('BTE', 'output', 2, 'preserve_linear_sideband',
                 f'{target_prefix}_bte', 2, _BURSTS),
        ):
            name = f'{prefix}_{suffix}'
            if name == 'iBusWishbone_DAT_MOSI':
                # The pinned read-only instruction bus drives this port as X.
                operation, target, target_width, policy = (
                    'unused_read_only_x', None, None, _READ_ONLY_IBUS)
            rows[name] = PortBinding(name, direction, width, role, operation,
                                     target, target_width, policy)
    expected = {name for name, *_ in pin._PORTS}
    if set(rows) != expected or len(rows) != 27:
        raise ValueError('Pinned VexRiscv 27-port plan inventory differs.')
    result = tuple(rows[name] for name, *_ in pin._PORTS)
    if any((item.direction, item.width) != (direction, width)
           for item, (_, direction, width, *_) in zip(result, pin._PORTS)):
        raise ValueError('Pinned VexRiscv plan direction or width differs.')
    if len({row.port for row in result}) != 27 or len({row.target for row in result
                                                      if row.target is not None}) != 21:
        raise ValueError('Pinned VexRiscv plan endpoints are duplicated or missing.')
    return result


def portable_vexriscv_dual_plan(source_sha256: str = pin._SOURCE_SHA256) -> VexRiscvDualDirectPlan:
    """The exact source-backed plan, independent of a historical checkout path.

    Callers must first verify the selected top and generated-source publication.
    This keeps the archived admission receipt immutable while reusing its exact
    port dispositions and endpoint contract for the same source bytes.
    """
    from core.workflow.vex_publication import VARIANTS
    if source_sha256 not in {row[0] for row in VARIANTS.values()}:
        raise ValueError('VexRiscv source is outside the reviewed variants')
    return VexRiscvDualDirectPlan(
        'vexriscv-dual-direct-plan/v1', 'vexriscv-dual-word30-v1',
        source_sha256, pin._SAVED_SHA256, True, 'unknown',
        (_INTERRUPTS, _ERROR, _BURSTS), _bindings(),
        (WrapperDefault('core_data_out', 32, 'constant_zero', 0,
                        _READ_ONLY_IBUS),),
    )


def build_pinned_vexriscv_dual_direct_plan(
    admission: pin.VexRiscvDualAdmission,
    protocol: VexRiscvProtocolClassification,
    *,
    interrupt_policy: str | None,
    error_policy: str | None,
    burst_policy: str | None,
    config_path: Path = pin._CONFIG,
    checkout: Path = pin._CHECKOUT,
    saved_path: Path = _SAVED,
    tool_path: Path = pin._TOOL,
) -> VexRiscvDualDirectPlan:
    """Replay two independent admissions before returning a plan-only receipt."""
    if (interrupt_policy, error_policy, burst_policy) != (
            _INTERRUPTS, _ERROR, _BURSTS):
        raise ValueError('Explicit interrupt, error-free sink and linear-burst policies are required.')
    current_top = pin.admit_pinned_vexriscv_dual(
        config_path, checkout, saved_path, pin.pinned_vexriscv_roles(), tool_path)
    if (current_top.status != 'admitted' or
            not isinstance(admission, pin.VexRiscvDualAdmission) or
            admission != current_top):
        raise ValueError(f'Pinned VexRiscv source or role admission differs: {current_top.reason}')
    topology = current_top.topology
    if (topology is None or topology.status != 'observed_split_roles' or
            topology.legacy_two_memory is not True or
            topology.legacy_role_disagreement is not False or
            topology.physical_storage != 'unknown' or
            dict(topology.port_names_by_role) !=
            {role: tuple(sorted(name for name, value in pin.pinned_vexriscv_roles().items()
                                if value == role))
             for role in ('clock', 'data', 'instruction', 'other', 'reset', 'unified')}):
        raise ValueError('Pinned VexRiscv split role topology differs.')
    current_protocol = classify_pinned_vexriscv_dual(
        config_path, checkout, saved_path, tool_path)
    if (current_protocol.status != 'classified' or
            not isinstance(protocol, VexRiscvProtocolClassification) or
            protocol != current_protocol or
            protocol.protocol != 'wishbone-with-cti-bte-err' or
            protocol.profile != 'vexriscv-dual-word30-v1' or
            protocol.endpoints != _ENDPOINTS or
            protocol.physical_storage != 'unknown'):
        raise ValueError(f'Pinned VexRiscv protocol classification differs: {current_protocol.reason}')
    bindings = _bindings()
    defaults = (WrapperDefault('core_data_out', 32, 'constant_zero', 0,
                               _READ_ONLY_IBUS),)
    if {row.target for row in bindings if row.target is not None} & {
            row.target for row in defaults}:
        raise ValueError('Pinned VexRiscv wrapper default overlaps a top binding.')
    return VexRiscvDualDirectPlan(
        'vexriscv-dual-direct-plan/v1', protocol.profile,
        pin._SOURCE_SHA256, pin._SAVED_SHA256, True, 'unknown',
        (_INTERRUPTS, _ERROR, _BURSTS), bindings, defaults,
    )
