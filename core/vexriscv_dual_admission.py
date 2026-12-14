"""Admit one saved, source-pinned VexRiscv Dual original-top observation."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
from typing import Mapping

from core.interface_topology import TopologyEvidence


_CONFIG = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/VexRiscv.json')
_CHECKOUT = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv')
_SOURCE = _CHECKOUT / 'VexRiscv.v'
_TOOL = Path('/usr/bin/verilator')
_ROOT = '/tmp/p2a-vex-json-observation-0ef8c3d'
_SAVED_SHA256 = '7b4ce264ffa7273e4cf5e9b69d9499a289cdb3dc6d6eb8f09e262c7e99599884'
_CONFIG_SHA256 = '0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6'
_SOURCE_SHA256 = '465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f'
_TOOL_SHA256 = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
_CHECKOUT_HEAD = '2130484fe93c04edc0f17a4991108fdef9db89b3'
_RAW_JSON_SHA256 = '0503aeeeb9bc19621b1c1f005697e13f51856d0192738c49e21acebec119f7ae'
_RAW_META_SHA256 = 'a51b9e19abb759f0a6e53e05f54862c13bf40c98b2f2bc93f44e3e1eac5a25ed'

# Complete original Verilator MODULE port record. The final two fields are
# source location and Verilator datatype ID, not caller-authored metadata.
_PORTS = (
    ('timerInterrupt', 'input', 1, None, 'e,7:24,7:38', '(H)'),
    ('externalInterrupt', 'input', 1, None, 'e,8:24,8:41', '(H)'),
    ('softwareInterrupt', 'input', 1, None, 'e,9:24,9:41', '(H)'),
    ('iBusWishbone_CYC', 'output', 1, None, 'e,10:24,10:40', '(H)'),
    ('iBusWishbone_STB', 'output', 1, None, 'e,11:24,11:40', '(H)'),
    ('iBusWishbone_ACK', 'input', 1, None, 'e,12:24,12:40', '(H)'),
    ('iBusWishbone_WE', 'output', 1, None, 'e,13:24,13:39', '(H)'),
    ('iBusWishbone_ADR', 'output', 30, '29:0', 'e,14:24,14:40', '(R)'),
    ('iBusWishbone_DAT_MISO', 'input', 32, '31:0', 'e,15:24,15:45', '(T)'),
    ('iBusWishbone_DAT_MOSI', 'output', 32, '31:0', 'e,16:24,16:45', '(T)'),
    ('iBusWishbone_SEL', 'output', 4, '3:0', 'e,17:24,17:40', '(W)'),
    ('iBusWishbone_ERR', 'input', 1, None, 'e,18:24,18:40', '(H)'),
    ('iBusWishbone_CTI', 'output', 3, '2:0', 'e,19:24,19:40', '(BB)'),
    ('iBusWishbone_BTE', 'output', 2, '1:0', 'e,20:24,20:40', '(DB)'),
    ('dBusWishbone_CYC', 'output', 1, None, 'e,21:24,21:40', '(H)'),
    ('dBusWishbone_STB', 'output', 1, None, 'e,22:24,22:40', '(H)'),
    ('dBusWishbone_ACK', 'input', 1, None, 'e,23:24,23:40', '(H)'),
    ('dBusWishbone_WE', 'output', 1, None, 'e,24:24,24:39', '(H)'),
    ('dBusWishbone_ADR', 'output', 30, '29:0', 'e,25:24,25:40', '(R)'),
    ('dBusWishbone_DAT_MISO', 'input', 32, '31:0', 'e,26:24,26:45', '(T)'),
    ('dBusWishbone_DAT_MOSI', 'output', 32, '31:0', 'e,27:24,27:45', '(T)'),
    ('dBusWishbone_SEL', 'output', 4, '3:0', 'e,28:24,28:40', '(W)'),
    ('dBusWishbone_ERR', 'input', 1, None, 'e,29:24,29:40', '(H)'),
    ('dBusWishbone_CTI', 'output', 3, '2:0', 'e,30:24,30:40', '(BB)'),
    ('dBusWishbone_BTE', 'output', 2, '1:0', 'e,31:24,31:40', '(DB)'),
    ('clk', 'input', 1, None, 'e,32:24,32:27', '(H)'),
    ('reset', 'input', 1, None, 'e,33:24,33:29', '(H)'),
)

_SOURCE_LINES = {
    6: 'module VexRiscv (',
    1531: '    .io_cpu_fetch_isValid                  (IBusCachedPlugin_cache_io_cpu_fetch_isValid               ), //i',
    1558: '    .io_mem_cmd_valid                      (IBusCachedPlugin_cache_io_mem_cmd_valid                   ), //o',
    1576: '    .io_cpu_memory_isValid                  (dataCache_1_io_cpu_memory_isValid                ), //i',
    3070: '  assign iBus_cmd_valid = IBusCachedPlugin_cache_io_mem_cmd_valid;',
    3072: '    iBus_cmd_payload_address = IBusCachedPlugin_cache_io_mem_cmd_payload_address;',
    3155: '  assign dBus_cmd_valid = io_mem_cmd_m2sPipe_valid;',
    3159: '  assign dBus_cmd_payload_address = io_mem_cmd_m2sPipe_payload_address;',
    3160: '  assign dBus_cmd_payload_data = io_mem_cmd_m2sPipe_payload_data;',
    3188: '  assign dataCache_1_io_cpu_memory_isValid = (memory_arbitration_isValid && memory_MEMORY_ENABLE);',
    3190: '  assign DBusCachedPlugin_mmuBus_cmd_0_isValid = dataCache_1_io_cpu_memory_isValid;',
    4375: "  assign iBusWishbone_WE = 1'b0;",
    4398: '  assign _zz_dBusWishbone_CYC = dBus_cmd_valid;',
    4409: '  assign dBusWishbone_CYC = _zz_dBusWishbone_CYC;',
}


def pinned_vexriscv_roles() -> dict[str, str]:
    """Explicit role proposal for this source-traced, original-top receipt."""
    return {
        name: ('instruction' if name.startswith('iBusWishbone_') else
               'data' if name.startswith('dBusWishbone_') else
               'clock' if name == 'clk' else
               'reset' if name == 'reset' else 'other')
        for name, *_ in _PORTS
    }


@dataclass(frozen=True)
class VexRiscvDualAdmission:
    status: str
    reason: str
    topology: TopologyEvidence | None = None


def _read_regular(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f'not a regular file: {path}')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            return stream.read()
    finally:
        os.close(fd)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def admit_pinned_vexriscv_dual(
    config_path: Path, checkout: Path, saved_path: Path,
    proposed_roles: Mapping[str, str], tool_path: Path = _TOOL,
) -> VexRiscvDualAdmission:
    """Replay one exact saved top and current source pins; never run Verilator."""
    def reject(reason: str) -> VexRiscvDualAdmission:
        return VexRiscvDualAdmission('unsupported', reason)

    if (config_path != _CONFIG or checkout != _CHECKOUT or tool_path != _TOOL):
        return reject('Selected config, checkout or tool path differs.')
    if not isinstance(proposed_roles, Mapping) or dict(proposed_roles) != pinned_vexriscv_roles():
        return reject('Selected VexRiscv port roles differ from pinned source origins.')
    try:
        config_raw = _read_regular(config_path)
        source_raw = _read_regular(checkout / 'VexRiscv.v')
        tool_raw = _read_regular(tool_path)
        saved_raw = _read_regular(saved_path)
        head = subprocess.check_output(
            ('git', '-C', str(checkout), 'rev-parse', 'HEAD'),
            text=True, stderr=subprocess.DEVNULL, timeout=5,
        ).strip()
        if (_sha(config_raw) != _CONFIG_SHA256 or
                _sha(source_raw) != _SOURCE_SHA256 or
                _sha(tool_raw) != _TOOL_SHA256 or
                _sha(saved_raw) != _SAVED_SHA256 or head != _CHECKOUT_HEAD):
            return reject('Saved or current config, source, tool or checkout pin differs.')
        config = json.loads(config_raw)
        saved = json.loads(saved_raw)
        lines = source_raw.decode('utf-8').splitlines()
        if any(lines[number - 1] != expected for number, expected in _SOURCE_LINES.items()):
            return reject('Instruction/data source-origin statement differs.')
        if (config.get('top_module') != 'VexRiscv' or
                config.get('files') != ['VexRiscv.v'] or
                config.get('two_memory') is not True or
                config.get('interface') != {'bus_type': 'Wishbone', 'memory_interface': 'Dual'}):
            return reject('Pinned config topology selection differs.')
        argv = ['/usr/bin/verilator', '--json-only', '--json-only-output',
                f'{_ROOT}/VexRiscv.json', '--json-only-meta-output',
                f'{_ROOT}/VexRiscv.meta.json', '--top-module', 'VexRiscv',
                '-Wno-fatal', str(_SOURCE)]
        if (saved['config_path'] != str(_CONFIG) or
                saved['config_sha256'] != _CONFIG_SHA256 or
                saved['checkout_path'] != str(_CHECKOUT) or
                saved['checkout_head'] != _CHECKOUT_HEAD or
                saved['selected_sources'] != [
                    {'path': str(_SOURCE), 'sha256': _SOURCE_SHA256, 'size': len(source_raw)}] or
                saved['verilator_path'] != str(_TOOL) or
                saved['verilator_sha256'] != _TOOL_SHA256 or
                saved['argv'] != argv or saved['exit_code'] != 0 or
                saved['top'] != 'VexRiscv' or
                saved['top_location'] != 'e,6:8,6:16' or
                saved['top_port_count'] != 27 or
                saved['top_override_parameters'] != {} or
                saved['raw_artifacts']['VexRiscv.json']['sha256'] != _RAW_JSON_SHA256 or
                saved['raw_artifacts']['VexRiscv.meta.json']['sha256'] != _RAW_META_SHA256):
            return reject('Saved tool, source, parameter or raw artifact provenance differs.')
        ports = tuple((item['name'], item['direction'], item['width'],
                       item['range'], item['loc'], item['dtype'])
                      for item in saved['top_ports'])
        if ports != _PORTS:
            return reject('Original top port name, direction, width, location or type ID differs.')
        if not source_raw.startswith(b'// Generator : SpinalHDL') and not source_raw.startswith(b'`timescale'):
            # Exact source hash is decisive; this branch only rejects an
            # unexpected top preamble before interpreting parameter absence.
            return reject('Selected generated source preamble differs.')
        if not lines[5].startswith('module VexRiscv ('):
            return reject('Selected top parameter shape differs.')
    except (OSError, ValueError, TypeError, KeyError, IndexError,
            subprocess.SubprocessError, UnicodeError):
        return reject('Pinned VexRiscv evidence is unavailable or malformed.')

    roles = pinned_vexriscv_roles()
    groups = tuple((role, tuple(sorted(name for name, value in roles.items()
                                       if value == role)))
                   for role in ('clock', 'data', 'instruction', 'other', 'reset', 'unified'))
    topology = TopologyEvidence(
        'observed_split_roles',
        'Pinned source-traced instruction/data origins and original-top ports agree.',
        groups, True, physical_storage='unknown',
        observation_kind='verilator_saved_json+source_trace',
        legacy_role_disagreement=False,
    )
    return VexRiscvDualAdmission('admitted', 'Pinned original VexRiscv Dual top agrees.', topology)
