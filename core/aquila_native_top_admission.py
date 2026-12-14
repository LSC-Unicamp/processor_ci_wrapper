"""Admit one saved, source-pinned Aquila native top observation."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
from typing import Mapping

from core.aquila_source_association import (
    AquilaSourceReceipt, _ASSOCIATIONS, _CHECKOUT_HEAD, _CONFIG_SHA256,
    _INCLUDES, _PATCH_SHA256, _SOURCE_SHA256, observe_pinned_aquila_source,
)
from core.aquila_native_protocol import detect_pinned_aquila_native_protocol
from core.interface_topology import TopologyEvidence
from core.observed_protocol import ProtocolDetection


_SAVED_SHA256 = '65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90'
_ROOT = '/tmp/p2a-aquila-json-observation-d3aee13'
_TOP = 'hw/ip_repo/aquila/hdl/core_rtl/aquila_top.v'
_PATCHED_TOP_SHA256 = 'b758c16bfcd84c9dbaddf10564e04f5fe22bed6f9ad8fb27acc47e0afd2096d2'
_RAW_JSON_SHA256 = '022b84a632ecb90da8094638f0edc8b455bca8bd5318df782190a7a319213149'
_RAW_META_SHA256 = 'cb5cb25bf74fbc8e185b09ccf1ab118bc4a40462e5475d9e0c665164e19d773b'
_TOOL_SHA256 = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
_PORTS = (
    ('clk_i', 'INPUT', 1, 73), ('rst_i', 'INPUT', 1, 74),
    ('base_addr_i', 'INPUT', 32, 77),
    ('M_IMEM_strobe_o', 'OUTPUT', 1, 80),
    ('M_IMEM_addr_o', 'OUTPUT', 32, 81),
    ('M_IMEM_done_i', 'INPUT', 1, 82),
    ('M_IMEM_data_i', 'INPUT', 256, 83),
    ('M_DMEM_strobe_o', 'OUTPUT', 1, 86),
    ('M_DMEM_addr_o', 'OUTPUT', 32, 87),
    ('M_DMEM_rw_o', 'OUTPUT', 1, 88),
    ('M_DMEM_data_o', 'OUTPUT', 256, 89),
    ('M_DMEM_done_i', 'INPUT', 1, 90),
    ('M_DMEM_data_i', 'INPUT', 256, 91),
    ('M_DEVICE_strobe_o', 'OUTPUT', 1, 94),
    ('M_DEVICE_addr_o', 'OUTPUT', 32, 95),
    ('M_DEVICE_rw_o', 'OUTPUT', 1, 96),
    ('M_DEVICE_byte_enable_o', 'OUTPUT', 4, 97),
    ('M_DEVICE_data_o', 'OUTPUT', 32, 98),
    ('M_DEVICE_data_ready_i', 'INPUT', 1, 99),
    ('M_DEVICE_data_i', 'INPUT', 32, 100),
    ('sim_data_sel_o', 'OUTPUT', 4, 102),
)
_PARAMETERS = (
    ('HART_ID', 'integer', "32'sh0", 68),
    ('XLEN', 'integer', "32'sh20", 69),
    ('CLSIZE', 'integer', "32'sh100", 70),
)
_ROLES = (
    ('clock', ('clk_i',)),
    ('data', tuple(sorted((*('M_DMEM_strobe_o', 'M_DMEM_addr_o',
                             'M_DMEM_rw_o', 'M_DMEM_data_o',
                             'M_DMEM_done_i', 'M_DMEM_data_i'),
                           'sim_data_sel_o')))),
    ('instruction', tuple(sorted(('M_IMEM_strobe_o', 'M_IMEM_addr_o',
                                  'M_IMEM_done_i', 'M_IMEM_data_i')))),
    ('other', tuple(sorted(('base_addr_i', 'M_DEVICE_strobe_o',
                            'M_DEVICE_addr_o', 'M_DEVICE_rw_o',
                            'M_DEVICE_byte_enable_o', 'M_DEVICE_data_o',
                            'M_DEVICE_data_ready_i', 'M_DEVICE_data_i')))),
    ('reset', ('rst_i',)), ('unified', ()),
)


@dataclass(frozen=True)
class AquilaNativeTopAdmission:
    status: str
    reason: str
    topology: TopologyEvidence | None = None
    parameters: tuple[tuple[str, str], ...] = ()
    unsupported: tuple[str, ...] = ('device', 'cache-line', 'AXI bridge')
    protocol: ProtocolDetection | None = None


def admit_saved_aquila_native_top(
    source: AquilaSourceReceipt, saved: Mapping[str, object],
) -> AquilaNativeTopAdmission:
    """Compare one exact source association to the saved Verilator top."""
    def reject(reason: str) -> AquilaNativeTopAdmission:
        return AquilaNativeTopAdmission('unsupported', reason)

    if not isinstance(source, AquilaSourceReceipt) or source.status != 'source_associated':
        return reject('Pinned Aquila source association is unavailable.')
    detected = detect_pinned_aquila_native_protocol(source, saved)
    if detected.status != 'identified':
        return reject(f'Pinned Aquila protocol classification failed: {detected.reason}')
    if (source.associations != _ASSOCIATIONS or
            tuple(digest for _, digest in source.source_hashes) != _SOURCE_SHA256 or
            len(source.source_hashes) != 27 or
            source.unsupported != ('device', 'cache-line') or
            source.physical_storage != 'unknown'):
        return reject('Pinned Aquila source associations or source hashes differ.')
    if not isinstance(saved, Mapping):
        return reject('Saved Aquila observation is malformed.')
    try:
        if (saved.get('config_sha256') != _CONFIG_SHA256 or
                saved.get('patch_sha256') != _PATCH_SHA256 or
                saved.get('checkout_head') != _CHECKOUT_HEAD or
                saved.get('patched_top_sha256') != _PATCHED_TOP_SHA256 or
                saved.get('root') != _ROOT or saved.get('top') != 'aquila_top' or
                saved.get('include_dirs') != list(_INCLUDES) or
                type(saved.get('returncode')) is not int or
                saved.get('returncode') != 0 or
                saved.get('tool_sha256') != _TOOL_SHA256 or
                saved.get('netlist_exists') is not True or
                saved.get('meta_exists') is not True):
            return reject('Saved Aquila selection or tool result differs.')
        order = saved['source_order']
        if (not isinstance(order, list) or len(order) != 27 or
                tuple((item['relative'], item['sha256']) for item in order) !=
                source.source_hashes):
            return reject('Saved Aquila source order or hash differs.')
        argv = [
            '/usr/bin/verilator', '--json-only', '--json-only-output',
            f'{_ROOT}/aquila_top.json', '--json-only-meta-output',
            f'{_ROOT}/aquila_top.meta.json', '--top-module', 'aquila_top',
            '-DSIMULATION', '-Wno-fatal',
            *(f'-I{_ROOT}/source/{name}' for name in _INCLUDES),
            *(f"{_ROOT}/source/{item['relative']}" for item in order),
        ]
        if saved['argv'] != argv:
            return reject('Saved Aquila SIMULATION argv differs.')
        raw = saved['raw_files']
        if (raw['aquila_top.json']['sha256'] != _RAW_JSON_SHA256 or
                raw['aquila_top.meta.json']['sha256'] != _RAW_META_SHA256 or
                saved['top_source_relative'] != _TOP or
                saved['selected_child'] !=
                {'name': 'RISCV_CORE0', 'module': 'core_top', 'line': 264}):
            return reject('Saved Aquila JSON provenance differs.')
        ports = tuple((item['name'], item['direction'], item['width'], item['line'])
                      for item in saved['top_ports'])
        if (ports != _PORTS or any(item['source_relative'] != _TOP
                                   for item in saved['top_ports'])):
            return reject('Saved Aquila top port name, role, width or source differs.')
        parameters = tuple((item['name'], item['type'], item['resolved_literal'],
                            item['line']) for item in saved['top_parameters'])
        if (parameters != _PARAMETERS or any(item['source_relative'] != _TOP
                                             for item in saved['top_parameters'])):
            return reject('Saved Aquila top parameter value or source differs.')
    except (KeyError, TypeError, ValueError):
        return reject('Saved Aquila observation is malformed.')
    topology = TopologyEvidence(
        'observed_split_roles',
        'Pinned native instruction/data source origins and top ports; device and cache-line policy unsupported.',
        _ROLES, True, physical_storage='unknown',
        observation_kind='verilator_saved_json+source_association',
        legacy_role_disagreement=False,
    )
    return AquilaNativeTopAdmission(
        'admitted', 'Pinned Aquila native top and source associations agree.',
        topology, tuple((name, value) for name, _, value, _ in _PARAMETERS),
        protocol=detected,
    )


def admit_pinned_aquila_native_top(
    config_path: Path, checkout: Path, patch_path: Path, saved_path: Path,
) -> AquilaNativeTopAdmission:
    """Read the immutable saved observation after current source pin checks."""
    source = observe_pinned_aquila_source(config_path, checkout, patch_path)
    try:
        fd = os.open(saved_path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return AquilaNativeTopAdmission('unsupported', 'Saved Aquila checkpoint is not regular.')
            with os.fdopen(fd, 'rb', closefd=False) as stream:
                raw = stream.read()
        finally:
            os.close(fd)
        if hashlib.sha256(raw).hexdigest() != _SAVED_SHA256:
            return AquilaNativeTopAdmission('unsupported', 'Saved Aquila checkpoint bytes differ.')
        saved = json.loads(raw)
    except (OSError, ValueError, TypeError):
        return AquilaNativeTopAdmission('unsupported', 'Saved Aquila checkpoint unavailable.')
    return admit_saved_aquila_native_top(source, saved)
