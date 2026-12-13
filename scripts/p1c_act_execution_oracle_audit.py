"""Audit which pinned ACT Sail comparisons depend on actual DUT writes."""

import gzip
import hashlib
import json
from pathlib import Path

import p1c_cv32e40s_act_breadth as breadth


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/tmp/rv-bench-p1c-act-breadth')
OUT = ROOT / 'docs/p1c-act-execution-sensitive-oracle-audit-2026-12-13.json'


def selected_signature_write_bytes(edges: list[dict], start: int,
                                   reference_words: list[int]) -> dict:
    end = start + 4 * len(reference_words)
    count = 0
    touched = set()
    first_mismatch = None
    for index, edge in enumerate(edges):
        address = edge['address']
        if not edge['write'] or not start <= address < end:
            continue
        word = (address - start) // 4
        expected = reference_words[word]
        touched.add(word)
        for lane in range(4):
            if edge['mask'] & (1 << lane):
                count += 1
                observed_byte = (edge['wdata'] >> (8 * lane)) & 0xFF
                expected_byte = (expected >> (8 * lane)) & 0xFF
                if observed_byte != expected_byte and first_mismatch is None:
                    first_mismatch = {'edge_index': index, 'address': address,
                                      'lane': lane, 'observed': observed_byte,
                                      'expected': expected_byte}
    return {'selected_write_bytes': count, 'touched_signature_words': len(touched),
            'first_mismatch': first_mismatch}


def main() -> None:
    if OUT.exists():
        raise RuntimeError('refusing to overwrite ACT execution audit')
    manifest, cases, *_ = breadth.preflight(BENCH)
    results = {}
    for name, item in cases.items():
        path = ROOT / f'docs/p1c-act-{name}-corrected-map-2026-12-13.json.gz'
        saved = json.loads(gzip.decompress(path.read_bytes()))
        image_words = [int(row, 16) for row in item['image'].splitlines()]
        start = item['signature_start'] // 4
        initial = image_words[start:start + len(item['reference_words'])]
        results[name] = {
            'receipt_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'status': saved['status'], 'initial_signature_words': len(initial),
            'initial_words_equal_sail': sum(a == b for a, b in
                                            zip(initial, item['reference_words'])),
            'signature_writes': selected_signature_write_bytes(
                saved['response_edges']['data'], item['signature_start'], item['reference_words']),
            'data_ack_edges': len(saved['response_edges']['data']),
            'retired_store_count': len(saved['retired_mem_writes']),
            'terminal_tohost': saved['terminal_bound_snapshot']['tohost_word'],
        }
    raw_path = ROOT / 'docs/p1c-act-I-sw-00-fixed2-delay-2026-12-13.json.stdout.gz'
    raw = gzip.decompress(raw_path.read_bytes()).decode()
    partial = breadth.parse_edge_records(raw, require_both_ports=False)
    results['I-sw-00-fixed2'] = {
        'raw_sha256': hashlib.sha256(raw_path.read_bytes()).hexdigest(),
        'signature_writes': selected_signature_write_bytes(
            partial['response_edges']['data'], cases['I-sw-00']['signature_start'],
            cases['I-sw-00']['reference_words']),
        'data_ack_edges': len(partial['response_edges']['data']),
    }
    OUT.write_text(json.dumps({'schema': 'p1c-act-execution-sensitive-audit/v1',
                               'manifest_sha256': breadth.sha(breadth.MANIFEST.read_bytes()),
                               'cases': results}, sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    main()
