"""Replay the immutable first T01 reset trace with RVFI epochs separated."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import cv32e40s_act_breadth as breadth


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/p1c-cv32-t01-reset-first-2026-12-13.json.gz'
STDOUT = ROOT / 'docs/p1c-cv32-t01-reset-first-2026-12-13.stdout.gz'
BASELINE = ROOT / 'docs/p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz'
PINS = {
    REPORT: '185500c3916fc9c48518ac785aad97bb0de23258b7dea3ef0424f2655b7c4af6',
    STDOUT: '6ddb149e44f5741ad67d851adf4db0da4b959155ecda01c3e9d091f6b6a09fba',
    BASELINE: '9bb440c9eabddebbb44e0deac097a750d62ef05ba75b8a1865ac6e8957014324',
}
CORE = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/cv32e40s')
RESET_SOURCE_PINS = {
    ROOT / 'scripts/qualification/support/act_memory_map.py': '86a2b6105363352b4c7831dbe0af5a7a08c008f4845d8f0b3717f77faa318806',
    CORE / 'rtl/include/cv32e40s_pkg.sv': '9c27b0a2f951304db1ddc6601b7055a58bfcb3cf9e94def626d1ee3278e78262',
    CORE / 'rtl/cv32e40s_cs_registers.sv': 'c6986ce0b9830646df51a8a23f6e151f8d73cb85c037e935236448fba8494175',
    CORE / 'rtl/cv32e40s_csr.sv': 'ff037fd54e4ce4460acbacf19d5dbace3eceace0e118f294eab99de0b157166b',
}


def _epoch_wb_edges(raw: str) -> dict:
    """Count WB requests ACKed on each clock edge, independently of the breadth parser.

    The pinned private map drives ACK combinationally from the selected request,
    so each logged CYC/STB/ACK edge is one accepted and completed WB transfer.
    The pending internal CORE response at reset assertion is classified apart.
    """
    epoch = 'initial_reset'
    rows = {name: {'core': [], 'data': []} for name in
            ('initial_reset', 'pre_reset', 'held_reset', 'post_reset')}
    for line in raw.splitlines():
        if line == 'RESET_MARK:10,1':
            epoch = 'pre_reset'
        elif line == 'RESET_MARK:41,0':
            epoch = 'held_reset'
        elif line == 'RESET_MARK:53,1':
            epoch = 'post_reset'
        elif line.startswith(('CORE_EDGE:', 'DATA_EDGE:')):
            port = 'core' if line.startswith('CORE_EDGE:') else 'data'
            fields = line.split(':', 1)[1].split(',')
            if len(fields) != 6:
                raise ValueError('malformed WB edge')
            tick = int(fields[0])
            if rows[epoch][port] and tick <= rows[epoch][port][-1]:
                raise ValueError('duplicate or out-of-order WB ACK edge')
            rows[epoch][port].append(tick)
    if any(rows[name][port] for name in ('initial_reset', 'held_reset') for port in ('core', 'data')):
        raise ValueError('WB transfer during reset')
    if (len(rows['pre_reset']['core']) != 11 or rows['pre_reset']['data'] or
        len(rows['post_reset']['core']) != 2229 or len(rows['post_reset']['data']) != 531 or
        rows['pre_reset']['core'][-1] != 19 or rows['post_reset']['core'][0] != 27):
        raise ValueError('reset epoch WB edge count or boundary changed')
    return {name: {port: {'accepted': len(rows[name][port]), 'completed': len(rows[name][port]),
                          'first_tick': rows[name][port][0] if rows[name][port] else None,
                          'last_tick': rows[name][port][-1] if rows[name][port] else None}
                   for port in ('core', 'data')} for name in rows}


def _first_difference(left: list, right: list) -> dict | None:
    for index in range(max(len(left), len(right))):
        before = left[index] if index < len(left) else None
        after = right[index] if index < len(right) else None
        if before != after:
            return {'index': index, 'cold': before, 'restart': after}
    return None


def analyze(raw: str, report: dict, baseline: dict, image: bytes, signature_start: int,
            reference_words: list[int]) -> dict:
    lines = raw.splitlines()
    marks = [(index, line) for index, line in enumerate(lines) if line.startswith('RESET_MARK:')]
    if [line for _, line in marks] != ['RESET_MARK:10,1', 'RESET_MARK:41,0', 'RESET_MARK:53,1']:
        raise ValueError('reset epoch markers changed')
    samples = [(index, line) for index, line in enumerate(lines) if line.startswith('RESET_SAMPLE:')]
    if (len(samples) != 10 or any(index > marks[2][0] for index, _ in samples) or
        [line.split(':', 1)[1].split(',')[0] for _, line in samples] !=
            ['0', '1', '2', '3', '20', '21', '22', '23', '24', '25'] or
        any(line.split(',')[1:] != ['0'] * 6 for _, line in samples)):
        raise ValueError('reset clock sampling changed')
    if any(line.startswith(('RESET_WRITE:', 'RESET_DATA_ACCEPT:')) for line in lines):
        raise ValueError('DATA write or accept during reset')
    responses = [index for index, line in enumerate(lines) if line.startswith('RESET_RESPONSE:')]
    if (len(responses) != 1 or lines[responses[0]] != 'RESET_RESPONSE:1,0' or
        not marks[1][0] < responses[0] < samples[4][0]):
        raise ValueError('unexpected response after reset edge')
    post = '\n'.join(lines[marks[2][0] + 1:]) + '\n'
    retired = breadth.passive.parse_retire(post)
    edges = breadth.parse_edge_records(raw)
    wb_epochs = _epoch_wb_edges(raw)
    if (len(edges['response_edges']['core']) != 2240 or
        len(edges['response_edges']['data']) != 531):
        raise ValueError('independent WB edge parser disagreement')
    printer_lines = [line for line in lines if line.startswith('PRINTER_BYTE:')]
    printer_bytes = []
    for index, line in enumerate(printer_lines):
        observed_index, byte = line[13:].split(',')
        if int(observed_index) != index:
            raise ValueError('printer byte index gap')
        printer_bytes.append(int(byte, 16))
    printer_counts = [line for line in lines if line.startswith('PRINTER_COUNT:')]
    accepted_printer = [edge['wdata'] & 0xFF for edge in edges['response_edges']['data']
                        if edge['write'] and edge['address'] == 0x10000000]
    if (len(printer_counts) != 1 or int(printer_counts[0][14:]) != len(printer_bytes) or
        printer_bytes != accepted_printer):
        raise ValueError('printer response disagrees with accepted writes')
    pre_core = [edge for edge in edges['response_edges']['core'] if edge['tick'] <= 19]
    post_core = [edge for edge in edges['response_edges']['core'] if edge['tick'] >= 27]
    if not pre_core or not post_core or post_core[0]['address'] != 0:
        raise ValueError('missing initial fetch or restart at base zero')
    if any(edge['tick'] <= 26 for edge in edges['response_edges']['data']):
        raise ValueError('DATA access before completed reset epoch')
    memory = breadth.replay_data_writes(image, edges['response_edges']['data'], edges['final_written_words'])
    sail = breadth.compare_reference_image(image, edges['response_edges'], signature_start, reference_words)
    retired_writes = breadth.compare_retired_writes(edges['response_edges']['data'], retired['retired_mem_writes'])
    if (memory['first_invalid'] or memory['first_final_mismatch'] or
        any(sail[key] is not None for key in ('first_signature_mismatch', 'first_response_mismatch', 'first_invalid')) or
        retired_writes['first_mismatch']):
        raise ValueError('post-reset response, Sail signature or final RAM replay failed')
    cold = baseline['retired']
    restart = retired['retired']
    if cold[0]['trap'] != 1 or cold[0]['pc'] != '00000000' or restart[0]['order'] != 1:
        raise ValueError('cold-start trap or RVFI restart shape changed')
    comparable = lambda row: (row['pc'], row['insn'], row['trap'], row['rd'], row['value'], row['mem_write'])
    first_arch = _first_difference([comparable(row) for row in cold[1:]],
                                   [comparable(row) for row in restart])
    arch_differences = [(index, before['pc'], before['insn'], before['value'], after['value'])
                        for index, (before, after) in enumerate(zip(cold[1:], restart))
                        if comparable(before) != comparable(after)]
    if len(cold) - 1 != len(restart) or arch_differences != [
        (35, '0003b124', '30502473', '00000000', '00000001'),
        (37, '0003b12c', '00347393', '00000000', '00000001'),
        (1390, '00001640', '24832483', '00000000', '00000001'),
    ]:
        raise ValueError('post-reset architectural oracle changed')
    bus_fields = lambda rows: [(row['write'], row['address'], row['mask'], row['wdata'], row['rdata'])
                               for row in rows]
    first_data = _first_difference(bus_fields(baseline['response_edges']['data']),
                                   bus_fields(edges['response_edges']['data']))
    meaningful = lambda row: (row['write'], row['address'], row['mask'],
                              row['wdata'] if row['write'] else None,
                              row['rdata'] if not row['write'] else None)
    expected_data = baseline['response_edges']['data']
    observed_data = edges['response_edges']['data']
    data_differences = [(index, meaningful(before), meaningful(after))
                        for index, (before, after) in enumerate(zip(expected_data, observed_data))
                        if meaningful(before) != meaningful(after)]
    if len(expected_data) != len(observed_data) or data_differences != [
        (2, (1, 0x8358, 15, 0, None), (1, 0x8358, 15, 1, None)),
        (420, (0, 0x8358, 15, None, 0), (0, 0x8358, 15, None, 1)),
    ]:
        raise ValueError('post-reset DATA oracle changed')
    cold_words = {row['address']: row['value'] for row in baseline['final_written_words']}
    restart_words = {row['address']: row['value'] for row in edges['final_written_words']}
    final_ram_difference = [(address, cold_words.get(address), restart_words.get(address))
                            for address in sorted(cold_words.keys() | restart_words.keys())
                            if cold_words.get(address) != restart_words.get(address)]
    if final_ram_difference != [(0x8358, 0, 1)]:
        raise ValueError('post-reset final RAM oracle changed')
    gpr = {str(index): f'{int(value, 16) & 0xFFFFFFFF:08x}'
           for index, value in retired['terminal_bound_snapshot']['gpr'].items()}
    return {
        'classification': 'restart_completed_with_cold_reference_drift',
        'original_report_status': report['status'],
        'original_parser_failure': report.get('reason'),
        'validator_status': report['validator_status'],
        'pre_reset_retirement_count': sum(marks[1][0] > index for index, line in enumerate(lines)
                                          if line.startswith('RETIRE:')),
        'post_reset_retirement_count': len(restart),
        'reset_clock_samples': len(samples), 'transition_response_count': len(responses),
        'pre_reset_core_accepts': len(pre_core), 'post_reset_core_accepts': len(post_core),
        'post_reset_data_accepts': len(edges['response_edges']['data']),
        'wb_epoch_accept_completion': wb_epochs,
        'reset_specific_mtvec_mode': 1,
        'reset_specific_arch_differences': arch_differences,
        'reset_specific_data_differences': data_differences,
        'first_aligned_architectural_difference': first_arch,
        'first_data_edge_difference': first_data,
        'final_ram_differences': final_ram_difference,
        'terminal_gpr_low32_matches_cold': gpr == baseline['architectural_gpr_32'],
        'terminal_tohost': retired['terminal_bound_snapshot']['tohost_word'],
        'sail_signature_sha256': sail['observed_signature_sha256'],
        'sail_signature_words': sail['signature_words'],
        'printer_count': memory['printer_count'],
        'retired_data_write_count': len(retired['retired_mem_writes']),
        'accepted_data_write_count': retired_writes['bus_write_count'],
    }


def replay_saved(bench: Path) -> dict:
    for path, expected in (PINS | RESET_SOURCE_PINS).items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'pinned receipt drifted: {path.name}')
    manifest, cases, *_ = breadth.preflight(bench)
    item = cases['I-sw-00']
    report = json.loads(gzip.decompress(REPORT.read_bytes()))
    raw = gzip.decompress(STDOUT.read_bytes()).decode()
    baseline = json.loads(gzip.decompress(BASELINE.read_bytes()))
    if report['image_sha256'] != item['image_sha256'] or report['manifest_sha256'] != breadth.sha(breadth.MANIFEST.read_bytes()):
        raise ValueError('pinned ACT run no longer matches current manifest')
    return analyze(raw, report, baseline, item['image'], item['signature_start'], item['reference_words'])


if __name__ == '__main__':
    print(json.dumps(replay_saved(Path('/tmp/rv-bench-p1c-act-breadth')), indent=2))
