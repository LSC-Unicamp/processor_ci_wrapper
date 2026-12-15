"""Source-pinned, opt-in F03x overlay binding prerequisite.

This checks the reviewed source and overlay bytes plus their complete declared
core interface. HDL elaboration is still responsible for VHDL type semantics.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from core.checked_vhdl_binding import Binding, Port, checked_port_map
from core.typed_operation_plan import (
    Net, Operation, OperationPlan, Target, admit_typed_operations,
)

SOURCE_REVISION = 'c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81'
CONFIG_SHA = '35a38a22094b2b1afae40c0203d4d2bb8cdce721ffe8f63e416e5163f8ec436f'
PATCH_SHA = '4298791209a68b4aa4b2287d4b37c827a44eb690cfcdd4b2d833736c643f52cf'
OVERLAY_SHA = 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575'
PREFIX = 'klessydra-f0-3th/'
SOURCE_HASHES = {
    'PKG_RiscV_Klessydra_thread_parameters.vhd': '8a1eabc0023616b10222eeee1165be2cb4f352044fac32ea620035c7b6178be9',
    'PKG_RiscV_Klessydra.vhd': 'e922ee9fa19ca74fc00e9506027f4550733b23a399b3875c0585be33e430c323',
    'TMR_REG_PKG.vhd': '0d2587a9b7cab13283f3dbb59385d39938591633a12bf113735c1503fd63e604',
    'STR-Klessydra_top.vhd': '446834e8f051b617c59e2a857b21bfde5f02976d6bf735100f394c9265d7305e',
    'RTL-Processing_Pipeline_TMR.vhd': 'd9151962de00a2c6ec287ba7e0b2131094246e8458210d6aa683af161b51dcc3',
    'CMP-TMR_REG.vhd': '447ad9958968bc47126343b11b64f10ec71e9a32d9cd75a867c46a1b1c3d93f5',
    'RTL-Debug_Unit.vhd': '223c93f81744c73aa4f25d30fea3ede39e9edb6b9bf9610bfd05b48859ab9270',
    'RTL-Program_Counter_unit_TMR.vhd': '60c6012ed2b9ad50f9eb0d282eb0ef8c3a0e25af75b4612b80e2bbe69089eaa7',
    'RTL-CSR_Unit_TMR.vhd': 'eb0cd21957c8e3e43bc95ac560937ef058475545b3d37aadcb8930c514a7fa3a',
}
# name, direction, width, role, kind, exact reviewed overlay expression.
# N_EXT_PERF_COUNTERS=0 makes its ascending 0 to 1 range two elements.
ROWS = [
    ('clk_i','in',1,'clock','signal','clk_core'),
    ('clock_en_i','in',1,'clock_enable','constant',"'1'"),
    ('rst_ni','in',1,'reset_active_low','signal','not rst_core'),
    ('test_en_i','in',1,'test_enable','constant',"'0'"),
    ('boot_addr_i','in',32,'boot_address','constant',"(others => '0')"),
    ('core_id_i','in',4,'core_id','constant',"(others => '0')"),
    ('cluster_id_i','in',6,'cluster_id','constant',"(others => '0')"),
    ('instr_req_o','out',1,'instruction_request','signal','core_cyc'),
    ('instr_gnt_i','in',1,'grant','signal','core_cyc'),
    ('instr_rvalid_i','in',1,'response_valid','signal','core_ack_mux'),
    ('instr_addr_o','out',32,'instruction_address','signal','core_addr_raw'),
    ('instr_rdata_i','in',32,'response_data','signal','core_data_in_mux'),
    ('data_req_o','out',1,'data_request','signal','data_mem_cyc'),
    ('data_gnt_i','in',1,'grant','signal','data_mem_cyc'),
    ('data_rvalid_i','in',1,'response_valid','signal','data_mem_ack_mux'),
    ('data_we_o','out',1,'data_write_enable','signal','data_mem_we'),
    ('data_be_o','out',4,'data_byte_enable','signal','data_mem_sel'),
    ('data_addr_o','out',32,'data_address','signal','data_mem_addr'),
    ('data_wdata_o','out',32,'data_write_data','signal','data_mem_data_out'),
    ('data_rdata_i','in',32,'response_data','signal','data_mem_data_in_mux'),
    ('data_err_i','in',1,'data_error','constant',"'0'"),
    ('irq_i','in',1,'irq','constant',"'0'"),
    ('irq_id_i','in',5,'irq_id','constant',"(others => '0')"),
    ('irq_ack_o','out',1,'irq_ack','open','open'),
    ('irq_id_o','out',5,'irq_id_output','open','open'),
    ('irq_sec_i','in',1,'irq_security','constant',"'0'"),
    ('sec_lvl_o','out',1,'security_level','open','open'),
    ('debug_req_i','in',1,'debug_request','constant',"'0'"),
    ('debug_gnt_o','out',1,'debug_grant','open','open'),
    ('debug_rvalid_o','out',1,'debug_response_valid','open','open'),
    ('debug_addr_i','in',15,'debug_address','constant',"(others => '0')"),
    ('debug_we_i','in',1,'debug_write_enable','constant',"'0'"),
    ('debug_wdata_i','in',32,'debug_write_data','constant',"(others => '0')"),
    ('debug_rdata_o','out',32,'debug_read_data','open','open'),
    ('debug_halted_o','out',1,'debug_halted','open','open'),
    ('debug_halt_i','in',1,'debug_halt','constant',"'0'"),
    ('debug_resume_i','in',1,'debug_resume','constant',"'0'"),
    ('fetch_enable_i','in',1,'fetch_enable','constant',"'1'"),
    ('core_busy_o','out',1,'core_busy','open','open'),
    ('ext_perf_counters_i','in',2,'external_performance_counters','constant',"(others => '0')"),
]
CORE_GENERICS = {
    'N_EXT_PERF_COUNTERS': ('integer', '0'),
    'INSTR_RDATA_WIDTH': ('integer', '32'),
    'N_HWLP': ('integer', '2'),
    'N_HWLP_BITS': ('integer', '4'),
}
# Exact widths of the selected overlay nets used by the checked CPU map and
# adjacent assignments. These are not inferred from signal names.
OPERATION_NETS = (
    Net('sys_clk', 1), Net('rst_n', 1), Net('clk_core', 1), Net('rst_core', 1),
    Net('core_cyc', 1), Net('core_ack_mux', 1),
    Net('core_addr_raw', 32), Net('core_data_in_mux', 32),
    Net('data_mem_cyc', 1), Net('data_mem_ack_mux', 1),
    Net('data_mem_we', 1), Net('data_mem_sel', 4),
    Net('data_mem_addr', 32), Net('data_mem_data_out', 32),
    Net('data_mem_data_in_mux', 32),
)
# target, width, role, operation, net, value. These are exact assignments in
# the pinned overlay, beyond its 40 CPU port associations.
OPERATION_ASSIGNMENTS = (
    ('clk_core', 1, 'clock', 'identity', 'sys_clk', None),
    ('rst_core', 1, 'reset_active_high', 'invert1', 'rst_n', None),
    ('core_data_out', 32, 'instruction_write_data', 'constant', None, 0),
    ('core_we', 1, 'instruction_write_enable', 'constant', None, 0),
    ('core_sel', 4, 'instruction_byte_enable', 'constant', None, 15),
    ('core_addr', 32, 'instruction_address', 'u32_sub_const', 'core_addr_raw', 0x80),
    ('core_stb', 1, 'instruction_strobe', 'identity', 'core_cyc', None),
    ('data_mem_stb', 1, 'data_strobe', 'identity', 'data_mem_cyc', None),
)
SAVED_GHDL_PORTS = Path(__file__).resolve().parents[1] / 'core/data/p2a-f03x-ghdl-ports-2026-12-10.json'
SAVED_GHDL_SHA = '379c8fe1a22df89852786fdbb7797b1f683936e77a37366af4b2e713429082f5'


def admit_saved_semantic_ports(source_top: Path) -> str:
    """Replay one pinned GHDL declaration observation, never bus behavior."""
    try:
        raw = SAVED_GHDL_PORTS.read_bytes()
        if hashlib.sha256(raw).hexdigest() != SAVED_GHDL_SHA:
            raise ValueError('saved GHDL artifact SHA-256 drift')
        saved = json.loads(raw)
        source_dir = source_top.parent
        names = list(SOURCE_HASHES)
        if (source_top.name != 'STR-Klessydra_top.vhd' or
                saved.get('status') != 'matched' or saved.get('pin_status') != 'verified' or
                saved.get('tool_exit_code') != 0 or saved.get('entity') != 'klessydra_f0_3th_core' or
                saved.get('source_revision') != SOURCE_REVISION or
                saved.get('comparison') != {
                    'status': 'matched', 'first_difference': None, 'first_unresolved': None,
                } or saved.get('tool_argv', [])[:3] != ['ghdl', 'file-to-xml', '--std=08'] or
                len(saved.get('sources', [])) != len(names)):
            raise ValueError('saved GHDL provenance or selected top differs')
        for row, name in zip(saved['sources'], names, strict=True):
            path = source_dir / name
            if (Path(row['path']).parts[-2:] != (PREFIX.rstrip('/'), name) or
                    row['sha256'] != SOURCE_HASHES[name] or path.is_symlink() or
                    not path.is_file() or _sha(path) != SOURCE_HASHES[name]):
                raise ValueError(f'saved GHDL source differs: {name}')
        if saved['tool_argv'][3:] != [row['path'] for row in saved['sources']]:
            raise ValueError('saved GHDL source order differs')
        expected_generics = [(name.lower(), typ, int(value))
                             for name, (typ, value) in CORE_GENERICS.items()]
        generics = [(row['name'], row['type'], row['resolved_default'])
                    for row in saved.get('generics', [])]
        if generics != expected_generics:
            raise ValueError('saved GHDL generic defaults differ')
        ports = [(row['name'], row['mode'], row['type']['width'])
                 for row in saved.get('ports', [])]
        roles = [(row['name'], row['role']) for row in saved.get('accepted_roles', [])]
        if (ports != [(name, direction, width) for name, direction, width, *_ in ROWS] or
                roles != [(name, role) for name, _, _, role, *_ in ROWS] or
                any(row['kind'] != 'interface_signal_declaration' or
                    row['type']['name'] != ('std_logic' if row['type']['width'] == 1
                                            else 'std_logic_vector') or
                    'std_logic_1164.vhdl' not in row['type']['origin']
                    for row in saved['ports']) or
                ports[0] != ('clk_i', 'in', 1) or ports[2] != ('rst_ni', 'in', 1)):
            raise ValueError('saved GHDL port, role, clock or reset differs')
        # The CPU's request/grant/response ports are a reviewed custom profile.
        # PIPELINED_WISHBONE belongs to the wrapper, not the CPU declaration.
        return 'native/custom'
    except (OSError, KeyError, TypeError, IndexError, json.JSONDecodeError) as error:
        raise ValueError('saved GHDL F03x semantic evidence unavailable or malformed') from error


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _admit_f03x_operations(overlay_text: str, actual_map: dict[str, str]) -> None:
    """Compare a pure typed plan with the exact selected overlay expressions."""
    targets = []
    operations = []
    for name, direction, width, role, kind, expression in ROWS:
        targets.append(Target(name, 'core_port', direction, width, role,
                              required=kind != 'open'))
        if kind == 'signal':
            operations.append(Operation(name, 'invert1', 'rst_core') if name == 'rst_ni'
                              else Operation(name, 'identity', expression))
        elif kind == 'constant':
            if expression not in ("'0'", "'1'", "(others => '0')", "(others => '1')"):
                raise ValueError(f'F03x unsupported constant operation: {name}')
            value = ((1 << width) - 1) if "'1'" in expression else 0
            operations.append(Operation(name, 'constant', value=value))
        elif kind == 'open':
            operations.append(Operation(name, 'open_optional_output'))
        else:
            raise ValueError(f'F03x unsupported port operation: {name}')
    actual = dict(actual_map)
    for name, width, role, kind, net, value in OPERATION_ASSIGNMENTS:
        targets.append(Target(name, 'assignment', 'out', width, role))
        operations.append(Operation(name, kind, net, value))
        matches = re.findall(rf'(?mi)^\s*{re.escape(name)}\s*<=\s*([^;]+);', overlay_text)
        if len(matches) != 1:
            raise ValueError(f'F03x selected overlay assignment differs: {name}')
        actual[name] = matches[0]
    plan = OperationPlan('typed-operation-plan/v1', tuple(targets),
                         OPERATION_NETS, tuple(operations))
    admit_typed_operations(plan, actual)


def _expect_hash(label: str, path: Path, expected: str) -> None:
    try:
        actual = _sha(path)
    except OSError as error:
        raise ValueError(f'F03x checked binding missing {label}: {path}') from error
    if actual != expected:
        raise ValueError(f'F03x checked binding {label} SHA-256 drift: {actual}; expected {expected}')


def check_identity(config: Path, patch: Path | None, source: Path, overlay: Path | None,
                   selected_files: list[str]) -> None:
    if overlay is None or patch is None:
        raise ValueError('F03x checked binding requires pinned --vhdl-overlay and configured patch')
    _expect_hash('config', config, CONFIG_SHA)
    _expect_hash('patch', patch, PATCH_SHA)
    _expect_hash('overlay', overlay, OVERLAY_SHA)
    expected_files = [PREFIX + name for name in SOURCE_HASHES]
    if selected_files != expected_files:
        raise ValueError('F03x checked binding selected 9-source list/order drift')
    result = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=source, capture_output=True, text=True)
    if result.returncode or result.stdout.strip() != SOURCE_REVISION:
        raise ValueError(f'F03x checked binding source revision drift: {result.stdout.strip() or result.stderr.strip()}; expected {SOURCE_REVISION}')
    for name, expected in SOURCE_HASHES.items():
        _expect_hash('source ' + name, source / PREFIX / name, expected)


def _declarations(body: str, label: str) -> dict[str, str]:
    result = {}
    for item in re.sub(r'--[^\n]*', '', body).split(';'):
        item = item.strip()
        if not item:
            continue
        match = re.fullmatch(r'(\w+)\s*:\s*(.+)', item, re.I | re.S)
        if not match:
            raise ValueError(f'F03x checked binding unsupported {label} declaration: {item[:80]}')
        name = match[1].lower()
        if name in result:
            raise ValueError(f'F03x checked binding duplicate {label}: {name}')
        result[name] = re.sub(r'\s+', ' ', match[2].strip()).lower()
    return result


def _parenthesized(text: str, keyword: str) -> str:
    match = re.search(r'\b' + keyword + r'\s*\(', text, re.I)
    if not match:
        raise ValueError(f'F03x checked binding missing {keyword} clause')
    depth = 1
    for pos in range(match.end(), len(text)):
        if text[pos] == '(':
            depth += 1
        elif text[pos] == ')':
            depth -= 1
            if depth == 0:
                if not re.match(r'\s*;', text[pos + 1:]):
                    raise ValueError(f'F03x checked binding malformed {keyword} clause')
                return text[match.end():pos]
    raise ValueError(f'F03x checked binding unterminated {keyword} clause')


def check_binding(source_top: Path, overlay: Path, selected_generics: dict | None,
                  *, legacy_two_memory: object = False) -> dict[str, str]:
    if selected_generics != {'PIPELINED_WISHBONE': True}:
        raise ValueError('F03x checked binding requires selected PIPELINED_WISHBONE=true translation')
    top = source_top.read_text(encoding='utf-8')
    overlay_text = overlay.read_text(encoding='utf-8')
    entity = re.search(r'entity\s+klessydra_f0_3th_core\s+is(.*?)end\s+entity\s+klessydra_f0_3th_core', top, re.I | re.S)
    instance = re.search(r'u_processor\s*:\s*klessydra_f0_3th_core\s+port\s+map\s*\((.*?)\)\s*;', overlay_text, re.I | re.S)
    if not entity or not instance:
        raise ValueError('F03x checked binding missing selected core entity or overlay instance')
    generics = _declarations(_parenthesized(entity[1], 'generic'), 'generic')
    expected_generics = {k.lower(): f'{typ} := {value}' for k, (typ, value) in CORE_GENERICS.items()}
    if generics != expected_generics:
        raise ValueError(f'F03x checked binding core generic/default drift: {generics}')
    if re.search(r'\bgeneric\s+map\s*\(', overlay_text[instance.start():overlay_text.find('port map', instance.start())], re.I):
        raise ValueError('F03x checked binding unexpected core generic override')
    if not re.search(r'PIPELINED_WISHBONE\s*:\s*boolean\s*:=\s*false', overlay_text, re.I):
        raise ValueError('F03x checked binding wrapper generic/default drift')
    declarations = _declarations(_parenthesized(entity[1], 'port'), 'port')
    expected = {}
    for name, direction, width, _, _, _ in ROWS:
        typ = ('std_logic_vector(n_ext_perf_counters to 1)' if name == 'ext_perf_counters_i'
               else 'std_logic' if width == 1 else f'std_logic_vector({width-1} downto 0)')
        expected[name] = f'{direction} {typ}'
    if declarations != expected:
        for name in dict.fromkeys([*expected, *declarations]):
            if declarations.get(name) != expected.get(name):
                raise ValueError(f'F03x checked binding core port declaration drift: {name}: {declarations.get(name)!r}; expected {expected.get(name)!r}')
    actual_map = {}
    for item in instance[1].split(','):
        match = re.fullmatch(r'\s*(\w+)\s*=>\s*(.*?)\s*', item, re.I | re.S)
        if not match:
            raise ValueError(f'F03x checked binding unsupported overlay port map item: {item[:80]}')
        key = match[1].lower()
        if key in actual_map:
            raise ValueError(f'F03x checked binding duplicate overlay port: {key}')
        actual_map[key] = re.sub(r'\s+', ' ', match[2].strip()).lower()
    expected_map = {row[0]: row[5].lower() for row in ROWS}
    if actual_map != expected_map:
        for name in dict.fromkeys([*expected_map, *actual_map]):
            if actual_map.get(name) != expected_map.get(name):
                raise ValueError(f'F03x checked binding overlay port map drift: {name}: {actual_map.get(name)!r}; expected {expected_map.get(name)!r}')
    ports = [Port(n, d, w, r) for n, d, w, r, _, _ in ROWS]
    bindings = [Binding(n, k, e, w, r) for n, _, w, r, k, e in ROWS]
    checked = checked_port_map(ports, bindings)
    _admit_f03x_operations(overlay_text, actual_map)
    protocol = admit_saved_semantic_ports(source_top)
    if protocol != 'native/custom':
        raise ValueError('F03x selected CPU protocol is unsupported')
    from core.pinned_vhdl_split_topology import admit_selected_split_roles
    receipt = admit_selected_split_roles(
        'F03x', protocol,
        tuple(row[0] for row in ROWS if row[0].startswith('instr_')),
        tuple(row[0] for row in ROWS if row[0].startswith('data_')),
        legacy_two_memory,
    )
    if receipt.status != 'observed_split_roles':
        raise ValueError(f'F03x selected split-role topology unsupported: {receipt.reason}')
    return checked
