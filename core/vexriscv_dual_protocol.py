"""Classify one pinned VexRiscv original-top Wishbone shape without role admission."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess

from core import vexriscv_dual_admission as pin


_SAVED = Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json'
_SOURCE_LINES = {
    1352: "  assign _zz_iBusWishbone_ADR_1 = (iBus_cmd_payload_address >>> 3'd5);",
    1531: '    .io_cpu_fetch_isValid                  (IBusCachedPlugin_cache_io_cpu_fetch_isValid               ), //i',
    1558: '    .io_mem_cmd_valid                      (IBusCachedPlugin_cache_io_mem_cmd_valid                   ), //o',
    1576: '    .io_cpu_memory_isValid                  (dataCache_1_io_cpu_memory_isValid                ), //i',
    3070: '  assign iBus_cmd_valid = IBusCachedPlugin_cache_io_mem_cmd_valid;',
    3155: '  assign dBus_cmd_valid = io_mem_cmd_m2sPipe_valid;',
    3188: '  assign dataCache_1_io_cpu_memory_isValid = (memory_arbitration_isValid && memory_MEMORY_ENABLE);',
    3190: '  assign DBusCachedPlugin_mmuBus_cmd_0_isValid = dataCache_1_io_cpu_memory_isValid;',
    4371: '  assign iBusWishbone_ADR = {_zz_iBusWishbone_ADR_1,_zz_iBusWishbone_ADR};',
    4372: "  assign iBusWishbone_CTI = ((_zz_iBusWishbone_ADR == 3'b111) ? 3'b111 : 3'b010);",
    4373: "  assign iBusWishbone_BTE = 2'b00;",
    4375: "  assign iBusWishbone_WE = 1'b0;",
    4392: '  assign when_InstructionCache_l243 = (iBusWishbone_ACK || iBusWishbone_ERR);',
    4402: "  assign dBusWishbone_ADR = ((_zz_dBusWishbone_ADR_1 ? {{dBus_cmd_payload_address[31 : 5],_zz_dBusWishbone_ADR},2'b00} : {dBus_cmd_payload_address[31 : 2],2'b00}) >>> 2'd2);",
    4403: "  assign dBusWishbone_CTI = (_zz_dBusWishbone_ADR_1 ? (_zz_dBus_cmd_ready_2 ? 3'b111 : 3'b010) : 3'b000);",
    4404: "  assign dBusWishbone_BTE = 2'b00;",
    4406: '  assign dBusWishbone_WE = _zz_dBus_cmd_ready_1;',
    4408: '  assign _zz_dBus_cmd_ready = (_zz_dBusWishbone_CYC && (dBusWishbone_ACK || dBusWishbone_ERR));',
}


@dataclass(frozen=True)
class WishboneEndpoint:
    name: str
    source_origin: str
    address_width: int
    address_unit: str
    data_width: int
    select_width: int
    cti_width: int
    bte_width: int
    has_error_input: bool
    write_enabled: bool


@dataclass(frozen=True)
class VexRiscvProtocolClassification:
    status: str
    reason: str
    protocol: str | None = None
    profile: str | None = None
    endpoints: tuple[WishboneEndpoint, ...] = ()
    unsupported: tuple[str, ...] = ()
    physical_storage: str = 'unknown'


def classify_pinned_vexriscv_dual(
    config_path: Path, checkout: Path, saved_path: Path = _SAVED,
    tool_path: Path = pin._TOOL,
) -> VexRiscvProtocolClassification:
    """Check saved 27-port tool shape and source expressions, without Verilator."""
    def reject(reason: str) -> VexRiscvProtocolClassification:
        return VexRiscvProtocolClassification('unsupported', reason)

    if (config_path != pin._CONFIG or checkout != pin._CHECKOUT or
            tool_path != pin._TOOL):
        return reject('Pinned config, checkout or tool path differs.')
    try:
        config_raw = pin._read_regular(config_path)
        source_raw = pin._read_regular(checkout / 'VexRiscv.v')
        tool_raw = pin._read_regular(tool_path)
        saved_raw = pin._read_regular(saved_path)
        head = subprocess.check_output(
            ('git', '-C', str(checkout), 'rev-parse', 'HEAD'),
            text=True, stderr=subprocess.DEVNULL, timeout=5,
        ).strip()
        if (pin._sha(config_raw) != pin._CONFIG_SHA256 or
                pin._sha(source_raw) != pin._SOURCE_SHA256 or
                pin._sha(tool_raw) != pin._TOOL_SHA256 or
                pin._sha(saved_raw) != pin._SAVED_SHA256 or
                head != pin._CHECKOUT_HEAD):
            return reject('Current source, saved observation, tool or checkout pin differs.')
        config = json.loads(config_raw)
        saved = json.loads(saved_raw)
        if (config.get('files') != ['VexRiscv.v'] or
                config.get('top_module') != 'VexRiscv' or
                config.get('two_memory') is not True or
                config.get('interface') != {'bus_type': 'Wishbone', 'memory_interface': 'Dual'}):
            return reject('Pinned Wishbone Dual config shape differs.')
        argv = ['/usr/bin/verilator', '--json-only', '--json-only-output',
                f'{pin._ROOT}/VexRiscv.json', '--json-only-meta-output',
                f'{pin._ROOT}/VexRiscv.meta.json', '--top-module',
                'VexRiscv', '-Wno-fatal', str(pin._SOURCE)]
        if (saved['argv'] != argv or saved['exit_code'] != 0 or
                saved['config_sha256'] != pin._CONFIG_SHA256 or
                saved['checkout_head'] != pin._CHECKOUT_HEAD or
                saved['selected_sources'] != [
                    {'path': str(pin._SOURCE), 'sha256': pin._SOURCE_SHA256,
                     'size': len(source_raw)}] or
                saved['verilator_sha256'] != pin._TOOL_SHA256 or
                saved['raw_artifacts']['VexRiscv.json']['sha256'] != pin._RAW_JSON_SHA256 or
                saved['raw_artifacts']['VexRiscv.meta.json']['sha256'] != pin._RAW_META_SHA256 or
                saved['top'] != 'VexRiscv' or
                saved['top_location'] != 'e,6:8,6:16' or
                saved['top_port_count'] != 27 or
                saved['top_override_parameters'] != {}):
            return reject('Saved Verilator selection or provenance differs.')
        ports = tuple((item['name'], item['direction'], item['width'],
                       item['range'], item['loc'], item['dtype'])
                      for item in saved['top_ports'])
        if ports != pin._PORTS:
            return reject('Selected Wishbone/clock/interrupt ports differ.')
        lines = source_raw.decode('utf-8').splitlines()
        if any(lines[number - 1] != statement for number, statement in _SOURCE_LINES.items()):
            return reject('Source-grounded address, burst or error expressions differ.')
    except (OSError, ValueError, TypeError, KeyError, IndexError,
            subprocess.SubprocessError, UnicodeError):
        return reject('Pinned VexRiscv protocol evidence is unavailable or malformed.')

    endpoints = (
        WishboneEndpoint('iBusWishbone', 'instruction-cache memory command',
                         30, '32-bit word', 32, 4, 3, 2, True, False),
        WishboneEndpoint('dBusWishbone', 'data-memory command',
                         30, '32-bit word', 32, 4, 3, 2, True, True),
    )
    return VexRiscvProtocolClassification(
        'classified', 'Pinned original top has two source-distinct Wishbone-style endpoints.',
        'wishbone-with-cti-bte-err', 'vexriscv-dual-word30-v1', endpoints,
        ('32-bit byte-address conversion', 'CTI/BTE burst policy',
         'ERR response policy', 'accepted-transaction behavior',
         'public Wrapper binding'),
    )
