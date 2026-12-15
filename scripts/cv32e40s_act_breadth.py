"""Pinned ACT workload capture for the repaired CV32E40S wrapper.

This captures complete edge and final-state records. A captured case is not a
P1-C qualification until independent per-case expected events are reviewed.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

sys.dont_write_bytecode = True
import cv32e40s_passive_rvfi as passive
from scripts.qualification.support.act_memory_map import classify_data_address, map_private_top, replay_data_writes
from scripts.qualification.oracles.act_wait_schedule import (WAIT_PROFILES, delayed_top, parse_wait_samples,
                                   verify_wait_samples)
from scripts.qualification.oracles.act_obi_parity import corrected_private_wrapper
from scripts.qualification.oracles.act_terminal_drain import terminal_cpp, terminal_top
from scripts.qualification.oracles.act_subword_oracle import compare_subword_loads, parse_retload


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'docs/p1c-act-breadth-manifest-2026-12-13.json'
SUBWORD_MANIFEST = ROOT / 'docs/p1c-act-subword-load-manifest-2026-12-13.json'
SUBWORD_SHA256 = '03df334847bf55879175a99f29082b9226968df55e763d942bc76e34e4c5879b'
TESTS = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
PACKAGE_ROOT = TESTS / 'build/act4-cv32e40s/packages'
CORE = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/cv32e40s')
ACT_UPSTREAM = TESTS / 'third_party_repositories/riscv-arch-test'
ACT_BUILD = TESTS / 'build/act4-cv32e40s'
REFERENCE_DIR = ACT_BUILD / 'upstream_work/processorci-cv32e40s-rv32imc/build/rv32i/I'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f'private monitor marker count changed: {old!r}')
    return source.replace(old, new, 1)


def preflight(bench: Path, *, subword_loads: bool = False) -> tuple[dict, dict, str, str, int, list[str], list[str]]:
    """Pin both checkouts and selected ACT packages without launching HDL."""
    manifest = json.loads(MANIFEST.read_text())
    if manifest['schema'] != 'p1c-cv32e40s-act-breadth/v1':
        raise RuntimeError('manifest schema changed')
    if subword_loads:
        if sha(SUBWORD_MANIFEST.read_bytes()) != SUBWORD_SHA256:
            raise RuntimeError('ACT subword extension changed')
        extension = json.loads(SUBWORD_MANIFEST.read_text())
        if (extension['schema'] != 'p1c-cv32e40s-act-subword-extension/v1' or
                extension['base_manifest_sha256'] != sha(MANIFEST.read_bytes()) or
                set(extension['cases']) != {'I-lb-00', 'I-lbu-00', 'I-lh-00', 'I-lhu-00'} or
                set(extension['cases']) & set(manifest['cases'])):
            raise RuntimeError('ACT subword extension identity changed')
        manifest['cases'].update(extension['cases'])
    producer = {
        'act_revision': subprocess.check_output(
            ['git', '-C', str(ACT_UPSTREAM), 'rev-parse', 'HEAD'], text=True).strip(),
        'act_build_script_sha256': sha((TESTS / 'tools/build_act4_cv32e40s.py').read_bytes()),
        'act_config_sha256': sha((ACT_BUILD / 'dut_config/test_config.yaml').read_bytes()),
        'act_summary_sha256': sha((ACT_BUILD / 'summary.json').read_bytes()),
        'act_build_plan_sha256': sha((ACT_UPSTREAM / 'framework/src/act/build_plan.py').read_bytes()),
        'act_sig_modify_sha256': sha((ACT_UPSTREAM / 'framework/src/act/sig_modify.py').read_bytes()),
        'sail_executable_sha256': sha(Path('/home/gabcro/.local/processorci-sail-0.13.1/bin/sail_riscv_sim').read_bytes()),
    }
    for key, actual in producer.items():
        if actual != manifest[key]:
            raise RuntimeError(f'ACT reference producer changed: {key}')
    config_text = (ACT_BUILD / 'dut_config/test_config.yaml').read_text()
    if 'ref_model_exe: /home/gabcro/.local/processorci-sail-0.13.1/bin/sail_riscv_sim' not in config_text:
        raise RuntimeError('ACT reference model selection changed')
    if subprocess.check_output(['git', '-C', str(bench), 'rev-parse', 'HEAD'], text=True).strip() != manifest['rv_bench_revision']:
        raise RuntimeError('RV-Bench checkout changed')
    if subprocess.check_output(['git', '-C', str(bench / 'tools/wrappers'), 'rev-parse', 'HEAD'], text=True).strip() != manifest['wrapper_tools_revision']:
        raise RuntimeError('pinned Wrapper submodule unavailable')
    if subprocess.check_output(['git', '-C', str(CORE), 'rev-parse', 'HEAD'], text=True).strip() != manifest['core_revision']:
        raise RuntimeError('CV32E40S source revision changed')
    for checkout in (bench, bench / 'tools/wrappers', CORE):
        if subprocess.check_output(['git', '-C', str(checkout), 'status', '--porcelain',
                                    '--untracked-files=no'], text=True).strip():
            raise RuntimeError(f'tracked source modifications in {checkout}')
    prior = passive.prior
    prior.BENCH = bench
    prior.CORE = CORE
    prior.CONFIG = bench / 'config/cores/cv32e40s.json'
    prior.INTERNAL = bench / 'tools/wrappers/internal'
    actual, wrappers, _, _, _, _, files, includes = passive.preflight()
    _, _, _, top, cpp, baseline_tohost, _ = prior.preflight()
    selected = hashlib.sha256()
    for filename in files:
        path = Path(filename)
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f'selected RTL is not a regular file: {path}')
        selected.update(str(path.relative_to(CORE)).encode() + b'\0' + path.read_bytes() + b'\0')
    if selected.hexdigest() != manifest['selected_rtl_digest']:
        raise RuntimeError('selected RTL source bytes changed')
    if sha(wrappers['C']) != manifest['wrapper_sha256']:
        raise RuntimeError('repaired C wrapper changed')
    sys.path.insert(0, str(TESTS))
    from riscv_test_runner.core.package import initial_memory

    cases = {}
    for name, item in manifest['cases'].items():
        if name in {'I-lb-00', 'I-lbu-00', 'I-lh-00', 'I-lhu-00'}:
            assembly = ACT_UPSTREAM / f'tests/rv32i/I/{name}.S'
            if sha(assembly.read_bytes()) != item['assembly_source_sha256']:
                raise RuntimeError(f'ACT subword assembly source changed: {name}')
        package_path = PACKAGE_ROOT / f'{name}.json'
        package_bytes = package_path.read_bytes()
        if sha(package_bytes) != item['package_sha256']:
            raise RuntimeError(f'ACT package changed: {name}')
        package = json.loads(package_bytes)
        if (package['test_source'], package['test_id'], package['entry']) != ('ACT4', name, 0):
            raise RuntimeError(f'ACT package identity changed: {name}')
        if package['oracle'] != {'type': 'act4_tohost', 'address': item['tohost'],
                                 'pass_value': 1, 'failure_rule': 'odd value greater than 1'}:
            raise RuntimeError(f'ACT completion oracle changed: {name}')
        memory = initial_memory(package, supported_isa={'rv32i', 'rv32im'})
        if max(memory) + 1 > manifest['memory_bytes'] or item['tohost'] + 8 > manifest['memory_bytes']:
            raise RuntimeError(f'ACT image exceeds private memory: {name}')
        image = ''.join(
            f"{int.from_bytes(bytes(memory.get(address + lane, 0) for lane in range(4)), 'little'):08x}\n"
            for address in range(0, manifest['memory_bytes'], 4)
        ).encode()
        if sha(image) != item['image_sha256']:
            raise RuntimeError(f'ACT image changed: {name}')
        reference = REFERENCE_DIR / name
        signature = reference.with_suffix('.sig')
        results = reference.with_suffix('.results')
        log = reference.with_suffix('.sig.log')
        for path, key in ((signature, 'sail_signature_sha256'),
                          (results, 'assembly_results_sha256'),
                          (log, 'signature_log_sha256')):
            if sha(path.read_bytes()) != item[key]:
                raise RuntimeError(f'ACT reference artifact changed: {name}/{key}')
        match = re.search(r'begin_signature: (0x[0-9a-f]+)\nend_signature: (0x[0-9a-f]+)',
                          log.read_text())
        if not match or (int(match[1], 16), int(match[2], 16)) != (
                item['signature_start'], item['signature_end']):
            raise RuntimeError(f'ACT reference signature range changed: {name}')
        expected = [int(line, 16) for line in signature.read_text().splitlines()]
        assembled = [int(line[8:], 16) for line in results.read_text().splitlines()
                     if line.startswith('.word 0x')]
        if (expected != assembled or item['signature_start'] % 4 or
                item['signature_end'] != item['tohost'] or
                len(expected) != (item['signature_end'] - item['signature_start']) // 4):
            raise RuntimeError(f'ACT Sail and assembly signature disagree: {name}')
        cases[name] = {'package_sha256': sha(package_bytes), 'image': image,
                       'image_sha256': sha(image), 'tohost': item['tohost'],
                       'gate': item['gate'], 'loaded_high_address': max(memory) + 1,
                       'reference_words': expected, 'signature_start': item['signature_start'],
                       'signature_end': item['signature_end'],
                       'sail_signature_sha256': item['sail_signature_sha256']}
    return manifest, cases, top, cpp, baseline_tohost, files, includes


def observed_top(base: str, tohost: int, *, capture_jalr: bool = False,
                 wait_profile: str | None = None,
                 diagnose_fixed2: bool = False,
                 drain_tohost: bool = False,
                 capture_subword_loads: bool = False) -> str:
    from run_act4_cv32e40s_rtl import COHERENT_MEMORY
    mapped = map_private_top(base, COHERENT_MEMORY)
    if wait_profile is not None:
        mapped = delayed_top(mapped, wait_profile)
    top = passive.monitor_top(mapped, tohost)
    if capture_subword_loads:
        top = replace_once(top,
            'logic [4*cv32e40s_rvfi_pkg::NMEM-1:0] rvfi_mem_wmask_local;',
            'logic [4*cv32e40s_rvfi_pkg::NMEM-1:0] rvfi_mem_wmask_local;\n'
            '  logic [4*cv32e40s_rvfi_pkg::NMEM-1:0] rvfi_mem_rmask_local;\n'
            '  logic [32*cv32e40s_rvfi_pkg::NMEM-1:0] rvfi_mem_rdata_local;')
        top = replace_once(top,
            '.rvfi_mem_wmask          ( rvfi_mem_wmask_local ),',
            '.rvfi_mem_rmask          ( rvfi_mem_rmask_local ),\n'
            '         .rvfi_mem_rdata          ( rvfi_mem_rdata_local ),\n'
            '         .rvfi_mem_wmask          ( rvfi_mem_wmask_local ),')
        top = replace_once(top, '\nendmodule', '''
  always @(negedge clk) if (rst_n && rvfi_valid_mon) begin
    for (int slot = 0; slot < cv32e40s_rvfi_pkg::NMEM; slot++)
      if (rvfi_mem_rmask_local[slot*4 +: 4] != 0)
        $display("RETLOAD:%0d,%0d,%08x,%01x,%08x", rvfi_order_mon, slot,
          rvfi_mem_addr_local[slot*32 +: 32], rvfi_mem_rmask_local[slot*4 +: 4],
          rvfi_mem_rdata_local[slot*32 +: 32]);
  end
endmodule''')
    if capture_jalr:
        top = replace_once(top,
            'logic [31:0] rvfi_pc_mon, rvfi_insn_mon, rvfi_rd_wdata_mon;',
            'logic [31:0] rvfi_pc_mon, rvfi_insn_mon, rvfi_rd_wdata_mon;\n'
            '  logic [31:0] rvfi_pc_wdata_mon, rvfi_rs1_rdata_mon;')
        top = replace_once(top,
            '.rvfi_pc_rdata           ( rvfi_pc_mon ),',
            '.rvfi_pc_rdata           ( rvfi_pc_mon ),\n'
            '         .rvfi_pc_wdata           ( rvfi_pc_wdata_mon ),\n'
            '         .rvfi_rs1_rdata          ( rvfi_rs1_rdata_mon ),')
        top = replace_once(top,
            'rvfi_rd_addr_mon, rvfi_rd_wdata_mon, |rvfi_mem_wmask_local);',
            'rvfi_rd_addr_mon, rvfi_rd_wdata_mon, |rvfi_mem_wmask_local);\n'
            '    $display("RVFI_NEXT:%0d,%08x,%08x", rvfi_order_mon,\n'
            '      rvfi_pc_wdata_mon, rvfi_rs1_rdata_mon);')
    observer = r'''
  // Private edge receipt: each entry has request fields and coincident ACK/data.
  integer edge_tick = 0;
  bit dirty_words [0:131071];
  always @(posedge clk) begin
    edge_tick <= edge_tick + 1;
    if (rst_n && core_cyc && core_stb && core_ack) begin
      $display("CORE_EDGE:%0d,%0d,%08x,%01x,%08x,%08x", edge_tick,
        core_we, core_addr, core_sel, core_data_out, core_data_in);
      if (core_we) dirty_words[core_addr[18:2]] <= 1'b1;
    end
    if (rst_n && data_mem_cyc && data_mem_stb && data_mem_ack) begin
      $display("DATA_EDGE:%0d,%0d,%08x,%01x,%08x,%08x", edge_tick,
        data_mem_we, data_mem_addr, data_mem_sel, data_mem_data_out, data_mem_data_in);
      if (data_mem_we && data_mem_addr < 32'd524288)
        dirty_words[data_mem_addr[18:2]] <= 1'b1;
    end
  end
  always @(posedge final_dump) begin
    for (int word = 0; word < 131072; word++)
      if (dirty_words[word])
        $display("FINAL_WORD:%08x,%08x", word * 4, shared_words[word]);
  end
'''
    top = replace_once(top, '\nendmodule', observer + '\nendmodule')
    if diagnose_fixed2:
        if wait_profile != 'fixed2':
            raise ValueError('fixed2 timing diagnostic requires fixed2 wait profile')
        diagnostic = r'''
  always @(posedge clk) if (rst_n && wait_tick <= 48) begin
    $display("OBI_DIAG:%0d,%0d,%0d,%08x,%08x,%0d,%0d,%08x",
      wait_tick, core_cyc, core_ack, core_addr, core_data_in,
      ptop._core_ack, ptop.instr_rvalid_q, ptop.instr_rdata_q);
  end
  always @(negedge clk) if (rst_n && wait_tick <= 48 && rvfi_valid_mon) begin
    $display("TRAP_DIAG:%0d,%0d,%0d,%0d,%08x,%08x",
      wait_tick, rvfi_order_mon, rvfi_trap_local.exception,
      rvfi_trap_local.exception_cause, rvfi_pc_mon, rvfi_insn_mon);
  end
'''
        top = replace_once(top, '\nendmodule', diagnostic + '\nendmodule')
    if drain_tohost:
        top = terminal_top(top, wait_profile)
    return top


def parse_edge_records(stdout: str, *, require_both_ports: bool = True) -> dict:
    edges = {'core': [], 'data': []}
    final_words = []
    for line in stdout.splitlines():
        if line.startswith(('CORE_EDGE:', 'DATA_EDGE:')):
            label, values = line.split(':', 1)
            tick, write, address, mask, wdata, rdata = values.split(',')
            entry = {'tick': int(tick), 'write': int(write), 'address': int(address, 16),
                     'mask': int(mask, 16), 'wdata': int(wdata, 16), 'rdata': int(rdata, 16)}
            if entry['write'] not in (0, 1) or entry['mask'] > 15:
                raise RuntimeError('malformed bus edge')
            edges['core' if label == 'CORE_EDGE' else 'data'].append(entry)
        elif line.startswith('FINAL_WORD:'):
            address, value = line[11:].split(',')
            final_words.append({'address': int(address, 16), 'value': int(value, 16)})
    for name, records in edges.items():
        if ((require_both_ports and not records) or
                any(records[i]['tick'] > records[i + 1]['tick'] for i in range(len(records) - 1))):
            raise RuntimeError(f'missing or unordered {name} response edges')
    if len({item['address'] for item in final_words}) != len(final_words):
        raise RuntimeError('duplicate final memory word')
    return {'response_edges': edges, 'final_written_words': final_words}


def attach_jalr_target_records(stdout: str, retired: list[dict]) -> None:
    """Bind the private next-PC and rs1 records to every RVFI retirement."""
    rows = {}
    for line in stdout.splitlines():
        if not line.startswith('RVFI_NEXT:'):
            continue
        order, pc_wdata, rs1_rdata = line[10:].split(',')
        ordinal = int(order)
        if ordinal in rows:
            raise RuntimeError(f'duplicate RVFI next-PC record {ordinal}')
        rows[ordinal] = (pc_wdata, rs1_rdata)
    if len(rows) != len(retired):
        raise RuntimeError(f'RVFI next-PC record count {len(rows)} != {len(retired)} retirements')
    for entry in retired:
        try:
            entry['pc_wdata'], entry['rs1_rdata'] = rows[entry['order']]
        except KeyError as error:
            raise RuntimeError(f'missing RVFI next-PC record {entry["order"]}') from error


def compare_reference_image(image: bytes, edges: dict, start: int,
                            reference_words: list[int]) -> dict:
    """Check every read response and every Sail signature word, including unchanged ones."""
    words = [int(row, 16) for row in image.splitlines()]
    if len(words) != 131072 or start % 4 or start // 4 + len(reference_words) > len(words):
        raise ValueError('invalid ACT image or signature range')
    ordered = sorted(((edge['tick'], port, edge) for port in ('core', 'data')
                      for edge in edges[port]), key=lambda row: row[0])
    first_response_mismatch = None
    first_invalid = None
    cursor = 0
    while cursor < len(ordered):
        tick = ordered[cursor][0]
        group = []
        while cursor < len(ordered) and ordered[cursor][0] == tick:
            group.append(ordered[cursor])
            cursor += 1
        # Both ports sample the old word on this clock edge; writes commit at
        # the end of the edge in the private always_ff memory model.
        for _, port, edge in group:
            address = edge['address']
            kind = (classify_data_address(address, bool(edge['write'])) if port == 'data'
                    else 'ram' if 0 <= address < 524288 and not edge['write'] else 'invalid')
            if kind == 'invalid' and first_invalid is None:
                first_invalid = {'port': port, 'edge': edge}
            if kind == 'ram' and not edge['write']:
                expected = words[address // 4]
                if edge['rdata'] != expected and first_response_mismatch is None:
                    first_response_mismatch = {'port': port, 'edge': edge, 'expected': expected}
        for _, port, edge in group:
            if port != 'data' or not edge['write'] or classify_data_address(edge['address'], True) != 'ram':
                continue
            word = edge['address'] // 4
            for lane in range(4):
                if edge['mask'] & (1 << lane):
                    field = 0xFF << (8 * lane)
                    words[word] = (words[word] & ~field) | (edge['wdata'] & field)
    observed = words[start // 4:start // 4 + len(reference_words)]
    first_signature_mismatch = next((
        {'index': index, 'address': start + index * 4,
         'observed': actual, 'expected': expected}
        for index, (actual, expected) in enumerate(zip(observed, reference_words))
        if actual != expected), None)
    observed_bytes = ''.join(f'{word:08x}\n' for word in observed).encode()
    return {'signature_words': len(reference_words), 'observed_signature_sha256': sha(observed_bytes),
            'first_signature_mismatch': first_signature_mismatch,
            'first_response_mismatch': first_response_mismatch,
            'first_invalid': first_invalid,
            'core_response_edges': len(edges['core']), 'data_response_edges': len(edges['data'])}


def compare_retired_writes(edges: list[dict], retired: list[dict]) -> dict:
    """Compare the bus lanes with CV32E40S RVFI's unrotated store fields.

    The pinned LSU rotates wdata and shifts byte enables by addr[1:0],
    while RVFI records ex_mem_trans.wdata and an unshifted size mask. Split
    writes are left unsupported here until their two-edge pairing is proved.
    """
    writes = [edge for edge in edges if edge['write']]
    first = None
    for index in range(max(len(writes), len(retired))):
        edge = writes[index] if index < len(writes) else None
        retire = retired[index] if index < len(retired) else None
        actual = None if edge is None else (edge['address'], edge['mask'], edge['wdata'])
        expected = None
        if retire is not None:
            address = int(retire['address'], 16)
            mask = int(retire['mask'], 16)
            data = int(retire['value'], 16)
            lane = address & 3
            shifted_mask = mask << lane
            if shifted_mask > 15:
                first = {'index': index, 'edge': edge, 'retirement': retire,
                         'reason': 'split_store_pairing_unproved'}
                break
            shift = 8 * lane
            rotated = ((data << shift) | (data >> (32 - shift))) & 0xFFFFFFFF if shift else data
            expected = (address, shifted_mask, rotated)
        if actual != expected:
            first = {'index': index, 'edge': edge, 'retirement': retire,
                     'normalized_retirement': expected}
            break
    return {'bus_write_count': len(writes), 'retired_write_count': len(retired),
            'first_mismatch': first}


def compare_retired_control_flow(retired: list[dict]) -> dict:
    """Check the BEQ/JAL targets exposed by the pinned passive RVFI fields.

    JALR's destination is checked only in the opt-in receipt that captures
    its base-register value and RVFI pc_wdata. Earlier receipts stay limited
    to the architectural link value.
    """
    counts = {'beq_taken_forward': 0, 'beq_taken_backward': 0,
              'beq_not_taken': 0, 'beq_ambiguous': 0, 'jal_forward': 0,
              'jal_backward': 0, 'jalr_seen': 0, 'jalr_links_checked': 0,
              'jalr_targets_checked': 0,
              'unpaired': 0, 'trapped': 0}
    first_mismatch = None

    def signed(value: int, bits: int) -> int:
        return value - (1 << bits) if value & (1 << (bits - 1)) else value

    for index, entry in enumerate(retired):
        insn = int(entry['insn'], 16)
        opcode = insn & 0x7F
        funct3 = (insn >> 12) & 7
        kind = 'beq' if opcode == 0x63 and funct3 == 0 else (
            'jal' if opcode == 0x6F else 'jalr' if opcode == 0x67 and funct3 == 0 else None)
        if kind is None:
            continue
        if entry['trap']:
            counts['trapped'] += 1
            if first_mismatch is None:
                first_mismatch = {'index': index, 'kind': 'trapped_control_transfer'}
            continue
        pc = int(entry['pc'], 16)
        if kind == 'jalr':
            counts['jalr_seen'] += 1
            if entry['rd']:
                counts['jalr_links_checked'] += 1
                expected_link = (pc + 4) & 0xFFFFFFFF
                if int(entry['value'], 16) != expected_link and first_mismatch is None:
                    first_mismatch = {'index': index, 'kind': 'jalr_link',
                                      'pc': pc, 'observed': int(entry['value'], 16),
                                      'expected': expected_link}
            has_base = 'rs1_rdata' in entry
            has_next = 'pc_wdata' in entry
            if has_base != has_next and first_mismatch is None:
                first_mismatch = {'index': index, 'kind': 'partial_jalr_target_record'}
            if has_base and has_next:
                counts['jalr_targets_checked'] += 1
                immediate = signed((insn >> 20) & 0xFFF, 12)
                target = (int(entry['rs1_rdata'], 16) + immediate) & 0xFFFFFFFE
                recorded = int(entry['pc_wdata'], 16)
                following = (int(retired[index + 1]['pc'], 16)
                             if index + 1 < len(retired) else None)
                if (recorded != target or following != target) and first_mismatch is None:
                    first_mismatch = {'index': index, 'kind': 'jalr_destination',
                                      'pc': pc, 'recorded': recorded,
                                      'following': following, 'target': target}
            continue
        if index + 1 == len(retired):
            counts['unpaired'] += 1
            if first_mismatch is None:
                first_mismatch = {'index': index, 'kind': 'unpaired_control_transfer'}
            continue
        next_pc = int(retired[index + 1]['pc'], 16)
        sequential = (pc + 4) & 0xFFFFFFFF
        if kind == 'beq':
            immediate = (((insn >> 31) & 1) << 12 | ((insn >> 7) & 1) << 11 |
                         ((insn >> 25) & 0x3F) << 5 | ((insn >> 8) & 0xF) << 1)
            offset = signed(immediate, 13)
            target = (pc + offset) & 0xFFFFFFFF
            if next_pc == target == sequential:
                counts['beq_ambiguous'] += 1
            elif next_pc == target:
                counts['beq_taken_forward' if offset > 0 else 'beq_taken_backward'] += 1
            elif next_pc == sequential:
                counts['beq_not_taken'] += 1
            elif first_mismatch is None:
                first_mismatch = {'index': index, 'kind': 'beq_destination', 'pc': pc,
                                  'observed': next_pc, 'target': target,
                                  'sequential': sequential}
        else:
            immediate = (((insn >> 31) & 1) << 20 | ((insn >> 12) & 0xFF) << 12 |
                         ((insn >> 20) & 1) << 11 | ((insn >> 21) & 0x3FF) << 1)
            offset = signed(immediate, 21)
            target = (pc + offset) & 0xFFFFFFFF
            if next_pc == target:
                counts['jal_forward' if offset > 0 else 'jal_backward'] += 1
            elif first_mismatch is None:
                first_mismatch = {'index': index, 'kind': 'jal_destination', 'pc': pc,
                                  'observed': next_pc, 'target': target}
    return {'counts': counts, 'first_mismatch': first_mismatch,
            'jalr_target': ('checked' if counts['jalr_targets_checked'] == counts['jalr_seen']
                            and counts['jalr_seen'] else 'unproved_without_rs1_or_pc_wdata')}


def run_case(bench: Path, name: str, output: Path,
             wait_profile: str | None = None,
             diagnose_fixed2: bool = False,
             fix_obi_parity: bool = False,
             drain_tohost: bool = False,
             subword_loads: bool = False) -> int:
    if output.exists() or output.with_suffix('.stdout.gz').exists():
        raise RuntimeError('refusing to overwrite ACT evidence')
    if diagnose_fixed2 and (name != 'I-sw-00' or wait_profile != 'fixed2'):
        raise ValueError('fixed2 diagnostic is restricted to I-sw-00/fixed2')
    if fix_obi_parity and (name != 'I-sw-00' or wait_profile not in WAIT_PROFILES or diagnose_fixed2):
        raise ValueError('OBI parity control is restricted to delayed I-sw-00')
    if drain_tohost and (name != 'I-sw-00' or wait_profile not in WAIT_PROFILES or
                         not fix_obi_parity or diagnose_fixed2):
        raise ValueError('terminal drain requires a delayed I-sw parity control')
    manifest, cases, base_top, base_cpp, baseline_tohost, files, includes = preflight(
        bench, subword_loads=subword_loads)
    if name not in cases:
        raise ValueError(f'unlisted ACT case: {name}')
    if subword_loads and name not in {'I-lb-00', 'I-lbu-00', 'I-lh-00', 'I-lhu-00'}:
        raise ValueError('subword extension selects only four load packages')
    item = cases[name]
    gate = passive.gate_resources()
    report = {'schema': 'p1c-cv32e40s-act-breadth-run/v1', 'case': name,
              'gate': item['gate'], 'status': 'unavailable', 'qualified': False,
              'wait_profile': wait_profile or 'legacy_zero_delay',
              'diagnose_fixed2': diagnose_fixed2,
              'private_obi_parity_control': fix_obi_parity,
              'drain_tohost': drain_tohost,
              'manifest_sha256': sha(MANIFEST.read_bytes()), 'package_sha256': item['package_sha256'],
              'subword_manifest_sha256': SUBWORD_SHA256 if subword_loads else None,
              'image_sha256': item['image_sha256'], 'loaded_high_address': item['loaded_high_address'],
              'tohost_address': item['tohost'], 'source_pins': passive.prior.PINS,
              'sail_signature_sha256': item['sail_signature_sha256'],
              'signature_range': [item['signature_start'], item['signature_end']],
              'resource_gate': gate, 'commands': []}
    top = observed_top(base_top, item['tohost'], capture_jalr=name == 'I-jalr-00',
                       wait_profile=wait_profile, diagnose_fixed2=diagnose_fixed2,
                       drain_tohost=drain_tohost,
                       capture_subword_loads=subword_loads)
    cpp = replace_once(base_cpp, f'top.addr == {baseline_tohost}',
                       f'top.addr == {item["tohost"]}')
    cpp = passive.monitor_cpp_after_tohost(cpp, item['tohost'])
    if drain_tohost:
        cpp = terminal_cpp(cpp)
    report.update(private_top_sha256=sha(top.encode()), private_cpp_sha256=sha(cpp.encode()))
    raw_stdout = ''
    with tempfile.TemporaryDirectory(prefix=f'p1c-act-{name}-') as temporary:
        work = Path(temporary)
        shutil.copytree(passive.prior.INTERNAL, work / 'internal')
        (work / 'internal/memory.hex').write_bytes(item['image'])
        (work / 'internal/verification_top.sv').write_text(top)
        (work / 'internal/soc_main.cpp').write_text(cpp)
        wrapper = work / 'cv32e40s.sv'
        wrapper_bytes = passive.prior.git(bench, 'show',
                            f'{manifest["rv_bench_revision"]}:{passive.prior.OLD_PATH}')
        if fix_obi_parity:
            wrapper_bytes = corrected_private_wrapper(wrapper_bytes)
        report['private_wrapper_sha256'] = sha(wrapper_bytes)
        wrapper.write_bytes(wrapper_bytes)
        module = types.ModuleType('core')
        module.__path__ = [str(bench / 'tools/wrappers/core')]
        module.BUILD_DIR = str(work / 'build')
        module.INTERNAL_DIR = str(work / 'internal')
        sys.modules['core'] = module
        sys.path.insert(0, str(bench / 'tools/wrappers'))
        from core import hdl_process
        original = hdl_process._run_capture

        def recorded(argv, cwd, env=None, timeout=None):
            if timeout != 120:
                raise RuntimeError('ACT command timeout changed')
            passive.gate_resources()
            started = time.monotonic()
            result = original(argv, cwd, env=env, timeout=timeout)
            report['commands'].append({'argv': [str(arg) for arg in argv], 'cwd': str(cwd),
                                       'timeout_seconds': timeout, 'returncode': result.returncode,
                                       'elapsed_seconds': round(time.monotonic() - started, 3),
                                       'child_peak_rss_kib': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                                       'stdout_sha256': sha(result.stdout.encode()),
                                       'stderr_sha256': sha(result.stderr.encode()),
                                       'stderr_tail': result.stderr[-1000:]})
            nonlocal raw_stdout
            if len(report['commands']) == 2:
                raw_stdout = result.stdout
            return result

        hdl_process._run_capture = recorded
        hdl_process.EXPECTED_SIGNATURE = (item['tohost'], 1)
        try:
            outcome = hdl_process.validate_wrapper_simulation(
                'cv32e40s', files, includes, wrapper_path=wrapper, config_path=passive.prior.CONFIG,
                second_memory=True, build_dir=work / 'build',
                simulation_cycles=160 if diagnose_fixed2 else manifest['half_cycle_limit'],
                trace_all_transactions=True, timeout=120, memory_file=work / 'internal/memory.hex')
            report.update(validator_status=outcome['status'], validator_stage=outcome['stage'],
                          validator_reason=outcome['reason'][:1000])
            if len(report['commands']) == 2 and all(entry['returncode'] == 0 for entry in report['commands']):
                report.update(passive.parse_retire(raw_stdout))
                if drain_tohost:
                    report['terminal_drain'] = {
                        'retired_marker_count': raw_stdout.count('TOHOST_RVFI_DRAIN:'),
                        'timeout_marker_count': raw_stdout.count('TOHOST_RVFI_DRAIN_TIMEOUT:')}
                if name == 'I-jalr-00':
                    attach_jalr_target_records(raw_stdout, report['retired'])
                report.update(parse_edge_records(
                    raw_stdout, require_both_ports=outcome['status'] == 'pass'))
                if subword_loads:
                    report['subword_loads'] = compare_subword_loads(
                        report['retired'], parse_retload(raw_stdout),
                        report['response_edges']['data'])
                if wait_profile is not None:
                    report['wait_schedule'] = verify_wait_samples(
                        parse_wait_samples(raw_stdout), wait_profile)
                report['terminal_bus'] = passive.prior.parse_run(raw_stdout)['final_state']
                report['memory_map'] = 'act_ram_exact_printer'
                report['memory_replay'] = replay_data_writes(
                    item['image'], report['response_edges']['data'], report['final_written_words'])
                report['reference_image_comparison'] = compare_reference_image(
                    item['image'], report['response_edges'], item['signature_start'],
                    item['reference_words'])
                report['retired_write_comparison'] = compare_retired_writes(
                    report['response_edges']['data'], report['retired_mem_writes'])
                if item['gate'] == 'T06':
                    report['retired_control_flow'] = compare_retired_control_flow(report['retired'])
                report['architectural_gpr_32'] = {
                    index: f'{int(raw, 16) & 0xFFFFFFFF:08x}'
                    for index, raw in report['terminal_bound_snapshot']['gpr'].items()}
                report['status'] = (
                    'captured_completion' if outcome['status'] == 'pass' and
                    report['terminal_bound_snapshot']['tohost_word'].lower() == '00000001' and
                    report['memory_replay']['first_invalid'] is None and
                    report['memory_replay']['first_final_mismatch'] is None and
                    all(report['reference_image_comparison'][key] is None for key in
                        ('first_signature_mismatch', 'first_response_mismatch', 'first_invalid')) and
                    report['retired_write_comparison']['first_mismatch'] is None and
                    (not drain_tohost or report['terminal_drain'] == {
                        'retired_marker_count': 1, 'timeout_marker_count': 0}) and
                    (not subword_loads or report['subword_loads']['first_mismatch'] is None) and
                    (wait_profile is None or report['wait_schedule']['first_mismatch'] is None) and
                    (item['gate'] != 'T06' or report['retired_control_flow']['first_mismatch'] is None)
                    else 'captured_nonpass')
            else:
                report['reason'] = 'compile or run unavailable'
        except Exception as error:
            report['status'] = 'capture_error'
            report['reason'] = f'{type(error).__name__}: {error}'
        report['stdout_sha256'] = sha(raw_stdout.encode())
        report['scratch_bytes'] = sum(path.stat().st_size for path in work.rglob('*') if path.is_file())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(gzip.compress((json.dumps(report, sort_keys=True) + '\n').encode(), mtime=0))
    output.with_suffix('.stdout.gz').write_bytes(gzip.compress(raw_stdout.encode(), mtime=0))
    return 0 if report['status'] == 'captured_completion' else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bench-root', type=Path, required=True)
    parser.add_argument('--case')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--wait-profile', choices=WAIT_PROFILES)
    parser.add_argument('--diagnose-fixed2', action='store_true')
    parser.add_argument('--fix-obi-parity', action='store_true')
    parser.add_argument('--drain-tohost', action='store_true')
    parser.add_argument('--subword-loads', action='store_true')
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    if args.preflight:
        if (args.case or args.output or args.wait_profile or args.diagnose_fixed2 or
                args.fix_obi_parity or args.drain_tohost):
            parser.error('--preflight takes no case or output')
        manifest, cases, *_ = preflight(args.bench_root.resolve(),
                                        subword_loads=args.subword_loads)
        print(json.dumps({'status': 'source_pinned', 'cases': list(cases),
                          'manifest_sha256': sha(MANIFEST.read_bytes()),
                          'subword_manifest_sha256': SUBWORD_SHA256 if args.subword_loads else None}))
        return 0
    if not args.case or not args.output:
        parser.error('--case and --output are required for a run')
    return run_case(args.bench_root.resolve(), args.case, args.output.resolve(),
                    wait_profile=args.wait_profile,
                    diagnose_fixed2=args.diagnose_fixed2,
                    fix_obi_parity=args.fix_obi_parity,
                    drain_tohost=args.drain_tohost,
                    subword_loads=args.subword_loads)


if __name__ == '__main__':
    raise SystemExit(main())
