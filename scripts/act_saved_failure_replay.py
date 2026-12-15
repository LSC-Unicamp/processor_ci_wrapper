"""Classify the immutable fixed2 I-sw failure without another HDL run."""

import gzip
import hashlib
import json
from pathlib import Path

import cv32e40s_passive_rvfi as passive
import cv32e40s_act_breadth as breadth
from scripts.qualification.oracles.act_wait_schedule import parse_wait_samples, verify_wait_samples


ROOT = Path(__file__).resolve().parents[1]
FAILED = ROOT / 'docs/p1c-act-I-sw-00-fixed2-delay-2026-12-13.json.gz'
BASELINE = ROOT / 'docs/p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz'
OUT = ROOT / 'docs/p1c-act-I-sw-00-fixed2-saved-replay-2026-12-13.json'
BENCH = Path('/tmp/rv-bench-p1c-act-breadth')


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if OUT.exists():
        raise RuntimeError('refusing to overwrite saved ACT classification')
    report_path, raw_path = FAILED, FAILED.with_suffix('.stdout.gz')
    if digest(report_path) != 'fdf11bfa0f033661f8bf7b752ebfc2ed72bd991c9b7e7b70a67ebbbaaa07fa25':
        raise RuntimeError('fixed2 report pin changed')
    if digest(raw_path) != '027af528726e02043d11843e1d93904e3aa0f1e2f5b5146e87fe7a5bc7ebcf69':
        raise RuntimeError('fixed2 raw pin changed')
    if digest(BASELINE) != '9bb440c9eabddebbb44e0deac097a750d62ef05ba75b8a1865ac6e8957014324':
        raise RuntimeError('zero-delay baseline pin changed')
    failed = json.loads(gzip.decompress(report_path.read_bytes()))
    baseline = json.loads(gzip.decompress(BASELINE.read_bytes()))
    raw = gzip.decompress(raw_path.read_bytes()).decode()
    if breadth.sha(raw.encode()) != failed['stdout_sha256']:
        raise RuntimeError('raw stdout pin changed')
    manifest, cases, *_ = breadth.preflight(BENCH)
    item = cases['I-sw-00']
    if failed['manifest_sha256'] != breadth.sha(breadth.MANIFEST.read_bytes()):
        raise RuntimeError('manifest pin changed')
    retired = passive.parse_retire(raw)
    edges = breadth.parse_edge_records(raw, require_both_ports=False)
    schedule = verify_wait_samples(parse_wait_samples(raw), 'fixed2')
    reference = breadth.compare_reference_image(item['image'], edges['response_edges'],
                                                  item['signature_start'], item['reference_words'])
    difference = passive.compare_prefix(retired['retired'], baseline['retired'])
    if failed['status'] != 'capture_error' or failed['validator_status'] != 'signature_missing':
        raise RuntimeError('saved failure classification changed')
    result = {
        'schema': 'p1c-act-fixed2-saved-failure-replay/v1',
        'source_report_sha256': digest(report_path), 'source_raw_sha256': digest(raw_path),
        'zero_delay_report_sha256': digest(BASELINE),
        'verilator_commands': [{key: command[key] for key in
                                ('returncode', 'elapsed_seconds', 'child_peak_rss_kib')}
                               for command in failed['commands']],
        'validator_status': failed['validator_status'],
        'reporting_error': 'nonempty DATA edge required on failed run',
        'first_retirement_difference': difference,
        'retired_count': len(retired['retired']),
        'terminal_tohost': retired['terminal_bound_snapshot']['tohost_word'],
        'core_ack_edges': len(edges['response_edges']['core']),
        'data_ack_edges': len(edges['response_edges']['data']),
        'first_core_ack_edges': edges['response_edges']['core'][:2],
        'first_read_response_mismatch': reference['first_response_mismatch'],
        'first_signature_mismatch': reference['first_signature_mismatch'],
        'wait_schedule': schedule,
    }
    OUT.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    main()
