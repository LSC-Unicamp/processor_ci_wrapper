"""Protocol classification for one pinned Aquila native top, without role mapping."""

from __future__ import annotations

from typing import Mapping

from core.aquila_source_association import (
    AquilaSourceReceipt, _CHECKOUT_HEAD, _CONFIG_SHA256, _INCLUDES,
    _PATCH_SHA256, _SOURCE_SHA256,
)
from core.observed_protocol import ProtocolDetection


_ROOT = '/tmp/p2a-aquila-json-observation-d3aee13'
_TOP = 'hw/ip_repo/aquila/hdl/core_rtl/aquila_top.v'
_TOOL_SHA256 = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
_PATCHED_TOP_SHA256 = 'b758c16bfcd84c9dbaddf10564e04f5fe22bed6f9ad8fb27acc47e0afd2096d2'
_RAW_JSON_SHA256 = '022b84a632ecb90da8094638f0edc8b455bca8bd5318df782190a7a319213149'
_RAW_META_SHA256 = 'cb5cb25bf74fbc8e185b09ccf1ab118bc4a40462e5475d9e0c665164e19d773b'
_PORTS = (
    ('clk_i', 'INPUT', 1, 73), ('rst_i', 'INPUT', 1, 74),
    ('base_addr_i', 'INPUT', 32, 77),
    ('M_IMEM_strobe_o', 'OUTPUT', 1, 80), ('M_IMEM_addr_o', 'OUTPUT', 32, 81),
    ('M_IMEM_done_i', 'INPUT', 1, 82), ('M_IMEM_data_i', 'INPUT', 256, 83),
    ('M_DMEM_strobe_o', 'OUTPUT', 1, 86), ('M_DMEM_addr_o', 'OUTPUT', 32, 87),
    ('M_DMEM_rw_o', 'OUTPUT', 1, 88), ('M_DMEM_data_o', 'OUTPUT', 256, 89),
    ('M_DMEM_done_i', 'INPUT', 1, 90), ('M_DMEM_data_i', 'INPUT', 256, 91),
    ('M_DEVICE_strobe_o', 'OUTPUT', 1, 94), ('M_DEVICE_addr_o', 'OUTPUT', 32, 95),
    ('M_DEVICE_rw_o', 'OUTPUT', 1, 96),
    ('M_DEVICE_byte_enable_o', 'OUTPUT', 4, 97),
    ('M_DEVICE_data_o', 'OUTPUT', 32, 98),
    ('M_DEVICE_data_ready_i', 'INPUT', 1, 99),
    ('M_DEVICE_data_i', 'INPUT', 32, 100),
    ('sim_data_sel_o', 'OUTPUT', 4, 102),
)
_PARAMETERS = (
    ('HART_ID', 'NONE', 32, 'integer', "32'sh0", 68),
    ('XLEN', 'NONE', 32, 'integer', "32'sh20", 69),
    ('CLSIZE', 'NONE', 32, 'integer', "32'sh100", 70),
)


def detect_pinned_aquila_native_protocol(
    source: AquilaSourceReceipt, saved: Mapping[str, object],
) -> ProtocolDetection:
    """Identify only the exact saved native signature; never choose bus mapping."""
    def unsupported(reason: str) -> ProtocolDetection:
        return ProtocolDetection('unsupported', None, None, reason)

    if not isinstance(source, AquilaSourceReceipt) or source.status != 'source_associated':
        return unsupported('Pinned Aquila source selection is unavailable.')
    try:
        source_hashes = tuple(digest for _, digest in source.source_hashes)
    except (TypeError, ValueError):
        return unsupported('Pinned Aquila source hashes are malformed.')
    if len(source_hashes) != 27 or source_hashes != _SOURCE_SHA256:
        return unsupported('Pinned Aquila source hashes differ.')
    if not isinstance(saved, Mapping):
        return unsupported('Saved Aquila tool observation is malformed.')
    try:
        if (saved['config_sha256'] != _CONFIG_SHA256 or
                saved['checkout_head'] != _CHECKOUT_HEAD or
                saved['patch_sha256'] != _PATCH_SHA256 or
                saved['patched_top_sha256'] != _PATCHED_TOP_SHA256 or
                saved['tool_sha256'] != _TOOL_SHA256 or
                saved['root'] != _ROOT or saved['top'] != 'aquila_top' or
                saved['top_source_relative'] != _TOP or
                saved['selected_child'] !=
                {'name': 'RISCV_CORE0', 'module': 'core_top', 'line': 264} or
                saved['returncode'] != 0 or
                saved['netlist_exists'] is not True or saved['meta_exists'] is not True or
                tuple(saved['include_dirs']) != _INCLUDES):
            return unsupported('Pinned Aquila config, tool or top provenance differs.')
        order = saved['source_order']
        if (type(order) is not list or len(order) != 27 or
                tuple((item['relative'], item['sha256']) for item in order) !=
                source.source_hashes):
            return unsupported('Pinned Aquila ordered source list differs.')
        argv = [
            '/usr/bin/verilator', '--json-only', '--json-only-output',
            f'{_ROOT}/aquila_top.json', '--json-only-meta-output',
            f'{_ROOT}/aquila_top.meta.json', '--top-module', 'aquila_top',
            '-DSIMULATION', '-Wno-fatal',
            *(f'-I{_ROOT}/source/{name}' for name in _INCLUDES),
            *(f"{_ROOT}/source/{item['relative']}" for item in order),
        ]
        if saved['argv'] != argv:
            return unsupported('Pinned Aquila Verilator argv differs.')
        raw = saved['raw_files']
        if (raw['aquila_top.json']['sha256'] != _RAW_JSON_SHA256 or
                raw['aquila_top.meta.json']['sha256'] != _RAW_META_SHA256):
            return unsupported('Pinned Aquila raw JSON or metadata hash differs.')
        ports = saved['top_ports']
        if (type(ports) is not list or len(ports) != len(_PORTS) or
                any(type(item['width']) is not int or type(item['line']) is not int
                    for item in ports) or
                tuple((item['name'], item['direction'], item['width'], item['line'])
                      for item in ports) != _PORTS or
                any(item['source_relative'] != _TOP for item in ports)):
            return unsupported('Pinned Aquila native port signature differs.')
        parameters = saved['top_parameters']
        if (type(parameters) is not list or len(parameters) != len(_PARAMETERS) or
                any(type(item['width']) is not int or type(item['line']) is not int
                    for item in parameters) or
                tuple((item['name'], item['direction'], item['width'], item['type'],
                       item['resolved_literal'], item['line']) for item in parameters)
                != _PARAMETERS or
                any(item['source_relative'] != _TOP for item in parameters)):
            return unsupported('Pinned Aquila resolved parameters differ.')
    except (KeyError, TypeError, ValueError):
        return unsupported('Saved Aquila tool observation is malformed.')
    return ProtocolDetection(
        'identified', 'native/custom', 'aquila-native-imem-dmem-device-v1',
        'Exact pinned Aquila SIMULATION native top and resolved parameters.',
    )
