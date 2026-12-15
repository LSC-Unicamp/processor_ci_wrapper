"""Fixture-specific admission of the selected T02x GHDL top declaration."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ARTIFACT = Path(__file__).resolve().parents[1] / 'core/data/p2a-t02x-ghdl-ports-2026-12-12.json'
ARTIFACT_SHA256 = '06d237afcbabfa23b85aef265ffafc40073594314245b7612a2d0b2589c0f40a'
SOURCE_REVISION = '9eee6d732b2fd023d5fc3b99d77a9c500b0d2750'
ORIGINAL_CONFIG_SHA256 = 'b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d'
GENERIC_DEFAULTS = (
    ('n_ext_perf_counters', 0), ('instr_rdata_width', 32),
    ('n_hwlp', 2), ('n_hwlp_bits', 4),
)
PORTS = (
    ('clk_i', 'in', 1), ('clock_en_i', 'in', 1), ('rst_ni', 'in', 1),
    ('test_en_i', 'in', 1), ('boot_addr_i', 'in', 32), ('core_id_i', 'in', 4),
    ('cluster_id_i', 'in', 6), ('instr_req_o', 'out', 1),
    ('instr_gnt_i', 'in', 1), ('instr_rvalid_i', 'in', 1),
    ('instr_addr_o', 'out', 32), ('instr_rdata_i', 'in', 32),
    ('data_req_o', 'out', 1), ('data_gnt_i', 'in', 1),
    ('data_rvalid_i', 'in', 1), ('data_we_o', 'out', 1),
    ('data_be_o', 'out', 4), ('data_addr_o', 'out', 32),
    ('data_wdata_o', 'out', 32), ('data_rdata_i', 'in', 32),
    ('data_err_i', 'in', 1), ('irq_i', 'in', 1), ('irq_id_i', 'in', 5),
    ('irq_ack_o', 'out', 1), ('irq_id_o', 'out', 5),
    ('irq_sec_i', 'in', 1), ('sec_lvl_o', 'out', 1),
    ('debug_req_i', 'in', 1), ('debug_gnt_o', 'out', 1),
    ('debug_rvalid_o', 'out', 1), ('debug_addr_i', 'in', 15),
    ('debug_we_i', 'in', 1), ('debug_wdata_i', 'in', 32),
    ('debug_rdata_o', 'out', 32), ('debug_halted_o', 'out', 1),
    ('debug_halt_i', 'in', 1), ('debug_resume_i', 'in', 1),
    ('fetch_enable_i', 'in', 1), ('core_busy_o', 'out', 1),
    ('ext_perf_counters_i', 'in', 2),
)
ROLE_GROUPS = {
    'clock_reset_control': ['clk_i', 'clock_en_i', 'rst_ni', 'test_en_i', 'fetch_enable_i'],
    'instruction': ['instr_req_o', 'instr_gnt_i', 'instr_rvalid_i',
                    'instr_addr_o', 'instr_rdata_i'],
    'data': ['data_req_o', 'data_gnt_i', 'data_rvalid_i', 'data_we_o',
             'data_be_o', 'data_addr_o', 'data_wdata_o', 'data_rdata_i', 'data_err_i'],
}


def admit_selected_t02x_semantics(source_root: Path, files: tuple[str, ...],
                                  hashes: tuple[str, ...], generic_map: object) -> str:
    """Return the reviewed custom CPU profile or fail before selected rendering.

    This replays one saved declaration observation. It does not identify an
    electrical Wishbone transaction or infer physical memory count.
    """
    if generic_map is not None:
        raise ValueError('T02x saved GHDL evidence requires omitted original-top generics')
    try:
        raw = ARTIFACT.read_bytes()
        if hashlib.sha256(raw).hexdigest() != ARTIFACT_SHA256:
            raise ValueError('T02x saved GHDL artifact SHA-256 drift')
        saved = json.loads(raw)
        if (saved.get('status') != 'matched' or saved.get('pin_status') != 'verified' or
                saved.get('tool_exit_code') != 0 or saved.get('entity') != 'klessydra_t0_2th_core' or
                saved.get('source_revision') != SOURCE_REVISION or
                saved.get('fixed_inputs', {}).get('config', {}).get('sha256') != ORIGINAL_CONFIG_SHA256 or
                saved.get('comparison') != {
                    'status': 'matched', 'first_difference': None, 'first_unresolved': None,
                } or saved.get('generic_comparison') != {'status': 'matched', 'unresolved': []} or
                saved.get('source_report_comparison', {}).get('status') != 'matched' or
                saved.get('generic_selection', {}).get('state') != 'omitted' or
                saved.get('generic_selection', {}).get('selected_generic_map') is not None or
                saved.get('role_groups') != ROLE_GROUPS or
                saved.get('port_count') != len(PORTS) or
                saved.get('accepted_port_count') != len(PORTS)):
            raise ValueError('T02x saved GHDL provenance or role evidence differs')
        sources = saved.get('sources', [])
        if len(files) != len(hashes) or len(sources) != len(files):
            raise ValueError('T02x saved GHDL source inventory differs')
        for row, relative, expected in zip(sources, files, hashes, strict=True):
            path = Path(source_root) / relative
            if (Path(row['path']).parts[-2:] != Path(relative).parts[-2:] or
                    row['sha256'] != expected or path.is_symlink() or not path.is_file() or
                    hashlib.sha256(path.read_bytes()).hexdigest() != expected):
                raise ValueError(f'T02x saved GHDL source differs: {relative}')
        if saved.get('tool_argv') != [
                'ghdl', 'file-to-xml', '--std=08', '--work=work',
                *[row['path'] for row in sources]]:
            raise ValueError('T02x saved GHDL command or source order differs')
        generics = [(row['name'], row['type'], row['resolved_default'])
                    for row in saved.get('generics', [])]
        if generics != [(name, 'integer', value) for name, value in GENERIC_DEFAULTS]:
            raise ValueError('T02x saved GHDL generic defaults differ')
        observed = saved.get('ports', [])
        if ([(row['name'], row['mode'], row['type']['width']) for row in observed] != list(PORTS) or
                any(row['kind'] != 'interface_signal_declaration' or
                    row['type']['name'] != ('std_logic' if row['type']['width'] == 1
                                            else 'std_logic_vector') or
                    'std_logic_1164.vhdl' not in row['type']['origin']
                    for row in observed)):
            raise ValueError('T02x saved GHDL port type, width or direction differs')
        # The distinct role groups come from reviewed source annotations, not XML.
        return 'native/custom'
    except (OSError, KeyError, TypeError, IndexError, json.JSONDecodeError) as error:
        raise ValueError('T02x saved GHDL evidence unavailable or malformed') from error
