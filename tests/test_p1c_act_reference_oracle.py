"""Pure independent Sail signature and response replay for the pinned I-sw run."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_cv32e40s_act_breadth as breadth
from p1c_act_execution_oracle_audit import selected_signature_write_bytes


def test_t06_retired_beq_jal_destinations_and_jalr_link_fail_closed():
    # These fixed instruction words encode BEQ +8, BEQ -4, JAL +8,
    # JALR x1, x0, 0. The latter target cannot be derived from this RVFI log.
    def row(pc, insn, rd=0, value=0):
        return {'pc': f'{pc:08x}', 'insn': f'{insn:08x}', 'trap': 0,
                'rd': rd, 'value': f'{value:08x}'}

    retired = [row(0x100, 0x00000463), row(0x108, 0xfe000ee3),
               row(0x10c, 0x0080006f), row(0x114, 0x000000e7, 1, 0x118),
               row(0x400, 0xfe000ee3), row(0x3fc, 0x00000013)]
    checked = breadth.compare_retired_control_flow(retired)
    assert checked['first_mismatch'] is None
    assert checked['counts']['beq_taken_forward'] == 1
    assert checked['counts']['beq_taken_backward'] == 1
    assert checked['counts']['beq_not_taken'] == 1
    assert checked['counts']['jal_forward'] == 1
    assert checked['counts']['jalr_seen'] == checked['counts']['jalr_links_checked'] == 1
    assert checked['jalr_target'] == 'unproved_without_rs1_or_pc_wdata'

    bad_target = copy.deepcopy(retired)
    bad_target[2]['pc'] = '00000110'
    assert breadth.compare_retired_control_flow(bad_target)['first_mismatch']['kind'] == 'beq_destination'
    bad_jump = copy.deepcopy(retired)
    bad_jump[3]['pc'] = '00000118'
    assert breadth.compare_retired_control_flow(bad_jump)['first_mismatch']['kind'] == 'jal_destination'
    bad_link = copy.deepcopy(retired)
    bad_link[3]['value'] = '00000119'
    assert breadth.compare_retired_control_flow(bad_link)['first_mismatch']['kind'] == 'jalr_link'
    assert breadth.compare_retired_control_flow([row(0x100, 0x0080006f)])[
        'first_mismatch']['kind'] == 'unpaired_control_transfer'

    with_target = copy.deepcopy(retired)
    with_target[3]['rs1_rdata'] = '00000400'
    with_target[3]['pc_wdata'] = '00000400'
    checked_target = breadth.compare_retired_control_flow(with_target)
    assert checked_target['first_mismatch'] is None
    assert checked_target['counts']['jalr_targets_checked'] == 1
    assert checked_target['jalr_target'] == 'checked'
    changed_base = copy.deepcopy(with_target)
    changed_base[3]['rs1_rdata'] = '00000404'
    assert breadth.compare_retired_control_flow(changed_base)['first_mismatch']['kind'] == 'jalr_destination'
    changed_next = copy.deepcopy(with_target)
    changed_next[3]['pc_wdata'] = '00000404'
    assert breadth.compare_retired_control_flow(changed_next)['first_mismatch']['kind'] == 'jalr_destination'


def test_t06_private_next_pc_records_bind_unique_retirement_order():
    rows = [{'order': 1}, {'order': 2}]
    breadth.attach_jalr_target_records(
        'RVFI_NEXT:1,00000100,00000200\nRVFI_NEXT:2,00000300,00000400\n', rows)
    assert rows == [{'order': 1, 'pc_wdata': '00000100', 'rs1_rdata': '00000200'},
                    {'order': 2, 'pc_wdata': '00000300', 'rs1_rdata': '00000400'}]
    with pytest.raises(RuntimeError, match='duplicate'):
        breadth.attach_jalr_target_records(
            'RVFI_NEXT:1,00000100,00000200\nRVFI_NEXT:1,00000100,00000200\n',
            [{'order': 1}])
    with pytest.raises(RuntimeError, match='count'):
        breadth.attach_jalr_target_records('RVFI_NEXT:1,00000100,00000200\n',
                                           [{'order': 1}, {'order': 2}])


def test_i_sw_saved_response_and_full_sail_signature_with_mutants():
    package_path = breadth.PACKAGE_ROOT / 'I-sw-00.json'
    reference_path = breadth.REFERENCE_DIR / 'I-sw-00.sig'
    if not package_path.is_file() or not reference_path.is_file():
        pytest.skip('pinned external ACT package/reference is unavailable')
    path = ROOT / 'docs/p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        '9bb440c9eabddebbb44e0deac097a750d62ef05ba75b8a1865ac6e8957014324')
    saved = json.loads(gzip.decompress(path.read_bytes()))
    manifest = json.loads(breadth.MANIFEST.read_text())
    item = manifest['cases']['I-sw-00']
    assert hashlib.sha256(package_path.read_bytes()).hexdigest() == item['package_sha256']
    assert hashlib.sha256(reference_path.read_bytes()).hexdigest() == item['sail_signature_sha256']
    sys.path.insert(0, str(breadth.TESTS))
    from riscv_test_runner.core.package import initial_memory
    memory = initial_memory(json.loads(package_path.read_text()), supported_isa={'rv32i', 'rv32im'})
    image = ''.join(
        f"{int.from_bytes(bytes(memory.get(address + lane, 0) for lane in range(4)), 'little'):08x}\n"
        for address in range(0, 524288, 4)).encode()
    assert hashlib.sha256(image).hexdigest() == item['image_sha256']
    expected = [int(line, 16) for line in reference_path.read_text().splitlines()]
    comparison = breadth.compare_reference_image(
        image, saved['response_edges'], item['signature_start'], expected)
    assert comparison['signature_words'] == 15220
    assert comparison['observed_signature_sha256'] == item['sail_signature_sha256']
    assert all(comparison[key] is None for key in
               ('first_signature_mismatch', 'first_response_mismatch', 'first_invalid'))
    assert breadth.compare_retired_writes(
        saved['response_edges']['data'], saved['retired_mem_writes'])['first_mismatch'] is None

    # The ACT final image already contains Sail's signature. Compare actual
    # ACKed write lanes to Sail values so an execution-free run cannot pass.
    initial = [int(row, 16) for row in image.splitlines()][item['signature_start'] // 4:
                item['signature_end'] // 4]
    assert initial == expected
    writes = selected_signature_write_bytes(
        saved['response_edges']['data'], item['signature_start'], expected)
    assert writes == {'selected_write_bytes': 388, 'touched_signature_words': 97,
                      'first_mismatch': None}
    changed_write = copy.deepcopy(saved['response_edges']['data'])
    next(edge for edge in changed_write if edge['write'] and
         item['signature_start'] <= edge['address'] < item['signature_end'])['wdata'] ^= 1
    assert selected_signature_write_bytes(changed_write, item['signature_start'], expected)[
        'first_mismatch'] is not None
    assert selected_signature_write_bytes([], item['signature_start'], expected)[
        'selected_write_bytes'] == 0

    changed = copy.deepcopy(saved['response_edges'])
    write = next(edge for edge in reversed(changed['data'])
                 if edge['write'] and item['signature_start'] <= edge['address'] < item['signature_end'])
    write['wdata'] ^= 1
    assert breadth.compare_reference_image(
        image, changed, item['signature_start'], expected)['first_signature_mismatch'] is not None
    changed = copy.deepcopy(saved['response_edges'])
    next(edge for edge in changed['data'] if not edge['write'])['rdata'] ^= 1
    assert breadth.compare_reference_image(
        image, changed, item['signature_start'], expected)['first_response_mismatch'] is not None


def test_i_sb_retired_byte_stores_use_unrotated_rvfi_representation():
    lsu = breadth.CORE / 'rtl/cv32e40s_load_store_unit.sv'
    assert hashlib.sha256(lsu.read_bytes()).hexdigest() == (
        'b9d9868cf3c6ad2dc009a43595bbd4dc315675414eb9cc273f44d84d6a83ff81')
    path = ROOT / 'docs/p1c-act-I-sb-00-corrected-map-2026-12-13.json.gz'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        '7b78be18a9edd5ae4bde509c290c863d0d5e1ca60e90bdbace44562d9fd0bb8d')
    saved = json.loads(gzip.decompress(path.read_bytes()))
    assert saved['status'] == 'captured_nonpass'
    assert saved['retired_write_comparison']['first_mismatch']['index'] == 101
    comparison = breadth.compare_retired_writes(
        saved['response_edges']['data'], saved['retired_mem_writes'])
    assert comparison == {'bus_write_count': 170, 'retired_write_count': 170,
                          'first_mismatch': None}
    assert saved['reference_image_comparison']['first_signature_mismatch'] is None
    assert saved['reference_image_comparison']['first_response_mismatch'] is None
    assert saved['memory_replay']['first_final_mismatch'] is None
    assert saved['terminal_bound_snapshot']['tohost_word'] == '00000001'
    changed = copy.deepcopy(saved['response_edges']['data'])
    next(edge for edge in changed if edge['address'] == 0xBA2D and edge['write'])['mask'] = 1
    assert breadth.compare_retired_writes(changed, saved['retired_mem_writes'])['first_mismatch']['index'] == 101
